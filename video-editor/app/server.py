"""Máy chủ nội bộ: mở http://127.0.0.1:8765 trên trình duyệt."""

import json
import shutil
import tempfile
from pathlib import Path
from typing import List

from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import analysis, projects
from .music import ensure_music, list_music
from .paths import FONTS, MUSIC, STATIC, load_settings, save_settings
from .styles import FILTERS, FONTS as FONT_LIST, MUSIC_MOODS, RATIOS, SUB_PRESETS, WEIGHTS, PASTELS, add_custom, all_styles, delete_custom

app = FastAPI(title="Xưởng Edit")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.mount("/fonts", StaticFiles(directory=FONTS), name="fonts")
app.mount("/music", StaticFiles(directory=MUSIC), name="music")

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".mts", ".3gp"}


@app.on_event("startup")
def _startup():
    ensure_music()
    projects.start_worker()


@app.get("/", response_class=HTMLResponse)
def home():
    return (STATIC / "index.html").read_text("utf-8")


@app.get("/editor", response_class=HTMLResponse)
def editor():
    return (STATIC / "editor.html").read_text("utf-8")


@app.get("/api/meta")
def meta():
    s = load_settings()
    return {"styles": all_styles(), "sub_presets": SUB_PRESETS, "fonts": FONT_LIST, "weights": WEIGHTS,
            "filters": {k: {"name": v["name"], "css": v["css"]} for k, v in FILTERS.items()},
            "moods": MUSIC_MOODS, "music": list_music(), "ratios": list(RATIOS), "pastels": PASTELS,
            "whisper": analysis.whisper_available(),
            "ai": bool(s.get("use_ai") and (s.get("anthropic_api_key") or __import__("os").environ.get("ANTHROPIC_API_KEY")))}


# ---------------------------------------------------------------- phong cách

@app.post("/api/styles")
def save_style(body: dict = Body(...)):
    """Lưu phong cách riêng từ bản dựng đang sửa."""
    pid, name = body.get("project"), (body.get("name") or "").strip() or "Phong cách của tôi"
    p = projects.load(pid)
    e = p["edit"]
    params = {
        "cut": e.get("cut", {}), "speed": e.get("speed", 1.0),
        "subtitles": {k: v for k, v in e["subtitles"].items() if k != "lines"},
        "title": {**{k: v for k, v in e["title"].items() if k not in ("lines", "start", "end")},
                  "duration": round(e["title"].get("end", 3.5) - e["title"].get("start", 0), 2),
                  **({"accent": e["title"]["lines"][0].get("color")} if e["title"].get("lines") else {})},
        "labels": {k: v for k, v in e["labels"].items() if k != "items"},
        "music": e["music"], "voice": e["voice"], "filter": e["filter"], "beauty": e["beauty"],
        "ratio": e["ratio"], "transition": e.get("transition", "none"), "outro": e["outro"],
        "effect_on_hook": e["scenes"][0].get("effect", "none") if e["scenes"] else "none",
    }
    sid = add_custom(name, params, body.get("desc", ""))
    return {"id": sid}


@app.delete("/api/styles/{sid}")
def del_style(sid: str):
    delete_custom(sid)
    return {"ok": True}


# ---------------------------------------------------------------- dự án

@app.get("/api/projects")
def list_projects():
    return {"projects": projects.list_all(), "queue": projects.queue_info()}


@app.post("/api/projects")
async def new_projects(files: List[UploadFile] = File(...), name: str = Form(""), style: str = Form("review_san_pham"),
                       request: str = Form(""), mode: str = Form("rieng"), product: str = Form("")):
    saved = []
    for f in files:
        ext = Path(f.filename or "").suffix.lower()
        if ext not in VIDEO_EXT:
            continue
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
        with tmp:
            shutil.copyfileobj(f.file, tmp, 1024 * 1024)
        saved.append((Path(f.filename).name, tmp.name))
    if not saved:
        raise HTTPException(400, "Chưa có file video nào (mp4, mov...)")
    created = []
    if mode == "gop":
        nm = name.strip() or Path(saved[0][0]).stem
        created.append(projects.create(nm, product.strip() or nm, style, request, saved))
    else:
        for i, it in enumerate(sorted(saved)):
            stem = Path(it[0]).stem
            nm = (f"{name.strip()} {i + 1}" if len(saved) > 1 else name.strip()) if name.strip() else stem
            created.append(projects.create(nm, product.strip() or name.strip() or stem, style, request, [it]))
    return {"created": [c["id"] for c in created]}


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    try:
        p = projects.load(pid)
    except FileNotFoundError:
        raise HTTPException(404, "Không thấy dự án")
    d = projects.pdir(pid)
    af = d / "analysis.json"
    p["has_analysis"] = af.exists()
    return p


