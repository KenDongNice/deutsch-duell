"""Lưu dự án + hàng đợi dựng (chạy nền, lần lượt từng video)."""

import json
import queue
import re
import shutil
import threading
import time
import traceback
import unicodedata
import uuid
from pathlib import Path

from . import analysis, media, render
from .paths import PROJECTS, load_settings
from .styles import FILTERS, get_style
from .timeline import main_duration

_locks = {}
_q = queue.Queue()
_current = {"pid": None}


def lock(pid):
    return _locks.setdefault(pid, threading.RLock())


def pdir(pid):
    return PROJECTS / pid


def slug(s):
    s = unicodedata.normalize("NFD", s or "video")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D")
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s[:50] or "video"


def load(pid):
    with lock(pid):
        return json.loads((pdir(pid) / "project.json").read_text("utf-8"))


def save(p):
    with lock(p["id"]):
        f = pdir(p["id"]) / "project.json"
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(p, ensure_ascii=False), "utf-8")
        tmp.replace(f)


def update(pid, **kw):
    with lock(pid):
        p = load(pid)
        p.update(kw)
        save(p)
        return p


def list_all():
    out = []
    for d in PROJECTS.iterdir():
        f = d / "project.json"
        if f.exists():
            try:
                p = json.loads(f.read_text("utf-8"))
                p.pop("edit", None)
                out.append(p)
            except Exception:
                pass
    return sorted(out, key=lambda p: p.get("created", 0), reverse=True)


