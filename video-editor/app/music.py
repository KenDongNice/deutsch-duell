"""Nhạc nền tự sáng tác bằng code (không dính bản quyền). Chạy lần đầu sẽ tạo file vào thư mục music/.
Muốn dùng nhạc riêng: bỏ file .mp3/.m4a/.wav vào music/ (đặt tên vui_tuoi.mp3 để thay nhạc 'Vui tươi')."""

import wave

import numpy as np

from .paths import MUSIC
from .styles import MUSIC_MOODS

SR = 44100
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def chord(name, octave=4):
    """'C', 'Am', 'F', 'G7', 'Dm7', 'Cmaj7' -> list midi."""
    root = name[:2] if len(name) > 1 and name[1] == "#" else name[:1]
    q = name[len(root):]
    r = 12 * (octave + 1) + NOTE[root]
    if q.startswith("m") and not q.startswith("maj"):
        tones = [0, 3, 7]
        q = q[1:]
    else:
        tones = [0, 4, 7]
    if q == "7":
        tones.append(10)
    elif q == "maj7":
        tones.append(11)
    elif q == "add9":
        tones.append(14)
    return [r + t for t in tones]


def env(n, a, d, s, r):
    e = np.ones(n) * s
    a, d, r = int(a * SR), int(d * SR), int(r * SR)
    a = min(a, n)
    e[:a] = np.linspace(0, 1, a, endpoint=False) if a else e[:a]
    dd = min(d, n - a)
    if dd > 0:
        e[a:a + dd] = np.linspace(1, s, dd)
    rr = min(r, n)
    if rr > 0:
        e[n - rr:] *= np.linspace(1, 0, rr)
    return e


def saw(f, n, detune=0.0):
    t = np.arange(n) / SR
    ph = (t * f * (1 + detune)) % 1.0
    return 2 * ph - 1


def pad_note(freqs, n, bright=1200):
    x = np.zeros(n)
    t = np.arange(n) / SR
    for f in freqs:
        x += 0.5 * np.sin(2 * np.pi * f * t) + 0.18 * np.sin(2 * np.pi * 2 * f * t + 0.3) + 0.08 * np.sin(2 * np.pi * 3 * f * t)
        x += 0.06 * (saw(f, n, 0.003) + saw(f, n, -0.003))
    return x * env(n, 0.35, 0.4, 0.8, 0.5) / max(1, len(freqs))


def pluck(f, n, decay=6.0, tone=(1.0, 0.45, 0.22, 0.1)):
    t = np.arange(n) / SR
    x = sum(a * np.sin(2 * np.pi * f * (k + 1) * t) * np.exp(-t * decay * (1 + k * 0.7)) for k, a in enumerate(tone))
    return x * env(n, 0.004, 0.05, 1.0, 0.02)


def kick(n):
    t = np.arange(n) / SR
    f = 50 + 90 * np.exp(-t * 35)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-t * 9)


def hat(n, rng):
    t = np.arange(n) / SR
    x = rng.standard_normal(n)
    x = x - np.concatenate([[0], x[:-1]])  # thông cao thô
    return x * np.exp(-t * 60) * 0.25


def clap(n, rng):
    t = np.arange(n) / SR
    x = rng.standard_normal(n)
    return x * np.exp(-t * 22) * 0.35


MOODS = {
    "vui_tuoi": {"bpm": 116, "prog": ["C", "G", "Am", "F"], "drums": "pop", "arp": True, "pad": 0.5, "bass": True, "oct": 5},
    "em_chill": {"bpm": 82, "prog": ["Fmaj7", "Em7", "Dm7", "Cmaj7"], "drums": "lofi", "arp": True, "pad": 0.7, "bass": True, "oct": 4},
    "soi_dong": {"bpm": 124, "prog": ["Am", "F", "C", "G"], "drums": "four", "arp": True, "pad": 0.4, "bass": True, "oct": 5},
    "nhe_nhang": {"bpm": 90, "prog": ["D", "A", "Bm", "G"], "drums": None, "arp": True, "pad": 0.8, "bass": False, "oct": 5},
    "sang_trong": {"bpm": 96, "prog": ["Am7", "Dm7", "G7", "Cmaj7"], "drums": "soft", "arp": False, "pad": 0.9, "bass": True, "oct": 4},
}


