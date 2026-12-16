"""Daily progress transitions, XP awards, and challenge completion."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from .state import local_day, now_utc


def _update_streak(state, day):
    current = 0
    cursor = date.fromisoformat(day)
    daily = state["daily"]
    today_status = daily.get(day, {}).get("status", "assigned")
    if today_status in {"assigned", "missed"}:
        cursor -= timedelta(days=1)
    for _ in range(31):
        row = daily.get(cursor.isoformat(), {})
        status = row.get("status")
        if status in {"verified", "self-reported", "rest", "done-pending"}:
            current += 1
            cursor -= timedelta(days=1)
        else:
            break
    state["streak"]["current"] = current
    state["streak"]["best"] = max(current, state["streak"].get("best", 0))
    yesterday = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    if today_status == "missed" or daily.get(yesterday, {}).get("status") == "missed":
        status = "broken"
    elif (
        today_status == "done-pending"
        or daily.get(yesterday, {}).get("status") == "done-pending"
    ):
        status = "provisional"
    elif today_status in {"verified", "self-reported", "rest"}:
        status = "alive"
    else:
        status = "at risk" if current else "open"
    state["streak"]["status"] = status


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
