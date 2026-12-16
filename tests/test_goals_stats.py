import json
from datetime import date, timedelta

import pytest

from engine.dashboard import _stats, build_payload, render_page, serialize_payload
from engine.goals import milestones, suggestions, recalibration, estimate_range
from engine.state import load_state, new_state, save_state
from engine.cli import main


def snapshots(count, gain=2):
    start=date(2026, 1, 1)
    return [{"id":str(i),"localDate":(start+timedelta(days=i)).isoformat(),"observedAt":(start+timedelta(days=i)).isoformat()+"T12:00:00Z","followers":80+i*gain,"coverage":"verified"} for i in range(count)]


@pytest.mark.parametrize("count,projected",[(0,None),(1,None),(3,None),(30,None)])
def test_goal_projection_snapshot_counts_and_missing_goal(count,projected):
    state=new_state(); state["snapshots"]=snapshots(count)
    result=_stats(state,state["snapshots"][-1]["localDate"] if count else "2026-01-01")
    assert result["snapshotsCount"]==count
    assert result["projectedDate"]==projected
    assert result["gain7d"] is None if count<2 else result["gain7d"]==14


def test_projection_negative_gain_has_no_projected_date():
    state=new_state(); state["player"].update({"baselineFollowers":100,"followerTarget":200})
    state["snapshots"]=snapshots(10,gain=-1)
    assert _stats(state,"2026-01-10")["projectedDate"] is None


def test_reply_back_rate_unknown_without_replies():
    state=new_state(); state["snapshots"]=snapshots(3)
    assert _stats(state,"2026-01-03")["replyBackRate7d"] is None


def test_reply_back_rate_matches_reply_to_own_reply():
    state=new_state(); state["player"].update({"id":"self","followerTarget":100})
    state["snapshots"]=snapshots(3)
    state["dailyRecords"]={"2026-01-03":{"coverage":"verified","activityStats":{"originalPosts":1,"repliesSent":1,"reposts":0,"quotes":0},"postMetrics":[
        {"id":"my-reply","type":"reply","createdAt":"2026-01-03T10:00:00Z","observedAt":"2026-01-03T12:00:00Z","authorId":"self","publicMetrics":{"impression_count":25,"like_count":3},"url":"https://x.com/self/status/1"},
        {"id":"back","type":"reply_received","createdAt":"2026-01-03T11:00:00Z","observedAt":"2026-01-03T12:00:00Z","authorId":"other","authorHandle":"@other","inReplyToUserId":"self","referencedTweets":[{"type":"replied_to","id":"my-reply"}],"publicMetrics":{"reply_count":0}}
    ]}}
    stats=_stats(state,"2026-01-03")
    assert stats["replyBackRate7d"]==100
    assert stats["people"]==[{"handle":"@other","count":1}]
    assert stats["working"]["views7d"]==25


def test_personal_goal_suggestions_and_milestones():
    for baseline in (0,5,80,1200,45000,2000000):
        rows=suggestions(baseline)
        assert 1 <= len(rows) <= 4
        assert all(row["target"]>baseline for row in rows)
    assert all(row["selectable"] and row["target"] <= 10_000_000 for row in suggestions(45_000))
    assert all(row["target"] <= 10_000_000 for row in suggestions(2_000_000))
    assert 8 <= estimate_range(80, 1000)[0] <= 20
    values=milestones(80,1000,5)
    assert len(values)==5 and values[-1]==1000 and all(a<b for a,b in zip([80,*values[:-1]],values))


def test_usage_cli_retention_and_missing_remaining(tmp_path,capsys):
    path=tmp_path/"state.json"; state=new_state(); state["usageLog"]=[{"timestamp":"2020-01-01T00:00:00Z","endpoint":"old","itemsReturned":1,"readsLeftToday":2,"readsLeftMinute":3,"rateLimited":False}]; save_state(state,path)
    assert main(["usage","--record","--endpoint","get_users_by_username","--items-returned","1","--state",str(path)])==0
    out=json.loads(capsys.readouterr().out)
    assert out["readsToday"]==1 and out["accountReadsLeftToday"] is None
    assert out["cost"]=="$0 (free built-in reads)"
    saved=load_state(path)
    assert len(saved["usageLog"])==1 and saved["usageLog"][0]["readsLeftToday"] is None


