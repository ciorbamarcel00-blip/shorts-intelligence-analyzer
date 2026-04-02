"""
Utility functions for the Shorts Intelligence Analyzer.
Sanitization, formatting, image processing helpers.
"""

import os
import re
import time
import unicodedata
from PIL import Image


def sanitize_filename(name, max_length=50):
    """Remove special characters and truncate for safe filenames."""
    name = unicodedata.normalize("NFKD", name)
    name = name.encode("ascii", "ignore").decode("ascii")
    name = re.sub(r"[^\w\s-]", "", name)
    name = re.sub(r"[\s]+", "_", name.strip())
    name = name.strip("_")
    return name[:max_length] if name else "untitled"


def format_timestamp(seconds):
    """Format seconds as MM:SS for log display."""
    minutes = int(seconds) // 60
    secs = int(seconds) % 60
    return f"{minutes:02d}:{secs:02d}"


def make_logger(message_queue, start_time):
    """Create a log function that sends timestamped messages to a queue."""
    def log(msg):
        elapsed = time.time() - start_time
        ts = format_timestamp(elapsed)
        message_queue.put({"type": "log", "message": f"[{ts}] {msg}"})
    return log


def resize_image(path, max_width=768):
    """Resize image to max_width keeping aspect ratio. Modifies in place."""
    try:
        img = Image.open(path)
        if img.width <= max_width:
            return path
        ratio = max_width / img.width
        new_height = int(img.height * ratio)
        img = img.resize((max_width, new_height), Image.LANCZOS)
        img.save(path, quality=85)
    except Exception:
        pass
    return path


def ensure_dir(path):
    """Create directory if it doesn't exist."""
    os.makedirs(path, exist_ok=True)
    return path
