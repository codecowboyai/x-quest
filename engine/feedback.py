"""Build local, reviewable X Quest feedback drafts. No network operations."""
from __future__ import annotations

from datetime import date
import hashlib
import json
import platform
import re
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
_BIDI = {"\u202a", "\u202b", "\u202c", "\u202d", "\u202e", "\u2066", "\u2067", "\u2068", "\u2069"}
_URL = re.compile(r"(?i)(?<![@\w])(?:[a-z][a-z0-9+.-]*://|(?:javascript|ftp|file|data|mailto):|www\.)[^\s<>]+")
_BARE_DOMAIN = re.compile(r"(?i)(?<![@\w/:])(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/[^\s<>]*)?")
_PATH = re.compile(r"(?<![\w])(?:[A-Za-z]:\\[^\s,;]+|/(?:[^/\s:]+/)*[^\s,;]+)")
_SPACE_PATH = re.compile(r"(?<![\w])/(?:Users|home|private|opt|tmp|var|workspace)/[^\r\n]+")
_SPACE_WIN_PATH = re.compile(r"(?i)(?<![\w])[A-Z]:\\(?:Users|Temp|Windows)\\[^\r\n]+")
_HANDLE = re.compile(r"(?<!\w)@[A-Za-z0-9_]{1,15}")
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def config() -> dict:
    try:
        community = json.loads((ROOT / "config/community.json").read_text(encoding="utf-8"))
        value = community["feedback"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ValueError("Feedback configuration is missing or malformed.") from exc
    if not isinstance(value.get("maxLength"), int) or value["maxLength"] < 1:
        raise ValueError("Feedback maxLength must be a positive integer.")
    if not isinstance(value.get("categories"), list):
        raise ValueError("Feedback categories must be a list.")
    return value


def sanitize_text(value: str) -> str:
    """Normalize plain text, remove control/bidi marks, and discard unsafe URLs."""
    value = unicodedata.normalize("NFC", str(value))
    value = "".join(
        char for char in value
        if char in "\n\t" or (unicodedata.category(char)[0] != "C" and char not in _BIDI)
    )

    def keep_http(match: re.Match[str]) -> str:
        token = match.group(0)
        suffix = ""
        while token and token[-1] in ".,;!?)]}":
            suffix = token[-1] + suffix
            token = token[:-1]
        try:
            parts = urlsplit(token)
            valid = parts.scheme.lower() in {"http", "https"} and bool(parts.hostname) and not parts.username and not parts.password
        except ValueError:
            valid = False
        return (token + suffix) if valid else suffix

    value = _URL.sub(keep_http, value)
    value = _BARE_DOMAIN.sub("", value)
    value = re.sub(r"[ \t]+\n", "\n", value)
    value = re.sub(r"\n[ \t]+", "\n", value)
    return value.strip()


def _state_secrets(state: dict) -> set[str]:
    secrets: set[str] = set()

    def add(value, force: bool = False):
        if isinstance(value, str) and (len(value) >= 3 or force) and value:
            secrets.add(value)
        elif isinstance(value, int) and not isinstance(value, bool) and (value >= 100 or force):
            secrets.add(str(value))

    def visit(node):
        if isinstance(node, dict):
            for key, value in node.items():
                normalized = str(key).casefold()
                sensitive = (
                    "handle" in normalized or "text" in normalized or "url" in normalized
                    or "follower" in normalized or normalized.endswith("id")
                    or normalized in {"preview", "evidenceids", "activityitemids", "usedevidenceids"}
                )
                if sensitive:
                    if isinstance(value, list):
                        for item in value:
                            add(item, force=True)
                    else:
                        add(value, force=True)
                visit(value)
        elif isinstance(node, list):
            for item in node:
                visit(item)

    visit(state)
    for key, value in (state.get("contacts") or {}).items():
        add(key, force=True)
        add(value, force=True)
    return secrets


def redact_error_message(message: str, state: dict, extra_secrets=()) -> str:
    """Scrub personal and platform material before diagnostics are persisted or shown."""
    result = str(message)
    for secret in sorted(_state_secrets(state) | {str(x) for x in extra_secrets if x}, key=len, reverse=True):
        result = result.replace(secret, "[redacted]")
    result = _EMAIL.sub("[redacted email]", result)
    result = _URL.sub("[URL]", result)
    result = _BARE_DOMAIN.sub("[URL]", result)
    result = _HANDLE.sub("@[redacted]", result)
    result = _SPACE_PATH.sub("~/…", result)
    result = _SPACE_WIN_PATH.sub("~/…", result)
    result = _PATH.sub("~/…", result)
    result = "".join(char for char in result if char in "\n\t" or (unicodedata.category(char)[0] != "C" and char not in _BIDI))
    result = re.sub(r"\s+", " ", result).strip()
    return result[:300]


def _diagnostics(state: dict, extra_secrets=()) -> list[str]:
    error = state.get("lastCliError") or {}
    error_class = re.sub(r"[^A-Za-z0-9_.]", "", str(error.get("class") or "none recorded"))[:80] or "unknown"
    error_message = redact_error_message(str(error.get("message") or "No CLI error recorded."), state, extra_secrets)
    return [
        f"version: v{state.get('gameVersion', 'unknown')}",
        f"mode: {state.get('player', {}).get('theme', 'unknown')}",
        f"level: {state.get('level', '—')}",
        f"state schema: v{state.get('schemaVersion', 'unknown')}",
        f"OS: {platform.system()}",
        f"Python version: {platform.python_version()}",
        f"last CLI error class: {error_class}",
        f"last CLI error message: {error_message}",
    ]


def build_feedback(state: dict, category: str, text: str, *, include_diagnostics: bool = False, extra_secrets=()) -> dict:
    cfg = config()
    if category not in cfg["categories"]:
        raise ValueError(f"Feedback type must be one of: {', '.join(cfg['categories'])}.")
    cleaned = sanitize_text(text)
    if not cleaned:
        raise ValueError("Feedback text is required after removing unsafe characters and URLs.")
    if len(cleaned) > cfg["maxLength"]:
        raise ValueError(f"Feedback text exceeds the {cfg['maxLength']}-character limit.")
    prefix = f"[X Quest feedback] {category.upper()}\n"
    footer = f"\n—\nversion: v{state.get('gameVersion', 'unknown')} · mode: {state.get('player', {}).get('theme', 'unknown')} · schema: v{state.get('schemaVersion', 'unknown')}"
    message = prefix + cleaned + footer
    if include_diagnostics:
        message += "\n\nDiagnostics:\n" + "\n".join(_diagnostics(state, extra_secrets))
    if len(message) > cfg["maxLength"]:
        raise ValueError(f"Feedback message exceeds the {cfg['maxLength']}-character limit after adding its template and diagnostics.")
    issue_base = str(cfg.get("githubIssues", "")).strip()
    if not issue_base.startswith("https://"):
        raise ValueError("Feedback GitHub issue URL must use HTTPS.")
    issue_title = f"{category}: {cleaned[:60]}"
    issue_link = issue_base + "?" + urlencode({"title": issue_title, "body": message, "labels": category}, quote_via=quote, safe="")
    result = {"message": message, "issueLink": issue_link, "chars": len(message)}
    recipient_id = str(cfg.get("xUserId", "")).strip()
    if recipient_id.isdigit():
        result["dmLink"] = "https://x.com/messages/compose?" + urlencode({"recipient_id": recipient_id, "text": message}, quote_via=quote, safe="")
    return result


def add_feedback_record(state: dict, category: str, text: str, chars: int, created_on: str | None = None) -> dict:
    rows = state.setdefault("feedback", [])
    if len(rows) >= 500:
        raise ValueError("Feedback draft history is full (500 records). Export your notes before adding another draft.")
    day = created_on or date.today().isoformat()
    digest = hashlib.sha256(f"{day}\0{category}\0{len(rows)}\0{text}".encode("utf-8")).hexdigest()[:16]
    record = {
        "id": digest,
        "type": category,
        "createdOn": day,
        "chars": chars,
        "channel": "copy",
        "status": "drafted",
        "preview": text[:80],
    }
    rows.append(record)
    return record