def compose(mood, bars=16, seed=7):
    cfg = MOODS[mood]
    rng = np.random.default_rng(seed)
    beat = 60.0 / cfg["bpm"]
    bar = 4 * beat
    total = int(bars * bar * SR)
    out = np.zeros((total, 2))

    def add(x, start, pan=0.0, gain=1.0):
        i = int(start * SR)
        if i >= total:
            return
        x = x[: total - i] * gain
        out[i:i + len(x), 0] += x * (1 - pan) ** 0.5 if pan > 0 else x
        out[i:i + len(x), 1] += x * (1 + pan) ** 0.5 if pan < 0 else x

    for b in range(bars):
        cname = cfg["prog"][b % len(cfg["prog"])]
        notes = chord(cname, cfg["oct"] - 1)
        t0 = b * bar
        add(pad_note([hz(m) for m in notes], int(bar * SR * 1.05)), t0, gain=cfg["pad"] * 0.55)
        if cfg["bass"]:
            root = hz(notes[0] - 12)
            for k in range(4 if cfg["drums"] in ("four", "pop") else 2):
                step = bar / (4 if cfg["drums"] in ("four", "pop") else 2)
                add(pluck(root, int(step * SR), decay=3.5, tone=(1, 0.3, 0.1)), t0 + k * step, gain=0.5)
        if cfg["arp"]:
            seq = chord(cname, cfg["oct"])
            seq = seq + [seq[1] + 12 if len(seq) > 1 else seq[0] + 12]
            pattern = [0, 1, 2, 3, 2, 1, 2, 3] if b % 2 == 0 else [0, 2, 1, 3, 0, 2, 3, 1]
            step = bar / 8
            for k, pi in enumerate(pattern):
                if mood == "nhe_nhang" and k % 2:
                    continue
                f = hz(seq[pi % len(seq)])
                add(pluck(f, int(step * SR * 2.5), decay=5 if mood != "em_chill" else 3), t0 + k * step,
                    pan=0.35 if k % 2 else -0.35, gain=0.22)
        d = cfg["drums"]
        if d and b >= 1:
            for k in range(4):
                tb = t0 + k * beat
                if d in ("four",) or (d == "pop" and k in (0, 2)) or (d in ("lofi", "soft") and k == 0):
                    add(kick(int(0.4 * SR)), tb, gain=0.9 if d != "soft" else 0.5)
                if d in ("pop", "four", "lofi") and k in (1, 3):
                    add(clap(int(0.25 * SR), rng), tb, gain=0.45 if d != "lofi" else 0.25)
                for h in range(2):
                    if d == "soft" and h == 0:
                        continue
                    add(hat(int(0.08 * SR), rng), tb + h * beat / 2, pan=0.2, gain=0.6 if h else 0.35)
    # vòng lặp mượt: tiếng đuôi tràn ra cuối được cộng vòng về đầu
    out = np.tanh(out * 1.2)
    peak = np.abs(out).max() or 1
    out = out / peak * 0.89
    return out


def write_wav(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def ensure_music(log=print):
    for mood in MUSIC_MOODS:
        if any((MUSIC / f"{mood}{ext}").exists() for ext in (".mp3", ".m4a", ".wav")):
            continue
        log(f"  Đang tạo nhạc nền '{MUSIC_MOODS[mood]}'...")
        write_wav(MUSIC / f"{mood}.wav", compose(mood))


def list_music():
    items = []
    for mood, name in MUSIC_MOODS.items():
        f = next((f"{mood}{e}" for e in (".mp3", ".m4a", ".wav") if (MUSIC / f"{mood}{e}").exists()), None)
        items.append({"id": mood, "name": name, "file": f, "builtin": True})
    known = {i["file"] for i in items}
    for p in sorted(MUSIC.iterdir()):
        if p.suffix.lower() in (".mp3", ".m4a", ".wav", ".aac", ".ogg") and p.name not in known:
            items.append({"id": "file:" + p.name, "name": p.stem, "file": p.name, "builtin": False})
    return items
