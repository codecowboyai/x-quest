"""Lite badge catalog, progress, and evidence-based display state.

Catalog art and legacy badge definitions come from origin/main's
``config/achievements.json``. Lite-only criteria use only saved verified
quests, rest days, contacts, snapshots, and author approvals.
"""

from __future__ import annotations

import json
from datetime import date
from .resources import read_text

ALIASES = {
    "first-quest": "trailhead",
    "three-days": "back-for-more",
    "four-in-seven": "steady-hand",
    "first-reply-back": "conversation-starter",
}
EXTRA = {
    "connect": {"name": "Connect", "rarity": "uncommon", "description": "Complete a verified quest from a genuine connect post.", "art": "badges/bridge-builder.png"},
    "author-radar": {"name": "Author Radar", "rarity": "rare", "description": "An approved author replies to one of your posts.", "art": "badges/conversation-starter.png"},
    "comeback": {"name": "Comeback", "rarity": "uncommon", "description": "Verify a quest after missing two or more consecutive days.", "art": "badges/back-for-more.png"},
    "goal-reached": {"name": "Goal Reached", "rarity": "epic", "description": "Reach your personal follower goal in a verified snapshot.", "art": "badges/default.png"},
    "30-day-finisher": {"name": "30-Day Finisher", "rarity": "epic", "description": "Finish the challenge with at least 20 verified quests.", "art": "badges/steady-hand.png"},
}
EXTRA_ART = {"connect": "bridge-builder", "author-radar": "conversation-starter", "comeback": "back-for-more", "goal-reached": "default", "30-day-finisher": "steady-hand"}


def definitions():
    raw = json.loads(read_text("config", "achievements.json"))["achievements"]
    result = {key: dict(value, id=key) for key, value in raw.items()}
    result.update({key: dict(value, id=key) for key, value in EXTRA.items()})
    return result


def _completed(state):
    return [
        (day, row) for day, row in (state.get("daily") or {}).items()
        if isinstance(row, dict) and row.get("status") in {"verified", "self-reported"}
    ]


def _consecutive_misses_before(state, day):
    cursor = date.fromisoformat(day)
    daily = state.get("daily") or {}
    count = 0
    for offset in range(1, 31):
        previous = (cursor.fromordinal(cursor.toordinal() - offset)).isoformat()
        if (daily.get(previous) or {}).get("status") != "missed":
            break
        count += 1
    return count


def _author_radar_earned(state):
    approved = {row.get("authorId") for row in (state.get("authors") or []) if isinstance(row, dict) and row.get("authorId")}
    return bool(approved.intersection(contact.get("authorId") for contact in (state.get("contacts") or []) if isinstance(contact, dict)))


