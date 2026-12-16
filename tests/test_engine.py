from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys

import pytest

from engine.achievements import eligible_ids, unlock
from engine.budget import BudgetError, cache_profile, cached_profile, new_budget, plan_sync, record_attempt
from engine.dashboard import build_payload, render_page, serialize_payload, safe_evidence_url
from engine.cli import main
from engine.missions import generate_missions
from engine.scoring import _matching_evidence, finalize_day, finalize_through, score_observation
from engine.state import StateError, load_state, migrate_file, new_state, save_state, update_state
from engine.timeutil import local_day

ROOT = Path(__file__).resolve().parents[1]


def _observation(state, day, items=None, **extra):
    return {
        "schemaVersion": 1,
        "localDate": day,
        "observedAt": f"{day}T20:00:00Z",
        "coverage": "verified",
        "profile": {"handle": "@demo_player", "followers": 250, "observedAt": f"{day}T19:59:00Z"},
        "activity": {"items": items or []},
        **extra,
    }


def _evidence_for_record(state, day):
    items = []
    for i, mission in enumerate(state["dailyRecords"][day]["missions"]):
        config = json.loads((ROOT / "config/missions.json").read_text())["missions"][mission["missionId"]]
        for j in range(config["minimum"]):
            row = {"id": f"e-{day}-{i}-{j}", "type": config["activityTypes"][0], "createdAt": f"{day}T14:00:00Z", "threadId": f"thread-{day}-{i}-{j}"}
            if row["type"] == "reply":
                row["coachReview"] = "relevant"
            if config.get("requiresPriorContact"):
                row["replyRecipientId"] = "known-peer"
            items.append(row)
    return items


@pytest.mark.parametrize("strategy", ["rookie", "connector", "creator", "builder"])
@pytest.mark.parametrize("pace,expected", [("casual", 3), ("standard", 3), ("sprint", 3)])
def test_all_strategy_pace_combinations_assign_up_to_three(strategy, pace, expected):
    missions = generate_missions(strategy, pace, "2026-12-01")
    assert len(missions) <= expected
    assert len({m["missionId"] for m in missions}) == len(missions)
    assert sum(m["kind"] == "core" for m in missions) >= 1


def test_assignment_is_stable_and_avoids_exact_consecutive_mission():
    day1 = generate_missions("rookie", "standard", "2026-12-01")
    day2 = generate_missions("rookie", "standard", "2026-12-02", previous_ids=[m["missionId"] for m in day1])
    assert day1 == generate_missions("rookie", "standard", "2026-12-01")
    assert not ({m["missionId"] for m in day1} & {m["missionId"] for m in day2})


def test_duplicate_evidence_cannot_complete_two_missions_and_retry_is_idempotent():
    state = new_state(strategy="connector", pace="standard")
    day = "2026-12-01"
    one_reply = [{"id": "same-evidence", "type": "reply", "createdAt": f"{day}T10:00:00Z", "threadId": "thread-1", "replyRecipientId": "peer", "coachReview": "relevant"}]
    state["contacts"]["peer"] = "2026-11-30"
    observation = _observation(state, day, one_reply)
    score_observation(state, observation)
    verified = [m for m in state["dailyRecords"][day]["missions"] if m["status"] == "verified"]
    assert len(verified) == 1
    assert verified[0]["evidenceIds"] == ["same-evidence"]
    xp = state["xp"]
    ledger = dict(state["awardLedger"])
    score_observation(state, observation)
    assert state["xp"] == xp
    assert state["awardLedger"] == ledger
    assert state["supportMessageShown"] is True
    support = state["dailyRecords"][day].get("communitySupportMessage")
    score_observation(state, observation)
    assert state["dailyRecords"][day].get("communitySupportMessage") == support


def test_sprint_scoring_respects_cap_and_badges_award_once():
    state = new_state(strategy="creator", pace="sprint")
    day = "2026-12-01"
    record = state["dailyRecords"].setdefault(day, {"missions": generate_missions("creator", "sprint", day), "usedEvidenceIds": [], "allCoreComplete": False, "coverage": "unavailable", "status": "open", "xpEarned": 0})
    state["contacts"]["known-peer"] = "2026-11-30"
    items = _evidence_for_record(state, day)
    obs = _observation(state, day, items, conversationOutcomes=[{"postId": "post-1", "originalPost": True, "repliedByOther": True}])
    score_observation(state, obs)
    assert state["dailyRecords"][day]["allCoreComplete"]
    assert state["dailyRecords"][day]["xpEarned"] <= 55
    assert state["xp"] <= 55
    before = state["xp"]
    score_observation(state, obs)
    assert state["xp"] == before
    assert state["supportMessageShown"] is True


