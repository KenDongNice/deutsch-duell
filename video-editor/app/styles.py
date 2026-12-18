"""Phong cách dựng có sẵn. Mỗi phong cách là một bộ thông số mà app dùng để tự dựng video."""

import copy
import json
import time
import uuid

from .paths import STYLES_FILE

# Kiểu phụ đề (giống CapCut): màu chữ, viền, nền
SUB_PRESETS = {
    "trang_vien_den": {"name": "Trắng viền đen", "color": "#FFFFFF", "outline_color": "#000000", "outline": 6, "box": False},
    "vang_vien_den": {"name": "Vàng viền đen", "color": "#FFE14D", "outline_color": "#000000", "outline": 6, "box": False},
    "nen_den": {"name": "Nền đen", "color": "#FFFFFF", "outline_color": "#000000", "outline": 14, "box": True, "box_opacity": 0.72},
    "nen_trang": {"name": "Nền trắng", "color": "#1E1A22", "outline_color": "#FFFFFF", "outline": 14, "box": True, "box_opacity": 0.95},
    "hong_pastel": {"name": "Hồng pastel", "color": "#FFFFFF", "outline_color": "#F49AC1", "outline": 7, "box": False},
    "vien_hong": {"name": "Viền hồng", "color": "#E2457E", "outline_color": "#FFFFFF", "outline": 6, "box": False},
    "mint": {"name": "Mint", "color": "#1E1A22", "outline_color": "#A8EBD0", "outline": 14, "box": True, "box_opacity": 0.95},
}

FONTS = [
    {"id": "bevietnam", "k": 0.655, "family": "Be Vietnam Pro", "name": "Be Vietnam Pro (mặc định)",
     "files": {"500": "BeVietnamPro-Medium.ttf", "700": "BeVietnamPro-Bold.ttf",
               "800": "BeVietnamPro-ExtraBold.ttf", "900": "BeVietnamPro-Black.ttf"}},
    {"id": "paytone", "k": 0.613, "family": "Paytone One", "name": "Paytone One (tròn, đậm)", "files": {"700": "PaytoneOne-Regular.ttf"}},
    {"id": "chakra", "k": 0.551, "family": "Chakra Petch", "name": "Chakra Petch (vuông, hiện đại)", "files": {"700": "ChakraPetch-Bold.ttf"}},
    {"id": "mali", "k": 0.471, "family": "Mali", "name": "Mali (viết tay dễ thương)", "files": {"700": "Mali-Bold.ttf"}},
    {"id": "itim", "k": 0.833, "family": "Itim", "name": "Itim (tròn mềm)", "files": {"400": "Itim-Regular.ttf"}},
    {"id": "pacifico", "k": 0.517, "family": "Pacifico", "name": "Pacifico (bay bướm)", "files": {"400": "Pacifico-Regular.ttf"}},
    {"id": "lobster", "k": 0.671, "family": "Lobster", "name": "Lobster (cổ điển)", "files": {"400": "Lobster-Regular.ttf"}},
]

WEIGHTS = {"thuong": 500, "dam": 700, "rat_dam": 800, "sieu_dam": 900}

PASTELS = ["#F7B6CF", "#C7E59A", "#A8EBD0", "#FBE3A1", "#D6C4F5", "#FFC59E", "#B5D8FA"]

# Bộ lọc màu: ffmpeg filter + CSS gần đúng để xem trước
FILTERS = {
    "goc": {"name": "Gốc", "ff": "", "css": ""},
    "sang_trong": {"name": "Sáng trong", "ff": "eq=brightness=0.05:contrast=1.04:saturation=1.08",
                   "css": "brightness(1.08) contrast(1.04) saturate(1.08)"},
    "trong_veo": {"name": "Trong veo", "ff": "eq=brightness=0.03:contrast=1.08:saturation=1.15,colorbalance=bs=0.05:bm=0.03",
                  "css": "brightness(1.04) contrast(1.08) saturate(1.15) hue-rotate(-4deg)"},
    "hong_pastel": {"name": "Hồng pastel", "ff": "eq=brightness=0.04:saturation=0.92,colorbalance=rs=0.06:rm=0.05:bh=0.03",
                    "css": "brightness(1.05) saturate(0.92) sepia(0.12) hue-rotate(-12deg)"},
    "am_ap": {"name": "Ấm áp", "ff": "eq=saturation=1.05,colorbalance=rs=0.08:rm=0.06:bs=-0.06:bm=-0.04",
              "css": "sepia(0.2) saturate(1.1)"},
    "mat_lanh": {"name": "Mát lạnh", "ff": "eq=saturation=0.95,colorbalance=bs=0.08:bm=0.06:rs=-0.04",
                 "css": "saturate(0.95) hue-rotate(10deg) brightness(1.02)"},
    "film": {"name": "Film cũ", "ff": "eq=contrast=0.92:saturation=0.8:brightness=0.02,colorbalance=rh=0.04:bs=0.05,noise=alls=6:allf=t",
             "css": "contrast(0.92) saturate(0.8) sepia(0.18)"},
    "den_trang": {"name": "Đen trắng", "ff": "hue=s=0,eq=contrast=1.08", "css": "grayscale(1) contrast(1.08)"},
}

MUSIC_MOODS = {
    "vui_tuoi": "Vui tươi",
    "em_chill": "Êm, chill",
    "soi_dong": "Sôi động",
    "nhe_nhang": "Nhẹ nhàng",
    "sang_trong": "Sang trọng",
}

RATIOS = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080), "4:5": (1080, 1350)}


