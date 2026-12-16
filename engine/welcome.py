"""Welcome title card payload and deterministic local rendering."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from .resources import read_bytes
from .state import now_utc


TEXT = (
    "One specific quest per day for 30 days.\n"
    "Do it on X, mark done, and I’ll verify what I can.\n"
    "I never post for you."
)


def payload(state=None):
    return {
        "type": "welcome",
        "title": "X Quest",
        "subtitle": "30-Day Challenge",
        "text": TEXT,
        "alt": (
            "X Quest 30-day challenge title card with three award badges and the message One Quest a Day."
        ),
        "imagePath": None,
        "buttons": [
            {"label": "Start challenge", "keyword": "start X Quest"},
            {"label": "How it works", "keyword": "help"},
            {"label": "Feedback", "keyword": "feedback"},
        ],
        "facts": [
            {
                "name": "version",
                "value": "0.8.4",
                "source": "package",
                "observedAt": now_utc(),
            }
        ],
        "alreadyShown": bool(state and state.get("welcomeShown")),
    }


def render(path):
    """Render the supplied welcome art to a local 1200×675 image."""
    from PIL import Image

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    source = Image.open(BytesIO(read_bytes("graphics", "welcome.webp"))).convert(
        "RGB"
    )
    width, height = 1200, 675
    scale = max(width / source.width, height / source.height)
    size = (round(source.width * scale), round(source.height * scale))
    source = source.resize(size, Image.Resampling.LANCZOS)
    left, top = (source.width - width) // 2, (source.height - height) // 2
    source = source.crop((left, top, left + width, top + height))
    source.save(target, format="PNG", optimize=False)
    return target
