"""Public-post opportunity screening and source-aware quest ranking."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import re

from .authors import normalize
from .resources import read_text


def _filters():
    return json.loads(read_text("config", "author-filters.json"))


def connect_reason(state, row, now=None):
    """Return a stable rejection code or mark a genuine connect invitation."""
    now = now or datetime.now(timezone.utc)
    excerpt = str(row.get("excerpt") or "").casefold().replace("\u2019", "'").replace("\u2018", "'")
    if not excerpt.strip():
        return "empty-excerpt"
    try:
        created = datetime.fromisoformat(row["createdAt"].replace("Z", "+00:00"))
    except (KeyError, AttributeError, TypeError, ValueError):
        return "stale-or-invalid-time"
    if created.tzinfo is None or now - created > timedelta(hours=24) or created > now + timedelta(minutes=5):
        return "stale-or-invalid-time"
    player = state["player"]
    language = player["lang"].lower().split("-")[0]
    if str(row.get("lang") or "").lower().split("-")[0] != language:
        return "language-mismatch"
    topics = row.get("matchedTopics") or ([row["matchedTopic"]] if row.get("matchedTopic") else [])
    expected = {value.casefold() for value in player.get("topics", [])}
    if not expected.intersection(value.casefold() for value in topics):
        return "topic-mismatch"
    phrase = next(
        (value for value in _filters()["connectPhrases"].get(language, []) if value.casefold() in excerpt),
        None,
    )
    if not phrase:
        return "no-connect-intent"
    rules = _filters()
    if any(term.casefold() in excerpt for term in rules["connectSpamTerms"]):
        return "spam"
    if len(re.findall(r"(?<!\w)@[A-Za-z0-9_]{1,40}", excerpt)) >= 4:
        return "mass-tagging"
    handle = row.get("authorHandle")
    if handle:
        try:
            lowered = normalize(handle).lower()
            own = normalize(player["handle"]).lower()
            skip = {normalize(value).lower() for value in player.get("skipList", [])}
        except ValueError:
            return "invalid-handle"
        if row.get("authorId") and row["authorId"] == player.get("playerId"):
            return "own-account"
        if lowered == own:
            return "own-account"
        if lowered in skip:
            return "skipped-author"
        if lowered in {
            normalize(author["handle"]).lower()
            for author in state.get("authors", [])
            if author.get("muted")
        }:
            return "muted-author"
    row["matchedTopics"] = topics
    row["connectIntent"] = True
    row["matchedPhrase"] = phrase
    return None


def screen_connect_candidates(state, rows, now=None):
    """Filter planned search results; excerpts stay in the ephemeral pool."""
    from .quests import reject_reason

    accepted, rejected = [], []
    for row in rows:
        reason = connect_reason(state, row, now)
        if not reason:
            reason = reject_reason(state, row, "join-conversation", now)
        if reason:
            rejected.append({"postId": row.get("postId"), "reason": reason})
        else:
            row["source"] = "connect"
            accepted.append(row)
    return accepted, rejected


def rank_opportunities(state, rows, kind, now=None):
    """Apply the quest engine's deterministic source and relevance ranking."""
    from .quests import rank_candidates

    return rank_candidates(state, rows, kind, now)
