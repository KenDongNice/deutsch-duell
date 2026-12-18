"""Các thao tác với ffmpeg: đọc thông tin file, tách tiếng, ảnh dải phim, sóng âm, đo âm lượng."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"

STRIP_H = 96          # chiều cao mỗi khung trong dải phim
STRIP_STEP = 1.0      # mỗi giây lấy 1 khung
WAVE_RATE = 50        # 50 điểm sóng âm mỗi giây


def run(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if p.returncode != 0:
        raise RuntimeError(f"Lệnh lỗi: {' '.join(map(str, cmd[:6]))}...\n{p.stderr[-2500:]}")
    return p


def probe(path):
    p = run([FFPROBE, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)])
    info = json.loads(p.stdout)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info["format"].get("duration") or 0)
    out = {"duration": dur, "has_audio": a is not None, "has_video": v is not None,
           "width": 0, "height": 0, "fps": 30.0, "rotation": 0}
    if v:
        w, h = int(v.get("width", 0)), int(v.get("height", 0))
        rot = 0
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd:
                rot = int(float(sd["rotation"]))
        rot = rot or int(float((v.get("tags") or {}).get("rotate", 0)))
        if abs(rot) % 180 == 90:
            w, h = h, w
        out.update(width=w, height=h, rotation=rot)
        fr = v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1"
        try:
            n, d = fr.split("/")
            out["fps"] = float(n) / float(d) if float(d) else 30.0
        except Exception:
            pass
    return out


def extract_audio(src, dst, rate=16000):
    run([FFMPEG, "-y", "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", str(rate), "-c:a", "pcm_s16le", str(dst)])


def waveform(wav16k, dst_json):
    raw = np.fromfile(wav16k, dtype=np.int16)[22:]  # bỏ header WAV
    hop = 16000 // WAVE_RATE
    n = len(raw) // hop
    if n == 0:
        peaks = []
    else:
        blk = np.abs(raw[: n * hop].astype(np.float32)).reshape(n, hop).max(axis=1)
        m = max(float(blk.max()), 1.0)
        peaks = (blk / m * 100).astype(int).tolist()
    Path(dst_json).write_text(json.dumps({"rate": WAVE_RATE, "peaks": peaks}))
    return peaks


def rms_db(wav16k, start, end):
    raw = np.fromfile(wav16k, dtype=np.int16)[22:]
    a, b = int(start * 16000), int(end * 16000)
    seg = raw[a:b].astype(np.float32)
    if len(seg) == 0:
        return -90.0
    r = float(np.sqrt(np.mean(seg ** 2)) + 1e-9)
    return 20 * np.log10(r / 32768)


def filmstrip(src, dst, duration):
    """Một ảnh JPG ngang: mỗi giây một khung, cao STRIP_H px."""
    n = max(1, int(np.ceil(duration / STRIP_STEP)))
    run([FFMPEG, "-y", "-v", "error", "-i", str(src),
         "-vf", f"fps=1/{STRIP_STEP},scale=-2:{STRIP_H},tile={n}x1",
         "-frames:v", "1", "-q:v", "5", str(dst)])


def thumb(src, dst, t=0.5):
    run([FFMPEG, "-y", "-v", "error", "-ss", str(t), "-i", str(src), "-frames:v", "1",
         "-vf", "scale=-2:360", "-q:v", "4", str(dst)])


def detect_silence(src, noise_db=-35, min_dur=0.35):
    p = subprocess.run([FFMPEG, "-v", "info", "-i", str(src), "-vn", "-af",
                        f"silencedetect=noise={noise_db}dB:d={min_dur}", "-f", "null", "-"],
                       capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", p.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", p.stderr)]
    out = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else None
        out.append((s, e))
    return out


def measure_loudness(path):
    p = subprocess.run([FFMPEG, "-v", "info", "-i", str(path), "-vn", "-af", "ebur128=framelog=quiet",
                        "-f", "null", "-"], capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", p.stderr)
    return float(m[-1]) if m else None


def measure_noise_floor(wav16k):
    """Ước lượng nền ồn (dB) = phân vị 10% năng lượng các khung 50ms."""
    raw = np.fromfile(wav16k, dtype=np.int16)[22:].astype(np.float32)
    hop = 800
    n = len(raw) // hop
    if n < 5:
        return -90.0
    e = np.sqrt((raw[: n * hop].reshape(n, hop) ** 2).mean(axis=1)) + 1e-9
    return float(20 * np.log10(np.percentile(e, 10) / 32768))
