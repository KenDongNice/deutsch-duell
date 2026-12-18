"""Xuất video: biến bản dựng (edit) thành 1 lệnh ffmpeg."""

import os
import re
import subprocess
import unicodedata
from pathlib import Path

from . import media
from .paths import FONTS, MUSIC, load_settings
from .styles import FILTERS, FONTS as FONT_LIST, RATIOS, SUB_PRESETS, WEIGHTS
from .timeline import OUTRO_LEN, eff_speed, main_duration, subtitle_events, total_duration

FPS = 30


def ass_color(hex_, alpha=0.0):
    h = (hex_ or "#FFFFFF").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = h[0:2], h[2:4], h[4:6]
    a = int(round(max(0.0, min(1.0, alpha)) * 255))
    return f"&H{a:02X}{b}{g}{r}".upper()


def font_family(fid):
    for f in FONT_LIST:
        if f["id"] == fid:
            return f["family"]
    return "Be Vietnam Pro"


def font_k(fid):
    """libass đo cỡ chữ theo winAscent+winDescent, trình duyệt theo em: hệ số quy đổi để khớp màn xem trước."""
    for f in FONT_LIST:
        if f["id"] == fid:
            return f.get("k", 0.66)
    return 0.66


def font_weight(fid, wkey):
    w = WEIGHTS.get(wkey, 700) if isinstance(wkey, str) else int(wkey)
    for f in FONT_LIST:
        if f["id"] == fid:
            avail = sorted(int(x) for x in f["files"])
            return min(avail, key=lambda a: abs(a - w))
    return w


def ass_text(s):
    s = unicodedata.normalize("NFC", s or "")
    s = "".join(ch for ch in s if ord(ch) < 0x10000 and not (0x2600 <= ord(ch) <= 0x27BF))  # libass không vẽ emoji màu
    return s.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", "\\N").strip()


