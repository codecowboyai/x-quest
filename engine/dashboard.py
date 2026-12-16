"""Render the X Quest dashboard as a self-contained HTML document."""

from __future__ import annotations

import base64
import json
from datetime import date, datetime
from pathlib import Path

from .resources import read_bytes, read_text
from .ranks import title

def _asset_files() -> dict[str, bytes]:
    """Return existing optimized WebP artwork packaged with the engine."""
    inventory = json.loads(read_text("graphics", "assets", "inventory.json"))
    result = {}
    for item in inventory:
        source = Path(item["path"])
        if source.suffix.lower() != ".png":
            continue
        if source.as_posix() in {"backgrounds/knight-report.png", "backgrounds/knight-share.png"}:
            continue
        target = source.with_suffix(".webp")
        result[str(target)] = read_bytes("graphics", "assets", *target.parts)
    if any(len(value) > 40 * 1024 for value in result.values()) or sum(map(len, result.values())) > 150 * 1024:
        raise ValueError("Dashboard artwork exceeds its size budget.")
    return result


def write(state: dict, html_path: str | Path) -> Path:
    """Write only the self-contained dashboard HTML file."""
    html_path = Path(html_path).expanduser()
    html_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.write_text(render(state), encoding="utf-8")
    return html_path


def _safe_json(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    ).replace(">", "\\u003e").replace("&", "\\u0026")



def _map_nodes(state: dict, today: date) -> list[dict]:
    daily = state.get("daily") or {}
    day_num = max(1, min(30, int((state.get("challenge") or {}).get("day", 1))))
    keys = [1, 5, 10, 15, 20, 25, 30]
    nodes = []
    for index, day_num_mark in enumerate(keys):
        completed = any(
            int((date.fromisoformat(day) - date.fromisoformat((state.get("challenge") or {}).get("startedOn", today.isoformat()))).days) + 1 == day_num_mark
            and isinstance(row, dict) and row.get("status") in {"verified", "rest"}
            for day, row in daily.items()
        )
        node_state = "cleared" if completed or day_num_mark < day_num else "current" if day_num_mark == day_num else "future"
        nodes.append({
            "x": [140, 800, 320, 760, 360, 850, 520][index],
            "y": [145, 330, 520, 710, 900, 1085, 1250][index],
            "state": node_state,
            "day": day_num_mark,
            "label": f"Day {day_num_mark}",
        })
    return nodes


