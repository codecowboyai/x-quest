"""Daily progress transitions, XP awards, and challenge completion."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from .state import local_day, now_utc


def _update_streak(state, day):
    current, status = calculate_streak(state, day)
    state["streak"]["current"] = current
    state["streak"]["best"] = max(current, state["streak"].get("best", 0))
    state["streak"]["status"] = status


def calculate_streak(state, day):
    """Derive the current run and its state from challenge-day history."""
    counted = {"verified", "self-reported", "rest", "done-pending"}
    daily = state.get("daily") or {}
    today_status = (daily.get(day) or {}).get("status", "assigned")
    cursor = date.fromisoformat(day)
    if today_status not in counted:
        cursor -= timedelta(days=1)
    current = 0
    provisional = False
    for _ in range(31):
        row = daily.get(cursor.isoformat()) or {}
        row_status = row.get("status")
        if row_status not in counted:
            break
        current += 1
        provisional |= row_status == "done-pending"
        cursor -= timedelta(days=1)

    yesterday = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    yesterday_status = (daily.get(yesterday) or {}).get("status")
    if today_status == "missed":
        return 0, "broken"
    if today_status in counted:
        if provisional:
            return current, "provisional"
        if yesterday_status == "missed":
            return current, "restarted"
        return current, "active"
    if yesterday_status == "missed":
        return 0, "broken"
    return current, "at-risk" if current else "open"


def streak_explanation(status):
    return {
        "active": "Streak active.",
        "restarted": "Streak restarted today after a missed day.",
        "provisional": "Streak is provisional while verification is pending.",
        "at-risk": "Streak is at risk until today's quest is completed.",
        "broken": "Streak broken after a missed day.",
        "open": "Your streak starts with your first completed day.",
        # Read old v0.8.6 values safely until the next state update.
        "alive": "Streak active.",
        "at risk": "Streak is at risk until today's quest is completed.",
    }.get(status, "Streak status unavailable.")


def _award(state, amount, reason, day):
    state["xp"] += amount
    state["xpLog"].append({"date": day, "amount": amount, "reason": reason})
    from .ranks import level_for_xp

    state["level"] = level_for_xp(state["xp"])


def _rank(state):
    from .ranks import title

    return title(state["level"])


def _milestone_awards(state, followers, day):
    challenge = state["challenge"]
    awards = challenge.setdefault("milestoneXpAwards", [])
    reached = challenge.setdefault("milestoneReachedTargets", [])
    for index, target in enumerate(challenge["milestones"]):
        if followers >= target and target not in reached:
            reached.append(target)
            milestone_index = str(index)
            if len(awards) < 4 and milestone_index not in awards:
                awards.append(milestone_index)
                _award(state, 25, f"milestone {target} reached", day)


def _finale(state, path):
    challenge = state["challenge"]
    if challenge["day"] < 30 or challenge.get("finaleShown"):
        return None
    records = list(state["daily"].values())
    completed = sum(r.get("status") in {"verified", "self-reported"} for r in records)
    summary = {
        "day": 30,
        "questsCompleted": completed,
        "followers": (
            state["snapshots"][-1]["followers"] if state["snapshots"] else None
        ),
        "goal": state["player"]["goal"],
        "xp": state["xp"],
        "rank": _rank(state),
        "streak": state["streak"]["current"],
    }
    from .share import render_card

    output = Path(path).parent / "output" / "finale.png"
    render_card(
        {
            "text": f"30-DAY FINALE · {completed} quests · {summary['xp']} XP",
            "rank": summary["rank"],
        },
        output,
        "moment",
    )
    summary["cardPath"] = str(output)
    challenge["finaleShown"] = True
    challenge["finaleSummary"] = summary
    return summary


def _new_badge(state, badge, day):
    if badge not in state["badges"]:
        state["badges"].append(badge)
        state.setdefault("badgeEarned", {})[badge] = day


def _maybe_finish_badge(state):
    started = date.fromisoformat(state["challenge"]["startedOn"])
    today = date.fromisoformat(local_day(state))
    if today > started + timedelta(days=29):
        verified = sum(isinstance(row, dict) and row.get("status") == "verified" for row in (state.get("daily") or {}).values())
        if verified >= 20:
            _new_badge(state, "30-day-finisher", (started + timedelta(days=29)).isoformat())


def _complete(state, day, status):
    row = state["daily"].get(day)
    if not row:
        raise ValueError("No quest is assigned for that day.")
    if row["status"] not in {"done-pending", "assigned", "verified"}:
        raise ValueError("This quest cannot be completed from its current state.")
    quest = row.get("quest")
    if not isinstance(quest, dict):
        quest = {}
        row["quest"] = quest
    if row.get("xpAwarded"):
        if status != "verified" or row.get("status") != "self-reported":
            return
        row["status"] = "verified"
        quest["status"] = "verified"
        row["xp"] = 20
        row["verifiedAt"] = now_utc()
        _award(state, 10, "verification upgrade", day)
    else:
        row["status"] = status
        quest["status"] = status
        row["completedAt"] = now_utc()
        row["xpAwarded"] = True
        row["xp"] = 20 if status == "verified" else 10
        amount = 20 if status == "verified" else 10
        _award(state, amount, status, day)
    completed = sum(
        r.get("status") in {"verified", "self-reported"}
        for r in state["daily"].values()
    )
    if status == "verified":
        _new_badge(state, "trailhead", day)
    if completed >= 3:
        _new_badge(state, "back-for-more", day)
    week = [
        r
        for d, r in state["daily"].items()
        if (date.fromisoformat(day) - date.fromisoformat(d)).days in range(7)
        and r.get("status") in {"verified", "self-reported"}
    ]
    if len(week) >= 4:
        _new_badge(state, "steady-hand", day)
    if status == "verified":
        quest = row.get("quest") or {}
        target = quest.get("target") or {}
        if target.get("source") == "connect":
            _new_badge(state, "connect", day)
        if quest.get("type") == "follow-up":
            _new_badge(state, "bridge-builder", day)
        cursor = date.fromisoformat(day)
        missed = 0
        for offset in range(1, 31):
            prior = (cursor - timedelta(days=offset)).isoformat()
            if (state.get("daily", {}).get(prior) or {}).get("status") != "missed":
                break
            missed += 1
        if missed >= 2:
            _new_badge(state, "comeback", day)
        _maybe_finish_badge(state)
    _update_streak(state, day)
