"""Quy đổi thời gian: giây trong file gốc <-> giây trên video đã dựng.
Bản JavaScript tương ứng nằm trong static/editor.js (hàm mapSourceRange)."""

OUTRO_LEN = 1.6


def eff_speed(edit, sc):
    return max(0.1, float(sc.get("speed", 1.0)) * float(edit.get("speed", 1.0)))


def scene_layout(edit):
    t = 0.0
    out = []
    for sc in edit["scenes"]:
        d = (sc["out"] - sc["in"]) / eff_speed(edit, sc)
        out.append((t, t + d, sc))
        t += d
    return out


def main_duration(edit):
    lay = scene_layout(edit)
    return lay[-1][1] if lay else 0.0


def total_duration(edit):
    d = main_duration(edit)
    if edit.get("outro", {}).get("enabled"):
        d += OUTRO_LEN
    return d


def map_source_range(edit, src, a, b):
    """Những đoạn trên video dựng mà khoảng [a,b] của file `src` hiện ra."""
    res = []
    for t0, t1, sc in scene_layout(edit):
        if sc["src"] != src:
            continue
        lo, hi = max(a, sc["in"]), min(b, sc["out"])
        if hi - lo > 0.02:
            sp = eff_speed(edit, sc)
            res.append((t0 + (lo - sc["in"]) / sp, t0 + (hi - sc["in"]) / sp))
    return res


def map_source_time(edit, src, t):
    for t0, t1, sc in scene_layout(edit):
        if sc["src"] == src and sc["in"] - 0.01 <= t <= sc["out"] + 0.01:
            return t0 + (t - sc["in"]) / eff_speed(edit, sc)
    return None


def subtitle_events(edit):
    """Các dòng phụ đề đã quy đổi sang thời gian video dựng: [(start, end, text)]."""
    ev = []
    for ln in edit.get("subtitles", {}).get("lines", []):
        if not ln.get("text", "").strip():
            continue
        parts = map_source_range(edit, ln["src"], ln["start"], ln["end"])
        if not parts:
            continue
        parts.sort()
        # gộp các mẩu liền nhau (câu nằm vắt qua 2 cảnh nối tiếp)
        groups = [[parts[0][0], parts[0][1]]]
        for s, e in parts[1:]:
            if s - groups[-1][1] < 0.08:
                groups[-1][1] = e
            else:
                groups.append([s, e])
        best = max(groups, key=lambda g: g[1] - g[0])
        if best[1] - best[0] >= 0.15:
            ev.append((best[0], best[1], ln["text"].strip()))
    ev.sort()
    # không cho 2 dòng chồng lên nhau
    for i in range(len(ev) - 1):
        if ev[i][1] > ev[i + 1][0]:
            ev[i] = (ev[i][0], ev[i + 1][0], ev[i][2])
    return [e for e in ev if e[1] - e[0] > 0.05]
