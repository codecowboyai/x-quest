"""Command-line entry points for the local, synthetic-data-first engine."""

from __future__ import annotations

import argparse
from datetime import date, datetime, time, timedelta, timezone
import json
import unicodedata
from pathlib import Path
import shutil
import sys

from .budget import BudgetError, new_budget, plan_sync, record_attempt
from .dashboard import build_payload, serialize_payload
from .missions import generate_missions
from .scoring import ScoringError, finalize_through, level_for_xp, score_observation
from .state import DEFAULT_STATE_PATH, load_state, migrate_file, migrate_state, new_state, save_state
from .timeutil import utc_iso

ROOT = Path(__file__).resolve().parents[1]
SUPPORT_MESSAGE = "Enjoying X Quest? Star the project on GitHub or follow @anozerov on X to see how the challenge is going."


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Cannot read valid JSON from {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise SystemExit("Input JSON must contain an object at its root.")
    return value


def _validate_schema(value: dict, schema_name: str) -> dict:
    try:
        import jsonschema
        schema = _read_json(ROOT / "skill" / "schema" / schema_name)
        jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker()).validate(value)
    except ImportError as exc:
        raise SystemExit("Schema validation requires jsonschema; install the project with `python -m pip install -e .`.") from exc
    except jsonschema.ValidationError as exc:
        location = ".".join(str(part) for part in exc.absolute_path) or "<root>"
        raise SystemExit(f"Input failed {schema_name} validation at {location}: {exc.message}") from exc
    return value


