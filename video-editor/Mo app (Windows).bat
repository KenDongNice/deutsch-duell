@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Chua co Python. Tai Python 3.10 tro len tai https://www.python.org/downloads/ ^(nho tick "Add Python to PATH"^)
  pause
  exit /b
)
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo Dang cai ffmpeg...
  winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
  echo Cai xong ffmpeg. Hay dong cua so nay va mo lai file nay mot lan nua.
  pause
  exit /b
)
if not exist .venv (
  echo Lan dau chay: dang cai thu vien, mat vai phut...
  python -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install -q --upgrade pip
pip install -q -r requirements.txt
python run.py
pause
