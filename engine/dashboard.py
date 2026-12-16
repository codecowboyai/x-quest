"""Versioned, bounded dashboard payload creation and evidence URL filtering."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import json
from pathlib import Path
from urllib.parse import urlsplit

from .achievements import config as achievement_config
from .scoring import level_for_xp
from .rendering import map_data_for_state
from .bosses import boss_status

PAYLOAD_VERSION = 1
DEFAULT_MAX_BYTES = 60_000
ROOT = Path(__file__).resolve().parents[1]


def safe_evidence_url(value: str | None) -> str | None:
    if not value or len(value) > 2048:
        return None
    try:
        parts = urlsplit(value)
        if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username or parts.password:
            return None
        if parts.scheme == "http" and parts.hostname not in {"example.com", "www.example.com"}:
            return None
        return value
    except ValueError:
        return None


def _json_bytes(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def build_payload(state: dict, local_day: str | None = None, max_bytes: int = DEFAULT_MAX_BYTES, flavor: str | None = None) -> dict:
    if max_bytes < 1024:
        raise ValueError("max_bytes must leave room for current-day data")
    records = state.get("dailyRecords", {})
    day = local_day or (max(records) if records else date.today().isoformat())
    record = records.get(day, {})
    player = state.get("player", {})
    derived_level, threshold, next_threshold = level_for_xp(int(state.get("xp", 0)))
    level = int(state.get("level", derived_level))
    if level < derived_level:
        thresholds=json.loads((ROOT/"config/levels.json").read_text(encoding="utf-8"))["thresholds"]
        threshold=thresholds[level-1] if level<=len(thresholds) else thresholds[-1]+(level-len(thresholds))*200
        next_threshold=thresholds[level] if level<len(thresholds) else threshold+200
    earned_ids = {row.get("id") for row in state.get("achievements", [])}
    badges_cfg = achievement_config()["achievements"]
    manifest=json.loads((ROOT/"graphics/assets/manifest.json").read_text(encoding="utf-8"))
    mode=player.get("theme","knight")
    level_titles=manifest.get("levelTitles",{}).get(mode,[])
    mode_text=json.loads((ROOT/"config/mode-text.json").read_text(encoding="utf-8"))["modes"].get(mode,{})
    earned=[]
    for row in state.get("achievements", []):
        badge_id=row.get("id")
        boss_art=manifest["assets"]["badges"].get(badge_id)
        relative=manifest["assets"].get("modeBadges",{}).get(mode,{}).get(badge_id) or (boss_art if boss_art else badges_cfg.get(badge_id, {}).get("art", "badges/default.png"))
        relative=relative.removeprefix("assets/")
        earned.append({**row,"name":mode_text.get("awards",{}).get(badge_id,row.get("name")),"art":f"../graphics/assets/{relative}"})
    capabilities = record.get("capabilities", {})
    locked = [
        {"id": badge_id, "name": mode_text.get("awards",{}).get(badge_id,cfg["name"]), "rarity": cfg["rarity"],
         "description": (cfg["description"] if not cfg.get("requiresCapability") or capabilities.get(cfg["requiresCapability"]) is True else "Unavailable: this X public-read signal is not verified for the current runtime."),
         "availability": ("available" if not cfg.get("requiresCapability") or capabilities.get(cfg["requiresCapability"]) is True else "unavailable"),
         "art": f"../graphics/assets/{manifest['assets'].get('modeBadges',{}).get(mode,{}).get(badge_id,cfg['art']).removeprefix('assets/')}"}
        for badge_id, cfg in badges_cfg.items() if badge_id not in earned_ids and (not cfg.get("mode") or cfg.get("mode")==mode)
    ]
    for boss_def in json.loads((ROOT/"config/bosses.json").read_text(encoding="utf-8"))["bosses"]:
        badge_id=f"boss-{boss_def['id']}"
        if badge_id not in earned_ids:
            saved_boss=state.get("boss") or {}
            rel=manifest['assets'].get('modeBossBadges',{}).get(mode,{}).get(badge_id,manifest['assets']['badges'][badge_id]).removeprefix('assets/')
            locked.append({"id":badge_id,"name":f"{boss_def['name']} Vanquisher","rarity":"legendary","description":f"Defeat {boss_def['name']} to unlock level {boss_def['level']}.","availability":"unavailable" if saved_boss.get("id")==boss_def["id"] and saved_boss.get("status")=="unavailable" else "available","art":f"../graphics/assets/{rel}"})
    budget = state.get("budget", {})
    hard_limit = int(budget.get("hardLimit", 12))
    used = int(budget.get("attempted", 0))
    missions = record.get("missions", [])[:3]
    quests = [{
        "id": m.get("id", ""),
        "title": str(m.get("title", "Quest"))[:120],
        "brief": str(m.get("brief", ""))[:300],
        "whyItFits": str(m.get("whyItFits", ""))[:240],
        "winCondition": str(m.get("winCondition", ""))[:240],
        "effort": str(m.get("effort", ""))[:24],
        "family": str(m.get("family", ""))[:40],
        "kind": m.get("kind", "core"),
        "status": m.get("status", "awaiting"),
        "xp": int(m.get("xpValue", 0)),
        "evidenceIds": list(m.get("evidenceIds", [])),
    } for m in missions]
    snapshots = sorted(state.get("snapshots", []), key=lambda row: (row.get("observedAt", ""), row.get("localDate", "")))
    snapshot_by_day = {}
    for row in snapshots:
        snapshot_by_day[row.get("localDate", "")] = row
    trend = []
    if snapshot_by_day:
        dates = sorted(day for day in snapshot_by_day if day)
        start = date.fromisoformat(dates[-1]) - timedelta(days=89)
        first = max(date.fromisoformat(dates[0]), start)
        last = date.fromisoformat(dates[-1])
        cursor = first
        while cursor <= last:
            day = cursor.isoformat()
            row = snapshot_by_day.get(day)
            trend.append({
                "localDate": day,
                "observedAt": str(row.get("observedAt", "")) if row else "",
                "followers": row.get("followers") if row and isinstance(row.get("followers"), int) else None,
                "coverage": row.get("coverage", "unavailable") if row else "unavailable",
            })
            cursor += timedelta(days=1)
    latest_snapshot = snapshots[-1] if snapshots else None
    previous_snapshot = snapshots[-2] if len(snapshots) > 1 else None
    latest_followers = latest_snapshot.get("followers") if latest_snapshot else None
    previous_followers = previous_snapshot.get("followers") if previous_snapshot else None
    evidence = []
    for item in record.get("evidence", []):
        url = safe_evidence_url(item.get("url"))
        if url:
            evidence.append({"label": str(item.get("label", "Evidence"))[:100], "url": url})

    payload = {
        "schemaVersion": PAYLOAD_VERSION,
        "asOf": datetime.now().astimezone().isoformat(timespec="seconds"),
        "localDate": day,
        "player": {
            "handle": str(player.get("handle", ""))[:32],
            "strategy": player.get("strategy", "rookie"),
            "pace": player.get("pace", "casual"),
            "theme": player.get("theme", "knight"),
        },
        "progress": {
            "level": level,
            "levelTitle": level_titles[level-1] if 0 < level <= len(level_titles) else None,
            "levelIconUrl": "../graphics/assets/"+json.loads((ROOT/"graphics/assets/manifest.json").read_text(encoding="utf-8"))["assets"]["modeLevels"][player.get("theme","knight")].get(str(level),"assets/levels/default.png").removeprefix("assets/"),
            "xp": int(state.get("xp", 0)),
            "currentThreshold": threshold,
            "nextThreshold": next_threshold,
            "streak": dict(state.get("streak", {"current": 0, "best": 0, "status": "open"})),
            "xpToday": int(record.get("xpEarned", 0)),
            "boss": boss_status(state),
        },
        "map": {**map_data_for_state(state)["map"], "backgroundUrl": "../graphics/assets/"+json.loads((ROOT/"graphics/assets/manifest.json").read_text(encoding="utf-8"))["assets"]["maps"][player.get("theme","knight")].removeprefix("assets/"), "dayNumber": len(records), "xp": int(state.get("xp",0)), "followers": latest_followers, "followerGoal": player.get("followerTarget")},
        "quests": quests,
        "badges": {"earned": earned, "locked": locked},
        "followerTrend": trend,
        "audience": {
            "followers": latest_followers if isinstance(latest_followers, int) else None,
            "observedAt": latest_snapshot.get("observedAt") if latest_snapshot else None,
            "localDate": latest_snapshot.get("localDate") if latest_snapshot else None,
            "coverage": latest_snapshot.get("coverage", "unavailable") if latest_snapshot else "unavailable",
            "changeSincePrevious": latest_followers - previous_followers if isinstance(latest_followers, int) and isinstance(previous_followers, int) else None,
        },
        "activityStats": {**{key: int(value) for key, value in record.get("activityStats", {}).items() if key in {"originalPosts", "repliesSent", "repliesReceived", "reposts", "quotes"}}, "coverage": record.get("activityStatsCoverage", record.get("coverage", "unavailable"))},
        "latestReport": str(record.get("report", ""))[:1200] or None,
        "flavor": flavor,
        "sync": {
            "coverage": record.get("coverage", "unavailable"),
            "lastSuccessfulAt": budget.get("lastSuccessAt"),
            "usedReads": used,
            "remainingReads": max(0, hard_limit - used),
            "softLimit": int(budget.get("softLimit", 8)),
            "hardLimit": hard_limit,
            "deferred": list(budget.get("deferred", []))[:20],
        },
        "evidence": evidence,
        "historyTrimmed": False,
    }
    while len(_json_bytes(payload)) > max_bytes and payload["followerTrend"]:
        payload["followerTrend"].pop(0)
        payload["historyTrimmed"] = True
    if len(_json_bytes(payload)) > max_bytes:
        for badge in payload["badges"]["locked"]:
            badge.pop("art", None)
        for badge in payload["badges"]["earned"]:
            badge.pop("art", None)
        payload["historyTrimmed"] = True
    while len(_json_bytes(payload)) > max_bytes and payload["evidence"]:
        payload["evidence"].pop()
    if len(_json_bytes(payload)) > max_bytes:
        payload["latestReport"] = (payload["latestReport"] or "")[:160]
    if len(_json_bytes(payload)) > max_bytes:
        raise ValueError("Current-day dashboard data exceeds the configured payload cap")
    return payload


def serialize_payload(payload: dict, max_bytes: int = DEFAULT_MAX_BYTES) -> bytes:
    data = _json_bytes(payload)
    if len(data) > max_bytes:
        raise ValueError(f"Dashboard payload is {len(data)} bytes; cap is {max_bytes} bytes")
    return data


def render_page(payload: dict, *, asset_base_url: str = "https://raw.githubusercontent.com/codecowboyai/x-quest/v0.5.1/graphics/assets/") -> str:
    """Build a self-contained Page document with the current payload injected inline."""
    page_data = json.loads(json.dumps(payload))
    for group in (page_data.get("badges", {}).get("earned", []), page_data.get("badges", {}).get("locked", [])):
        for badge in group:
            relative = badge.get("art", "")
            filename = relative.removeprefix("../graphics/assets/")
            local_asset = ROOT / "graphics" / "assets" / filename
            if filename and local_asset.is_file():
                badge["art"] = asset_base_url.rstrip("/") + "/" + filename
            else:
                badge.pop("art", None)
    if page_data.get("map", {}).get("backgroundUrl"):
        page_data["map"]["backgroundUrl"] = asset_base_url.rstrip("/") + "/" + page_data["map"]["backgroundUrl"].removeprefix("../graphics/assets/")
    document = (ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")
    styles = (ROOT / "dashboard" / "styles.css").read_text(encoding="utf-8")
    script = (ROOT / "dashboard" / "app.js").read_text(encoding="utf-8")
    document = document.replace('<link rel="stylesheet" href="styles.css">', f"<style>\n{styles}\n</style>")
    data_script = "<script>window.X_QUEST_DATA=" + json.dumps(page_data, ensure_ascii=False).replace("</", "<\\/") + ";</script>"
    document = document.replace('<script src="app.js" defer></script>', data_script + f"<script>\n{script}\n</script>")
    return document