def _clean_public_text(value: dict) -> dict:
    """Normalize public text and strip control/bidi characters before persistence."""
    forbidden = {"text", "authorName", "whyRelevant", "suggestedAngle", "topic"}
    def visit(node):
        if isinstance(node, dict):
            for key, child in list(node.items()):
                if key in forbidden and isinstance(child, str):
                    normalized = unicodedata.normalize("NFC", child)
                    node[key] = "".join(
                        char for char in normalized
                        if char in "\n\t" or (unicodedata.category(char)[0] != "C" and char not in "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
                    ).strip()
                else:
                    visit(child)
        elif isinstance(node, list):
            for child in node:
                visit(child)
    visit(value)
    return value


def _validate_observation_schema(value: dict) -> dict:
    return _clean_public_text(_validate_schema(value, "observation.schema.json"))


def _validate_state_schema(value: dict) -> dict:
    return _validate_schema(value, "game-state.schema.json")


def _merge_portable_state(current: dict, incoming: dict) -> dict:
    """Restore exported progress while retaining this installation's identity fields."""
    restored = dict(incoming)
    restored["player"] = {**current["player"], **incoming.get("player", {})}
    restored["player"]["id"] = current["player"].get("id", "")
    restored["player"]["handle"] = current["player"].get("handle", "")
    restored["contacts"] = current.get("contacts", {})
    restored["dashboardPageId"] = current.get("dashboardPageId")
    restored["budget"] = current.get("budget", {})
    restored["usageLog"] = current.get("usageLog", [])
    restored["feedback"] = current.get("feedback", [])
    restored["lastCliError"] = current.get("lastCliError")
    return restored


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
                item["coachReview"] = "relevant"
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
        "capabilities": {"repliedByOthersAvailable": True, "impressionsAvailable": True},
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

    from .flavor import pick_line
    demo_flavor = pick_line("morning_missions", state, last_day)
    state_path = out / "game-state.json"
    save_state(state, state_path)
    payload = build_payload(state, last_day, flavor=demo_flavor)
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
    level=int(state.get("level",level))
    if level < level_for_xp(state["xp"])[0]:
        thresholds=json.loads((ROOT/"config/levels.json").read_text(encoding="utf-8"))["thresholds"]
        next_level=thresholds[level] if level<len(thresholds) else thresholds[-1]+(level-len(thresholds)+1)*200
    sample["date"] = last_day
    sample["flavor"] = demo_flavor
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
    for theme in ("knight", "pirate", "meme"):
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


def _flavor_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--tone", choices=["fun", "motivational", "meme", "mixed", "off"])
    parser.add_argument("--flavor-frequency", choices=["every_event", "daily", "milestones_only"])
    parser.add_argument("--flavor-events", help="comma-separated event names or all")
    parser.add_argument("--quiet-hours", help="quiet interval HH:MM-HH:MM in the player's time zone, or none")
    parser.add_argument("--easter-eggs", choices=["on", "off"])


def _mode_preview_cards(state: dict, state_path: Path | None = None) -> list[dict]:
    from graphics.render_card import render_quest
    fixture=json.loads((ROOT/'fixtures/demo/card.json').read_text(encoding='utf-8'))
    state_path=state_path or DEFAULT_STATE_PATH
    out=state_path.parent/'output'/'onboarding'; out.mkdir(parents=True,exist_ok=True)
    result=[]
    for mode,label in (("knight","Knight"),("pirate","Pirate"),("meme","Chronically Online")):
        sample=json.loads(json.dumps(fixture)); sample['player']['theme']=mode; sample['player']['level']=state.get('level',1)
        path=render_quest(sample,out/f'{mode}-sample.png')
        result.append({'mode':mode,'name':label,'card':str(path)})
    return result


def _configure_flavor(state: dict, args: argparse.Namespace, *, interactive: bool = False) -> tuple[dict, list[dict]]:
    from .flavor import default_settings, preview_lines, validate_settings
    current = {**default_settings(), **((state.get("settings") or {}).get("flavor") or {})}
    raw_events = args.flavor_events
    values = {
        "tone": args.tone,
        "frequency": args.flavor_frequency,
        "events": (["all"] if raw_events.strip().lower() == "all" else [part.strip() for part in raw_events.split(",") if part.strip()]) if raw_events else None,
        "quietHours": "__clear__" if args.quiet_hours and args.quiet_hours.strip().lower() == "none" else args.quiet_hours,
        "easterEggs": {"on": True, "off": False}.get(args.easter_eggs),
    }
    if interactive:
        def ask(label: str, default: str) -> str:
            try:
                answer = input(f"{label} [{default}]: ").strip()
            except EOFError:
                answer = ""
            return answer or default
        values["tone"] = ask("Flavor style: fun, motivational, meme, mixed, or off", str(values["tone"] or current["tone"]))
        values["frequency"] = ask("How often: every_event, daily, or milestones_only", str(values["frequency"] or current["frequency"]))
        default_events = "all" if current["events"] == ["all"] else ",".join(current["events"])
        event_text = ask("Which events: comma-separated names or all", str(raw_events or default_events))
        values["events"] = ["all"] if event_text.lower() == "all" else [part.strip() for part in event_text.split(",") if part.strip()]
        default_quiet = current["quietHours"] or "none"
        quiet_text = ask("Quiet hours in your time zone (HH:MM-HH:MM) or none", str(args.quiet_hours or default_quiet))
        values["quietHours"] = "__clear__" if quiet_text.lower() == "none" else quiet_text
        egg_default = "on" if current["easterEggs"] else "off"
        egg_text = ask("Easter-egg milestones: on or off", str(args.easter_eggs or egg_default))
        values["easterEggs"] = {"on": True, "off": False}.get(egg_text.lower())
    updated = {key: value if value is not None else current[key] for key, value in values.items()}
    if updated["quietHours"] == "__clear__":
        updated["quietHours"] = None
    try:
        updated = validate_settings(updated)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    state.setdefault("settings", {})["flavor"] = updated
    zone = state.get("player", {}).get("timeZone", "UTC")
    from zoneinfo import ZoneInfo
    today = datetime.now(ZoneInfo(zone)).date().isoformat()
    return updated, preview_lines(state, today, limit=3)


def _flavor_events_for_state(state: dict, day: str) -> list[str]:
    record = (state.get("dailyRecords") or {}).get(day) or {}
    ledger = state.get("awardLedger") or {}
    boss = state.get("boss") or {}
    events = []
    if record.get("goalReached"):
        events.append("goal_reached")
    if (boss.get("status") == "won" and boss.get("wonOn") == day):
        events.append("boss_won")
    if boss.get("status") == "lost" and boss.get("lostOn") == day:
        events.append("boss_lost")
    if boss.get("startedOn") == day and boss.get("status") in {"active", "unavailable"}:
        events.append("boss_appears")
    if boss.get("status") == "active" and isinstance(boss.get("hp"), int) and isinstance(boss.get("maxHp"), int) and boss.get("maxHp", 0) > 0 and boss["hp"] * 2 <= boss["maxHp"] and any(row.get("localDate") == day for row in boss.get("damageLog", [])):
        events.append("boss_half_hp")
    if any(row.get("kind") == "boss-win" and row.get("localDay") == day for row in ledger.values()):
        events.append("level_up")
    if any(row.get("evidenceType") == "reply_back_10k" and row.get("localDate") == day for row in boss.get("damageLog", [])):
        events.append("reply_back_big")
    player = state.get("player", {})
    target = player.get("followerTarget")
    snapshots = [row for row in state.get("snapshots", []) if isinstance(row.get("followers"), int)]
    current_snapshot = next((row for row in reversed(snapshots) if row.get("localDate") == day), None)
    if isinstance(target, int) and current_snapshot and current_snapshot["followers"] >= target:
        earlier = [row for row in snapshots if row.get("localDate", "") < day]
        if not earlier or earlier[-1]["followers"] < target:
            events.append("follower_milestone")
    if (state.get("streak") or {}).get("current") == 7 and record.get("allCoreComplete"):
        events.append("streak_7")
    if record.get("status") == "missed" and (state.get("streak") or {}).get("status") == "broken":
        events.append("streak_broken")
    if record.get("coverage") == "verified" and not record.get("allCoreComplete"):
        stats = record.get("activityStats", {})
        if stats and not any(int(value or 0) for value in stats.values() if isinstance(value, (int, float))):
            events.append("quiet_day")
    recent = (state.get("flavor") or {}).get("recent", [])
    used_today = {row.get("event") for row in recent if row.get("date") == day}
    return [event for event in events if event not in used_today]


def _flavor_line(state: dict, event: str | list[str] | None, day: str) -> str | None:
    if not event:
        return None
    from .flavor import pick_line
    for candidate in event if isinstance(event, list) else [event]:
        line = pick_line(candidate, state, day)
        if line:
            return line
    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="x-quest", description="Local X Quest engine and synthetic demo")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("demo", help="run the offline multi-day synthetic demo")
    p.add_argument("--out", default="/workspace/x-quest/output/demo")

    p = sub.add_parser("start", help="initialize or resume local state")
    _state_parser(p)
    p.add_argument("--theme", choices=["knight", "pirate", "meme"])
    p.add_argument("--handle", help="public X handle")
    p.add_argument("--baseline-followers", type=int, help="verified count from the built-in public profile read")
    p.add_argument("--baseline-source", choices=["public","manual"], default="public")
    p.add_argument("--player-id", help="public X user ID used only to match replies")
    _flavor_arguments(p)

    p = sub.add_parser("rest-day", help="mark one planned rest day without breaking the streak")
    _state_parser(p)
    p.add_argument("--date", help="player-local date; defaults to today")

    p = sub.add_parser("ingest", help="validate and score one normalized observation JSON file")
    _state_parser(p)
    p.add_argument("observation", help="path to observation JSON produced by the Grok Bot adapter")
    p.add_argument("--force", action="store_true", help="allow daily activity counts to decrease (for deleted or removed posts)")

    p = sub.add_parser("status", help="show saved local progress and sync budget")
    _state_parser(p)

    p = sub.add_parser("sync", help="prepare an on-demand public read; the Grok Bot adapter performs it")
    _state_parser(p)
    p.add_argument("--full", action="store_true", help="plan the profile and activity snapshot pair")

    p = sub.add_parser("usage", help="record or summarize built-in X public-read usage")
    _state_parser(p)
    p.add_argument("--record", action="store_true")
    p.add_argument("--endpoint", default="")
    p.add_argument("--items-returned", type=int, default=0)
    p.add_argument("--reads-left-today", type=int)
    p.add_argument("--reads-left-minute", type=int)
    p.add_argument("--rate-limited", action="store_true")

    p = sub.add_parser("goal", help="show or set the personal follower goal")
    goal_sub=p.add_subparsers(dest="goal_command",required=True)
    goal_show=goal_sub.add_parser("show",help="show goal suggestions and milestones")
    _state_parser(goal_show)
    goal_season=goal_sub.add_parser("season1",help="activate the suggested first season while keeping the final goal")
    _state_parser(goal_season)
    goal_set=goal_sub.add_parser("set",help="set a personal follower target")
    _state_parser(goal_set)
    goal_set.add_argument("target",type=int)
    goal_set.add_argument("--accept-long-goal",action="store_true")
    goal_set.add_argument("--baseline-followers",type=int)

    p = sub.add_parser("flavor", help="preview flavor lines for the selected style")
    _state_parser(p)
    p.add_argument("--preview", action="store_true", help="show up to three sample lines without changing state")
    p.add_argument("--event", choices=["morning_missions", "streak_at_risk", "streak_broken", "quiet_day", "boss_appears", "boss_half_hp", "boss_lost", "boss_won", "level_up", "reply_back_big", "follower_milestone", "goal_reached", "streak_7"])

    p = sub.add_parser("feedback", help="create or list local feedback drafts; never sends them")
    _state_parser(p)
    p.add_argument("--type", choices=["bug", "feature", "idea", "art", "other"])
    p.add_argument("--text", help="plain-language feedback; it is only used to build a draft")
    p.add_argument("--include-diagnostics", action="store_true", help="append the allowlisted local diagnostics")
    p.add_argument("--list", action="store_true", help="list prior local drafts instead of creating one")

    p = sub.add_parser("boss", help="show the current level-gate boss")
    boss_sub=p.add_subparsers(dest="boss_command", required=True)
    boss_status_parser=boss_sub.add_parser("status", help="show boss health, attempts, and availability")
    _state_parser(boss_status_parser)

    p = sub.add_parser("render", help="render a local game card or map; never posts to X")
    _state_parser(p)
    p.add_argument("type", choices=["quest","share","report","post","boss-encounter","boss-progress","boss-victory","goal-victory","boss-lost","level-up","streak","feedback-thanks","map","gallery"])
    p.add_argument("--out", help="output file path (for gallery, a PNG file path, not a folder)")

    p = sub.add_parser("help", help="show the local X Quest command guide")

    p = sub.add_parser("missions", help="show quests for a date")
    _state_parser(p)
    p.add_argument("--date")

    p = sub.add_parser("report", help="show a saved report without remote reads")
    _state_parser(p)
    p.add_argument("date", nargs="?")
    p.add_argument("--refresh", action="store_true", help="request platform sync (not implemented by local engine)")

    p = sub.add_parser("page", help="render a self-contained dashboard Page document with an injected snapshot")
    _state_parser(p)
    p.add_argument("--date")
    p.add_argument("--out", default="/workspace/x-quest/output/dashboard-page.html")

    p = sub.add_parser("settings", help="show or change local preferences")
    _state_parser(p)
    p.add_argument("--strategy", choices=["rookie", "connector", "creator", "builder"])
    p.add_argument("--pace", choices=["casual", "standard", "sprint"])
    p.add_argument("--theme", choices=["knight", "pirate", "meme"])
    p.add_argument("--time-zone")
    p.add_argument("--handle", help="public X handle")
    p.add_argument("--goal")
    p.add_argument("--topic", action="append", help="player topic; repeat at most three times")
    p.add_argument("--morning-sync-at", help="local 24-hour time, e.g. 09:00")
    p.add_argument("--evening-sync-at", help="local 24-hour time, e.g. 21:00")
    p.add_argument("--fast-checks", type=int, choices=[0, 1, 2], help="opt in to zero, one, or two daytime X checks")
    p.add_argument("--fast-check-at", action="append", help="set a daytime check time, e.g. 13:00; repeat at most twice")
    p.add_argument("--quiet-start", help="local quiet-hours start, e.g. 22:00")
    p.add_argument("--quiet-end", help="local quiet-hours end, e.g. 08:00")
    p.add_argument("--notification-delivery", choices=["daytime_digest", "evening_digest"])
    p.add_argument("--notify-unanswered-public-replies", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--notify-author-posts", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--daily-sync", action=argparse.BooleanOptionalAction, default=None, help="opt in or out of one daily sync routine")
    p.add_argument("--daily-sync-at", help="local time for the optional daily sync, e.g. 09:00")
    p.add_argument("--share-hashtag", action="append", help="set share-post hashtag(s), up to two")
    _flavor_arguments(p)

    p = sub.add_parser("watchlist", help="show or edit the approved public author watchlist")
    _state_parser(p)
    p.add_argument("--add", help="add a public @handle to the local watchlist")
    p.add_argument("--name", default="", help="optional display name for --add")
    p.add_argument("--topic", action="append", default=[], help="topic for --add; repeat at most three times")
    p.add_argument("--remove", help="remove a public @handle from the local watchlist")

    p = sub.add_parser("share", help="create a daily or weekly share draft; never posts to X")
    _state_parser(p)
    p.add_argument("--type", choices=["quest", "share", "report", "post"], default="share")
    p.add_argument("--out", default="/workspace/x-quest/output/share.png")
    p.add_argument("--badge", default="trailhead")
    p.add_argument("--include-handle", action="store_true", help="include the current handle on the image")
    p.add_argument("--include-level", action="store_true", help="include the current level on the image")
    p.add_argument("--include-earned-date", action="store_true", help="include the badge date on the image")
    share_sub=p.add_subparsers(dest="share_command")
    daily_share=share_sub.add_parser("daily",help="create a verified daily social post draft")
    _state_parser(daily_share); daily_share.add_argument("--date"); daily_share.add_argument("--out"); daily_share.add_argument("--skip",action="store_true"); daily_share.add_argument("--hashtags",action="append")
    weekly_share=share_sub.add_parser("weekly",help="create a verified weekly recap draft")
    _state_parser(weekly_share); weekly_share.add_argument("--week",help="ISO week such as 2026-W50"); weekly_share.add_argument("--out"); weekly_share.add_argument("--skip",action="store_true"); weekly_share.add_argument("--hashtags",action="append")

    p = sub.add_parser("export", help="write portable progress without platform IDs")
    _state_parser(p)
    p.add_argument("--out", default="/workspace/x-quest/output/x-quest-export.json")

    p = sub.add_parser("import", help="validate and restore portable X Quest progress")
    _state_parser(p)
    p.add_argument("source", help="path to a portable export JSON file")

    p = sub.add_parser("plan-sync", help="emit an auditable read plan without making reads")
    _state_parser(p)
    p.add_argument("--extra", action="store_true")
    p.add_argument("--check-kind", choices=["full", "fast-update", "author-watchlist"], default="full")
    p.add_argument("--batch-search-supported", action="store_true", help="assert the Bot runtime can query the approved author list in one public read")

    p = sub.add_parser("update", help="show safe versioned upgrade guidance")
    p.add_argument("target", nargs="?", default="X Quest")

    p = sub.add_parser("migrate", help="migrate a known legacy state schema with a retained backup")
    _state_parser(p)

    p = sub.add_parser("reset", help="reset local state after explicit confirmation")
    _state_parser(p)
    p.add_argument("--confirm", action="store_true")
    return parser


