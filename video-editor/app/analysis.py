"""Nghe lời nói, tìm chỗ vấp / nói lại / khoảng lặng, rồi tự dựng bản cắt đầu tiên."""

import copy
import re
import unicodedata
import uuid
from difflib import SequenceMatcher

from . import media
from .paths import DATA, load_settings
from .styles import PASTELS
from .timeline import map_source_time, main_duration

FILLERS = {"ờ", "ơ", "ừ", "ừm", "ừ m", "ưm", "ậm", "à", "á", "ạ à", "hừm", "hmm", "hm", "uh", "um", "uhm", "ừa", "ầy", "ờm", "ồ", "ô", "ớ", "ơ ơ", "ờ ờ"}
STUTTER_WORDS = {"cái", "là", "thì", "mà", "này", "với", "và", "cho", "của", "em", "anh", "chị", "mình", "các",
                 "những", "một", "để", "nó", "có", "rất", "cực", "siêu", "bạn", "mọi", "người", "này", "đây",
                 "thế", "vậy", "nhé", "nha", "kiểu", "tức", "ví", "khi", "nếu", "nên", "được", "đã", "sẽ", "đang"}

_model_cache = {}


def nid():
    return uuid.uuid4().hex[:8]


def norm(w):
    w = unicodedata.normalize("NFC", w.lower())
    return re.sub(r"[^\w\s]", "", w).strip()


# ---------------------------------------------------------------- nghe lời nói

def whisper_available():
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:
        return False


def get_model(name):
    if name not in _model_cache:
        from faster_whisper import WhisperModel
        _model_cache[name] = WhisperModel(name, device="auto", compute_type="int8",
                                          download_root=str(DATA / "models"))
    return _model_cache[name]


def transcribe(wav, settings, progress=None):
    """Trả về (words, segments). words: [{s,e,w}]; segments: [{s,e,text,w0,w1}]"""
    model = get_model(settings.get("whisper_model", "small"))
    lang = settings.get("language", "vi") or None
    prompt = "Ờ, ừm, à, ờ."
    import numpy as np
    # đọc thẳng file WAV 16kHz đã tách (không qua PyAV, tránh lỗi lệch phiên bản)
    audio = np.fromfile(wav, dtype=np.int16)[22:].astype(np.float32) / 32768.0
    segs, info = model.transcribe(audio, language=lang, word_timestamps=True, beam_size=5,
                                  initial_prompt=prompt if lang == "vi" else None,
                                  condition_on_previous_text=False, vad_filter=False)
    words, segments = [], []
    for sg in segs:
        w0 = len(words)
        for w in sg.words or []:
            t = w.word.strip()
            if t:
                words.append({"s": round(w.start, 3), "e": round(w.end, 3), "w": t})
        if len(words) > w0:
            segments.append({"s": words[w0]["s"], "e": words[-1]["e"], "text": sg.text.strip(), "w0": w0, "w1": len(words)})
        if progress and info.duration:
            progress(min(0.99, sg.end / info.duration))
    for r in settings.get("replacements", []):
        if r.get("from"):
            for w in words:
                if norm(w["w"]) == norm(r["from"]):
                    w["w"] = r["to"]
            for s in segments:
                s["text"] = s["text"].replace(r["from"], r["to"])
    return words, segments


# ---------------------------------------------------------------- tìm chỗ cần cắt

