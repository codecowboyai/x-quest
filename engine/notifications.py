"""Build opt-in, deduplicated notification candidates from normalized public reads."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

MAX_WATCHLIST = 15
MAX_ALERTS_PER_CHECK = 5
MAX_PENDING_ALERTS = 30
MAX_SIGNAL_AGE_HOURS = 48


def _valid_x_url(value: str | None) -> bool:
    if not value or len(value) > 2048:
        return False
    try:
        parts = urlsplit(value)
        return (
            parts.scheme == "https"
            and parts.hostname in {"x.com", "www.x.com", "twitter.com", "www.twitter.com"}
            and not parts.username and not parts.password
        )
    except ValueError:
        return False


def _fresh(created_at: str | None, observed_at: str | None) -> bool:
    try:
        created = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
        observed = datetime.fromisoformat(str(observed_at).replace("Z", "+00:00"))
        if created.tzinfo is None or observed.tzinfo is None or created > observed:
            return False
        age = (observed - created).total_seconds()
        return 0 <= age <= MAX_SIGNAL_AGE_HOURS * 3600
    except (TypeError, ValueError):
        return False


def collect_notifications(state: dict, observation: dict) -> list[dict]:
    """Return up to five new alert candidates and record their IDs in state.

    Grok Bot adapters supply `publicSignals` only after a supported public read.
    This function does not query X, post a reply, or infer private message access.
    """
    automation = state.setdefault("automation", {})
    preferences = automation.get("notifications", {})
    signals = observation.get("publicSignals", {})
    if not isinstance(signals, dict) or signals.get("coverage") != "verified":
        return []

    ledger = automation.setdefault("alertLedger", {})
    if not isinstance(ledger, dict):
        ledger = automation["alertLedger"] = {}
    local_day = str(observation.get("localDate", ""))
    try:
        cutoff = date.fromisoformat(local_day) - timedelta(days=60)
    except ValueError:
        return []
    # Keep the retry ledger bounded while retaining enough history to prevent repeats.
    for event_id, recorded in list(ledger.items()):
        try:
            if date.fromisoformat(str(recorded).split(":", 1)[0]) < cutoff:
                ledger.pop(event_id, None)
        except ValueError:
            ledger.pop(event_id, None)
    watchlist = automation.get("authorWatchlist", [])[:MAX_WATCHLIST]
    allowed = {
        str(row.get("handle", "")).strip().lstrip("@").casefold()
        for row in watchlist
        if isinstance(row, dict) and row.get("enabled", True) and row.get("handle")
    }
    candidates: list[dict] = []
    observed_at = observation.get("observedAt")

    if preferences.get("unansweredPublicReplies") is True:
        for item in signals.get("unansweredPublicReplies", []):
            if not isinstance(item, dict) or item.get("verifiedUnanswered") is not True:
                continue
            event_id = str(item.get("id", ""))
            author = str(item.get("authorHandle", "")).strip()
            if not event_id or not author or event_id in ledger:
                continue
            if not _valid_x_url(item.get("url")) or not _fresh(item.get("createdAt"), observed_at):
                continue
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            candidates.append({
                "type": "reply_waiting", "id": event_id, "localDate": local_day,
                "authorHandle": author[:64], "authorName": str(item.get("authorName", ""))[:100],
                "text": text[:420], "createdAt": item["createdAt"], "url": item["url"],
                "whyRelevant": "A public reply is visible, and no later response from you was found in the checked thread.",
                "suggestedAngle": "Decide whether a reply would add something useful. No response is sent for you.",
            })

    if preferences.get("authorPostOpportunities") is True and allowed:
        for item in signals.get("authorPosts", []):
            if not isinstance(item, dict):
                continue
            author = str(item.get("authorHandle", "")).strip()
            handle_key = author.lstrip("@").casefold()
            event_id = str(item.get("id", ""))
            if not event_id or event_id in ledger or handle_key not in allowed:
                continue
            if not _valid_x_url(item.get("url")) or not _fresh(item.get("createdAt"), observed_at):
                continue
            text = str(item.get("text", "")).strip()
            why = str(item.get("whyRelevant", "")).strip()
            angle = str(item.get("suggestedAngle", "")).strip()
            if not text or not why or not angle:
                continue
            candidates.append({
                "type": "author_post", "id": event_id, "localDate": local_day,
                "authorHandle": author[:64], "authorName": str(item.get("authorName", ""))[:100],
                "text": text[:520], "createdAt": item["createdAt"], "url": item["url"],
                "topic": str(item.get("topic", ""))[:80],
                "whyRelevant": why[:240], "suggestedAngle": angle[:280],
            })

    # Prefer reply reminders first, then newer author posts. A Bot routine can send
    # these together as one concise digest for each opted-in check window.
    candidates.sort(key=lambda row: (row["type"] != "reply_waiting", row["createdAt"], row["id"]))
    pending_count = len(automation.get("pendingAlerts", []))
    room = max(0, MAX_PENDING_ALERTS - pending_count)
    selected = candidates[:min(MAX_ALERTS_PER_CHECK, room)]
    for row in selected:
        ledger[row["id"]] = f"{local_day}:{row['type']}"
    return selected


def acknowledge_notifications(state: dict, event_ids: list[str]) -> None:
    """Remove alerts only after the Bot confirms their digest was delivered."""
    automation = state.get("automation", {})
    pending = automation.get("pendingAlerts", [])
    acknowledged = set(event_ids)
    automation["pendingAlerts"] = [row for row in pending if row.get("id") not in acknowledged]
