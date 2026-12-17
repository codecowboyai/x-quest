"""Daily quest choice, candidate screening, ranking, and target privacy."""

from __future__ import annotations
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import hashlib, json, re
from jsonschema import Draft202012Validator, FormatChecker
from .resources import read_text


def missions():
    return json.loads(read_text("config", "missions.json"))


def validate_candidate(row):
    schema = json.loads(read_text("schemas", "candidate.schema.json"))
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(row)
    created = datetime.fromisoformat(row["createdAt"].replace("Z", "+00:00"))
    if created.tzinfo is None:
        raise ValueError("Candidate createdAt must include a timezone.")


def _cutoff(row, now):
    try:
        created = datetime.fromisoformat(row["createdAt"].replace("Z", "+00:00"))
    except Exception:
        return False
    if created.tzinfo is None:
        return False
    return now - created <= timedelta(hours=24) and created <= now + timedelta(
        minutes=5
    )


def reject_reason(state, row, kind, now=None):
    validate_candidate(row)
    now = now or datetime.now(timezone.utc)
    p = state["player"]
    if not _cutoff(row, now):
        return "older-than-24h"
    if row["lang"].lower().split("-")[0] != p["lang"].lower().split("-")[0]:
        return "language-mismatch"
    if not row["excerpt"].strip():
        return "empty-excerpt"
    if p.get("playerIdKnown") and row["authorId"] == p.get("playerId"):
        return "own-post"
    if (
        not p.get("playerIdKnown")
        and row["authorHandle"].lower() == p["handle"].lower()
    ):
        return "own-post"
    if row["conversationId"] in state.get("repliedConversations", []) or any(
        c.get("conversationId") == row["conversationId"]
        for c in state.get("contacts", [])
        if c.get("repliedByPlayer")
    ):
        return "already-replied"
    if row["authorHandle"].lower() in {x.lower() for x in p.get("skipList", [])}:
        return "skipped-author"
    if row["authorHandle"].lower() in {
        author["handle"].lower()
        for author in state.get("authors", [])
        if author.get("muted")
    }:
        return "muted-author"
    today = date.fromisoformat(
        now.astimezone(__import__("zoneinfo").ZoneInfo(p["timezone"]))
        .date()
        .isoformat()
    )
    for used in state.get("targetHistory", []):
        try:
            old = date.fromisoformat(used["date"])
        except Exception:
            continue
        if used.get("postId") == row["postId"] and today - old <= timedelta(days=14):
            return "recent-target"
        if (
            row.get("authorHandle")
            and (used.get("authorHandle") or "").lower() == row["authorHandle"].lower()
            and today - old < timedelta(days=7)
        ):
            return "recent-author"
    cfg = json.loads(read_text("config", "candidate-filters.json"))
    text = row["excerpt"].casefold()
    if kind == "answer-question" and not row["isQuestion"]:
        return "not-a-question"
    if any(term in text for term in cfg["denylist"]):
        return "denylist"
    if any(re.search(pattern, text) for pattern in cfg["spamPatterns"]):
        return "spam"
    return None


def rank_candidates(state, rows, kind, now=None):
    now = now or datetime.now(timezone.utc)
    p = state["player"]
    survivors = []
    for row in rows:
        try:
            reason = reject_reason(state, row, kind, now)
        except Exception:
            reason = "invalid-schema"
        if reason is None:
            followers = row.get("authorFollowers")
            neutral = followers is None
            peer = neutral or max(1, p["followers"] * 0.3) <= followers <= max(
                1, p["followers"] * 30
            )
            age = (
                now - datetime.fromisoformat(row["createdAt"].replace("Z", "+00:00"))
            ).total_seconds()
            replies = (row.get("metrics") or {}).get("reply")
            survivors.append(
                (
                    {"connect": 0, "author": 1, "topic": 2}.get(
                        row.get("source", "topic"), 2
                    ),
                    not peer,
                    kind == "answer-question" and not row["isQuestion"],
                    replies if isinstance(replies, int) else 10**9,
                    age,
                    row["postId"],
                    row,
                )
            )
    survivors.sort(key=lambda x: x[:6])
    return [x[-1] for x in survivors]