def find_cuts(words, segments, cut):
    """Đánh dấu từ cần bỏ. Trả về list lý do (None = giữ) theo từng từ."""
    reason = [None] * len(words)
    n = len(words)
    if cut.get("fillers"):
        for i, w in enumerate(words):
            nw = norm(w["w"])
            if nw in FILLERS:
                gap_b = w["s"] - words[i - 1]["e"] if i > 0 else 9
                gap_a = words[i + 1]["s"] - w["e"] if i + 1 < n else 9
                # "à" cuối câu ("vậy à") là từ thật: chỉ bỏ khi đứng lẻ loi
                if nw in ("à", "á", "ồ", "ô") and gap_b < 0.12:
                    continue
                if gap_b > 0.1 or gap_a > 0.1 or nw not in ("à", "á", "ồ", "ô"):
                    reason[i] = "tiếng đệm (ờ, à...)"
    if cut.get("repeats"):
        for i in range(n - 1):
            a, b = norm(words[i]["w"]), norm(words[i + 1]["w"])
            if a and a == b and a in STUTTER_WORDS and words[i + 1]["s"] - words[i]["e"] < 0.6:
                reason[i] = reason[i] or "lặp từ"
        for i in range(n - 3):  # lặp cụm 2 từ: "là cái là cái"
            a = (norm(words[i]["w"]), norm(words[i + 1]["w"]))
            b = (norm(words[i + 2]["w"]), norm(words[i + 3]["w"]))
            if a == b and all(a) and words[i + 2]["s"] - words[i + 1]["e"] < 0.6:
                reason[i] = reason[i] or "lặp từ"
                reason[i + 1] = reason[i + 1] or "lặp từ"
    if cut.get("retakes") and segments:
        # chia nhỏ theo chỗ ngắt hơi: Whisper hay gộp 2 lần nói vào 1 câu
        phrases = []
        for sg in segments:
            st = sg["w0"]
            for k in range(sg["w0"] + 1, sg["w1"]):
                if words[k]["s"] - words[k - 1]["e"] > 0.5 or re.search(r"[.!?,]$", words[k - 1]["w"]):
                    phrases.append({"s": words[st]["s"], "e": words[k - 1]["e"], "w0": st, "w1": k})
                    st = k
            phrases.append({"s": words[st]["s"], "e": words[sg["w1"] - 1]["e"], "w0": st, "w1": sg["w1"]})
        segments = phrases
        for i, sg in enumerate(segments):
            a = [norm(words[k]["w"]) for k in range(sg["w0"], sg["w1"]) if reason[k] is None]
            a = [x for x in a if x and x not in FILLERS]
            if len(a) < 2:
                continue
            for j in range(i + 1, min(i + 3, len(segments))):
                nb = segments[j]
                if nb["s"] - sg["e"] > 8:
                    break
                b = [norm(words[k]["w"]) for k in range(nb["w0"], nb["w1"])]
                b = [x for x in b if x and x not in FILLERS]
                head = b[: len(a) + 2]
                r = SequenceMatcher(None, a, head).ratio()
                starts_same = len(a) >= 3 and a[:3] == b[:3]
                if r >= 0.62 or starts_same:
                    for k in range(sg["w0"], sg["w1"]):
                        reason[k] = reason[k] or "nói lại (giữ lần sau)"
                    break
    return reason


def build_intervals(words, reason, cut, dur):
    """Gom các từ được giữ thành các đoạn liền mạch."""
    if not any(r is None for r in reason):
        return []
    pad, gap = float(cut.get("pad", 0.08)), float(cut.get("max_gap", 0.35))
    if not cut.get("silence"):
        gap = 1e9
    iv, cur, broken = [], None, False
    for w, r in zip(words, reason):
        if r is not None:
            broken = True  # có từ bị bỏ chen giữa -> phải tách đoạn
            continue
        if cur and not broken and w["s"] - cur[1] <= gap:
            cur[1] = w["e"]
        else:
            if cur:
                iv.append(cur)
            cur = [w["s"], w["e"]]
        broken = False
    iv.append(cur)
    # chừa đệm, nhưng không lấn vào từ đã bị bỏ
    cut_words = [w for w, r in zip(words, reason) if r is not None]
    out = []
    for s, e in iv:
        lo, hi = max(0.0, s - pad), min(dur, e + pad)
        for w in cut_words:
            if w["e"] <= s + 0.01 and w["e"] > lo:
                lo = w["e"]
            if w["s"] >= e - 0.01 and w["s"] < hi:
                hi = w["s"]
        if out and lo < out[-1][1]:
            lo = out[-1][1]
        if hi - lo > 0.12:
            out.append([round(lo, 3), round(hi, 3)])
    # với phong cách không cắt khoảng lặng: giữ cả phần đầu/cuối clip
    if not cut.get("silence") and out:
        if not any(r for r in reason[: 1]):
            out[0][0] = 0.0
        out[-1][1] = round(dur, 3)
    return out