def _base():
    return {
        "cut": {
            "silence": True,        # bỏ khoảng lặng
            "max_gap": 0.35,        # khoảng lặng dài hơn số giây này thì cắt
            "pad": 0.08,            # chừa lại trước/sau mỗi câu
            "fillers": True,        # bỏ tiếng đệm (ờ, à, ừm...)
            "retakes": True,        # bỏ câu nói lại (giữ lần nói cuối)
            "repeats": True,        # bỏ từ lặp (cái cái)
        },
        "speed": 1.0,
        "subtitles": {"enabled": True, "preset": "trang_vien_den", "font": "bevietnam", "weight": "rat_dam",
                      "size": 52, "y": 0.70, "max_chars": 30, "uppercase": False},
        "title": {"enabled": True, "font": "bevietnam", "weight": "sieu_dam", "size": 80, "y": 260,
                  "duration": 3.5, "color": "#FFFFFF", "accent": "#F7B6CF"},
        "labels": {"enabled": True, "font": "bevietnam", "weight": "rat_dam", "size": 42},
        "music": {"enabled": True, "mood": "vui_tuoi", "db": -20, "duck": True},
        "voice": {"db": 0.0, "denoise": False},
        "filter": "goc",
        "beauty": {"smooth": 0, "bright": 0, "sharp": 0},
        "ratio": "9:16",
        "transition": "none",
        "effect_on_hook": "none",
        "outro": {"enabled": False, "text": "bye bye!", "color": "#F7B6CF"},
        "loudness": -14.0,
    }


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


BUILTIN = [
    {"id": "talking_head", "name": "Talking head", "icon": "🎙️", "color": "#A8EBD0",
     "desc": "Nói vào camera, chia sẻ tips, hướng dẫn",
     "params": {"cut": {"max_gap": 0.3}, "subtitles": {"preset": "trang_vien_den"},
                "music": {"mood": "em_chill", "db": -24}, "effect_on_hook": "zoom_punch"}},
    {"id": "review_san_pham", "name": "Review sản phẩm", "icon": "🛍️", "color": "#F7B6CF",
     "desc": "Cầm sản phẩm nói, hoặc lồng tiếng trên cảnh quay",
     "params": {"subtitles": {"preset": "vang_vien_den"}, "music": {"mood": "vui_tuoi", "db": -21},
                "filter": "sang_trong", "outro": {"enabled": True}, "effect_on_hook": "zoom_punch"}},
    {"id": "unboxing", "name": "Unboxing", "icon": "🎁", "color": "#FBE3A1",
     "desc": "Mở hộp không lời, nhạc vui tai",
     "params": {"cut": {"silence": False, "fillers": False, "retakes": False, "repeats": False},
                "subtitles": {"enabled": False}, "music": {"mood": "soi_dong", "db": -14, "duck": False},
                "speed": 1.15, "filter": "trong_veo", "outro": {"enabled": True}}},
    {"id": "vlog", "name": "Vlog", "icon": "🌿", "color": "#D6C4F5",
     "desc": "Một ngày của tôi, cắt theo nhạc",
     "params": {"cut": {"max_gap": 0.5}, "subtitles": {"preset": "hong_pastel", "font": "mali", "weight": "dam"},
                "title": {"font": "pacifico", "weight": "thuong"}, "music": {"mood": "nhe_nhang", "db": -18},
                "filter": "am_ap", "transition": "dip"}},
    {"id": "edit_video_ai", "name": "EDIT VIDEO AI", "icon": "✂️", "color": "#F7B6CF",
     "tag": "Dành riêng cho chỉnh sửa video AI 100%",
     "desc": "Giữ nguyên lời, chỉ cắt chỗ lặp từ; tốc độ nói đều; nối các phân cảnh; nhạc nền nhẹ. Không chèn chữ.",
     "params": {"cut": {"max_gap": 0.6, "fillers": False, "retakes": False},
                "subtitles": {"enabled": False}, "title": {"enabled": False}, "labels": {"enabled": False},
                "music": {"mood": "em_chill", "db": -26}}},
    {"id": "review_toi_gian", "name": "Review tối giản", "icon": "🌿", "color": "#C7E59A",
     "desc": "Chữ trắng gọn, chú thích mảnh, dải trắng có dấu tích, chuyển cảnh mờ chồng",
     "params": {"subtitles": {"preset": "trang_vien_den", "weight": "dam", "size": 44, "outline_scale": 0.5},
                "title": {"weight": "dam", "size": 66, "accent": "#FFFFFF"},
                "labels": {"weight": "dam", "size": 36, "minimal": True},
                "music": {"mood": "sang_trong", "db": -22}, "transition": "dip"}},
]


def default_params():
    return _base()


def load_custom():
    if STYLES_FILE.exists():
        try:
            return json.loads(STYLES_FILE.read_text("utf-8"))
        except Exception:
            return []
    return []


def save_custom(items):
    STYLES_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), "utf-8")


def all_styles():
    out = []
    for s in BUILTIN:
        out.append({**s, "builtin": True, "params": _merge(_base(), s["params"])})
    for s in load_custom():
        out.append({**s, "builtin": False, "params": _merge(_base(), s.get("params", {}))})
    return out


def get_style(style_id):
    for s in all_styles():
        if s["id"] == style_id:
            return s
    return all_styles()[1]


def add_custom(name, params, desc=""):
    items = load_custom()
    sid = "custom_" + uuid.uuid4().hex[:8]
    items.append({"id": sid, "name": name, "icon": "⭐", "color": "#FFC59E",
                  "desc": desc or "Phong cách của tôi", "params": params, "created": time.time()})
    save_custom(items)
    return sid


def delete_custom(sid):
    save_custom([s for s in load_custom() if s["id"] != sid])