def _payload(state: dict) -> dict:
    player = state.get("player") or {}
    challenge = state.get("challenge") or {}
    zone_today = datetime.now().astimezone().date()
    try:
        from zoneinfo import ZoneInfo

        zone_today = datetime.now(ZoneInfo(player["timezone"])).date()
    except (KeyError, ValueError):
        pass
    today = zone_today.isoformat()
    daily = state.get("daily") or {}
    today_row = daily.get(today) or {}
    quest = today_row.get("quest") or state.get("quest") or {}
    if not isinstance(quest, dict):
        quest = {}
    else:
        quest = dict(quest)
    status = today_row.get("status") or quest.get("status") or "assigned"
    if status == "rest":
        quest = {"title": "A planned rest day", "brief": "Take a breather. Your streak is protected.", "status": "rest", "xp": 0}
    elif status == "missed":
        quest = {"title": "Yesterday's quest was missed", "brief": "Your next useful move can start today.", "status": "missed", "xp": 0}
    elif status in {"done-pending", "verified", "self-reported"}:
        quest["status"] = status
    elif not quest:
        quest = {"title": "Your quest is being prepared", "brief": "Sync to find a fresh conversation and receive today's one useful move.", "status": "target-needed", "xp": 0}
    quest.setdefault("status", status)
    if status in {"assigned", "done-pending", "verified"}:
        quest["xp"] = int(today_row.get("xp") or quest.get("xp") or 20)
    elif status == "self-reported":
        quest["xp"] = int(today_row.get("xp") or quest.get("xp") or 10)
    else:
        quest["xp"] = 0
    quest["effort"] = quest.get("effort") or player.get("minutes") or "5–10"
    target = quest.get("target") or {}
    # Keep only action-ready public fields. Never serialize platform ids or
    # candidate excerpts into a local dashboard.
    safe_target = {}
    if target.get("source") in {"connect", "author", "approved_author", "topic", "follow_up", "follow-up", "fallback"}:
        safe_target["source"] = target["source"]
    handle = target.get("authorHandle")
    if isinstance(handle, str) and handle.strip():
        safe_target["authorHandle"] = handle[:64]
    post_url = target.get("url") or target.get("postUrl")
    if not post_url and target.get("postId"):
        post_url = f"https://x.com/i/status/{target['postId']}"
    if isinstance(post_url, str) and post_url.startswith("https://x.com/"):
        safe_target["url"] = post_url[:300]
    quest["target"] = safe_target
    quest.pop("excerpt", None)
    quest.pop("evidence", None)
    quest.pop("angle", None) if not isinstance(quest.get("angle"), str) else None
    mission_types = json.loads(read_text("config", "missions.json"))["types"]
    if status == "assigned" and mission_types.get(quest.get("type"), {}).get("target") and not target:
        quest["status"] = "target-needed"
    source = str(target.get("source") or "").lower()
    quest["whyItFits"] = {
        "connect": "A fresh connect post gives you a relevant opening for a real conversation.",
        "author": "This post is from an author you approved for your radar.",
        "follow-up": "A previous conversation has a natural next question.",
        "topic": "This conversation matches one of your chosen topics.",
    }.get(source, "A small, relevant action is easier to build on.")
    level = max(1, int(state.get("level", 1)))
    xp = max(0, int(state.get("xp", 0)))
    thresholds = json.loads(read_text("config", "ranks.json"))["thresholds"]
    current_threshold = thresholds[level - 1] if level <= len(thresholds) else thresholds[-1] + (level - len(thresholds)) * 200
    next_threshold = thresholds[level] if level < len(thresholds) else current_threshold + 200
    xp_today = sum(
        int(row.get("xp", 0) or 0)
        for day, row in daily.items()
        if day == today and isinstance(row, dict) and row.get("status") == "verified"
    )
    snapshots = sorted(state.get("snapshots") or [], key=lambda row: row.get("observedAt") or "")
    followers = snapshots[-1].get("followers") if snapshots else None
    baseline = player.get("followers")
    goal = player.get("goal")
    as_of = snapshots[-1].get("observedAt") if snapshots else None
    from .achievements import badge_state

    badge_catalog = badge_state(state)
    authored = [row for row in (state.get("authors") or []) if isinstance(row, dict)]
    tiers = {}
    for row in authored:
        tier = str(row.get("tier") or "standard").title()
        tiers[tier] = tiers.get(tier, 0) + 1
    tier_text = " · ".join(f"{name} {count}" for name, count in sorted(tiers.items()))
    settings = state.get("authorSettings") or {}
    checks_on = bool(settings.get("checks", 0))
    schedule = ", ".join(settings.get("times", [])[: settings.get("checks", 0)])
    latest_share = state.get("latestShare") or {}
    share = {"text": latest_share.get("text"), "createdOn": latest_share.get("createdOn"), "alt": "X Quest share card"}
    read_usage = state.get("readUsage") or {}
    day_usage = read_usage.get(today) or {}
    used_today = day_usage.get("used")
    if not isinstance(used_today, int):
        used_today = sum(1 for row in state.get("readLedger", []) if row.get("date") == today)
    pending_planned = day_usage.get("pendingPlanned")
    if not isinstance(pending_planned, int):
        pending_planned = sum(len(plan.get("reads", [])) - len(plan.get("used", [])) for plan in (state.get("readPlans") or {}).values() if plan.get("date") == today)
    kinds = day_usage.get("kinds") or {}
    verification_reserve = max(0, 4 - int(kinds.get("posts", 0)) - int(kinds.get("conversation", 0)))
    remaining_reads = remaining_minute = rate_errors = None
    current_streak = state.get("streak") or {}
    day_num = max(1, min(30, int(challenge.get("day", 1))))
    finale = day_num >= 30
    if finale:
        quest = {"title": "Your 30-day finale", "brief": "Your challenge is complete. Take a moment to see how far you came.", "status": "finale", "xp": 0, "effort": "Any pace"}
    return {
        "schemaVersion": 1,
        "asOf": datetime.now().astimezone().isoformat(),
        "localDate": today,
        "player": {"handle": player.get("handle") or "Player", "theme": "knight"},
        "progress": {"level": level, "levelTitle": title(level), "xp": xp, "xpToday": xp_today, "currentThreshold": current_threshold, "nextThreshold": next_threshold, "streak": {"current": current_streak.get("current", 0), "best": current_streak.get("best", 0), "status": current_streak.get("status", "open")}, "levelIconUrl": _data_uri(_asset_files().get(f"levels/knight/level-{min(level,5)}.webp"))},
        "quests": [quest],
        "badges": _inline_badge_art(badge_catalog),
        "stats": {"asOf": as_of, "followers": followers, "baseline": baseline, "target": goal, "milestones": challenge.get("milestones", []), "goalReached": followers is not None and goal is not None and followers >= goal},
        "sync": {"coverage": "verified" if state.get("lastSync") else "unavailable", "lastSuccessfulAt": state.get("lastSync"), "usedReads": used_today, "pendingPlanned": pending_planned, "verificationReserve": verification_reserve, "remainingReads": None, "hardLimit": int(player.get("readCap", state.get("readCap", 12)) or 12)},
        "usage": {"asOf": state.get("lastSync"), "todayCount": used_today, "dailyBudget": int(player.get("readCap", state.get("readCap", 12)) or 12), "readsLeftToday": remaining_reads, "readsLeftMinute": remaining_minute, "rateLimitErrorsToday": rate_errors},
        "latestReport": "One quest, verified only when the planned sync confirms it." if status not in {"verified", "rest", "missed"} else {"verified": "Today's quest is verified. Progress is based on the action, not raw volume.", "rest": "A planned rest day is recorded.", "missed": "A quest day was missed. Your next step starts when you're ready."}.get(status, ""),
        "authorRadar": {"count": len(authored), "tiers": tier_text or None, "enabled": checks_on, "schedule": schedule or None},
        "map": {"dayNumber": day_num, "nodes": _map_nodes(state, zone_today), "path": [[140,145],[800,330],[320,520],[760,710],[360,900],[850,1085],[520,1250]], "backgroundUrl": _data_uri(_asset_files().get("backgrounds/knight-map.webp"))},
        "shareDraft": share if isinstance(share.get("text"), str) else None,
        "synthetic": bool(state.get("demoSynthetic")),
    }


