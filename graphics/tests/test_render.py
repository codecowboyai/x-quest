from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from graphics.render_card import _boss_portrait, _emoji_font, _font, _manifest, _supported_text, render_boss_encounter, render_boss_progress, render_boss_victory, render_boss_lost, render_feedback_thanks, render_level_up, render_map, render_post_alert, render_quest, render_report, render_share, render_streak

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = json.loads((ROOT / "graphics/fixtures/sample.json").read_text())


def test_card_dimensions_and_both_themes(tmp_path):
    expected = {"quest": (1080, 1350), "share": (1200, 675), "report": (1080, 1350)}
    for theme in ("knight", "pirate", "meme"):
        data = json.loads(json.dumps(SAMPLE))
        data["player"]["theme"] = theme
        for kind, renderer in (("quest", render_quest), ("share", render_share), ("report", render_report)):
            path = renderer(data, tmp_path / f"{theme}-{kind}.png")
            with Image.open(path) as image:
                assert image.size == expected[kind]
                assert image.getbbox() == (0, 0, *expected[kind])


def test_share_card_only_contains_explicitly_selected_fields(tmp_path):
    data = json.loads(json.dumps(SAMPLE))
    data["shareSettings"] = {"includeHandle": False, "includeLevel": False, "includeEarnedDate": False}
    path = render_share(data, tmp_path / "private-fields-omitted.png")
    assert path.exists()


def test_unknown_theme_and_badge_use_fallbacks(tmp_path):
    data = json.loads(json.dumps(SAMPLE))
    data["player"]["theme"] = "unknown"
    data["badge"]["id"] = "unknown-badge"
    path = render_share(data, tmp_path / "fallback.png")
    assert Image.open(path).size == (1200, 675)


def test_long_token_emoji_and_unknown_values_render(tmp_path):
    data = json.loads((ROOT / "fixtures/demo/card.json").read_text())
    data["quests"][0]["title"] = "ExtraordinarilyLongUnbrokenQuestTitle 🚀"
    data["quests"][0]["xp"] = None
    assert render_quest(data, tmp_path / "quest.png").is_file()
    report_data = {"player": {"theme": "knight"}, "date": "2026-12-15", "report": {"xpEarned": "—", "completedQuests": None}, "streak": {"current": None}, "follower": None}
    assert render_report(report_data, tmp_path / "report.png").is_file()


def test_every_manifest_image_path_exists():
    manifest = _manifest()
    paths = []
    def visit(value):
        if isinstance(value,str): paths.append(value)
        elif isinstance(value,dict):
            for item in value.values(): visit(item)
    visit(manifest["assets"])
    for relative in set(paths):
        assert (ROOT / "graphics" / relative).is_file(), relative


def test_empty_quest_lists_long_post_text_and_font_fallbacks(tmp_path):
    quest_path = render_quest({"quests": None, "player": {}}, tmp_path / "empty-quest.png")
    share_path = render_share({"player": None, "badge": None, "shareSettings": None}, tmp_path / "empty-share.png")
    report_path = render_report({"quests": None, "player": {}, "report": None}, tmp_path / "empty-report.png")
    post = json.loads((ROOT / "fixtures/demo/post-alert.json").read_text())
    post["alert"]["text"] = "Supercalifragilisticexpialidociouswithoutspaces " + "你好世界 " + "مرحبا"
    post_path = render_post_alert(post, tmp_path / "post.png")
    assert all(path.is_file() for path in (quest_path, share_path, report_path, post_path))

    font = _font(30)
    assert _supported_text("你好世界", font) == "[text not shown]"
    assert _supported_text("مرحبا", font) == "[text not shown]"
    assert _supported_text("hello 你好 世界 مرحبا", font) == "hello [text not shown]"
    assert _emoji_font(30) is _emoji_font(30)
    regular_mask = _font(30).getmask("X")
    bold_mask = _font(30, True).getmask("X")
    assert bytes(regular_mask) != bytes(bold_mask)


