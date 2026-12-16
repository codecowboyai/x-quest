"""Deterministic, ledger-backed level-gate boss battles."""
from __future__ import annotations

from datetime import date, timedelta
from hashlib import sha256
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def boss_config() -> dict:
    return json.loads((ROOT / "config/bosses.json").read_text(encoding="utf-8"))


def _threshold(level: int) -> int:
    thresholds = json.loads((ROOT / "config/levels.json").read_text(encoding="utf-8"))["thresholds"]
    if level <= len(thresholds):
        return int(thresholds[level - 1])
    return int(thresholds[-1]) + (level - len(thresholds)) * 200


def _definition(level: int, mode: str) -> dict | None:
    rows = [row for row in boss_config()["bosses"] if row["level"] == level]
    found=next((row for row in rows if row["mode"] in {"*", mode}), None)
    if found: return dict(found)
    all_rows=boss_config()["bosses"]
    if all_rows and level>max(int(row["level"]) for row in all_rows):
        template=next((row for row in all_rows if row["mode"] in {"*",mode}),all_rows[0])
        result=dict(template); result["id"]=f"{template['id']}-l{level}"; result["name"]=f"{template['name']} · Gate {level}"; result["level"]=level
        return result
    return None


def _scale_definition(state:dict, definition:dict)->dict:
    cfg=boss_config().get("scaling",{}); levels=state.get("levels",[]); player=state.get("player",{})
    ordinal=max(0,int(definition.get("level",2))-2)
    if ordinal<len(levels):
        previous=int(player.get("baselineFollowers") or (levels[ordinal-1] if ordinal else 10)); target=int(levels[ordinal])
        factor=math.log(max(1.000001,target/max(1,previous)))/math.log(float(cfg.get("referenceRatio",3)))
    else: factor=1.0
    factor=max(float(cfg.get("minMultiplier",.75)),min(float(cfg.get("maxMultiplier",1.5)),factor))
    result=dict(definition); result["hp"]=max(1,round(int(definition["hp"])*factor)); result["scaleMultiplier"]=round(factor,3)
    condition=dict(definition.get("winCondition",{}))
    if "minimum" in condition: condition["minimum"]=max(1,round(int(condition["minimum"])*factor))
    result["winCondition"]=condition
    return result


def _begin(state: dict, definition: dict, day: str, capabilities: dict, attempts: int) -> dict:
    definition=_scale_definition(state,definition)
    required = definition.get("requiresCapabilities", [])
    missing = [name for name in required if capabilities.get(name) is not True]
    hp = int(definition["hp"] * (0.8 if attempts > 3 else 1))
    boss = {
        "id": definition["id"], "startedOn": day,
        "endsOn": (date.fromisoformat(day) + timedelta(days=int(boss_config()["durationDays"]) - 1)).isoformat(),
        "hp": hp, "maxHp": hp, "damageLog": [], "status": "unavailable" if missing else "active",
        "attempts": attempts,
        "level": int(definition["level"]),
        "definition": definition,
    }
    if missing:
        boss["unavailableCapabilities"] = missing
    state["boss"] = boss
    return boss


def _ensure_boss(state: dict, day: str, capabilities: dict) -> dict | None:
    level = int(state.get("level", 1))
    wanted = level + 1
    if int(state.get("xp", 0)) < _threshold(wanted):
        return state.get("boss")
    old = state.get("boss") or {}
    if old.get("status") == "active":
        return old
    definition = _definition(wanted, state.get("player", {}).get("theme", "knight"))
    if not definition:
        from .scoring import level_for_xp
        state["level"] = max(level, level_for_xp(int(state.get("xp",0)))[0])
        return old or None
    if old.get("status") == "unavailable" and old.get("id") == definition["id"]:
        if all(capabilities.get(name) is True for name in definition.get("requiresCapabilities", [])):
            return _begin(state, definition, day, capabilities, int(old.get("attempts", 1)))
        return old
    attempts = int(old.get("attempts", 0)) + 1 if old.get("id") == definition["id"] and old.get("status") == "lost" else 1
    return _begin(state, definition, day, capabilities, attempts)


def _condition_met(boss: dict, definition: dict) -> bool:
    condition = definition.get("winCondition", {})
    matching = [row for row in boss["damageLog"] if row.get("evidenceType") == condition.get("evidenceType")]
    kind = condition.get("type")
    if kind == "count":
        return len(matching) >= int(condition["minimum"])
    if kind == "distinct":
        return len({row.get(condition.get("field")) for row in matching if row.get(condition.get("field"))}) >= int(condition["minimum"])
    if kind == "damage":
        return bool(matching)
    return True


