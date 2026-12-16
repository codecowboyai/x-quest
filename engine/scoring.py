"""Deterministic scoring from normalized observations; no X or Grok client."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import lru_cache
import json
from pathlib import Path
from urllib.parse import urlsplit

from .achievements import eligible_ids, unlock
from .missions import generate_missions
from .notifications import collect_notifications
from .state import StateError, validate_state
from .timeutil import local_day

ROOT = Path(__file__).resolve().parents[1]


class ScoringError(ValueError):
    """An observation is invalid or would roll back already verified activity."""


@lru_cache(maxsize=1)
def _observation_validator():
    import jsonschema
    schema = json.loads((ROOT / "skill/schema/observation.schema.json").read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())


def _validate_observation(observation: dict) -> None:
    if not isinstance(observation, dict):
        raise ScoringError("Observation must be a JSON object.")
    try:
        _observation_validator().validate(observation)
    except ImportError as exc:
        raise ScoringError("Observation validation requires the jsonschema package.") from exc
    except Exception as exc:
        import jsonschema
        if isinstance(exc, jsonschema.ValidationError):
            location = ".".join(str(part) for part in exc.absolute_path) or "<root>"
            raise ScoringError(f"Observation is invalid at {location}: {exc.message}") from exc
        raise
    timestamp_fields = [("observedAt", observation.get("observedAt"))]
    profile = observation.get("profile", {})
    if profile.get("observedAt"):
        timestamp_fields.append(("profile.observedAt", profile["observedAt"]))
    timestamp_fields.extend((f"activity.items[{index}].createdAt", item.get("createdAt")) for index, item in enumerate(observation.get("activity", {}).get("items", [])))
    for signal_type in ("unansweredPublicReplies", "authorPosts"):
        timestamp_fields.extend((f"publicSignals.{signal_type}[{index}].createdAt", item.get("createdAt")) for index, item in enumerate(observation.get("publicSignals", {}).get(signal_type, [])))
    for field, value in timestamp_fields:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                raise ValueError("timezone offset is required")
        except (AttributeError, TypeError, ValueError) as exc:
            raise ScoringError(f"Observation has an invalid timestamp at {field}.") from exc


def _safe_public_url(value: str | None) -> bool:
    if not isinstance(value, str) or len(value) > 2048:
        return False
    try:
        parts = urlsplit(value)
        return (
            parts.scheme == "https"
            and parts.hostname in {"x.com", "www.x.com", "twitter.com", "www.twitter.com", "example.com", "www.example.com"}
            and not parts.username and not parts.password
        )
    except ValueError:
        return False


def _catalog() -> dict:
    return json.loads((ROOT / "config" / "missions.json").read_text(encoding="utf-8"))


def _previous_mission_ids(state: dict, day: str) -> list[str]:
    yesterday = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    return [m["missionId"] for m in state.get("dailyRecords", {}).get(yesterday, {}).get("missions", [])]


def _ensure_day(state: dict, day: str) -> dict:
    records = state.setdefault("dailyRecords", {})
    if day not in records:
        player = state["player"]
        records[day] = {
            "localDate": day,
            "status": "open",
            "coverage": "unavailable",
            "missions": generate_missions(
                player["strategy"], player["pace"], day,
                player_id=player.get("id", "player"),
                previous_ids=_previous_mission_ids(state, day),
            ),
            "usedEvidenceIds": [],
            "allCoreComplete": False,
            "xpEarned": 0,
            "report": "",
        }
    return records[day]


def _item_is_for_day(item: dict, day: str, zone: str) -> bool:
    created = item.get("createdAt")
    if not created:
        return item.get("localDate", day) == day
    try:
        return local_day(created, zone) == day
    except (ValueError, TypeError):
        return False


def _matching_evidence(mission: dict, items: list[dict], used: set[str], day: str, zone: str, contacts: dict) -> list[dict]:
    definition = _catalog()["missions"][mission["missionId"]]
    types = set(definition["activityTypes"])
    candidates = []
    for item in items:
        evidence_id = str(item.get("id", ""))
        if not evidence_id or evidence_id in used or item.get("type") not in types:
            continue
        if item.get("type") == "reply" and item.get("coachReview") != "relevant":
            continue
        if not _item_is_for_day(item, day, zone):
            continue
        if definition.get("requiresPriorContact"):
            recipient = item.get("replyRecipientId")
            prior = contacts.get(recipient) if recipient else None
            if not prior or prior >= day:
                continue
        candidates.append(item)
    distinct = definition.get("distinctBy")
    if distinct:
        found = set()
        unique = []
        for item in candidates:
            key = item.get(distinct)
            if key and key not in found:
                unique.append(item)
                found.add(key)
        candidates = unique
    return candidates[:int(definition["minimum"])]


def _streak(state: dict, today: str) -> dict:
    records = state.get("dailyRecords", {})
    complete = {day for day, row in records.items() if row.get("allCoreComplete")}
    missed = {day for day, row in records.items() if row.get("status") == "missed"}
    rest_days = {day for day, row in records.items() if row.get("restDay") is True}
    pending = {day for day, row in records.items() if row.get("status") == "pending"}
    current = 0
    cursor = date.fromisoformat(today)
    status = "open"
    saw_day = False
    for _ in range(366):
        day = cursor.isoformat()
        if day in missed:
            status = "broken"
            break
        if day in rest_days:
            if day == today:
                status = "rested"
            saw_day = True
            cursor -= timedelta(days=1)
            continue
        if day in pending:
            status = "pending"
            saw_day = True
        elif day in complete:
            current += 1
            saw_day = True
            if status not in {"pending", "rested"}:
                status = "verified"
        elif not saw_day and day == today:
            status = "open"
        elif saw_day:
            if status != "rested":
                status = "pending"
        else:
            break
        cursor -= timedelta(days=1)
    previous_best = int(state.get("streak", {}).get("best", 0))
    return {"current": current, "best": max(previous_best, current), "status": status}


def finalize_day(state: dict, day: str) -> dict:
    record = state.get("dailyRecords", {}).get(day)
    if record and record.get("restDay") is True:
        state["streak"] = _streak(state, day)
        if state.get("player", {}).get("theme") == "meme" and state["streak"].get("current", 0) > 0:
            from .achievements import unlock
            unlock(state,"touched-grass",day)
        return state
    if not record:
        record = _ensure_day(state, day)
        record["coverage"] = "unavailable"
        record["status"] = "missed"
    elif record.get("coverage") == "verified" and not record.get("allCoreComplete"):
        record["status"] = "missed"
    elif record.get("coverage") != "verified":
        record["status"] = "pending"
    state["streak"] = _streak(state, day)
    from .bosses import finalize_boss_day
    finalize_boss_day(state, day)
    return state


def finalize_through(state: dict, last_closed_day: str) -> dict:
    """Finalize every calendar day through the supplied local date, including gaps."""
    date.fromisoformat(last_closed_day)
    existing = [date.fromisoformat(day) for day in state.get("dailyRecords", {})]
    if not existing:
        return state
    end = date.fromisoformat(last_closed_day)
    first = max(min(existing), end - timedelta(days=365)).isoformat()
    cursor = date.fromisoformat(first)
    while cursor <= end:
        finalize_day(state, cursor.isoformat())
        cursor += timedelta(days=1)
    return state


def score_observation(state: dict, observation: dict, *, force: bool = False) -> dict:
    """Apply one normalized observation idempotently and return the same state."""
    try:
        validate_state(state)
    except (StateError, TypeError, KeyError) as exc:
        raise ScoringError(f"Game state is invalid: {exc}") from exc
    _validate_observation(observation)
    day = observation.get("localDate")
    coverage = observation.get("coverage", "unavailable")
    zone = state.get("player", {}).get("timeZone", "UTC")
    items = observation.get("activity", {}).get("items", [])
    day_items = [item for item in items if _item_is_for_day(item, day, zone)]
    incoming_ids = {str(item["id"]) for item in day_items}
    existing_record = state.get("dailyRecords", {}).get(day, {})
    previous_ids = set(existing_record.get("activityItemIds", []))
    previous_stats = existing_record.get("activityStats", {})
    previous_count = sum(value for value in previous_stats.values() if isinstance(value, int) and value >= 0)
    count_reduced = bool(force and (previous_ids - incoming_ids or (not previous_ids and len(incoming_ids) < previous_count)))
    if coverage != "unavailable" and not force:
        if previous_ids and not previous_ids.issubset(incoming_ids):
            raise ScoringError("Observation omits previously recorded activity; refusing to reduce this day’s verified counts.")
        if not previous_ids and previous_count > len(incoming_ids):
            raise ScoringError("Observation contains fewer activity items than the saved day; refusing to reduce its counts.")
    record = _ensure_day(state, day)
    record["capabilities"] = observation.get("capabilities", {})
    new_alerts = collect_notifications(state, observation)
    automation = state.setdefault("automation", {})
    pending = automation.setdefault("pendingAlerts", [])
    pending_ids = {row.get("id") for row in pending}
    pending.extend(row for row in new_alerts if row.get("id") not in pending_ids)
    automation["pendingAlerts"] = pending
    if coverage == "unavailable":
        if record.get("coverage") not in {"verified", "partial"}:
            record["coverage"] = "unavailable"
            record["status"] = "pending"
            record["report"] = "Awaiting verification; no scores were changed."
        state["streak"] = _streak(state, day)
        return state

    record["coverage"] = coverage
    observed_types = {"original": "originalPosts", "reply": "repliesSent", "reply_received": "repliesReceived", "repost": "reposts", "quote": "quotes"}
    observed_ids: dict[str, set[str]] = {key: set() for key in observed_types.values()}
    evidence_rows = []
    for item in items:
        item_id = str(item.get("id", ""))
        kind = item.get("type")
        if item_id and kind in observed_types and _item_is_for_day(item, day, zone):
            observed_ids[observed_types[kind]].add(item_id)
            if _safe_public_url(item.get("url")):
                evidence_rows.append({"label": {"original": "Original post", "reply": "Reply", "reply_received": "Reply received", "repost": "Repost", "quote": "Quote"}[kind], "url": item["url"]})
    for outcome in observation.get("conversationOutcomes", []):
        if _safe_public_url(outcome.get("threadUrl")):
            evidence_rows.append({"label": "Conversation thread", "url": outcome["threadUrl"]})
    if observation.get("capabilities", {}).get("repliedByOthersAvailable") is True:
        conversation_ids={str(row.get("postId")) for row in observation.get("conversationOutcomes",[]) if row.get("repliedByOther") is True and row.get("postId")}
        record["verifiedConversationIds"]=sorted(set(record.get("verifiedConversationIds",[]))|conversation_ids)
    record["activityStats"] = {key: len(ids) for key, ids in observed_ids.items()}
    record["activityStatsCoverage"] = coverage
    record["activityItemIds"] = sorted(incoming_ids)
    if count_reduced:
        record["activityCountWarning"] = "Counts were reduced with --force to reconcile removed posts. Previously earned XP and badges remain final."
    record["evidence"] = evidence_rows[:50]
    used = set(record.setdefault("usedEvidenceIds", []))
    definitions = _catalog()
    for mission in record["missions"]:
        if mission.get("status") == "verified":
            continue
        evidence = _matching_evidence(mission, items, used, day, zone, state.setdefault("contacts", {}))
        if len(evidence) < mission["minimum"]:
            mission["status"] = "awaiting"
            continue
        mission["status"] = "verified"
        mission["evidenceIds"] = [str(item["id"]) for item in evidence]
        for item in evidence:
            used.add(str(item["id"]))
    newly_verified = any(m.get("status") == "verified" for m in record["missions"])
    record["usedEvidenceIds"] = sorted(used)
    core = [m for m in record["missions"] if m["kind"] == "core"]
    record["allCoreComplete"] = bool(core) and all(m["status"] == "verified" for m in core)

    xp_cfg = definitions["xp"]
    day_xp = 0
    for mission in record["missions"]:
        if mission.get("status") != "verified":
            continue
        event = f"{day}:mission:{mission['id']}"
        if event not in state.setdefault("awardLedger", {}):
            award = int(mission["xpValue"])
            max_award = max(0, int(xp_cfg["dailyCap"]) - day_xp)
            award = min(award, max_award)
            state["awardLedger"][event] = {"kind": "mission", "localDay": day, "missionId": mission["id"], "xp": award}
            state["xp"] += award
        day_xp += int(state["awardLedger"].get(event, {}).get("xp", 0))
    if record["allCoreComplete"]:
        event = f"{day}:core-day-bonus"
        if event not in state.setdefault("awardLedger", {}):
            award = min(int(xp_cfg["coreDayBonus"]), max(0, int(xp_cfg["dailyCap"]) - day_xp))
            state["awardLedger"][event] = {"kind": "core-day-bonus", "localDay": day, "xp": award}
            state["xp"] += award
        day_xp += int(state["awardLedger"].get(event, {}).get("xp", 0))
    record["xpEarned"] = day_xp
    record["status"] = "complete" if record["allCoreComplete"] else ("pending" if coverage == "partial" else "verified")

    profile = observation.get("profile", {})
    followers = profile.get("followers")
    public_profile=profile.get("publicMetrics") or {}
    if followers is None: followers=public_profile.get("followers_count")
    if isinstance(followers, int) and followers >= 0 and profile.get("observedAt"):
        snapshot_id = f"{day}:{profile['observedAt']}"
        if not any(row.get("id") == snapshot_id for row in state.setdefault("snapshots", [])):
            state["snapshots"].append({"id": snapshot_id, "localDate": day, "observedAt": profile["observedAt"], "followers": followers, "following":public_profile.get("following_count"),"tweetCount":public_profile.get("tweet_count"),"coverage": coverage})
            state["snapshots"].sort(key=lambda row:(row.get("observedAt",""),row.get("localDate","")))
        target=state.get("player",{}).get("followerTarget")
        event=f"follower-goal-reached:{target}"
        if isinstance(target,int) and followers>=target and event not in state.setdefault("awardLedger",{}):
            state["awardLedger"][event]={"kind":"follower-goal-reached","localDay":day,"target":target}
            state["player"]["goalReachedAt"]=day
    # Keep only the allowlisted public metrics needed by descriptive analytics.
    metrics_keys=("impression_count","like_count","reply_count","retweet_count","quote_count","bookmark_count")
    metric_rows=record.setdefault("postMetrics",[]); seen_metrics={(row.get("id"),row.get("observedAt")) for row in metric_rows}
    metric_rows.extend({"id":str(item["id"]),"type":item["type"],"createdAt":item["createdAt"],"observedAt":observation.get("observedAt"),"url":item.get("url") if _safe_public_url(item.get("url")) else None,"text":item.get("text","" )[:280] if item.get("publicMetrics") else "","authorId":item.get("authorId"),"authorHandle":item.get("authorHandle"),"inReplyToUserId":item.get("inReplyToUserId"),"referencedTweets":item.get("referencedTweets",[])[:5],"publicMetrics":{k:item["publicMetrics"][k] for k in metrics_keys if k in item.get("publicMetrics",{})}} for item in day_items if (str(item["id"]),observation.get("observedAt")) not in seen_metrics)
    record["postMetrics"]=metric_rows[-5000:]

    for item in items:
        recipient = item.get("replyRecipientId")
        if recipient:
            state["contacts"].setdefault(recipient, day)
    for achievement_id in eligible_ids(state, day, observation):
        unlock(state, achievement_id, day)
    if newly_verified and not state.get("supportMessageShown", False):
        community = json.loads((ROOT / "config" / "community.json").read_text(encoding="utf-8"))
        state["supportMessageShown"] = True
        state["supportMessageShownAt"] = observation.get("observedAt")
        record["communitySupportMessage"] = community["supportAfterFirstVerifiedQuest"]
    record["report"] = _make_report(record, state)
    state["streak"] = _streak(state, day)
    from .bosses import apply_boss_evidence
    apply_boss_evidence(state, observation)
    return state


def _make_report(record: dict, state: dict) -> str:
    completed = sum(m["status"] == "verified" for m in record["missions"])
    total = len(record["missions"])
    report = f"{completed} of {total} quests verified; +{record['xpEarned']} XP. Follower growth is a trend, not attributed to a quest."
    if record.get("activityCountWarning"):
        report += " " + record["activityCountWarning"]
    return report


def level_for_xp(xp: int) -> tuple[int, int, int | None]:
    config = json.loads((ROOT / "config" / "levels.json").read_text(encoding="utf-8"))
    thresholds = config["thresholds"]
    level = 1
    current = thresholds[0]
    for index, threshold in enumerate(thresholds):
        if xp >= threshold:
            level = index + 1
            current = threshold
        else:
            break
    if level < len(thresholds):
        next_level = thresholds[level]
    else:
        current = thresholds[-1] + (level - len(thresholds)) * 200
        while xp >= current + 200:
            level += 1
            current += 200
        next_level = current + 200
    return level, current, next_level