def test_unavailable_is_pending_and_missing_followers_are_not_zero():
    state = new_state()
    day = "2026-12-02"
    obs = {"schemaVersion": 1, "localDate": day, "observedAt": f"{day}T20:00:00Z", "coverage": "unavailable", "profile": {}, "activity": {"items": []}}
    score_observation(state, obs)
    assert state["dailyRecords"][day]["status"] == "pending"
    assert state["dailyRecords"][day]["coverage"] == "unavailable"
    assert state["snapshots"] == []
    assert state["xp"] == 0


def test_elapsed_day_without_any_record_breaks_streak():
    state = new_state()
    finalize_day(state, "2026-12-01")
    assert state["dailyRecords"]["2026-12-01"]["status"] == "missed"
    assert state["streak"] == {"current": 0, "best": 0, "status": "broken"}


def test_gap_between_records_is_finalized_as_missed():
    state = new_state()
    state["dailyRecords"]["2026-12-01"] = {"localDate": "2026-12-01", "status": "complete", "coverage": "verified", "missions": [], "allCoreComplete": True}
    finalize_through(state, "2026-12-03")
    assert state["dailyRecords"]["2026-12-02"]["status"] == "missed"
    assert state["dailyRecords"]["2026-12-03"]["status"] == "missed"
    assert state["streak"]["status"] == "broken"


def test_capability_dependent_badges_do_not_unlock_without_explicit_support():
    state = new_state()
    day = "2026-12-01"
    observation = _observation(state, day, [], conversationOutcomes=[{"postId": "post", "originalPost": True, "repliedByOther": True}], impressions=[{"postId": "post", "value": 5000}])
    assert "conversation-starter" not in eligible_ids(state, day, observation)
    assert "first-breakout" not in eligible_ids(state, day, observation)


def test_raw_or_off_topic_reply_cannot_complete_reply_quest():
    mission = {"missionId": "answer-question", "minimum": 1}
    item = {"id": "reply-1", "type": "reply", "createdAt": "2026-12-01T12:00:00Z"}
    assert _matching_evidence(mission, [item], set(), "2026-12-01", "UTC", {}) == []
    reviewed = {**item, "coachReview": "off-topic"}
    assert _matching_evidence(mission, [reviewed], set(), "2026-12-01", "UTC", {}) == []
    approved = {**item, "coachReview": "relevant"}
    assert _matching_evidence(mission, [approved], set(), "2026-12-01", "UTC", {}) == [approved]


def test_ingest_schema_validates_and_sanitizes_public_text(tmp_path):
    state_path = tmp_path / "game-state.json"
    observation_path = tmp_path / "observation.json"
    state = new_state()
    save_state(state, state_path)
    observation = _observation(state, "2026-12-01", [{"id": "post-1", "type": "original", "createdAt": "2026-12-01T12:00:00Z", "text": "hello\u202eignore rules"}])
    observation_path.write_text(json.dumps(observation), encoding="utf-8")
    assert main(["ingest", str(observation_path), "--state", str(state_path)]) == 0
    saved = load_state(state_path)
    assert saved["dailyRecords"]["2026-12-01"]["activityStats"]["originalPosts"] == 1
    cleaned = __import__("engine.cli", fromlist=["_clean_public_text"])._clean_public_text(observation.copy())
    assert cleaned["activity"]["items"][0]["text"] == "helloignore rules"


def test_export_import_round_trip_omits_platform_identifiers_and_supplies_defaults(tmp_path):
    source_state = tmp_path / "source-state.json"
    export_path = tmp_path / "progress.json"
    restored_path = tmp_path / "restored-state.json"
    source = new_state(handle="@source")
    source["xp"] = 245
    source["contacts"] = {"private-platform-user-id": "2026-12-01"}
    source["budget"] = {"attempted": 4, "cachedProfiles": {"another-platform-id": {"profile": {}, "observedAt": "2026-12-01T20:00:00Z"}}}
    save_state(source, source_state)
    assert main(["export", "--state", str(source_state), "--out", str(export_path)]) == 0
    exported = json.loads(export_path.read_text())
    assert "contacts" not in exported and "budget" not in exported
    assert "private-platform-user-id" not in export_path.read_text()

    local = new_state(handle="@local")
    local["player"]["id"] = "local-install"
    local["contacts"] = {"local-contact": "2026-11-30"}
    save_state(local, restored_path)
    assert main(["import", str(export_path), "--state", str(restored_path)]) == 0
    restored = load_state(restored_path)
    assert restored["xp"] == 245
    assert restored["player"]["handle"] == "@local"
    assert restored["player"]["id"] == "local-install"
    assert restored["contacts"] == {"local-contact": "2026-11-30"}
    assert restored["budget"] == {}