def ts(t):
    t = max(0.0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass(edit, W, H):
    sc = W / 1080.0  # cỡ chữ thiết kế theo khung rộng 1080
    sub = edit.get("subtitles", {})
    pre = SUB_PRESETS.get(sub.get("preset"), SUB_PRESETS["trang_vien_den"])
    color = sub.get("color") or pre["color"]
    oc = sub.get("outline_color") or pre["outline_color"]
    box = sub.get("box", pre["box"])
    ol = pre["outline"] * float(sub.get("outline_scale", 1.0))
    fam = font_family(sub.get("font"))
    wt = font_weight(sub.get("font"), sub.get("weight", "rat_dam"))
    fs = int(sub.get("size", 52) * sc / font_k(sub.get("font")))
    if box:
        sub_style = (f"Style: Sub,{fam},{fs},{ass_color(color)},&H000000FF,{ass_color(oc, 1 - pre.get('box_opacity', 0.75))},"
                     f"&H00000000,{wt},0,0,0,100,100,0,0,3,{ol * sc:.1f},0,5,60,60,0,1")
    else:
        sub_style = (f"Style: Sub,{fam},{fs},{ass_color(color)},&H000000FF,{ass_color(oc)},&H80000000,"
                     f"{wt},0,0,0,100,100,0,0,1,{ol * sc:.1f},{2 * sc:.1f},5,60,60,0,1")
    title = edit.get("title", {})
    tfam = font_family(title.get("font"))
    lab = edit.get("labels", {})
    lfam = font_family(lab.get("font"))
    lwt = font_weight(lab.get("font"), lab.get("weight", "rat_dam"))
    lfs = int(lab.get("size", 42) * sc / font_k(lab.get("font")))
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{sub_style}
Style: Title,{tfam},{int(100 * sc)},&H00FFFFFF,&H000000FF,&H00261B2B,&H64000000,900,0,0,0,100,100,0,0,1,{9 * sc:.1f},{4 * sc:.1f},8,40,40,0,1
Style: Label,{lfam},{lfs},&H002B1B26,&H000000FF,&H00CFB6F7,&H00000000,{lwt},0,0,0,100,100,0,0,3,{14 * sc:.1f},0,5,40,40,0,1
Style: LabelMin,{lfam},{lfs},&H00FFFFFF,&H000000FF,&H00000000,&H50000000,{lwt},0,0,0,100,100,0,0,1,{2.5 * sc:.1f},{2 * sc:.1f},5,40,40,0,1
Style: Outro,{tfam},{int(84 * sc / font_k(title.get("font")))},&H00FFFFFF,&H000000FF,&H00261B2B,&H00000000,900,0,0,0,100,100,0,0,1,{8 * sc:.1f},0,5,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    total = main_duration(edit)
    if sub.get("enabled", True):
        y = int(float(sub.get("y", 0.7)) * H)
        for s, e, txt in subtitle_events(edit):
            t = txt.upper() if sub.get("uppercase") else txt
            ev.append(f"Dialogue: 1,{ts(s)},{ts(e)},Sub,,0,0,0,,{{\\an5\\pos({W // 2},{y})}}{ass_text(t)}")
    if title.get("enabled", True) and title.get("lines"):
        parts = []
        for ln in title["lines"]:
            if not ln.get("text", "").strip():
                continue
            fid = ln.get("font") or title.get("font")
            parts.append(f"{{\\fn{font_family(fid)}\\fs{int(ln.get('size', 80) * sc / font_k(fid))}\\c{ass_color(ln.get('color', '#FFFFFF'))}"
                         f"\\b{font_weight(fid, ln.get('weight', 'sieu_dam'))}}}{ass_text(ln['text'])}")
        if parts:
            s0, e0 = float(title.get("start", 0)), float(title.get("end", 3.5))
            y = int(float(title.get("y", 260)) * H / 1920)
            anim = "\\fscx70\\fscy70\\t(0,220,\\fscx100\\fscy100)\\fad(80,220)"
            ev.append(f"Dialogue: 3,{ts(s0)},{ts(min(e0, total + 5))},Title,,0,0,0,,{{\\an8\\pos({W // 2},{y}){anim}}}" + "\\N".join(parts))
    if lab.get("enabled", True):
        for it in lab.get("items", []):
            if not it.get("text", "").strip():
                continue
            x, y = int(float(it.get("x", 0.5)) * W), int(float(it.get("y", 0.4)) * H)
            anim = "\\fscx40\\fscy40\\t(0,160,\\fscx108\\fscy108)\\t(160,260,\\fscx100\\fscy100)\\fad(0,150)"
            if lab.get("minimal"):
                ev.append(f"Dialogue: 2,{ts(it['start'])},{ts(it['end'])},LabelMin,,0,0,0,,{{\\an5\\pos({x},{y})\\fad(150,150)}}{ass_text(it['text'])}")
            else:
                ev.append(f"Dialogue: 2,{ts(it['start'])},{ts(it['end'])},Label,,0,0,0,,{{\\an5\\pos({x},{y})"
                          f"\\3c{ass_color(it.get('color', '#F7B6CF'))}{anim}}}{ass_text(it['text'])}")
    out = edit.get("outro", {})
    if out.get("enabled"):
        ev.append(f"Dialogue: 4,{ts(total)},{ts(total + OUTRO_LEN)},Outro,,0,0,0,,{{\\an5\\pos({W // 2},{H // 2})"
                  f"\\fscx60\\fscy60\\t(0,260,\\fscx100\\fscy100)}}{ass_text(out.get('text', 'bye bye!')) or 'bye bye!'}")
    return head + "\n".join(ev) + "\n"


def atempo_chain(s):
    parts = []
    while s > 2.0:
        parts.append("atempo=2.0")
        s /= 2.0
    while s < 0.5:
        parts.append("atempo=0.5")
        s /= 0.5
    if abs(s - 1.0) > 1e-3:
        parts.append(f"atempo={s:.4f}")
    return parts


def beauty_chain(b):
    out = []
    sm, br, sh = float(b.get("smooth", 0)), float(b.get("bright", 0)), float(b.get("sharp", 0))
    if sm > 0:
        out.append(f"smartblur=lr={1.0 + sm * 3:.2f}:ls={0.25 + sm * 0.75:.2f}:lt=-3")
    if br > 0:
        out.append(f"eq=brightness={br * 0.08:.3f}:gamma={1 + br * 0.15:.3f}")
    if sh > 0:
        out.append(f"unsharp=5:5:{sh * 1.4:.2f}:5:5:0")
    return out


def fit_chain(lbl_in, lbl_out, sw, sh, W, H, k):
    if sw and sh and abs(sw / sh - W / H) < 0.02:
        return [f"[{lbl_in}]scale={W}:{H}:flags=bicubic[{lbl_out}]"]
    return [
        f"[{lbl_in}]split=2[bgs{k}][fgs{k}]",
        f"[bgs{k}]scale={W // 8}:{H // 8}:force_original_aspect_ratio=increase,crop={W // 8}:{H // 8},"
        f"boxblur=6:2,scale={W}:{H},eq=brightness=-0.06[bg{k}]",
        f"[fgs{k}]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=bicubic[fg{k}]",
        f"[bg{k}][fg{k}]overlay=(W-w)/2:(H-h)/2[{lbl_out}]",
    ]


def effect_chain(eff, W, H, dur):
    if eff == "zoom_punch":
        return [f"scale={int(W * 1.14) // 2 * 2}:{int(H * 1.14) // 2 * 2},crop={W}:{H}"]
    if eff == "zoom_slow":
        n = max(1, int(dur * FPS))
        return [f"zoompan=z='1+0.12*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS}"]
    if eff == "shake":
        return [f"scale={int(W * 1.06) // 2 * 2}:{int(H * 1.06) // 2 * 2},crop={W}:{H}:x='(iw-ow)/2+14*sin(t*37)':y='(ih-oh)/2+14*cos(t*29)'"]
    return []


def music_file(m):
    if m.get("file"):
        p = MUSIC / m["file"]
        if p.exists():
            return p
    for ext in (".mp3", ".m4a", ".wav"):
        p = MUSIC / f"{m.get('mood', 'vui_tuoi')}{ext}"
        if p.exists():
            return p
    return None


def render(project, edit, out_path, pdir, progress=None):
    settings = load_settings()
    W, H = RATIOS.get(edit.get("ratio", "9:16"), (1080, 1920))
    srcs = {s["id"]: s for s in project["sources"]}
    rdir = Path(pdir) / "render"
    rdir.mkdir(exist_ok=True)
    scenes = [s for s in edit["scenes"] if s["out"] - s["in"] > 0.04 and s["src"] in srcs]
    if not scenes:
        raise RuntimeError("Video không còn cảnh nào để xuất.")
    edit = {**edit, "scenes": scenes}
    total = total_duration(edit)
    main = main_duration(edit)

    inputs, fc, concat = [], [], []
    filt = FILTERS.get(edit.get("filter", "goc"), {}).get("ff", "")
    beauty = beauty_chain(edit.get("beauty", {}))
    dip = edit.get("transition") == "dip"
    for k, sc in enumerate(scenes):
        src = srcs[sc["src"]]
        d_in = sc["out"] - sc["in"]
        sp = eff_speed(edit, sc)
        d = d_in / sp
        idx = len([x for x in inputs if x == "-i"])
        inputs += ["-ss", f"{sc['in']:.3f}", "-t", f"{d_in:.3f}", "-i", src["path"]]
        fc.append(f"[{idx}:v]setpts=(PTS-STARTPTS)/{sp:.4f},fps={FPS},tpad=stop_mode=clone:stop_duration=0.2,"
                  f"trim=duration={d:.3f},setpts=PTS-STARTPTS[raw{k}]")
        fc += fit_chain(f"raw{k}", f"fit{k}", src["width"], src["height"], W, H, k)
        chain = []
        if filt:
            chain.append(filt)
        chain += beauty
        chain += effect_chain(sc.get("effect", "none"), W, H, d)
        if dip and k > 0:
            chain.append(f"fade=t=in:st=0:d=0.15")
        if dip and k < len(scenes) - 1:
            chain.append(f"fade=t=out:st={max(0, d - 0.15):.3f}:d=0.15")
        chain += ["setsar=1", "format=yuv420p"]
        fc.append(f"[fit{k}]{','.join(chain)}[v{k}]")
        if src.get("has_audio") and not sc.get("muted"):
            a = ["asetpts=PTS-STARTPTS"] + atempo_chain(sp) + [
                "aresample=48000", "aformat=sample_fmts=fltp:channel_layouts=stereo",
                f"apad,atrim=duration={d:.3f}", "afade=t=in:d=0.015", f"afade=t=out:st={max(0, d - 0.02):.3f}:d=0.02"]
            fc.append(f"[{idx}:a]{','.join(a)}[a{k}]")
        else:
            fc.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={d:.3f},aformat=sample_fmts=fltp[a{k}]")
        concat.append(f"[v{k}][a{k}]")
    n = len(scenes)
    if edit.get("outro", {}).get("enabled"):
        col = edit["outro"].get("color", "#F7B6CF").lstrip("#")
        fc.append(f"color=c=0x{col}:s={W}x{H}:r={FPS}:d={OUTRO_LEN},format=yuv420p,setsar=1[vout_card]")
        fc.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={OUTRO_LEN},aformat=sample_fmts=fltp[aout_card]")
        concat.append("[vout_card][aout_card]")
        n += 1
    fc.append(f"{''.join(concat)}concat=n={n}:v=1:a=1[vcat][acat]")

    # lớp phủ: ảnh, sticker, video
    cur = "vcat"
    for j, ov in enumerate(edit.get("overlays", [])):
        f = Path(pdir) / "assets" / ov["file"]
        if not f.exists():
            continue
        idx = len([x for x in inputs if x == "-i"])
        s0, e0 = float(ov.get("start", 0)), float(ov.get("end", total))
        ow = max(2, int(float(ov.get("w", 0.35)) * W) // 2 * 2)
        if ov.get("kind") == "video":
            inputs += ["-i", str(f)]
            fc.append(f"[{idx}:v]scale={ow}:-2,format=yuva420p,setpts=PTS-STARTPTS+{s0:.3f}/TB[ov{j}]")
        else:
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{total:.3f}", "-i", str(f)]
            rot = float(ov.get("rot", 0))
            rf = f",rotate={rot}*PI/180:c=none:ow=rotw({rot}*PI/180):oh=roth({rot}*PI/180)" if rot else ""
            fc.append(f"[{idx}:v]scale={ow}:-2,format=yuva420p{rf}[ov{j}]")
        cx, cy = float(ov.get("x", 0.5)) * W, float(ov.get("y", 0.5)) * H
        fc.append(f"[{cur}][ov{j}]overlay=x={cx:.0f}-overlay_w/2:y={cy:.0f}-overlay_h/2:"
                  f"enable='between(t,{s0:.3f},{e0:.3f})':eof_action=pass[o{j}]")
        cur = f"o{j}"

    ass = rdir / "chu.ass"
    ass.write_text(build_ass(edit, W, H), "utf-8")
    fonts_rel = os.path.relpath(FONTS, rdir).replace("\\", "/")
    fc.append(f"[{cur}]ass=chu.ass:fontsdir='{fonts_rel}',format=yuv420p[vout]")

    # âm thanh: giọng + nhạc nền (tự hạ nhạc khi có tiếng nói) + chuẩn hoá -14 LUFS
    voice = edit.get("voice", {})
    va = [f"volume={float(voice.get('db', 0)):.1f}dB"]
    if voice.get("denoise"):
        va.append("afftdn=nf=-28:nr=14,highpass=f=80")
    fc.append(f"[acat]{','.join(va)}[voice]")
    mus = edit.get("music", {})
    mf = music_file(mus) if mus.get("enabled") else None
    final_a = "voice"
    if mf:
        idx = len([x for x in inputs if x == "-i"])
        inputs += ["-stream_loop", "-1", "-i", str(mf)]
        fc.append(f"[{idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,atrim=duration={total:.3f},"
                  f"volume={float(mus.get('db', -20)):.1f}dB,afade=t=in:d=0.5,afade=t=out:st={max(0, total - 1.5):.3f}:d=1.5[mus]")
        if mus.get("duck", True):
            fc.append("[voice]asplit=2[vm][vs]")
            fc.append("[mus][vs]sidechaincompress=threshold=0.02:ratio=5:attack=30:release=500[mduck]")
            fc.append("[vm][mduck]amix=inputs=2:duration=first:normalize=0[mix]")
        else:
            fc.append("[voice][mus]amix=inputs=2:duration=first:normalize=0[mix]")
        final_a = "mix"
    lufs = float(edit.get("loudness", -14))
    fc.append(f"[{final_a}]loudnorm=I={lufs}:TP=-1.5:LRA=11,aresample=48000[aout]")

    script = rdir / "graph.txt"
    script.write_text(";\n".join(fc), "utf-8")
    tmp = Path(out_path).with_suffix(".tmp.mp4")
    cmd = [media.FFMPEG, "-y", "-v", "error", "-progress", "pipe:1", "-nostats", *inputs,
           "-filter_complex_script", "graph.txt", "-map", "[vout]", "-map", "[aout]",
           "-c:v", "libx264", "-preset", settings.get("render_preset", "veryfast"), "-crf", str(settings.get("crf", 20)),
           "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-movflags", "+faststart", "-t", f"{total:.3f}", str(tmp.resolve())]
    proc = subprocess.Popen(cmd, cwd=rdir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace")
    for line in proc.stdout:
        m = re.match(r"out_time_(?:us|ms)=(\d+)", line.strip())
        if m and progress and total > 0:
            progress(min(0.99, int(m.group(1)) / 1e6 / total))
    err = proc.stderr.read()
    proc.wait()
    if proc.returncode != 0:
        (rdir / "loi.txt").write_text(err, "utf-8")
        raise RuntimeError("ffmpeg lỗi khi xuất video:\n" + err[-1500:])
    os.replace(tmp, out_path)
    return {"duration": total, "width": W, "height": H, "main": main}
