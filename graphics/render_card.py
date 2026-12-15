"""Render quest, share, report, and public-post alert cards from JSON. No network."""

from __future__ import annotations

import argparse
from functools import lru_cache
import json
from pathlib import Path
import sys
import warnings

from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageStat

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "graphics/assets/manifest.json"


@lru_cache(maxsize=1)
def _manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def _rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))


@lru_cache(maxsize=64)
def _font(size: int, bold: bool = False):
    manifest = _manifest()
    font_path = ROOT / "graphics" / manifest["fonts"]["body"]
    try:
        font = ImageFont.truetype(str(font_path), size=size)
        if bold:
            _set_bold(font)
        font._xquest_bold = bold
        return font
    except OSError as exc:
        raise RuntimeError(f"Required bundled font is missing: {font_path}") from exc


@lru_cache(maxsize=32)
def _emoji_font(size: int):
    path = ROOT / "graphics" / _manifest()["fonts"]["emoji"]
    return ImageFont.truetype(str(path), size=size)


def _set_bold(font) -> None:
    try:
        axes = font.get_variation_axes()
        values = [axis["default"] for axis in axes]
        for index, axis in enumerate(axes):
            name = axis.get("name", "")
            if isinstance(name, bytes):
                name = name.decode("utf-8", errors="ignore")
            if name.casefold() == "weight":
                values[index] = min(axis["maximum"], max(axis["minimum"], 700))
        font.set_variation_by_axes(values)
    except (AttributeError, OSError, ValueError):
        pass


def _is_emoji(char: str) -> bool:
    point = ord(char)
    return (0x1F000 <= point <= 0x1FAFF or 0x2600 <= point <= 0x27FF
            or point in {0x200D, 0xFE0E, 0xFE0F})


@lru_cache(maxsize=16)
def _missing_glyph_mask(font_path: str, size: int, bold: bool = False) -> bytes:
    font = ImageFont.truetype(font_path, size=size)
    if bold:
        _set_bold(font)
    return bytes(font.getmask("\U0010FFFF"))


def _supported_text(text: str, font) -> str:
    """Mark unsupported text runs instead of drawing tofu boxes or hiding content."""
    result = []
    primary_path = str(ROOT / "graphics" / _manifest()["fonts"]["body"])
    missing_run = False
    def flush_missing():
        nonlocal missing_run
        if missing_run:
            previous = next((value for value in reversed(result) if value.strip()), None)
            if previous != "[text not shown]":
                result.append("[text not shown]")
            missing_run = False
    for char in text:
        if char.isspace():
            flush_missing()
            result.append(char)
            continue
        if ord(char) in {0x200D, 0xFE0E, 0xFE0F}:
            result.append(char)
            continue
        try:
            if _is_emoji(char):
                emoji_font = _emoji_font(font.size)
                emoji_path = str(ROOT / "graphics" / _manifest()["fonts"]["emoji"])
                supported = bytes(emoji_font.getmask(char)) != _missing_glyph_mask(emoji_path, font.size)
            else:
                supported = bytes(font.getmask(char)) != _missing_glyph_mask(primary_path, font.size, getattr(font, "_xquest_bold", False))
            if supported:
                flush_missing()
                result.append(char)
            else:
                missing_run = True
        except (OSError, UnicodeError, ValueError):
            missing_run = True
    flush_missing()
    return " ".join("".join(result).split())


def _draw_runs(draw, xy, text, font, fill):
    x, y = xy
    run = ""
    current_emoji = None
    for char in text:
        is_emoji = _is_emoji(char)
        if current_emoji is not None and is_emoji != current_emoji:
            selected = _emoji_font(font.size) if current_emoji else font
            draw.text((x, y), run, font=selected, fill=fill, stroke_width=1 if getattr(font, "_xquest_bold", False) else 0)
            x += draw.textbbox((0, 0), run, font=selected)[2]
            run = ""
        run += char
        current_emoji = is_emoji
    if run:
        selected = _emoji_font(font.size) if current_emoji else font
        draw.text((x, y), run, font=selected, fill=fill, stroke_width=1 if getattr(font, "_xquest_bold", False) else 0)


def _measure(draw, text, font):
    total = 0
    run = ""
    current_emoji = None
    for char in text:
        is_emoji = _is_emoji(char)
        if current_emoji is not None and is_emoji != current_emoji:
            selected = _emoji_font(font.size) if current_emoji else font
            total += draw.textbbox((0, 0), run, font=selected)[2]
            run = ""
        run += char
        current_emoji = is_emoji
    if run:
        selected = _emoji_font(font.size) if current_emoji else font
        total += draw.textbbox((0, 0), run, font=selected)[2]
    return total


