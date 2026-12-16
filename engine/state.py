"""Version 7 local game state, backups, validation, and v6 migration."""

from __future__ import annotations
import json, os, shutil, tempfile
from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

VERSION = "0.8.5"
SCHEMA = 7
LEGACY_STATE = Path("/workspace/x-quest/game-state.json")


def resolve_state_path(cwd=None, env=None):
    """Resolve the workspace state path, honoring override and legacy installs."""
    import os

    env = os.environ if env is None else env
    if env.get("X_QUEST_STATE"):
        return Path(env["X_QUEST_STATE"]).expanduser()
    workspace = Path.cwd() if cwd is None else Path(cwd)
    current = workspace / "x-quest" / "game-state.json"
    if current.exists():
        return current
    if legacy_state_usable(LEGACY_STATE):
        return LEGACY_STATE
    return current


def legacy_state_usable(path=None):
    """Whether a legacy workspace file is supported by this build."""
    path = LEGACY_STATE if path is None else Path(path)
    try:
        value = json.loads(path.read_text(encoding="utf8"))
    except (OSError, json.JSONDecodeError):
        return False
    version = value.get("schemaVersion") if isinstance(value, dict) else None
    if version == SCHEMA:
        return True
    if version != 6 or not isinstance(value.get("player"), dict):
        return False
    player = value["player"]
    baseline = player.get("baselineFollowers")
    if not isinstance(baseline, int):
        baseline = next(
            (row.get("followers") for row in value.get("snapshots", [])
             if isinstance(row, dict) and isinstance(row.get("followers"), int)),
            None,
        )
    return isinstance(baseline, int) and 0 <= baseline < 10_000_000


def ignored_legacy_state(cwd=None, env=None):
    env = os.environ if env is None else env
    if env.get("X_QUEST_STATE"):
        return False
    workspace = Path.cwd() if cwd is None else Path(cwd)
    current = workspace / "x-quest" / "game-state.json"
    return not current.exists() and LEGACY_STATE.exists() and not legacy_state_usable()


DEFAULT_STATE = resolve_state_path()


class StateError(ValueError):
    pass


def now_utc():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def local_day(state, instant=None):
    zone = ZoneInfo(state["player"]["timezone"])
    return (
        (instant.astimezone(zone) if instant else datetime.now(zone)).date().isoformat()
    )


def read_budget(state, day):
    """Summarize the daily read cap with a single, shared field contract."""
    row = (state.get("readUsage") or {}).get(day) or {}
    ledger = [item for item in state.get("readLedger", []) if item.get("date") == day]
    used = max(int(row.get("used", 0)), len(ledger))
    kinds = dict(row.get("kinds") or {})
    if not kinds:
        for item in ledger:
            kind = item.get("kind", "other")
            kinds[kind] = kinds.get(kind, 0) + 1
    pending = sum(
        len(plan.get("reads", [])) - len(plan.get("used", []))
        for plan in (state.get("readPlans") or {}).values()
        if plan.get("date") == day
    )
    status = (state.get("daily", {}).get(day) or {}).get("status")
    legacy_onboarding_posts = sum(
        item.get("planId") == "onboarding" and item.get("kind") == "posts"
        for item in ledger
    )
    posts_for_reserve = max(0, int(kinds.get("posts", 0)) - legacy_onboarding_posts)
    reserve = 0 if status in {"verified", "self-reported", "rest", "missed"} else max(
        0, 4 - posts_for_reserve - int(kinds.get("conversation", 0))
    )
    return {
        "used": used,
        "verificationReserveRemaining": reserve,
        "pendingPlanned": pending,
        "cap": int(state.get("player", {}).get("readCap", state.get("readCap", 12)) or 12),
    }