def test_payload_under_65536_bytes_for_90_days_and_export_excludes_usage(tmp_path,capsys):
    state=new_state(); state["player"]["followerTarget"]=1000
    start=date(2026,1,1)
    state["snapshots"]=[{"id":str(i),"localDate":(start+timedelta(days=i)).isoformat(),"observedAt":(start+timedelta(days=i)).isoformat()+"T10:00:00Z","followers":80+i,"coverage":"verified"} for i in range(90)]
    state["dailyRecords"]={(start+timedelta(days=i)).isoformat():{"coverage":"verified","activityStats":{"originalPosts":0,"repliesSent":0,"reposts":0,"quotes":0},"postMetrics":[]} for i in range(90)}
    state["usageLog"]=[{"timestamp":"2026-03-31T10:00:00Z","endpoint":"read","itemsReturned":1,"readsLeftToday":8,"readsLeftMinute":50,"rateLimited":False}]
    payload=build_payload(state,(start+timedelta(days=89)).isoformat())
    assert len(serialize_payload(payload))<=65536
    page_path=tmp_path/"dashboard.html"
    page_path.write_text(render_page(payload),encoding="utf-8")
    assert page_path.stat().st_size<=65536
    assert "https://raw.githubusercontent.com/codecowboyai/x-quest/v0.7.1/dashboard/app.js" in page_path.read_text()
    assert len(payload["stats"]["activity"]["heatmap"])<=90
    save_state(state,tmp_path/"state.json")
    out=tmp_path/"export.json"
    main(["export","--state",str(tmp_path/"state.json"),"--out",str(out)])
    portable=json.loads(out.read_text())
    assert "usageLog" not in portable and "people" not in portable


def test_dashboard_gallery_covers_modes_empty_full_and_two_viewports(tmp_path):
    from pathlib import Path
    from engine.dashboard import render_dashboard_gallery
    page=render_dashboard_gallery(tmp_path/"dashboard-gallery.html").read_text()
    assert page.count("<iframe ")==12
    for mode in ("knight","pirate","meme"):
        assert mode in page
    assert "Mobile" in page and "Desktop" in page
    assert "Full data" in page and "Empty data" in page
    assert "dashboard/styles.css" in page
    assert "@media(max-width:700px)" in (Path(__file__).parents[1]/"dashboard/styles.css").read_text()


def test_dashboard_payload_schema_includes_stats_and_usage():
    import json
    import jsonschema
    from pathlib import Path
    state=new_state(); payload=build_payload(state,"2026-12-15")
    schema=json.loads((Path(__file__).parents[1]/"skill/schema/dashboard-payload.schema.json").read_text())
    jsonschema.Draft202012Validator(schema,format_checker=jsonschema.FormatChecker()).validate(payload)


def test_personal_maps_and_goal_victory_cards_render_in_all_modes(tmp_path):
    from engine.rendering import map_data_for_state
    from graphics.render_card import render_map,render_goal_victory,_compact_number
    assert _compact_number(1_200_000)=="1.2M"
    for mode in ("knight","pirate","meme"):
        for count in (3,5,10):
            state=new_state(theme=mode); state["player"].update({"baselineFollowers":80,"followerTarget":1_200_000,"finalGoal":1_200_000}); state["levels"]=milestones(80,1_200_000,count)
            mapped=map_data_for_state(state)
            assert len(mapped["map"]["nodes"])==count
            assert mapped["map"]["nodes"][-1]["label"]=="1200000"
            render_map({"player":state["player"],"level":state["level"],"map":mapped["map"],"followers":1_200_000,"followerGoal":1_200_000,"dayNumber":14},tmp_path/f"map-{mode}-{count}.png")
        render_goal_victory({"player":{"theme":mode,"handle":"@sample"},"goal":{"target":1_200_000,"current":1_200_000,"reachedOn":"2026-12-15"}},tmp_path/f"goal-{mode}.png")
    assert len(list(tmp_path.glob("*.png")))==12