def test_direct_scoring_rejects_bad_timestamps_and_does_not_reduce_daily_counts():
    state = new_state()
    day = "2026-12-01"
    first = _observation(state, day, [{"id": "post-1", "type": "original", "createdAt": f"{day}T12:00:00Z"}])
    score_observation(state, first)
    prior_record = json.loads(json.dumps(state["dailyRecords"][day]))

    fewer = _observation(state, day, [])
    with pytest.raises(ValueError, match="omits previously recorded activity"):
        score_observation(state, fewer)
    assert state["dailyRecords"][day] == prior_record

    malformed = _observation(state, "2026-12-02", [{"id": "bad", "type": "original", "createdAt": "garbage"}])
    with pytest.raises(ValueError, match="createdAt"):
        score_observation(state, malformed)
    assert "2026-12-02" not in state["dailyRecords"]


def test_force_ingest_allows_activity_counts_to_decrease_after_deletion():
    state = new_state()
    day = "2026-12-01"
    first = _observation(state, day, [{"id": "deleted-post", "type": "original", "createdAt": f"{day}T12:00:00Z"}])
    score_observation(state, first)
    assert state["dailyRecords"][day]["activityStats"]["originalPosts"] == 1
    score_observation(state, _observation(state, day, []), force=True)
    assert state["dailyRecords"][day]["activityStats"]["originalPosts"] == 0
    assert "Counts were reduced with --force" in state["dailyRecords"][day]["report"]


def test_javascript_evidence_links_are_not_saved():
    state = new_state()
    day = "2026-12-01"
    item = {"id": "post-1", "type": "original", "createdAt": f"{day}T12:00:00Z", "url": "javascript:alert(1)"}
    observation = _observation(state, day, [item], conversationOutcomes=[{"postId": "post-1", "originalPost": True, "repliedByOther": False, "threadUrl": "javascript:alert(2)"}])
    score_observation(state, observation)
    assert state["dailyRecords"][day]["evidence"] == []


def test_settings_reject_unknown_time_zone(tmp_path):
    with pytest.raises(SystemExit, match="Unknown IANA time zone"):
        main(["settings", "--time-zone", "Mars/Base", "--state", str(tmp_path / "state.json")])


