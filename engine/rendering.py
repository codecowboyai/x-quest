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
    snapshots=[r for r in state.get("snapshots",[]) if isinstance(r.get("followers"),int)]
    latest=max(snapshots,key=lambda r:(r.get("localDate",""),r.get("observedAt",""))) if snapshots else None
    milestones=state.get("levels") or []
    if not milestones:
        nodes=[]
        for node in manifest["map"]["nodes"]:
            nlevel=node["level"]
            status="cleared" if nlevel<level else "current" if nlevel==level else "boss-active" if active and nlevel==level+1 else "locked"
            nodes.append({**node,"state":status})
        snapshots=[r for r in state.get("snapshots",[]) if isinstance(r.get("followers"),int)]
        latest=max(snapshots,key=lambda r:(r.get("localDate",""),r.get("observedAt",""))) if snapshots else None
        return {"level":level,"boss":boss_status(state),"map":{"nodes":nodes,"path":manifest["map"]["path"],"currentPosition":next((n for n in nodes if n["level"]==level),nodes[0]),"bossHp":boss.get("hp") if active else None},"followers":latest.get("followers") if latest else None,"followerGoal":state.get("player",{}).get("followerTarget")}
    followers=latest.get("followers") if latest else None
    nodes=[]; count=len(milestones)
    for i,value in enumerate(milestones,1):
        y=220+(i-1)*(950/max(1,count-1)); x=270 if i%2 else 810
        is_current=isinstance(followers,int) and followers<int(value) and (i==1 or followers>=int(milestones[i-2]))
        status="cleared" if isinstance(followers,int) and followers>=int(value) else "current" if is_current else "locked"
        if active and i==next((j for j,v in enumerate(milestones,1) if isinstance(followers,int) and followers<int(v)),count+1): status="boss-active"
        nodes.append({"level":i,"label":str(value),"x":x,"y":int(y),"state":status,"milestone":int(value)})
    path=[[node["x"],node["y"]] for node in nodes]
    current=next((n for n in nodes if n["state"] in {"current","boss-active"}),nodes[-1])
    return {"level":level,"boss":boss_status(state),"map":{"nodes":nodes,"path":path,"currentPosition":current,"bossHp":boss.get("hp") if active else None},"followers":followers,"followerGoal":state.get("player",{}).get("finalGoal") or state.get("player",{}).get("followerTarget")}