def _text(draw, xy, text, font, fill, max_width=None, max_lines=2, spacing=6):
    text = str(text) if text not in (None, "") else "—"
    text = _supported_text(text, font).strip() or "—"
    if max_width is None:
        _draw_runs(draw, xy, text, font, fill)
        return
    words = text.split()
    selected_font = font
    def wrap(active_font):
        result, line = [], ""
        for original in words:
            pieces = [original]
            if _measure(draw, original, active_font) > max_width:
                pieces = []
                chunk = ""
                for char in original:
                    if chunk and _measure(draw, chunk + char, active_font) > max_width:
                        pieces.append(chunk)
                        chunk = char
                    else:
                        chunk += char
                if chunk:
                    pieces.append(chunk)
            for word in pieces:
                trial = f"{line} {word}".strip()
                if _measure(draw, trial, active_font) <= max_width or not line:
                    line = trial
                else:
                    result.append(line)
                    line = word
        if line:
            result.append(line)
        return result
    lines = wrap(selected_font)
    while len(lines) > max_lines and getattr(selected_font, "size", 14) > 14:
        selected_font = _font(selected_font.size - 2, getattr(font, "_xquest_bold", False))
        lines = wrap(selected_font)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        tail = lines[-1]
        while tail and _measure(draw, tail + "…", selected_font) > max_width:
            tail = tail[:-1]
        lines[-1] = tail.rstrip() + "…"
    y = xy[1]
    for content in lines:
        _draw_runs(draw, (xy[0], y), content, selected_font, fill)
        box = draw.textbbox((xy[0], y), content, font=selected_font)
        y = box[3] + spacing


def _canvas(card_type: str, theme_name: str):
    manifest = _manifest()
    theme_name = theme_name if theme_name in manifest["palettes"] else "knight"
    palette = {key: _rgb(value) if key != "rarity" else {k: _rgb(v) for k, v in value.items()} for key, value in manifest["palettes"][theme_name].items()}
    width, height = manifest["cards"][card_type]["size"]
    scale = 2
    background_rel = manifest["assets"]["backgrounds"][theme_name][card_type]
    background_path = ROOT / "graphics" / background_rel
    if background_path.exists():
        background = Image.open(background_path).convert("RGB").resize((width * scale, height * scale))
    else:
        background = Image.new("RGB", (width * scale, height * scale), palette["bg"])
        if not background_path.exists():
            warnings.warn(f"Missing background {background_path}; using a solid fallback.", RuntimeWarning)
    # Add restrained geometric accents so cards remain legible with missing art.
    draw = ImageDraw.Draw(background, "RGBA")
    draw.ellipse((width * scale - 320, -220, width * scale + 200, 300), outline=(*palette["accent"], 48), width=5)
    draw.ellipse((width * scale - 280, -180, width * scale + 160, 260), outline=(*palette["accent"], 30), width=4)
    return background, draw, palette, manifest["cards"][card_type]["boxes"], scale, manifest


def _subtitle_color(image: Image.Image, box: tuple[int, int, int, int], scale: int, palette: dict) -> tuple[int, int, int]:
    """Choose readable subtitle ink from the actual art below its manifest slot."""
    x, y, width, height = box
    crop = image.convert("RGB").crop((x * scale, y * scale, (x + width) * scale, (y + height) * scale))
    red, green, blue = ImageStat.Stat(crop).mean
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    return palette["bg"] if luminance > 145 else palette["text"]


def _panel(draw, box, palette, scale, radius=22):
    x, y, w, h = box
    draw.rounded_rectangle((x*scale, y*scale, (x+w)*scale, (y+h)*scale), radius=radius*scale, fill=(*palette["panel"], 236), outline=(*palette["accent"], 65), width=2*scale)


def _optional_number(value, *, signed=False):
    if value is None or value == "—" or value == "":
        return "—"
    try:
        number = int(value)
    except (TypeError, ValueError):
        return "—"
    return f"{number:+,}" if signed else f"{number:,}"


