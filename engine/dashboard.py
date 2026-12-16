"""Render the Lite dashboard as a self-contained HTML document."""

from __future__ import annotations

import base64
import json
from io import BytesIO
from datetime import date, datetime, timedelta
from pathlib import Path

from .resources import read_bytes, read_text
from .ranks import title


def _data_uri(path: str) -> str:
    raw = read_bytes("graphics", "assets", *path.split("/"))
    return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")


def _safe_json(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    ).replace(">", "\\u003e").replace("&", "\\u0026")


def _follower_markers(state: dict) -> dict[str, list[str]]:
    marks: dict[str, list[str]] = {}
    for day, row in (state.get("daily") or {}).items():
        status = row.get("status")
        if status == "verified":
            marks.setdefault(day, []).append("posted")
        elif status == "rest":
            marks.setdefault(day, []).append("rested")
    return marks


def _map_nodes(state: dict, today: date) -> list[dict]:
    daily = state.get("daily") or {}
    day_num = max(1, min(30, int((state.get("challenge") or {}).get("day", 1))))
    keys = [1, 5, 10, 15, 20, 25, 30]
    nodes = []
    for index, day_num_mark in enumerate(keys):
        completed = any(
            int((date.fromisoformat(day) - date.fromisoformat((state.get("challenge") or {}).get("startedOn", today.isoformat()))).days) + 1 == day_num_mark
            and row.get("status") in {"verified", "rest"}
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
    player = state["player"]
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
    quest["target"] = target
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
        if day == today and row.get("status") == "verified"
    )
    snapshots = sorted(state.get("snapshots") or [], key=lambda row: row.get("observedAt") or "")
    followers = snapshots[-1].get("followers") if snapshots else None
    baseline = player.get("followers")
    goal = player.get("goal")
    as_of = snapshots[-1].get("observedAt") if snapshots else None
    snapshots_7 = [row for row in snapshots if row.get("localDate", "") >= (zone_today - timedelta(days=7)).isoformat()]
    gain7 = None
    projected = None
    if len(snapshots_7) >= 3:
        gain7 = (snapshots_7[-1].get("followers") - snapshots_7[0].get("followers"))
        elapsed = max(1, (date.fromisoformat(snapshots_7[-1]["localDate"]) - date.fromisoformat(snapshots_7[0]["localDate"])).days)
        if goal and gain7 > 0 and followers is not None:
            days = max(0, round((goal - followers) / (gain7 / elapsed)))
            projected = (zone_today + timedelta(days=days)).isoformat()

    from .achievements import badge_state

    badge_catalog = badge_state(state)
    for tile in badge_catalog["earned"] + badge_catalog["locked"]:
        art = tile.get("art", "badges/default.png").replace("badges/meme/", "badges/")
        try:
            tile["art"] = _data_uri(art)
        except (FileNotFoundError, OSError):
            tile["art"] = _data_uri("badges/default.png")
    for tile in badge_catalog["earned"] + badge_catalog["locked"]:
        tile["criteria"] = tile.pop("description", "")

    authored = state.get("authors") or []
    tiers = {}
    for row in authored:
        tier = str(row.get("tier") or "standard").title()
        tiers[tier] = tiers.get(tier, 0) + 1
    tier_text = " · ".join(f"{name} {count}" for name, count in sorted(tiers.items()))
    settings = state.get("authorSettings") or {}
    checks_on = bool(settings.get("checks", 0))
    latest_author = max((row.get("lastCheckedAt") for row in authored if row.get("lastCheckedAt")), default=None)
    checks = [row.get("usedAt") for row in state.get("readLedger", []) if row.get("kind") == "author-check" and row.get("usedAt")]
    latest_author = max(checks + ([latest_author] if latest_author else []), default=None)
    schedule = ", ".join(settings.get("times", [])[: settings.get("checks", 0)])
    latest_share = state.get("latestShare") or {}
    share = {"text": latest_share.get("text"), "createdOn": latest_share.get("createdOn"), "alt": "X Quest share card"}
    image_path = latest_share.get("imagePath")
    if image_path:
        candidate = Path(image_path)
        if not candidate.is_absolute():
            candidate = Path.cwd() / "output" / candidate.name
        try:
            if candidate.is_file():
                from PIL import Image

                with Image.open(candidate) as source:
                    preview = source.convert("RGB")
                    preview.thumbnail((520, 293), Image.Resampling.LANCZOS)
                    buffer = BytesIO()
                    preview.save(buffer, format="JPEG", quality=72, optimize=True)
                share["imageUrl"] = "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
        except OSError:
            pass
    ledger = state.get("readLedger") or []
    used_today = sum(1 for row in ledger if row.get("date") == today)
    remaining_reads = next((row.get("readsLeftToday") for row in reversed(ledger) if row.get("readsLeftToday") is not None), None)
    remaining_minute = next((row.get("readsLeftMinute") for row in reversed(ledger) if row.get("readsLeftMinute") is not None), None)
    rate_errors = sum(1 for row in ledger if row.get("date") == today and row.get("status") in {"429", "rate-limit"})
    trend = []
    markers = _follower_markers(state)
    for row in snapshots:
        trend.append({"localDate": row.get("localDate"), "followers": row.get("followers"), "markers": markers.get(row.get("localDate"), [])})
    verified = sum(1 for row in daily.values() if row.get("status") == "verified")
    current_streak = state.get("streak") or {}
    day_num = max(1, min(30, int(challenge.get("day", 1))))
    finale = day_num >= 30
    if finale:
        quest = {"title": "Your 30-day finale", "brief": "Your challenge is complete. Take a moment to see how far you came.", "status": "finale", "xp": 0, "effort": "Any pace"}
    return {
        "schemaVersion": 1,
        "asOf": datetime.now().astimezone().isoformat(),
        "localDate": today,
        "player": {"handle": player.get("handle") or "Player", "theme": "knight", "strategy": "rookie", "topics": player.get("topics", [])[:8]},
        "progress": {"level": level, "levelTitle": title(level), "xp": xp, "xpToday": xp_today, "currentThreshold": current_threshold, "nextThreshold": next_threshold, "streak": {"current": current_streak.get("current", 0), "best": current_streak.get("best", 0), "status": current_streak.get("status", "open")}, "levelIconUrl": _data_uri(f"levels/knight/level-{min(level,5)}.png")},
        "quests": [quest],
        "badges": badge_catalog,
        "stats": {"asOf": as_of, "followers": followers, "baseline": baseline, "target": goal, "milestones": challenge.get("milestones", []), "gain7d": gain7, "projectedDate": projected, "goalReached": followers is not None and goal is not None and followers >= goal, "replyBackRate7d": None, "trend": trend, "activity": {"today": None, "last7Days": None, "sinceStart": None, "heatmap": []}, "working": {"views7d": None, "likes7d": None, "avgViewsReply": None, "avgViewsOriginal": None, "topPosts": []}, "people": [], "bestTimeReady": False, "bestTime": None},
        "sync": {"coverage": "verified" if state.get("lastSync") else "unavailable", "lastSuccessfulAt": state.get("lastSync"), "usedReads": used_today, "remainingReads": None, "hardLimit": int(player.get("readCap", state.get("readCap", 12)) or 12)},
        "usage": {"asOf": state.get("lastSync"), "todayCount": used_today, "dailyBudget": int(player.get("readCap", state.get("readCap", 12)) or 12), "readsLeftToday": remaining_reads, "readsLeftMinute": remaining_minute, "rateLimitErrorsToday": rate_errors, "cost": "$0 (free built-in reads)"},
        "latestReport": "One quest, verified only when the planned sync confirms it." if status not in {"verified", "rest", "missed"} else {"verified": "Today's quest is verified. Progress is based on the action, not raw volume.", "rest": "A planned rest day is recorded.", "missed": "A quest day was missed. Your next step starts when you're ready."}.get(status, ""),
        "activityStats": {"coverage": "unavailable", "originalPosts": None, "repliesSent": None, "repliesReceived": None},
        "authorRadar": {"count": len(authored), "tiers": tier_text or None, "enabled": checks_on, "schedule": schedule or None, "last": latest_author, "opportunity": "A fresh connect post is ready for your next quest." if state.get("opportunityPool") else None},
        "map": {"dayNumber": day_num, "nodes": _map_nodes(state, zone_today), "path": [[140,145],[800,330],[320,520],[760,710],[360,900],[850,1085],[520,1250]], "backgroundUrl": None},
        "shareDraft": share if isinstance(share.get("text"), str) else None,
        "synthetic": bool(state.get("demoSynthetic")),
    }


def render(state: dict) -> str:
    """Render an offline dashboard; all images, code, and state are in the page."""
    payload = _payload(state)
    template = read_text("dashboard", "index.html")
    css = read_text("dashboard", "styles.css")
    app = read_text("dashboard", "app.js")
    out = template.replace("/* XQ_STYLES */", css)
    out = out.replace("/* XQ_DATA */", "window.X_QUEST_DATA=" + _safe_json(payload) + ";")
    out = out.replace("/* XQ_APP */", app)
    if payload["synthetic"]:
        out = out.replace('<header class="topbar"', '<div class="synthetic-note">Synthetic sample data · not a player result</div><header class="topbar"')
    return out
