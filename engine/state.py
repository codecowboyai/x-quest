"""Safe local state I/O. No network or platform identifiers are stored here."""

from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
from typing import Callable, Iterator
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SCHEMA_VERSION = 6
GAME_VERSION = "0.7.1"
DEFAULT_STATE_PATH = Path("/workspace/x-quest/game-state.json")
_thread_locks: dict[str, threading.RLock] = {}
_thread_locks_guard = threading.Lock()


class StateError(ValueError):
    """Raised when state is malformed or cannot be safely migrated."""


def new_state(
    player_id: str = "",
    handle: str = "",
    strategy: str = "rookie",
    pace: str = "casual",
    theme: str = "knight",
    time_zone: str = "UTC",
) -> dict:
    return {
        "schemaVersion": SCHEMA_VERSION,
        "gameVersion": GAME_VERSION,
        "automation": {
            "dailySync": {"enabled": False, "time": "09:00"},
            "schedule": {
                "morningSyncAt": "09:00",
                "eveningSyncAt": "21:00",
                "fastUpdateTimes": [],
                "timeZone": time_zone,
            },
            "notifications": {
                "unansweredPublicReplies": False,
                "authorPostOpportunities": False,
                "delivery": "evening_digest",
                "quietHours": {"start": "22:00", "end": "08:00"},
            },
            "authorWatchlist": [],
            "alertLedger": {},
            "pendingAlerts": [],
        },
        "player": {
            "id": player_id,
            "handle": handle,
            "goal": "conversations",
            "topics": [],
            "strategy": strategy,
            "pace": pace,
            "theme": theme,
            "timeZone": time_zone,
            "followerTarget": None,
            "finalGoal": None,
            "baselineFollowers": None,
            "baselineAt": None,
            "baselineSource": None,
            "goalReachedAt": None,
            "targetDate": None,
            "largeAccountThreshold": 10000,
        },
        "xp": 0,
        "level": 1,
        "boss": None,
        "settings": {"flavor": {"tone": "mixed", "frequency": "daily", "events": ["all"], "quietHours": None, "easterEggs": True}, "share": {"hashtags": ["#BuildInPublic"]}},
        "shareHistory": [],
        "flavor": {"recent": [], "dailyCounts": {}},
        "feedback": [],
        "lastCliError": None,
        "snapshots": [],
        "levels": [],
        "usageLog": [],
        "dailyRecords": {},
        "awardLedger": {},
        "achievements": [],
        "contacts": {},
        "budget": {},
        "streak": {"current": 0, "best": 0, "status": "open"},
        "dashboardPageId": None,
        "supportMessageShownAt": None,
        "supportMessageShown": False,
    }


def validate_state(state: dict) -> None:
    required = {
        "schemaVersion", "gameVersion", "player", "xp", "level", "boss", "snapshots",
        "dailyRecords", "awardLedger", "achievements", "contacts", "budget",
        "streak", "dashboardPageId", "supportMessageShown",
    }
    if not isinstance(state, dict) or not required.issubset(state):
        raise StateError("State is missing required fields.")
    if state["schemaVersion"] != SCHEMA_VERSION:
        raise StateError(f"Unsupported state schema: {state['schemaVersion']}.")
    if not isinstance(state["player"], dict) or not isinstance(state["dailyRecords"], dict):
        raise StateError("Player and dailyRecords must be objects.")
    try:
        ZoneInfo(str(state["player"].get("timeZone", "UTC")))
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise StateError(f"Unknown IANA time zone: {state['player'].get('timeZone')}") from exc
    try:
        import jsonschema
        schema_path = Path(__file__).resolve().parents[1] / "skill/schema/game-state.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker()).validate(state)
    except ImportError as exc:
        raise StateError("State schema validation requires jsonschema; install the X Quest package dependencies.") from exc
    except jsonschema.ValidationError as exc:
        location = ".".join(str(part) for part in exc.absolute_path) or "<root>"
        raise StateError(f"State schema validation failed at {location}: {exc.message}") from exc
    try:
        from .flavor import validate_settings
        validate_settings(state.get("settings", {}).get("flavor", {}))
    except ValueError as exc:
        raise StateError(str(exc)) from exc
    automation = state.get("automation", {})
    if not isinstance(automation, dict):
        raise StateError("automation must be an object.")
    watchlist = automation.get("authorWatchlist", [])
    if not isinstance(watchlist, list) or len(watchlist) > 15:
        raise StateError("authorWatchlist must contain at most 15 accounts.")
    if any(not isinstance(row, dict) or not row.get("handle") for row in watchlist):
        raise StateError("Each watchlist entry must be an account with a handle.")
    if not isinstance(automation.get("alertLedger", {}), dict):
        raise StateError("automation.alertLedger must be an object.")
    pending_alerts = automation.get("pendingAlerts", [])
    if not isinstance(pending_alerts, list) or len(pending_alerts) > 30 or any(not isinstance(row, dict) for row in pending_alerts):
        raise StateError("automation.pendingAlerts must be a bounded list of alert objects.")
    if not isinstance(state["xp"], int) or state["xp"] < 0:
        raise StateError("XP must be a non-negative integer.")
    for key in ("snapshots", "achievements"):
        if not isinstance(state[key], list):
            raise StateError(f"{key} must be a list.")
    for key in ("awardLedger", "contacts", "budget", "streak"):
        if not isinstance(state[key], dict):
            raise StateError(f"{key} must be an object.")
    if not isinstance(state.get("usageLog", []), list) or not isinstance(state.get("levels", []), list):
        raise StateError("usageLog and levels must be arrays.")


