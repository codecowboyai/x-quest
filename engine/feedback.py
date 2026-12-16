"""Privacy-limited feedback drafts that never contact X or alter game state."""

from __future__ import annotations

import re
import unicodedata

AUTHOR = "@anozerov"
TAG = "#XQuest"
KINDS = {"bug", "idea", "praise", "question"}
MAX_MESSAGE = 1000


def _clean(value: str, limit: int) -> str:
    chars = []
    for char in str(value):
        if char.isspace():
            chars.append(" ")
        elif unicodedata.category(char) not in {"Cc", "Cf", "Cs"}:
            chars.append(char)
    value = "".join(chars)
    return " ".join(value.split())[:limit].strip()


def _avoid_reserved_tokens(value: str) -> str:
    value = re.sub(re.escape(AUTHOR), "anozerov", value, flags=re.I)
    return re.sub(re.escape(TAG), "XQuest", value, flags=re.I)


def _safe_error(value: str) -> str:
    text = _avoid_reserved_tokens(_clean(value, 100))
    text = re.sub(r"https?://\S+", "[link]", text, flags=re.I)
    text = re.sub(r"(?:~?/|[A-Za-z]:\\)[^\s]+", "[path]", text)
    text = re.sub(r"(?<!\w)@[A-Za-z0-9_]{1,40}", "@user", text)
    text = re.sub(r"\b\d{5,}\b", "[id]", text)
    return text[:70]


def _truncate_words(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    shortened = text[: max(0, limit - 1)].rsplit(" ", 1)[0].rstrip()
    if not shortened:
        shortened = text[: max(0, limit - 1)]
    return shortened + "…", True


def draft(
    kind: str,
    message: str,
    state=None,
    include_diagnostics=False,
    command=None,
    error=None,
):
    if kind not in KINDS:
        raise ValueError("Feedback kind must be bug, idea, praise, or question.")
    body = _avoid_reserved_tokens(_clean(message, MAX_MESSAGE))
    if not body:
        raise ValueError("Feedback message cannot be empty.")

    details = []
    if include_diagnostics:
        if state:
            challenge = state.get("challenge", {})
            quest = state.get("quest") or {}
            details.extend(
                [
                    state.get("gameVersion", "unknown"),
                    f"day {challenge.get('day', '?')}",
                    f"streak {state.get('streak', {}).get('current', '?')}/{state.get('streak', {}).get('status', '?')}",
                    f"quest {quest.get('type', '?')}/{quest.get('status', '?')}",
                ]
            )
        safe_command = re.sub(r"[^A-Za-z0-9_-]", "", str(command or ""))[:24]
        if safe_command:
            details.append(f"cmd {safe_command}")
        safe_error = _safe_error(error or "")
        if safe_error:
            details.append(f"error {safe_error}")

    prefix = f"{AUTHOR} {TAG} feedback ({kind}): "
    suffix = f" [{'; '.join(details)}]" if details else ""
    available = max(1, 280 - len(prefix) - len(suffix))
    body, truncated = _truncate_words(body, available)
    text = prefix + body + suffix
    if len(text) > 280:
        raise ValueError("Shorten feedback to fit within 280 characters.")
    result = {
        "type": "feedback",
        "kind": kind,
        "text": text,
        "alt": f"Feedback draft ({kind}) for the X Quest author.",
        "imagePath": None,
        "hashtags": [TAG],
        "facts": [],
        "author": AUTHOR,
        "issueUrl": "https://github.com/codecowboyai/x-quest/issues/new",
    }
    if truncated:
        result["truncated"] = True
    return result