def _main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "help":
        print("X Quest: choose a personal follower goal and pace; missions suggests a quest; do it yourself on X; ingest verified observations; report reviews progress. The engine never posts automatically.\n\nCommands: start, sync, status, usage, share daily|weekly, goal show|set, missions, ingest, report, settings, rest-day, boss status, feedback, flavor, render, page, export, import, update, reset. Run `python -m engine.cli COMMAND --help` for command options.")
        return 0
    if args.command == "demo":
        state = run_demo(args.out)
        print(f"Demo complete: {state['xp']} XP, {len(state['achievements'])} badges. Outputs: {Path(args.out).resolve()}")
        return 0
    path = _state_path(args)
    if args.command == "render" and args.type == "gallery":
        from graphics.render_card import render_gallery
        from .dashboard import render_dashboard_gallery
        destination = Path(args.out or "/workspace/x-quest/output/gallery/contact-sheet.png")
        render_gallery(destination)
        dashboard_gallery = render_dashboard_gallery(destination.with_name("dashboard-gallery.html"))
        print(f"Rendered card gallery: {destination.resolve()}\nRendered dashboard gallery: {dashboard_gallery.resolve()}")
        return 0
    if args.command == "start":
        is_new = not path.exists()
        state = load_state(path)
        if args.handle: state["player"]["handle"]=args.handle if args.handle.startswith("@") else "@"+args.handle
        if args.player_id: state["player"]["id"]=args.player_id
        if getattr(args,"baseline_followers",None) is not None:
            if args.baseline_followers<0: raise SystemExit("Baseline followers cannot be negative.")
            baseline_at=utc_iso()
            state["player"].update({"baselineFollowers":args.baseline_followers,"baselineAt":baseline_at,"baselineSource":args.baseline_source})
            from zoneinfo import ZoneInfo
            baseline_day=datetime.fromisoformat(baseline_at.replace("Z","+00:00")).astimezone(ZoneInfo(state["player"].get("timeZone","UTC"))).date().isoformat()
            if not any(row.get("observedAt")==baseline_at for row in state.setdefault("snapshots",[])):
                state["snapshots"].append({"id":f"baseline:{baseline_at}","localDate":baseline_day,"observedAt":baseline_at,"followers":args.baseline_followers,"coverage":"verified","source":args.baseline_source})
            from .scoring import _ensure_day
            starter_record=_ensure_day(state,baseline_day)
            if is_new:
                from .missions import generate_starter_mission
                starter_record["missions"]=[generate_starter_mission(state["player"]["strategy"],state["player"]["pace"],baseline_day,player_id=state["player"].get("id",""))]
        if args.theme:
            state["player"]["theme"] = args.theme
        flavor_settings, _preview = _configure_flavor(state, args, interactive=False)
        preview = _preview if any(getattr(args, name, None) is not None for name in ("tone", "flavor_frequency", "flavor_events", "quiet_hours", "easter_eggs")) else []
        if is_new or args.handle or args.player_id or getattr(args,"baseline_followers",None) is not None or any(getattr(args, name, None) is not None for name in ("theme","tone", "flavor_frequency", "flavor_events", "quiet_hours", "easter_eggs")):
            save_state(state, path)
        if is_new:
            print(f"Initialized local X Quest state: {path}")
        else:
            print(f"Resumed local X Quest state: {path}")
        from .goals import suggestions
        base=state["player"].get("baselineFollowers")
        from .goals import config as goals_config
        print(json.dumps({"theme":state["player"]["theme"],"styleHint":"Knight is the default. Change style later with settings --theme knight|pirate|meme.","baselineFollowers":base,"baselineSource":state["player"].get("baselineSource"),"goalSuggestions":suggestions(base) if base is not None else [],"growthAssumption":goals_config()["assumptionNote"],"flavor": flavor_settings, "preview": preview,"starterMission":state.get("dailyRecords",{}).get(baseline_day,{}).get("missions",[None])[0] if getattr(args,"baseline_followers",None) is not None and is_new else None,"modePreviewCards":[]}, ensure_ascii=False, indent=2))
        return 0
    if args.command == "rest-day":
        state = load_state(path)
        from zoneinfo import ZoneInfo
        from .achievements import unlock
        today=datetime.now(ZoneInfo(state["player"].get("timeZone","UTC"))).date()
        try: planned=date.fromisoformat(args.date) if args.date else today
        except ValueError: raise SystemExit("Rest-day date must use YYYY-MM-DD.")
        if planned < today or planned > today+timedelta(days=6):
            raise SystemExit("Choose today or a date within the next six days.")
        records=state.setdefault("dailyRecords",{}); key=planned.isoformat()
        recent=[date.fromisoformat(day) for day,row in records.items() if row.get("restDay") is True and abs((planned-date.fromisoformat(day)).days)<7]
        if recent:
            raise SystemExit("Rest days are limited to one in any seven-day period.")
        if records.get(key,{}).get("coverage")=="verified":
            raise SystemExit("A verified activity day cannot be changed to a rest day.")
        records[key]={"localDate":key,"status":"rest","coverage":"planned","restDay":True,"allCoreComplete":False,"xpEarned":0,"missions":[],"usedEvidenceIds":[],"report":"Planned rest day. No XP was awarded."}
        if planned == today:
            # Planned rest days preserve the stored streak; recomputing from
            # partial local records can undercount earlier verified days.
            if not isinstance(state.setdefault("streak", {}).get("current"), int) or state["streak"].get("current", 0) <= 0:
                from .scoring import _streak
                state["streak"] = _streak(state, key)
            state["streak"].update({"status": "rested"})
            if state["player"].get("theme")=="meme" and state["streak"].get("current",0)>0:
                unlock(state,"touched-grass",key)
        save_state(state,path)
        print(json.dumps({"restDay":key,"status":"planned","xp":0,"streak":state["streak"],"achievement":next((row for row in state["achievements"] if row.get("id")=="touched-grass" and row.get("earnedAt")==key),None)},indent=2))
        return 0
    if args.command == "update":
        print("Updates use a tagged source release. Back up state, validate/migrate before activation, and keep rollback data. No remote installer is run by this command.")
        return 0
    if args.command == "migrate":
        state = migrate_file(path)
        print(json.dumps({"schemaVersion": state["schemaVersion"], "backup": str(path.with_suffix(path.suffix + ".bak")), "backupGenerations": 5}, indent=2))
        return 0
    if args.command == "import":
        incoming = _read_json(Path(args.source))
        # Operational caches and cross-account contact IDs are intentionally not
        # portable. Supply schema defaults before validation and keep local values.
        incoming.setdefault("contacts", {})
        incoming.setdefault("budget", {})
        incoming = migrate_state(incoming)
        incoming = _validate_state_schema(incoming)
        incoming = _merge_portable_state(load_state(path), incoming)
        save_state(incoming, path)
        print(f"Imported validated progress to {path}")
        return 0
    if args.command == "reset":
        if not args.confirm:
            print("Reset would remove local quests, XP, snapshots, and settings. Re-run with --confirm after reviewing the state path.")
            return 2
        for candidate in (path, *path.parent.glob(path.name + ".bak*")):
            candidate.unlink(missing_ok=True)
        print(f"Removed local game state at {path}")
        return 0
    state = load_state(path)
    if args.command == "sync":
        from .budget import new_budget, plan_sync
        from zoneinfo import ZoneInfo
        now=datetime.now(ZoneInfo(state.get("player",{}).get("timeZone","UTC")))
        saved_budget=state.get("budget") or {}
        budget=saved_budget if saved_budget.get("localDay")==now.date().isoformat() else new_budget(now.date().isoformat())
        cooldown=budget.get("cooldownUntil")
        if cooldown and datetime.fromisoformat(cooldown.replace("Z","+00:00"))>now:
            plan={"reads":[],"deferred":[f"X reads are paused until {cooldown}."],"networkCallsMade":0}
        else:
            plan=plan_sync(budget,extra_requested=True,check_kind="full" if args.full else "fast-update")
        print(json.dumps({"requestedAt":now.isoformat(timespec="seconds"),"request":"full" if args.full else "fast","plan":plan,"adapter":"The Grok Bot must perform supported built-in reads, log each one with usage --record, and submit the normalized observation with ingest. The local engine made no X calls."},indent=2))
        return 0
    if args.command == "usage":
        now=datetime.now(timezone.utc); cutoff=now-timedelta(days=30)
        rows=[r for r in state.get("usageLog",[]) if datetime.fromisoformat(r["timestamp"].replace("Z","+00:00"))>=cutoff]
        if args.record:
            if not args.endpoint or args.items_returned<0 or (args.reads_left_today is not None and args.reads_left_today<0) or (args.reads_left_minute is not None and args.reads_left_minute<0): raise SystemExit("Provide an endpoint and non-negative usage counts.")
            nowstr=utc_iso(); rows.append({"timestamp":nowstr,"endpoint":args.endpoint[:80],"itemsReturned":args.items_returned,"readsLeftToday":args.reads_left_today,"readsLeftMinute":args.reads_left_minute,"rateLimited":bool(args.rate_limited)})
            state["usageLog"]=rows[-1000:]; save_state(state,path)
        state["usageLog"]=rows[-1000:]; save_state(state,path)
        from zoneinfo import ZoneInfo
        today=datetime.now(ZoneInfo(state.get("player",{}).get("timeZone","UTC"))).date().isoformat(); daily=[r for r in rows if datetime.fromisoformat(r["timestamp"].replace("Z","+00:00")).astimezone(ZoneInfo(state.get("player",{}).get("timeZone","UTC"))).date().isoformat()==today]
        print(json.dumps({"readsToday":len(daily),"dailyBudget":int(state.get("budget",{}).get("hardLimit",12)),"accountReadsLeftToday":daily[-1]["readsLeftToday"] if daily else None,"accountDailyLimit":1000,"readsLeftThisMinute":daily[-1]["readsLeftMinute"] if daily else None,"rateLimitErrorsToday":sum(r["rateLimited"] for r in daily),"cost":"$0 (free built-in reads)","accountLimitNote":"The 1,000/day limit is per user and shared with other bots; this is only the last remaining value observed."},indent=2))
        return 0
    if args.command == "goal":
        from .goals import suggestions,milestones,estimated_months,estimate_range,season_one_target,recalibrated_milestones,recalibration
        player=state["player"]; base=args.baseline_followers if args.goal_command=="set" and args.baseline_followers is not None else player.get("baselineFollowers")
        if base is None: raise SystemExit("Set a verified or manually reported baseline first; X Quest never assumes a follower count.")
        if args.goal_command=="show":
            target=player.get("finalGoal") or player.get("followerTarget")
            print(json.dumps({"baseline":base,"goal":player.get("followerTarget") or target,"finalGoal":player.get("finalGoal"),"suggestions":suggestions(base),"milestones":state.get("levels",[]),"recalibration":recalibration(state.get("snapshots",[]),base,player.get("followerTarget") or target) if target else {"ready":False},"assumption":"Estimated duration is a range based on the tiered monthly rates in config/goals.json; real pace replaces it after 14 days."},indent=2)); return 0
        if args.goal_command=="season1":
            final=player.get("finalGoal")
            if not final: raise SystemExit("Choose a final goal before starting Season 1.")
            current=max((r["followers"] for r in state.get("snapshots",[]) if isinstance(r.get("followers"),int)),default=base)
            season=season_one_target(current,final); state["player"].update({"baselineFollowers":current,"baselineAt":state.get("snapshots",[])[-1].get("observedAt") if state.get("snapshots") else utc_iso(),"baselineSource":"snapshot","followerTarget":season,"goalReachedAt":None})
            state["levels"]=milestones(current,season)
            save_state(state,path); print(json.dumps({"seasonTarget":season,"finalGoal":final,"seasonBaseline":current,"milestones":state["levels"],"season":"Season 1"},indent=2)); return 0
        target=args.target
        if target<=base or target>10_000_000: raise SystemExit("Goal must be above baseline and no greater than 10,000,000.")
        months=estimated_months(base,target); month_range=estimate_range(base,target); longest=month_range[1]
        if longest>12 and not args.accept_long_goal: raise SystemExit((f"Long journey warning: estimated about {month_range[0]:.0f}–{month_range[1]:.0f} months. Confirm with --accept-long-goal." if longest<=36 else f"Strong warning: estimated about {month_range[0]:.0f}–{month_range[1]:.0f} months. Suggested Season 1 target: {season_one_target(base,target)}. Keep the final goal with --accept-long-goal."))
        ladder=milestones(base,target)
        current=max((r["followers"] for r in state.get("snapshots",[]) if isinstance(r.get("followers"),int)),default=base)
        prior=state.get("levels",[]); state["player"]["baselineFollowers"]=base; state["player"]["finalGoal"]=target; state["player"]["followerTarget"]=target
        state["levels"]=recalibrated_milestones(base,target,current,prior) if prior and current<target else prior if prior else ladder
        state["player"]["goalReachedAt"]=next((row.get("localDate") for row in reversed(state.get("snapshots",[])) if current>=target),None)
        save_state(state,path); print(json.dumps({"goal":target,"estimatedMonths":round(months,1),"estimatedMonthsRange":[round(value,1) for value in month_range],"milestones":state["levels"],"currentFollowers":current,"victoryReached":current>=target,"seasonSuggestion":season_one_target(base,target) if longest>36 else None},indent=2)); return 0
    if hasattr(args, "date") and args.date is None:
        from zoneinfo import ZoneInfo
        args.date = datetime.now(ZoneInfo(state.get("player", {}).get("timeZone", "UTC"))).date().isoformat()
    if args.command == "flavor":
        from .flavor import preview_lines
        if not args.preview:
            raise SystemExit("Use `flavor --preview` to show sample lines.")
        from zoneinfo import ZoneInfo
        day = datetime.now(ZoneInfo(state.get("player", {}).get("timeZone", "UTC"))).date().isoformat()
        print(json.dumps({"flavor": state.get("settings", {}).get("flavor", {}), "preview": preview_lines(state, day, args.event, 3)}, ensure_ascii=False, indent=2))
        return 0
    if args.command == "feedback":
        if args.list:
            print(json.dumps(state.get("feedback", []), ensure_ascii=False, indent=2))
            return 0
        if not args.type:
            raise SystemExit("Choose --type bug|feature|idea|art|other, or use --list.")
        if args.text is None:
            raise SystemExit("Feedback --text is required.")
        from .feedback import add_feedback_record, build_feedback, sanitize_text
        try:
            cleaned=sanitize_text(args.text)
            result = build_feedback(state, args.type, cleaned, include_diagnostics=args.include_diagnostics)
            add_feedback_record(state, args.type, cleaned, result["chars"])
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        save_state(state, path)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "boss":
        from .bosses import boss_status
        print(json.dumps(boss_status(state), indent=2))
        return 0
    if args.command == "render":
        from .bosses import boss_status
        from .rendering import map_data_for_state
        from graphics.render_card import (render_boss_encounter,render_boss_progress,render_boss_victory,render_goal_victory,render_boss_lost,render_level_up,render_streak,render_feedback_thanks,render_map,render_quest,render_report,render_share,render_post_alert,render_gallery)
        destination=Path(args.out or ("/workspace/x-quest/output/gallery/contact-sheet.png" if args.type=="gallery" else f"/workspace/x-quest/output/{args.type}.png"))
        boss_data=boss_status(state)
        from zoneinfo import ZoneInfo
        today=datetime.now(ZoneInfo(state.get("player",{}).get("timeZone","UTC"))).date().isoformat()
        boss_data["todayDamage"]=[f"{row.get('evidenceType','evidence').replace('_',' ')} · −{row.get('damage',0)} HP" for row in boss_data.get("damageLog",[]) if row.get("localDate")==today][:5]
        payload={"player":state.get("player",{}),"boss":boss_data,"level":state.get("level",1),"xp":state.get("xp"),"followers":state.get("snapshots",[])[-1].get("followers") if state.get("snapshots") else None,"followerGoal":state.get("player",{}).get("followerTarget"),"dayNumber":len(state.get("dailyRecords",{}))}
        fixture_path=ROOT/"fixtures/demo/card.json"
        fixture=json.loads(fixture_path.read_text(encoding="utf-8"))
        player={**fixture.get("player",{}),**state.get("player",{}),"level":state.get("level",1)}
        payload={**fixture,"player":player,"level":state.get("level",1),"streak":state.get("streak",{}),"boss":boss_data,"xp":state.get("xp",0)}
        renderers={"quest":render_quest,"report":render_report,"share":render_share,"post":render_post_alert,"boss-encounter":render_boss_encounter,"boss-progress":render_boss_progress,"boss-victory":render_boss_victory,"goal-victory":render_goal_victory,"boss-lost":render_boss_lost,"level-up":render_level_up,"streak":render_streak,"feedback-thanks":render_feedback_thanks,"map":render_map}
        if args.type == "post":
            payload=json.loads((ROOT/"fixtures/demo/post-alert.json").read_text(encoding="utf-8")); payload["player"].update(player)
        elif args.type == "feedback-thanks": payload={"player":player}
        elif args.type == "map": payload.update(map_data_for_state(state))
        elif args.type == "streak": payload["streak"]=state.get("streak",{})
        elif args.type == "level-up":
            wins=[row for row in state.get("awardLedger",{}).values() if row.get("kind")=="boss-win" and row.get("localDay")==today]
            if not wins: raise SystemExit("No verified level unlock is recorded for today.")
            win=wins[-1]; payload.update({"level":win.get("level"),"boss":{"id":win.get("bossId"),"name":boss_data.get("name")},"nextGoal":"Continue with the next level's verified quest."})
        elif args.type == "goal-victory":
            goal=state.get("player",{}).get("finalGoal") or state.get("player",{}).get("followerTarget")
            current=max((row["followers"] for row in state.get("snapshots",[]) if isinstance(row.get("followers"),int)),default=None)
            if not isinstance(goal,int) or not isinstance(current,int) or current<goal: raise SystemExit("The saved follower goal has not been reached in a verified snapshot.")
            payload={"player":player,"goal":{"target":goal,"current":current,"reachedOn":state.get("snapshots",[])[-1].get("localDate") if state.get("snapshots") else None}}
        elif args.type == "boss-lost" and (state.get("boss") or {}).get("status")!="lost":
            raise SystemExit("No lost boss is recorded; the card only represents a real boss outcome.")
        today = datetime.now(ZoneInfo(state.get("player", {}).get("timeZone", "UTC"))).date().isoformat()
        flavor_event = {"quest":"morning_missions","boss-encounter": "boss_appears", "boss-progress": "boss_half_hp", "boss-victory": "boss_won","boss-lost":"boss_lost"}.get(args.type)
        actual_events = _flavor_events_for_state(state, today)
        flavor_text = _flavor_line(state, flavor_event, today) if flavor_event in actual_events else None
        if flavor_text:
            payload["flavor"] = flavor_text
            save_state(state, path)
        renderer=renderers[args.type]
        renderer(payload,destination)
        print(f"Rendered {args.type}: {destination.resolve()}")
        return 0
    if args.command == "page":
        from .dashboard import render_page
        flavor_text = _flavor_line(state, _flavor_events_for_state(state, args.date), args.date)
        payload = build_payload(state, args.date, flavor=flavor_text)
        destination = Path(args.out)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(render_page(payload), encoding="utf-8")
        if flavor_text:
            save_state(state, path)
        print(f"Rendered self-contained dashboard Page payload as of {payload['asOf']}: {destination}")
        return 0
    if args.command == "ingest":
        observation = _read_json(Path(args.observation))
        observation = _validate_observation_schema(observation)
        observed = datetime.fromisoformat(observation["observedAt"].replace("Z", "+00:00"))
        from zoneinfo import ZoneInfo
        local_today = observed.astimezone(ZoneInfo(state["player"].get("timeZone", "UTC"))).date()
        if date.fromisoformat(observation["localDate"]) > local_today:
            raise SystemExit("Observation localDate cannot be after observedAt in the player's time zone.")
        finalize_through(state, (date.fromisoformat(observation["localDate"]) - timedelta(days=1)).isoformat())
        try:
            score_observation(state, observation, force=args.force)
        except ScoringError as exc:
            raise SystemExit(str(exc)) from exc
        flavor_text = _flavor_line(state, _flavor_events_for_state(state, observation["localDate"]), observation["observedAt"])
        save_state(state, path)
        print(json.dumps({"localDate": observation["localDate"], "xp": state["xp"], "streak": state["streak"], "report": state["dailyRecords"][observation["localDate"]].get("report", ""), "flavor": flavor_text}, ensure_ascii=False, indent=2))
        return 0
    if args.command == "status":
        automation = state.get("automation", {})
        from .bosses import boss_status
        zone = state.get("player", {}).get("timeZone", "UTC")
        from zoneinfo import ZoneInfo
        local_now = datetime.now(ZoneInfo(zone))
        flavor_events = _flavor_events_for_state(state, local_now.date().isoformat())
        if not flavor_events and state.get("streak", {}).get("current", 0) > 0 and local_now.hour >= 20:
            day_record = state.get("dailyRecords", {}).get(local_now.date().isoformat(), {})
            if not day_record.get("allCoreComplete"):
                flavor_events = ["streak_at_risk"]
        flavor_text = _flavor_line(state, flavor_events, local_now.isoformat())
        if flavor_text:
            save_state(state, path)
        print(json.dumps({
            "xp": state["xp"], "achievements": state["achievements"],
            "level": state.get("level", 1), "boss": boss_status(state),
            "streak": state["streak"], "budget": state["budget"],
            "schedule": automation.get("schedule", {}),
            "dailySync": automation.get("dailySync", {"enabled": False, "time": "09:00"}),
            "notifications": automation.get("notifications", {}),
            "watchlistCount": len(automation.get("authorWatchlist", [])),
            "pendingAlertCount": len(automation.get("pendingAlerts", [])),
            "supportMessageShown": state["supportMessageShown"],
            "flavor": flavor_text,
        }, indent=2))
    elif args.command == "missions":
        day = args.date
        record = state["dailyRecords"].get(day)
        if record is None:
            player = state["player"]
            record = {"missions": generate_missions(player["strategy"], player["pace"], day, player_id=player["id"])}
        flavor_text = _flavor_line(state, "morning_missions", args.date)
        if flavor_text:
            save_state(state, path)
        print(json.dumps({"missions": record["missions"], "flavor": flavor_text}, ensure_ascii=False, indent=2))
    elif args.command == "report":
        if args.refresh:
            print("Remote sync is a Grok Bot adapter and is not available in this local CLI. No reads were made.")
        from .bosses import boss_status
        map_card=None
        streak_card=None
        boss_lost_card=None
        feedback_thanks_card=None
        goal_victory_card=None
        output_dir=path.parent/"output"
        from .scoring import _streak
        streak_snapshot=_streak(state,args.date)
        if streak_snapshot.get("current") in {3,7,14,30,50,100}:
            from graphics.render_card import render_streak
            streak_card=output_dir/f"streak-{args.date}.png"
            render_streak({"player":state.get("player",{}),"streak":streak_snapshot},streak_card)
            streak_card=str(streak_card)
        if (state.get("boss") or {}).get("status")=="lost" and (state.get("boss") or {}).get("lostOn")==args.date:
            from graphics.render_card import render_boss_lost
            boss_lost_card=output_dir/f"boss-lost-{args.date}.png"
            render_boss_lost({"player":state.get("player",{}),"boss":state.get("boss")},boss_lost_card)
            boss_lost_card=str(boss_lost_card)
        if any(row.get("createdOn")==args.date for row in state.get("feedback",[])):
            from graphics.render_card import render_feedback_thanks
            feedback_thanks_card=output_dir/f"feedback-thanks-{args.date}.png"
            render_feedback_thanks({"player":state.get("player",{})},feedback_thanks_card)
            feedback_thanks_card=str(feedback_thanks_card)
        if state.get("player",{}).get("goalReachedAt")==args.date:
            from graphics.render_card import render_goal_victory
            current=max((row["followers"] for row in state.get("snapshots",[]) if isinstance(row.get("followers"),int)),default=None)
            goal_victory_card=output_dir/f"goal-victory-{args.date}.png"
            render_goal_victory({"player":state.get("player",{}),"goal":{"target":state["player"].get("followerTarget"),"current":current,"reachedOn":args.date}},goal_victory_card)
            goal_victory_card=str(goal_victory_card)
        last_boss=state.get("boss") or {}
        level_up_today=any(row.get("kind")=="boss-win" and row.get("localDay")==args.date for row in state.get("awardLedger",{}).values())
        if date.fromisoformat(args.date).weekday()==0 or level_up_today or last_boss.get("status")=="won" and last_boss.get("wonOn")==args.date:
            from .rendering import map_data_for_state
            from graphics.render_card import render_map
            map_card=output_dir/f"map-{args.date}.png"
            render_map({"player":state.get("player",{}),"dayNumber":len(state.get("dailyRecords",{})),"xp":state.get("xp"),"followers":state.get("snapshots",[])[-1].get("followers") if state.get("snapshots") else None,**map_data_for_state(state)},map_card)
            map_card=str(map_card)
        level_up_card=None
        if level_up_today:
            from graphics.render_card import render_level_up
            level_up=next(row for row in state.get("awardLedger",{}).values() if row.get("kind")=="boss-win" and row.get("localDay")==args.date)
            level_up_card=output_dir/f"level-up-{args.date}.png"
            render_level_up({"player":state.get("player",{}),"level":level_up.get("level"),"boss":{"id":level_up.get("bossId"),"name":last_boss.get("name")},"nextGoal":"Continue with the next level's verified quest."},level_up_card)
            level_up_card=str(level_up_card)
        flavor_text = _flavor_line(state, _flavor_events_for_state(state, args.date), args.date)
        if flavor_text:
            save_state(state, path)
        latest=max((row for row in state.get("snapshots",[]) if row.get("localDate","")<=args.date),key=lambda row:(row.get("localDate",""),row.get("observedAt","")),default=None)
        active_goal=state.get("player",{}).get("followerTarget") or state.get("player",{}).get("finalGoal")
        print(json.dumps({"date":args.date,"report":state.get("dailyRecords", {}).get(args.date, {}).get("report", "No saved report for that date."),"followers":latest.get("followers") if latest else None,"goalTarget":active_goal,"finalGoal":state.get("player",{}).get("finalGoal"),"milestones":state.get("levels",[]),"offerNewSeason":bool(goal_victory_card),"level":state.get("level",1),"boss":boss_status(state),"mapCard":map_card,"levelUpCard":level_up_card,"streakCard":streak_card,"bossLostCard":boss_lost_card,"feedbackThanksCard":feedback_thanks_card,"goalVictoryCard":goal_victory_card,"flavor":flavor_text},indent=2))
    elif args.command == "settings":
        player = state["player"]
        automation = state.setdefault("automation", new_state(time_zone=state["player"].get("timeZone", "UTC"))["automation"])
        schedule = automation.setdefault("schedule", {})
        notifications = automation.setdefault("notifications", {})
        daily_sync = automation.setdefault("dailySync", {"enabled": False, "time": "09:00"})
        share_settings = state.setdefault("settings", {}).setdefault("share", {"hashtags": ["#BuildInPublic"]})
        changed = False
        if args.handle is not None:
            import re
            handle = args.handle.strip()
            if not re.fullmatch(r"@?[A-Za-z0-9_]{1,15}", handle):
                raise SystemExit("Use a public X handle containing 1–15 letters, numbers, or underscores.")
            player["handle"] = "@" + handle.lstrip("@")
            changed = True
        if args.topic is not None:
            if len(args.topic) > 3 or any(not topic.strip() or len(topic.strip()) > 80 for topic in args.topic):
                raise SystemExit("Choose one to three non-empty topics, each no longer than 80 characters.")
            player["topics"] = [topic.strip() for topic in args.topic]
            changed = True
        for name in ("strategy", "pace", "theme", "time_zone", "goal"):
            value = getattr(args, name, None)
            if value is not None:
                key = "timeZone" if name == "time_zone" else name
                if name == "time_zone":
                    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
                    try:
                        ZoneInfo(value)
                    except (ZoneInfoNotFoundError, ValueError):
                        raise SystemExit(f"Unknown IANA time zone: {value}")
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
        if args.daily_sync is not None:
            daily_sync["enabled"] = args.daily_sync
            changed = True
        if args.daily_sync_at is not None:
            try:
                datetime.strptime(args.daily_sync_at, "%H:%M")
            except ValueError as exc:
                raise SystemExit("Daily sync time must use local HH:MM format.") from exc
            daily_sync["time"] = args.daily_sync_at
            changed = True
        if args.share_hashtag is not None:
            from .share import _hashtags
            try:
                share_settings["hashtags"] = _hashtags(state, args.share_hashtag)
            except ValueError as exc:
                raise SystemExit(str(exc)) from exc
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
        flavor_touched = any(getattr(args, name, None) is not None for name in ("tone", "flavor_frequency", "flavor_events", "quiet_hours", "easter_eggs"))
        flavor_settings, flavor_preview = _configure_flavor(state, args)
        if flavor_touched:
            changed = True
        if changed:
            save_state(state, path)
        print(json.dumps({"player": player, "automation": automation, "settings": state.get("settings", {}), "flavorPreview": flavor_preview}, ensure_ascii=False, indent=2))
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
        portable["player"]["id"] = ""
        portable["player"]["handle"] = ""
        portable.pop("contacts", None)
        portable["dashboardPageId"] = None
        portable.pop("budget", None)
        portable.pop("usageLog", None)
        portable.pop("feedback", None)
        portable.pop("lastCliError", None)
        _write_json(Path(args.out), portable)
        print(f"Exported portable state: {Path(args.out).resolve()}")
    elif args.command == "share" and args.share_command in {"daily", "weekly"}:
        from .share import build_share, record_share
        from graphics.render_card import render_share_daily, render_share_weekly
        from zoneinfo import ZoneInfo
        local_today=datetime.now(ZoneInfo(state.get("player",{}).get("timeZone","UTC"))).date()
        selected_date=args.date if args.share_command=="daily" else None
        resolved_week=getattr(args,"week",None)
        if args.share_command=="daily":
            if selected_date:
                try: share_period=date.fromisoformat(selected_date).isoformat()
                except ValueError as exc: raise SystemExit("Share date must use YYYY-MM-DD.") from exc
            else: share_period=local_today.isoformat()
        else:
            if resolved_week is None:
                resolved_week=f"{local_today.isocalendar().year}-W{local_today.isocalendar().week:02d}"
            import re
            match=re.fullmatch(r"(\d{4})-W(\d{1,2})",resolved_week)
            if not match: raise SystemExit("Use ISO week format YYYY-Www, such as 2026-W50.")
            try: share_period=date.fromisocalendar(int(match.group(1)),int(match.group(2)),1).isoformat()
            except ValueError as exc: raise SystemExit("That ISO week does not exist.") from exc
        if args.skip:
            from .share import _hashtags
            try: tags=_hashtags(state,args.hashtags)
            except ValueError as exc: raise SystemExit(str(exc)) from exc
            skipped={"scope":args.share_command,"period":share_period,"createdOn":local_today.isoformat()}
            record_share(state,skipped,"not shared"); save_state(state,path)
            print(json.dumps({"scope":args.share_command,"period":share_period,"status":"not shared","text":None,"alt":None,"imagePath":None,"hashtags":tags,"facts":[]},ensure_ascii=False,indent=2))
            return 0
        destination=Path(args.out) if args.out else path.parent/"output"/f"share-{args.share_command}-{selected_date or resolved_week}.png"
        payload=build_share(state,args.share_command,day=selected_date,week=resolved_week if args.share_command=="weekly" else None,image_path=destination,hashtags=args.hashtags)
        (render_share_daily if args.share_command=="daily" else render_share_weekly)(payload,destination)
        record_share(state,payload); save_state(state,path)
        print(json.dumps({"scope":payload["scope"],"period":payload["period"],"status":"drafted","text":payload["text"],"alt":payload["alt"],"imagePath":str(destination.resolve()),"hashtags":payload["hashtags"],"facts":payload["facts"]},ensure_ascii=False,indent=2))
        return 0
    elif args.command == "share":
        from graphics.render_card import render_quest, render_share, render_report, render_post_alert
        fixture_path = ROOT / ("fixtures/demo/post-alert.json" if args.type == "post" else "fixtures/demo/card.json")
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        fixture["player"]["handle"] = state["player"].get("handle", "")
        fixture["player"]["theme"] = state["player"].get("theme", "knight")
        fixture["player"]["timeZone"] = state["player"].get("timeZone", "UTC")
        fixture["player"]["followerTarget"] = state["player"].get("followerTarget") or state["player"].get("finalGoal")
        fixture["player"]["levels"] = state.get("levels", [])
        snapshots=sorted(state.get("snapshots",[]),key=lambda row:(row.get("observedAt",""),row.get("localDate","")))
        latest=snapshots[-1] if snapshots else None
        previous=snapshots[-2] if len(snapshots)>1 else None
        fixture["follower"]={"current":latest.get("followers") if latest else None,"target":fixture["player"]["followerTarget"],"change":latest.get("followers")-previous.get("followers") if latest and previous and isinstance(latest.get("followers"),int) and isinstance(previous.get("followers"),int) else None}
        if args.type != "post":
            fixture["xp"]["current"] = state["xp"]
            fixture["badge"]["id"] = args.badge
            fixture["shareSettings"] = {"includeHandle": args.include_handle, "includeLevel": args.include_level, "includeEarnedDate": args.include_earned_date}
            earned = next((b for b in state["achievements"] if b["id"] == args.badge), None)
            if earned:
                fixture["badge"].update(earned)
        flavor_text = None
        if args.type in {"quest", "report"}:
            from zoneinfo import ZoneInfo
            today = datetime.now(ZoneInfo(state.get("player", {}).get("timeZone", "UTC"))).date().isoformat()
            event = "morning_missions" if args.type == "quest" else _flavor_events_for_state(state, today)
            flavor_text = _flavor_line(state, event, today)
            if flavor_text:
                fixture["flavor"] = flavor_text
        renderer = {"quest": render_quest, "share": render_share, "report": render_report, "post": render_post_alert}[args.type]
        renderer(fixture, args.out)
        if flavor_text:
            save_state(state, path)
        print(f"Rendered {args.type} card: {Path(args.out).resolve()} (not posted)")
    return 0