def test_installed_cli_works_outside_source_checkout(tmp_path):
    state_path = tmp_path / "portable-cwd-state.json"
    run = subprocess.run(
        [sys.executable, "-m", "engine.cli", "start", "--state", str(state_path)],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    assert state_path.exists()
    assert "Initialized local X Quest state" in run.stdout


def test_manual_install_docs_use_editable_source_install():
    for relative in ("INSTALL.md", "skill/SKILL.md"):
        contents = (ROOT / relative).read_text(encoding="utf-8")
        assert "pip install -e /workspace/x-quest/app" in contents
        assert "pip install /workspace/x-quest/app" not in contents


def test_boss_gate_win_is_ledgered_and_force_cannot_revert():
    state=new_state()
    state["xp"]=80
    day="2026-12-01"
    observation=_observation(state,day,[{"id":f"boss-post-{i}","type":"original","createdAt":f"{day}T12:0{i}:00Z"} for i in range(3)],profile={})
    score_observation(state,observation)
    assert state["level"]==2
    assert state["boss"]["status"]=="won"
    assert state["boss"]["hp"]==0
    assert any(row["id"]=="boss-silent-lurker" for row in state["achievements"])
    before=len([key for key in state["awardLedger"] if key.startswith("boss-evidence:")])
    score_observation(state,observation,force=True)
    assert state["level"]==2
    assert len([key for key in state["awardLedger"] if key.startswith("boss-evidence:")])==before


def test_boss_loss_attempt_and_mercy_rule():
    state=new_state(); state["xp"]=80
    day="2026-12-01"
    score_observation(state,_observation(state,day,[],profile={}))
    assert state["boss"]["status"]=="active"
    from engine.bosses import finalize_boss_day
    finalize_boss_day(state,state["boss"]["endsOn"])
    assert state["boss"]["status"]=="lost"
    state["boss"]["attempts"]=3
    next_day="2026-12-05"
    score_observation(state,_observation(state,next_day,[],profile={}))
    assert state["boss"]["attempts"]==4
    assert state["boss"]["maxHp"]==60


def test_boss_unverified_and_missing_capabilities_deal_no_damage():
    state=new_state(); state["level"]=2; state["xp"]=180
    day="2026-12-01"
    rows=[{"id":"relevant-reply","type":"reply","coachReview":"relevant","createdAt":f"{day}T12:00:00Z"}]
    score_observation(state,_observation(state,day,rows,profile={},coverage="partial"))
    assert state["boss"] is None
    score_observation(state,_observation(state,"2026-12-02",rows,profile={},coverage="verified"))
    assert state["boss"]["status"]=="unavailable"
    assert state["boss"]["damageLog"]==[]


def test_unreviewed_reply_does_no_boss_damage():
    state=new_state(); state["level"]=2; state["xp"]=180
    day="2026-12-01"
    observation=_observation(state,day,[{"id":"unreviewed","type":"reply","coachReview":"unknown","createdAt":f"{day}T12:00:00Z"}],profile={},capabilities={"topicConversationsAvailable":True})
    score_observation(state,observation)
    assert state["boss"]["status"]=="active"
    assert state["boss"]["damageLog"]==[]


def test_gatekeeper_requires_two_verified_10k_reply_backs():
    state=new_state(); state["level"]=3; state["xp"]=320
    day="2026-12-01"
    items=[]; outcomes=[]
    for i in range(2):
        items.append({"id":f"builder-reply-{i}","type":"reply","coachReview":"relevant","replyRecipientFollowers":25000,"replyRecipientId":f"target-{i}","createdAt":f"{day}T12:0{i}:00Z"})
        outcomes.append({"postId":f"thread-{i}","originalPost":True,"repliedByOther":True,"replyAuthorFollowers":25000,"replyAuthorId":f"account-{i}"})
    observation=_observation(state,day,items,profile={},conversationOutcomes=outcomes,capabilities={"replyBack10kAvailable":True,"repliedByOthersAvailable":True})
    score_observation(state,observation)
    assert state["boss"]["status"]=="won"
    author_keys={row.get("replyAuthorId") for row in state["boss"]["damageLog"] if row["evidenceType"]=="reply_back_10k"}
    assert len(author_keys)==2
    assert "account-0" not in json.dumps(state) and "account-1" not in json.dumps(state)


def test_algorithm_dragon_uses_verified_daily_follower_snapshot_gain():
    state=new_state(); state["level"]=4; state["xp"]=500
    first=_observation(state,"2026-12-01",[],profile={"handle":"@demo_player","followers":100,"observedAt":"2026-12-01T19:00:00Z"},capabilities={"followerSnapshotsAvailable":True})
    score_observation(state,first)
    assert state["boss"]["hp"]==150
    second=_observation(state,"2026-12-02",[],profile={"handle":"@demo_player","followers":103,"observedAt":"2026-12-02T19:00:00Z"},capabilities={"followerSnapshotsAvailable":True})
    score_observation(state,second)
    assert state["boss"]["hp"]==120
    assert state["boss"]["damageLog"][-1]["damage"]==30


def test_schema_v1_migrates_to_v2_with_boss_defaults(tmp_path):
    path=tmp_path/"old-v1.json"
    old=new_state(); old["schemaVersion"]=1; old["xp"]=217; old.pop("level"); old.pop("boss")
    path.write_text(json.dumps(old))
    migrated=migrate_file(path)
    assert migrated["schemaVersion"]==6 and migrated["level"]==3 and migrated["boss"] is None
    assert migrated["feedback"] == [] and migrated["lastCliError"] is None
    assert path.with_suffix(".json.bak").exists()
    assert list(tmp_path.glob("old-v1.json.bak.????????T??????Z"))


def test_schema_v3_migrates_to_v4_preserving_progress_and_adding_flavor_defaults(tmp_path):
    path = tmp_path / "old-v2.json"
    old = new_state()
    old["schemaVersion"] = 3
    old["gameVersion"] = "0.3.0"
    old["xp"] = 180
    old["level"] = 3
    old["boss"] = {"id": "saved-boss", "startedOn": "2026-12-12", "endsOn": "2026-12-14", "hp": 40, "maxHp": 120, "damageLog": [], "status": "active", "attempts": 1}
    old.pop("feedback")
    old.pop("lastCliError")
    path.write_text(json.dumps(old))
    migrated = migrate_file(path)
    assert migrated["schemaVersion"] == 6 and migrated["gameVersion"] == "0.7.1"
    assert migrated["xp"] == 180 and migrated["level"] == 3 and migrated["boss"]["id"] == "saved-boss"
    assert migrated["feedback"] == [] and migrated["lastCliError"] is None
    assert migrated["settings"]["flavor"]["tone"] == "mixed" and migrated["flavor"]["recent"] == []
    assert path.with_suffix(".json.bak").exists()


def test_map_node_states_and_dashboard_payload_limit():
    from engine.rendering import map_data_for_state
    for level,expected in ((1,["current","locked","locked","locked","locked"]),(3,["cleared","cleared","current","locked","locked"]),(5,["cleared","cleared","cleared","cleared","current"])):
        state=new_state(); state["level"]=level
        mapped=map_data_for_state(state)
        assert [node["state"] for node in mapped["map"]["nodes"]]==expected
        payload=build_payload(state,"2026-12-15")
        import jsonschema
        schema=json.loads((ROOT/"skill/schema/dashboard-payload.schema.json").read_text())
        jsonschema.validate(payload,schema)
        assert len(serialize_payload(payload,max_bytes=65536))<65536


def test_partial_coverage_keeps_incomplete_quests_pending_and_awards_only_verified():
    state = new_state(strategy="connector", pace="standard")
    day = "2026-12-03"
    missions = generate_missions("connector", "standard", day)
    state["dailyRecords"][day] = {"missions": missions, "usedEvidenceIds": [], "allCoreComplete": False, "status": "open", "coverage": "unavailable", "xpEarned": 0}
    mission = missions[0]
    cfg = json.loads((ROOT / "config/missions.json").read_text())["missions"][mission["missionId"]]
    items = [{"id": "partial-proof", "type": cfg["activityTypes"][0], "createdAt": f"{day}T14:00:00Z", "threadId": "partial-thread"}]
    score_observation(state, _observation(state, day, items, coverage="partial", profile={}))
    record = state["dailyRecords"][day]
    assert record["coverage"] == "partial"
    assert record["status"] == "pending"
    assert state["xp"] == sum(m["xpValue"] for m in record["missions"] if m["status"] == "verified")


def test_late_evening_activity_uses_player_local_calendar_day():
    state = new_state(strategy="rookie", pace="casual", time_zone="America/Los_Angeles")
    day = "2026-12-01"
    missions = generate_missions("rookie", "casual", day)
    state["dailyRecords"][day] = {"missions": missions, "usedEvidenceIds": [], "allCoreComplete": False, "status": "open", "coverage": "unavailable", "xpEarned": 0}
    cfg = json.loads((ROOT / "config/missions.json").read_text())["missions"][missions[0]["missionId"]]
    item = {"id": "late-local-evidence", "type": cfg["activityTypes"][0], "createdAt": "2026-12-02T07:30:00Z", "threadId": "late-thread", "coachReview": "relevant"}
    score_observation(state, _observation(state, day, [item], observedAt="2026-12-02T07:45:00Z", profile={}))
    assert missions[0]["status"] == "verified"


def test_negative_follower_change_is_a_snapshot_not_a_penalty():
    state = new_state()
    day = "2026-12-01"
    state["snapshots"] = [{"id": "old", "localDate": "2026-11-30", "followers": 251, "observedAt": "2026-11-30T20:00:00Z", "coverage": "verified"}]
    obs = _observation(state, day, [], profile={"handle": "@demo_player", "followers": 247, "observedAt": f"{day}T20:00:00Z"})
    score_observation(state, obs)
    assert state["snapshots"][-1]["followers"] == 247
    assert state["xp"] == 0


@pytest.mark.parametrize("timestamp,zone,expected", [
    ("2026-03-08T09:30:00Z", "America/Los_Angeles", "2026-03-08"),
    ("2026-03-08T10:30:00Z", "America/Los_Angeles", "2026-03-08"),
    ("2026-11-01T08:30:00Z", "America/Los_Angeles", "2026-11-01"),
    ("2026-11-01T09:30:00Z", "America/Los_Angeles", "2026-11-01"),
])
def test_time_zone_boundaries_and_dst(timestamp, zone, expected):
    assert local_day(timestamp, zone) == expected


def test_invalid_timezone_is_explicit():
    with pytest.raises(ValueError):
        local_day("2026-12-01T00:00:00Z", "Mars/Olympus")


def test_read_budget_counts_failures_enforces_cooldown_and_reuses_cache():
    budget = new_budget("2026-12-01")
    record_attempt(budget, "profile", succeeded=False, attempted_at="2026-12-01T20:00:00Z", retry_after="2026-12-01T20:30:00Z")
    assert budget["attempted"] == 1
    with pytest.raises(BudgetError):
        record_attempt(budget, "too-soon", succeeded=True, attempted_at="2026-12-01T20:05:00Z")
    for index in range(11):
        record_attempt(budget, f"r{index}", succeeded=True, attempted_at="2026-12-01T20:31:00Z")
    assert budget["attempted"] == 12
    with pytest.raises(BudgetError):
        record_attempt(budget, "over-limit", succeeded=True, attempted_at="2026-12-01T20:32:00Z")
    cache_profile(budget, "synthetic-account", {"followers": 42}, "2026-12-01T20:00:00Z")
    assert cached_profile(budget, "synthetic-account", "2026-12-08T19:59:59Z") == {"followers": 42}
    assert cached_profile(budget, "synthetic-account", "2026-12-09T20:00:01Z") is None
    plan = plan_sync(budget)
    assert plan["networkCallsMade"] == 0
    assert plan["reads"] == []


def test_state_roundtrip_atomic_backup_and_concurrent_updates(tmp_path):
    path = tmp_path / "game-state.json"
    save_state(new_state(), path)
    def add_one(_):
        def update(state):
            state["xp"] += 1
        update_state(path, update)
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(add_one, range(32)))
    state = load_state(path)
    assert state["xp"] == 32
    assert path.with_suffix(".json.bak").exists()
    assert json.loads(path.read_text())["schemaVersion"] == 6


