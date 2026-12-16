"""Privacy-first deterministic daily and weekly share drafts."""
from __future__ import annotations

from datetime import date, datetime, timedelta
import hashlib
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
URL_RE = re.compile(r"https?://\S+", re.I)
HASHTAG_RE = re.compile(r"#[A-Za-z0-9_]{1,50}\Z")


def _config():
    data = json.loads((ROOT / "config/share.json").read_text(encoding="utf-8"))
    import jsonschema
    schema = json.loads((ROOT / "skill/schema/share.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(data)
    return data


def x_character_count(text: str) -> int:
    """Approximate X's weighted count, treating every URL as 23 characters."""
    count = 0
    for part in URL_RE.split(text):
        count += sum(2 if ord(char) >= 0x1100 and (ord(char) <= 0x11FF or ord(char) >= 0x2E80) else 1 for char in part)
    count += 23 * len(URL_RE.findall(text))
    return count


def _snapshots(state, start=None, end=None):
    rows = []
    for row in state.get("snapshots", []):
        if not isinstance(row.get("followers"), int) or not row.get("localDate") or row.get("coverage", "verified") != "verified":
            continue
        day = date.fromisoformat(row["localDate"])
        start = date.fromisoformat(start) if isinstance(start, str) else start
        end = date.fromisoformat(end) if isinstance(end, str) else end
        if start and day < start or end and day > end:
            continue
        rows.append(row)
    return sorted(rows, key=lambda row: (row["localDate"], row.get("observedAt", "")))


def _fact(name, value, source, observed_at):
    return {"name": name, "value": value, "source": source, "observedAt": observed_at}


def _hashtags(state, override=None):
    config = _config()
    values = override if override is not None else state.get("settings", {}).get("share", {}).get("hashtags", config["defaultHashtags"])
    if len(values) > int(config["maxHashtags"]) or len(set(values)) != len(values) or any(not HASHTAG_RE.fullmatch(value) for value in values):
        raise ValueError("Choose up to two hashtags, each beginning with # and using letters, numbers, or underscores.")
    return list(values)


def _day_data(state, day):
    snaps = _snapshots(state, end=day)
    current = next((row for row in reversed(snaps) if row["localDate"] == day), None)
    previous = next((row for row in reversed(snaps) if current and row["localDate"] < current["localDate"]), None)
    record = (state.get("dailyRecords") or {}).get(day) or {}
    facts = []
    delta = None
    if current:
        facts.append(_fact("followers", current["followers"], "snapshots", current.get("observedAt")))
        if previous:
            delta = current["followers"] - previous["followers"]
            facts.append(_fact("followerChange", delta, "snapshots", current.get("observedAt")))
            facts.append(_fact("followerChangeSince", previous["localDate"], "snapshots", previous.get("observedAt")))
    observed = current.get("observedAt") if current else None
    from .scoring import _streak
    streak = _streak(state, day).get("current")
    record_observed = record.get("lastObservedAt") or max((row.get("observedAt", "") for row in record.get("postMetrics", [])), default="") or observed
    if isinstance(streak, int) and record_observed:
        facts.append(_fact("streak", streak, "dailyRecords/streak", record_observed))
    level = state.get("level") if day == datetime.now(ZoneInfo(state.get("player", {}).get("timeZone", "UTC"))).date().isoformat() else None
    if isinstance(level, int) and observed:
        facts.append(_fact("level", level, "state.level", observed))
    if record.get("coverage") == "verified" and isinstance(record.get("xpEarned"), int):
        if record_observed:
            facts.append(_fact("xp", record["xpEarned"], f"dailyRecords.{day}.xpEarned", record_observed))
    missions = record.get("missions")
    if isinstance(missions, list) and record.get("coverage") == "verified":
        done = sum(row.get("status") == "verified" for row in missions)
        if record_observed:
            facts.append(_fact("missionsDone", done, f"dailyRecords.{day}.missions", record_observed))
    milestones = []
    for key, event in (state.get("awardLedger") or {}).items():
        if event.get("localDay") == day and event.get("kind") in {"boss-win", "badge"}:
            label = event.get("bossId") or event.get("id") or event.get("kind")
            milestones.append(str(label))
    for badge in state.get("achievements", []):
        if badge.get("earnedAt") == day and badge.get("id"):
            milestones.append(badge["id"])
    milestones = sorted(set(milestones))
    if milestones:
        baseline_at = state.get("player", {}).get("baselineAt") or ""
        milestone_observed = observed or record_observed or (baseline_at if baseline_at[:10] == day else None)
        if milestone_observed:
            facts.append(_fact("milestone", milestones[0], "awardLedger/achievements", milestone_observed))
    return facts, current, previous, record, delta, milestones


def _week_data(state, start, end):
    rows = _snapshots(state, start=start, end=end)
    first, last = (rows[0], rows[-1]) if rows else (None, None)
    facts = []
    if len(rows) >= 2:
        facts.append(_fact("followersStart", first["followers"], "snapshots", first.get("observedAt")))
        facts.append(_fact("followersEnd", last["followers"], "snapshots", last.get("observedAt")))
        facts.append(_fact("followerChange", last["followers"]-first["followers"], "snapshots", last.get("observedAt")))
    verified_days = []
    for day, record in (state.get("dailyRecords") or {}).items():
        if start.isoformat() <= day <= end.isoformat() and record.get("coverage") == "verified" and isinstance(record.get("xpEarned"), int):
            verified_days.append((day, record["xpEarned"], record))
    best = max(verified_days, key=lambda item: (item[1], item[0])) if verified_days else None
    observed = last.get("observedAt") if last else None
    best_observed=(best[2].get("lastObservedAt") or max((row.get("observedAt","") for row in best[2].get("postMetrics",[])),default="")) if best else ""
    if best and best_observed:
        facts.append(_fact("bestDay", {"date": best[0], "xp": best[1]}, f"dailyRecords.{best[0]}", best_observed))
    streak = state.get("streak", {}).get("current")
    if isinstance(streak, int) and observed:
        facts.append(_fact("streak", streak, "state.streak", observed))
    level = state.get("level")
    if isinstance(level, int) and observed:
        facts.append(_fact("level", level, "state.level", observed))
    boss = state.get("boss") or {}
    if boss.get("status") in {"active", "won", "lost"} and observed:
        facts.append(_fact("bossProgress", {"status": boss["status"], "hp": boss.get("hp"), "maxHp": boss.get("maxHp")}, "state.boss", observed))
    badges = sorted({row.get("id") for row in state.get("achievements", []) if row.get("id") and start.isoformat() <= str(row.get("earnedAt", "")) <= end.isoformat()})
    badge_observed=next((record.get("lastObservedAt") or max((item.get("observedAt","") for item in record.get("postMetrics",[])),default="") for day,_,record in verified_days if any(badge.get("earnedAt")==day for badge in state.get("achievements",[]))),"")
    if badges and badge_observed:
        facts.append(_fact("badges", badges[:5], "achievements", badge_observed))
    return facts, rows, best, badges


def _choose_template(state, scope, period, mode, outcome, selection_day):
    if outcome in {"unknown", "missed"}:
        copy = {
            "unknown": "Follower count wasn’t checked. Progress stays unmeasured today.",
            "missed": "Today’s quest stayed open. Pick it up again when ready.",
        }
        return {"id": f"system-{mode}-{outcome}", "mode": mode, "outcome": outcome, "intro": copy[outcome]}
    config = _config()
    today=date.fromisoformat(selection_day)
    cutoff = today - timedelta(days=int(config["recentDays"]))
    recent_ids = {row.get("templateId") for row in state.get("shareHistory", []) if row.get("templateId") and row.get("createdOn") and cutoff <= date.fromisoformat(row["createdOn"]) <= today}
    candidates = [row for row in config["templates"] if row["mode"] == mode and row["outcome"] == outcome and row["id"] not in recent_ids]
    if not candidates:
        raise ValueError("No unused share wording is available in this mode and outcome for the 14-day repeat window.")
    seed = f"{state.get('player',{}).get('handle','')}|{scope}|{period}|{outcome}"
    index = int(hashlib.sha256(seed.encode()).hexdigest(), 16) % len(candidates)
    return candidates[index]


def _summary(scope, facts, period=None, today=None, *, omit_zero=False):
    by_name = {row["name"]: row["value"] for row in facts}
    chunks = []
    if scope == "daily":
        change, followers = by_name.get("followerChange"), by_name.get("followers")
        if change is not None:
            prior=by_name.get("followerChangeSince")
            daily_change=(period is None or period==today) and (not prior or prior==((date.fromisoformat(period or today or date.today().isoformat()))-timedelta(days=1)).isoformat())
            label="today" if daily_change else f"since {prior}" if prior else f"on {period}" if period else "in this period"
            chunks.append((f"down {abs(change):,} followers {label}" if change<0 else f"{change:+,} followers {label}"))
        if followers is not None:
            chunks.append(f"{followers:,} total")
        if "streak" in by_name: chunks.append(f"{by_name['streak']} day streak")
        if "level" in by_name: chunks.append(f"level {by_name['level']}")
        if "missionsDone" in by_name and (by_name["missionsDone"] or not omit_zero): chunks.append(f"{by_name['missionsDone']} missions done")
        if "xp" in by_name and (by_name["xp"] or not omit_zero): chunks.append(f"{by_name['xp']} XP")
        if "milestone" in by_name: chunks.append(f"milestone: {by_name['milestone']}")
    else:
        start, end = by_name.get("followersStart"), by_name.get("followersEnd")
        if start is not None and end is not None: chunks.append(f"{start:,} → {end:,} followers")
        best = by_name.get("bestDay")
        if best: chunks.append(f"best day {best['date']} ({best['xp']} XP)")
        if "streak" in by_name: chunks.append(f"{by_name['streak']} day streak")
        if "level" in by_name: chunks.append(f"level {by_name['level']}")
        boss = by_name.get("bossProgress")
        if boss:
            hp=f" ({boss['hp']}/{boss['maxHp']} HP)" if isinstance(boss.get("hp"),int) and isinstance(boss.get("maxHp"),int) else ""
            chunks.append(f"boss {boss['status']}{hp}")
        badges = by_name.get("badges")
        if badges: chunks.append(f"badges: {', '.join(badges[:2])}")
    return "; ".join(chunks)


def _fit_text(intro, summary, hashtags):
    suffix = " ".join(hashtags)
    parts = [intro]
    if summary: parts.append(summary)
    text = " ".join(parts + ([suffix] if suffix else []))
    if x_character_count(text) <= 280:
        return text
    chunks = summary.split("; ") if summary else []
    while chunks:
        text = " ".join([intro, "; ".join(chunks), suffix]).strip()
        if x_character_count(text) <= 280:
            return text
        chunks.pop()
    text = " ".join([intro, suffix]).strip()
    if x_character_count(text) > 280:
        raise ValueError("Share text exceeds X's 280-character limit after applying the selected hashtags.")
    return text


def build_share(state, scope="daily", *, day=None, week=None, image_path=None, hashtags=None):
    if scope not in {"daily", "weekly"}:
        raise ValueError("Share scope must be daily or weekly.")
    from zoneinfo import ZoneInfo
    zone = ZoneInfo(state.get("player", {}).get("timeZone", "UTC"))
    today = datetime.now(zone).date()
    if scope == "daily":
        selected = date.fromisoformat(day) if day else today
        period, start, end = selected.isoformat(), selected, selected
        facts, current, previous, record, delta, milestones = _day_data(state, selected.isoformat())
        missed = record.get("status") == "missed"
        outcome = "missed" if missed else "loss" if delta is not None and delta < 0 else "milestone" if milestones else "gain" if delta is not None and delta > 0 else "flat" if delta is not None else "unknown"
        chart = []
        alt = f"X Quest daily progress card for {selected.isoformat()}. " + (_summary("daily", facts, period, today.isoformat(), omit_zero=missed) or "No verified numbers available yet.")
        day_number = len([d for d in state.get("dailyRecords", {}) if d <= period]) or None
    else:
        if week:
            match = re.fullmatch(r"(\d{4})-W(\d{1,2})", week)
            if not match: raise ValueError("Use ISO week format YYYY-Www, such as 2026-W50.")
            start = date.fromisocalendar(int(match.group(1)), int(match.group(2)), 1)
        else:
            start = today - timedelta(days=today.weekday())
        end = start + timedelta(days=6)
        period = start.isoformat()
        facts, chart, best, milestones = _week_data(state, start, end)
        from .achievements import config as achievements_config
        achievement_names = {key: value["name"] for key, value in achievements_config()["achievements"].items()}
        named_badges = [achievement_names.get(key, key) for key in next((row["value"] for row in facts if row["name"] == "badges"), [])]
        for fact in facts:
            if fact["name"] == "badges":
                fact["value"] = named_badges
        delta_row = next((row["value"] for row in facts if row["name"] == "followerChange"), None)
        outcome = "loss" if delta_row is not None and delta_row < 0 else "milestone" if milestones else "gain" if delta_row is not None and delta_row > 0 else "flat" if delta_row is not None else "unknown"
        alt = f"X Quest weekly progress card for {start.isoformat()} through {end.isoformat()}. " + (_summary("weekly", facts, period) or "No verified weekly numbers available yet.")
        day_number = len([d for d in state.get("dailyRecords", {}) if d <= end.isoformat()]) or None
    player = state.get("player", {})
    mode = player.get("theme", "knight")
    selection_day=today.isoformat()
    template = _choose_template(state, scope, period, mode, outcome, selection_day)
    tags = _hashtags(state, hashtags)
    text = _fit_text(template["intro"], _summary(scope, facts, period, today.isoformat(), omit_zero=scope == "daily" and missed), tags)
    image_path = str(Path(image_path or Path("/workspace/x-quest/output") / f"share-{scope}-{period}.png"))
    payload = {"scope": scope, "period": period, "createdOn": selection_day, "start": start.isoformat(), "end": end.isoformat(), "mode": mode, "outcome": outcome, "isToday": scope == "daily" and period == today.isoformat(), "text": text, "alt": alt[:1000], "imagePath": image_path, "hashtags": tags, "facts": facts, "templateId": template["id"], "player": {"handle": player.get("handle", ""), "theme": mode, "level": state.get("level", 1)}, "dayNumber": day_number, "snapshots": chart if scope == "weekly" else _snapshots(state, start=start-timedelta(days=1), end=end)}
    if scope == "daily":
        payload["delta"] = delta
        payload["changeSince"] = previous.get("localDate") if previous else None
        payload["followers"] = current.get("followers") if current else None
        payload["streak"] = (state.get("streak") or {}).get("current")
        payload["missionsDone"] = next((row["value"] for row in facts if row["name"] == "missionsDone"), None)
        payload["xp"] = next((row["value"] for row in facts if row["name"] == "xp"), None)
        payload["levelIcon"] = state.get("level", 1)
    else:
        payload["bestDay"] = next((row["value"] for row in facts if row["name"] == "bestDay"), None)
        payload["badges"] = named_badges
        payload["followersStart"] = next((row["value"] for row in facts if row["name"] == "followersStart"), None)
        payload["followersEnd"] = next((row["value"] for row in facts if row["name"] == "followersEnd"), None)
        payload["streak"] = next((row["value"] for row in facts if row["name"] == "streak"), None)
        payload["levelIcon"] = state.get("level", 1)
        payload["bossProgress"] = next((row["value"] for row in facts if row["name"] == "bossProgress"), None)
    return payload


def record_share(state, payload, status="drafted"):
    row = {"scope": payload["scope"], "period": payload["period"], "createdOn": payload.get("createdOn", date.today().isoformat()), "templateId": payload.get("templateId") if status == "drafted" else None, "status": status}
    history = state.setdefault("shareHistory", [])
    if status == "not shared":
        prior=next((item for item in reversed(history) if item.get("scope")==row["scope"] and item.get("period")==row["period"] and item.get("status")=="drafted"),None)
        if prior:
            prior.update({"status":"not shared","templateId":None})
        else:
            history.append(row)
    else:
        history.append(row)
    state["shareHistory"] = history[-100:]