@pytest.mark.parametrize("count",[3,5,10])
def test_milestone_counts_are_monotonic_and_personalized(count):
    values=milestones(1200,1_200_000,count)
    assert len(values)==count and values[-1]==1_200_000
    assert all(left<right for left,right in zip([1200,*values[:-1]],values))


def test_manual_baseline_is_saved_without_guessing(tmp_path,capsys):
    path=tmp_path/"state.json"; save_state(new_state(),path)
    assert main(["start","--state",str(path),"--baseline-followers","8","--baseline-source","manual","--handle","@sample"])==0
    capsys.readouterr(); state=load_state(path)
    assert state["player"]["baselineFollowers"]==8
    assert state["player"]["baselineSource"]=="manual"
    assert state["snapshots"][-1]["followers"]==8


def test_goal_set_rejects_long_estimate_until_explicit_confirmation(tmp_path):
    path=tmp_path/"state.json"; state=new_state(); state["player"].update({"baselineFollowers":80,"followerTarget":100,"finalGoal":100}); state["snapshots"]=snapshots(1); save_state(state,path)
    with pytest.raises(SystemExit,match="Long journey warning|Strong warning"):
        main(["goal","set","5000","--state",str(path)])


@pytest.mark.parametrize("baseline,target",[(1,30),(5,30),(5,100),(5,500),(80,1000),(1200,12000),(45000,450000)])
def test_personal_milestones_keep_each_step_within_35_percent_of_average(baseline,target):
    values=milestones(baseline,target,5)
    scale_base=max(1,baseline)
    average=(target/scale_base)**(1/5)
    ratios=[values[0]/scale_base]+[right/left for left,right in zip(values,values[1:])]
    assert values[-1]==target and all(a<b for a,b in zip([baseline,*values[:-1]],values))
    assert all(average*.65-1e-9 <= ratio <= average*1.35+1e-9 for ratio in ratios)


def test_every_suggested_goal_can_be_set(tmp_path,capsys):
    for baseline in (1,5,9,10,76,80,999,5000,45000,1_000_000):
        for suggestion in suggestions(baseline):
            path=tmp_path/f"goal-{baseline}-{suggestion['target']}.json"
            state=new_state(); state["player"].update({"baselineFollowers":baseline,"followerTarget":baseline+1,"finalGoal":baseline+1})
            save_state(state,path)
            assert main(["goal","set",str(suggestion["target"]),"--accept-long-goal","--state",str(path)])==0
            assert load_state(path)["player"]["followerTarget"]==suggestion["target"]
            capsys.readouterr()


def test_goal_estimates_are_tiered_ranges_and_normal_80_to_1000_is_not_strong():
    estimates=estimate_range(80,1000)
    assert 8 <= estimates[0] <= estimates[1] <= 20
    assert all(row["warning"]!="strong" for row in suggestions(80))


def test_goal_set_refusals_exit_nonzero(tmp_path):
    for target,baseline in ((80,80),(10_000_001,80),(50_000,80)):
        path=tmp_path/f"{target}.json"; state=new_state(); state["player"].update({"baselineFollowers":baseline,"followerTarget":100,"finalGoal":100}); save_state(state,path)
        with pytest.raises(SystemExit) as exc:
            main(["goal","set",str(target),"--state",str(path)])
        assert exc.value.code not in (None,0)


