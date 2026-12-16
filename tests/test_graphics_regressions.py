from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw

from graphics import render_card as cards
from graphics.contrast import contrast_ratio

ROOT=Path(__file__).resolve().parents[1]


def _unique_assets(paths: list[str], label: str) -> None:
    resolved=[(ROOT/'graphics'/path).read_bytes() for path in paths]
    hashes=[hashlib.sha256(value).hexdigest() for value in resolved]
    assert len(hashes)==len(set(hashes)), f"duplicate {label} assets"


def test_same_kind_assets_are_unique_within_each_mode():
    manifest=json.loads((ROOT/'graphics/assets/manifest.json').read_text())
    for mode in ('knight','pirate','meme'):
        _unique_assets(list(manifest['assets']['modeBadges'][mode].values())+list(manifest['assets']['modeBossBadges'][mode].values()),f'{mode} badges')
        _unique_assets(list(manifest['assets']['modeLevels'][mode].values()),f'{mode} level icons')
        _unique_assets(list(manifest['assets']['bosses'][mode].values()),f'{mode} boss portraits')
    _unique_assets([f"assets/badges/boss-{name}.png" for name in ('silent-lurker','echo-chamber-golem','gatekeeper','algorithm-dragon')], 'default boss badges')


def test_all_meme_extra_awards_have_distinct_manifest_stickers():
    manifest=json.loads((ROOT/'graphics/assets/manifest.json').read_text())
    expected={'touched-grass','main-character-briefly','they-replied','certified-yapper','ghost-busted','mom-liked-it'}
    mapped=manifest['assets']['modeBadges']['meme']
    assert expected <= set(mapped)
    _unique_assets([mapped[key] for key in sorted(expected)],'meme extra award stickers')


def test_meme_accent_is_readable_for_small_text():
    palette=cards._manifest()['palettes']['meme']
    foreground=cards._rgb(palette['accent'])
    for surface in ('bg','panel'):
        assert contrast_ratio(foreground,cards._rgb(palette[surface]))>=4.5


def test_contrast_module_prints_a_table_and_returns_success(capsys):
    from graphics.contrast import main
    assert main()==0
    output=capsys.readouterr().out
    assert 'MODE' in output and 'accent on bg' in output and 'PASS' in output


def test_contrast_module_returns_nonzero_for_a_failing_slot(monkeypatch,capsys):
    import graphics.contrast as contrast
    monkeypatch.setattr(contrast,'manifest_text_contrasts',lambda:[{'mode':'meme','card':'quest','slot':'title','ratio':2.0,'minimum':4.5}])
    assert contrast.main()==1
    assert 'FAIL' in capsys.readouterr().out


def test_none_values_keep_explicit_mode_style(tmp_path):
    images={}
    for mode in ('knight','pirate','meme'):
        path=cards.render_report({'theme':mode,'player':None,'report':None,'streak':None,'follower':None},tmp_path/f'{mode}.png')
        with Image.open(path) as image:
            images[mode]=image.convert('RGB').getpixel((0,0))
    assert images['pirate']!=images['knight']
    assert images['meme']!=images['knight']
    assert cards._theme({'theme':'pirate','player':{'theme':None}}, {})=='pirate'


def test_long_tokens_are_never_cut_mid_word(monkeypatch):
    captured=[]
    monkeypatch.setattr(cards,'_draw_runs',lambda draw,xy,text,font,fill:captured.append(text))
    draw=ImageDraw.Draw(Image.new('RGB',(240,120),'white'))
    cards._text(draw,(0,0),'Supercalifragilisticexpialidocious mission title',cards._font(40),'black',max_width=100,max_lines=2)
    allowed={'Supercalifragilisticexpialidocious','mission','title','…'}
    assert captured
    assert all(set(line.split())<=allowed for line in captured)


def _strings(value):
    if isinstance(value,dict):
        for child in value.values():
            yield from _strings(child)
    elif isinstance(value,list):
        for child in value:
            yield from _strings(child)
    elif isinstance(value,str):
        yield value


def test_mode_and_flavor_copy_denylist():
    texts=[]
    for name in ('mode-text.json','messages.json'):
        texts.extend(_strings(json.loads((ROOT/'config'/name).read_text(encoding='utf-8'))))
    joined='\n'.join(texts)
    slurs=re.compile(r'\b(?:nigg(?:er|a)s?|fagg?ots?|retards?|trann(?:y|ies))\b',re.I)
    player_insult=re.compile(r"\b(?:you(?:'re| are)|your player is|player is)\s+(?:a\s+)?(?:idiot|loser|failure|stupid|lazy|pathetic|useless|trash|dumb|cringe|worthless)\b|\byou suck\b",re.I)
    assert not slurs.search(joined)
    assert not player_insult.search(joined)
    handles={handle.casefold() for handle in re.findall(r'(?<![\w])@[A-Za-z0-9_]{1,15}',joined)}
    assert handles <= {'@anozerov'}
    real_templates=re.compile(r'\b(?:Pepe|Wojak|Doge|Drake|Distracted Boyfriend|Woman Yelling at a Cat|This Is Fine|Success Kid|Hide the Pain Harold|Mocking SpongeBob|Grumpy Cat|Bad Luck Brian|Trollface)\b',re.I)
    assert not real_templates.search(joined)
