"""Chạy app: python run.py  (rồi mở http://127.0.0.1:8765)"""
import os
import sys
import threading
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PORT = int(os.environ.get("PORT", "8765"))

if __name__ == "__main__":
    import uvicorn
    print(f"\n  Xưởng Edit đang chạy: http://127.0.0.1:{PORT}\n  (Đóng cửa sổ này để tắt app)\n")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
    uvicorn.run("app.server:app", host="127.0.0.1", port=PORT, log_level="warning")