def _record_cli_error(argv: list[str], exc: BaseException) -> None:
    """Save a redacted last CLI error for opt-in feedback diagnostics only."""
    state_path = DEFAULT_STATE_PATH
    try:
        index = argv.index("--state")
        if index + 1 < len(argv):
            state_path = Path(argv[index + 1])
    except ValueError:
        pass
    if not state_path.is_file():
        return
    try:
        state = load_state(state_path)
        extra_secrets=[]
        if "ingest" in argv:
            index=argv.index("ingest")
            if index+1<len(argv):
                try:
                    observation=_read_json(Path(argv[index+1]))
                    def collect(node,key=""):
                        if isinstance(node,dict):
                            for k,v in node.items(): collect(v,str(k).casefold())
                        elif isinstance(node,list):
                            for v in node: collect(v,key)
                        elif isinstance(node,str) and key in {"text","url","handle","authorname"}:
                            extra_secrets.append(node)
                    collect(observation)
                except Exception:
                    pass
        from .feedback import redact_error_message
        message = str(exc) if not isinstance(exc,SystemExit) else str(exc.code)
        state["lastCliError"]={"class":type(exc).__name__,"message":redact_error_message(message,state,extra_secrets)}
        save_state(state,state_path)
    except Exception:
        # Error reporting must never hide or replace the original CLI failure.
        return


def main(argv: list[str] | None = None) -> int:
    arguments=list(argv) if argv is not None else sys.argv[1:]
    try:
        return _main(arguments)
    except SystemExit as exc:
        if isinstance(exc.code,str):
            _record_cli_error(arguments,exc)
        raise
    except Exception as exc:
        _record_cli_error(arguments,exc)
        if isinstance(exc, ValueError):
            raise SystemExit(str(exc)) from None
        raise


if __name__ == "__main__":
    sys.exit(main())