def test_goal_set_keeps_beaten_bosses_and_badges(tmp_path,capsys):
    path=tmp_path/"state.json"; state=new_state(); state["player"].update({"baselineFollowers":80,"followerTarget":100,"finalGoal":100})
    state["snapshots"]=snapshots(1)
    state["achievements"]=[{"id":"trailhead","name":"Trailhead","earnedAt":"2026-01-01"}]
    state["awardLedger"]["boss-win:one"]={"kind":"boss-win","bossId":"silent-lurker","localDay":"2026-01-01"}
    state["boss"]={"id":"silent-lurker","startedOn":"2026-01-01","endsOn":"2026-01-03","status":"won","hp":0,"maxHp":10,"attempts":1,"damageLog":[]}
    state["levels"]=[100,150,200,250,300]; save_state(state,path)
    assert main(["goal","set","1000","--accept-long-goal","--state",str(path)])==0
    capsys.readouterr(); saved=load_state(path)
    assert saved["boss"]["status"]=="won" and saved["achievements"]==state["achievements"]
    assert "boss-win:one" in saved["awardLedger"]


def test_recalibration_becomes_ready_after_14_days():
    rows=snapshots(15,gain=2)
    result=recalibration(rows,80,1000)
    assert result["ready"] is True and result["gain14d"]==28
    assert result["atCurrentPace"]


def test_boss_hp_scales_with_milestone_gap():
    from engine.bosses import _scale_definition
    definition={"id":"test","level":2,"hp":100,"winCondition":{"type":"count","minimum":2}}
    compact=new_state(); compact["player"]["baselineFollowers"]=100; compact["levels"]=[300,900]
    broad=new_state(); broad["player"]["baselineFollowers"]=100; broad["levels"]=[600,3600]
    assert _scale_definition(compact,definition)["hp"] < _scale_definition(broad,definition)["hp"]


def test_dashboard_payload_image_urls_are_absolute_and_tag_pinned():
    from engine.dashboard import ASSET_BASE_URL
    state=new_state(theme="meme"); state["achievements"]=[{"id":"trailhead","name":"Trailhead","earnedAt":"2026-01-01"}]
    payload=build_payload(state,"2026-12-15")
    image_urls=[payload["progress"]["levelIconUrl"],payload["map"]["backgroundUrl"]]
    image_urls += [badge["art"] for group in payload["badges"].values() for badge in group if badge.get("art")]
    assert image_urls and all(url.startswith(ASSET_BASE_URL) for url in image_urls)


def test_dashboard_theme_css_contrast_and_earned_badge_color():
    from graphics.contrast import dashboard_css_contrasts
    from pathlib import Path
    assert all(row["ratio"]>=4.5 for row in dashboard_css_contrasts())
    css=(Path(__file__).parents[1]/"dashboard/styles.css").read_text()
    assert ".badge-tile.earned,.badge-tile.earned .badge-art{opacity:1;filter:none}" in css
    assert ".badge-tile.locked .badge-art" in css
    assert 'body[data-theme="meme"] .badge-tile.earned{background:var(--panel-bg)}' in css


def test_render_gallery_uses_demo_state_if_state_is_missing(tmp_path,capsys):
    out=tmp_path/"cards.png"
    assert main(["render","gallery","--state",str(tmp_path/"missing.json"),"--out",str(out)])==0
    capsys.readouterr()
    assert out.is_file() and out.with_name("dashboard-gallery.html").is_file()


def test_release_docs_only_link_current_tag():
    import re
    from pathlib import Path
    root=Path(__file__).parents[1]
    for name in ("README.md","INSTALL.md","skill/SKILL.md"):
        text=(root/name).read_text()
        refs=re.findall(r"(?:tree|releases/tag|--branch)\s*[=]?\s*[`(]?v\d+\.\d+\.\d+",text)
        assert all("v0.7.1" in ref for ref in refs), (name,refs)
        assert "v0.5.1" not in text


def _share_state(theme="knight", delta=3, handle="@abcdefghijklmno"):
    from datetime import date
    state=new_state(handle=handle,theme=theme)
    state["player"].update({"id":"self-id","baselineFollowers":80,"followerTarget":1000})
    today=date(2026,12,15); yesterday=(today-timedelta(days=1)).isoformat(); day=today.isoformat()
    state["level"]=2; state["streak"]={"current":3,"best":3,"status":"verified"}
    state["snapshots"]=[
        {"id":"prior","localDate":yesterday,"observedAt":yesterday+"T18:00:00Z","followers":80,"coverage":"verified"},
        {"id":"now","localDate":day,"observedAt":day+"T18:00:00Z","followers":80+delta,"coverage":"verified"},
    ]
    state["dailyRecords"][day]={"localDate":day,"coverage":"verified","xpEarned":15,"lastObservedAt":day+"T18:00:00Z","missions":[{"status":"verified"}],"postMetrics":[{"id":"private-post","type":"reply","text":"private reply body","observedAt":day+"T18:00:00Z"}]}
    state["contacts"]={"private-id":"@privateperson"}
    state["budget"]={"attempted":7,"hardLimit":12}
    return state