def validate(state):
    if not isinstance(state, dict) or state.get("schemaVersion") != SCHEMA:
        raise StateError("State schema must be version 7.")
    for key, kind in (
        ("player", dict),
        ("challenge", dict),
        ("challengeHistory", list),
        ("daily", dict),
        ("contacts", list),
        ("snapshots", list),
        ("xpLog", list),
        ("badges", list),
        ("badgeEarned", dict),
        ("streak", dict),
        ("ownPostIds", list),
        ("originalPostIds", list),
        ("repliedConversations", list),
        ("targetHistory", list),
        ("candidatePool", list),
        ("shareEvents", list),
        ("readPlans", dict),
        ("readLedger", list),
        ("readUsage", dict),
    ):
        if not isinstance(state.get(key), kind):
            raise StateError(f"State field {key} is invalid.")
    p = state["player"]
    try:
        ZoneInfo(p["timezone"])
    except (KeyError, ZoneInfoNotFoundError, ValueError) as exc:
        raise StateError("Player timezone must be a valid IANA name.") from exc
    if not isinstance(p.get("goal"), int) or p["goal"] <= p.get("followers", -1):
        raise StateError("Player goal must be above the baseline.")
    try:
        from jsonschema import Draft202012Validator, FormatChecker

        from .resources import read_text

        schema = json.loads(read_text("schemas", "game-state.schema.json"))
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(state)
    except ImportError as exc:
            raise StateError("Install jsonschema to validate X Quest state.") from exc
    except Exception as exc:
        if exc.__class__.__name__ == "ValidationError":
            raise StateError("State schema validation failed.") from exc
        if isinstance(exc, StateError):
            raise
        raise StateError("The X Quest state schema could not be loaded.") from exc
    date_values = [
        ("challenge.startedOn", state["challenge"].get("startedOn")),
        *((f"daily.{day}", day) for day in state["daily"]),
        *(
            (f"snapshot[{index}].localDate", row.get("localDate"))
            for index, row in enumerate(state["snapshots"])
        ),
        *(
            (f"readLedger[{index}].date", row.get("date"))
            for index, row in enumerate(state["readLedger"])
        ),
        *((f"readUsage.{day}", day) for day in state.get("readUsage", {})),
    ]
    for field, value in date_values:
        try:
            date.fromisoformat(value)
        except (TypeError, ValueError) as exc:
            raise StateError(f"State field {field} must be an ISO date.") from exc
    timestamp_values = [("player.baselineAt", p.get("baselineAt"))]
    timestamp_values.extend(
        (f"snapshot[{index}].observedAt", row.get("observedAt"))
        for index, row in enumerate(state["snapshots"])
    )
    timestamp_values.extend(
        (f"readLedger[{index}].usedAt", row.get("usedAt"))
        for index, row in enumerate(state["readLedger"])
    )
    if state.get("lastSync"):
        timestamp_values.append(("lastSync", state["lastSync"]))
    for field, value in timestamp_values:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (AttributeError, TypeError, ValueError) as exc:
            raise StateError(f"State field {field} must be an ISO timestamp.") from exc
        if parsed.tzinfo is None:
            raise StateError(f"State field {field} must include a timezone.")
    return state


