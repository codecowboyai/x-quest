from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta
import json
from pathlib import Path
from string import Formatter
from zoneinfo import ZoneInfo

import jsonschema
import pytest

from engine.cli import main
from engine.dashboard import build_payload
from engine.flavor import EVENTS, default_settings, load_pool, pick_line, preview_lines
from engine.state import load_state, new_state, save_state
from graphics.render_card import render_boss_encounter, render_boss_progress, render_boss_victory, render_quest, render_report

ROOT = Path(__file__).resolve().parents[1]


def _configured(**updates):
    state = new_state(handle="@flavor_test", theme="knight")
    state["player"]["timeZone"] = "America/Chicago"
    state["settings"]["flavor"].update({"tone": "fun", "frequency": "every_event", **updates})
    return state


def test_message_pool_schema_counts_tones_and_modes():
    pool = load_pool()
    schema = json.loads((ROOT / "skill/schema/messages.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(pool)
    counts = Counter((row["event"], row["tone"]) for row in pool["lines"])
    for event in EVENTS:
        for tone in ("fun", "motivational"):
            assert counts[event, tone] >= 4
        for mode in ("knight", "pirate"):
            for tone in ("fun", "motivational"):
                assert any(row["event"] == event and row["mode"] == mode and row["tone"] == tone for row in pool["lines"])
    assert len({row["id"] for row in pool["lines"]}) == len(pool["lines"])
    assert max(len(row["text"]) for row in pool["lines"]) <= 180
    placeholders = {name for row in pool["lines"] for _, name, _, _ in Formatter().parse(row["text"]) if name}
    assert placeholders >= {"handle", "title", "missions", "level", "nextLevel", "streak", "bossName", "bossHpPct", "followers", "milestone"}


def test_pick_line_is_deterministic_and_respects_tone_frequency_and_disabled_events():
    day = "2026-12-10T12:00:00-06:00"
    first, second = _configured(), _configured()
    first["automation"]["pendingAlerts"] = [{"id": "existing"}]
    assert pick_line("morning_missions", first, day) == pick_line("morning_missions", second, day)
    assert first["flavor"] == second["flavor"]
    assert first["automation"]["pendingAlerts"] == [{"id": "existing"}]

    off = _configured(tone="off")
    assert pick_line("morning_missions", off, day) is None
    disabled = _configured(events=["boss_won"])
    assert pick_line("morning_missions", disabled, day) is None
    daily = _configured(frequency="daily")
    assert pick_line("morning_missions", daily, day)
    assert pick_line("boss_won", daily, day) is None
    every = _configured(frequency="every_event")
    assert pick_line("morning_missions", every, day)
    assert pick_line("boss_won", every, day)
    milestones = _configured(frequency="milestones_only")
    assert pick_line("morning_missions", milestones, day) is None
    assert pick_line("boss_won", milestones, day)


def test_mixed_preview_includes_both_tones_and_does_not_consume_state():
    from engine.flavor import preview_lines
    state = new_state(theme="pirate")
    before = json.dumps(state["flavor"], sort_keys=True)
    samples = preview_lines(state, "2026-12-10", "morning_missions", 3)
    assert len(samples) == 3
    assert {row["tone"] for row in samples} == {"fun", "motivational"}
    assert all("None" not in row["text"] for row in samples)
    assert json.dumps(state["flavor"], sort_keys=True) == before


def test_quiet_hours_cross_midnight_and_dst_and_easter_eggs_bypass_daily_cap():
    state = _configured(quietHours="22:00-06:00")
    for stamp in (
        datetime(2026, 3, 8, 1, 30, tzinfo=ZoneInfo("America/Chicago")),
        datetime(2026, 11, 1, 1, 30, tzinfo=ZoneInfo("America/Chicago"), fold=1),
    ):
        assert pick_line("morning_missions", state, stamp) is None
    assert pick_line("morning_missions", state, datetime(2026, 11, 1, 12, 0, tzinfo=ZoneInfo("America/Chicago")))

    egg = _configured(frequency="daily", events=["goal_reached"])
    egg["flavor"]["dailyCounts"]["2026-12-10"] = 1
    egg["dailyRecords"]["2026-12-10"] = {"goalReached": "conversations"}
    assert pick_line("goal_reached", egg, "2026-12-10T12:00:00Z")
    no_egg = _configured(easterEggs=False, events=["streak_7"])
    no_egg["streak"]["current"] = 7
    assert pick_line("streak_7", no_egg, "2026-12-10T12:00:00Z") is None


def test_recent_lines_do_not_repeat_for_fourteen_days_and_recent_is_bounded():
    state = _configured()
    first = pick_line("morning_missions", state, "2026-12-01T12:00:00Z")
    second = pick_line("morning_missions", state, "2026-12-02T12:00:00Z")
    assert first and second and first != second
    state["flavor"]["recent"] = [
        {"id": row["id"], "event": "morning_missions", "date": "2026-12-01"}
        for row in load_pool()["lines"] if row["event"] == "morning_missions" and row["tone"] == "fun" and row["mode"] in {"*", "knight"}
    ]
    assert pick_line("morning_missions", state, "2026-12-02T12:00:00Z") is None

    bounded = _configured()
    for offset in range(55):
        pick_line("morning_missions", bounded, (date(2026, 1, 1) + timedelta(days=offset)).isoformat())
    assert len(bounded["flavor"]["recent"]) <= 50


def test_missing_placeholders_skip_lines_and_never_render_none(monkeypatch):
    import engine.flavor as flavor
    monkeypatch.setattr(flavor, "load_pool", lambda: {"events": list(EVENTS), "lines": [
        {"id": "needs-boss", "event": "quiet_day", "mode": "*", "tone": "fun", "text": "Boss says {bossName}."},
        {"id": "safe", "event": "quiet_day", "mode": "*", "tone": "fun", "text": "A calm day, no boss required."},
    ]})
    state = _configured()
    assert pick_line("quiet_day", state, "2026-12-10T12:00:00Z") == "A calm day, no boss required."
    state["boss"] = {"id": "silent-lurker", "hp": None, "maxHp": None}
    state["flavor"]["recent"] = []
    result = pick_line("quiet_day", state, "2026-12-11T12:00:00Z")
    assert result and "None" not in result


def test_start_settings_preview_cli_and_flavor_preview_are_local(tmp_path, capsys):
    path = tmp_path / "state.json"
    assert main(["start", "--tone", "motivational", "--flavor-frequency", "daily", "--flavor-events", "all", "--quiet-hours", "none", "--easter-eggs", "off", "--state", str(path)]) == 0
    output = capsys.readouterr().out
    state = load_state(path)
    selected = state["settings"]["flavor"]
    assert selected == {"tone": "motivational", "frequency": "daily", "events": ["all"], "quietHours": None, "easterEggs": False}
    assert len(json.loads(output.split("\n", 1)[1])["preview"]) == 3

    assert main(["settings", "--tone", "fun", "--flavor-events", "morning_missions", "--state", str(path)]) == 0
    assert load_state(path)["settings"]["flavor"]["events"] == ["morning_missions"]
    capsys.readouterr()
    assert main(["settings", "--quiet-hours", "22:00-08:00", "--state", str(path)]) == 0
    assert load_state(path)["settings"]["flavor"]["quietHours"] == "22:00-08:00"
    capsys.readouterr()
    assert main(["settings", "--quiet-hours", "none", "--state", str(path)]) == 0
    assert load_state(path)["settings"]["flavor"]["quietHours"] is None
    capsys.readouterr()
    before = path.read_text(encoding="utf-8")
    assert main(["flavor", "--preview", "--event", "morning_missions", "--state", str(path)]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert len(preview["preview"]) == 3
    assert path.read_text(encoding="utf-8") == before


def test_start_asks_five_flavor_questions_one_at_a_time(tmp_path, monkeypatch, capsys):
    import io
    import sys

    class TTYInput(io.StringIO):
        def isatty(self):
            return True

    answers = TTYInput("fun\ndaily\nall\n22:00-08:00\noff\n")
    monkeypatch.setattr(sys, "stdin", answers)
    path = tmp_path / "interactive-state.json"
    assert main(["start", "--state", str(path)]) == 0
    output = capsys.readouterr().out
    for prompt in ("Flavor style", "How often", "Which events", "quiet hours", "easter-egg milestones"):
        assert prompt.lower() in output.lower()
    flavor = load_state(path)["settings"]["flavor"]
    assert flavor == {"tone": "fun", "frequency": "daily", "events": ["all"], "quietHours": "22:00-08:00", "easterEggs": False}
    assert load_state(path)["player"]["theme"] == "knight"
    assert len(json.loads(output.split("\n",1)[1])["modePreviewCards"]) == 3


def test_cli_missions_decorates_real_event_once_and_dashboard_receives_flavor(tmp_path, capsys):
    path = tmp_path / "state.json"
    state = _configured(events=["morning_missions"])
    save_state(state, path)
    assert main(["missions", "--date", "2026-12-10", "--state", str(path)]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["flavor"] and first["missions"]
    assert main(["missions", "--date", "2026-12-10", "--state", str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["flavor"] is None
    payload = build_payload(load_state(path), "2026-12-10", flavor=first["flavor"])
    assert payload["flavor"] == first["flavor"]
    jsonschema.validate(payload, json.loads((ROOT / "skill/schema/dashboard-payload.schema.json").read_text()))


def test_cli_migration_fills_flavor_defaults_and_preserves_existing_preferences(tmp_path, capsys):
    path = tmp_path / "legacy.json"
    state = new_state()
    state["schemaVersion"] = 3
    state["gameVersion"] = "0.3.0"
    state.pop("settings")
    state.pop("flavor")
    path.write_text(json.dumps(state), encoding="utf-8")
    assert main(["migrate", "--state", str(path)]) == 0
    capsys.readouterr()
    migrated = load_state(path)
    assert migrated["schemaVersion"] == 5
    assert migrated["settings"]["flavor"] == default_settings()
    assert migrated["flavor"] == {"recent": [], "dailyCounts": {}}
    assert path.with_suffix(".json.bak").exists()


def test_flavor_card_slots_render_long_lines(tmp_path):
    long_line = "A useful next step is ready; choose the pace that works for you and let verified progress tell the story. " * 2
    data = {"player": {"theme": "knight"}, "quests": [], "flavor": long_line[:180]}
    quest = tmp_path / "quest.png"
    report = tmp_path / "report.png"
    boss = tmp_path / "boss.png"
    progress = tmp_path / "progress.png"
    victory = tmp_path / "victory.png"
    render_quest(data, quest)
    render_report({"player": {"theme": "pirate"}, "flavor": long_line[:180]}, report)
    boss_data = {"player": {"theme": "knight"}, "boss": {"id": "silent-lurker", "name": "Silent Lurker", "hp": 70, "maxHp": 120, "attempts": 1}, "flavor": long_line[:180]}
    render_boss_encounter(boss_data, boss)
    render_boss_progress(boss_data, progress)
    render_boss_victory({**boss_data, "boss": {**boss_data["boss"], "levelUnlocked": 2, "wonOn": "2026-12-10", "daysTaken": 2}}, victory)
    assert all(path.is_file() and path.stat().st_size > 1000 for path in (quest, report, boss, progress, victory))
