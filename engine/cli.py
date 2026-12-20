"""X Quest command line. The engine is offline; the bot supplies read results."""

from __future__ import annotations
import json, sys, re, os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from .state import (
    VERSION,
    SCHEMA,
    StateError,
    load,
    save,
    new_state,
    local_day,
    now_utc,
    resolve_state_path,
    ignored_legacy_state,
    read_budget,
    LEGACY_STATE,
)
from .goals import suggestions, milestones, LIMIT, beyond_challenge
from .quests import (
    assign,
    choose_type,
    missions,
    rank_candidates,
    validate_candidate,
    reject_reason,
)
from .command_parser import COMMANDS, Parser, parser
from .progress import (
    _award, _complete, _finale, _maybe_finish_badge, _milestone_awards, _new_badge, _rank, _update_streak, streak_explanation,
)







def _json(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _day(state):
    return local_day(state)


def _purge_expired(state):
    """Drop ephemeral X excerpts and reads when the player returns next day."""
    today = _day(state)
    changed = False
    if state.get("poolDate") != today and state.get("candidatePool"):
        state["candidatePool"] = []
        changed = True
    if state.get("opportunityPool"):
        fresh = [row for row in state["opportunityPool"] if row.get("date") == today]
        if len(fresh) != len(state["opportunityPool"]):
            state["opportunityPool"] = fresh
            changed = True
    zone = ZoneInfo(state["player"]["timezone"])
    for candidate in state.get("authorCandidates", []):
        try:
            observed = datetime.fromisoformat((candidate.get("recentPostAt") or "").replace("Z", "+00:00"))
            fresh_day = observed.astimezone(zone).date().isoformat()
        except (AttributeError, ValueError, TypeError):
            fresh_day = None
        if fresh_day != today and candidate.pop("excerpt", None) is not None:
            changed = True
    before = len(state["readLedger"])
    state["readLedger"] = [
        row
        for row in state["readLedger"]
        if 0 <= (date.fromisoformat(today) - date.fromisoformat(row["date"])).days < 14
    ]
    changed |= len(state["readLedger"]) != before
    expired = [key for key, plan in state["readPlans"].items() if plan["date"] != today]
    for key in expired:
        state["readPlans"].pop(key)
    return changed or bool(expired)


def _clean_topics(value):
    rows = [x.strip() for x in value.split(",") if x.strip()]
    if not 1 <= len(rows) <= 3:
        raise ValueError("Choose one to three topics.")
    if any(len(x) > 60 for x in rows):
        raise ValueError("Each topic must be 60 characters or fewer.")
    return rows


def _goal_options(baseline):
    labels = ("Steady", "Stretch", "Bold")
    notes = ("A smaller first milestone.", "A balanced challenge.", "A bigger challenge; pace varies.")
    return [{"label": labels[i], "target": target, "delta": target - baseline, "note": notes[i]}
            for i, target in enumerate(suggestions(baseline))]


def _day_index(state, day=None):
    day = day or _day(state)
    start = date.fromisoformat(state["challenge"]["startedOn"])
    return (date.fromisoformat(day) - start).days + 1


def _ensure_today(state):
    day = _day(state)
    today_index = _day_index(state, day)
    # Purge target excerpts and expired reservations at the local-day boundary.
    if state.get("poolDate") != day:
        state["candidatePool"] = []
        state["opportunityPool"] = [
            row for row in state.get("opportunityPool", []) if row.get("date") == day
        ]
        state["poolDate"] = day
    state["readLedger"] = [
        r
        for r in state["readLedger"]
        if (date.fromisoformat(day) - date.fromisoformat(r["date"])).days < 14
    ]
    for usage_day, usage in (state.get("readUsage") or {}).items():
        if usage_day != day and usage.get("pendingPlanned"):
            usage["pendingPlanned"] = 0
            usage["pendingKinds"] = {}
    for pid, plan in list(state["readPlans"].items()):
        if plan["date"] != day:
            state["readPlans"].pop(pid, None)
    # Fill elapsed local challenge days, even when the player never opened the
    # bot. This keeps streaks and weekly recaps honest after a gap.
    challenge_start = date.fromisoformat(state["challenge"]["startedOn"])
    elapsed_days = min(30, max(0, today_index - 1))
    for offset in range(elapsed_days):
        old_day = (challenge_start + timedelta(days=offset)).isoformat()
        old = state["daily"].get(old_day)
        if old is None:
            state["daily"][old_day] = {
                "date": old_day,
                "status": "missed",
                "questType": None,
                "quest": None,
            }
        elif old.get("status") == "assigned":
            old["status"] = "missed"
            if old.get("quest"):
                old["quest"]["status"] = "missed"
    for old_day, old in state.get("daily", {}).items():
        if old.get("status") == "done-pending" and old.get("completedAt"):
            try:
                overdue = datetime.now(timezone.utc) - datetime.fromisoformat(
                    old["completedAt"].replace("Z", "+00:00")
                ) >= timedelta(hours=48)
            except ValueError:
                overdue = False
            if overdue:
                _complete(state, old_day, "self-reported")
    after_challenge = today_index > 30
    today_index = max(1, min(30, today_index))
    state["challenge"]["day"] = today_index
    if after_challenge:
        last_day = (
            date.fromisoformat(state["challenge"]["startedOn"]) + timedelta(days=29)
        ).isoformat()
        state["quest"] = (state.get("daily", {}).get(last_day) or {}).get("quest")
        if state["quest"] is None:
            state["quest"] = {}
        _maybe_finish_badge(state)
        _update_streak(state, last_day)
        return day
    record = state["daily"].get(day)
    if record is None:
        quest = assign(state, day)
        state["quest"] = quest
        record = {
            "date": day,
            "status": "assigned",
            "questType": quest["type"],
            "quest": quest,
        }
        state["daily"][day] = record
    else:
        state["quest"] = record.get("quest")
    _update_streak(state, day)
    return day


def _read_use(state, plan_id, used, kinds=None):
    if plan_id not in state["readPlans"]:
        raise ValueError("Unknown or expired read plan.")
    plan = state["readPlans"][plan_id]
    if plan["date"] != _day(state):
        raise ValueError("Read plan expired at the local day boundary.")
    ids = [x.strip() for x in used.split(",") if x.strip()]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Provide planned read IDs with --used.")
    planned = {x["readId"]: x for x in plan["reads"]}
    for rid in ids:
        if rid not in planned or rid in plan["used"]:
            raise ValueError(f"Read ID {rid} was not available in this plan.")
        if kinds and planned[rid]["kind"] not in kinds:
            raise ValueError(f"Read ID {rid} is not valid for this command.")
    day = _day(state)
    usage_all = state.setdefault("readUsage", {})
    if day not in usage_all:
        legacy = [row for row in state.get("readLedger", []) if row.get("date") == day]
        initial_kinds = {}
        for row in legacy:
            kind = row.get("kind", "other")
            initial_kinds[kind] = initial_kinds.get(kind, 0) + 1
        usage_all[day] = {"used": len(legacy), "kinds": initial_kinds}
    for rid in ids:
        read = planned[rid]
        plan["used"].append(rid)
        state["readLedger"].append(
            {
                "date": _day(state),
                "planId": plan_id,
                "readId": rid,
                "kind": read["kind"],
                "purpose": read["purpose"],
                "usedAt": now_utc(),
            }
        )
        day_usage = state.setdefault("readUsage", {}).setdefault(_day(state), {"used": 0, "kinds": {}})
        day_usage["used"] = int(day_usage.get("used", 0)) + 1
        kinds_used = day_usage.setdefault("kinds", {})
        kinds_used[read["kind"]] = int(kinds_used.get(read["kind"], 0)) + 1
        pending_kinds = day_usage.setdefault("pendingKinds", {})
        if pending_kinds.get(read["kind"], 0):
            pending_kinds[read["kind"]] -= 1
            if pending_kinds[read["kind"]] <= 0:
                pending_kinds.pop(read["kind"], None)
        day_usage["pendingPlanned"] = max(0, int(day_usage.get("pendingPlanned", 0)) - 1)
    return ids


def _release_unused_reads(state, plan_id):
    """Close an ingested plan without charging reads the bot never made."""
    plan = state["readPlans"].get(plan_id)
    if not plan:
        return []
    used = set(plan.get("used") or [])
    released = [row.get("readId") for row in plan.get("reads", []) if row.get("readId") not in used]
    plan["reads"] = [row for row in plan.get("reads", []) if row.get("readId") in used]
    day = plan.get("date")
    if not day:
        return released
    pending = [
        row
        for item in state.get("readPlans", {}).values()
        if item.get("date") == day
        for row in item.get("reads", [])
        if row.get("readId") not in set(item.get("used") or [])
    ]
    usage = state.setdefault("readUsage", {}).setdefault(day, {"used": 0, "kinds": {}})
    usage["pendingPlanned"] = len(pending)
    usage["pendingKinds"] = {}
    for row in pending:
        kind = row.get("kind", "other")
        usage["pendingKinds"][kind] = usage["pendingKinds"].get(kind, 0) + 1
    return released


def _next_plan_id(state, day):
    sequence = state.setdefault("planSequence", {})
    for old_day in list(sequence):
        if (date.fromisoformat(day) - date.fromisoformat(old_day)).days > 14:
            sequence.pop(old_day, None)
    sequence[day] = int(sequence.get(day, 0)) + 1
    return f"p-{day.replace('-', '')}-{sequence[day]:03d}"


def _normalize_observation(raw, state, usernames=None):
    """Map X post/profile fields to transient engine observation fields."""
    row = dict(raw)
    if "id" in row and "postId" not in row:
        references = row.get("referenced_tweets") or []
        references = [ref for ref in references if isinstance(ref, dict) and ref.get("id")]
        by_type = {ref.get("type"): str(ref["id"]) for ref in references}
        reply_to = by_type.get("replied_to")
        if reply_to or row.get("in_reply_to_user_id"):
            kind = "reply"
        elif "retweeted" in by_type:
            kind = "repost"
        elif "quoted" in by_type:
            kind = "quote"
        else:
            kind = "original"
        author_id = row.get("author_id")
        includes = row.get("includes") or {}
        included_users = includes.get("users") or []
        username_by_id = dict(usernames or {})
        username_by_id.update({
            str(user.get("id")): user.get("username")
            for user in included_users
            if isinstance(user, dict) and user.get("id") and user.get("username")
        })
        player_id = (state.get("player") or {}).get("playerId")
        return {
            "postId": str(row["id"]),
            "type": kind,
            "conversationId": reply_to or str(row["id"]),
            "inReplyToPostId": reply_to,
            "inReplyToUserId": row.get("in_reply_to_user_id"),
            "referencedPostIds": [str(ref["id"]) for ref in references],
            "createdAt": row.get("created_at"),
            "isReplyByOther": bool(player_id and author_id and str(author_id) != str(player_id)),
            "authorId": str(author_id) if author_id is not None else None,
            "authorHandle": (
                "@" + str(username_by_id[str(author_id)]).lstrip("@")
                if author_id is not None and str(author_id) in username_by_id
                else None
            ),
            "text": row.get("text") or "",
            "metrics": row.get("public_metrics"),
        }
    row.setdefault("inReplyToUserId", None)
    row.setdefault("referencedPostIds", [])
    row.setdefault("text", "")
    row.setdefault("conversationId", row.get("inReplyToPostId") or row.get("postId", ""))
    return row


def _no_read_reason(state, args, day):
    remaining = read_budget(state, day)
    if getattr(args, "opportunities", False):
        if day in state.get("connectSearchDates", []):
            return "connect search already used today"
        row = state.get("daily", {}).get(day) or {}
        if row.get("status") != "assigned" or (state.get("quest") or {}).get("status") != "assigned":
            return "no assigned quest for connect search"
    if remaining["used"] + remaining["pendingPlanned"] >= remaining["cap"]:
        return "budget used"
    if getattr(args, "authors", False):
        if len(state.get("authors") or []) >= 15:
            return "authors already approved"
        if any(row.get("date") == day and row.get("kind") == "author-search" for row in state.get("readLedger", [])):
            return "author search already used today"
        return "author discovery is not available for the current quest state"
    if getattr(args, "check_authors", False):
        authors_list = [row for row in state.get("authors", []) if not row.get("muted")]
        if not authors_list:
            return "no authors approved"
        from .authors import format_local_time, in_quiet_hours

        zone = ZoneInfo(state["player"]["timezone"])
        local = datetime.now(zone)
        if in_quiet_hours(state.get("authorSettings", {}), local.time()):
            return "outside the configured check window"
        row = state.get("daily", {}).get(day) or {}
        if row.get("status") != "assigned" or (state.get("quest") or {}).get("status") != "assigned":
            return "no assigned quest for an author check"
        settings = state.get("authorSettings", {})
        times = settings.get("times", ["09:00", "13:00", "18:00"])
        count = min(int(settings.get("checks", 0) or 3), len(times), 3)
        current = local.strftime("%H:%M")
        next_time = next((value for value in times[:count] if value > current), times[0] if count else None)
        if next_time:
            suffix = " tomorrow" if next_time <= current else ""
            return f"next check at {format_local_time(next_time, state['player']['timezone'])}{suffix}"
        return "author checks are off"
    if getattr(args, "opportunities", False):
        available = max(0, remaining["cap"] - remaining["used"] - remaining["pendingPlanned"])
        return "verification reserve protected" if available <= 4 else "connect search not needed"
    return "no reads needed"


def run(a):
    explicit_state = bool(getattr(a, "state", None) or os.environ.get("X_QUEST_STATE"))
    if not explicit_state and ignored_legacy_state():
        print(
            "x-quest: ignoring an unsupported legacy state; using workspace-local state.",
            file=sys.stderr,
        )
    path = (
        Path(a.state).expanduser()
        if getattr(a, "state", None)
        else resolve_state_path()
    )
    if not explicit_state and path == LEGACY_STATE and path.exists():
        fallback_state = load(path)
        player = fallback_state["player"]
        started = (fallback_state.get("challenge") or {}).get("startedOn", "unknown")
        print(
            f"Using existing fallback state for {player.get('handle', 'player')} "
            f"(challenge started {started}).",
            file=sys.stderr,
        )
    if a.command == "goal" and a.action == "suggest":
        if not 0 <= a.followers < LIMIT:
            raise ValueError("Follower baseline must be between zero and below 10,000,000.")
        _json({"baseline": a.followers, "suggestions": suggestions(a.followers),
               "options": _goal_options(a.followers), "customAllowed": True,
               "note": "Custom goals are allowed."})
        return 0
    if a.command == "help" or getattr(a, "_help", False):
        if a.raw:
            print(COMMANDS)
            return 0
        result = {
            "type": "help",
            "title": "X Quest",
            "message": "Choose a useful quest, do it yourself on X, then sync to review what could be verified.",
            "actions": [
                {"say": "quest", "what": "See today's action and win condition."},
                {"say": "done", "what": "Mark the quest complete for verification."},
                {"say": "status", "what": "Review XP, streak, goal, badges, and reads."},
                {"say": "wrapup", "what": "Get a no-read end-of-day summary."},
                {"say": "share", "what": "Prepare a share draft or card."},
                {"say": "dashboard", "what": "Open the local dashboard."},
                {"say": "sync", "what": "Plan a data check and verify activity."},
                {"say": "authors", "what": "Review Author Radar and suggestions."},
                {"say": "feedback", "what": "Report a bug or suggest an improvement."},
            ],
            "howToPlay": ["Choose one quest", "Do it yourself on X", "Sync and review"],
        }
        if not path.exists():
            from .welcome import payload as welcome_payload

            result["welcome"] = welcome_payload()
        _json(result)
        return 0
    if a.command == "welcome":
        from .welcome import payload as welcome_payload, render as render_welcome

        current = load(path) if path.exists() else None
        result = welcome_payload(current)
        if a.mark_shown and current is not None:
            current["welcomeShown"] = True
            save(current, path)
            result["alreadyShown"] = True
        if a.out:
            try:
                result["imagePath"] = str(render_welcome(Path(a.out).expanduser()))
            except Exception as exc:
                raise ValueError("Could not write the requested welcome card.") from exc
        _json(result)
        return 0
    if a.command == "feedback":
        if a.action is None:
            _json({
                "type": "feedback-prompt",
                "prompt": "Tell me what happened or what you would like X Quest to do. Choose a kind and write your message.",
                "kinds": ["bug", "idea", "praise", "question"],
                "required": ["kind", "message"],
            })
            return 0
        from .feedback import draft as make_feedback_draft

        feedback_state = None
        if a.include_diagnostics and path.exists():
            try:
                feedback_state = load(path)
            except (OSError, StateError, ValueError):
                feedback_state = None
        result = make_feedback_draft(
            a.kind,
            a.message,
            feedback_state,
            a.include_diagnostics,
            a.diagnostic_command,
            a.error,
        )
        _json(result)
        return 0
    if a.command == "authors" and a.action == "list" and not path.exists():
        _json({"approved": [], "suggestions": [], "authorSettings": {"checks": 0}})
        return 0
    if a.command == "start":
        if path.exists():
            print('{"status":"exists"}')
            return 1
        if a.followers < 0 or a.followers > LIMIT:
            raise ValueError("Follower baseline must be between zero and 10,000,000.")
        if not re.fullmatch(r"@?[A-Za-z0-9_]{1,40}", a.handle):
            raise ValueError("Handle must be an X username with at most 40 characters.")
        if a.read_cap < 4 or a.read_cap > 20:
            raise ValueError("Read cap must be between 4 and 20.")
        if not 0 <= a.onboarding_reads <= a.read_cap - 4:
            raise ValueError("Onboarding reads must fit the daily cap while preserving four verification reads.")
        try:
            ZoneInfo(a.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Timezone must be a valid IANA name.")
        topics = _clean_topics(a.topics)
        goal = a.goal
        if not re.fullmatch(r"[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8})*", a.lang):
            raise ValueError("Language must be a BCP-47 style tag.")
        options = suggestions(a.followers)
        if goal == "suggested":
            if not options:
                raise ValueError(
                    "No valid follower goal exists below the 10,000,000 limit."
                )
            goal = options[0]
        else:
            try:
                goal = int(goal)
            except (TypeError, ValueError) as exc:
                raise ValueError("Goal must be a number or 'suggested'.") from exc
        if goal <= a.followers or goal > LIMIT:
            raise ValueError("Goal must be above baseline and at most 10,000,000.")
        if a.goal == "suggested" and goal not in options:
            raise ValueError("Choose one of the suggested goals or pass --goal.")
        state = new_state(
            a.handle,
            a.followers,
            a.baseline_source,
            a.timezone,
            topics,
            a.minutes,
            goal,
            a.player_id,
            a.lang,
            a.read_cap,
        )
        if a.onboarding_reads and a.baseline_source == "public":
            state["readLedger"].append(
                {
                    "date": _day(state),
                    "planId": "onboarding",
                    "readId": "baseline-profile",
                    "kind": "profile",
                    "purpose": "initial follower baseline",
                    "usedAt": now_utc(),
                }
            )
            usage = state.setdefault("readUsage", {}).setdefault(_day(state), {"used": 0, "kinds": {}})
            usage["used"] += 1
            usage["kinds"]["profile"] = usage["kinds"].get("profile", 0) + 1
        extra_reads = a.onboarding_reads - (1 if a.baseline_source == "public" and a.onboarding_reads else 0)
        for index in range(extra_reads):
            state["readLedger"].append({"date": _day(state), "planId": "onboarding",
                "readId": f"onboarding-{index + 1}", "kind": "onboarding",
                "purpose": "topic evidence during onboarding", "usedAt": now_utc()})
        if extra_reads:
            usage = state.setdefault("readUsage", {}).setdefault(_day(state), {"used": 0, "kinds": {}})
            usage["used"] += extra_reads
            usage["kinds"]["onboarding"] = usage["kinds"].get("onboarding", 0) + extra_reads
        day = _ensure_today(state)
        save(state, path)
        _json(
            {
                "status": "started",
                "goalSuggestions": options,
                "goalOptions": _goal_options(a.followers),
                "beyondChallenge": beyond_challenge(goal, a.followers),
                "remaining": read_budget(state, day),
                "day": 1,
                "quest": state["quest"],
            }
        )
        return 0
    if a.command == "import":
        if path.exists() and not a.confirm:
            raise ValueError(
                "Import replaces the current profile; review the file and pass --confirm."
            )
        try:
            incoming = json.loads(Path(a.file).read_text())
        except Exception:
            raise ValueError("Import file is unreadable or malformed.")
        if incoming.get("schemaVersion") != 7:
            raise ValueError("Only X Quest schema v7 exports can be imported.")
        incoming = exportable(incoming)
        incoming["gameVersion"] = VERSION
        incoming.setdefault("readLedger", [])
        incoming.setdefault("readPlans", {})
        incoming.setdefault("contacts", [])
        incoming.setdefault("candidatePool", [])
        from .state import ensure_quest_fields

        ensure_quest_fields(incoming)
        save(incoming, path)
        _json({"status": "imported"})
        return 0
    if a.command == "reset":
        if not a.confirm:
            raise ValueError("Confirm reset with --confirm.")
        if path.exists():
            from .state import backup

            backup(path)
            path.unlink()
        _json({"status": "reset"})
        return 0
    if a.command == "demo":
        destination = Path(a.out or "/tmp/x-quest-demo")
        destination.mkdir(parents=True, exist_ok=True)
        state = new_state("@sample", 80, "manual", goal=120)
        today = date.fromisoformat(_day(state))
        start = today - timedelta(days=6)
        state["challenge"]["startedOn"] = start.isoformat()
        state["snapshots"][0]["localDate"] = start.isoformat()
        state["snapshots"][0]["observedAt"] = f"{start.isoformat()}T12:00:00Z"
        state["snapshots"].append(
            {
                "followers": 82,
                "observedAt": now_utc(),
                "source": "public",
                "localDate": today.isoformat(),
            }
        )
        for i in range(6):
            d = (start + timedelta(days=i)).isoformat()
            quest = assign(state, d, "join-conversation")
            state["quest"] = quest
            state["daily"][d] = {
                "date": d,
                "status": "assigned",
                "questType": "join-conversation",
                "quest": quest,
            }
            _complete(state, d, "verified")
        state["lastSync"] = now_utc()
        state["demoSynthetic"] = True
        _ensure_today(state)
        save(state, destination / "game-state.json")
        write_dashboard(state, destination / "dashboard.html")
        _json({"status": "demo", "synthetic": True, "folder": str(destination)})
        return 0
    state = load(path)
    if _purge_expired(state):
        save(state, path)
    if a.command == "authors":
        from .author_commands import run as run_author_command

        return run_author_command(a, state, path)
    if a.command == "profile":
        if a.action == "show":
            _json({**state["player"], "authorSettings": state["authorSettings"]})
            return 0
        p = state["player"]
        supplied = any(
            getattr(a, key) is not None
            for key in (
                "timezone",
                "topics",
                "minutes",
                "lang",
                "read_cap",
                "player_id",
                "skip_add",
                "skip_remove",
                "author_checks",
                "author_check_times",
                "quiet_hours",
            )
        )
        if not supplied:
            raise ValueError("Provide at least one profile setting to change.")
        if a.timezone:
            try:
                ZoneInfo(a.timezone)
            except (ZoneInfoNotFoundError, ValueError):
                raise ValueError("Timezone must be a valid IANA name.")
            p["timezone"] = a.timezone
        if a.topics:
            p["topics"] = _clean_topics(a.topics)
        if a.minutes:
            p["minutes"] = a.minutes
        if a.lang:
            if not re.fullmatch(r"[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8})*", a.lang):
                raise ValueError("Language must be a BCP-47 style tag.")
            p["lang"] = a.lang
        if a.read_cap is not None:
            if not 4 <= a.read_cap <= 20:
                raise ValueError("Read cap must be between 4 and 20.")
            p["readCap"] = a.read_cap
            state["readCap"] = a.read_cap
        if a.player_id:
            p["playerId"] = a.player_id
            p["playerIdKnown"] = True
        if a.skip_add:
            if a.skip_add not in p["skipList"]:
                p["skipList"].append(a.skip_add)
        if a.skip_remove:
            p["skipList"] = [
                x for x in p["skipList"] if x.lower() != a.skip_remove.lower()
            ]
        if a.author_checks is not None or a.author_check_times is not None or a.quiet_hours is not None:
            from .authors import update_settings

            state["authorSettings"] = update_settings(
                state.get("authorSettings"),
                a.author_checks,
                a.author_check_times,
                a.quiet_hours,
            )
        save(state, path)
        _json({**p, "authorSettings": state["authorSettings"]})
        return 0
    if a.command == "goal":
        p = state["player"]
        if a.action == "show":
            _json(
                {
                    "baseline": p["followers"],
                    "goal": p["goal"],
                    "beyondChallenge": beyond_challenge(p["goal"], p["followers"]),
                    "suggestions": suggestions(p["followers"]),
                    "milestones": state["challenge"]["milestones"],
                    "day": _day_index(state),
                }
            )
            return 0
        if a.target <= p["followers"] or a.target > LIMIT:
            raise ValueError("Goal must be above baseline and at most 10,000,000.")
        old = state["challenge"]["milestones"]
        current = state["snapshots"][-1]["followers"]
        frozen = [target for target in old if target <= current and target <= a.target]
        if current >= a.target:
            fresh = []
            if a.target not in frozen:
                frozen.append(a.target)
        else:
            remaining = min(4 - len(frozen), a.target - current)
            fresh = milestones(current, a.target, remaining) if remaining > 0 else []
        state["challenge"]["milestones"] = sorted(set(frozen + fresh))
        p["goal"] = a.target
        state["challenge"].setdefault("milestoneReachedTargets", [])
        for target in frozen:
            if target not in state["challenge"]["milestoneReachedTargets"]:
                state["challenge"]["milestoneReachedTargets"].append(target)
        save(state, path)
        _json(
            {
                "goal": a.target,
                "milestones": state["challenge"]["milestones"],
                "beyondChallenge": beyond_challenge(a.target, p["followers"]),
            }
        )
        return 0
    if a.command == "quest":
        if a.action is None:
            a.action = "today"
        day = _ensure_today(state)
        quest = state["quest"]
        if (
            a.action in {"candidates", "set-angle", "swap", "reject"}
            and quest.get("status") != "assigned"
        ):
            raise ValueError("This quest can only be changed while it is assigned.")
        if a.action == "today":
            _json(
                {
                    "day": state["challenge"]["day"],
                    "of": 30,
                    "quest": quest,
                    "targetMessage": "Target hidden after import — run candidates for a new one"
                    if (quest.get("target") or {}).get("redacted")
                    else None,
                    "status": (state["daily"].get(day) or {}).get(
                        "status", quest.get("status", "complete")
                    ),
                }
            )
            save(state, path)
            return 0
        if a.action == "candidates":
            rows = json.loads(Path(a.file).read_text())
            rows = rows if isinstance(rows, list) else [rows]
            if len(rows) > 10:
                raise ValueError("Provide no more than ten candidates.")
            existing = (
                state.get("candidatePool", []) if state.get("poolDate") == day else []
            )
            old_ids = {row.get("postId") for row in existing}
            new_ids = {row.get("postId") for row in rows}
            if len(new_ids) != len(rows):
                raise ValueError("Candidate post IDs must be unique.")
            if len(existing) + len(new_ids - old_ids) > 10:
                raise ValueError("The daily candidate pool is limited to ten posts.")
            if old_ids.intersection(new_ids):
                raise ValueError("A candidate post is already in today's pool.")
            for row in rows:
                validate_candidate(row)
            read_ids = _read_use(state, a.plan_id, a.used, {"search", "connect-search"})
            read_kind = next(
                row["kind"]
                for row in state["readPlans"][a.plan_id]["reads"]
                if row["readId"] == read_ids[0]
            )
            rejections = []
            if read_kind == "connect-search":
                from .opportunities import screen_connect_candidates

                state.setdefault("connectSearchDates", []).append(day)
                state["connectSearchDates"] = list(dict.fromkeys(state["connectSearchDates"]))[-30:]
                rows, rejections = screen_connect_candidates(state, rows)
            else:
                for row in rows:
                    handle = row.get("authorHandle", "").lower()
                    matched_author = next(
                        (author for author in state.get("authors", []) if author["handle"].lower() == handle and not author.get("muted")),
                        None,
                    )
                    if matched_author:
                        row["source"] = "author"
                        row["authorTier"] = matched_author["tier"]
                for opportunity in state.get("opportunityPool", []):
                    if opportunity.get("date") != day:
                        continue
                    rows.append(
                        {
                            "postId": opportunity["postId"],
                            "conversationId": opportunity["conversationId"],
                            "authorId": opportunity.get("authorId"),
                            "authorHandle": opportunity["authorHandle"],
                            "authorFollowers": opportunity.get("followers"),
                            "createdAt": opportunity["createdAt"],
                            "lang": state["player"]["lang"],
                            "excerpt": opportunity["excerpt"],
                            "metrics": opportunity.get("metrics"),
                            "matchedTopic": (opportunity.get("topics") or ["your topic"])[0],
                            "isQuestion": True,
                            "source": "author",
                            "authorTier": opportunity.get("tier", "unknown"),
                        }
                    )
            kind = quest["type"]
            state["candidatePool"] = existing + rows
            state["poolDate"] = day
            rejections.extend([
                {"postId": row.get("postId"), "reason": reject_reason(state, row, kind)}
                for row in rows
                if reject_reason(state, row, kind)
            ])
            existing_angle = quest.get("angle")
            state["quest"] = assign(state, day, kind)
            if existing_angle:
                state["quest"]["angle"] = existing_angle
            state["daily"][day]["quest"] = state["quest"]
            save(state, path)
            _json({"quest": state["quest"], "rejections": rejections})
            return 0
        if a.action == "set-angle":
            if not a.text.strip() or len(a.text) > 200:
                raise ValueError("Suggested angle must be 1–200 characters.")
            quest["angle"] = a.text
            save(state, path)
            _json({"suggestedAngle": a.text})
            return 0
        if a.action in {"swap", "reject"}:
            if a.action == "swap" and quest.get("swapUsed"):
                raise ValueError("Quest can only be swapped once per day.")
            if a.action == "reject" and a.reason == "inappropriate":
                handle = (quest.get("target") or {}).get("authorHandle")
                if handle and handle not in state["player"]["skipList"]:
                    state["player"]["skipList"].append(handle)
                for author in state.get("authors", []):
                    if handle and author["handle"].lower() == handle.lower():
                        author["muted"] = True
            pool = state.get("candidatePool", [])
            current = (quest.get("target") or {}).get("postId")
            pool = [x for x in pool if x["postId"] != current]
            state["candidatePool"] = pool
            quest["target"] = None
            quest["reason"] = None
            quest["angle"] = None
            ranked = rank_candidates(state, pool, quest["type"])
            if ranked:
                c = ranked[0]
                quest["target"] = {
                    k: c[k]
                    for k in ("postId", "conversationId", "authorHandle", "source", "authorTier")
                    if k in c
                }
                quest["reason"] = "next eligible candidate"
                state["candidatePool"] = [x for x in pool if x["postId"] != c["postId"]]
                state["targetHistory"].append(
                    {"postId": c["postId"], "date": day, "authorHandle": c.get("authorHandle")}
                )
            else:
                quest["brief"] = missions()["types"][quest["type"]]["fallback"].replace(
                    "{topic}", (state["player"]["topics"] or ["your field"])[0]
                )
            if a.action == "swap":
                quest["swapUsed"] = True
            state["daily"][day]["quest"] = quest
            save(state, path)
            _json({"quest": quest, "readCount": 0})
            return 0
        if a.action == "done":
            if quest["status"] != "assigned":
                raise ValueError("Only an assigned quest can be marked done.")
            quest["status"] = "done-pending"
            if a.post_url:
                match = re.fullmatch(
                    r"https://(?:www\.)?x\.com/(?:i/(?:web/)?status/(\d+)|([A-Za-z0-9_]{1,40})/status/(\d+))(?:\?.*)?",
                    a.post_url.strip(),
                )
                if not match:
                    raise ValueError("Post URL must be an X status link.")
                quest["verificationPostId"] = match.group(1) or match.group(3)
                quest["verificationPostHandle"] = "@" + match.group(2) if match.group(2) else None
            state["daily"][day]["status"] = "done-pending"
            state["daily"][day]["completedAt"] = now_utc()
            if a.self_reported:
                _complete(state, day, "self-reported")
            else:
                _update_streak(state, day)
            save(state, path)
            _json({"status": state["daily"][day]["status"], "streak": state["streak"]})
            return 0
        if a.action == "undo":
            if quest["status"] != "done-pending":
                raise ValueError("Only a pending completion can be undone.")
            quest["status"] = "assigned"
            state["daily"][day]["status"] = "assigned"
            state["daily"][day].pop("completedAt", None)
            _update_streak(state, day)
            save(state, path)
            _json({"status": "assigned"})
            return 0
    if a.command == "sync":
        day = _ensure_today(state)
        cap = state["player"]["readCap"] if a.read_cap is None else a.read_cap
        if not 4 <= cap <= 20:
            raise ValueError("Read cap must be between 4 and 20.")
        state["player"]["readCap"] = cap
        state["readCap"] = cap
        pending_connect = next(
            ((key, plan) for key, plan in state.get("readPlans", {}).items()
             if plan.get("date") == day and any(
                 read.get("kind") == "connect-search" and read.get("readId") not in plan.get("used", [])
                 for read in plan.get("reads", [])
             )),
            None,
        )
        state["readPlans"] = {pending_connect[0]: pending_connect[1]} if pending_connect else {}
        if not pending_connect:
            state.setdefault("readUsage", {}).setdefault(day, {"used": 0, "kinds": {}}).update({"pendingPlanned": 0, "pendingKinds": {}})
        budget = read_budget(state, day)
        used, reserved = budget["used"], budget["pendingPlanned"]
        available = max(0, cap - used - reserved)
        reads = []
        if available == 0 and not pending_connect:
            plan_id = _next_plan_id(state, day)
            save(state, path)
            reason = _no_read_reason(state, a, day)
            _json(
                {
                    "planId": plan_id,
                    "reads": [],
                    "remaining": {**budget, "pendingPlanned": 0},
                    "message": "Daily read cap reached; no reads planned.",
                    **({"reason": reason} if a.authors or a.check_authors or a.opportunities else {}),
                }
            )
            return 1
        quest = state.get("quest") or {}
        today_record = state.get("daily", {}).get(day, {})
        pending = today_record.get("status") == "done-pending" and not (a.authors or a.check_authors)
        last_sync = state.get("lastSync")
        stale_activity = not last_sync or (
            datetime.now(timezone.utc)
            - datetime.fromisoformat(last_sync.replace("Z", "+00:00"))
        ) > timedelta(hours=24)
        reply_back_pending = not (a.authors or a.check_authors) and (
            stale_activity
            and bool(state.get("originalPostIds"))
            and "conversation-starter" not in state.get("badges", [])
        )
        # Verification reads use the protected four-read reserve.
        if pending:
            targeted_post = quest.get("verificationPostId")
            reads.append({
                "readId": "r-target-post" if targeted_post else "r-own-posts",
                "kind": "post" if targeted_post else "posts",
                "purpose": "verify the player-provided post URL" if targeted_post else "verify today's pending quest",
                **({"postId": targeted_post} if targeted_post else {}),
            })
            if not targeted_post and (quest.get("target") or {}).get("conversationId"):
                reads.append(
                    {
                        "readId": "r-conversation",
                        "kind": "conversation",
                        "purpose": "verify the selected target conversation",
                    }
                )
        elif reply_back_pending:
            reads.append(
                {
                    "readId": "r-own-posts",
                    "kind": "posts",
                    "purpose": "check for a reply-back on your posts",
                }
            )
            reads.append(
                {
                    "readId": "r-conversation",
                    "kind": "conversation",
                    "purpose": "check a reply-back conversation",
                }
            )
        verification_capacity = min(available, 4)
        reads = reads[:verification_capacity]
        optional_capacity = max(0, available - 4)
        profile_read_today = any(
            row["date"] == day and row["kind"] == "profile"
            for row in state["readLedger"]
        )
        optional_count = 0
        needs_search = bool(
            quest
            and _day_index(state, day) <= 30
            and today_record.get("status") == "assigned"
            and quest.get("status") == "assigned"
            and quest.get("date") == day
            and quest.get("targetType")
            in {"answer-question", "join-conversation", "learn-from-problem"}
            and not quest.get("target")
            and not (state.get("poolDate") == day and state.get("candidatePool"))
        )
        needs_connect_search = needs_search and quest.get("type") == "join-conversation"
        needs_topic_search = needs_search and not needs_connect_search
        local_now = datetime.now(timezone.utc).astimezone(
            ZoneInfo(state["player"]["timezone"])
        )
        connect_already_searched = day in state.get("connectSearchDates", [])
        explicit_connect = bool(
            a.opportunities
            and today_record.get("status") == "assigned"
            and quest.get("status") == "assigned"
        )
        plan_connect = (
            (needs_connect_search or explicit_connect)
            and not a.authors
            and not pending_connect
            and not connect_already_searched
            and optional_count < optional_capacity
        )
        if plan_connect:
            reads.append(
                {
                    "readId": "r-connect-search",
                    "kind": "connect-search",
                    "purpose": "connect-intent search for today's topics",
                }
            )
            optional_count += 1
        from .authors import due_author_check, in_quiet_hours

        due_window = due_author_check(state)
        already_checked = state.get("authorCheckDates", [])
        if (
            a.check_authors
            and not a.authors
            and not due_window
            and today_record.get("status") == "assigned"
            and quest.get("status") == "assigned"
            and not in_quiet_hours(
                state.get("authorSettings", {}),
                local_now.time(),
            )
        ):
            local_day_value = local_now.date().isoformat()
            used_today = sum(marker.startswith(local_day_value + ":") for marker in already_checked)
            if used_today < 3:
                due_window = f"{local_day_value}:manual-{used_today + 1}"
        checked_authors = [
            row["handle"].lstrip("@")
            for row in state.get("authors", [])
            if not row.get("muted")
        ]
        if (
            due_window
            and optional_count < optional_capacity
            and checked_authors
            and today_record.get("status") == "assigned"
            and quest.get("status") == "assigned"
        ):
            batch_query = " OR ".join(f"from:{handle}" for handle in checked_authors)
            reads.append(
                {
                    "readId": f"r-author-check-{due_window.rsplit(':', 1)[-1]}",
                    "kind": "author-check",
                    "purpose": f"author check {due_window}",
                    "handles": [f"@{handle}" for handle in checked_authors],
                    "query": batch_query,
                    "queryLimitChars": 512,
                }
            )
            optional_count += 1
        if not a.authors and not profile_read_today and optional_count < optional_capacity:
            reads.append(
                {
                    "readId": "r-profile",
                    "kind": "profile",
                    "purpose": "daily follower snapshot",
                }
            )
            optional_count += 1
        if a.authors and optional_count < optional_capacity:
            already_planned_or_read = any(
                row["date"] == day and row["kind"] == "author-search"
                for row in state["readLedger"]
            )
            if not already_planned_or_read:
                reads.append(
                    {
                        "readId": "r-author-search",
                        "kind": "author-search",
                        "purpose": "find public authors for confirmed topics",
                    }
                )
                optional_count += 1
        connect_finished = day in state.get("connectSearchDates", [])
        if (
            (needs_topic_search or (needs_connect_search and connect_finished))
            and not a.authors
            and not pending_connect
            and not plan_connect
            and optional_count < optional_capacity
        ):
            reads.append(
                {
                    "readId": "r-search",
                    "kind": "search",
                    "purpose": "find a target for today's quest",
                }
            )
        plan_id = pending_connect[0] if pending_connect else _next_plan_id(state, day)
        if pending_connect:
            plan = pending_connect[1]
            existing_ids = {row["readId"] for row in plan.get("reads", [])}
            plan["reads"].extend(row for row in reads if row["readId"] not in existing_ids)
            reads = [row for row in plan["reads"] if row["readId"] not in plan.get("used", [])]
        elif reads:
            plan = {"date": day, "reads": reads, "used": []}
        else:
            plan = None
        if plan:
            state["readPlans"] = {plan_id: plan}
            usage = state.setdefault("readUsage", {}).setdefault(day, {"used": 0, "kinds": {}})
            pending_reads = [row for row in plan["reads"] if row["readId"] not in plan.get("used", [])]
            usage["pendingPlanned"] = len(pending_reads)
            usage["pendingKinds"] = {}
            for read in pending_reads:
                kind = read["kind"]
                usage["pendingKinds"][kind] = usage["pendingKinds"].get(kind, 0) + 1
        save(state, path)
        finale = _finale(state, path)
        save(state, path)
        budget = read_budget(state, day)
        if not reads:
            reason = _no_read_reason(state, a, day) if a.authors or a.check_authors or a.opportunities else None
            _json(
                {
                    "planId": plan_id,
                    "reads": [],
                    "remaining": budget,
                    "message": "No X reads are needed for the current quest and sync state.",
                    **({"reason": reason} if reason else {}),
                    "finale": finale,
                }
            )
            return 0
        _json(
            {
                "planId": plan_id,
                "reads": reads,
                "remaining": budget,
                **({"reason": _no_read_reason(state, a, day)} if a.opportunities and connect_already_searched else {}),
                "finale": finale,
            }
        )
        return 0
    if a.command == "ingest":
        source_data = json.loads(Path(a.file).read_text())
        if isinstance(source_data, dict) and isinstance(source_data.get("data"), list):
            includes = source_data.get("includes") or {}
            usernames = {
                str(user["id"]): user["username"]
                for user in includes.get("users", [])
                if isinstance(user, dict) and user.get("id") and user.get("username")
            }
            items = source_data["data"]
        else:
            usernames = {}
            items = source_data if isinstance(source_data, list) else [source_data]
        items = [_normalize_observation(item, state, usernames) for item in items]
        from .resources import read_text

        schema = json.loads(read_text("schemas", "observation.schema.json"))
        from jsonschema import Draft202012Validator, FormatChecker

        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        accepted = []
        for item in items:
            validator.validate(item)
            try:
                created_at = datetime.fromisoformat(
                    item["createdAt"].replace("Z", "+00:00")
                )
            except ValueError as exc:
                raise ValueError(
                    "Observation createdAt must be a valid timestamp."
                ) from exc
            if created_at.tzinfo is None:
                raise ValueError("Observation createdAt must include a timezone.")
            accepted.append(item)
        plan = state.get("readPlans", {}).get(a.plan_id)
        if not plan:
            raise ValueError("Unknown or expired read plan.")
        requested_ids = [value.strip() for value in a.used.split(",") if value.strip()]
        planned_by_id = {read["readId"]: read for read in plan.get("reads", [])}
        if not requested_ids or len(requested_ids) != len(set(requested_ids)):
            raise ValueError("Provide planned read IDs with --used.")
        for read_id in requested_ids:
            if read_id not in planned_by_id or read_id in plan.get("used", []):
                raise ValueError(f"Read ID {read_id} was not available in this plan.")
        kinds = {planned_by_id[read_id]["kind"] for read_id in requested_ids}
        if accepted and not kinds.intersection({"posts", "post", "conversation"}):
            raise ValueError(
                "Observation data requires a planned posts or conversation read."
            )
        if a.followers is not None and "profile" not in kinds:
            raise ValueError("Follower snapshots require a planned profile read.")
        used = _read_use(state, a.plan_id, a.used)
        kinds = {planned_by_id[read_id]["kind"] for read_id in used}
        released_read_ids = _release_unused_reads(state, a.plan_id)
        if a.player_id is not None or a.player_handle is not None:
            if not a.player_id or not a.player_handle:
                raise ValueError("Pass both --player-id and --player-handle to confirm the account identity.")
            stored_handle = str(state["player"].get("handle") or "").lstrip("@").casefold()
            confirmed_handle = str(a.player_handle).strip().lstrip("@").casefold()
            if not confirmed_handle or confirmed_handle != stored_handle:
                raise ValueError("The confirmed player handle does not match this X Quest profile.")
            if "profile" not in kinds:
                raise ValueError("Account identity must come from a planned profile read.")
            existing_id = state["player"].get("playerId")
            if existing_id and str(existing_id) != str(a.player_id):
                raise ValueError("The confirmed player ID conflicts with the saved profile ID.")
            state["player"]["playerId"] = str(a.player_id)
            state["player"]["playerIdKnown"] = True
        day = _day(state)
        if a.followers is not None:
            if a.followers < 0:
                raise ValueError("Follower count cannot be negative.")
            observed = a.observed_at or now_utc()
            dt = datetime.fromisoformat(observed.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                raise ValueError("Observed timestamp must include a timezone.")
            local = (
                dt.astimezone(ZoneInfo(state["player"]["timezone"])).date().isoformat()
            )
            state["snapshots"].append(
                {
                    "followers": a.followers,
                    "observedAt": observed,
                    "source": "public",
                    "localDate": local,
                }
            )
            state["snapshots"].sort(key=lambda x: x["observedAt"])
            _milestone_awards(state, a.followers, local)
            if a.followers >= state["player"]["goal"]:
                _new_badge(state, "goal-reached", local)
        verified = []
        verification_reason = None
        unverified_reasons = []
        state["lastSync"] = now_utc()
        for item in sorted(accepted, key=lambda row: row["isReplyByOther"]):
            when = (
                datetime.fromisoformat(item["createdAt"].replace("Z", "+00:00"))
                .astimezone(ZoneInfo(state["player"]["timezone"]))
                .date()
                .isoformat()
            )
            active_row = state["daily"].get(day)
            active_quest = (active_row or {}).get("quest") or {}
            if (
                active_row
                and active_row.get("status") == "done-pending"
                and active_quest.get("type") == "original-idea"
                and when != (active_quest.get("date") or active_row.get("date") or day)
            ):
                unverified_reasons.append(
                    "before-quest-day"
                    if when < (active_quest.get("date") or active_row.get("date") or day)
                    else "after-quest-day"
                )
            row = state["daily"].get(when)
            quest = (row or {}).get("quest")
            if quest and quest.get("verificationPostId") == item.get("postId") and not state["player"].get("playerId"):
                stored_handle = str(state["player"].get("handle") or "").lstrip("@").casefold()
                actual_handle = str(item.get("authorHandle") or "").lstrip("@").casefold()
                if actual_handle and actual_handle == stored_handle and item.get("authorId"):
                    state["player"]["playerId"] = str(item["authorId"])
                    state["player"]["playerIdKnown"] = True
                else:
                    verification_reason = "playerIdUnknown"
                    row["verificationReason"] = verification_reason
                    unverified_reasons.append(verification_reason)
            elif quest and quest.get("verificationPostId") == item.get("postId") and str(item.get("authorId")) != str(state["player"].get("playerId")):
                verification_reason = "playerIdMismatch"
                row["verificationReason"] = verification_reason
                unverified_reasons.append(verification_reason)
            if (
                item["type"] in {"original", "reply"}
                and not item["isReplyByOther"]
                and item["postId"] not in state["ownPostIds"]
            ):
                state["ownPostIds"].append(item["postId"])
                if item["type"] == "original":
                    state["originalPostIds"].append(item["postId"])
            if (
                item["isReplyByOther"]
                and item.get("inReplyToPostId") in state["ownPostIds"]
            ):
                if (
                    item.get("inReplyToPostId") in state["originalPostIds"]
                    and "conversation-starter" not in state["badges"]
                ):
                    _new_badge(state, "conversation-starter", when)
                if item.get("authorId") and not any(
                    c.get("authorId") == item["authorId"]
                    and c.get("conversationId") == item["conversationId"]
                    for c in state["contacts"]
                ):
                    state["contacts"].append(
                        {
                            "authorId": item["authorId"],
                            "conversationId": item["conversationId"],
                            "postId": item["postId"],
                            "createdAt": item["createdAt"],
                            "usedAt": None,
                            "repliedByPlayer": False,
                        }
                    )
                if item.get("authorId") in {
                    author.get("authorId") for author in state.get("authors", [])
                }:
                    _new_badge(state, "author-radar", when)
            if (
                not row
                or not quest
                or row["status"] not in {"done-pending", "self-reported"}
            ):
                continue
            created_at = datetime.fromisoformat(item["createdAt"].replace("Z", "+00:00"))
            target = quest.get("target") or {}
            typ = item["type"]
            match = False
            if quest["type"] == "original-idea":
                from .authors import topic_matches

                quest_day = quest.get("date") or row.get("date") or when
                if when != quest_day:
                    reason = "before-quest-day" if when < quest_day else "after-quest-day"
                    unverified_reasons.append(reason)
                    continue

                original_post = (
                    typ == "original"
                    and not item.get("isReplyByOther")
                    and not item.get("referencedPostIds")
                    and not item.get("inReplyToUserId")
                )
                if not original_post:
                    unverified_reasons.append("not-original-post")
                    continue
                player_id = state["player"].get("playerId")
                if player_id:
                    authored_by_player = (
                        item.get("authorId") is not None
                        and str(item["authorId"]) == str(player_id)
                    )
                    author_failure = "author-mismatch"
                else:
                    expected_handle = str(state["player"].get("handle") or "").lstrip("@").casefold()
                    actual_handle = str(item.get("authorHandle") or "").lstrip("@").casefold()
                    authored_by_player = bool(expected_handle and actual_handle == expected_handle)
                    author_failure = "author-mismatch" if actual_handle else "playerIdUnknown"
                if not authored_by_player:
                    unverified_reasons.append(author_failure)
                    continue
                topic = quest.get("topic") or state["player"].get("topics") or []
                match = original_post and topic_matches(item.get("text"), [topic] if isinstance(topic, str) else topic)
                if not match:
                    unverified_reasons.append("topic-mismatch")
                if quest.get("verificationPostId") and item.get("postId") != quest["verificationPostId"]:
                    match = False
                    unverified_reasons.append("no-matching-post")
            else:
                selected_at = datetime.fromisoformat(quest["selectedAt"].replace("Z", "+00:00"))
                if created_at < selected_at:
                    unverified_reasons.append("before-selected-at")
                    continue
                if target and typ == "quote":
                    match = target.get("postId") in item["referencedPostIds"]
                elif typ == "reply":
                    target_post = target.get("postId")
                    target_author = target.get("authorId")
                    matched_post = not target_post or target_post == item.get("inReplyToPostId") or target_post in item["referencedPostIds"]
                    matched_author = not target_author or not item.get("inReplyToUserId") or str(item["inReplyToUserId"]) == str(target_author)
                    match = matched_post and matched_author
            if quest.get("verificationPostId") and item.get("postId") != quest["verificationPostId"]:
                match = False
                unverified_reasons.append("no-matching-post")
            if quest.get("verificationPostId"):
                player_id = state["player"].get("playerId")
                if not player_id or str(item.get("authorId")) != str(player_id):
                    match = False
                    unverified_reasons.append("playerIdUnknown" if not player_id else "playerIdMismatch")
            if match:
                if not row.get("xpAwarded"):
                    row["status"] = "verified"
                    row["quest"]["status"] = "verified"
                    row.pop("verificationReason", None)
                    row["verifiedAt"] = now_utc()
                    if not target:
                        row["verificationNote"] = "verified (no target)"
                verified.append(item["postId"])
                _complete(state, when, "verified")
                if (
                    typ == "reply"
                    and item["conversationId"] not in state["repliedConversations"]
                ):
                    state["repliedConversations"].append(item["conversationId"])
                if quest["type"] == "follow-up":
                    for contact in state["contacts"]:
                        if contact.get("conversationId") == item["conversationId"]:
                            contact["usedAt"] = when
        pending_row = state["daily"].get(day)
        if pending_row and pending_row.get("status") == "done-pending":
            reason_priority = (
                "playerIdUnknown", "playerIdMismatch", "author-mismatch", "before-quest-day", "after-quest-day",
                "before-selected-at", "not-original-post", "topic-mismatch", "no-matching-post",
            )
            if verification_reason not in {"playerIdUnknown", "playerIdMismatch"}:
                verification_reason = next(
                    (code for code in reason_priority if code in unverified_reasons),
                    "no-matching-post",
                )
            pending_row["verificationReason"] = verification_reason
        if a.followers is not None:
            _json(
                {
                    "status": "ingested",
                    "verified": verified,
                    "releasedReadIds": released_read_ids,
                    "snapshot": {"followers": a.followers, "observedAt": observed},
                    **({"reason": verification_reason} if verification_reason else {}),
                }
            )
        else:
            _json({"status": "ingested", "verified": verified, "releasedReadIds": released_read_ids,
                   **({"reason": verification_reason} if verification_reason else {})})
        _update_streak(state, day)
        save(state, path)
        return 0
    if a.command == "status":
        day = _ensure_today(state)
        budget = read_budget(state, day)
        finale = _finale(state, path)
        from .achievements import badge_state

        badges = badge_state(state)
        followers = state["snapshots"][-1]["followers"] if state["snapshots"] else None
        next_badge = badges.get("next") or {}
        earned = [item.get("name") for item in badges.get("earned", []) if item.get("name")]
        pending_authors = len(state.get("authorCandidates") or [])
        reads_left = max(0, budget["cap"] - budget["used"] - budget["pendingPlanned"])
        quest = state.get("quest") or {}
        quest_title = quest.get("title") or "No quest assigned"
        quest_status = (state.get("daily", {}).get(day) or {}).get("status", quest.get("status", "unknown"))
        next_badge_data = None
        if next_badge:
            next_badge_data = {
                "id": next_badge.get("id"),
                "name": next_badge.get("name"),
                "progress": next_badge.get("progress"),
            }
        data = {
            "day": state["challenge"]["day"],
            "challengeDays": 30,
            "quest": {"title": quest_title, "status": quest_status, "type": quest.get("type")},
            "streak": {"current": state["streak"].get("current", 0), "best": state["streak"].get("best", 0), "status": state["streak"].get("status"), "explanation": streak_explanation(state["streak"].get("status"))},
            "followers": followers,
            "goal": state["player"]["goal"],
            "xp": state["xp"],
            "level": state["level"],
            "rank": _rank(state),
            "reads": {"used": budget["used"], "cap": budget["cap"], "pending": budget["pendingPlanned"], "left": reads_left, "verificationReserveRemaining": budget["verificationReserveRemaining"]},
            "badgesEarned": earned,
            "nextBadge": next_badge_data,
            "pendingAuthorSuggestions": pending_authors,
        }
        summary = "\n".join([
            f"Day {data['day']}/30 · {quest_title} · {quest_status}",
            f"XP {data['xp']} · Level {data['level']} · {data['rank']}",
            f"Streak {state['streak'].get('current', 0)} current · {state['streak'].get('best', 0)} best · {streak_explanation(state['streak'].get('status'))}",
            f"Followers {followers if followers is not None else '—'} / {data['goal']}",
            f"Badges {', '.join(earned) if earned else 'none yet'} · Next {next_badge_data['name'] if next_badge_data else '—'} {((next_badge_data or {}).get('progress') or {}).get('label', '')}".rstrip(),
            f"Author suggestions waiting {pending_authors} · Reads left {reads_left}/{budget['cap']}",
        ])
        _json({"type": "status", "summary": summary, "data": data})
        save(state, path)
        return 0
    if a.command == "wrapup":
        day = _ensure_today(state)
        row = state.get("daily", {}).get(day) or {}
        stored_status = row.get("status") or (state.get("quest") or {}).get("status") or "assigned"
        status_map = {"rest": "rest-day", "missed": "assigned"}
        quest_status = status_map.get(stored_status, stored_status)
        if quest_status not in {"verified", "done-pending", "assigned", "rest-day", "self-reported"}:
            quest_status = "assigned"

        budget = read_budget(state, day)
        from .achievements import badge_state

        next_badge = badge_state(state).get("next") or {}
        next_badge_data = None
        if next_badge:
            next_badge_data = {
                "name": next_badge.get("name"),
                "progress": next_badge.get("progress"),
            }
        stats = {
            "xp": state.get("xp", 0),
            "level": state.get("level", 1),
            "streak": (state.get("streak") or {}).get("current", 0),
            "nextBadge": next_badge_data,
            "readsUsed": budget["used"],
            "readCap": budget["cap"],
        }
        challenge_day = (state.get("challenge") or {}).get("day", 1)
        streak_status = (state.get("streak") or {}).get("status", "open")
        streak_note = streak_explanation(streak_status)
        if quest_status in {"verified", "self-reported"}:
            extra_lines = []
            if next_badge_data:
                progress = next_badge_data.get("progress") or {}
                label = progress.get("label")
                extra_lines.append(f"Next badge: {next_badge_data['name']}" + (f" ({label})" if label else ""))
            day_xp = row.get("xp")
            extra_lines.insert(0, f"Day {challenge_day}: {day_xp if day_xp is not None else '—'} XP earned · streak {stats['streak']}.")
            from .share import _follower_context
            snapshots = sorted(
                [item for item in (state.get("snapshots") or []) if isinstance(item, dict)
                 and item.get("source") in {"public", "snapshot", "manual"}],
                key=lambda item: (item.get("localDate", ""), item.get("observedAt", "")),
            )
            follower_line, _ = _follower_context(state, snapshots, now_utc())
            extra_lines.append(follower_line or "Followers not checked yet.")
            if streak_status in {"restarted", "provisional"}:
                extra_lines.append(streak_note)
            extra_lines.append("Want a share card? Run `x-quest share daily`.")
            summary = "\n".join(extra_lines)
            suggested_action = "share"
        elif quest_status == "done-pending":
            summary = "Today's quest is marked done, but is not verified yet.\nShare the post link or say `sync` to check it."
            suggested_action = "sync"
        elif quest_status == "assigned":
            today = date.fromisoformat(day)
            rest_used = any(
                record.get("status") == "rest"
                and 0 <= (today - date.fromisoformat(record_day)).days < 7
                for record_day, record in (state.get("daily") or {}).items()
            )
            if rest_used:
                summary = "There is still time before local midnight to complete today's quest. Your rest day was already used in the last seven days."
            else:
                summary = "There is still time before local midnight to complete today's quest, or you can say `rest day` if you want to protect your streak."
            if streak_status in {"broken", "restarted"}:
                summary += "\n" + streak_note
            suggested_action = "complete-or-rest"
        else:
            summary = "Rest day recorded. Your streak is protected for today."
            suggested_action = "none"
        _json({
            "type": "wrapup",
            "day": challenge_day,
            "challengeDays": 30,
            "date": day,
            "timezone": state["player"]["timezone"],
            "questStatus": quest_status,
            "summary": summary,
            "stats": stats,
            "suggestedAction": suggested_action,
        })
        save(state, path)
        return 0
    if a.command == "rest-day":
        day = _ensure_today(state)
        row = state["daily"][day]
        if row["status"] == "missed":
            raise ValueError("A missed quest day cannot become a rest day.")
        if row["status"] in {"done-pending", "verified", "self-reported"}:
            raise ValueError("A completed quest day cannot become a rest day.")
        recent = [
            d
            for d, r in state["daily"].items()
            if r.get("status") == "rest"
            and abs((date.fromisoformat(day) - date.fromisoformat(d)).days) < 7
        ]
        if recent:
            raise ValueError(
                "Only one rest day is allowed in any rolling seven-day period."
            )
        row["status"] = "rest"
        row["quest"]["status"] = "rest"
        _new_badge(state, "touched-grass", day)
        _update_streak(state, day)
        save(state, path)
        _json({"status": "rest", "streak": state["streak"]})
        return 0
    if a.command == "badges":
        from .achievements import badge_state

        catalog = badge_state(state)
        _json(
            {
                "earned": state["badges"],
                "available": [row["id"] for row in catalog["earned"] + catalog["locked"]],
                "catalog": catalog,
            }
        )
        return 0
    if a.command == "challenge":
        latest = state["snapshots"][-1] if state["snapshots"] else None
        if (
            not latest
            or latest.get("source") == "manual"
            or (
                datetime.now(timezone.utc)
                - datetime.fromisoformat(latest["observedAt"].replace("Z", "+00:00"))
            )
            > timedelta(hours=48)
        ):
            raise ValueError(
                "A fresh observed follower snapshot is required; sync first."
            )
        base = latest["followers"]
        if a.goal <= base or a.goal > LIMIT:
            raise ValueError("Goal must be above baseline and at most 10,000,000.")
        state["challengeHistory"].append(
            {"challenge": state["challenge"], "daily": state["daily"]}
        )
        state["challengeCount"] += 1
        state["challenge"] = {
            "startedOn": _day(state),
            "day": 1,
            "milestones": milestones(base, a.goal),
            "milestoneXpAwards": [],
            "milestoneReachedTargets": [],
            "finaleShown": False,
        }
        state["player"]["followers"] = base
        state["player"]["baselineAt"] = latest["observedAt"]
        state["player"]["baselineSource"] = "snapshot"
        state["player"]["goal"] = a.goal
        state["daily"] = {}
        state["quest"] = None
        state["lastQuestType"] = None
        state["candidatePool"] = []
        state["poolDate"] = None
        state["readPlans"] = {}
        day = _ensure_today(state)
        save(state, path)
        _json({"challenge": state["challenge"], "day": 1, "quest": state["quest"]})
        return 0
    if a.command == "share":
        from .share import draft

        day = _ensure_today(state)
        result = draft(state, a.action, day, a.event if a.action == "moment" else None)
        if a.action in {"daily", "weekly", "moment"}:
            from .share import render_card

            output = (
                Path(a.out)
                if a.out
                else path.parent / "output" / f"{a.action}-{day}.png"
            )
            try:
                render_card(result, output, a.action)
                result["imagePath"] = str(output)
            except Exception as exc:
                if a.action == "moment" and a.event == "start" and not a.out:
                    result["imagePath"] = None
                else:
                    raise ValueError("Could not write the requested share card.") from exc
        state["latestShare"] = result
        save(state, path)
        _json(result)
        return 0
    if a.command == "dashboard":
        day = _ensure_today(state)
        output = Path(a.out).expanduser() if a.out else path.parent / "dashboard.html"
        write_dashboard(state, output)
        result = {"status": "rendered", "path": str(output), "bytes": output.stat().st_size}
        save(state, path)
        _json(result)
        return 0
    if a.command == "export":
        public = exportable(state)
        Path(a.out).write_text(json.dumps(public, ensure_ascii=False, indent=2))
        print(json.dumps({"status": "exported", "path": a.out}))
        return 0
    raise ValueError("Unsupported command.")


def exportable(state):
    value = json.loads(json.dumps(state))
    value["contacts"] = []
    # These are the player's own post references and are part of the active
    # quest's verification record; other people's identifiers remain redacted.
    value["repliedConversations"] = []
    value["candidatePool"] = []
    allowed_read_kinds = {"profile", "posts", "search", "conversation", "connect-search", "author-search", "author-check"}
    day_counts = {}
    for day, raw in (value.get("readUsage") or {}).items():
        if not isinstance(raw, dict):
            continue
        counts = raw.get("kinds") if isinstance(raw.get("kinds"), dict) else {}
        pending = raw.get("pendingKinds") if isinstance(raw.get("pendingKinds"), dict) else {}
        day_counts[day] = {
            "used": max(0, int(raw.get("used", 0))) if isinstance(raw.get("used", 0), int) else 0,
            "kinds": {kind: max(0, int(count)) for kind, count in counts.items() if kind in allowed_read_kinds and isinstance(count, int)},
            "pendingPlanned": max(0, int(raw.get("pendingPlanned", 0))) if isinstance(raw.get("pendingPlanned", 0), int) else 0,
            "pendingKinds": {kind: max(0, int(count)) for kind, count in pending.items() if kind in allowed_read_kinds and isinstance(count, int)},
        }
    legacy_counts = {}
    for row in value.get("readLedger", []):
        day, kind = row.get("date"), row.get("kind", "other")
        if not day:
            continue
        entry = legacy_counts.setdefault(day, {"used": 0, "kinds": {}})
        entry["used"] += 1
        entry["kinds"][kind] = entry["kinds"].get(kind, 0) + 1
    for day, entry in legacy_counts.items():
        current = day_counts.setdefault(day, {"used": 0, "kinds": {}})
        current["used"] = max(int(current.get("used", 0)), entry["used"])
        for kind, count in entry["kinds"].items():
            current.setdefault("kinds", {})[kind] = max(int(current["kinds"].get(kind, 0)), count)
    for plan in value.get("readPlans", {}).values():
        day = plan.get("date")
        if not day:
            continue
        pending = [read for read in plan.get("reads", []) if read.get("readId") not in plan.get("used", [])]
        entry = day_counts.setdefault(day, {"used": 0, "kinds": {}})
        entry["pendingPlanned"] = len(pending)
        entry["pendingKinds"] = {}
        for read in pending:
            kind = read.get("kind", "other")
            entry["pendingKinds"][kind] = entry["pendingKinds"].get(kind, 0) + 1
    value["readUsage"] = day_counts
    value.pop("readPlans", None)
    value.pop("readLedger", None)
    value["targetHistory"] = []
    value["player"]["skipList"] = []
    value["authors"] = []
    value["authorCandidates"] = []
    value["opportunityPool"] = []
    value["seenOpportunityIds"] = []
    value["authorCheckDates"] = []
    value["connectSearchDates"] = []
    if isinstance(value.get("latestShare"), dict):
        image_path = value["latestShare"].get("imagePath")
        value["latestShare"]["imagePath"] = (
            Path(image_path).name if image_path else None
        )

    def redact_quest(quest):
        if isinstance(quest, dict):
            if quest.get("target"):
                quest["target"] = {"redacted": True}
            quest["reason"] = None

    redact_quest(value.get("quest"))
    for daily in [
        value.get("daily", {}),
        *[h.get("daily", {}) for h in value.get("challengeHistory", [])],
    ]:
        for row in daily.values():
            redact_quest(row.get("quest"))
    return value


def render_dashboard(state):
    from .dashboard import render

    return render(state)


def write_dashboard(state, output):
    from .dashboard import write

    return write(state, output)


def main(argv=None):
    try:
        return run(parser().parse_args(argv))
    except SystemExit:
        raise
    except Exception as exc:
        debug = "--debug" in (argv if argv is not None else sys.argv[1:])
        if debug:
            import traceback

            traceback.print_exc()
        else:
            print(
                f"x-quest: {exc}"
                + (
                    ""
                    if isinstance(exc, ValueError)
                    else " (run with --debug for details)"
                ),
                file=sys.stderr,
            )
        return 1


if __name__ == "__main__":
    sys.exit(main())