@pytest.mark.parametrize("mode",["knight","pirate","meme"])
@pytest.mark.parametrize("delta,outcome",[(-2,"loss"),(0,"flat"),(4,"gain")])
def test_daily_share_draft_is_truthful_bounded_private_and_mode_specific(mode,delta,outcome,tmp_path):
    from engine.share import build_share,x_character_count
    state=_share_state(mode,delta)
    draft=build_share(state,"daily",day="2026-12-15",image_path=tmp_path/"share.png")
    assert draft["outcome"]==outcome
    assert x_character_count(draft["text"])<=280
    assert draft["hashtags"]==["#BuildInPublic"]
    assert draft["text"].count("@")==0
    assert "private reply body" not in json.dumps(draft)
    assert "@privateperson" not in json.dumps(draft)
    assert "budget" not in json.dumps(draft).lower()
    assert all({"source","observedAt"}<=fact.keys() and fact["observedAt"] for fact in draft["facts"])
    if delta<0: assert "Down" in draft["text"] or "dip" in draft["text"] or "backward" in draft["text"]
    if delta>0: assert "+4 followers since 2026-12-14" in draft["text"]
    assert len(draft["player"]["handle"])==16


def test_share_omits_missing_values_and_skips_record_without_xp(tmp_path):
    from engine.share import build_share,record_share
    state=new_state(theme="knight"); state["player"]["handle"]="@sample"
    draft=build_share(state,"daily",day="2026-12-15",image_path=tmp_path/"empty.png")
    assert "0 followers" not in draft["text"] and "0 XP" not in draft["text"] and "level 0" not in draft["text"]
    record_share(state,draft,"not shared")
    assert state["shareHistory"][-1]["status"]=="not shared"
    assert state["shareHistory"][-1]["templateId"] is None
    assert state["xp"]==0


def test_daily_share_without_date_renders_and_missing_followers_are_not_flat(tmp_path,capsys):
    path=tmp_path/"state.json"; state=new_state(theme="knight"); save_state(state,path)
    image=tmp_path/"today.png"
    assert main(["share","daily","--state",str(path),"--out",str(image)])==0
    result=json.loads(capsys.readouterr().out)
    assert "wasn’t checked" in result["text"]
    assert image.is_file()


def test_missed_day_share_uses_neutral_copy_and_omits_zero_counts():
    from engine.share import build_share
    state=new_state(); state["dailyRecords"]["2026-12-15"]={"status":"missed","coverage":"unavailable","missions":[]}
    draft=build_share(state,"daily",day="2026-12-15")
    assert draft["outcome"]=="missed"
    assert "stayed open" in draft["text"]
    assert "0 missions" not in draft["text"] and "0 XP" not in draft["text"]


def test_daily_share_keeps_level_icon_in_payload_even_for_selected_day():
    from engine.share import build_share
    state=_share_state(); draft=build_share(state,"daily",day="2026-12-15")
    assert draft["levelIcon"]==2


def test_weekly_share_badges_use_display_names():
    from engine.share import build_share
    state=_share_state("pirate",3)
    start=date(2026,12,14); end=start+timedelta(days=6)
    state["snapshots"][0]["localDate"]=start.isoformat(); state["snapshots"][0]["observedAt"]=start.isoformat()+"T12:00:00Z"
    state["snapshots"][1]["localDate"]=end.isoformat(); state["snapshots"][1]["observedAt"]=end.isoformat()+"T12:00:00Z"
    state["achievements"]=[{"id":"trailhead","earnedAt":end.isoformat()}]
    state["dailyRecords"][end.isoformat()]={"coverage":"verified","xpEarned":1,"lastObservedAt":end.isoformat()+"T12:00:00Z"}
    draft=build_share(state,"weekly",week="2026-W51")
    assert draft["badges"]==["Trailhead"]