def _data_uri(content: bytes | None) -> str | None:
    return "data:image/webp;base64," + base64.b64encode(content).decode("ascii") if content else None


def _inline_badge_art(catalog):
    assets = _asset_files()
    for tile in catalog["earned"] + catalog["locked"]:
        key = str(tile.get("art", "badges/default.png")).replace("badges/meme/", "badges/")
        path = Path(key)
        if path.suffix.lower() != ".png":
            path = Path("badges/default.png")
        tile["art"] = _data_uri(assets.get(str(path.with_suffix(".webp"))))
        tile["criteria"] = tile.pop("description", "")
    return catalog


def render(state: dict) -> str:
    """Render one complete HTML page, with CSS, JavaScript and art inlined."""
    payload = _payload(state)
    template = read_text("dashboard", "index.html")
    css = read_text("dashboard", "styles.css")
    js = read_text("dashboard", "app.js")
    assets = _asset_files()
    for name, content in assets.items():
        if name.startswith("backgrounds/"):
            css = css.replace(f'url("{name}")', f'url("{_data_uri(content)}")')
    out = template.replace("/* XQ_STYLES */", "<style>" + css + "</style>")
    out = out.replace("/* XQ_DATA */", "window.X_QUEST_DATA=" + _safe_json(payload) + ";")
    out = out.replace("/* XQ_APP */", "<script>" + js + "</script>")
    if payload["synthetic"]:
        out = out.replace('<header class="topbar"', '<div class="synthetic-note">Synthetic sample data · not a player result</div><header class="topbar"')
    return out
