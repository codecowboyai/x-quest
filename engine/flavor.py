"""Deterministic, opt-in flavor text for existing X Quest events."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from hashlib import sha256
from pathlib import Path
from string import Formatter
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import json
import re

ROOT = Path(__file__).resolve().parents[1]
EVENTS = (
    "morning_missions", "streak_at_risk", "streak_broken", "quiet_day",
    "boss_appears", "boss_half_hp", "boss_lost", "boss_won", "level_up",
    "reply_back_big", "follower_milestone", "goal_reached", "streak_7",
)
TONES = ("fun", "motivational", "meme", "mixed", "off")
FREQUENCIES = ("every_event", "daily", "milestones_only")
EASTER_EVENTS = {"goal_reached", "streak_7"}
MILESTONE_EVENTS = {
    "boss_appears", "boss_half_hp", "boss_lost", "boss_won", "level_up",
    "reply_back_big", "follower_milestone", "goal_reached", "streak_7",
}
PLACEHOLDERS = {
    "handle", "title", "missions", "level", "nextLevel", "streak",
    "bossName", "bossHpPct", "followers", "milestone",
}
_QUIET_HOURS = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-3]):([0-5]\d)$")


def load_pool() -> dict:
    try:
        pool = json.loads((ROOT / "config/messages.json").read_text(encoding="utf-8"))
        schema = json.loads((ROOT / "skill/schema/messages.schema.json").read_text(encoding="utf-8"))
        import jsonschema
        jsonschema.Draft202012Validator(schema).validate(pool)
    except ImportError as exc:
        raise ValueError("Message-pool validation requires jsonschema.") from exc
    except (OSError, json.JSONDecodeError, jsonschema.ValidationError) as exc:
        raise ValueError("Flavor message pool failed schema validation.") from exc
    if pool["events"] != list(EVENTS):
        raise ValueError("Flavor message events do not match the supported event list.")
    ids = set()
    for row in pool["lines"]:
        if row["event"] not in EVENTS:
            raise ValueError(f"Unknown flavor event: {row['event']}")
        if row["id"] in ids:
            raise ValueError(f"Duplicate flavor message id: {row['id']}")
        ids.add(row["id"])
        fields = {name for _, name, _, _ in Formatter().parse(row["text"]) if name}
        if fields - PLACEHOLDERS:
            raise ValueError(f"Unsupported flavor placeholder: {sorted(fields - PLACEHOLDERS)[0]}")
    return pool


def default_settings() -> dict:
    return {"tone": "mixed", "frequency": "daily", "events": ["all"], "quietHours": None, "easterEggs": True}


def validate_settings(settings: dict) -> dict:
    value = {**default_settings(), **(settings or {})}
    if value["tone"] not in TONES:
        raise ValueError("Flavor tone must be fun, motivational, meme, mixed, or off.")
    if value["frequency"] not in FREQUENCIES:
        raise ValueError("Flavor frequency must be every_event, daily, or milestones_only.")
    events = value["events"]
    if not isinstance(events, list) or not events or ("all" not in events and any(item not in EVENTS for item in events)):
        raise ValueError("Flavor events must be 'all' or a non-empty list of supported events.")
    if "all" in events and len(events) != 1:
        raise ValueError("Use 'all' by itself in flavor events.")
    if value["quietHours"] is not None and not _QUIET_HOURS.fullmatch(str(value["quietHours"])):
        raise ValueError("Quiet hours must use HH:MM-HH:MM in the player's local time zone.")
    if not isinstance(value["easterEggs"], bool):
        raise ValueError("Flavor easterEggs must be on or off.")
    return value


def _local_datetime(state: dict, requested: date | datetime | str) -> datetime:
    try:
        zone_name = state.get("player", {}).get("timeZone", "UTC")
        zone = ZoneInfo(str(zone_name))
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("Flavor time zone must be a valid IANA zone.") from exc
    if isinstance(requested, datetime):
        if requested.tzinfo is not None:
            return requested.astimezone(zone)
        return requested.replace(tzinfo=zone)
    if isinstance(requested, date):
        requested_day = requested
    else:
        raw = str(requested)
        try:
            if "T" in raw:
                parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                return parsed.replace(tzinfo=zone) if parsed.tzinfo is None else parsed.astimezone(zone)
            requested_day = date.fromisoformat(raw)
        except ValueError as exc:
            raise ValueError("Flavor date must be an ISO date or timestamp.") from exc
    now = datetime.now(zone)
    if requested_day == now.date():
        return now
    return datetime.combine(requested_day, time(12, 0), tzinfo=zone)


def _quiet(state: dict, settings: dict, local: datetime) -> bool:
    period = settings.get("quietHours")
    if not period:
        return False
    match = _QUIET_HOURS.fullmatch(period)
    if not match:
        return True
    hour1, minute1, hour2, minute2 = map(int, match.groups())
    start, end = time(hour1, minute1), time(hour2, minute2)
    current = local.timetz().replace(tzinfo=None)
    if start == end:
        return False
    return start <= current < end if start < end else current >= start or current < end


def _values(state: dict, event: str, day: str) -> dict:
    player = state.get("player") or {}
    record = (state.get("dailyRecords") or {}).get(day) or {}
    missions = record.get("missions")
    if not isinstance(missions, list) and event == "morning_missions":
        from .missions import generate_missions
        missions = generate_missions(player.get("strategy", "rookie"), player.get("pace", "casual"), day, player_id=player.get("id", ""))
    missions = missions if isinstance(missions, list) else []
    boss = state.get("boss") or {}
    boss_name = boss.get("name")
    if not boss_name and boss.get("id"):
        try:
            defs = json.loads((ROOT / "config/bosses.json").read_text(encoding="utf-8"))["bosses"]
            boss_name = next((row["name"] for row in defs if row["id"] == boss["id"]), None)
        except (OSError, json.JSONDecodeError, KeyError):
            boss_name = None
    current_level = state.get("level")
    next_level = current_level + 1 if isinstance(current_level, int) and not isinstance(current_level, bool) else None
    hp = boss.get("hp")
    maximum = boss.get("maxHp")
    hp_pct = round(100 * hp / maximum) if isinstance(hp, int) and isinstance(maximum, int) and maximum > 0 else None
    snapshots = state.get("snapshots") or []
    snapshot = next((row for row in reversed(snapshots) if row.get("localDate") == day and isinstance(row.get("followers"), int) and not isinstance(row.get("followers"), bool)), None)
    followers = snapshot.get("followers") if snapshot else None
    target = player.get("followerTarget")
    goal_reached = record.get("goalReached") if event == "goal_reached" else None
    if isinstance(goal_reached, bool) or not isinstance(goal_reached, (str, int)):
        goal_reached = None
    values = {
        "handle": str(player.get("handle", "")).lstrip("@") or None,
        "title": next((str(row.get("title")) for row in missions if row.get("title")), None),
        "missions": len(missions) or None,
        "level": current_level if isinstance(current_level, int) and not isinstance(current_level, bool) else None,
        "nextLevel": next_level,
        "streak": (state.get("streak") or {}).get("current"),
        "bossName": boss_name,
        "bossHpPct": hp_pct,
        "followers": followers,
        "milestone": f"{target:,} followers" if event == "follower_milestone" and isinstance(target, int) and isinstance(followers, int) and followers >= target else goal_reached,
    }
    return {key: value for key, value in values.items() if value is not None and value != ""}


def _render(row: dict, values: dict) -> str | None:
    fields = {name for _, name, _, _ in Formatter().parse(row["text"]) if name}
    if fields - values.keys():
        return None
    try:
        result = row["text"].format_map(values)
    except (KeyError, ValueError):
        return None
    return result if not re.search(r"\bNone\b", result) else None


def _enabled(event: str, settings: dict) -> bool:
    if "all" not in settings["events"] and event not in settings["events"]:
        return False
    if settings["frequency"] == "milestones_only" and event not in MILESTONE_EVENTS:
        return False
    if event in EASTER_EVENTS and not settings["easterEggs"]:
        return False
    return True


def pick_line(event: str, state: dict, requested_date: date | datetime | str) -> str | None:
    """Select a deterministic line only for an existing event."""
    if event not in EVENTS:
        return None
    settings = validate_settings((state.get("settings") or {}).get("flavor", {}))
    if settings["tone"] == "off" or not _enabled(event, settings):
        return None
    local = _local_datetime(state, requested_date)
    if _quiet(state, settings, local):
        return None
    flavor_state = state.get("flavor") or {}
    recent = flavor_state.get("recent", [])
    day = local.date().isoformat()
    # The same event is decorated at most once per day, even when a player opens
    # several views of the same saved status.
    if any(row.get("event") == event and row.get("date") == day for row in recent):
        return None
    counts = flavor_state.get("dailyCounts", {})
    is_easter = event in EASTER_EVENTS
    if settings["frequency"] == "daily" and not is_easter and int(counts.get(day, 0)) >= 1:
        return None
    pool = load_pool()
    allowed_tones = {"fun", "motivational"} if settings["tone"] == "mixed" else {settings["tone"]}
    values = _values(state, event, day)
    cutoff = local.date() - timedelta(days=13)
    used = {row.get("id") for row in recent if _valid_recent_date(row.get("date"), cutoff, local.date())}
    candidates = [
        row for row in pool["lines"]
        if row["event"] == event and row["mode"] in {"*", state.get("player", {}).get("theme", "knight")}
        and row["tone"] in allowed_tones and row["id"] not in used and _render(row, values) is not None
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda row: row["id"])
    handle = str((state.get("player") or {}).get("handle", ""))
    digest = sha256(f"{handle}\0{day}\0{event}".encode("utf-8")).digest()
    selected = candidates[int.from_bytes(digest[:8], "big") % len(candidates)]
    text = _render(selected, values)
    recent.append({"id": selected["id"], "event": event, "date": day})
    flavor_state["recent"] = recent[-50:]
    if not is_easter:
        counts[day] = int(counts.get(day, 0)) + 1
    flavor_state["dailyCounts"] = {
        key: value for key, value in counts.items()
        if key >= (local.date() - timedelta(days=13)).isoformat()
    }
    return text


def _valid_recent_date(value, cutoff: date, today: date) -> bool:
    try:
        parsed = date.fromisoformat(str(value))
        return cutoff <= parsed <= today
    except ValueError:
        return False


def preview_lines(state: dict, requested_date: date | datetime | str, event: str | None = None, limit: int = 3) -> list[dict]:
    """Return stable preview examples without changing repetition or daily counts."""
    settings = validate_settings((state.get("settings") or {}).get("flavor", {}))
    if settings["tone"] == "off":
        return []
    pool = load_pool()
    local = _local_datetime(state, requested_date)
    events = [event] if event else [name for name in EVENTS if "all" in settings["events"] or name in settings["events"]]
    modes = {"*", (state.get("player") or {}).get("theme", "knight")}
    tones = {"fun", "motivational"} if settings["tone"] == "mixed" else {settings["tone"]}
    rendered = []
    extras = []
    for name in events:
        if name not in EVENTS or not _enabled(name, settings):
            continue
        values = _values(state, name, local.date().isoformat())
        rows = [row for row in pool["lines"] if row["event"] == name and row["mode"] in modes and row["tone"] in tones]
        eligible = []
        for row in sorted(rows, key=lambda item: item["id"]):
            text = _render(row, values)
            if text:
                eligible.append({"event": name, "id": row["id"], "tone": row["tone"], "text": text})
        if eligible:
            desired_tone = ("fun" if len(rendered) % 2 == 0 else "motivational") if settings["tone"] == "mixed" else settings["tone"]
            chosen = next((row for row in eligible if row["tone"] == desired_tone), eligible[0])
            rendered.append(chosen)
            extras.extend(row for row in eligible if row["id"] != chosen["id"])
        if len(rendered) >= limit:
            break
    while extras and len(rendered) < limit:
        desired_tone = ("fun" if len(rendered) % 2 == 0 else "motivational") if settings["tone"] == "mixed" else settings["tone"]
        index = next((i for i, row in enumerate(extras) if row["tone"] == desired_tone), 0)
        rendered.append(extras.pop(index))
    return rendered
