"""Achievement checks against verified observations and saved game records."""

from __future__ import annotations

from datetime import date
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def config() -> dict:
    return json.loads((ROOT / "config" / "achievements.json").read_text(encoding="utf-8"))


def eligible_ids(state: dict, local_day: str, observation: dict) -> list[str]:
    cfg = config()
    ids = []
    records = state.get("dailyRecords", {})
    current = records.get(local_day, {})
    capabilities = observation.get("capabilities", {})
    core_complete = bool(current.get("allCoreComplete"))
    if core_complete:
        ids.append("trailhead")

    for outcome in observation.get("conversationOutcomes", []):
        if capabilities.get("repliedByOthersAvailable") is True and outcome.get("originalPost") and outcome.get("repliedByOther") and outcome.get("postId"):
            ids.append("conversation-starter")
            break

    completed_days = [day for day, row in records.items() if row.get("allCoreComplete")]
    if len(set(completed_days)) >= 3:
        ids.append("back-for-more")
    for item in observation.get("activity", {}).get("items", []):
        recipient = item.get("replyRecipientId")
        if item.get("type") == "reply" and recipient:
            first_seen = state.get("contacts", {}).get(recipient)
            if first_seen and first_seen < local_day:
                ids.append("bridge-builder")
                break

    threshold = int(cfg.get("breakoutImpressions", 1000))
    for row in observation.get("impressions", []) if capabilities.get("impressionsAvailable") is True else []:
        value = row.get("value")
        if isinstance(value, int) and value >= threshold and row.get("postId"):
            ids.append("first-breakout")
            break

    week = date.fromisoformat(local_day).isocalendar()[:2]
    in_week = {
        day for day, record in records.items()
        if record.get("allCoreComplete") and date.fromisoformat(day).isocalendar()[:2] == week
    }
    if len(in_week) >= int(cfg.get("weeklyConsistencyDays", 4)):
        ids.append("steady-hand")
    return list(dict.fromkeys(ids))


def unlock(state: dict, achievement_id: str, local_day: str) -> bool:
    definitions = config()["achievements"]
    if achievement_id not in definitions:
        return False
    event_id = f"badge:{achievement_id}"
    if event_id in state.setdefault("awardLedger", {}):
        return False
    if any(row.get("id") == achievement_id for row in state.setdefault("achievements", [])):
        return False
    definition = definitions[achievement_id]
    state["achievements"].append({
        "id": achievement_id,
        "name": definition["name"],
        "rarity": definition["rarity"],
        "description": definition["description"],
        "earnedAt": local_day,
    })
    state["awardLedger"][event_id] = {"kind": "badge", "localDay": local_day, "achievementId": achievement_id}
    return True
