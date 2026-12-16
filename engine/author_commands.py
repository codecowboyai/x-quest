"""CLI handlers for the private author list and batched checks."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path


def _author_in_cooldown(author, now=None):
    value = (author or {}).get("lastOpportunityAt")
    if not value:
        return False
    try:
        selected = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return False
    now = now or datetime.now(timezone.utc)
    return now - selected < timedelta(days=7)


def run(a, state, path):
    from .cli import _day, _json, _read_use
    from .state import now_utc, save
    if a.command == "authors":
        from .authors import normalize as normalize_author

        if a.action == "list":
            approved_handles = {row.get("handle", "").lower() for row in state.get("authors", [])}
            suggestions = [row for row in state.get("authorCandidates", []) if row.get("handle", "").lower() not in approved_handles]
            _json(
                {
                    "approved": state.get("authors", []),
                    "suggestions": [{**row, "number": row.get("suggestionNumber", index)} for index, row in enumerate(suggestions, 1)],
                    "authorSettings": state.get("authorSettings", {}),
                }
            )
            return 0
        if a.action == "radar":
            from .authors import update_settings

            choice = "1" if a.setting == "on" else "off" if a.setting == "off" else a.setting
            state["authorSettings"] = update_settings(state.get("authorSettings"), choice)
            save(state, path)
            _json({"status": "updated", "authorSettings": state["authorSettings"]})
            return 0
        if a.action == "candidates":
            raw = json.loads(Path(a.file).read_text(encoding="utf8"))
            raw = raw if isinstance(raw, list) else [raw]
            if len(raw) > 100:
                raise ValueError("Author search is limited to 100 candidates.")
            _read_use(state, a.plan_id, a.used, {"author-search"})
            from .authors import rank_candidates

            ranked = [{**row, "suggestionNumber": index} for index, row in enumerate(rank_candidates(state, raw), 1)]
            state["authorCandidates"] = ranked
            save(state, path)
            _json({"suggestions": [{**row, "number": row["suggestionNumber"]} for row in ranked], "count": len(ranked)})
            return 0
        if a.action == "approve":
            candidates = state.get("authorCandidates", [])
            if a.all:
                if a.handles or a.numbers:
                    raise ValueError("Choose only one of --all, --handles, or --numbers.")
                selected = candidates
            elif a.numbers:
                if a.handles:
                    raise ValueError("Choose either --handles or --numbers.")
                try:
                    indexes = [int(value.strip()) for value in a.numbers.split(",")]
                except ValueError as exc:
                    raise ValueError("Suggestion numbers must be comma-separated positive integers.") from exc
                available = {row.get("suggestionNumber", index): row for index, row in enumerate(candidates, 1)}
                if not indexes or len(indexes) != len(set(indexes)) or any(index not in available for index in indexes):
                    raise ValueError("One or more suggestion numbers are not in the last shown list.")
                selected = [available[index] for index in indexes]
            elif a.handles:
                wanted = {normalize_author(x).lower() for x in a.handles.split(",") if x.strip()}
                selected = [row for row in candidates if row["handle"].lower() in wanted]
                missing = wanted - {row["handle"].lower() for row in selected}
                if missing:
                    raise ValueError("One or more handles are not in the suggestion list.")
            else:
                raise ValueError("Choose --all, --handles, or --numbers.")
            approved = state.setdefault("authors", [])
            old_approved = {row["handle"].lower() for row in approved}
            newly_selected = [row for row in selected if row["handle"].lower() not in old_approved]
            for row in selected:
                if any(
                    existing["handle"].lower() == row["handle"].lower()
                    or (row.get("authorId") and existing.get("authorId") == row["authorId"])
                    for existing in approved
                ):
                    continue
                if len(approved) >= 15:
                    raise ValueError("Author list is limited to 15; remove an author first.")
                approved.append(
                    {
                        "handle": row["handle"],
                        "authorId": row.get("authorId"),
                        "followers": row.get("followers"),
                        "tier": row["tier"],
                        "topics": row.get("topics", []),
                        "source": "suggested",
                        "approvedAt": now_utc(),
                        "lastSeenPostId": row.get("lastSeenPostId"),
                        "lastCheckedAt": None,
                        "muted": False,
                    }
                )
            approved_handles = {row.get("handle", "").lower() for row in approved}
            state["authorCandidates"] = [row for row in candidates if row.get("handle", "").lower() not in approved_handles]
            save(state, path)
            numbered = [{**row, "number": row.get("suggestionNumber", index)} for index, row in enumerate(state["authorCandidates"], 1)]
            from .authors import format_local_time
            from zoneinfo import ZoneInfo
            today = _day(state)
            fresh_posts = []
            for row in newly_selected:
                observed = row.get("recentPostAt")
                post_id = row.get("recentPostId")
                excerpt = " ".join(str(row.get("excerpt") or "").split())[:240]
                try:
                    dt = datetime.fromisoformat(observed.replace("Z", "+00:00"))
                    local = dt.astimezone(ZoneInfo(state["player"]["timezone"]))
                except (AttributeError, ValueError, TypeError):
                    continue
                if not post_id or not excerpt or local.date().isoformat() != today:
                    continue
                topic = next(iter(row.get("matchedTopics") or row.get("topics") or state["player"].get("topics") or []), "your topic")
                fresh_posts.append({"handle": row["handle"], "excerpt": excerpt,
                    "localTime": format_local_time(local.strftime("%H:%M"), state["player"]["timezone"]),
                    "url": f"https://x.com/{row['handle'].lstrip('@')}/status/{post_id}",
                    "replyAngle": f"Ask one specific, open question about {topic}."})
            _json({"approved": approved, "suggestions": numbered, "freshPosts": fresh_posts[:len(newly_selected)],
                   "freshPostsMessage": None if fresh_posts else "No fresh posts are available yet. You can check authors later.",
                   "readsUsed": 0})
            return 0
        if a.action == "add":
            handle = normalize_author(a.handle)
            authors_list = state.setdefault("authors", [])
            if any(row["handle"].lower() == handle.lower() for row in authors_list):
                raise ValueError("Author is already in your list.")
            if len(authors_list) >= 15:
                raise ValueError("Author list is limited to 15; remove an author first.")
            authors_list.append(
                {
                    "handle": handle,
                    "authorId": None,
                    "followers": None,
                    "tier": a.tier or "unknown",
                    "topics": [],
                    "source": "manual",
                    "approvedAt": now_utc(),
                    "lastSeenPostId": None,
                    "lastCheckedAt": None,
                    "muted": False,
                    "verified": False,
                }
            )
            save(state, path)
            _json({"author": authors_list[-1]})
            return 0
        if a.action in {"remove", "mute", "unmute"}:
            handle = normalize_author(a.handle)
            authors_list = state.setdefault("authors", [])
            match = next((row for row in authors_list if row["handle"].lower() == handle.lower()), None)
            if match is None:
                raise ValueError("Author is not in your list.")
            if a.action == "remove":
                state["authors"] = [row for row in authors_list if row is not match]
            else:
                match["muted"] = a.action == "mute"
            save(state, path)
            _json({"status": a.action + "d" if a.action != "mute" else "muted", "authors": state["authors"]})
            return 0
        if a.action == "check":
            rows = json.loads(Path(a.file).read_text(encoding="utf8"))
            rows = rows if isinstance(rows, list) else [rows]
            if len(rows) > 100:
                raise ValueError("An author check is limited to 100 post results.")
            used = _read_use(state, a.plan_id, a.used, {"author-check"})
            read_id = used[0]
            marker = next(
                read["purpose"].removeprefix("author check ")
                for read in state["readPlans"][a.plan_id]["reads"]
                if read["readId"] == read_id
            )
            if marker in state.get("authorCheckDates", []):
                raise ValueError("This author check window has already been used.")
            from .authors import _schema, normalize as normalize_author
            from jsonschema import Draft202012Validator, FormatChecker

            validator = Draft202012Validator(_schema(), format_checker=FormatChecker())
            approved = {row["handle"].lower(): row for row in state.get("authors", [])}
            candidates = []
            for row in rows:
                try:
                    validator.validate(row)
                except Exception as exc:
                    raise ValueError("Author post data does not match its schema.") from exc
                handle = normalize_author(row["authorHandle"])
                author = approved.get(handle.lower())
                if not author or author.get("muted") or not row.get("recentPostId"):
                    continue
                if _author_in_cooldown(author):
                    continue
                recent = datetime.fromisoformat(row["recentPostAt"].replace("Z", "+00:00")) if row.get("recentPostAt") else None
                if not recent or datetime.now(timezone.utc) - recent > timedelta(hours=6):
                    continue
                if row["recentPostId"] in state["seenOpportunityIds"] or row["recentPostId"] == author.get("lastSeenPostId"):
                    continue
                if author.get("lastCheckedAt") and recent <= datetime.fromisoformat(author["lastCheckedAt"].replace("Z", "+00:00")):
                    continue
                candidates.append((len(row.get("matchedTopics", [])), (row.get("metrics") or {}).get("reply") or 0, recent, handle.lower(), row, author))
            candidates.sort(key=lambda item: (-item[0], -item[1], -item[2].timestamp(), item[3]))
            selected = candidates[0] if candidates else None
            today = _day(state)
            state.setdefault("authorCheckDates", []).append(marker)
            state["authorCheckDates"] = state["authorCheckDates"][-90:]
            for row in rows:
                try:
                    author = approved.get(normalize_author(row.get("authorHandle" )).lower())
                except ValueError:
                    author = None
                if author:
                    author["lastCheckedAt"] = now_utc()
                    if row.get("recentPostId"):
                        author["lastSeenPostId"] = row["recentPostId"]
            result = None
            if selected and (state.get("daily", {}).get(today) or {}).get("status") == "assigned":
                notifications = []
                # Keep every screened fresh result available for the next
                # selection; only the top ranked result creates a notice.
                for index, candidate in enumerate(candidates):
                    _, _, _, _, row, author = candidate
                    post_id = row["recentPostId"]
                    state["seenOpportunityIds"].append(post_id)
                    result_row = {
                        "authorHandle": author["handle"],
                        "authorId": author.get("authorId"),
                        "followers": author.get("followers"),
                        "postId": post_id,
                        "conversationId": row.get("conversationId") or post_id,
                        "createdAt": row["recentPostAt"],
                        "topics": row["matchedTopics"],
                        "excerpt": row.get("excerpt"),
                        "source": "author",
                        "tier": author["tier"],
                        "metrics": row.get("metrics"),
                        "date": today,
                    }
                    state.setdefault("opportunityPool", []).append(result_row)
                    if index == 0:
                        result = result_row
                        author["lastOpportunityAt"] = now_utc()
                        notifications.append(result_row)
                state["seenOpportunityIds"] = state["seenOpportunityIds"][-500:]
                state["opportunityPool"] = state["opportunityPool"][-15:]
            else:
                notifications = []
            save(state, path)
            _json({"status": "checked", "opportunity": result, "notifications": notifications})
            return 0
