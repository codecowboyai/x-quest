from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from engine.cli import run_demo


def test_offline_demo_runs_retry_badges_cards_and_dashboard(tmp_path):
    out = tmp_path / "demo"
    state = run_demo(out)
    summary = json.loads((out / "demo-summary.json").read_text())
    retry = json.loads((out / "rate-limit-example.json").read_text())
    assert summary["daysSimulated"] == 5
    assert summary["successfulRetry"] is True
    assert summary["xp"] > 0
    assert "trailhead" in summary["badges"]
    assert summary["dashboardPayloadBytes"] < 60000
    assert retry["initialCoverage"] == "unavailable"
    assert retry["reconciledCoverage"] == "verified"
    assert retry["awardsDuplicated"] is False
    assert state["supportMessageShown"] is True
    assert (out / "first-completion-support.txt").exists()
    assert (out / "graphics/assets/badges/trailhead.png").is_file()
    assert len(list((out / "cards").glob("*.png"))) == 12
    assert (out / "cards/knight-post.png").is_file()
    with Image.open(out / "cards/knight-quest.png") as image:
        assert image.size == (1080, 1350)
    dashboard = json.loads((out / "dashboard/dashboard-payload.json").read_text())
    assert dashboard["player"]["handle"] == "@demo_player"

