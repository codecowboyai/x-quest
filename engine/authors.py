"""Deterministic author curation and connect-post screening.

The engine never reads X. The bot supplies public candidates returned by a
planned read, and candidate excerpts remain ephemeral until the local day ends.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import re
from zoneinfo import ZoneInfo

from jsonschema import Draft202012Validator, FormatChecker

from .resources import read_text

HANDLE = re.compile(r"^@?[A-Za-z0-9_]{1,15}$")


def _schema():
    return json.loads(read_text("schemas", "author-candidate.schema.json"))


def _filters():
    return json.loads(read_text("config", "author-filters.json"))


def normalize(handle):
    value = str(handle or "").strip()
    if not HANDLE.fullmatch(value):
        raise ValueError("Author handle must be a valid X username.")
    return value if value.startswith("@") else "@" + value


def update_settings(current, checks=None, times=None, quiet_hours=None):
    result = dict(current or {})
    result.setdefault("checks", 0)
    result.setdefault("times", ["09:00", "13:00", "18:00"])
    result.setdefault("quietHours", None)
    if checks is not None:
        result["checks"] = 0 if checks == "off" else int(checks)
    if times is not None:
        values = [value.strip() for value in times.split(",") if value.strip()]
        if not 1 <= len(values) <= 3 or len(values) != len(set(values)):
            raise ValueError("Provide one to three unique author check times.")
        if any(not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value) for value in values):
            raise ValueError("Author check times must use HH:MM local time.")
        result["times"] = sorted(values)
    if quiet_hours is not None:
        if quiet_hours.lower() == "off":
            result["quietHours"] = None
        elif not re.fullmatch(
            r"(?:[01]\d|2[0-3]):[0-5]\d-(?:[01]\d|2[0-3]):[0-5]\d",
            quiet_hours,
        ):
            raise ValueError("Quiet-time window must use HH:MM-HH:MM or off.")
        else:
            result["quietHours"] = quiet_hours
    return result


def in_quiet_hours(settings, local_time):
    window = (settings or {}).get("quietHours")
    if not window:
        return False
    start, end = window.split("-")
    current = local_time.strftime("%H:%M")
    if start < end:
        return start <= current < end
    return current >= start or current < end


def format_local_time(value, zone_name):
    labels = {
        "America/Chicago": "CT", "America/New_York": "ET",
        "America/Denver": "MT", "America/Los_Angeles": "PT",
    }
    try:
        hour, minute = (int(part) for part in value.split(":"))
    except (AttributeError, ValueError):
        return str(value)
    suffix = "AM" if hour < 12 else "PM"
    twelve_hour = hour % 12 or 12
    clock = f"{twelve_hour}{f':{minute:02d}' if minute else ''} {suffix}"
    zone = labels.get(zone_name, zone_name.rsplit("/", 1)[-1].replace("_", " "))
    return f"{clock} {zone}"


def format_schedule(settings, zone_name):
    """Render configured local check times with a compact timezone label."""
    labels = {
        "America/Chicago": "CT", "America/New_York": "ET",
        "America/Denver": "MT", "America/Los_Angeles": "PT",
    }
    count = min(int((settings or {}).get("checks", 0) or 0), 3)
    times = (settings or {}).get("times", [])[:count]
    zone = labels.get(zone_name, zone_name.rsplit("/", 1)[-1].replace("_", " "))
    rendered = [format_local_time(value, zone_name).removesuffix(" " + zone) for value in times]
    if not rendered:
        return None
    return ", ".join(rendered) + f" {zone}"


def topic_matches(text, topics):
    """Require at least one tagged topic term to occur in the supplied post."""
    words = {
        token.lstrip("#")
        for token in re.findall(r"[a-z0-9+#]+", str(text or "").casefold())
    }
    words.discard("")
    ignored = {"a", "an", "and", "about", "for", "from", "in", "of", "on", "the", "to", "with"}
    ai_terms = {"openai", "genai", "aiagents", "chatgpt", "claude", "grok", "llm", "llms", "codex", "mcp"}
    for topic in topics or []:
        terms = [word.lstrip("#") for word in re.findall(r"[a-z0-9+#]+", str(topic).casefold())]
        terms = [term for term in terms if term and term not in ignored]
        if any(
            term in words
            or (term == "ai" and bool(words & ai_terms))
            or any(len(term) >= 4 and word.startswith(term[:4]) for word in words)
            for term in terms
        ):
            return True
    return False


def due_author_check(state, now=None):
    """Return the next scheduled batch window eligible at the current local time."""
    now = now or datetime.now(timezone.utc)
    zone = ZoneInfo(state["player"]["timezone"])
    local = now.astimezone(zone)
    day = local.date().isoformat()
    settings = state.get("authorSettings", {})
    count = min(settings.get("checks", 0), len(settings.get("times", [])), 3)
    if count <= 0 or in_quiet_hours(settings, local.time()):
        return None
    done = set(state.get("authorCheckDates", []))
    due = [
        (time, index)
        for index, time in enumerate(settings.get("times", [])[:count], 1)
        if local.strftime("%H:%M") >= time and f"{day}:{index}" not in done
    ]
    if not due:
        return None
    _, index = due[0]
    return f"{day}:{index}"


def tier(followers, baseline):
    if followers is None:
        return "unknown"
    scale = max(1, baseline)
    ratio = followers / scale
    if 0.3 <= ratio < 3:
        return "peer"
    if 3 <= ratio <= 30:
        return "rising"
    return "large" if ratio > 30 else "peer"


def _key(author):
    author_id = author.get("authorId")
    return ("id", str(author_id)) if author_id else (
        "handle",
        normalize(author.get("handle") or author.get("authorHandle", "")).lower(),
    )


def _time(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return parsed if parsed.tzinfo else None


def rank_candidates(state, rows, now=None):
    """Return up to 15 valid author suggestions with stable diversity ordering."""
    now = now or datetime.now(timezone.utc)
    player = state["player"]
    filters = _filters()
    existing = state.get("authors", [])
    known = {_key(row) for row in existing}
    known_handles = {normalize(row["handle"]).lower() for row in existing}
    skip = {normalize(x).lower() for x in player.get("skipList", [])}
    own = normalize(player["handle"]).lower()
    seen = set()
    buckets = {name: [] for name in ("peer", "rising", "large", "unknown")}
    valid = []
    validator = Draft202012Validator(_schema(), format_checker=FormatChecker())

    for raw in rows:
        row = dict(raw)
        try:
            validator.validate(row)
            handle = normalize(row["authorHandle"])
        except Exception:
            continue
        identity = _key(row)
        lowered = handle.lower()
        if identity in seen:
            continue
        seen.add(identity)
        if lowered == own:
            continue
        if lowered in skip or lowered in known_handles or identity in known:
            continue
        if row.get("lang", "").lower().split("-")[0] != player["lang"].lower().split("-")[0]:
            continue
        text = (row.get("excerpt") or "").casefold()
        if any(term in text for term in filters["spamTerms"]):
            continue
        recent = _time(row.get("recentPostAt"))
        if recent and (now - recent > timedelta(days=14) or recent > now + timedelta(minutes=5)):
            continue
        if not row.get("matchedTopics"):
            continue
        if not topic_matches(row.get("excerpt"), row.get("matchedTopics")):
            continue
        author_tier = tier(row.get("authorFollowers"), player["followers"])
        metrics = row.get("metrics")
        reply_rate = (
            metrics.get("reply") / max(
                1, row.get("authorFollowers") or player["followers"] or 1
            )
            if metrics and isinstance(metrics.get("reply"), int)
            else None
        )
        age_hours = (
            max(0, (now - recent).total_seconds() / 3600) if recent else 10_000
        )
        result = {
            "handle": handle,
            "authorId": row.get("authorId"),
            "followers": row.get("authorFollowers"),
            "tier": author_tier,
            "topics": sorted(set(row["matchedTopics"]), key=str.casefold),
            "source": "suggested",
            "recentPostAt": row.get("recentPostAt"),
            "lastSeenPostId": row.get("recentPostId"),
            "recentPostId": row.get("recentPostId"),
            "excerpt": row.get("excerpt"),
            "matchedTopics": row.get("matchedTopics", []),
            "reason": f"Matches {', '.join(row['matchedTopics'])}"
            + ("; active in the last 14 days" if recent else "; activity unknown"),
            "_score": (
                -len(set(t.casefold() for t in row["matchedTopics"])),
                -(recent is not None),
                -(reply_rate is not None),
                -(round(reply_rate, 8) if reply_rate is not None else 0),
                age_hours,
                lowered,
            ),
        }
        buckets[author_tier].append(result)

    for rows_in_tier in buckets.values():
        rows_in_tier.sort(key=lambda row: row["_score"])
    # A 12-person list aims at 5 peers, 5 rising authors, and 2 large authors.
    targets = ("peer", "rising", "large", "peer", "rising", "large",
               "peer", "rising", "large", "peer", "rising", "peer")
    for index, wanted in enumerate(targets):
        candidate = buckets[wanted].pop(0) if buckets[wanted] else None
        if candidate is None and buckets["unknown"]:
            candidate = buckets["unknown"].pop(0)
        if candidate is None:
            for fallback in ("peer", "rising", "large", "unknown"):
                if buckets[fallback]:
                    candidate = buckets[fallback].pop(0)
                    break
        if candidate is None:
            break
        candidate.pop("_score", None)
        valid.append(candidate)
    return valid