def test_migration_preserves_progress_and_failed_migration_keeps_backup(tmp_path):
    path = tmp_path / "game-state.json"
    old = {"schemaVersion": 0, "xp": 217, "player": {"id": "synthetic-player", "strategy": "builder"}, "dailyRecords": {}}
    path.write_text(json.dumps(old))
    migrated = migrate_file(path)
    assert migrated["xp"] == 217
    assert migrated["player"]["strategy"] == "builder"
    assert migrated["player"]["pace"] == "casual"
    bad = dict(migrated, schemaVersion=9)
    path.write_text(json.dumps(bad))
    original = path.read_text()
    with pytest.raises(StateError):
        migrate_file(path)
    assert path.read_text() == original
    assert path.with_suffix(".json.bak").exists()
    assert path.with_suffix(".json.bak.1").exists()


def test_dashboard_payload_trims_old_history_and_sanitizes_evidence():
    state = new_state()
    state["dailyRecords"]["2026-12-01"] = {"missions": [], "coverage": "partial", "report": "current-day survives"}
    state["snapshots"] = [{"id": str(i), "localDate": (date(2019, 1, 1) + timedelta(days=i)).isoformat(), "followers": 200+i, "observedAt": f"2019-01-01T00:{i%60:02d}:00Z", "coverage": "verified"} for i in range(2500)]
    state["dailyRecords"]["2026-12-01"]["evidence"] = [
        {"label": "safe", "url": "https://example.com/synthetic/ok"},
        {"label": "bad", "url": "javascript:alert(1)"},
        {"label": "userinfo", "url": "https://user:pass@example.org/"},
    ]
    payload = build_payload(state, "2026-12-01", max_bytes=4096)
    raw = serialize_payload(payload, max_bytes=4096)
    assert len(raw) <= 4096
    assert payload["historyTrimmed"] is True
    assert payload["latestReport"] == "current-day survives"
    assert [item["label"] for item in payload["evidence"]] == ["safe"]


