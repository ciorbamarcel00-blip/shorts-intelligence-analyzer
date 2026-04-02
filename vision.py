"""
Claude Vision API integration.
Sends key frames to Claude for visual analysis.
"""

import base64
import time
from pathlib import Path

import anthropic

VISION_PROMPT = (
    "You are analyzing a frame from a YouTube Shorts video for content strategy "
    "research. Describe in detail:\n"
    "(1) What appears on screen — people, text, graphics, background, colors, visual style\n"
    "(2) The visual vibe — energetic, calm, funny, dramatic, shocking, emotional\n"
    "(3) Editing elements visible — captions, text overlays, emojis, graphics, zoom effects\n"
    "(4) What is happening at this moment — action, reaction, transition, reveal\n"
    "Be structured and concise."
)

# Models to try in order
MODELS = [
    "claude-haiku-4-5-20251001",
    "claude-sonnet-4-5-20250929",
    "claude-sonnet-4-6",
]

# Cache the working model so we only discover once
_working_model = None


def validate_key(api_key):
    """Quick check if the API key is valid. Returns True/False."""
    client = anthropic.Anthropic(api_key=api_key)
    try:
        client.models.list(limit=1)
        return True
    except anthropic.AuthenticationError:
        return False
    except Exception:
        # Other errors (network etc) — assume key is ok
        return True


def _find_working_model(api_key):
    """Try each model with a tiny text request to find one that works."""
    global _working_model
    if _working_model:
        return _working_model

    client = anthropic.Anthropic(api_key=api_key)
    for model in MODELS:
        try:
            client.messages.create(
                model=model,
                max_tokens=10,
                messages=[{"role": "user", "content": "Hi"}],
            )
            _working_model = model
            return model
        except anthropic.NotFoundError:
            continue
        except anthropic.AuthenticationError:
            raise
        except Exception:
            continue

    return None


def analyze_frame(image_path, api_key, frame_type="key_frame"):
    """
    Send a single frame to Claude Vision for analysis.
    Returns the text description from Claude.
    """
    model = _find_working_model(api_key)
    if not model:
        raise RuntimeError("No working Claude model found for your API key")

    client = anthropic.Anthropic(api_key=api_key)

    image_bytes = Path(image_path).read_bytes()
    b64_image = base64.standard_b64encode(image_bytes).decode("utf-8")

    ext = Path(image_path).suffix.lower()
    media_type = "image/png" if ext == ".png" else "image/jpeg"

    message = client.messages.create(
        model=model,
        max_tokens=500,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": b64_image,
                        },
                    },
                    {
                        "type": "text",
                        "text": VISION_PROMPT,
                    },
                ],
            }
        ],
    )

    time.sleep(0.5)
    return message.content[0].text
