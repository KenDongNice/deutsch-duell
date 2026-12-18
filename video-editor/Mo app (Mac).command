#!/bin/bash
cd "$(dirname "$0")"
if ! command -v ffmpeg >/dev/null; then
  if command -v brew >/dev/null; then brew install ffmpeg; else
    echo "Chưa có ffmpeg. Cài Homebrew (https://brew.sh) rồi chạy: brew install ffmpeg"; read -r; exit 1; fi
fi
if [ ! -d .venv ]; then echo "Lần đầu chạy: đang cài thư viện, mất vài phút..."; python3 -m venv .venv; fi
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt
python run.py
