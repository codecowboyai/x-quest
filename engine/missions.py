"""Deterministic strategy/pace-aware quest assignment."""

from __future__ import annotations

from datetime import date
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read_config(name: str) -> dict:
    return json.loads((ROOT / "config" / name).read_text(encoding="utf-8"))


def generate_missions(
    strategy: str,
    pace: str,
    local_day: str,
    *,
    player_id: str = "demo-player",
    previous_ids: list[str] | None = None,
) -> list[dict]:
    strategies = _read_config("strategies.json")
    paces = _read_config("paces.json")
    mission_config = _read_config("missions.json")
    catalog = mission_config["missions"]
    if strategy not in strategies or pace not in paces:
        raise ValueError("Unknown strategy or pace.")
    previous_ids = set(previous_ids or [])
    preferred = strategies[strategy]["preferredMissions"]
    ordinal = date.fromisoformat(local_day).toordinal()
    core_count = paces[pace]["core"]
    optional_count = paces[pace]["optional"]

    def order(items: list[str]) -> list[str]:
        unique = list(dict.fromkeys(items))
        if not unique:
            return []
        offset = ordinal % len(unique)
        return unique[offset:] + unique[:offset]

    core_pool = [mid for mid in preferred if catalog[mid]["core"]]
    core_pool += [mid for mid, row in catalog.items() if row["core"] and mid not in core_pool]
    core_pool = order(core_pool)
    fresh_core = [mid for mid in core_pool if mid not in previous_ids]
    core_pool = (fresh_core + [mid for mid in core_pool if mid in previous_ids])[:core_count]
    optional_pool = [mid for mid in preferred if not catalog[mid]["core"]]
    optional_pool += [mid for mid, row in catalog.items() if not row["core"] and mid not in optional_pool]
    optional_pool = order(optional_pool)
    avoid = set(core_pool) | previous_ids
    fresh_optional = [mid for mid in optional_pool if mid not in avoid]
    optional_pool = (fresh_optional + [mid for mid in optional_pool if mid not in set(core_pool) and mid in previous_ids])[:optional_count]

    missions = []
    for kind, selected in (("core", core_pool), ("optional", optional_pool)):
        for slot, mission_id in enumerate(selected, start=1):
            config = catalog[mission_id]
            stable = hashlib.sha256(f"{player_id}|{local_day}|{kind}|{slot}|{mission_id}".encode()).hexdigest()[:20]
            missions.append({
                "id": f"q-{local_day}-{stable}",
                "missionId": mission_id,
                "family": config["family"],
                "title": config["title"],
                "brief": config["brief"],
                "whyItFits": config.get("whyItFits", "A useful contribution helps you build real conversations."),
                "winCondition": config.get("winCondition", "The relevant public activity appears in a verified sync."),
                "effort": paces[pace]["minutes"],
                "kind": kind,
                "xpValue": int(mission_config["xp"][kind]),
                "minimum": config["minimum"],
                "status": "awaiting",
                "evidenceIds": [],
            })
    return missions


def generate_starter_mission(strategy: str, pace: str, local_day: str, *, player_id: str) -> dict:
    """Create one same-day, one-reply onboarding quest for a fast first win."""
    mission = _read_config("missions.json")["missions"]["answer-question"]
    stable = hashlib.sha256(f"{player_id}|{local_day}|starter|answer-question".encode()).hexdigest()[:20]
    return {
        "id": f"q-{local_day}-starter-{stable}",
        "missionId": "answer-question",
        "family": mission["family"],
        "title": "Answer one real question",
        "brief": "Find one question in your topics and answer with something you learned firsthand.",
        "whyItFits": mission["whyItFits"],
        "winCondition": "One relevant public reply appears in the next verified sync.",
        "effort": "5 minutes",
        "kind": "core",
        "xpValue": int(_read_config("missions.json")["xp"]["core"]),
        "minimum": 1,
        "status": "awaiting",
        "evidenceIds": [],
    }