def test_weekly_share_uses_verified_facts_and_no_repeat_templates():
    from engine.share import build_share,_config,x_character_count
    state=_share_state("pirate",3)
    today=date(2026,12,15); start=today-timedelta(days=today.weekday()); week=f"{today.isocalendar().year}-W{today.isocalendar().week:02d}"
    state["snapshots"][0]["localDate"]=(start+timedelta(days=1)).isoformat()
    state["snapshots"][0]["observedAt"]=state["snapshots"][0]["localDate"]+"T12:00:00Z"
    state["snapshots"][1]["localDate"]=(start+timedelta(days=6)).isoformat()
    state["snapshots"][1]["observedAt"]=state["snapshots"][1]["localDate"]+"T12:00:00Z"
    state["dailyRecords"][(start+timedelta(days=6)).isoformat()]=state["dailyRecords"].pop("2026-12-15")
    draft=build_share(state,"weekly",week=week)
    assert draft["scope"]=="weekly" and "followers" in draft["text"]
    assert x_character_count(draft["text"])<=280
    ids=[row["id"] for row in _config()["templates"] if row["mode"]=="pirate" and row["outcome"]==draft["outcome"]]
    state["shareHistory"]=[{"scope":"daily","period":"2026-12-15","createdOn":"2026-12-15","templateId":item,"status":"drafted"} for item in ids[:-1]]
    fresh=build_share(state,"weekly",week=week)
    assert fresh["templateId"] not in {row["templateId"] for row in state["shareHistory"]}


def test_share_cli_drafts_images_and_skip(tmp_path,capsys):
    path=tmp_path/"state.json"; state=_share_state(); save_state(state,path)
    image=tmp_path/"share-card.png"
    assert main(["share","daily","--state",str(path),"--date","2026-12-15","--out",str(image)])==0
    result=json.loads(capsys.readouterr().out)
    assert result["status"]=="drafted" and image.is_file() and result["imagePath"]==str(image)
    assert main(["share","weekly","--state",str(path),"--week","2026-W51","--skip"])==0
    skipped=json.loads(capsys.readouterr().out)
    assert skipped["status"]=="not shared" and skipped["text"] is None


def test_refused_share_command_exits_one_with_one_line_error(tmp_path):
    import subprocess,sys
    path=tmp_path/"state.json"; save_state(_share_state(),path)
    commands=(
        ["share","daily","--state",str(path),"--hashtags","#one","--hashtags","#two","--hashtags","#three"],
        ["goal","set","80","--state",str(path)],
    )
    for command in commands:
        result=subprocess.run([sys.executable,"-m","engine.cli",*command],capture_output=True,text=True)
        assert result.returncode==1
        assert "Traceback" not in result.stderr
        assert len(result.stderr.strip().splitlines())==1


@pytest.mark.parametrize("mode",["knight","pirate","meme"])
@pytest.mark.parametrize("scope",["daily","weekly"])
@pytest.mark.parametrize("full",[False,True])
def test_share_cards_render_in_all_modes_and_data_states(tmp_path,mode,scope,full):
    from engine.share import build_share
    from graphics.render_card import render_share_daily,render_share_weekly
    state=_share_state(mode) if full else new_state(theme=mode)
    if not full:
        state["player"]["handle"]="@sample"
    day="2026-12-15"; week="2026-W51"
    draft=build_share(state,scope,day=day if scope=="daily" else None,week=week if scope=="weekly" else None)
    output=tmp_path/f"{mode}-{scope}-{full}.png"
    (render_share_daily if scope=="daily" else render_share_weekly)(draft,output)
    from PIL import Image
    with Image.open(output) as image: assert image.size==(1200,675)


