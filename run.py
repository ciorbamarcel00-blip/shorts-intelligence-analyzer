#!/usr/bin/env python3
"""
Shorts Intelligence Analyzer — Launcher
========================================
Run this file to start the application:
    python run.py

The browser will open automatically at http://localhost:5000
"""

import os
import sys
import shutil

# Ensure the venv's bin directory is in PATH so subprocess can find ffmpeg
_project_dir = os.path.dirname(os.path.abspath(__file__))
_venv_bin = os.path.join(_project_dir, ".venv", "bin")
if os.path.isdir(_venv_bin):
    os.environ["PATH"] = _venv_bin + os.pathsep + os.environ.get("PATH", "")


def check_dependencies():
    """Check if all required Python packages and system tools are installed."""
    required = [
        ("flask", "flask"),
        ("yt_dlp", "yt-dlp"),
        ("whisper", "openai-whisper"),
        ("cv2", "opencv-python (installed via scenedetect[opencv])"),
        ("scenedetect", "scenedetect[opencv]"),
        ("librosa", "librosa"),
        ("soundfile", "soundfile"),
        ("easyocr", "easyocr"),
        ("anthropic", "anthropic"),
        ("PIL", "Pillow"),
    ]

    missing = []
    for module_name, pip_name in required:
        try:
            __import__(module_name)
        except ImportError:
            missing.append(pip_name)

    if missing:
        print()
        print("  Missing Python packages:")
        for pkg in missing:
            print(f"    - {pkg}")
        print()
        print("  Install all dependencies with:")
        print("    pip install -r requirements.txt")
        print()
        return False

    if not shutil.which("ffmpeg"):
        # Try bundled ffmpeg from imageio-ffmpeg
        try:
            import imageio_ffmpeg
            ffmpeg_path = imageio_ffmpeg.get_ffmpeg_exe()
            ffmpeg_dir = os.path.dirname(ffmpeg_path)
            os.environ["PATH"] = ffmpeg_dir + os.pathsep + os.environ.get("PATH", "")
        except Exception:
            pass

        if not shutil.which("ffmpeg"):
            print()
            print("  ffmpeg is not installed or not in your PATH.")
            print()
            print("  Install it:")
            print("    Mac:     brew install ffmpeg")
            print("    Windows: https://ffmpeg.org/download.html")
            print("    Linux:   sudo apt install ffmpeg")
            print()
            return False

    return True


def main():
    if not check_dependencies():
        sys.exit(1)

    import webbrowser
    import threading

    # Ensure we can import project modules
    project_dir = os.path.dirname(os.path.abspath(__file__))
    if project_dir not in sys.path:
        sys.path.insert(0, project_dir)

    url = "http://localhost:8080"

    def open_browser():
        import time
        time.sleep(1.5)
        webbrowser.open(url)

    threading.Thread(target=open_browser, daemon=True).start()

    print()
    print("  ◈  Shorts Intelligence Analyzer")
    print(f"  →  Running at {url}")
    print("  →  Press Ctrl+C to stop")
    print()

    from app import app
    app.run(host="127.0.0.1", port=8080, debug=False, threaded=True)


if __name__ == "__main__":
    main()
