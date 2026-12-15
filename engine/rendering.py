"""Pure local view models shared by map cards and dashboard payloads."""
from __future__ import annotations

import json
from pathlib import Path

from .bosses import boss_status

ROOT=Path(__file__).resolve().parents[1]


def map_data_for_state(state: dict) -> dict:
    manifest=json.loads((ROOT/"graphics/assets/manifest.json").read_text(encoding="utf-8"))
    level=int(state.get("level",1))
    boss=state.get("boss") or {}
    active=boss.get("status")=="active"
    nodes=[]
    for node in manifest["map"]["nodes"]:
        nlevel=node["level"]
        status="cleared" if nlevel<level else "current" if nlevel==level else "boss-active" if active and nlevel==level+1 else "locked"
        nodes.append({**node,"state":status})
    snapshots=[r for r in state.get("snapshots",[]) if isinstance(r.get("followers"),int)]
    latest=max(snapshots,key=lambda r:(r.get("localDate",""),r.get("observedAt",""))) if snapshots else None
    return {"level":level,"boss":boss_status(state),"map":{"nodes":nodes,"path":manifest["map"]["path"],"currentPosition":next((n for n in nodes if n["level"]==level),nodes[0]),"bossHp":boss.get("hp") if active else None},"followers":latest.get("followers") if latest else None,"followerGoal":state.get("player",{}).get("followerTarget")}