def intervals_from_silence(src, dur, cut):
    if not cut.get("silence"):
        return [[0.0, round(dur, 3)]]
    sil = media.detect_silence(src, -35, float(cut.get("max_gap", 0.35)))
    pad = float(cut.get("pad", 0.08))
    out, t = [], 0.0
    for s, e in sil:
        if s - t > 0.15:
            out.append([round(max(0, t - (pad if t > 0 else 0)), 3), round(min(dur, s + pad), 3)])
        t = e if e is not None else dur
    if dur - t > 0.15:
        out.append([round(max(0, t - pad), 3), round(dur, 3)])
    return out or [[0.0, round(dur, 3)]]


def removed_items(src, words, reason, intervals, dur):
    """Danh sách các đoạn đã bỏ (để hiện ở 'Đoạn đã bỏ', bấm 'Lấy lại')."""
    items = []
    t = 0.0
    for s, e in intervals + [[dur, dur]]:
        if s - t > 0.1:
            inside = [(w, r) for w, r in zip(words, reason) if t - 0.01 <= (w["s"] + w["e"]) / 2 <= s + 0.01]
            txt = " ".join(w["w"] for w, _ in inside)
            rs = [r for _, r in inside if r]
            if rs:
                main = max(set(rs), key=rs.count)
            elif inside:
                main = "thừa"
            else:
                main = "khoảng lặng"
            items.append({"id": nid(), "src": src, "start": round(t, 3), "end": round(s, 3), "reason": main, "text": txt})
        t = max(t, e)
    return items


def subtitle_lines(src, words, reason, max_chars=30):
    """Chia lời nói thành dòng phụ đề (theo giờ của file gốc). Làm cho cả từ đã bỏ,
    nên khi 'Lấy lại' một đoạn thì phụ đề của đoạn đó hiện lại luôn."""
    lines, cur = [], []
    state = [None]

    def flush():
        if cur:
            lines.append({"id": nid(), "src": src, "start": cur[0]["s"], "end": cur[-1]["e"],
                          "text": " ".join(w["w"] for w in cur)})
            cur.clear()

    for w, r in zip(words, reason):
        if r != state[0]:
            flush()
            state[0] = r
        if cur and (w["s"] - cur[-1]["e"] > 0.45 or len(" ".join(x["w"] for x in cur)) + len(w["w"]) + 1 > max_chars):
            flush()
        cur.append(w)
        if re.search(r"[.!?,;:]$", w["w"]) and len(cur) >= 3:
            flush()
    flush()
    for ln in lines:
        ln["text"] = re.sub(r"[.,;:]+$", "", ln["text"]).strip()
    return lines


# ---------------------------------------------------------------- đọc yêu cầu viết tay

def apply_request(params, text):
    """Hiểu vài yêu cầu thường gặp ngay cả khi không có AI."""
    if not text:
        return params
    t = unicodedata.normalize("NFC", text.lower())
    p = copy.deepcopy(params)
    m = re.search(r"(?:tốc độ|voice|giọng|nhanh)[^\n]*?x\s*([0-9]+(?:[.,][0-9]+)?)", t) or re.search(r"\bx\s*([0-9][.,][0-9]+)\b", t)
    if m:
        p["speed"] = max(0.5, min(3.0, float(m.group(1).replace(",", "."))))
    if re.search(r"khoảng lặng[^\n]*(kỹ|kĩ|mạnh|nhiều|sát)", t):
        p["cut"]["max_gap"] = 0.2
        p["cut"]["pad"] = 0.05
    if re.search(r"(không|bỏ|tắt)\s*(có\s*)?phụ đề", t):
        p["subtitles"]["enabled"] = False
    elif "phụ đề" in t:
        p["subtitles"]["enabled"] = True
        if "vàng" in t:
            p["subtitles"]["preset"] = "vang_vien_den"
        if "nền đen" in t:
            p["subtitles"]["preset"] = "nen_den"
    if re.search(r"(không|bỏ|tắt)\s*(có\s*)?nhạc", t):
        p["music"]["enabled"] = False
    if re.search(r"(không|bỏ|tắt)\s*(có\s*)?(tiêu đề|title)", t):
        p["title"]["enabled"] = False
    if re.search(r"(không|bỏ|tắt)\s*(có\s*)?(màn kết|outro)", t):
        p["outro"]["enabled"] = False
    elif re.search(r"(thêm|có)\s*(màn kết|outro|bye)", t):
        p["outro"]["enabled"] = True
    if re.search(r"chữ\s*(to|lớn)", t):
        p["subtitles"]["size"] = int(p["subtitles"]["size"] * 1.18)
        p["title"]["size"] = int(p["title"]["size"] * 1.15)
    if re.search(r"lọc (ồn|tạp âm)|ồn|tiếng quạt", t):
        p["voice"]["denoise"] = True
    for mood, keys in {"em_chill": ["chill", "êm"], "soi_dong": ["sôi động", "bắt tai"], "nhe_nhang": ["nhẹ nhàng"],
                       "sang_trong": ["sang trọng"], "vui_tuoi": ["vui tươi"]}.items():
        if any(k in t for k in keys):
            p["music"]["mood"] = mood
    if re.search(r"1\s*:\s*1|vuông", t):
        p["ratio"] = "1:1"
    elif re.search(r"16\s*:\s*9|ngang", t):
        p["ratio"] = "16:9"
    return p


