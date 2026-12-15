"""Command-line entry points for the local, synthetic-data-first engine."""

from __future__ import annotations

import argparse
from datetime import date, datetime, time, timedelta, timezone
import json
from pathlib import Path
import shutil
import sys

from .budget import BudgetError, new_budget, plan_sync, record_attempt
from .dashboard import build_payload, serialize_payload
from .missions import generate_missions
from .scoring import level_for_xp, score_observation
from .state import DEFAULT_STATE_PATH, load_state, new_state, save_state
from .timeutil import utc_iso

ROOT = Path(__file__).resolve().parents[1]
SUPPORT_MESSAGE = "Enjoying X Quest? Star the project on GitHub or follow @anozerov on X to see how the challenge is going."


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _synthetic_observation(state: dict, day: str, offset: int) -> dict:
    record = state["dailyRecords"].get(day)
    if not record:
        # Ensure assignment uses the previous day to avoid exact repeats.
        previous = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
        previous_ids = [m["missionId"] for m in state["dailyRecords"].get(previous, {}).get("missions", [])]
        player = state["player"]
        record = {
            "missions": generate_missions(player["strategy"], player["pace"], day, player_id=player["id"], previous_ids=previous_ids),
            "usedEvidenceIds": [], "allCoreComplete": False, "status": "open", "coverage": "unavailable", "xpEarned": 0,
        }
        state["dailyRecords"][day] = record
    # Make a previous synthetic contact available for follow-up rules.
    prior_day = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    state["contacts"].setdefault("demo-contact-1", prior_day)
    items = []
    outcomes = []
    for index, mission in enumerate(record["missions"]):
        mission_cfg = json.loads((ROOT / "config/missions.json").read_text(encoding="utf-8"))["missions"][mission["missionId"]]
        for count in range(mission_cfg["minimum"]):
            evidence_id = f"synthetic-{day}-{index}-{count}"
            activity_type = mission_cfg["activityTypes"][0]
            item = {
                "id": evidence_id,
                "type": activity_type,
                "createdAt": f"{day}T{14 + (index % 6):02d}:{count:02d}:00Z",
                "threadId": f"demo-thread-{day}-{index}-{count}",
                "url": f"https://example.com/synthetic/{evidence_id}",
            }
            if activity_type == "reply":
                item["replyRecipientId"] = "demo-contact-1" if mission_cfg.get("requiresPriorContact") else f"demo-contact-{index + 2}"
            items.append(item)
            if activity_type == "original":
                outcomes.append({"postId": evidence_id, "originalPost": True, "repliedByOther": True, "threadUrl": item["url"]})
    # Synthetic observations exercise relationship and impression achievement paths.
    independent_post = f"synthetic-independent-post-{day}"
    items.append({"id": independent_post, "type": "original", "createdAt": f"{day}T12:00:00Z", "threadId": independent_post, "url": f"https://example.com/synthetic/{independent_post}"})
    outcomes.append({"postId": independent_post, "originalPost": True, "repliedByOther": offset == 0 or offset == 1, "threadUrl": f"https://example.com/synthetic/{independent_post}"})
    return {
        "schemaVersion": 1,
        "localDate": day,
        "observedAt": f"{day}T21:05:00Z",
        "coverage": "verified",
        "profile": {"handle": "@demo_player", "followers": 240 + offset * 3, "observedAt": f"{day}T21:04:00Z"},
        "activity": {"items": items},
        "conversationOutcomes": outcomes,
        "impressions": [{"postId": independent_post, "value": 1200 if offset == 2 else 74}],
        "sourceLinks": [f"https://example.com/synthetic/{independent_post}"],
    }