def new_state(
    handle,
    followers,
    source,
    timezone="UTC",
    topics=None,
    minutes=15,
    goal=None,
    player_id=None,
    lang="en",
    read_cap=12,
):
    from .goals import suggestions, milestones

    options = suggestions(followers)
    if goal is None:
        if not options:
            raise StateError(
                "No valid follower goal exists below the 10,000,000 limit."
            )
        selected = options[0]
    else:
        selected = goal
    if selected <= followers or selected > 10_000_000:
        raise StateError(
            "Choose a follower goal above baseline and at most 10,000,000."
        )
    return {
        "schemaVersion": SCHEMA,
        "gameVersion": VERSION,
        "player": {
            "handle": handle if handle.startswith("@") else "@" + handle,
            "playerId": player_id,
            "playerIdKnown": bool(player_id),
            "followers": followers,
            "baselineSource": source,
            "baselineAt": now_utc(),
            "timezone": timezone,
            "topics": list(topics or ["general"]),
            "minutes": minutes,
            "lang": lang,
            "goal": selected,
            "readCap": read_cap,
            "skipList": [],
        },
        "challenge": {
            "startedOn": local_day({"player": {"timezone": timezone}}),
            "day": 1,
            "milestones": milestones(followers, selected),
            "milestoneXpAwards": [],
            "milestoneReachedTargets": [],
            "finaleShown": False,
        },
        "challengeHistory": [],
        "snapshots": [
            {
                "followers": followers,
                "observedAt": now_utc(),
                "source": source,
                "localDate": local_day({"player": {"timezone": timezone}}),
            }
        ],
        "daily": {},
        "quest": None,
        "contacts": [],
        "ownPostIds": [],
        "originalPostIds": [],
        "repliedConversations": [],
        "targetHistory": [],
        "candidatePool": [],
        "poolDate": None,
        "shareEvents": [],
        "lastQuestType": None,
        "lastSync": None,
        "streak": {"current": 0, "best": 0, "status": "open"},
        "xp": 0,
        "level": 1,
        "xpLog": [],
        "badges": [],
        "badgeEarned": {},
        "readCap": read_cap,
        "readPlans": {},
        "readLedger": [],
        "readUsage": {},
        "latestShare": None,
        "challengeCount": 1,
        "welcomeShown": True,
        "authors": [],
        "authorCandidates": [],
        "opportunityPool": [],
        "seenOpportunityIds": [],
        "authorSettings": {
            "checks": 0,
            "times": ["09:00", "13:00", "18:00"],
            "quietHours": None,
        },
        "authorCheckDates": [],
        "connectSearchDates": [],
    }


def backup(path):
    path = Path(path)
    if path.exists():
        dest = path.with_name(path.name + ".bak")
        for i in range(4, 0, -1):
            old = path.with_name(path.name + f".bak.{i}")
            new = path.with_name(path.name + f".bak.{i+1}")
            if old.exists():
                old.replace(new)
        shutil.copy2(path, dest)