def _record_damage(state: dict, boss: dict, definition: dict, evidence_id: str, evidence_type: str, day: str, distinct: dict | None = None, raw_amount: int | None = None) -> int:
    ledger = state.setdefault("awardLedger", {})
    evidence_key=sha256(str(evidence_id).encode("utf-8")).hexdigest()[:24]
    event = f"boss-evidence:{evidence_key}"
    if event in ledger or evidence_type not in definition.get("damage", {}):
        return 0
    cfg = boss_config()
    today_damage = sum(int(row["damage"]) for row in boss["damageLog"] if row.get("localDate") == day and row.get("evidenceType") == evidence_type)
    amount = min(int(raw_amount if raw_amount is not None else definition["damage"][evidence_type]), int(cfg["dailyDamageCaps"].get(evidence_type, 0)) - today_damage, int(boss["hp"]))
    if amount >= boss["hp"] and not _condition_met(boss, definition):
        amount = max(0, int(boss["hp"]) - 1)
    if amount < 0:
        return 0
    ledger[event] = {"kind": "boss-damage", "bossId": boss["id"], "evidenceType": evidence_type, "localDay": day, "damage": amount}
    boss["hp"] -= amount
    row = {"evidenceKey": evidence_key, "evidenceType": evidence_type, "localDate": day, "damage": amount}
    row.update(distinct or {})
    boss["damageLog"].append(row)
    if boss["hp"] <= 1 and _condition_met(boss, definition) and day <= boss["endsOn"]:
        boss["hp"] = 0
        boss["status"] = "won"
        boss["wonOn"] = day
        boss["daysTaken"] = (date.fromisoformat(day)-date.fromisoformat(boss["startedOn"])).days+1
        boss["levelUnlocked"] = int(definition["level"])
        gate = int(definition["level"])
        state["level"] = gate
        event = f"boss-win:{boss['id']}"
        if event not in ledger:
            ledger[event] = {"kind": "boss-win", "bossId": boss["id"], "localDay": day, "level": gate}
            award_boss_badge(state, definition, day)
    return amount


def award_boss_badge(state: dict, definition: dict, day: str) -> None:
    event = f"badge:boss-{definition['id']}"
    ledger = state.setdefault("awardLedger", {})
    if event in ledger:
        return
    row = {"id": f"boss-{definition['id']}", "name": f"{definition['name']} Vanquisher", "rarity": "legendary", "description": f"Defeated {definition['name']} and unlocked level {definition['level']}.", "earnedAt": day}
    state.setdefault("achievements", []).append(row)
    ledger[event] = {"kind": "badge", "localDay": day, "achievementId": row["id"]}


def apply_boss_evidence(state: dict, observation: dict) -> None:
    if observation.get("coverage") != "verified":
        return
    day = observation["localDate"]
    boss = _ensure_boss(state, day, observation.get("capabilities", {}))
    if not boss or boss.get("status") == "unavailable":
        return
    if boss.get("status") != "active":
        return
    definition = boss.get("definition") or next((row for row in boss_config()["bosses"] if row["id"] == boss["id"]), None)
    if not definition:
        return
    for item in observation.get("activity", {}).get("items", []):
        if item.get("type") == "original":
            _record_damage(state, boss, definition, str(item["id"]), "original_post", day)
        elif item.get("type") == "reply" and item.get("coachReview") == "relevant":
            followers = item.get("replyRecipientFollowers")
            kind = "relevant_reply_10k" if isinstance(followers, int) and followers >= int(state.get("player", {}).get("largeAccountThreshold", 10000)) else "relevant_reply"
            author = item.get("replyRecipientId")
            _record_damage(state, boss, definition, str(item["id"]), kind, day, {"replyAuthorId": str(author)} if author else None)
    capabilities = observation.get("capabilities", {})
    for outcome in observation.get("conversationOutcomes", []):
        if not outcome.get("repliedByOther"):
            continue
        post_id = str(outcome.get("postId", ""))
        topic = outcome.get("topic")
        if post_id and topic and capabilities.get("topicConversationsAvailable") is True:
            _record_damage(state, boss, definition, f"conversation:{post_id}", "conversation", day, {"topic": topic})
        if post_id and capabilities.get("repliedByOthersAvailable") is True:
            _record_damage(state, boss, definition, f"reply-back:{post_id}", "reply_back", day)
        followers = outcome.get("replyAuthorFollowers")
        author_id = outcome.get("replyAuthorId")
        if post_id and author_id and isinstance(followers, int) and followers >= int(state.get("player", {}).get("largeAccountThreshold", 10000)) and capabilities.get("replyBack10kAvailable") is True:
            actor_key=sha256(str(author_id).encode("utf-8")).hexdigest()[:20]
            _record_damage(state, boss, definition, f"reply-back-10k:{post_id}:{actor_key}", "reply_back_10k", day, {"replyAuthorId": actor_key})
    if capabilities.get("followerSnapshotsAvailable") is True and "follower_gain" in definition.get("damage", {}):
        by_day = {}
        for row in state.get("snapshots", []):
            if row.get("coverage") == "verified" and isinstance(row.get("followers"), int) and row.get("localDate") <= day:
                if row.get("localDate") not in by_day or row.get("observedAt", "") > by_day[row["localDate"]].get("observedAt", ""):
                    by_day[row["localDate"]] = row
        snapshots = [by_day[key] for key in sorted(by_day)]
        if len(snapshots) >= 2:
            delta = max(0, snapshots[-1]["followers"] - snapshots[-2]["followers"])
            if delta:
                evidence_id = f"follower-gain:{snapshots[-2]['id']}:{snapshots[-1]['id']}"
                _record_damage(state, boss, definition, evidence_id, "follower_gain", day, raw_amount=delta*int(definition["damage"]["follower_gain"]))