def _finish(image: Image.Image, out: str | Path, target_size: tuple[int, int]) -> Path:
    path = Path(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    image = image.resize(target_size, Image.Resampling.LANCZOS)
    image.save(path, "PNG", optimize=True)
    return path


def render_quest(data: dict, out: str | Path) -> Path:
    player = data.get("player") or {}
    image, draw, p, _, s, manifest = _canvas("quest", player.get("theme", "knight"))
    width, height = manifest["cards"]["quest"]["size"]
    quests = data.get("quests") or []
    if not isinstance(quests, list):
        quests = []
    quests = [row for row in quests if isinstance(row, dict)]
    quest = next((row for row in quests if row.get("status") != "verified"), quests[0] if quests else {})
    cleared = quest.get("status") == "verified"
    accent, success, text, muted = p["accent"], p["success"], p["text"], p["muted"]
    gold = (255, 211, 120) if player.get("theme") == "knight" else (255, 196, 112)

    # Rich atmospheric glow behind the conversation token.
    glow = Image.new("RGBA", image.size, (0,0,0,0))
    gd = ImageDraw.Draw(glow)
    cx, cy = 850*s, 340*s
    gd.ellipse((cx-230*s,cy-230*s,cx+230*s,cy+230*s),fill=(*accent,50))
    gd.ellipse((cx-150*s,cy-150*s,cx+150*s,cy+150*s),fill=(*success,35))
    glow=glow.filter(ImageFilter.GaussianBlur(68*s))
    image=image.convert("RGBA");image.alpha_composite(glow);draw=ImageDraw.Draw(image,"RGBA")

    # Brand and date occupy one compact row.
    draw.rounded_rectangle((64*s,62*s,112*s,110*s),radius=15*s,fill=(*accent,255))
    _text(draw,(74*s,75*s),"XQ",_font(17*s,True),p["bg"])
    _text(draw,(129*s,67*s),"X QUEST",_font(19*s,True),text)
    _text(draw,(129*s,91*s),"DAILY MISSION",_font(15*s,True),muted)
    raw_date=str(data.get("date","TODAY"))
    try:
        from datetime import date as _date
        date_label=_date.fromisoformat(raw_date).strftime("%a  ·  %b %-d").upper()
    except (ValueError,TypeError): date_label=raw_date.upper()
    draw.rounded_rectangle((742*s,66*s,1016*s,112*s),radius=22*s,fill=(*p["panel"],225),outline=(*accent,95),width=1*s)
    _text(draw,(763*s,80*s),date_label,_font(15*s,True),text)

    # Oversized quest type, title and orbital conversation illustration.
    draw.rounded_rectangle((66*s,156*s,260*s,202*s),radius=20*s,fill=(*p["panel"],245),outline=(*accent,180),width=2*s)
    _text(draw,(84*s,170*s),"TODAY’S QUEST",_font(18*s,True),text,max_width=166*s,max_lines=1)
    title=quest.get("title","One good move beats ten noisy ones.")
    _text(draw,(66*s,216*s),title,_font(54*s,True),text,max_width=675*s,max_lines=3,spacing=8*s)
    brief=quest.get("brief","A useful action, a clear win, then back to your day.")
    _text(draw,(70*s,414*s),brief,_font(25*s),muted,max_width=630*s,max_lines=3,spacing=9*s)

    # A luminous speech token gives this a game identity without retro UI chrome.
    rings=Image.new("RGBA",image.size,(0,0,0,0));rd=ImageDraw.Draw(rings)
    for radius,alpha,width_px in ((176,38,2),(148,70,2),(116,80,1)):
        rd.ellipse(((cx-radius*s),(cy-radius*s),(cx+radius*s),(cy+radius*s)),outline=(*accent,alpha),width=width_px*s)
    for angle in range(0,360,45):
        import math
        rad=math.radians(angle); px=cx+176*s*math.cos(rad);py=cy+176*s*math.sin(rad)
        rd.ellipse((px-4*s,py-4*s,px+4*s,py+4*s),fill=(*(success if angle%90 else accent),230))
    image.alpha_composite(rings);draw=ImageDraw.Draw(image,"RGBA")
    bubble_box=(cx-92*s,cy-72*s,cx+92*s,cy+66*s)
    draw.rounded_rectangle(bubble_box,radius=34*s,fill=(226,255,250,245),outline=(*accent,255),width=3*s)
    draw.polygon(((cx-38*s,cy+55*s),(cx-64*s,cy+95*s),(cx+2*s,cy+64*s)),fill=(226,255,250,245))
    for idx,dx in enumerate((-35,0,35)):
        rr=10*s if idx==1 else 8*s
        draw.ellipse((cx+dx-rr,cy-rr,cx+dx+rr,cy+rr),fill=(*p["bg"],255))
    draw.ellipse((cx+55*s,cy-111*s,cx+69*s,cy-97*s),fill=(*gold,255))

    # One clear coaching note, then a bold, verifiable checkpoint.
    draw.rounded_rectangle((66*s,552*s,1014*s,710*s),radius=23*s,fill=(*p["panel"],235),outline=(*accent,78),width=2*s)
    draw.rounded_rectangle((87*s,574*s,130*s,617*s),radius=11*s,fill=(*accent,35))
    draw.line((99*s,603*s,117*s,585*s),fill=(*accent,255),width=3*s)
    draw.line((109*s,585*s,117*s,585*s,117*s,593*s),fill=(*accent,255),width=3*s,joint="curve")
    _text(draw,(147*s,579*s),"WHY THIS FITS",_font(19*s,True),accent)
    why=quest.get("whyItFits","A useful contribution helps you build real conversations.")
    _text(draw,(87*s,630*s),why,_font(25*s),text,max_width=875*s,max_lines=2,spacing=8*s)

    # Checkpoint panel uses green to signal a real completion condition.
    draw.rounded_rectangle((66*s,728*s,1014*s,917*s),radius=23*s,fill=(10,26,32,239),outline=(*success,115),width=2*s)
    draw.rounded_rectangle((88*s,750*s,136*s,798*s),radius=13*s,fill=(*success,35),outline=(*success,100),width=1*s)
    draw.line((100*s,773*s,109*s,783*s,125*s,761*s),fill=(*success,255),width=4*s,joint="curve")
    _text(draw,(154*s,756*s),"CHECKPOINT",_font(19*s,True),success)
    win=quest.get("winCondition","The relevant public activity appears in a verified sync.")
    _text(draw,(88*s,815*s),win,_font(26*s,True),text,max_width=880*s,max_lines=3,spacing=8*s)

    # Bright reward footer acts as a satisfying payoff and closes the composition.
    reward_colors=((255,190,108),(255,128,139))
    reward_tile=Image.new("RGBA",(948*s,246*s),(0,0,0,0)); rd=ImageDraw.Draw(reward_tile)
    for yy in range(246*s):
        t=yy/max(1,246*s-1)
        color=tuple(round(reward_colors[0][i]*(1-t)+reward_colors[1][i]*t) for i in range(3))
        rd.line((0,yy,948*s,yy),fill=(*color,255))
    mask=Image.new("L",reward_tile.size,0);ImageDraw.Draw(mask).rounded_rectangle((0,0,948*s-1,228*s-1),radius=26*s,fill=255)
    image.alpha_composite(Image.composite(reward_tile,Image.new("RGBA",reward_tile.size,(0,0,0,0)),mask),(66*s,939*s))
    draw=ImageDraw.Draw(image,"RGBA")
    xp_value = _optional_number(quest.get("xp"))
    xp_label = f"+{xp_value} XP" if xp_value != "—" else "— XP"
    pace=str(quest.get("effort") or "15–20")
    _text(draw,(100*s,967*s),"VERIFIED REWARD",_font(19*s,True),(30,24,34))
    _text(draw,(98*s,1010*s),xp_label,_font(65*s,True),(30,24,34))
    _text(draw,(100*s,1092*s),"GOOD CONVERSATIONS > GRINDING",_font(17*s,True),(58,39,45))
    draw.rounded_rectangle((676*s,963*s,985*s,1161*s),radius=20*s,fill=(15,25,39,235),outline=(255,255,255,82),width=1*s)
    _text(draw,(704*s,982*s),"TIME BUDGET",_font(16*s,True),muted)
    _text(draw,(704*s,1022*s),f"{pace}",_font(40*s,True),text)
    _text(draw,(704*s,1074*s),"MINUTES  ·  YOUR PACE",_font(15*s,True),muted)
    if data.get("flavor"):
        flavor_box=manifest["cards"]["quest"]["boxes"]["flavor"]
        fx,fy,fw,fh=flavor_box
        _text(draw,(fx*s,fy*s),data["flavor"],_font(20*s,True),_subtitle_color(image,flavor_box,s,p),max_width=fw*s,max_lines=2,spacing=3*s)
    # Tiny playful sign-off, never louder than the mission itself.
    signoff="NICELY DONE. THE FEED CAN FEND FOR ITSELF." if cleared else "DO THE HUMAN THING. LET THE FEED COPE."
    _text(draw,(68*s,1244*s),signoff,_font(16*s,True),muted)
    _text(draw,(790*s,1244*s),"X QUEST  ·  OPEN SOURCE",_font(15*s,True),muted)
    return _finish(image,out,tuple(manifest["cards"]["quest"]["size"]))


def render_post_alert(data: dict, out: str | Path) -> Path:
    """Render an opt-in, public-post opportunity card; it never sends a reply."""
    player = data.get("player") or {}
    image, draw, p, _, s, manifest = _canvas("post", player.get("theme", "knight"))
    alert = data.get("alert") or data
    accent, success, text, muted = p["accent"], p["success"], p["text"], p["muted"]
    date_text = str(alert.get("createdAt", data.get("date", "")))[:10]
    try:
        from datetime import date as _date, datetime as _datetime
        from zoneinfo import ZoneInfo
        stamp = _datetime.fromisoformat(str(alert["createdAt"]).replace("Z", "+00:00"))
        zone_name = player.get("timeZone", "UTC")
        stamp = stamp.astimezone(ZoneInfo(zone_name))
        date_text = f"{stamp.strftime('%b %d').replace(' 0', ' ')}  ·  {stamp.strftime('%I:%M %p').lstrip('0')} {stamp.tzname()}".upper()
    except (ValueError, TypeError, KeyError, OSError):
        try:
            from datetime import date as _date
            date_text = _date.fromisoformat(date_text).strftime("%b %d").replace(" 0", " ").upper()
        except (ValueError, TypeError):
            pass

    draw.rounded_rectangle((64*s,62*s,112*s,110*s),radius=15*s,fill=(*accent,255))
    _text(draw,(74*s,75*s),"XQ",_font(17*s,True),p["bg"])
    _text(draw,(129*s,67*s),"X QUEST",_font(19*s,True),text)
    _text(draw,(129*s,91*s),"CONVERSATION RADAR",_font(15*s,True),muted)
    draw.rounded_rectangle((786*s,66*s,1016*s,112*s),radius=22*s,fill=(*p["panel"],235),outline=(*success,115),width=2*s)
    _text(draw,(808*s,80*s),"NEW SIGNAL",_font(16*s,True),success)

    draw.rounded_rectangle((66*s,151*s,392*s,198*s),radius=20*s,fill=(*accent,25),outline=(*accent,100),width=1*s)
    _text(draw,(83*s,165*s),"POSSIBLE CONVERSATION",_font(16*s,True),accent)

    author_name=str(alert.get("authorName", "A creator you follow"))[:80]
    handle=str(alert.get("authorHandle", "@author"))[:64]
    avatar=author_name.strip()[:1].upper() or "@"
    draw.ellipse((68*s,225*s,132*s,289*s),fill=(*accent,255))
    _text(draw,(88*s,238*s),avatar,_font(26*s,True),p["bg"])
    _text(draw,(154*s,226*s),author_name,_font(24*s,True),text,max_width=660*s,max_lines=1)
    _text(draw,(154*s,260*s),handle,_font(19*s),muted,max_width=600*s,max_lines=1)
    topic=str(alert.get("topic", "Your topics"))[:48]
    draw.rounded_rectangle((790*s,235*s,1012*s,279*s),radius=20*s,fill=(18,31,46,255),outline=(*accent,85),width=1*s)
    _text(draw,(808*s,248*s),topic.upper(),_font(13*s,True),accent,max_width=184*s,max_lines=1)

    # The post itself is the visual centerpiece; preserve its public wording as evidence.
    draw.rounded_rectangle((66*s,318*s,1014*s,685*s),radius=27*s,fill=(17,31,47,246),outline=(184,210,230,50),width=2*s)
    _text(draw,(91*s,340*s),"“",_font(72*s,True),accent)
    post_text=str(alert.get("text", ""))[:1000]
    _text(draw,(102*s,394*s),post_text,_font(30*s),text,max_width=850*s,max_lines=7,spacing=11*s)
    draw.line((100*s,625*s,980*s,625*s),fill=(184,210,230,42),width=1*s)
    _text(draw,(102*s,641*s),f"PUBLIC POST  ·  {date_text}",_font(16*s,True),muted)

    draw.rounded_rectangle((66*s,717*s,1014*s,872*s),radius=22*s,fill=(*p["panel"],238),outline=(*accent,80),width=1*s)
    _text(draw,(91*s,740*s),"WHY IT MAY FIT",_font(18*s,True),accent)
    why=str(alert.get("whyRelevant", ""))[:260]
    _text(draw,(91*s,779*s),why,_font(24*s),text,max_width=886*s,max_lines=2,spacing=8*s)

    draw.rounded_rectangle((66*s,896*s,1014*s,1118*s),radius=22*s,fill=(10,26,32,239),outline=(*success,95),width=2*s)
    _text(draw,(91*s,919*s),"IF YOU WANT TO JOIN IN",_font(18*s,True),success)
    angle=str(alert.get("suggestedAngle", ""))[:320]
    _text(draw,(91*s,962*s),angle,_font(25*s,True),text,max_width=886*s,max_lines=3,spacing=9*s)

    # Card preview is visual; the Bot message should attach the verified clickable post URL.
    draw.rounded_rectangle((66*s,1144*s,1014*s,1233*s),radius=24*s,fill=(*accent,255))
    draw.ellipse((91*s,1165*s,133*s,1207*s),fill=(*p["bg"],255))
    draw.line((106*s,1186*s,119*s,1186*s),fill=(*accent,255),width=3*s)
    draw.line((114*s,1180*s,120*s,1186*s,114*s,1192*s),fill=(*accent,255),width=3*s)
    _text(draw,(153*s,1170*s),"OPEN THE THREAD ON X",_font(21*s,True),p["bg"])
    _text(draw,(68*s,1263*s),"A conversation idea, not homework. No reply was sent.",_font(16*s,True),muted)
    _text(draw,(790*s,1263*s),"X QUEST  ·  PUBLIC SIGNAL",_font(13*s,True),muted)
    return _finish(image,out,tuple(manifest["cards"]["post"]["size"]))


def render_share(data: dict, out: str | Path) -> Path:
    player=data.get("player") or {}
    image, draw, p, b, s, manifest = _canvas("share", player.get("theme", "knight"))
    badge=data.get("badge") or {};badge_id=badge.get("id","default")
    if badge_id not in manifest["badgeMappings"]:
        warnings.warn(f"Unknown badge {badge_id}; using the default mapping.",RuntimeWarning)
    mapping=manifest["badgeMappings"].get(badge_id,manifest["badgeMappings"]["default"])
    badge_path=ROOT/"graphics"/mapping["art"]
    x,y,w,h=b["badge"]
    draw.rounded_rectangle((x*s,y*s,(x+w)*s,(y+h)*s),radius=30*s,fill=(*p["panel"],235),outline=(*p["accent"],80),width=2*s)
    glow=Image.new("RGBA",image.size,(0,0,0,0));glow_draw=ImageDraw.Draw(glow)
    glow_draw.ellipse(((x+38)*s,(y+90)*s,(x+w-38)*s,(y+h-90)*s),fill=(*p["accent"],34))
    glow=glow.filter(ImageFilter.GaussianBlur(28*s));image=image.convert("RGBA");image.alpha_composite(glow);draw=ImageDraw.Draw(image,"RGBA")
    if badge_path.exists():
        icon=Image.open(badge_path).convert("RGBA").resize((230*s,230*s),Image.Resampling.LANCZOS)
        image.alpha_composite(icon,(int((x+(w-230)/2)*s),int((y+(h-230)/2)*s))) if image.mode=="RGBA" else image.paste(icon,(int((x+(w-230)/2)*s),int((y+(h-230)/2)*s)),icon)
        draw=ImageDraw.Draw(image,"RGBA")
    else:
        warnings.warn(f"Missing badge art {badge_path}; drawing a generic badge.",RuntimeWarning)
        draw.regular_polygon((int((x+w/2)*s),int((y+h/2)*s),95*s),n_sides=6,rotation=30,fill=(*p["accent"],255))
    color=p["rarity"].get(badge.get("rarity",mapping["rarity"]),p["accent"])
    _text(draw,(b["title"][0]*s,b["title"][1]*s),badge.get("name",mapping["title"]),_font(46*s,True),p["text"],max_width=b["title"][2]*s,max_lines=2)
    _text(draw,(b["description"][0]*s,b["description"][1]*s),badge.get("description","A verified milestone."),_font(23*s),p["muted"],max_width=b["description"][2]*s,max_lines=3)
    settings=data.get("shareSettings") or {}
    if settings.get("includeHandle") and player.get("handle"):
        _text(draw,(b["handle"][0]*s,b["handle"][1]*s),player["handle"],_font(22*s,True),color,max_width=b["handle"][2]*s,max_lines=1)
    if settings.get("includeLevel"):
        _text(draw,(b["level"][0]*s,b["level"][1]*s),f"LEVEL {player.get('level',1)}",_font(21*s,True),p["text"],max_width=b["level"][2]*s,max_lines=1)
    if settings.get("includeEarnedDate"):
        _text(draw,(b["earned"][0]*s,b["earned"][1]*s),f"EARNED {badge.get('earnedAt','—')}",_font(15*s,True),p["muted"],max_width=b["earned"][2]*s,max_lines=1)
    _text(draw,(b["footer"][0]*s,b["footer"][1]*s),"X QUEST  ·  OPEN SOURCE",_font(15*s,True),p["muted"])
    return _finish(image,out,tuple(manifest["cards"]["share"]["size"]))


def render_report(data: dict, out: str | Path) -> Path:
    player = data.get("player") or {}
    image, draw, p, b, s, manifest = _canvas("report", player.get("theme", "knight"))
    _text(draw,(b["title"][0]*s,b["title"][1]*s),"EVENING REPORT",_font(42*s,True),p["text"])
    _text(draw,(b["date"][0]*s,b["date"][1]*s),data.get("date","—"),_font(18*s,True),p["muted"])
    _panel(draw,b["hero"],p,s);x,y,w,h=b["hero"]
    report=data.get("report") or {}
    xp_value = _optional_number(report.get("xpEarned"))
    xp_label = f"+{xp_value} XP" if xp_value != "—" else "— XP"
    _text(draw,((x+30)*s,(y+31)*s),xp_label,_font(50*s,True),p["accent"])
    completed_value = _optional_number(report.get("completedQuests"))
    completed_label = f"{completed_value} quest{'s' if completed_value != '1' else ''} verified" if completed_value != "—" else "— quests verified"
    _text(draw,((x+30)*s,(y+105)*s),completed_label,_font(23*s,True),p["text"])
    _text(draw,((x+30)*s,(y+154)*s),"Verified activity earns rewards; follower change is not attributed to a quest.",_font(16*s),p["muted"],max_width=(w-60)*s,max_lines=2)
    follower_change = (data.get("follower") or {}).get("change")
    follower_label = f"{follower_change:+,}" if isinstance(follower_change, int) else "—"
    streak_data = data.get("streak") or {}
    streak_value = _optional_number(streak_data.get("current"))
    for key,label,value in (("streak","STREAK",streak_value),("follower","FOLLOWER CHANGE",follower_label)):
        _panel(draw,b[key],p,s);x,y,w,h=b[key];_text(draw,(x*s+24*s,y*s+17*s),label,_font(14*s,True),p["muted"]);_text(draw,(x*s+24*s,y*s+45*s),str(value),_font(27*s,True),p["accent"])
    badge=data.get("badge")
    if badge:
        _panel(draw,b["badge"],p,s);x,y,w,h=b["badge"]
        _text(draw,((x+28)*s,(y+24)*s),f"BADGE UNLOCKED  ·  {badge.get('name','Achievement')}",_font(22*s,True),p["accent"],max_width=(w-55)*s,max_lines=1)
        _text(draw,((x+28)*s,(y+70)*s),badge.get("description","Verified milestone"),_font(16*s),p["text"],max_width=(w-55)*s,max_lines=3)
    _panel(draw,b["summary"],p,s);x,y,w,h=b["summary"]
    _text(draw,((x+28)*s,(y+25)*s),"TODAY’S NOTES",_font(15*s,True),p["accent"])
    quests = data.get("quests") or []
    if not isinstance(quests, list):
        quests = []
    notes=[q.get("title","Quest") for q in quests[:3] if isinstance(q, dict) and q.get("status")=="verified"]
    body="\n".join(f"• {q}" for q in notes) or "No quest verified today; pending or unavailable evidence remains open."
    _text(draw,((x+28)*s,(y+64)*s),body,_font(17*s),p["text"],max_width=(w-56)*s,max_lines=6,spacing=12)
    best=report.get("bestReply")
    if best:
        _text(draw,((x+28)*s,(y+170)*s),f"Evidence note: {best}",_font(14*s),p["muted"],max_width=(w-56)*s,max_lines=3)
    if data.get("flavor"):
        flavor_box=b["flavor"]
        fx,fy,fw,fh=flavor_box
        _text(draw,(fx*s,fy*s),data["flavor"],_font(20*s,True),_subtitle_color(image,flavor_box,s,p),max_width=fw*s,max_lines=2,spacing=3*s)
    _text(draw,(b["footer"][0]*s,b["footer"][1]*s),"X QUEST  ·  OPEN DASHBOARD",_font(15*s,True),p["muted"])
    return _finish(image,out,tuple(_manifest()["cards"]["report"]["size"]))


def _boss_portrait(mode: str, boss_id: str, size: tuple[int, int]) -> Image.Image:
    paths = _manifest()["assets"]["bosses"].get(mode, {})
    path = ROOT / "graphics" / paths.get(boss_id, paths.get("default", ""))
    if not path.is_file():
        path = ROOT / "graphics" / paths.get("default", "")
    try:
        return Image.open(path).convert("RGBA").resize(size, Image.Resampling.LANCZOS)
    except (OSError, ValueError):
        return Image.new("RGBA", size, (0, 0, 0, 0))


def _render_boss_card(data: dict, out: str | Path, *, progress: bool = False) -> Path:
    player = data.get("player") if isinstance(data.get("player"), dict) else {}
    boss = data.get("boss") if isinstance(data.get("boss"), dict) else {}
    kind = "boss-progress" if progress else "boss-encounter"
    image, draw, p, boxes, s, manifest = _canvas(kind, player.get("theme", "knight"))
    box = lambda name: boxes[name]
    def put(name, value, size=24, color=None, max_lines=1):
        x,y,w,h=box(name); _text(draw,(x*s,y*s),value,_font(size*s),color or p["text"],w*s,max_lines=max_lines,spacing=4*s)
    title = "BOSS PROGRESS" if progress else "BOSS ENCOUNTER"
    put("header", title, 19, p["accent"])
    boss_id = str(boss.get("id", "default"))
    portrait_box=box("portrait")
    portrait=_boss_portrait(player.get("theme","knight"),boss_id,(portrait_box[2]*s,portrait_box[3]*s))
    image.paste(portrait,(portrait_box[0]*s,portrait_box[1]*s),portrait)
    draw=ImageDraw.Draw(image,"RGBA")
    name=boss.get("name") or "—"
    put("name",name,38,p["text"])
    put("level",f"LEVEL GATE {boss.get('levelGate') if boss.get('levelGate') is not None else '—'}",18,p["muted"])
    hp=boss.get("hp"); maximum=boss.get("maxHp")
    hp_text=f"HP  {hp if isinstance(hp,int) else '—'} / {maximum if isinstance(maximum,int) else '—'}"
    put("hp-label",hp_text,20,p["text"])
    bar=box("hp-bar"); x,y,w,h=[v*s for v in bar]
    draw.rounded_rectangle((x,y,x+w,y+h),radius=h//2,fill=(*p["panel"],255))
    if isinstance(hp,int) and isinstance(maximum,int) and maximum>0:
        fill=max(0,min(w,int(w*hp/maximum)))
        if fill: draw.rounded_rectangle((x,y,x+fill,y+h),radius=h//2,fill=(*p["accent"],255))
    put("days",f"DAYS LEFT  {boss.get('daysLeft') if boss.get('daysLeft') is not None else '—'}",18,p["muted"])
    put("attempt",f"ATTEMPT  {boss.get('attempts') if boss.get('attempts') is not None else '—'}",18,p["muted"])
    put("damage-heading","HOW TO DEAL DAMAGE",19,p["accent"])
    tips=boss.get("damageGuide") if isinstance(boss.get("damageGuide"),list) else []
    for i in range(3):
        key=f"damage-{i+1}"
        if key in boxes: put(key,tips[i] if i<len(tips) else "—",18,p["text"] if i<len(tips) else p["muted"],max_lines=2)
    if progress:
        put("log-heading","TODAY'S DAMAGE",16,p["accent"])
        logs=boss.get("todayDamage") if isinstance(boss.get("todayDamage"),list) else []
        put("log"," · ".join(str(row) for row in logs[:5]) if logs else "—",15,p["muted"],max_lines=2)
    if data.get("flavor"):
        put("flavor",data["flavor"],18,_subtitle_color(image,box("flavor"),s,p),max_lines=2)
    put("footer","X Quest · progress is based on verified evidence",14,p["muted"])
    return _finish(image,out,tuple(manifest["cards"][kind]["size"]))


def render_boss_encounter(data: dict, out: str | Path) -> Path:
    return _render_boss_card(data,out)


def render_boss_progress(data: dict, out: str | Path) -> Path:
    return _render_boss_card(data,out,progress=True)


def render_boss_victory(data: dict, out: str | Path) -> Path:
    player=data.get("player") if isinstance(data.get("player"),dict) else {}
    boss=data.get("boss") if isinstance(data.get("boss"),dict) else {}
    image,draw,p,boxes,s,manifest=_canvas("boss-victory",player.get("theme","knight"))
    def put(name,value,size=25,color=None):
        x,y,w,h=boxes[name]; _text(draw,(x*s,y*s),value,_font(size*s),color or p["text"],w*s,max_lines=2)
    bx,by,bw,bh=boxes["badge"]
    badge_path=ROOT/"graphics"/manifest["assets"]["badges"].get(f"boss-{boss.get('id','')}",manifest["assets"]["badges"]["default"])
    try:
        badge=Image.open(badge_path).convert("RGBA").resize((bw*s,bh*s),Image.Resampling.LANCZOS); image.paste(badge,(bx*s,by*s),badge)
    except OSError: pass
    draw=ImageDraw.Draw(image,"RGBA")
    put("headline","BOSS DEFEATED",34,p["accent"])
    put("name",boss.get("name") or "—",27)
    put("level",f"Level {boss.get('levelUnlocked') if boss.get('levelUnlocked') is not None else '—'} unlocked",24,p["success"])
    put("handle",player.get("handle") or "—",20,p["muted"])
    put("date",boss.get("wonOn") or "—",20,p["muted"])
    put("days",f"{boss.get('daysTaken') if boss.get('daysTaken') is not None else '—'} days taken",20,p["muted"])
    if data.get("flavor"):
        put("flavor",data["flavor"],20,_subtitle_color(image,boxes["flavor"],s,p))
    put("footer","X Quest · open-source",16,p["muted"])
    return _finish(image,out,tuple(manifest["cards"]["boss-victory"]["size"]))


def render_map(data: dict, out: str | Path) -> Path:
    player=data.get("player") if isinstance(data.get("player"),dict) else {}
    mode=player.get("theme","knight")
    image,draw,p,boxes,s,manifest=_canvas("map",mode)
    cfg=manifest["map"]; nodes=cfg["nodes"]; points=cfg["path"]
    level=int(data.get("level",1) or 1); boss=data.get("boss") if isinstance(data.get("boss"),dict) else {}
    active=boss.get("status")=="active"; day=data.get("dayNumber")
    def line(a,b,color,width):
        draw.line((a[0]*s,a[1]*s,b[0]*s,b[1]*s),fill=color,width=width)
    for i,(a,b) in enumerate(zip(points,points[1:]),start=2):
        if i<=level: line(a,b,(*p["accent"],235),8*s)
        else:
            dx=b[0]-a[0]; dy=b[1]-a[1]; length=max(1,(dx*dx+dy*dy)**.5); steps=max(1,int(length/34))
            for j in range(0,steps,2):
                t0=j/steps; t1=min(1,(j+1)/steps)
                line((a[0]+dx*t0,a[1]+dy*t0),(a[0]+dx*t1,a[1]+dy*t1),(*p["muted"],105),4*s)
    for node in nodes:
        nlevel=node["level"]; x,y=node["x"]*s,node["y"]*s
        status="cleared" if nlevel<level else "current" if nlevel==level else "boss-active" if active and nlevel==level+1 else "locked"
        radius=int(cfg.get("nodeRadius",43))*s
        if status=="current":
            draw.ellipse((x-radius*1.55,y-radius*1.55,x+radius*1.55,y+radius*1.55),outline=(*p["accent"],110),width=7*s)
        fill=p["success"] if status=="cleared" else p["accent"] if status in {"current","boss-active"} else p["panel"]
        draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill=(*fill,240),outline=(*p["text"],210),width=3*s)
        label="✓" if status=="cleared" else str(level) if status=="current" else "⚔" if status=="boss-active" else "🔒"
        _draw_runs(draw,(x-12*s,y-22*s),label,_font(30*s),p["bg"])
        _text(draw,(x-110*s,y+54*s),node["label"],_font(17*s),p["text"],220*s,max_lines=2,spacing=2*s)
        if status=="boss-active" and isinstance(boss.get("hp"),int) and isinstance(boss.get("maxHp"),int) and boss.get("maxHp",0)>0:
            w=94*s; h=8*s; yy=y+38*s
            draw.rounded_rectangle((x-w/2,yy,x+w/2,yy+h),radius=h//2,fill=(*p["panel"],255))
            fillw=int(w*boss["hp"]/boss["maxHp"])
            if fillw: draw.rounded_rectangle((x-w/2,yy,x-w/2+fillw,yy+h),radius=h//2,fill=(*p["accent"],255))
            mini=_boss_portrait(mode,str(boss.get("id","default")),(66*s,66*s))
            image.paste(mini,(int(x+radius*.65),int(y-radius*1.65)),mini)
        elif status=="cleared" and node.get("bossId"):
            rel=manifest["assets"]["badges"].get(f"boss-{node['bossId']}")
            if rel:
                try:
                    mini=Image.open(ROOT/"graphics"/rel).convert("RGBA").resize((32*s,32*s),Image.Resampling.LANCZOS)
                    image.paste(mini,(int(x+radius*.60),int(y-radius*1.45)),mini)
                except OSError: pass
    hx,hy,hw,hh=boxes["header"]
    _text(draw,(hx*s,hy*s),f"WORLD MAP · DAY {day if day is not None else '—'}",_font(25*s,True),p["accent"],hw*s,max_lines=1)
    xp=data.get("xp"); followers=data.get("followers"); goal=data.get("followerGoal")
    footer=f"XP {xp if isinstance(xp,int) else '—'}  ·  FOLLOWERS {followers if isinstance(followers,int) else '—'} to {goal if isinstance(goal,int) else '—'}"
    fx,fy,fw,fh=boxes["footer"]
    _text(draw,(fx*s,fy*s),footer,_font(19*s),p["muted"],fw*s,max_lines=1)
    return _finish(image,out,tuple(manifest["cards"]["map"]["size"]))


def main(argv: list[str] | None = None) -> int:
    parser=argparse.ArgumentParser(description="Render a synthetic X Quest card")
    parser.add_argument("kind",choices=["quest","share","report","post"])
    parser.add_argument("--data",default="fixtures/demo/card.json")
    parser.add_argument("--out",required=True)
    args=parser.parse_args(argv)
    data=json.loads(Path(args.data).read_text(encoding="utf-8"))
    renderer={"quest":render_quest,"share":render_share,"report":render_report,"post":render_post_alert}[args.kind]
    renderer(data,args.out)
    print(Path(args.out).resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