@contextmanager
def _locked(path: Path) -> Iterator[None]:
    lock_path = path.with_suffix(path.suffix + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with _thread_locks_guard:
        thread_lock = _thread_locks.setdefault(str(lock_path.resolve()), threading.RLock())
    with thread_lock:
        with lock_path.open("a+b") as lock_file:
            try:
                import fcntl
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            except ImportError:  # pragma: no cover - Windows fallback is thread-local.
                pass
            try:
                yield
            finally:
                try:
                    import fcntl
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
                except ImportError:  # pragma: no cover
                    pass


def _read(path: Path) -> dict:
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise StateError(f"Cannot read state safely: {exc}") from exc
    validate_state(state)
    return state


def load_state(path: str | Path = DEFAULT_STATE_PATH) -> dict:
    path = Path(path)
    if not path.exists():
        return new_state()
    return _read(path)


def _atomic_write(path: Path, state: dict, *, backup: bool = True) -> None:
    validate_state(state)
    path.parent.mkdir(parents=True, exist_ok=True)
    if backup and path.exists():
        _preserve_backup(path)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(state, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def save_state(state: dict, path: str | Path = DEFAULT_STATE_PATH) -> None:
    path = Path(path)
    with _locked(path):
        _atomic_write(path, deepcopy(state))


def update_state(path: str | Path, updater: Callable[[dict], dict | None]) -> dict:
    """Serialize read-modify-write so concurrent routines do not lose awards."""
    path = Path(path)
    with _locked(path):
        state = _read(path) if path.exists() else new_state()
        updated = updater(state)
        if updated is not None:
            state = updated
        _atomic_write(path, state)
        return deepcopy(state)


def migrate_state(state: dict, target_version: int = SCHEMA_VERSION) -> dict:
    """Migrate only known schemas; preserve all recognized progress fields."""
    if not isinstance(state, dict):
        raise StateError("State root must be an object.")
    version = state.get("schemaVersion", 0)
    if version == target_version == SCHEMA_VERSION:
        validate_state(state)
        return deepcopy(state)
    if version not in {0, 1, 2, 3, 4, 5} or target_version != SCHEMA_VERSION:
        raise StateError(f"No safe migration from schema {version} to {target_version}.")
    migrated = new_state()
    migrated.update(state)
    defaults = new_state()
    migrated["player"] = {**defaults["player"], **state.get("player", {})}
    migrated["streak"] = {**defaults["streak"], **state.get("streak", {})}
    for key, value in defaults.items():
        if key not in migrated:
            migrated[key] = deepcopy(value)
    migrated["schemaVersion"] = SCHEMA_VERSION
    migrated["gameVersion"] = GAME_VERSION
    migrated.setdefault("levels", [])
    migrated.setdefault("usageLog", [])
    player=migrated["player"]
    snapshots=sorted((r for r in migrated.get("snapshots",[]) if isinstance(r.get("followers"),int)),key=lambda r:(r.get("localDate",""),r.get("observedAt","")))
    if player.get("baselineFollowers") is None and snapshots:
        player["baselineFollowers"]=snapshots[0]["followers"]
        player["baselineAt"]=snapshots[0].get("observedAt")
        player["baselineSource"]="snapshot"
    target=player.get("finalGoal") or player.get("followerTarget")
    if target and not migrated["levels"] and player.get("baselineFollowers") is not None:
        from .goals import milestones
        try: migrated["levels"]=milestones(player["baselineFollowers"],target)
        except ValueError: migrated["levels"]=[]
    migrated["settings"] = {**defaults["settings"], **(state.get("settings") or {})}
    migrated["settings"]["flavor"] = {**defaults["settings"]["flavor"], **((state.get("settings") or {}).get("flavor") or {})}
    migrated["settings"]["share"] = {**defaults["settings"]["share"], **((state.get("settings") or {}).get("share") or {})}
    migrated["flavor"] = {**defaults["flavor"], **(state.get("flavor") or {})}
    if version in {0, 1}:
        from .scoring import level_for_xp
        migrated["level"] = level_for_xp(int(migrated.get("xp",0)))[0]
        migrated["boss"] = None
    automation = migrated.setdefault("automation", deepcopy(defaults["automation"]))
    automation.setdefault("dailySync", deepcopy(defaults["automation"]["dailySync"]))
    schedule = automation.setdefault("schedule", deepcopy(defaults["automation"]["schedule"]))
    if "automation" not in state or not schedule.get("timeZone"):
        schedule["timeZone"] = migrated["player"].get("timeZone", "UTC")
    validate_state(migrated)
    return migrated


def migrate_file(path: str | Path, target_version: int = SCHEMA_VERSION) -> dict:
    path = Path(path)
    with _locked(path):
        if not path.exists():
            raise StateError("Cannot migrate a missing state file.")
        if path.exists():
            stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            timestamped=path.with_name(path.name+f".bak.{stamp}")
            shutil.copy2(path,timestamped)
        _preserve_backup(path)
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise StateError(f"Cannot migrate malformed state: {exc}") from exc
        migrated = migrate_state(old, target_version)
        _atomic_write(path, migrated, backup=False)
        return migrated


def _preserve_backup(path: Path, *, generations: int = 5) -> None:
    """Keep the most recent backup plus four prior generations."""
    latest = path.with_suffix(path.suffix + ".bak")
    for index in range(generations - 1, 0, -1):
        older = path.with_suffix(path.suffix + f".bak.{index}")
        newer = path.with_suffix(path.suffix + f".bak.{index - 1}") if index > 1 else latest
        if newer.exists():
            if index == generations - 1:
                older.unlink(missing_ok=True)
            newer.replace(older)
    shutil.copy2(path, latest)