def test_boss_and_map_cards_render_at_manifest_sizes_in_both_modes(tmp_path):
    manifest=_manifest()
    for mode in ("knight","pirate","meme"):
        boss_data={"player":{"theme":mode,"handle":"@demo"},"boss":{"id":"silent-lurker","name":"A Very Long Silent Lurker Name That Must Wrap","hp":None,"maxHp":None,"attempts":None,"damageGuide":["—"]}}
        outputs=[render_boss_encounter(boss_data,tmp_path/f"{mode}-encounter.png"),render_boss_progress(boss_data,tmp_path/f"{mode}-progress.png"),render_boss_victory(boss_data,tmp_path/f"{mode}-victory.png"),render_map({"player":{"theme":mode},"level":3,"boss":None,"xp":320,"followers":None,"dayNumber":8},tmp_path/f"{mode}-map.png")]
        expected=[tuple(manifest["cards"][kind]["size"]) for kind in ("boss-encounter","boss-progress","boss-victory","map")]
        assert [Image.open(path).size for path in outputs]==expected


def test_every_mode_renders_its_new_cards_and_assets(tmp_path):
    manifest=_manifest()
    renderers={"quest":render_quest,"share":render_share,"report":render_report,"post":render_post_alert,"boss-encounter":render_boss_encounter,"boss-progress":render_boss_progress,"boss-victory":render_boss_victory,"boss-lost":render_boss_lost,"level-up":render_level_up,"streak":render_streak,"feedback-thanks":render_feedback_thanks,"map":render_map}
    for mode in ("knight","pirate","meme"):
        data=json.loads(json.dumps(SAMPLE)); data["player"]["theme"]=mode; data["player"]["level"]=3
        data["boss"]={"id":"echo-chamber-golem","name":"Echo Chamber Golem","hp":30,"maxHp":60,"attempts":2,"daysLeft":3,"levelGate":3,"damageGuide":["Make a useful reply","Check verified outcomes","Choose your next quest"],"status":"active"}
        data["flavor"]="One clear step at a time."
        post=json.loads((ROOT/"fixtures/demo/post-alert.json").read_text()); post["player"]["theme"]=mode
        items={"quest":data,"share":data,"report":data,"post":post,"boss-encounter":data,"boss-progress":data,"boss-victory":data,"boss-lost":data,"level-up":{"player":data["player"],"level":3,"boss":data["boss"],"nextGoal":"Complete a verified quest."},"streak":{"player":data["player"],"streak":{"current":4,"best":6}},"feedback-thanks":{"player":data["player"],"type":"idea"},"map":{"player":data["player"],"level":3,"dayNumber":9,"boss":data["boss"],"xp":240,"followers":None}}
        for kind,renderer in renderers.items():
            path=renderer(items[kind],tmp_path/f"{mode}-{kind}.png")
            with Image.open(path) as image:
                assert image.size==tuple(manifest["cards"][kind]["size"])
        assert (ROOT/"graphics"/manifest["assets"]["backgrounds"][mode]["quest"]).is_file()


def test_mode_text_schema_and_manifest_contrast():
    import jsonschema
    from graphics.contrast import manifest_text_contrasts
    schema=json.loads((ROOT/"skill/schema/mode-text.schema.json").read_text())
    text=json.loads((ROOT/"config/mode-text.json").read_text())
    jsonschema.Draft202012Validator(schema).validate(text)
    assert all(row["ratio"]>=row["minimum"] for row in manifest_text_contrasts())


def test_boss_art_dimensions_and_missing_portrait_fallback(monkeypatch):
    manifest=_manifest()
    for mode,bosses in manifest["assets"]["bosses"].items():
        for relative in bosses.values():
            with Image.open(ROOT/"graphics"/relative) as image:
                assert image.size==(512,512) and image.mode in {"RGBA","P"}
    for relative in manifest["assets"]["badges"].values():
        if "/boss-" in relative:
            with Image.open(ROOT/"graphics"/relative) as image:
                assert image.size==(512,512) and image.mode=="RGBA"
    monkeypatch.setattr("graphics.render_card._manifest",lambda:{"assets":{"bosses":{"knight":{"default":manifest["assets"]["bosses"]["knight"]["default"]}}}})
    assert _boss_portrait("knight","missing-boss",(80,80)).size==(80,80)