def test_share_config_validates_variants_and_character_weights():
    import json
    from pathlib import Path
    import jsonschema
    from engine.share import _config,x_character_count
    cfg=_config(); schema=json.loads((Path(__file__).parents[1]/"skill/schema/share.schema.json").read_text())
    jsonschema.validate(cfg,schema)
    for mode in ("knight","pirate","meme"):
        for outcome in ("gain","flat","loss","milestone"):
            assert sum(row["mode"]==mode and row["outcome"]==outcome for row in cfg["templates"])>=15
    assert x_character_count("Look https://example.com/a") == len("Look ")+23


def test_settings_opt_in_daily_sync_and_custom_hashtags(tmp_path,capsys):
    path=tmp_path/"state.json"; save_state(new_state(),path)
    assert main(["settings","--daily-sync","--daily-sync-at","13:30","--share-hashtag","#XQuest","--state",str(path)])==0
    capsys.readouterr(); state=load_state(path)
    assert state["automation"]["dailySync"]=={"enabled":True,"time":"13:30"}
    assert state["settings"]["share"]["hashtags"]==["#XQuest"]


def test_sync_command_plans_refresh_without_making_network_calls(tmp_path,capsys):
    path=tmp_path/"state.json"; save_state(new_state(),path)
    assert main(["sync","--state",str(path)])==0
    payload=json.loads(capsys.readouterr().out)
    assert payload["plan"]["networkCallsMade"]==0
    assert len(payload["plan"]["reads"])==1


def test_start_records_baseline_and_one_action_starter_quest(tmp_path,capsys):
    path=tmp_path/"new-state.json"
    assert main(["start","--handle","@sample","--player-id","123","--baseline-followers","80","--state",str(path)])==0
    payload=json.loads(capsys.readouterr().out.split("\n",1)[1]); saved=load_state(path)
    assert payload["theme"]=="knight" and payload["goalSuggestions"]
    assert payload["starterMission"]["missionId"]=="answer-question"
    assert saved["dailyRecords"][payload["starterMission"]["id"].split("-starter-")[0].removeprefix("q-")]["missions"][0]["minimum"]==1


def test_schema_v5_migration_adds_share_and_daily_sync_defaults():
    from engine.state import migrate_state
    old=new_state(); old["schemaVersion"]=5; old["gameVersion"]="0.6.1"
    old["automation"].pop("dailySync",None); old["settings"].pop("share",None); old.pop("shareHistory",None)
    migrated=migrate_state(old)
    assert migrated["schemaVersion"]==6
    assert migrated["automation"]["dailySync"]=={"enabled":False,"time":"09:00"}
    assert migrated["settings"]["share"]=={"hashtags":["#BuildInPublic"]}
    assert migrated["shareHistory"]==[]


def test_start_manual_baseline_and_dashboard_share_draft_schema(tmp_path,capsys):
    import jsonschema
    from engine.dashboard import build_payload
    from pathlib import Path
    path=tmp_path/"manual.json"
    assert main(["start","--handle","@sample","--baseline-followers","37","--baseline-source","manual","--state",str(path)])==0
    capsys.readouterr(); state=load_state(path)
    assert state["player"]["baselineSource"]=="manual" and state["snapshots"][-1]["followers"]==37
    payload=build_payload(state)
    payload["shareDraft"]={"text":"A real update #BuildInPublic","alt":"X Quest progress card","imageUrl":"https://example.com/card.png","createdOn":"2026-12-15"}
    schema=json.loads((Path(__file__).parents[1]/"skill/schema/dashboard-payload.schema.json").read_text())
    jsonschema.validate(payload,schema)


def test_skipping_a_prepared_share_marks_that_draft_not_shared():
    from engine.share import build_share,record_share
    state=_share_state()
    draft=build_share(state,"daily",day="2026-12-15")
    record_share(state,draft)
    record_share(state,{"scope":"daily","period":"2026-12-15","createdOn":"2026-12-15"},"not shared")
    assert len(state["shareHistory"])==1
    assert state["shareHistory"][0]["status"]=="not shared"
    assert state["shareHistory"][0]["templateId"] is None