def run_demo(out_dir: str | Path) -> dict:
    """Run five local days, including a rate-limit pending state and retry."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    state = new_state(player_id="demo-player", handle="@demo_player", strategy="connector", pace="standard", theme="knight")
    base = date(2026, 12, 1)
    rate_limited_day = (base + timedelta(days=2)).isoformat()
    rate_budget_snapshot = None
    for offset in range(5):
        day = (base + timedelta(days=offset)).isoformat()
        budget = new_budget(day)
        record_attempt(budget, "player-profile", succeeded=True, attempted_at=f"{day}T21:00:00Z")
        if day == rate_limited_day:
            retry_at = f"{day}T21:30:00Z"
            record_attempt(budget, "local-day-activity", succeeded=False, attempted_at=f"{day}T21:01:00Z", retry_after=retry_at)
            pending = {"schemaVersion": 1, "localDate": day, "observedAt": f"{day}T21:01:00Z", "coverage": "unavailable", "profile": {}, "activity": {"items": []}}
            score_observation(state, pending)
            before_retry = dict(budget)
            try:
                record_attempt(budget, "blocked-early-retry", succeeded=True, attempted_at=f"{day}T21:10:00Z")
            except BudgetError:
                pass
            else:
                raise RuntimeError("Synthetic rate-limit cooldown did not block an early retry.")
            record_attempt(budget, "local-day-activity-retry", succeeded=True, attempted_at=retry_at)
            rate_budget_snapshot = before_retry
        else:
            record_attempt(budget, "local-day-activity", succeeded=True, attempted_at=f"{day}T21:01:00Z")
        state["budget"] = budget
        score_observation(state, _synthetic_observation(state, day, offset))

    # Simulate one explicit retry of the final observation to demonstrate idempotent awards.
    last_day = (base + timedelta(days=4)).isoformat()
    final_observation = _synthetic_observation(state, last_day, 4)
    xp_before_retry = state["xp"]
    score_observation(state, final_observation)
    if state["xp"] != xp_before_retry:
        raise RuntimeError("Idempotent retry changed XP.")

    state_path = out / "game-state.json"
    save_state(state, state_path)
    payload = build_payload(state, last_day)
    payload_bytes = serialize_payload(payload)
    dashboard_out = out / "dashboard"
    dashboard_out.mkdir(exist_ok=True)
    for filename in ("index.html", "styles.css", "app.js"):
        shutil.copy2(ROOT / "dashboard" / filename, dashboard_out / filename)
    (dashboard_out / "dashboard-payload.json").write_bytes(payload_bytes + b"\n")
    # Keep locally referenced badge art available beside the copied dashboard.
    shutil.copytree(ROOT / "graphics" / "assets", out / "graphics" / "assets", dirs_exist_ok=True)
    _write_json(out / "rate-limit-example.json", {
        "localDate": rate_limited_day,
        "initialCoverage": "unavailable",
        "retryAt": f"{rate_limited_day}T21:30:00Z",
        "attemptedReadsIncludingFailure": rate_budget_snapshot["attempted"] if rate_budget_snapshot else 0,
        "reconciledCoverage": state["dailyRecords"][rate_limited_day]["coverage"],
        "awardsDuplicated": False,
    })

    from graphics.render_card import render_quest, render_share, render_report, render_post_alert
    sample = json.loads((ROOT / "fixtures/demo/card.json").read_text(encoding="utf-8"))
    post_sample = json.loads((ROOT / "fixtures/demo/post-alert.json").read_text(encoding="utf-8"))
    final_record = state["dailyRecords"][last_day]
    level, _, next_level = level_for_xp(state["xp"])
    sample["date"] = last_day
    sample["player"].update({"handle": state["player"]["handle"], "level": level, "theme": state["player"]["theme"], "goal": state["player"]["goal"], "followerTarget": state["player"].get("followerTarget")})
    sample["xp"].update({"current": state["xp"], "earnedToday": final_record["xpEarned"], "nextThreshold": next_level or state["xp"] + 200})
    sample["streak"]["current"] = state["streak"]["current"]
    sample["quests"] = [{
        "id": m["id"], "title": m["title"], "brief": m["brief"],
        "whyItFits": m.get("whyItFits", "A useful contribution helps you build real conversations."),
        "winCondition": m.get("winCondition", "The relevant public activity appears in a verified sync."),
        "effort": m.get("effort", state["player"].get("pace", "standard")),
        "status": m["status"], "kind": m["kind"], "xp": m["xpValue"],
    } for m in final_record["missions"]]
    snapshots = state["snapshots"]
    last_followers = snapshots[-1]["followers"] if snapshots else None
    prior_followers = snapshots[-2]["followers"] if len(snapshots) > 1 else None
    sample["follower"].update({"current": last_followers, "target": state["player"].get("followerTarget"), "change": last_followers - prior_followers if isinstance(last_followers, int) and isinstance(prior_followers, int) else None})
    sample["report"].update({"completedQuests": sum(m["status"] == "verified" for m in final_record["missions"]), "xpEarned": final_record["xpEarned"], "followerChange": sample["follower"]["change"], "bestReply": "Synthetic observation only; no real account data."})
    sample["shareSettings"] = {"includeHandle": True, "includeLevel": True, "includeEarnedDate": True}
    sample["readBudget"] = {"used": budget["attempted"], "remaining": budget["hardLimit"] - budget["attempted"], "lastSuccessfulAt": budget["lastSuccessAt"], "coverage": payload["sync"]["coverage"]}
    badge = state["achievements"][-1] if state["achievements"] else None
    if badge:
        sample["badge"] = {**sample["badge"], **badge}
    previews = out / "cards"
    previews.mkdir(exist_ok=True)
    for theme in ("knight", "pirate"):
        sample["player"]["theme"] = theme
        for card_type, renderer in (("quest", render_quest), ("share", render_share), ("report", render_report)):
            renderer(sample, previews / f"{theme}-{card_type}.png")
        post_sample["player"]["theme"] = theme
        render_post_alert(post_sample, previews / f"{theme}-post.png")
    _write_json(out / "demo-summary.json", {
        "player": "@demo_player",
        "daysSimulated": 5,
        "rateLimitedDay": rate_limited_day,
        "successfulRetry": True,
        "xp": state["xp"],
        "badges": [badge["id"] for badge in state["achievements"]],
        "supportMessageShown": state["supportMessageShown"],
        "dashboardPayloadBytes": len(payload_bytes),
        "cards": [str(path.relative_to(out)) for path in sorted(previews.glob("*.png"))],
    })
    if state.get("supportMessageShown"):
        (out / "first-completion-support.txt").write_text(SUPPORT_MESSAGE + "\n", encoding="utf-8")
    return state


def _state_path(args: argparse.Namespace) -> Path:
    return Path(args.state) if getattr(args, "state", None) else DEFAULT_STATE_PATH


def _state_parser(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--state", help=f"personal state path (default: {DEFAULT_STATE_PATH})")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="x-quest", description="Local X Quest engine and synthetic demo")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("demo", help="run the offline multi-day synthetic demo")
    p.add_argument("--out", default="build/demo")

    p = sub.add_parser("start", help="initialize or resume local state")
    _state_parser(p)

    p = sub.add_parser("status", help="show saved local progress and sync budget")
    _state_parser(p)

    p = sub.add_parser("missions", help="show quests for a date")
    _state_parser(p)
    p.add_argument("--date", default=date.today().isoformat())

    p = sub.add_parser("report", help="show a saved report without remote reads")
    _state_parser(p)
    p.add_argument("date", nargs="?", default=date.today().isoformat())
    p.add_argument("--refresh", action="store_true", help="request platform sync (not implemented by local engine)")

    p = sub.add_parser("settings", help="show or change local preferences")
    _state_parser(p)
    p.add_argument("--strategy", choices=["rookie", "connector", "creator", "builder"])
    p.add_argument("--pace", choices=["casual", "standard", "sprint"])
    p.add_argument("--theme", choices=["knight", "pirate"])
    p.add_argument("--time-zone")
    p.add_argument("--goal")
    p.add_argument("--morning-sync-at", help="local 24-hour time, e.g. 09:00")
    p.add_argument("--evening-sync-at", help="local 24-hour time, e.g. 21:00")
    p.add_argument("--fast-checks", type=int, choices=[0, 1, 2], help="opt in to zero, one, or two daytime X checks")
    p.add_argument("--fast-check-at", action="append", help="set a daytime check time, e.g. 13:00; repeat at most twice")
    p.add_argument("--quiet-start", help="local quiet-hours start, e.g. 22:00")
    p.add_argument("--quiet-end", help="local quiet-hours end, e.g. 08:00")
    p.add_argument("--notification-delivery", choices=["daytime_digest", "evening_digest"])
    p.add_argument("--notify-unanswered-public-replies", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--notify-author-posts", action=argparse.BooleanOptionalAction, default=None)

    p = sub.add_parser("watchlist", help="show or edit the approved public author watchlist")
    _state_parser(p)
    p.add_argument("--add", help="add a public @handle to the local watchlist")
    p.add_argument("--name", default="", help="optional display name for --add")
    p.add_argument("--topic", action="append", default=[], help="topic for --add; repeat at most three times")
    p.add_argument("--remove", help="remove a public @handle from the local watchlist")

    p = sub.add_parser("share", help="render a local card; never posts to X")
    _state_parser(p)
    p.add_argument("--type", choices=["quest", "share", "report", "post"], default="share")
    p.add_argument("--out", default="build/share.png")
    p.add_argument("--badge", default="trailhead")
    p.add_argument("--include-handle", action="store_true", help="include the current handle on the image")
    p.add_argument("--include-level", action="store_true", help="include the current level on the image")
    p.add_argument("--include-earned-date", action="store_true", help="include the badge date on the image")

    p = sub.add_parser("export", help="write portable progress without platform IDs")
    _state_parser(p)
    p.add_argument("--out", default="build/x-quest-export.json")

    p = sub.add_parser("plan-sync", help="emit an auditable read plan without making reads")
    _state_parser(p)
    p.add_argument("--extra", action="store_true")
    p.add_argument("--check-kind", choices=["full", "fast-update", "author-watchlist"], default="full")
    p.add_argument("--batch-search-supported", action="store_true", help="assert the Bot runtime can query the approved author list in one public read")

    p = sub.add_parser("update", help="show safe versioned upgrade guidance")
    p.add_argument("target", nargs="?", default="X Quest")

    p = sub.add_parser("reset", help="reset local state after explicit confirmation")
    _state_parser(p)
    p.add_argument("--confirm", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "demo":
        state = run_demo(args.out)
        print(f"Demo complete: {state['xp']} XP, {len(state['achievements'])} badges. Outputs: {Path(args.out).resolve()}")
        return 0
    path = _state_path(args)
    if args.command == "start":
        state = load_state(path)
        if not path.exists():
            save_state(state, path)
            print(f"Initialized local X Quest state: {path}")
        else:
            print(f"Resumed local X Quest state: {path}")
        return 0
    if args.command == "update":
        print("Updates use a tagged source release. Back up state, validate/migrate before activation, and keep rollback data. No remote installer is run by this command.")
        return 0
    if args.command == "reset":
        if not args.confirm:
            print("Reset would remove local quests, XP, snapshots, and settings. Re-run with --confirm after reviewing the state path.")
            return 2
        for candidate in (path, path.with_suffix(path.suffix + ".bak")):
            candidate.unlink(missing_ok=True)
        print(f"Removed local game state at {path}")
        return 0
    state = load_state(path)
    if args.command == "status":
        automation = state.get("automation", {})
        print(json.dumps({
            "xp": state["xp"], "achievements": state["achievements"],
            "streak": state["streak"], "budget": state["budget"],
            "schedule": automation.get("schedule", {}),
            "notifications": automation.get("notifications", {}),
            "watchlistCount": len(automation.get("authorWatchlist", [])),
            "pendingAlertCount": len(automation.get("pendingAlerts", [])),
            "supportMessageShown": state["supportMessageShown"],
        }, indent=2))
    elif args.command == "missions":
        day = args.date
        record = state["dailyRecords"].get(day)
        if record is None:
            player = state["player"]
            record = {"missions": generate_missions(player["strategy"], player["pace"], day, player_id=player["id"])}
        print(json.dumps(record["missions"], indent=2))
    elif args.command == "report":
        if args.refresh:
            print("Remote sync is a Grok Bot adapter and is not available in this local CLI. No reads were made.")
        print(state.get("dailyRecords", {}).get(args.date, {}).get("report", "No saved report for that date."))
    elif args.command == "settings":
        player = state["player"]
        automation = state.setdefault("automation", new_state(time_zone=state["player"].get("timeZone", "UTC"))["automation"])
        schedule = automation.setdefault("schedule", {})
        notifications = automation.setdefault("notifications", {})
        changed = False
        for name in ("strategy", "pace", "theme", "time_zone", "goal"):
            value = getattr(args, name, None)
            if value is not None:
                key = "timeZone" if name == "time_zone" else name
                player[key] = value
                if name == "time_zone":
                    schedule["timeZone"] = value
                changed = True
        for argument, key in (("morning_sync_at", "morningSyncAt"), ("evening_sync_at", "eveningSyncAt")):
            value = getattr(args, argument, None)
            if value is not None:
                datetime.strptime(value, "%H:%M")
                schedule[key] = value
                changed = True
        if args.fast_check_at is not None:
            if len(args.fast_check_at) > 2:
                raise SystemExit("Choose at most two daytime check times.")
            for value in args.fast_check_at:
                datetime.strptime(value, "%H:%M")
            schedule["fastUpdateTimes"] = args.fast_check_at
            changed = True
        elif args.fast_checks is not None:
            schedule["fastUpdateTimes"] = ["13:00", "17:00"][:args.fast_checks]
            changed = True
        quiet_hours = notifications.setdefault("quietHours", {"start": "22:00", "end": "08:00"})
        for argument, key in (("quiet_start", "start"), ("quiet_end", "end")):
            value = getattr(args, argument, None)
            if value is not None:
                datetime.strptime(value, "%H:%M")
                quiet_hours[key] = value
                changed = True
        if args.notification_delivery is not None:
            notifications["delivery"] = args.notification_delivery
            changed = True
        for argument, key in (("notify_unanswered_public_replies", "unansweredPublicReplies"), ("notify_author_posts", "authorPostOpportunities")):
            value = getattr(args, argument, None)
            if value is not None:
                notifications[key] = value
                changed = True
        if changed:
            save_state(state, path)
        print(json.dumps({"player": player, "automation": automation}, indent=2))
    elif args.command == "watchlist":
        automation = state.setdefault("automation", new_state(time_zone=state["player"].get("timeZone", "UTC"))["automation"])
        rows = automation.setdefault("authorWatchlist", [])
        changed = False
        if args.remove:
            target = args.remove.strip().lstrip("@").casefold()
            rows[:] = [row for row in rows if str(row.get("handle", "")).strip().lstrip("@").casefold() != target]
            changed = True
        if args.add:
            import re
            handle = args.add.strip().lstrip("@")
            if not re.fullmatch(r"[A-Za-z0-9_]{1,15}", handle):
                raise SystemExit("Use a public X handle containing 1–15 letters, numbers, or underscores.")
            if len(args.topic) > 3:
                raise SystemExit("A watchlist entry can have at most three topics.")
            if not any(str(row.get("handle", "")).lstrip("@").casefold() == handle.casefold() for row in rows):
                if len(rows) >= 15:
                    raise SystemExit("The watchlist is limited to 15 approved accounts.")
                rows.append({"handle": "@" + handle, "displayName": args.name[:100], "topics": args.topic[:3], "enabled": True, "addedAt": date.today().isoformat()})
                changed = True
        if changed:
            save_state(state, path)
        print(json.dumps(rows, indent=2))
    elif args.command == "plan-sync":
        print(json.dumps(plan_sync(
            state.get("budget", {}), extra_requested=args.extra,
            check_kind=args.check_kind, batch_search_supported=args.batch_search_supported,
        ), indent=2))
    elif args.command == "export":
        portable = json.loads(json.dumps(state))
        portable["player"].pop("id", None)
        portable["player"].pop("handle", None)
        portable.pop("contacts", None)
        portable.pop("dashboardPageId", None)
        portable.pop("budget", None)
        _write_json(Path(args.out), portable)
        print(f"Exported portable state: {Path(args.out).resolve()}")
    elif args.command == "share":
        from graphics.render_card import render_quest, render_share, render_report, render_post_alert
        fixture_path = ROOT / ("fixtures/demo/post-alert.json" if args.type == "post" else "fixtures/demo/card.json")
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        fixture["player"]["handle"] = state["player"].get("handle", "")
        fixture["player"]["theme"] = state["player"].get("theme", "knight")
        fixture["player"]["timeZone"] = state["player"].get("timeZone", "UTC")
        if args.type != "post":
            fixture["xp"]["current"] = state["xp"]
            fixture["badge"]["id"] = args.badge
            fixture["shareSettings"] = {"includeHandle": args.include_handle, "includeLevel": args.include_level, "includeEarnedDate": args.include_earned_date}
            earned = next((b for b in state["achievements"] if b["id"] == args.badge), None)
            if earned:
                fixture["badge"].update(earned)
        renderer = {"quest": render_quest, "share": render_share, "report": render_report, "post": render_post_alert}[args.type]
        renderer(fixture, args.out)
        print(f"Rendered {args.type} card: {Path(args.out).resolve()} (not posted)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