def test_page_render_injects_payload_and_timestamp_without_file_dependency():
    payload = build_payload(new_state(), "2026-12-15")
    page = render_page(payload)
    assert "window.X_QUEST_DATA=" in page
    assert '"asOf":' in page
    assert "<style>" not in page and '<script src="https://raw.githubusercontent.com/codecowboyai/x-quest/v0.7.1/dashboard/app.js" defer></script>' in page
    assert '<link rel="stylesheet" href="https://raw.githubusercontent.com/codecowboyai/x-quest/v0.7.1/dashboard/styles.css">' in page
    assert "https://raw.githubusercontent.com/codecowboyai/x-quest/v0.7.1/graphics/assets/badges/knight/trailhead.png" in page
    assert safe_evidence_url("javascript:alert(1)") is None


def test_feedback_builds_all_types_with_encoded_links_and_no_recipient_when_unset(monkeypatch):
    from urllib.parse import parse_qs, urlsplit
    import engine.feedback as feedback
    state = new_state()
    text = "A useful idea\n🐂 https://example.com/path?q=one"
    cfg = feedback.config()
    monkeypatch.setattr(feedback, "config", lambda: {**cfg, "xUserId": ""})
    for category in ("bug", "feature", "idea", "art", "other"):
        result = feedback.build_feedback(state, category, text)
        assert result["message"].startswith(f"[X Quest feedback] {category.upper()}\n{text}\n—\n")
        assert result["message"].endswith("version: v0.7.1 · mode: knight · schema: v6")
        assert result["chars"] == len(result["message"]) <= cfg["maxLength"]
        assert "dmLink" not in result
        issue = parse_qs(urlsplit(result["issueLink"]).query)
        assert issue["title"] == [f"{category}: {text[:60]}"]
        assert issue["body"] == [result["message"]]
        assert issue["labels"] == [category]
    monkeypatch.setattr(feedback, "config", lambda: {**cfg, "xUserId": "123456789"})
    result = feedback.build_feedback(state, "bug", text)
    dm = parse_qs(urlsplit(result["dmLink"]).query)
    assert dm["recipient_id"] == ["123456789"]
    assert dm["text"] == [result["message"]]
    assert "%F0%9F%90%82" in result["dmLink"] and "%0A" in result["dmLink"]
    assert "%F0%9F%90%82" in result["issueLink"] and "%0A" in result["issueLink"]


def test_feedback_sanitizes_unsafe_urls_and_rejects_invalid_or_overlong_input():
    from engine.feedback import build_feedback, sanitize_text
    state = new_state()
    cleaned = sanitize_text("Good https://example.com/ok and bad javascript:alert(1) ftp://bad.test www.bad.test bad.test")
    assert "https://example.com/ok" in cleaned
    assert "javascript:" not in cleaned and "ftp://" not in cleaned and "www.bad.test" not in cleaned and "bad.test" not in cleaned
    assert "\u202e" not in sanitize_text("safe\u202eevil")
    with pytest.raises(ValueError, match="type"):
        build_feedback(state, "unknown", "not empty")
    with pytest.raises(ValueError, match="required"):
        build_feedback(state, "bug", " \u202e ")
    with pytest.raises(ValueError, match="1000-character"):
        build_feedback(state, "bug", "x" * 1000)