# ---------------------------------------------------------------- dựng bản đầu

def build_edit(project, params, analysis, ai_result=None):
    """Từ kết quả nghe + phong cách -> bản dựng (edit) mà Editor và bộ xuất cùng dùng."""
    p = copy.deepcopy(params)
    cut = p["cut"]
    scenes, removed, sub_lines = [], [], []
    for src in project["sources"]:
        sid = src["id"]
        a = analysis.get(sid, {})
        words, segments = a.get("words", []), a.get("segments", [])
        dur = src["duration"]
        if not src.get("has_audio"):
            iv, reason = [[0.0, round(dur, 3)]], []
        elif words:
            reason = find_cuts(words, segments, cut)
            if ai_result:
                for item in ai_result.get("remove", []):
                    s_id, _, idx = str(item.get("id", "")).partition(":")
                    sg = segments[int(idx)] if s_id == sid and idx.isdigit() and int(idx) < len(segments) else None
                    if sg:
                        for k in range(sg["w0"], sg["w1"]):
                            reason[k] = reason[k] or f"bỏ (đọc hiểu: {item.get('reason', 'thừa')})"
            iv = build_intervals(words, reason, cut, dur)
        else:
            reason = []
            iv = intervals_from_silence(src["path"], dur, cut)
        for s, e in iv:
            scenes.append({"id": nid(), "src": sid, "in": s, "out": e, "speed": 1.0, "muted": False, "effect": "none"})
        removed += removed_items(sid, words, reason, iv, dur)
        if words:
            sub_lines += subtitle_lines(sid, words, reason, p["subtitles"].get("max_chars", 30))

    edit = {
        "scenes": scenes,
        "speed": p["speed"],
        "subtitles": {**p["subtitles"], "lines": sub_lines},
        "title": {**p["title"], "start": 0.0, "lines": []},
        "labels": {**p["labels"], "items": []},
        "overlays": [],
        "removed": removed,
        "music": p["music"], "voice": p["voice"], "filter": p["filter"], "beauty": p["beauty"],
        "ratio": p["ratio"], "transition": p["transition"], "outro": p["outro"], "loudness": p["loudness"],
        "cut": cut,
    }
    if scenes and p.get("effect_on_hook", "none") != "none":
        scenes[0]["effect"] = p["effect_on_hook"]

    # tiêu đề mở đầu
    tl = (ai_result or {}).get("title_lines") or [project.get("product") or project["name"]]
    tl = [x for x in tl if x and x.strip()][:3]
    acc = p["title"].get("accent", "#F7B6CF")
    sizes = [1.0, 0.62, 0.55]
    edit["title"]["lines"] = [{"text": x.strip(), "color": acc if i == 0 else "#FFFFFF",
                              "weight": p["title"].get("weight", "sieu_dam") if i == 0 else "rat_dam",
                              "size": int(p["title"]["size"] * sizes[i])} for i, x in enumerate(tl)]
    total = main_duration(edit)
    edit["title"]["end"] = round(min(p["title"].get("duration", 3.5), max(total, 0.5)), 2)

    # nhãn / chữ minh hoạ (do AI đề xuất)
    if ai_result and p["labels"].get("enabled"):
        ys = [0.36, 0.44, 0.52]
        for i, lab in enumerate(ai_result.get("labels", [])[:14]):
            sid, _, idx = str(lab.get("id", "")).partition(":")
            a = analysis.get(sid, {})
            segs = a.get("segments", [])
            try:
                sg = segs[int(idx)]
            except Exception:
                continue
            t = map_source_time(edit, sid, sg["s"]) or map_source_time(edit, sid, (sg["s"] + sg["e"]) / 2)
            if t is None:
                continue
            edit["labels"]["items"].append({"id": nid(), "text": lab.get("text", "")[:40], "start": round(t, 2),
                                            "end": round(min(t + 2.2, total), 2), "x": 0.5 if i % 2 else 0.32,
                                            "y": ys[i % 3], "color": PASTELS[i % len(PASTELS)]})
    return edit


