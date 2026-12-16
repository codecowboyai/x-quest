"""Versioned, bounded dashboard payload creation and evidence URL filtering."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import json
from pathlib import Path
from urllib.parse import urlsplit

from .achievements import config as achievement_config
from .scoring import level_for_xp
from .rendering import map_data_for_state
from .bosses import boss_status
from .state import GAME_VERSION

PAYLOAD_VERSION = 1
DEFAULT_MAX_BYTES = 65_536
ROOT = Path(__file__).resolve().parents[1]
ASSET_BASE_URL = f"https://raw.githubusercontent.com/codecowboyai/x-quest/v{GAME_VERSION}/graphics/assets/"


def _pinned_asset(relative: str) -> str:
    return ASSET_BASE_URL + relative.removeprefix("assets/").removeprefix("../graphics/assets/")


def safe_evidence_url(value: str | None) -> str | None:
    if not value or len(value) > 2048:
        return None
    try:
        parts = urlsplit(value)
        if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username or parts.password:
            return None
        if parts.scheme == "http" and parts.hostname not in {"example.com", "www.example.com"}:
            return None
        return value
    except ValueError:
        return None


def _json_bytes(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _day_markers(state:dict, day:str)->list[str]:
    row=state.get("dailyRecords",{}).get(day,{})
    markers=[]
    if any(p.get("type") in {"original","reply","repost","quote"} for p in row.get("postMetrics",[])): markers.append("posted")
    if row.get("restDay"): markers.append("rested")
    if any(event.get("kind")=="boss-win" and event.get("localDay")==day for event in state.get("awardLedger",{}).values()): markers.append("boss beaten")
    return markers


def _stats(state:dict, latest_day:str)->dict:
    from .goals import projection
    records=state.get("dailyRecords",{}); snaps=sorted(state.get("snapshots",[]),key=lambda r:(r.get("localDate",""),r.get("observedAt","")))
    now=date.fromisoformat(latest_day); start30=now-timedelta(days=29); start7=now-timedelta(days=6)
    valid=[s for s in snaps if isinstance(s.get("followers"),int)]
    last=valid[-1] if valid else None
    seven=[s for s in valid if date.fromisoformat(s["localDate"])>=start7]
    base=next((s for s in valid if date.fromisoformat(s["localDate"])<=now-timedelta(days=7)),valid[0] if valid else None)
    elapsed=(date.fromisoformat(last["localDate"])-date.fromisoformat(base["localDate"])).days if last and base else 0
    gain=round((last["followers"]-base["followers"])*7/elapsed) if last and base and elapsed>0 else None
    player=state.get("player",{}); target=player.get("followerTarget") or player.get("finalGoal")
    proj=projection(valid)
    if last and isinstance(target,int): proj["projectedDate"] = None if (proj.get("averageDaily") or 0)<=0 or target<=last["followers"] else (date.fromisoformat(last["localDate"])+timedelta(days=__import__('math').ceil((target-last["followers"])/proj["averageDaily"]))).isoformat()
    replies=[p for d,r in records.items() for p in r.get("postMetrics",[]) if p.get("type")=="reply" and start7<=date.fromisoformat(p["createdAt"][:10])<=now]
    reply_ids={p["id"] for p in replies}; back_ids=set()
    player_id=str(player.get("id") or "")
    own_ids={p["id"] for r in records.values() for p in r.get("postMetrics",[]) if p.get("type") in {"original","reply"}}
    people={}; top_posts=[]; views_total=likes_total=views_reply=views_original=cnt_reply=cnt_original=0; week_views=week_likes=0
    today_views_reply=today_views_posts=0; today_reply_views_seen=today_post_views_seen=False; today_back_ids=set()
    today_counts={}; week_counts={}; all_counts={}; heat=[]; days30=[]
    activity_known={"today":False,"last7Days":False,"sinceStart":False}
    for d,r in sorted(records.items()):
        try: day=date.fromisoformat(d)
        except ValueError: continue
        # Metrics can be observed repeatedly; keep the latest snapshot per post for aggregates.
        latest_by_id={}
        for row in r.get("postMetrics",[]):
            if row.get("id") not in latest_by_id or row.get("observedAt","")>latest_by_id[row.get("id")].get("observedAt",""): latest_by_id[row.get("id")]=row
        metrics=list(latest_by_id.values()); counts={"posts":0,"replies":0,"repostsQuotes":0}
        for p in metrics:
            kind=p.get("type"); bucket="posts" if kind=="original" else "replies" if kind=="reply" else "repostsQuotes" if kind in {"repost","quote"} else None
            if bucket: counts[bucket]+=1
            m=p.get("publicMetrics",{}); views=m.get("impression_count"); likes=m.get("like_count")
            if d==latest_day and isinstance(views,int):
                if kind=="reply": today_views_reply+=views; today_reply_views_seen=True
                elif kind=="original": today_views_posts+=views; today_post_views_seen=True
            if start7<=day<=now:
                if isinstance(views,int): week_views+=views
                if isinstance(likes,int): week_likes+=likes
            if isinstance(views,int):
                views_total+=views
                if start7<=day<=now:
                    views_reply+=views if kind=="reply" else 0; cnt_reply+=1 if kind=="reply" else 0
                    views_original+=views if kind=="original" else 0; cnt_original+=1 if kind=="original" else 0
                if start7<=day<=now and p.get("url","").startswith("https://x.com/"):
                    top_posts.append({"id":p["id"],"text":p.get("text","")[:160],"views":views,"likes":likes,"url":p["url"],"createdAt":p["createdAt"]})
            if isinstance(likes,int): likes_total+=likes
        # Included reply-backs must target the player and reference one of the player's posts.
        for p in metrics:
            if p.get("type")=="reply_received" and p.get("inReplyToUserId")==player_id:
                if any(ref.get("type")=="replied_to" and ref.get("id") in own_ids for ref in p.get("referencedTweets",[])):
                    matched=next((ref.get("id") for ref in p.get("referencedTweets",[]) if ref.get("type")=="replied_to" and ref.get("id") in reply_ids),None)
                    if matched and start7<=date.fromisoformat(p["createdAt"][:10])<=now: back_ids.add(matched)
                    if matched and d==latest_day: today_back_ids.add(matched)
                    if now-timedelta(days=29)<=day<=now:
                        handle=p.get("authorHandle")
                        if handle: people[handle]=people.get(handle,0)+1
        saved=r.get("activityStats") or {}
        if saved:
            counts={"posts":saved.get("originalPosts"),"replies":saved.get("repliesSent"),"repostsQuotes":(saved.get("reposts",0)+saved.get("quotes",0)) if "reposts" in saved or "quotes" in saved else None}
        elif not metrics: counts={k:None for k in counts}
        for k,v in counts.items():
            if v is not None:
                all_counts[k]=all_counts.get(k,0)+v; activity_known["sinceStart"]=True
                if day>=start7: week_counts[k]=week_counts.get(k,0)+v; activity_known["last7Days"]=True
                if d==now: today_counts[k]=v; activity_known["today"]=True
        if start30<=day<=now:
            activity=sum(v for v in counts.values() if isinstance(v,int)) if any(isinstance(v,int) for v in counts.values()) else None; heat.append({"date":d,"count":activity}); days30.append(d)
    activity_days=len({r.get("localDate",d) for d,r in records.items() if r.get("coverage")=="verified"})
    from zoneinfo import ZoneInfo
    zone=ZoneInfo(player.get("timeZone","UTC"))
    post_days=[date.fromisoformat(d) for d,r in records.items() if r.get("postMetrics")]
    best_time=None
    if len(post_days)>=14:
        hours={}
        for r in records.values():
            for p in r.get("postMetrics",[]):
                try: h=datetime.fromisoformat(p["createdAt"].replace("Z","+00:00")).astimezone(zone).hour
                except ValueError: continue
                hours[h]=hours.get(h,0)+1
        if hours: best_time=max(hours,key=hours.get)
    rate=(len(back_ids)/len(reply_ids)*100) if reply_ids else None
    today_record=records.get(latest_day,{})
    today_known_back=bool(today_record.get("coverage")=="verified" and ("repliesReceived" in (today_record.get("activityStats") or {}) or any(p.get("type")=="reply_received" for p in today_record.get("postMetrics",[]))))
    today_observed=today_record.get("lastObservedAt") or max((p.get("observedAt","") for p in today_record.get("postMetrics",[])),default="") or next((s.get("observedAt") for s in reversed(valid) if s.get("localDate")==latest_day),None)
    return {"asOf":last.get("observedAt") if last else None,"followers":last.get("followers") if last else None,"target":target,"goalReached":bool(last and isinstance(target,int) and last["followers"]>=target),"gain7d":gain,"projectedDate":proj.get("projectedDate") if len(valid)>=3 and (proj.get("averageDaily") or 0)>0 else None,"replyBackRate7d":round(rate,1) if rate is not None else None,"snapshotsCount":len(valid),"trend": [{"localDate":s.get("localDate"),"followers":s.get("followers"),"observedAt":s.get("observedAt"),"markers":_day_markers(state,s.get("localDate",""))} for s in valid],"activity":{"today":today_counts if activity_known["today"] else None,"last7Days":week_counts if activity_known["last7Days"] else None,"sinceStart":all_counts if activity_known["sinceStart"] else None,"heatmap":heat[-90:]},"working":{"views7d":week_views if week_views or any(start7<=date.fromisoformat(d)<=now and any("impression_count" in p.get("publicMetrics",{}) for p in r.get("postMetrics",[])) for d,r in records.items()) else None,"likes7d":week_likes if week_likes or any(start7<=date.fromisoformat(d)<=now and any("like_count" in p.get("publicMetrics",{}) for p in r.get("postMetrics",[])) for d,r in records.items()) else None,"avgViewsReply":round(views_reply/cnt_reply,1) if cnt_reply else None,"avgViewsOriginal":round(views_original/cnt_original,1) if cnt_original else None,"topPosts":sorted(top_posts,key=lambda p:p["views"],reverse=True)[:3]},"todaySignals":{"asOf":today_observed,"viewsOnReplies":today_views_reply if today_reply_views_seen else None,"viewsOnPosts":today_views_posts if today_post_views_seen else None,"replyBacks":len(today_back_ids) if today_known_back else None},"people":sorted([{"handle":h,"count":n} for h,n in people.items()],key=lambda r:(-r["count"],r["handle"]))[:5],"bestTime":f"{best_time:02d}:00" if best_time is not None else None,"bestTimeReady":activity_days>=14,"recalibration":__import__("engine.goals",fromlist=["recalibration"]).recalibration(valid,player.get("baselineFollowers") or (valid[0]["followers"] if valid else 0),target) if target else {"ready":False}}



def _usage_stats(state:dict,day:str,budget:int)->dict:
    from zoneinfo import ZoneInfo
    zone=ZoneInfo(state.get("player",{}).get("timeZone","UTC"))
    def local_day(row):
        try:return datetime.fromisoformat(row["timestamp"].replace("Z","+00:00")).astimezone(zone).date().isoformat()
        except (KeyError,TypeError,ValueError):return None
    rows=state.get("usageLog",[]); today=[row for row in rows if local_day(row)==day]
    return {"asOf":rows[-1].get("timestamp") if rows else None,"todayCount":len(today),"dailyBudget":budget,"readsLeftToday":today[-1].get("readsLeftToday") if today else None,"readsLeftMinute":today[-1].get("readsLeftMinute") if today else None,"rateLimitErrorsToday":sum(bool(row.get("rateLimited")) for row in today),"cost":"$0 (free built-in reads)"}

def build_payload(state: dict, local_day: str | None = None, max_bytes: int = DEFAULT_MAX_BYTES, flavor: str | None = None) -> dict:
    if max_bytes < 1024:
        raise ValueError("max_bytes must leave room for current-day data")
    records = state.get("dailyRecords", {})
    day = local_day or (max(records) if records else date.today().isoformat())
    record = records.get(day, {})
    player = state.get("player", {})
    derived_level, threshold, next_threshold = level_for_xp(int(state.get("xp", 0)))
    level = int(state.get("level", derived_level))
    if level < derived_level:
        thresholds=json.loads((ROOT/"config/levels.json").read_text(encoding="utf-8"))["thresholds"]
        threshold=thresholds[level-1] if level<=len(thresholds) else thresholds[-1]+(level-len(thresholds))*200
        next_threshold=thresholds[level] if level<len(thresholds) else threshold+200
    earned_ids = {row.get("id") for row in state.get("achievements", [])}
    badges_cfg = achievement_config()["achievements"]
    manifest=json.loads((ROOT/"graphics/assets/manifest.json").read_text(encoding="utf-8"))
    mode=player.get("theme","knight")
    level_titles=manifest.get("levelTitles",{}).get(mode,[])
    mode_text=json.loads((ROOT/"config/mode-text.json").read_text(encoding="utf-8"))["modes"].get(mode,{})
    earned=[]
    for row in state.get("achievements", []):
        badge_id=row.get("id")
        boss_art=manifest["assets"]["badges"].get(badge_id)
        relative=manifest["assets"].get("modeBadges",{}).get(mode,{}).get(badge_id) or (boss_art if boss_art else badges_cfg.get(badge_id, {}).get("art", "badges/default.png"))
        relative=relative.removeprefix("assets/")
        earned.append({**row,"name":mode_text.get("awards",{}).get(badge_id,row.get("name")),"art":_pinned_asset(relative)})
    capabilities = record.get("capabilities", {})
    locked = [
        {"id": badge_id, "name": mode_text.get("awards",{}).get(badge_id,cfg["name"]), "rarity": cfg["rarity"],
         "description": (cfg["description"] if not cfg.get("requiresCapability") or capabilities.get(cfg["requiresCapability"]) is True else "Unavailable: this X public-read signal is not verified for the current runtime."),
         "availability": ("available" if not cfg.get("requiresCapability") or capabilities.get(cfg["requiresCapability"]) is True else "unavailable"),
         "art": _pinned_asset(manifest['assets'].get('modeBadges',{}).get(mode,{}).get(badge_id,cfg['art']))}
        for badge_id, cfg in badges_cfg.items() if badge_id not in earned_ids and (not cfg.get("mode") or cfg.get("mode")==mode)
    ]
    for boss_def in json.loads((ROOT/"config/bosses.json").read_text(encoding="utf-8"))["bosses"]:
        badge_id=f"boss-{boss_def['id']}"
        if badge_id not in earned_ids:
            saved_boss=state.get("boss") or {}
            rel=manifest['assets'].get('modeBossBadges',{}).get(mode,{}).get(badge_id,manifest['assets']['badges'][badge_id]).removeprefix('assets/')
            locked.append({"id":badge_id,"name":f"{boss_def['name']} Vanquisher","rarity":"legendary","description":f"Defeat {boss_def['name']} to unlock level {boss_def['level']}.","availability":"unavailable" if saved_boss.get("id")==boss_def["id"] and saved_boss.get("status")=="unavailable" else "available","art":_pinned_asset(rel)})
    budget = state.get("budget", {})
    hard_limit = int(budget.get("hardLimit", 12))
    used = int(budget.get("attempted", 0))
    missions = record.get("missions", [])[:3]
    quests = [{
        "id": m.get("id", ""),
        "title": str(m.get("title", "Quest"))[:120],
        "brief": str(m.get("brief", ""))[:300],
        "whyItFits": str(m.get("whyItFits", ""))[:240],
        "winCondition": str(m.get("winCondition", ""))[:240],
        "effort": str(m.get("effort", ""))[:24],
        "family": str(m.get("family", ""))[:40],
        "kind": m.get("kind", "core"),
        "status": m.get("status", "awaiting"),
        "xp": int(m.get("xpValue", 0)),
        "evidenceIds": list(m.get("evidenceIds", [])),
    } for m in missions]
    snapshots = sorted(state.get("snapshots", []), key=lambda row: (row.get("observedAt", ""), row.get("localDate", "")))
    snapshot_by_day = {}
    for row in snapshots:
        snapshot_by_day[row.get("localDate", "")] = row
    trend = []
    if snapshot_by_day:
        dates = sorted(day for day in snapshot_by_day if day)
        start = date.fromisoformat(dates[-1]) - timedelta(days=89)
        first = max(date.fromisoformat(dates[0]), start)
        last = date.fromisoformat(dates[-1])
        cursor = first
        while cursor <= last:
            day = cursor.isoformat()
            row = snapshot_by_day.get(day)
            trend.append({
                "localDate": day,
                "observedAt": str(row.get("observedAt", "")) if row else "",
                "followers": row.get("followers") if row and isinstance(row.get("followers"), int) else None,
                "coverage": row.get("coverage", "unavailable") if row else "unavailable",
                "markers": _day_markers(state,day),
            })
            cursor += timedelta(days=1)
    latest_snapshot = snapshots[-1] if snapshots else None
    previous_snapshot = snapshots[-2] if len(snapshots) > 1 else None
    latest_followers = latest_snapshot.get("followers") if latest_snapshot else None
    previous_followers = previous_snapshot.get("followers") if previous_snapshot else None
    evidence = []
    for item in record.get("evidence", []):
        url = safe_evidence_url(item.get("url"))
        if url:
            evidence.append({"label": str(item.get("label", "Evidence"))[:100], "url": url})

    payload = {
        "schemaVersion": PAYLOAD_VERSION,
        "asOf": datetime.now().astimezone().isoformat(timespec="seconds"),
        "localDate": day,
        "player": {
            "handle": str(player.get("handle", ""))[:32],
            "strategy": player.get("strategy", "rookie"),
            "pace": player.get("pace", "casual"),
            "theme": player.get("theme", "knight"),
        },
        "progress": {
            "level": level,
            "levelTitle": level_titles[level-1] if 0 < level <= len(level_titles) else None,
            "levelIconUrl": _pinned_asset(json.loads((ROOT/"graphics/assets/manifest.json").read_text(encoding="utf-8"))["assets"]["modeLevels"][player.get("theme","knight")].get(str(level),"assets/levels/default.png")),
            "xp": int(state.get("xp", 0)),
            "currentThreshold": threshold,
            "nextThreshold": next_threshold,
            "streak": dict(state.get("streak", {"current": 0, "best": 0, "status": "open"})),
            "xpToday": int(record.get("xpEarned", 0)),
            "boss": boss_status(state),
        },
        "map": {**map_data_for_state(state)["map"], "backgroundUrl": _pinned_asset(json.loads((ROOT/"graphics/assets/manifest.json").read_text(encoding="utf-8"))["assets"]["maps"][player.get("theme","knight")]), "dayNumber": len(records), "xp": int(state.get("xp",0)), "followers": latest_followers, "followerGoal": player.get("followerTarget") or player.get("finalGoal")},
        "quests": quests,
        "badges": {"earned": earned, "locked": locked},
        "followerTrend": trend,
        "stats": _stats(state,day),
        "usage": _usage_stats(state,day,hard_limit),
        "audience": {
            "followers": latest_followers if isinstance(latest_followers, int) else None,
            "observedAt": latest_snapshot.get("observedAt") if latest_snapshot else None,
            "localDate": latest_snapshot.get("localDate") if latest_snapshot else None,
            "coverage": latest_snapshot.get("coverage", "unavailable") if latest_snapshot else "unavailable",
            "changeSincePrevious": latest_followers - previous_followers if isinstance(latest_followers, int) and isinstance(previous_followers, int) else None,
        },
        "activityStats": {**{key: int(value) for key, value in record.get("activityStats", {}).items() if key in {"originalPosts", "repliesSent", "repliesReceived", "reposts", "quotes"}}, "coverage": record.get("activityStatsCoverage", record.get("coverage", "unavailable"))},
        "latestReport": str(record.get("report", ""))[:1200] or None,
        "flavor": flavor,
        "sync": {
            "coverage": record.get("coverage", "unavailable"),
            "lastSuccessfulAt": budget.get("lastSuccessAt"),
            "usedReads": used,
            "remainingReads": max(0, hard_limit - used),
            "softLimit": int(budget.get("softLimit", 8)),
            "hardLimit": hard_limit,
            "deferred": list(budget.get("deferred", []))[:20],
        },
        "evidence": evidence,
        "historyTrimmed": False,
    }
    while len(_json_bytes(payload)) > max_bytes and payload["stats"]["trend"]:
        payload["stats"]["trend"].pop(0)
        payload["historyTrimmed"] = True
    while len(_json_bytes(payload)) > max_bytes and payload["stats"]["activity"]["heatmap"]:
        payload["stats"]["activity"]["heatmap"].pop(0)
        payload["historyTrimmed"] = True
    while len(_json_bytes(payload)) > max_bytes and payload["followerTrend"]:
        payload["followerTrend"].pop(0)
        payload["historyTrimmed"] = True
    while len(_json_bytes(payload)) > max_bytes and payload["stats"]["people"]:
        payload["stats"]["people"].pop()
        payload["historyTrimmed"] = True
    while len(_json_bytes(payload)) > max_bytes and payload["stats"]["working"]["topPosts"]:
        payload["stats"]["working"]["topPosts"].pop()
        payload["historyTrimmed"] = True
    while len(_json_bytes(payload)) > max_bytes and payload["badges"]["locked"]:
        payload["badges"]["locked"].pop()
        payload["historyTrimmed"] = True
    while len(_json_bytes(payload)) > max_bytes and payload["badges"]["earned"]:
        payload["badges"]["earned"].pop()
        payload["historyTrimmed"] = True
    if len(_json_bytes(payload)) > max_bytes:
        for badge in payload["badges"]["locked"]:
            badge.pop("art", None)
        for badge in payload["badges"]["earned"]:
            badge.pop("art", None)
        payload["historyTrimmed"] = True
    while len(_json_bytes(payload)) > max_bytes and payload["evidence"]:
        payload["evidence"].pop()
    if len(_json_bytes(payload)) > max_bytes:
        payload["latestReport"] = (payload["latestReport"] or "")[:160]
    if len(_json_bytes(payload)) > max_bytes:
        raise ValueError("Current-day dashboard data exceeds the configured payload cap")
    return payload


def serialize_payload(payload: dict, max_bytes: int = DEFAULT_MAX_BYTES) -> bytes:
    data = _json_bytes(payload)
    if len(data) > max_bytes:
        raise ValueError(f"Dashboard payload is {len(data)} bytes; cap is {max_bytes} bytes")
    return data


def render_page(payload: dict, *, asset_base_url: str = ASSET_BASE_URL) -> str:
    """Build a compact Page document with data inline and release-pinned assets."""
    page_data = json.loads(json.dumps(payload))
    for group in (page_data.get("badges", {}).get("earned", []), page_data.get("badges", {}).get("locked", [])):
        for badge in group:
            relative = badge.get("art", "")
            filename = relative.removeprefix("../graphics/assets/")
            if filename.startswith(asset_base_url.rstrip("/") + "/"):
                continue
            local_asset = ROOT / "graphics" / "assets" / filename
            if filename and local_asset.is_file():
                badge["art"] = asset_base_url.rstrip("/") + "/" + filename
            else:
                badge.pop("art", None)
    if page_data.get("map", {}).get("backgroundUrl"):
        if not page_data["map"]["backgroundUrl"].startswith(asset_base_url.rstrip("/") + "/"):
            page_data["map"]["backgroundUrl"] = asset_base_url.rstrip("/") + "/" + page_data["map"]["backgroundUrl"].removeprefix("../graphics/assets/")
    document = (ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")
    dashboard_base = f"https://raw.githubusercontent.com/codecowboyai/x-quest/v{GAME_VERSION}/dashboard/"
    document = document.replace('<link rel="stylesheet" href="styles.css">', f'<link rel="stylesheet" href="{dashboard_base}styles.css">')
    data_script = "<script>window.X_QUEST_DATA=" + json.dumps(page_data, ensure_ascii=False).replace("</", "<\\/") + ";</script>"
    document = document.replace('<script src="app.js" defer></script>', data_script + f'<script src="{dashboard_base}app.js" defer></script>')
    return document


def render_dashboard_gallery(out: str | Path) -> Path:
    """Write empty/full dashboard review frames for each theme and viewport."""
    from html import escape
    from .state import new_state
    from .goals import milestones
    destination = Path(out)
    destination.parent.mkdir(parents=True, exist_ok=True)
    today = date.today()
    cards = []
    for mode in ("knight", "pirate", "meme"):
        for full in (False, True):
            state = new_state(player_id="gallery-player", handle="@sample", theme=mode)
            state["player"].update({"baselineFollowers": 80 if full else None, "followerTarget": 500 if full else None, "finalGoal": 500 if full else None})
            if full:
                state["levels"] = milestones(80, 500)
                for i in range(30):
                    day = (today - timedelta(days=29-i)).isoformat()
                    state["snapshots"].append({"id": day, "localDate": day, "observedAt": f"{day}T18:00:00Z", "followers": 80+i*5, "coverage": "verified"})
                    own = f"reply-{i}"
                    post = {"id": own, "type": "reply", "createdAt": f"{day}T12:00:00Z", "observedAt": f"{day}T18:00:00Z", "authorId": "gallery-player", "authorHandle": "@sample", "publicMetrics": {"impression_count": 100+i*11, "like_count": i}, "url": f"https://x.com/sample/status/{i}"}
                    row = {"localDate": day, "coverage": "verified", "activityStats": {"originalPosts": 1, "repliesSent": 1, "repliesReceived": 1 if i % 3 == 0 else 0, "reposts": 0, "quotes": 0}, "postMetrics": [post]}
                    if i % 3 == 0:
                        row["postMetrics"].append({"id": f"back-{i}", "type": "reply_received", "createdAt": f"{day}T13:00:00Z", "observedAt": f"{day}T18:00:00Z", "authorId": "person-1", "authorHandle": "@conversation", "inReplyToUserId": "gallery-player", "referencedTweets": [{"type": "replied_to", "id": own}], "publicMetrics": {"reply_count": 0}})
                    state["dailyRecords"][day] = row
                state["usageLog"] = [{"timestamp": f"{today.isoformat()}T18:00:00Z", "endpoint": "get_users_by_username", "itemsReturned": 1, "readsLeftToday": 825, "readsLeftMinute": 42, "rateLimited": False}]
            payload = build_payload(state, today.isoformat())
            for viewport, width, height in (("Desktop", "1200", "850"), ("Mobile", "390", "844")):
                document = render_page(payload)
                title = f"{mode} {'full' if full else 'empty'} {viewport}"
                cards.append(f'<article><h2>{mode.title()} · {"Full data" if full else "Empty data"} · {viewport}</h2><iframe title="{title}" width="{width}" height="{height}" srcdoc="{escape(document, quote=True)}"></iframe></article>')
    html = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>X Quest dashboard gallery</title><style>body{font:14px system-ui;background:#e9edf4;color:#152033;margin:20px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(390px,1fr));gap:16px}article{background:white;border-radius:12px;padding:12px;overflow:auto}h2{font-size:15px;margin:0 0 8px}iframe{display:block;max-width:100%;border:1px solid #aab4c2;border-radius:10px;background:#0a111c}</style><h1>X Quest dashboard review gallery</h1><main>'+''.join(cards)+'</main></html>'
    destination.write_text(html, encoding="utf-8")
    return destination
