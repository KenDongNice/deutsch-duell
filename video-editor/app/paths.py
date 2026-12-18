import json
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("XUONG_DATA", BASE / "data"))
PROJECTS = DATA / "projects"
STYLES_FILE = DATA / "styles.json"
SETTINGS_FILE = DATA / "settings.json"
FONTS = BASE / "fonts"
MUSIC = BASE / "music"
STATIC = BASE / "app" / "static"

for d in (DATA, PROJECTS, MUSIC):
    d.mkdir(parents=True, exist_ok=True)

DEFAULT_SETTINGS = {
    "whisper_model": "medium",   # tiny / base / small / medium / large-v3
    "language": "vi",
    "anthropic_api_key": "",    # để trống: chạy hoàn toàn offline
    "use_ai": True,
    "replacements": [],          # [{"from": "chữ sai", "to": "chữ đúng"}]
    "render_preset": "veryfast",
    "crf": 20,
}


def load_settings():
    s = dict(DEFAULT_SETTINGS)
    if SETTINGS_FILE.exists():
        try:
            s.update(json.loads(SETTINGS_FILE.read_text("utf-8")))
        except Exception:
            pass
    return s


def save_settings(s):
    SETTINGS_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=2), "utf-8")