def choose_type(state, day):
    cfg = missions()
    allowed = cfg["timeBudget"][str(state["player"]["minutes"])]
    contacts = [
        c
        for c in state.get("contacts", [])
        if not c.get("usedAt")
        or (date.fromisoformat(day) - date.fromisoformat(c["usedAt"][:10])).days >= 7
    ]
    allowed = [k for k in allowed if k != "follow-up" or contacts]
    prior = state.get("lastQuestType")
    eligible = [k for k in allowed if k != prior]
    if not eligible:
        eligible = allowed
    seed = hashlib.sha256(f"{state['player']['handle']}|{day}".encode()).digest()
    return eligible[int.from_bytes(seed[:8], "big") % len(eligible)]


def assign(state, day, kind=None):
    cfg = missions()
    kind = kind or choose_type(state, day)
    definition = cfg["types"][kind]
    topic = (state["player"].get("topics") or ["your field"])[0]
    selected_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    row = {
        "date": day,
        "type": kind,
        "title": definition["title"],
        "brief": definition["fallback"].replace("{topic}", topic),
        "status": "assigned",
        "target": None,
        "reason": None,
        "angle": None,
        "selectedAt": selected_at,
        "swapUsed": False,
    }
    if kind == "original-idea":
        zone_name = state["player"].get("timezone", "UTC")
        selected_local = datetime.fromisoformat(selected_at.replace("Z", "+00:00")).astimezone(ZoneInfo(zone_name))
        from .authors import format_local_time

        assigned_time = format_local_time(selected_local.strftime("%H:%M"), zone_name)
        row["topic"] = topic
        row["reason"] = f"An original post about {topic} can start a useful conversation from your own experience."
        row["angle"] = f"Share one specific lesson, observation, or experiment about {topic}."
        row["winCondition"] = f"Post one original idea about {topic} after {assigned_time}. It must not be a reply, quote, or repost."
    elif kind == "follow-up":
        candidates = sorted(
            (
                c
                for c in state.get("contacts", [])
                if not c.get("usedAt")
                or (date.fromisoformat(day) - date.fromisoformat(c["usedAt"][:10])).days
                >= 7
            ),
            key=lambda c: c.get("createdAt", ""),
            reverse=True,
        )
        if candidates:
            c = candidates[0]
            row["target"] = {
                k: c[k]
                for k in ("postId", "conversationId", "authorId", "authorHandle", "source", "authorTier")
                if k in c
            }
            row["reason"] = "previous conversation with someone who replied back"
            if c.get("postId"):
                state["targetHistory"].append(
                    {"postId": c["postId"], "date": day, "authorHandle": c.get("authorHandle")}
                )
    elif definition["target"]:
        from .opportunities import rank_opportunities

        ranked = rank_opportunities(state, state.get("candidatePool", []), kind)
        if ranked:
            c = ranked[0]
            row["target"] = {
                k: c[k]
                for k in ("postId", "conversationId", "authorId", "authorHandle", "source", "authorTier")
                if k in c
            }
            age_hours = max(
                0,
                (
                    datetime.now(timezone.utc)
                    - datetime.fromisoformat(c["createdAt"].replace("Z", "+00:00"))
                ).total_seconds() / 3600,
            )
            age = "<1h" if age_hours < 1 else f"{int(age_hours)}h"
            count = (c.get("metrics") or {}).get("reply")
            source = c.get("source", "topic")
            description = {
                "connect": "Connect conversation",
                "author": "Fresh post from an approved author",
            }.get(source)
            if description is None:
                topic = c.get("matchedTopic") or "your topic"
                description = f"About {topic}"
            row["reason"] = f"{description} · {count if count is not None else 'unknown'} replies · {age} old"
            state["targetHistory"].append(
                {"postId": c["postId"], "date": day, "authorHandle": c.get("authorHandle")}
            )
            row["brief"] = "Contribute one useful point to this conversation."
    row["targetType"] = kind
    state["lastQuestType"] = kind
    return row