def finalize_boss_day(state: dict, day: str) -> None:
    boss = state.get("boss") or {}
    if boss.get("status") != "active" or day < boss.get("endsOn", "9999"):
        return
    boss["status"] = "lost"
    boss["lostOn"] = day


def boss_status(state: dict) -> dict:
    boss = state.get("boss")
    level = int(state.get("level", 1))
    definition = _definition(level + 1, state.get("player", {}).get("theme", "knight"))
    if not boss:
        result={"status":"locked","id":(definition or {}).get("id",""),"levelGate":level+1,"name":(definition or {}).get("name","—"),"hp":None,"maxHp":None,"attempts":None,"daysLeft":None}
        damage=(definition or {}).get("damage",{})
        result["damageGuide"]=[f"{key.replace('_',' ')} · {value} HP" for key,value in list(damage.items())[:2]]
        condition_labels={"silent-lurker":"Win: 3 verified original posts","echo-chamber-golem":"Win: conversations in 3 distinct topics","gatekeeper":"Win: replies from 2 distinct 10K+ accounts","algorithm-dragon":"Win: positive verified follower gain"}
        if condition_labels.get(result["id"]): result["damageGuide"].append(condition_labels[result["id"]])
        if state.get("player",{}).get("theme")=="meme":
            try:
                mode_text=json.loads((ROOT/"config/mode-text.json").read_text(encoding="utf-8"))["modes"]["meme"]["bosses"]
                result["name"]=mode_text.get(result["id"],{}).get("name",result["name"])
            except (OSError,ValueError,KeyError): pass
        return result
    result = dict(boss)
    result["damageLog"] = list(result.get("damageLog", []))[-20:]
    result["name"] = (boss.get("definition") or {}).get("name") or next((row["name"] for row in boss_config()["bosses"] if row["id"] == boss.get("id")), "Unknown boss")
    if state.get("player",{}).get("theme")=="meme":
        try:
            mode_text=json.loads((ROOT/"config/mode-text.json").read_text(encoding="utf-8"))["modes"]["meme"]["bosses"]
            result["name"]=mode_text.get(result["id"],{}).get("name",result["name"])
        except (OSError,ValueError,KeyError): pass
    if result.get("endsOn") and result.get("status") == "active":
        result["daysLeft"] = max(0,(date.fromisoformat(result["endsOn"])-date.today()).days+1)
    definition=boss.get("definition") or next((row for row in boss_config()["bosses"] if row["id"] == boss.get("id")),None)
    result["levelGate"] = definition["level"] if definition else level+1
    guide={"original_post":"Verified original post","relevant_reply":"On-topic reply marked relevant","relevant_reply_10k":"Relevant reply to a verified 10K+ account","reply_back":"Conversation receives a reply","reply_back_10k":"Reply from a verified 10K+ account","conversation":"Conversation in a distinct topic","follower_gain":"Verified net follower gain"}
    damage=(definition or {}).get("damage",{})
    result["damageGuide"]=[f"{guide.get(key,key.replace('_',' '))} · {value} HP" if key!="follower_gain" else "Verified net follower gain · 10 HP each" for key,value in list(damage.items())[:2]]
    condition=(definition or {}).get("winCondition",{})
    condition_labels={"silent-lurker":"Win: 3 verified original posts","echo-chamber-golem":"Win: conversations in 3 distinct topics","gatekeeper":"Win: replies from 2 distinct 10K+ accounts","algorithm-dragon":"Win: positive verified follower gain"}
    if condition_labels.get(result["id"]): result["damageGuide"].append(condition_labels[result["id"]])
    result["damageGuide"]=result["damageGuide"][:3]
    return result