# ---------------------------------------------------------------- AI (tuỳ chọn)

def ai_plan(project, analysis, params, request_text, settings):
    """Nhờ Claude đọc hiểu lời nói: bỏ đoạn thừa / lan man, viết tiêu đề hook, gợi ý nhãn.
    Không có khoá API hoặc không có mạng thì bỏ qua, app vẫn dựng bình thường."""
    if not settings.get("use_ai"):
        return None
    try:
        import anthropic
    except Exception:
        return None
    key = settings.get("anthropic_api_key") or None
    try:
        client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
    except Exception:
        return None
    lines = []
    for src in project["sources"]:
        for i, sg in enumerate(analysis.get(src["id"], {}).get("segments", [])):
            lines.append(f"[{src['id']}:{i}] ({sg['s']:.1f}-{sg['e']:.1f}s) {sg['text']}")
    if not lines:
        return None
    schema = {
        "type": "object",
        "properties": {
            "remove": {"type": "array", "items": {"type": "object", "properties": {
                "id": {"type": "string"}, "reason": {"type": "string", "enum": ["thừa", "nói lại", "lan man"]}},
                "required": ["id", "reason"], "additionalProperties": False}},
            "title_lines": {"type": "array", "items": {"type": "string"}},
            "labels": {"type": "array", "items": {"type": "object", "properties": {
                "id": {"type": "string"}, "text": {"type": "string"}}, "required": ["id", "text"], "additionalProperties": False}},
        },
        "required": ["remove", "title_lines", "labels"],
        "additionalProperties": False,
    }
    prompt = (
        "Bạn là editor video TikTok/Reels tiếng Việt. Dưới đây là lời nói trong video, mỗi dòng có mã [id].\n"
        f"Tên sản phẩm/chủ đề: {project.get('product') or project['name']}\n"
        f"Phong cách dựng: {project.get('style_name', '')}\n"
        f"Yêu cầu riêng của người làm video: {request_text or '(không có)'}\n\n"
        "Việc cần làm:\n"
        "1. remove: các câu nên bỏ vì thừa, nói lại (đã có câu nói lại tốt hơn phía sau) hoặc lan man. "
        "Giữ mạch nội dung và lời kêu gọi mua hàng. Không bỏ quá 40% số câu.\n"
        "2. title_lines: tiêu đề hook mở đầu 1-2 dòng, dòng 1 rất ngắn (2-5 từ), gây tò mò.\n"
        "3. labels: 4-10 chữ minh hoạ ngắn (2-4 từ) gắn với câu có ý nổi bật (công dụng, giá, ưu điểm). "
        "Không gắn nhãn cho câu nằm trong remove.\n\n"
        "Lời nói:\n" + "\n".join(lines)
    )
    try:
        resp = client.messages.create(
            model="claude-opus-5-5",
            max_tokens=16000,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            messages=[{"role": "user", "content": prompt}],
        )
        if resp.stop_reason != "end_turn":
            return None
        import json
        text = next(b.text for b in resp.content if b.type == "text")
        return json.loads(text)
    except Exception as e:  # mất mạng, sai khoá... -> dựng không cần AI
        print("AI bỏ qua:", e)
        return None