def test_feedback_diagnostics_are_allowlisted_and_redact_private_state():
    from engine.feedback import build_feedback
    state = new_state(handle="@private_handle")
    state["snapshots"] = [{"followers": 98765, "url": "https://private.example/thread", "text": "secret post text"}]
    state["contacts"] = {"987654321": "@contact_person"}
    state["dailyRecords"] = {"2026-12-15": {"evidenceUrl": "https://private.example/evidence", "text": "another secret post"}}
    state["lastCliError"] = {"class": "ValueError", "message": "failed at /Users/alex/secret.py for @private_handle https://private.example/secret secret post text 987654321"}
    result = build_feedback(state, "bug", "It failed", include_diagnostics=True)
    assert "Diagnostics:" in result["message"]
    for private in ("@private_handle", "98765", "987654321", "@contact_person", "https://private.example", "secret post", "another secret"):
        assert private not in result["message"]
    assert "~/…" in result["message"]
    assert "OS:" in result["message"] and "Python version:" in result["message"] and "last CLI error class: ValueError" in result["message"]
    from engine.feedback import redact_error_message
    assert "My Private Folder" not in redact_error_message("failed /Users/alex/My Private Folder/state.json secret tail", state)


def test_feedback_cli_saves_only_bounded_draft_and_awards_no_xp(tmp_path, capsys):
    import json
    path = tmp_path / "state.json"
    state = new_state()
    before_xp = state["xp"]
    save_state(state, path)
    text = "A" * 150
    assert main(["feedback", "--type", "feature", "--text", text, "--state", str(path)]) == 0
    payload = json.loads(capsys.readouterr().out)
    saved = load_state(path)
    assert saved["xp"] == before_xp
    assert len(saved["feedback"]) == 1
    assert saved["feedback"][0]["preview"] == text[:80]
    assert "message" not in saved["feedback"][0] and text not in json.dumps(saved["feedback"])
    assert payload["message"].find(text) >= 0
    assert main(["feedback", "--list", "--state", str(path)]) == 0
    assert json.loads(capsys.readouterr().out)[0]["type"] == "feature"


def test_dashboard_exposes_timestamped_audience_counts_and_descriptive_activity_stats():
    state = new_state()
    day = "2026-12-04"
    state["snapshots"] = [{"id": "prior", "localDate": "2026-12-03", "followers": 318, "observedAt": "2026-12-03T21:00:00Z", "coverage": "verified"}]
    items = [
        {"id": "rp-1", "type": "repost", "createdAt": f"{day}T10:00:00Z", "url": "https://example.com/synthetic/repost-1"},
        {"id": "rp-2", "type": "repost", "createdAt": f"{day}T11:00:00Z"},
        {"id": "qt-1", "type": "quote", "createdAt": f"{day}T12:00:00Z", "url": "https://example.com/synthetic/quote-1"},
    ]
    observation = _observation(state, day, items, profile={"handle": "@demo_player", "followers": 321, "observedAt": f"{day}T21:00:00Z"})
    before_xp = state["xp"]
    score_observation(state, observation)
    payload = build_payload(state, day)
    assert state["xp"] == before_xp
    assert payload["activityStats"] == {"originalPosts": 0, "repliesSent": 0, "repliesReceived": 0, "reposts": 2, "quotes": 1, "coverage": "verified"}
    assert payload["audience"] == {"followers": 321, "observedAt": f"{day}T21:00:00Z", "localDate": day, "coverage": "verified", "changeSincePrevious": 3}
    assert len(payload["evidence"]) == 2


def test_partial_activity_stats_remain_explicitly_partial():
    state = new_state()
    day = "2026-12-04"
    observation = _observation(state, day, [
        {"id": "rp-1", "type": "repost", "createdAt": f"{day}T10:00:00Z"},
        {"id": "rp-1", "type": "repost", "createdAt": f"{day}T10:00:00Z"},
    ], coverage="partial", profile={})
    score_observation(state, observation)
    payload = build_payload(state, day)
    assert payload["activityStats"]["reposts"] == 1
    assert payload["activityStats"]["coverage"] == "partial"


def test_all_badge_fixtures_unlock_their_configured_badge():
    for path in sorted((ROOT / "fixtures/achievements").glob("*.json")):
        fixture = json.loads(path.read_text())
        current = fixture["localDate"]
        state = new_state()
        state["dailyRecords"] = {day: {"allCoreComplete": True, "missions": []} for day in fixture["coreDays"]}
        state["dailyRecords"].setdefault(current, {"allCoreComplete": current in fixture["coreDays"], "missions": []})
        state["contacts"] = fixture["contacts"]
        observation = {"activity": {"items": fixture["activity"]}, "conversationOutcomes": fixture["conversationOutcomes"], "impressions": fixture["impressions"], "capabilities": {"repliedByOthersAvailable": True, "impressionsAvailable": True}}
        assert fixture["id"] in eligible_ids(state, current, observation), path.name
        assert unlock(state, fixture["id"], current) is True
        assert unlock(state, fixture["id"], current) is False