@app.get("/api/projects/{pid}/analysis")
def get_analysis(pid: str):
    af = projects.pdir(pid) / "analysis.json"
    return json.loads(af.read_text("utf-8")) if af.exists() else {}


@app.put("/api/projects/{pid}/edit")
def put_edit(pid: str, edit: dict = Body(...)):
    with projects.lock(pid):
        p = projects.load(pid)
        p["edit"] = edit
        projects.save(p)
    return {"ok": True}


@app.patch("/api/projects/{pid}")
def patch_project(pid: str, body: dict = Body(...)):
    allowed = {k: v for k, v in body.items() if k in ("name", "product", "request")}
    return projects.update(pid, **allowed)


@app.post("/api/projects/{pid}/render")
def do_render(pid: str):
    p = projects.load(pid)
    if not p.get("edit"):
        raise HTTPException(400, "Dự án chưa dựng xong lần đầu")
    projects.enqueue("render", pid)
    return {"ok": True}


@app.post("/api/projects/{pid}/restyle")
def do_restyle(pid: str, body: dict = Body(...)):
    if body.get("request") is not None:
        projects.update(pid, request=body["request"])
    projects.enqueue("restyle", pid, style=body.get("style"))
    return {"ok": True}


@app.delete("/api/projects/{pid}")
def del_project(pid: str):
    projects.delete(pid)
    return {"ok": True}


@app.post("/api/projects/{pid}/assets")
async def upload_asset(pid: str, file: UploadFile = File(...)):
    d = projects.pdir(pid) / "assets"
    d.mkdir(exist_ok=True)
    ext = Path(file.filename or "x.png").suffix.lower() or ".png"
    import uuid
    name = uuid.uuid4().hex[:10] + ext
    with open(d / name, "wb") as f:
        shutil.copyfileobj(file.file, f)
    kind = "video" if ext in VIDEO_EXT else "image"
    return {"file": name, "kind": kind}


@app.get("/media/{pid}/{kind}/{name}")
def media_file(pid: str, kind: str, name: str):
    if kind not in ("src", "cache", "assets", "out", "root") or "/" in name or "\\" in name or ".." in name:
        raise HTTPException(404)
    base = projects.pdir(pid)
    f = base / name if kind == "root" else base / kind / name
    if not f.exists():
        raise HTTPException(404)
    headers = {"Cache-Control": "no-cache"}
    return FileResponse(f, headers=headers)


@app.get("/download/{pid}/{name}")
def download(pid: str, name: str):
    f = projects.pdir(pid) / "out" / name
    if "/" in name or ".." in name or not f.exists():
        raise HTTPException(404)
    return FileResponse(f, filename=name, media_type="video/mp4")


# ---------------------------------------------------------------- cài đặt

@app.get("/api/settings")
def get_settings():
    s = load_settings()
    s["anthropic_api_key"] = "••••" + s["anthropic_api_key"][-4:] if s.get("anthropic_api_key") else ""
    return s


@app.put("/api/settings")
def put_settings(body: dict = Body(...)):
    s = load_settings()
    for k in ("whisper_model", "language", "use_ai", "replacements", "render_preset", "crf"):
        if k in body:
            s[k] = body[k]
    key = body.get("anthropic_api_key")
    if key is not None and not key.startswith("••••"):
        s["anthropic_api_key"] = key.strip()
    save_settings(s)
    return {"ok": True}


@app.post("/api/settings/replacement")
def add_replacement(body: dict = Body(...)):
    s = load_settings()
    if body.get("from"):
        s["replacements"] = [r for r in s.get("replacements", []) if r["from"] != body["from"]]
        s["replacements"].append({"from": body["from"], "to": body.get("to", "")})
        save_settings(s)
    return {"ok": True}