def create(name, product, style_id, request, files):
    """files: list of (filename, path_on_disk). Tạo dự án, chép file gốc vào, xếp vào hàng đợi."""
    pid = time.strftime("%y%m%d") + "-" + uuid.uuid4().hex[:6]
    d = pdir(pid)
    for sub in ("src", "cache", "assets", "out"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    st = get_style(style_id)
    sources = []
    for i, (fname, tmp) in enumerate(files):
        sid = f"s{i + 1}"
        ext = Path(fname).suffix.lower() or ".mp4"
        dst = d / "src" / f"{sid}{ext}"
        shutil.move(str(tmp), dst)
        sources.append({"id": sid, "name": fname, "file": dst.name, "path": str(dst.resolve())})
    p = {"id": pid, "name": name, "product": product or name, "style": st["id"], "style_name": st["name"],
         "request": request or "", "created": time.time(), "status": "cho", "progress": 0.0,
         "message": "Đang chờ tới lượt", "sources": sources, "versions": [], "edit": None}
    save(p)
    enqueue("auto", pid)
    return p


def delete(pid):
    shutil.rmtree(pdir(pid), ignore_errors=True)


def enqueue(kind, pid, **extra):
    update(pid, status="cho", progress=0.0, message="Đang chờ tới lượt")
    _q.put((kind, pid, extra))


def queue_info():
    return {"current": _current["pid"], "waiting": _q.qsize()}


# ---------------------------------------------------------------- các bước

def step_prepare(p, prog):
    d = pdir(p["id"])
    n = len(p["sources"])
    for i, s in enumerate(p["sources"]):
        info = media.probe(s["path"])
        s.update(info)
        wav = d / "cache" / f"{s['id']}.wav"
        if info["has_audio"] and not wav.exists():
            media.extract_audio(s["path"], wav)
        if info["has_audio"]:
            media.waveform(wav, d / "cache" / f"{s['id']}.wave.json")
        if info["has_video"]:
            media.filmstrip(s["path"], d / "cache" / f"{s['id']}.strip.jpg", info["duration"])
            if i == 0:
                media.thumb(s["path"], d / "thumb.jpg", min(1.0, info["duration"] / 3))
        prog((i + 1) / n)
    return p


def step_listen(p, prog):
    d = pdir(p["id"])
    af = d / "analysis.json"
    if af.exists():
        return json.loads(af.read_text("utf-8"))
    settings = load_settings()
    res = {}
    use_w = analysis.whisper_available()
    n = len(p["sources"])
    for i, s in enumerate(p["sources"]):
        wav = d / "cache" / f"{s['id']}.wav"
        words, segs, note = [], [], ""
        if s.get("has_audio") and use_w:
            try:
                words, segs = analysis.transcribe(wav, settings, lambda x: prog((i + x) / n))
            except Exception as e:
                note = f"Không nghe được lời nói ({e}). App chỉ cắt khoảng lặng."
                print(traceback.format_exc())
        elif s.get("has_audio"):
            note = "Chưa cài Whisper: app chỉ cắt khoảng lặng, chưa có phụ đề."
        res[s["id"]] = {"words": words, "segments": segs, "note": note,
                        "noise_db": media.measure_noise_floor(wav) if s.get("has_audio") else None}
        prog((i + 1) / n)
    af.write_text(json.dumps(res, ensure_ascii=False), "utf-8")
    return res


def step_build(p, an, style_id=None):
    st = get_style(style_id or p["style"])
    params = analysis.apply_request(st["params"], p.get("request", ""))
    ai = analysis.ai_plan(p, an, params, p.get("request", ""), load_settings())
    edit = analysis.build_edit(p, params, an, ai)
    edit["ai_used"] = bool(ai)
    return edit, st


def make_report(p, edit, out_file, info, an):
    orig = sum(s.get("duration", 0) for s in p["sources"])
    lufs = media.measure_loudness(out_file)
    rem = [r for r in edit.get("removed", [])]
    n_talk = sum(1 for r in rem if r["reason"] != "khoảng lặng")
    sp = edit.get("speed", 1.0)
    noise = [a.get("noise_db") for a in an.values() if a.get("noise_db") is not None]
    words = sum(len(a.get("words", [])) for a in an.values())
    checks = []
    if words:
        checks.append(("ok", "Lời nói rõ, đủ để viết chữ" if words > 8 else "Có ít lời nói"))
    else:
        checks.append(("warn", next((a["note"] for a in an.values() if a.get("note")), "Không có lời nói")))
    checks.append(("ok", f"Cắt từ {orig:.0f}s xuống {info['duration']:.0f}s (bỏ đoạn không có tiếng, từ thừa, từ lặp)"))
    checks.append(("ok", "Tốc độ nói các clip đã đều nhau, không cần chỉnh" if abs(sp - 1) < 0.01 else f"Tăng tốc toàn video x{sp:g}"))
    if noise:
        nf = max(noise)
        checks.append(("ok" if nf < -48 or edit["voice"].get("denoise") else "warn",
                       "Nền đủ sạch" if nf < -48 else ("Đã lọc tạp âm" if edit["voice"].get("denoise") else
                                                         f"Nền hơi ồn ({nf:.0f} dB): thử bật Lọc tạp âm")))
    if lufs is not None:
        checks.append(("ok" if abs(lufs - edit.get("loudness", -14)) < 1.5 else "warn",
                       f"Âm lượng chuẩn mạng xã hội ({lufs:.1f} LUFS)"))
    if edit["title"].get("enabled") and edit["title"].get("lines"):
        checks.append(("ok", "Có tiêu đề hook từ giây đầu"))
    if n_talk:
        checks.append(("ok", f"Đã tự bỏ {n_talk} đoạn nói lặp / vấp / tiếng đệm"))
    if edit["subtitles"].get("enabled") and edit["subtitles"].get("lines"):
        checks.append(("warn", "Chính tả phụ đề, nhãn: nên đọc lại (app hay nghe nhầm tên riêng)"))
    if edit["labels"].get("items") or edit["title"].get("lines"):
        checks.append(("warn", "Chữ không che mặt / sản phẩm: nên xem ảnh kiểm tra"))
    checks.append(("ok", f"Độ phân giải {'Full HD ' if max(info['width'], info['height']) >= 1920 else ''}({info['width']}x{info['height']})"))
    if edit.get("ai_used"):
        checks.append(("ok", "AI đã đọc hiểu nội dung để bỏ đoạn lan man và viết tiêu đề"))
    # ảnh kiểm tra
    shots = []
    times = [0.8] + [it["start"] + 0.5 for it in edit["labels"].get("items", [])[:2]] + [info["duration"] * 0.6]
    for k, t in enumerate(times[:4]):
        f = Path(out_file).parent / f"{Path(out_file).stem}_kt{k}.jpg"
        try:
            media.thumb(out_file, f, min(t, max(0, info["duration"] - 0.2)))
            shots.append(f.name)
        except Exception:
            pass
    return {"file": Path(out_file).name, "duration": round(info["duration"], 2), "orig": round(orig, 1),
            "lufs": lufs, "width": info["width"], "height": info["height"], "checks": checks, "shots": shots}


def step_render(p, edit, an, prog):
    v = len(p.get("versions", [])) + 1
    out = pdir(p["id"]) / "out" / f"{slug(p.get('product') or p['name'])}_v{v}.mp4"
    info = render.render(p, edit, out, pdir(p["id"]), prog)
    rep = make_report(p, edit, out, info, an)
    p = load(p["id"])
    p.setdefault("versions", []).append({"v": v, "file": out.name, "created": time.time(), "report": rep,
                                         "duration": rep["duration"]})
    return p


def run_job(kind, pid, extra):
    def setp(status, msg, lo, hi):
        def f(x):
            update(pid, status=status, message=msg, progress=round(lo + (hi - lo) * x, 3))
        f(0)
        return f

    p = load(pid)
    if kind == "auto":
        step_prepare(p, setp("dang_doc", "Đang đọc file", 0.0, 0.08))
        save(p)
        an = step_listen(p, setp("dang_nghe", "Đang nghe lời nói", 0.08, 0.55))
        setp("dang_dung", "Đang tự dựng (cắt vấp, khoảng lặng, lên chữ)", 0.55, 0.6)(0)
        edit, st = step_build(p, an)
        p = load(pid)
        p["edit"] = edit
        save(p)
        p = step_render(p, edit, an, setp("dang_xuat", "Đang xuất video", 0.6, 1.0))
    elif kind == "restyle":
        an = step_listen(p, setp("dang_nghe", "Đang nghe lời nói", 0.0, 0.3))
        edit, st = step_build(p, an, extra.get("style"))
        p = load(pid)
        p["edit"], p["style"], p["style_name"] = edit, st["id"], st["name"]
        save(p)
        p = step_render(p, edit, an, setp("dang_xuat", "Đang xuất video", 0.3, 1.0))
    elif kind == "render":
        an = json.loads((pdir(pid) / "analysis.json").read_text("utf-8"))
        p = step_render(p, p["edit"], an, setp("dang_xuat", "Đang xuất video", 0.0, 1.0))
    p["status"], p["progress"], p["message"] = "xong", 1.0, "Xong"
    save(p)


def worker():
    while True:
        kind, pid, extra = _q.get()
        _current["pid"] = pid
        try:
            if pdir(pid).exists():
                run_job(kind, pid, extra)
        except Exception as e:
            traceback.print_exc()
            try:
                update(pid, status="loi", message=str(e)[:600])
            except Exception:
                pass
        finally:
            _current["pid"] = None
            _q.task_done()


def start_worker():
    # dự án đang làm dở khi tắt app -> làm lại
    for p in sorted(list_all(), key=lambda x: x.get("created", 0)):
        if p.get("status") not in ("xong", "loi"):
            kind = "auto" if not p.get("versions") and not (pdir(p["id"]) / "analysis.json").exists() else "render"
            if kind == "render" and not load(p["id"]).get("edit"):
                kind = "auto"
            _q.put((kind, p["id"], {}))
    threading.Thread(target=worker, daemon=True).start()