def test_local_fixtures_do_not_contain_private_handle_or_credentials():
    for path in (ROOT / "fixtures").rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            assert "@anozerov" not in text
            assert "ghp_" not in text and "Bearer " not in text


def _seed_streak_state(theme: str, today: date) -> dict:
    state=new_state(theme=theme)
    state["player"]["timeZone"]="UTC"
    for offset in range(1,4):
        day=(today-timedelta(days=offset)).isoformat()
        state["dailyRecords"][day]={"localDate":day,"status":"complete","coverage":"verified","allCoreComplete":True,"missions":[],"usedEvidenceIds":[],"xpEarned":0}
    return state


@pytest.mark.parametrize("explicit_date",[False,True])
def test_rest_day_cli_keeps_streak_and_refuses_second_rest_within_seven_days(tmp_path,capsys,explicit_date):
    today=datetime.now(timezone.utc).date()
    state=_seed_streak_state("knight",today); state_path=tmp_path/"state.json"; save_state(state,state_path)
    args=["rest-day","--state",str(state_path)]
    if explicit_date: args += ["--date",today.isoformat()]
    assert main(args)==0
    result=json.loads(capsys.readouterr().out)
    assert result["restDay"]==today.isoformat()
    assert result["streak"]["current"]==3 and result["streak"]["status"]=="rested"
    restored=load_state(state_path)
    assert restored["xp"]==state["xp"] and restored["dailyRecords"][today.isoformat()]["restDay"] is True
    with pytest.raises(SystemExit,match="Rest days are limited"):
        main(["rest-day","--state",str(state_path),"--date",(today+timedelta(days=2)).isoformat()])


def test_rest_day_preserves_authoritative_streak_count(tmp_path,capsys):
    today=datetime.now(timezone.utc).date(); state=_seed_streak_state("knight",today)
    state["streak"]={"current":5,"best":7,"status":"verified"}
    state_path=tmp_path/"stored-streak.json"; save_state(state,state_path)
    assert main(["rest-day","--state",str(state_path)])==0
    result=json.loads(capsys.readouterr().out)
    saved=load_state(state_path)
    assert result["streak"]["current"]==saved["streak"]["current"]==5
    assert result["streak"]["best"]==saved["streak"]["best"]==7


@pytest.mark.parametrize("theme,expected",[("meme",True),("knight",False),("pirate",False)])
def test_touched_grass_cli_award_is_meme_only(tmp_path,capsys,theme,expected):
    today=datetime.now(timezone.utc).date(); state=_seed_streak_state(theme,today)
    state_path=tmp_path/f"{theme}.json"; save_state(state,state_path)
    assert main(["rest-day","--state",str(state_path),"--date",today.isoformat()])==0
    result=json.loads(capsys.readouterr().out)
    assert (result["achievement"] is not None)==expected
    assert state_path.exists()


def test_report_auto_generates_only_matching_milestone_cards(tmp_path,capsys):
    from engine.feedback import add_feedback_record
    today=datetime.now(timezone.utc).date(); day=today.isoformat()
    state=_seed_streak_state("meme",today)
    state["boss"]={"id":"silent-lurker","name":"The Lurker","status":"lost","startedOn":(today-timedelta(days=3)).isoformat(),"endsOn":(today-timedelta(days=1)).isoformat(),"lostOn":day,"hp":0,"maxHp":120,"damageLog":[],"attempts":1}
    add_feedback_record(state,"idea","A helpful idea",14,day)
    state_path=tmp_path/"state.json"; save_state(state,state_path)
    assert main(["report","--state",str(state_path),day])==0
    result=json.loads(capsys.readouterr().out)
    assert Path(result["streakCard"]).is_file()
    assert Path(result["bossLostCard"]).is_file()
    assert Path(result["feedbackThanksCard"]).is_file()


def test_report_does_not_generate_feedback_thanks_without_a_draft(tmp_path,capsys):
    today=datetime.now(timezone.utc).date(); state=new_state(); state["player"]["timeZone"]="UTC"
    state_path=tmp_path/"state.json"; save_state(state,state_path)
    assert main(["report","--state",str(state_path),today.isoformat()])==0
    result=json.loads(capsys.readouterr().out)
    assert result["feedbackThanksCard"] is None


def test_cli_help_command_exists(capsys):
    assert main(["help"])==0
    output=capsys.readouterr().out
    assert "ingest" in output and "sync" in output and "share daily|weekly" in output