def badge_state(state):
    """Return current catalog tiles with true earned, progress, and unknown states."""
    defs = definitions()
    earned_dates = dict(state.get("badgeEarned") or {})
    badges = state.get("badges") or []
    earned_ids = {ALIASES.get(value, value) for value in badges}
    earned_ids.update(key for key, value in earned_dates.items() if value)
    for old, new in ALIASES.items():
        if old in earned_dates:
            earned_dates.setdefault(new, earned_dates[old])
    verified = [(d, row) for d, row in _completed(state) if row.get("status") == "verified"]
    completed = _completed(state)
    verified_days = {d for d, _ in verified}
    author_radar = _author_radar_earned(state)
    snapshots = state.get("snapshots") or []
    latest = next((row.get("followers") for row in reversed(snapshots) if isinstance(row, dict) and isinstance(row.get("followers"), int)), None)
    player = state.get("player") or {}
    goal = player.get("goal")
    goal_reached = latest is not None and isinstance(goal, int) and latest >= goal
    def quest_for(row):
        quest = row.get("quest")
        return quest if isinstance(quest, dict) else {}
    def target_for(row):
        target = quest_for(row).get("target")
        return target if isinstance(target, dict) else {}
    connect = any(target_for(row).get("source") == "connect" for _, row in verified)
    followed_up = any(row.get("questType") == "follow-up" or quest_for(row).get("type") == "follow-up" for _, row in verified)
    rest_count = sum(isinstance(row, dict) and row.get("status") == "rest" for row in (state.get("daily") or {}).values())
    verified_count = len(verified)
    completed_days = len({d for d, _ in completed})
    steady = any(sum((d, row) in completed for d, row in completed if 0 <= (date.fromisoformat(end) - date.fromisoformat(d)).days < 7) >= 4 for end, _ in completed)
    missed_comeback = any(_consecutive_misses_before(state, d) >= 2 for d, _ in verified)
    finisher = (state.get("challenge") or {}).get("day", 1) >= 30 and verified_count >= 20
    contacts_count = len({(x.get("authorId"), x.get("conversationId")) for x in (state.get("contacts") or []) if isinstance(x, dict) and (x.get("authorId") or x.get("conversationId"))})
    evidence = {
        "trailhead": (verified_count >= 1, f"{min(verified_count,1)}/1 verified quest", 100 if verified_count else 0),
        "conversation-starter": ("conversation-starter" in badges, "Reply-back signal not observed" if "first-reply-back" not in badges else "1/1 verified reply-back", 100 if "conversation-starter" in badges else None),
        "back-for-more": (completed_days >= 3, f"{min(completed_days,3)}/3 completed days", min(100, round(completed_days/3*100))),
        "bridge-builder": (followed_up, "1/1 verified follow-up" if followed_up else "Complete a verified follow-up", 100 if followed_up else 0),
        "first-breakout": (False, "Impressions signal not observed", None),
        "steady-hand": ("steady-hand" in badges or steady, "4/4 verified days in one local week" if ("steady-hand" in badges or steady) else "Verified quest days in a local week", 100 if steady else min(99, round(max((sum(0 <= (date.fromisoformat(end)-date.fromisoformat(d)).days < 7 for d in verified_days) for end in verified_days),default=0)/4*100))),
        "touched-grass": (rest_count > 0 or "touched-grass" in badges, f"{min(rest_count,1)}/1 rest day", 100 if rest_count else 0),
        "main-character-briefly": (False, "Impressions signal not observed", None),
        "they-replied": (False, "Large-account reply-back signal not observed", None),
        "certified-yapper": (contacts_count >= 10, f"{min(contacts_count,10)}/10 observed reply-back conversations" if contacts_count else "Reply-back signal not observed", min(100, round(contacts_count/10*100)) if contacts_count else None),
        "ghost-busted": (False, "Daily post history is not recorded by Lite", None),
        "mom-liked-it": (False, "Like-count signal not observed", None),
        "connect": (connect or "connect" in badges, "1/1 verified connect quest" if connect else "Complete a verified connect quest", 100 if connect else 0),
        "author-radar": (author_radar or "author-radar" in badges, "1/1 approved-author reply-back" if author_radar else "Await an approved-author reply-back", 100 if author_radar else 0),
        "comeback": (missed_comeback or "comeback" in badges, "1/1 verified quest after two missed days" if missed_comeback else "Verify a quest after two consecutive missed days", 100 if missed_comeback else 0),
        "goal-reached": (goal_reached or "goal-reached" in badges, f"{latest:,} / {goal:,} followers" if latest is not None else "Follower count not checked", 100 if goal_reached else max(0, min(99, round(latest/goal*100))) if latest is not None and goal else None),
        "30-day-finisher": (finisher or "30-day-finisher" in badges, f"{min(verified_count,20)}/20 verified quests", 100 if finisher else min(99, round(verified_count/20*100))),
    }
    tiles=[]
    catalog_order = {badge_id: index for index, badge_id in enumerate(defs)}
    for badge_id, definition in defs.items():
        is_earned = badge_id in earned_ids or evidence.get(badge_id, (False,"",None))[0]
        name = definition["name"]
        if badge_id == "certified-yapper": name = "Certified Yapper"
        if badge_id == "they-replied": name = "They Replied?!"
        if badge_id in EXTRA: name=EXTRA[badge_id]["name"]
        achieved = evidence.get(badge_id,(False,"",None))
        capability = definition.get("requiresCapability")
        unknown = bool(achieved[2] is None and not is_earned)
        tiles.append({
            "id": badge_id, "name": name, "rarity": definition.get("rarity","common"),
            "description": definition.get("description",""), "earned": is_earned,
            "earnedAt": earned_dates.get(badge_id) or next((earned_dates[old] for old,new in ALIASES.items() if new==badge_id and old in earned_dates), None),
            "progress": None if unknown else {"label": achieved[1], "percent": achieved[2] if achieved[2] is not None else 0},
            "availability": "unknown" if unknown else "available",
            "art": definition.get("art", "badges/default.png"),
        })
    tiles.sort(key=lambda x:(not x["earned"], x["name"].casefold()))
    rarity_rank = {"common": 0, "uncommon": 1, "rare": 2, "epic": 3, "legendary": 4}
    available = [row for row in tiles if not row["earned"] and row["availability"] == "available" and row["progress"]]
    available.sort(key=lambda row: (-row["progress"]["percent"], rarity_rank.get(row["rarity"], 99), catalog_order[row["id"]]))
    goal_badge = next((row for row in available if row["id"] == "goal-reached"), None)
    quest_badges = [row for row in available if row["id"] != "goal-reached"]
    goal_percent = (goal_badge or {}).get("progress", {}).get("percent", 0)
    # Quest progress is player-directed; follower-goal progress is eligible only
    # once the goal is nearly reached or no actionable quest badge remains.
    if goal_badge and goal_percent >= 90:
        next_candidates = available
    elif quest_badges:
        next_candidates = quest_badges
    elif goal_badge:
        next_candidates = [goal_badge]
    else:
        next_candidates = []
    unknown = [row for row in tiles if not row["earned"] and row["availability"] == "unknown"]
    closest = next_candidates[0] if next_candidates else (unknown[0] if unknown else None)
    return {"earned": [row for row in tiles if row["earned"]], "locked": [row for row in tiles if not row["earned"]], "next": closest}