def save(state, path=None):
    validate(state)
    path = resolve_state_path() if path is None else Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    backup(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".xquest-")
    try:
        with os.fdopen(fd, "w", encoding="utf8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def load(path=None):
    path = resolve_state_path() if path is None else Path(path)
    if not path.exists():
        raise StateError("No X Quest profile exists. Run `x-quest start` first.")
    try:
        state = json.loads(path.read_text(encoding="utf8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise StateError("State file is unreadable or malformed.") from exc
    original = deepcopy(state)
    if state.get("schemaVersion") == 6:
        state = migrate_v6(state, path)
    elif state.get("schemaVersion") == SCHEMA and state.get("gameVersion") != VERSION:
        state["gameVersion"] = VERSION
    ensure_quest_fields(state)
    if state != original:
        save(state, path)
    return validate(state)


def ensure_quest_fields(state):
    """Fill newer optional X Quest data with privacy-safe defaults."""
    challenge = state.get("challenge") or {}
    has_history = bool(state.get("daily") or state.get("challengeHistory"))
    state.setdefault(
        "welcomeShown",
        challenge.get("day", 1) > 1 or has_history,
    )
    state.setdefault("authors", [])
    state.setdefault("authorCandidates", [])
    state.setdefault("readUsage", {})
    state.setdefault("opportunityPool", [])
    state.setdefault("seenOpportunityIds", [])
    state.setdefault(
        "authorSettings",
        {"checks": 0, "times": ["09:00", "13:00", "18:00"], "quietHours": None},
    )
    state.setdefault("authorCheckDates", [])
    state.setdefault("connectSearchDates", [])
    aliases = {
        "first-quest": "trailhead",
        "three-days": "back-for-more",
        "four-in-seven": "steady-hand",
        "first-reply-back": "conversation-starter",
    }
    old_badges = list(state.get("badges", []))
    if old_badges:
        state["badges"] = list(dict.fromkeys(aliases.get(value, value) for value in old_badges))
    earned = state.setdefault("badgeEarned", {})
    for old, new in aliases.items():
        if old in earned:
            earned.setdefault(new, earned.pop(old))
    return state


def migrate_v6(old, path):
    """Preserve allowed progress and isolate the complete legacy file."""
    path = Path(path)
    backup(path)
    legacy = path.with_name("game-state.legacy-v6.json")
    if not legacy.exists():
        legacy.write_text(
            json.dumps(old, ensure_ascii=False, indent=2), encoding="utf8"
        )
    p = old.get("player", {})
    snaps = sorted(
        (s for s in old.get("snapshots", []) if isinstance(s.get("followers"), int)),
        key=lambda r: (r.get("localDate", ""), r.get("observedAt", "")),
    )
    followers = (
        p.get("baselineFollowers")
        if isinstance(p.get("baselineFollowers"), int)
        else (snaps[0]["followers"] if snaps else 0)
    )
    goal = int(
        p.get("followerTarget")
        or p.get("finalGoal")
        or max(followers + 5, round(followers * 1.5))
    )
    if goal <= followers:
        goal = followers + 5
    goal = min(goal, 10_000_000)
    if goal <= followers:
        raise StateError("The v6 follower baseline exceeds the X Quest goal limit.")
    source = p.get("baselineSource")
    source = source if source in {"manual", "public"} else "snapshot"
    handle = p.get("handle")
    handle = handle if isinstance(handle, str) and handle.strip(" @") else "@player"
    topics = p.get("topics")
    topics = topics[:3] if isinstance(topics, list) and topics else ["general"]
    from .goals import milestones

    state = new_state(
        handle,
        followers,
        source,
        p.get("timeZone") or "UTC",
        topics,
        15,
        goal,
        p.get("id"),
        "en",
    )
    state["snapshots"] = [
        {
            "followers": r["followers"],
            "observedAt": r.get("observedAt") or now_utc(),
            "source": "snapshot",
            "localDate": r.get("localDate") or now_utc()[:10],
        }
        for r in snaps
    ]
    if snaps:
        state["player"]["baselineAt"] = p.get("baselineAt") or snaps[0].get(
            "observedAt", now_utc()
        )
    state["xp"] = int(old.get("xp", 0))
    from .ranks import level_for_xp

    state["level"] = level_for_xp(state["xp"])
    state["xpLog"] = list(old.get("xpLog", []))
    state["streak"] = {
        "current": int((old.get("streak") or {}).get("current", 0)),
        "best": int((old.get("streak") or {}).get("best", 0)),
        "status": "open",
    }
    ids = {
        "trailhead": "first-quest",
        "back-for-more": "three-days",
        "steady-hand": "four-in-seven",
        "bridge-builder": "first-reply-back",
    }
    state["badges"] = [
        ids[x["id"]] for x in old.get("achievements", []) if x.get("id") in ids
    ]
    state["badgeEarned"] = {
        ids[item["id"]]: item.get("earnedAt", state["challenge"]["startedOn"])
        for item in old.get("achievements", [])
        if item.get("id") in ids
    }
    state["daily"] = {
        d: {
            "status": (
                "rest"
                if r.get("restDay")
                else "verified" if r.get("coverage") == "verified" else "missed"
            ),
            "questType": None,
            "date": d,
        }
        for d, r in old.get("dailyRecords", {}).items()
        if r.get("coverage") == "verified"
        or r.get("status") == "missed"
        or r.get("restDay")
    }
    state["challenge"]["milestones"] = milestones(followers, goal)
    current = snaps[-1]["followers"] if snaps else followers
    reached = [
        target for target in state["challenge"]["milestones"] if current >= target
    ]
    state["challenge"]["milestoneReachedTargets"] = reached
    state["challenge"]["milestoneXpAwards"] = [
        str(index) for index in range(min(4, len(reached)))
    ]
    state["migrationNote"] = (
        "v6 state was migrated; the original is in game-state.legacy-v6.json"
    )
    return state
