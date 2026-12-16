import json
from datetime import date, timedelta

import pytest

from engine.dashboard import _stats, build_payload, serialize_payload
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
    assert len(payload["stats"]["activity"]["heatmap"])<=90
    save_state(state,tmp_path/"state.json")
    out=tmp_path/"export.json"
    main(["export","--state",str(tmp_path/"state.json"),"--out",str(out)])
    portable=json.loads(out.read_text())
    assert "usageLog" not in portable and "people" not in portable


def test_dashboard_gallery_covers_modes_empty_full_and_two_viewports(tmp_path):
    from engine.dashboard import render_dashboard_gallery
    page=render_dashboard_gallery(tmp_path/"dashboard-gallery.html").read_text()
    assert page.count("<iframe ")==12
    for mode in ("knight","pirate","meme"):
        assert mode in page
    assert "Mobile" in page and "Desktop" in page
    assert "Full data" in page and "Empty data" in page
    assert "@media(max-width:700px)" in page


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


@pytest.mark.parametrize("baseline,target",[(5,100),(80,1000),(1200,12000),(45000,450000)])
def test_personal_milestones_keep_each_step_within_35_percent_of_average(baseline,target):
    values=milestones(baseline,target,5)
    scale_base=max(10,baseline)
    average=(target/scale_base)**(1/5)
    ratios=[values[0]/scale_base]+[right/left for left,right in zip(values,values[1:])]
    assert values[-1]==target and all(a<b for a,b in zip([baseline,*values[:-1]],values))
    assert all(average*.65-1e-9 <= ratio <= average*1.35+1e-9 for ratio in ratios)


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
        assert all("v0.6.1" in ref for ref in refs), (name,refs)
        assert "v0.5.1" not in text
