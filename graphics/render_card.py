"""Render quest, share, report, and public-post alert cards from JSON. No network."""

from __future__ import annotations

import argparse
from functools import lru_cache
import json
import math
from pathlib import Path
import sys
import warnings
from contextvars import ContextVar

from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageStat

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "graphics/assets/manifest.json"
_ACTIVE_MODE = ContextVar("xquest_graphics_mode", default="knight")


def _compact_number(value):
    if not isinstance(value,int): return "—"
    for divisor,suffix in ((1_000_000,"M"),(1_000,"K")):
        if abs(value)>=divisor:
            amount=round(value/divisor,1)
            return f"{amount:g}{suffix}"
    return str(value)


@lru_cache(maxsize=1)
def _manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def _rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))


def _font(size: int, bold: bool = False, mode: str | None = None):
    return _font_cached(size,bold,mode or _ACTIVE_MODE.get())


@lru_cache(maxsize=192)
def _font_cached(size: int, bold: bool, mode: str):
    manifest = _manifest()
    mode_fonts = manifest["fonts"].get("modes", {}).get(mode, {})
    font_path = ROOT / "graphics" / mode_fonts.get("title" if bold else "body", manifest["fonts"]["body"])
    try:
        font = ImageFont.truetype(str(font_path), size=size)
        if bold:
            _set_bold(font)
        font._xquest_bold = bold
        font._xquest_mode = mode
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
    primary_path = str(getattr(font, "path", ROOT / "graphics" / _manifest()["fonts"]["body"]))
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
        for word in words:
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
    while (len(lines) > max_lines or any(_measure(draw, word, selected_font) > max_width for word in words)) and getattr(selected_font, "size", 14) > 8:
        selected_font = _font(selected_font.size - 2, getattr(font, "_xquest_bold", False), getattr(font, "_xquest_mode", None))
        lines = wrap(selected_font)
    if any(_measure(draw, word, selected_font) > max_width for word in words):
        words = [word if _measure(draw, word, selected_font) <= max_width else "…" for word in words]
        lines = wrap(selected_font)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        tail = lines[-1].split()
        while tail and _measure(draw, " ".join(tail + ["…"]), selected_font) > max_width:
            tail.pop()
        lines[-1] = " ".join(tail + ["…"])
    y = xy[1]
    for content in lines:
        _draw_runs(draw, (xy[0], y), content, selected_font, fill)
        box = draw.textbbox((xy[0], y), content, font=selected_font)
        y = box[3] + spacing


def _theme(data: dict, player: dict | None = None) -> str:
    player = player if isinstance(player, dict) else {}
    selected = player.get("theme") or data.get("theme") or "knight"
    return selected if selected in _manifest()["palettes"] else "knight"


def _canvas(card_type: str, theme_name: str):
    manifest = _manifest()
    theme_name = theme_name if theme_name in manifest["palettes"] else "knight"
    _ACTIVE_MODE.set(theme_name)
    palette = {key: ({k:_rgb(v) for k,v in value.items()} if key == "rarity" else _rgb(value) if isinstance(value,str) and value.startswith("#") else value) for key, value in manifest["palettes"][theme_name].items()}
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
    # Mode-specific trim keeps the three themes visually distinct.
    draw = ImageDraw.Draw(background, "RGBA")
    if theme_name == "knight":
        draw.ellipse((width * scale - 320, -220, width * scale + 200, 300), outline=(*palette["accent"], 48), width=5)
        draw.ellipse((width * scale - 280, -180, width * scale + 160, 260), outline=(*palette["accent"], 30), width=4)
    elif theme_name == "pirate":
        draw.rectangle((18*scale, 18*scale, (width-18)*scale, (height-18)*scale), outline=(93,59,33,115), width=3*scale)
    else:
        draw.line((32*scale,40*scale,(width-32)*scale,30*scale),fill=(255,255,255,180),width=5*scale)
        draw.line((32*scale,(height-35)*scale,(width-32)*scale,(height-27)*scale),fill=(35,18,54,180),width=5*scale)
    return background, draw, palette, manifest["cards"][card_type]["boxes"], scale, manifest


def _subtitle_color(image: Image.Image, box: tuple[int, int, int, int], scale: int, palette: dict) -> tuple[int, int, int]:
    """Choose readable subtitle ink from the actual art below its manifest slot."""
    x, y, width, height = box
    crop = image.convert("RGB").crop((x * scale, y * scale, (x + width) * scale, (y + height) * scale))
    red, green, blue = ImageStat.Stat(crop).mean
    from .contrast import contrast_ratio
    background=(red,green,blue)
    choices=(palette.get("text",palette["body"]),palette["bg"],palette.get("title",palette["text"]))
    return max(choices,key=lambda color:contrast_ratio(color,background))


def _panel(draw, box, palette, scale, radius=22):
    x, y, w, h = box
    style = palette.get("panelStyle", "hex-glass")
    rect=(x*scale,y*scale,(x+w)*scale,(y+h)*scale)
    if style == "crooked-sticker":
        points=[(rect[0]+14*scale,rect[1]),(rect[2]-8*scale,rect[1]+5*scale),(rect[2],rect[3]-12*scale),(rect[0]+5*scale,rect[3])]
        draw.polygon([(a+7*scale,b+9*scale) for a,b in points],fill=(*palette.get("shadow",(36,19,57)),80))
        draw.polygon(points,fill=(*palette["panel"],248),outline=(*palette["accent"],255),width=3*scale)
    elif style == "parchment-card":
        draw.rounded_rectangle(rect,radius=max(2,4*scale),fill=(*palette["panel"],226),outline=(*palette["muted"],210),width=2*scale)
        draw.rounded_rectangle((rect[0]+5*scale,rect[1]+5*scale,rect[2]-5*scale,rect[3]-5*scale),radius=max(2,3*scale),outline=(*palette["accent"],150),width=scale)
    else:
        draw.rounded_rectangle(rect,radius=radius*scale,fill=(*palette["panel"],236),outline=(*palette["accent"],90),width=2*scale)


def _level_icon(mode: str, level, size: tuple[int, int]) -> Image.Image:
    assets=_manifest()["assets"]
    group=assets.get("modeLevels",{}).get(mode,{})
    rel=group.get(str(level),group.get("default"))
    if not rel:
        rel=assets.get("levels",{}).get(str(level),assets.get("levels",{}).get("default"))
    try:
        return Image.open(ROOT/"graphics"/rel).convert("RGBA").resize(size,Image.Resampling.LANCZOS)
    except (OSError,ValueError,TypeError):
        return Image.new("RGBA",size,(0,0,0,0))


def _stamp(draw, mode: str, xy, text: str, scale: int, palette: dict):
    x,y=xy
    label=text.upper()
    if mode == "pirate":
        draw.ellipse((x,y,x+124*scale,y+56*scale),fill=(*palette["accent"],225),outline=(*palette["onAccent"],230),width=2*scale)
    elif mode == "meme":
        draw.rounded_rectangle((x,y,x+190*scale,y+54*scale),radius=7*scale,fill=(255,255,255,245),outline=(28,16,43,255),width=3*scale)
        _text(draw,(x+10*scale,y+11*scale),label,_font(17*scale,True),palette["accent"],max_width=170*scale,max_lines=1)
        return
    else:
        draw.rounded_rectangle((x,y,x+145*scale,y+48*scale),radius=12*scale,fill=(*palette["panel"],225),outline=(*palette["accent"],230),width=2*scale)
    _text(draw,(x+10*scale,y+12*scale),label,_font(15*scale,True),palette["onAccent"],max_width=124*scale,max_lines=1)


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
    image, draw, p, _, s, manifest = _canvas("quest", _theme(data, player))
    width, height = manifest["cards"]["quest"]["size"]
    quests = data.get("quests") or []
    if not isinstance(quests, list):
        quests = []
    quests = [row for row in quests if isinstance(row, dict)]
    quest = next((row for row in quests if row.get("status") != "verified"), quests[0] if quests else {})
    cleared = quest.get("status") == "verified"
    accent, success, text, muted = p["accent"], p["success"], p["text"], p["muted"]
    gold = (255, 211, 120) if _theme(data, player) == "knight" else (255, 196, 112)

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
    icon_box=manifest["cards"]["quest"]["boxes"].get("levelIcon")
    if icon_box:
        icon=_level_icon(_theme(data, player),player.get("level",1),(64*s,64*s))
        image.alpha_composite(icon,(icon_box[0]*s,icon_box[1]*s)) if image.mode=="RGBA" else image.paste(icon,(icon_box[0]*s,icon_box[1]*s),icon)
        draw=ImageDraw.Draw(image,"RGBA")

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
        draw.ellipse((cx+dx-rr,cy-rr,cx+dx+rr,cy+rr),fill=(31,25,34,255))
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
    dark_panel_ink=(244,247,251)
    _text(draw,(88*s,815*s),win,_font(26*s,True),dark_panel_ink,max_width=880*s,max_lines=3,spacing=8*s)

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
    _text(draw,(704*s,982*s),"TIME BUDGET",_font(16*s,True),dark_panel_ink)
    _text(draw,(704*s,1022*s),f"{pace}",_font(40*s,True),dark_panel_ink)
    _text(draw,(704*s,1074*s),"MINUTES  ·  YOUR PACE",_font(15*s,True),dark_panel_ink)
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
    image, draw, p, _, s, manifest = _canvas("post", _theme(data, player))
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
    _text(draw,(808*s,80*s),"NEW SIGNAL",_font(16*s,True),(244,247,251))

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
    _text(draw,(808*s,248*s),topic.upper(),_font(13*s,True),(244,247,251),max_width=184*s,max_lines=1)

    # The post itself is the visual centerpiece; preserve its public wording as evidence.
    draw.rounded_rectangle((66*s,318*s,1014*s,685*s),radius=27*s,fill=(17,31,47,246),outline=(184,210,230,50),width=2*s)
    post_ink=(244,247,251); post_muted=(183,196,211)
    _text(draw,(91*s,340*s),"“",_font(72*s,True),accent)
    post_text=str(alert.get("text", ""))[:1000]
    _text(draw,(102*s,394*s),post_text,_font(30*s),post_ink,max_width=850*s,max_lines=7,spacing=11*s)
    draw.line((100*s,625*s,980*s,625*s),fill=(184,210,230,42),width=1*s)
    _text(draw,(102*s,641*s),f"PUBLIC POST  ·  {date_text}",_font(16*s,True),post_muted)

    draw.rounded_rectangle((66*s,717*s,1014*s,872*s),radius=22*s,fill=(*p["panel"],238),outline=(*accent,80),width=1*s)
    _text(draw,(91*s,740*s),"WHY IT MAY FIT",_font(18*s,True),accent)
    why=str(alert.get("whyRelevant", ""))[:260]
    _text(draw,(91*s,779*s),why,_font(24*s),text,max_width=886*s,max_lines=2,spacing=8*s)

    draw.rounded_rectangle((66*s,896*s,1014*s,1118*s),radius=22*s,fill=(10,26,32,239),outline=(*success,95),width=2*s)
    _text(draw,(91*s,919*s),"IF YOU WANT TO JOIN IN",_font(18*s,True),(244,247,251))
    angle=str(alert.get("suggestedAngle", ""))[:320]
    _text(draw,(91*s,962*s),angle,_font(25*s,True),(244,247,251),max_width=886*s,max_lines=3,spacing=9*s)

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
    image, draw, p, b, s, manifest = _canvas("share", _theme(data, player))
    badge=data.get("badge") or {};badge_id=badge.get("id","default")
    if badge_id not in manifest["badgeMappings"]:
        warnings.warn(f"Unknown badge {badge_id}; using the default mapping.",RuntimeWarning)
    mapping=manifest["badgeMappings"].get(badge_id,manifest["badgeMappings"]["default"])
    mode=_theme(data, player)
    mode_badge_name=_mode_text(mode).get("awards",{}).get(badge_id)
    mode_art=manifest["assets"].get("modeBadges",{}).get(mode,{}).get(badge_id)
    badge_path=ROOT/"graphics"/(mode_art or mapping["art"])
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
    _text(draw,(b["title"][0]*s,b["title"][1]*s),mode_badge_name or badge.get("name",mapping["title"]),_font(46*s,True),p["text"],max_width=b["title"][2]*s,max_lines=2)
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


def _draw_share_flame(draw: ImageDraw.ImageDraw, x: int, y: int, scale: int) -> None:
    outer=[(x+13,y+31),(x+3,y+24),(x+4,y+17),(x+9,y+12),(x+10,y+3),(x+16,y+9),(x+20,y),(x+25,y+11),(x+29,y+20),(x+25,y+29),(x+19,y+34)]
    inner=[(x+16,y+29),(x+10,y+25),(x+12,y+20),(x+16,y+22),(x+20,y+14),(x+24,y+22),(x+23,y+27)]
    draw.polygon([(a*scale,b*scale) for a,b in outer],fill=(255,137,71))
    draw.polygon([(a*scale,b*scale) for a,b in inner],fill=(255,218,122))


def _render_progress_share(data: dict, out: str | Path, weekly: bool) -> Path:
    mode = _theme(data, data.get("player") or {})
    palette = _manifest()["palettes"][mode]
    scale = 2
    size = (1200 * scale, 675 * scale)
    bg, panel = _rgb(palette["bg"]), _rgb(palette["panel"])
    text, muted, accent = _rgb(palette["text"]), _rgb(palette["muted"]), _rgb(palette["accent"])
    image = Image.new("RGB", size, bg)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((36*scale, 34*scale, 1164*scale, 641*scale), radius=28*scale, fill=panel, outline=accent, width=2*scale)
    player = data.get("player") if isinstance(data.get("player"), dict) else {}
    footer = f"{player.get('handle','').strip()}  ·  X QUEST  ·  #XQuest".strip(" ·")
    if not weekly:
        follower = data.get("followers")
        delta = data.get("delta")
        _text(draw, (74*scale, 67*scale), "DAILY PROGRESS", _font(20*scale, True, mode), accent)
        _text(draw, (74*scale, 119*scale), _compact_number(follower), _font(78*scale, True, mode), text, max_width=610*scale, max_lines=1)
        _text(draw, (78*scale, 275*scale), "FOLLOWERS", _font(17*scale, True, mode), muted)
        delta_label = (f"{delta:+,} today" if isinstance(delta, int) and data.get("isToday") is True else f"{delta:+,} since {data.get('changeSince')}" if isinstance(delta, int) and data.get("changeSince") else f"{delta:+,} in period" if isinstance(delta, int) else "followers not checked")
        _text(draw, (78*scale, 329*scale), delta_label, _font(30*scale, True, mode), accent, max_width=600*scale, max_lines=1)
        _draw_share_flame(draw,78,388,scale)
        _text(draw, (114*scale, 397*scale), f"{data.get('streak') if isinstance(data.get('streak'),int) else '—'} day streak", _font(23*scale, True, mode), text)
        _text(draw, (78*scale, 442*scale), f"Level {data.get('levelIcon') if isinstance(data.get('levelIcon'),int) else '—'}  ·  Day {data.get('dayNumber') if isinstance(data.get('dayNumber'),int) else '—'} of the quest", _font(19*scale, False, mode), muted, max_width=650*scale, max_lines=1)
        if data.get("missionsDone") is not None or data.get("xp") is not None:
            detail = "  ·  ".join(value for value in (f"{data['missionsDone']} missions" if data.get("missionsDone") is not None else None, f"{data['xp']} XP" if data.get("xp") is not None else None) if value)
            _text(draw, (78*scale, 493*scale), detail, _font(16*scale, True, mode), muted, max_width=700*scale, max_lines=1)
        if isinstance(data.get("levelIcon"),int):
            icon = _level_icon(mode, data["levelIcon"], (118*scale, 118*scale))
            if image.mode == "RGBA": image.alpha_composite(icon, (1000*scale, 190*scale))
            else: image.paste(icon, (1000*scale, 190*scale), icon)
    else:
        start, end = data.get("followersStart"), data.get("followersEnd")
        _text(draw, (74*scale, 61*scale), "WEEKLY RECAP", _font(20*scale, True, mode), accent)
        left = _compact_number(start) if isinstance(start, int) else "—"
        right = _compact_number(end) if isinstance(end, int) else "—"
        _text(draw, (74*scale, 101*scale), f"{left}  to  {right}", _font(49*scale, True, mode), text, max_width=730*scale, max_lines=1)
        _text(draw, (78*scale, 202*scale), "FOLLOWERS · START TO END", _font(14*scale, True, mode), muted)
        rows = data.get("snapshots") if isinstance(data.get("snapshots"), list) else []
        values = [row.get("followers") for row in rows if isinstance(row.get("followers"), int)]
        baseline = min(values) if values else 0
        span = max(values)-baseline if values else 0
        chart_x, chart_y, chart_w, chart_h = 80*scale, 266*scale, 670*scale, 225*scale
        draw.line((chart_x, chart_y+chart_h, chart_x+chart_w, chart_y+chart_h), fill=muted, width=scale)
        if values:
            points = []
            for i, value in enumerate(values):
                x = chart_x + (chart_w * i / max(1, len(values)-1))
                y = chart_y + chart_h - ((value-baseline) / span * chart_h if span else chart_h*.5)
                points.append((int(x), int(y)))
            if len(points)>1: draw.line(points, fill=accent, width=4*scale, joint="curve")
            for x,y in points: draw.ellipse((x-4*scale,y-4*scale,x+4*scale,y+4*scale),fill=accent)
        best = data.get("bestDay")
        best_label = f"Best day · {best['date']}" if isinstance(best, dict) and best.get("date") else "Best day · —"
        badges = data.get("badges") if isinstance(data.get("badges"), list) else []
        _text(draw, (810*scale, 274*scale), best_label, _font(21*scale, True, mode), text, max_width=300*scale, max_lines=2)
        _draw_share_flame(draw,810,354,scale)
        _text(draw, (846*scale, 360*scale), f"Streak · {data.get('streak') if isinstance(data.get('streak'),int) else '—'} days", _font(19*scale, False, mode), muted)
        _text(draw, (810*scale, 405*scale), f"Level · {data.get('levelIcon') if isinstance(data.get('levelIcon'),int) else '—'}", _font(19*scale, False, mode), muted)
        _text(draw, (810*scale, 453*scale), "Badges · " + (", ".join(str(b) for b in badges[:2]) if badges else "—"), _font(15*scale, False, mode), accent, max_width=300*scale, max_lines=2)
        boss=data.get("bossProgress")
        if isinstance(boss,dict):
            hp=f" · {boss['hp']}/{boss['maxHp']} HP" if isinstance(boss.get("hp"),int) and isinstance(boss.get("maxHp"),int) else ""
            _text(draw,(810*scale,510*scale),f"Boss · {boss.get('status','—')}{hp}",_font(15*scale,True,mode),text,max_width=300*scale,max_lines=1)
    _text(draw, (74*scale, 586*scale), footer[:80], _font(15*scale, True, mode), muted, max_width=1040*scale, max_lines=1)
    image = image.resize((1200, 675), Image.Resampling.LANCZOS)
    destination = Path(out)
    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination, format="PNG", optimize=True)
    return destination


def render_share_daily(data: dict, out: str | Path) -> Path:
    return _render_progress_share(data, out, weekly=False)


def render_share_weekly(data: dict, out: str | Path) -> Path:
    return _render_progress_share(data, out, weekly=True)


def render_report(data: dict, out: str | Path) -> Path:
    player = data.get("player") or {}
    image, draw, p, b, s, manifest = _canvas("report", _theme(data, player))
    _text(draw,(b["title"][0]*s,b["title"][1]*s),"EVENING REPORT",_font(42*s,True),p["text"])
    _text(draw,(b["date"][0]*s,b["date"][1]*s),data.get("date","—"),_font(18*s,True),p["muted"])
    icon_box=b.get("levelIcon")
    if icon_box:
        icon=_level_icon(_theme(data, player),player.get("level",1),(64*s,64*s))
        image.alpha_composite(icon,(icon_box[0]*s,icon_box[1]*s)) if image.mode=="RGBA" else image.paste(icon,(icon_box[0]*s,icon_box[1]*s),icon)
        draw=ImageDraw.Draw(image,"RGBA")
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
    follower = data.get("follower") or {}
    count=follower.get("current"); target=follower.get("target")
    follower_label = f"{_compact_number(count)} / {_compact_number(target)}" if isinstance(count,int) and isinstance(target,int) else "—"
    streak_data = data.get("streak") or {}
    streak_value = _optional_number(streak_data.get("current"))
    for key,label,value in (("streak","STREAK",streak_value),("follower","FOLLOWERS / GOAL",follower_label)):
        _panel(draw,b[key],p,s);x,y,w,h=b[key];_text(draw,(x*s+24*s,y*s+17*s),label,_font(14*s,True),p["muted"]);_text(draw,(x*s+24*s,y*s+45*s),str(value),_font(27*s,True),p["accent"])
    badge=data.get("badge")
    if badge:
        _panel(draw,b["badge"],p,s);x,y,w,h=b["badge"]
        badge_name=_mode_text(_theme(data, player)).get("awards",{}).get(badge.get("id"),badge.get("name","Achievement"))
        _text(draw,((x+28)*s,(y+24)*s),f"BADGE UNLOCKED  ·  {badge_name}",_font(22*s,True),p["accent"],max_width=(w-55)*s,max_lines=1)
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
    image, draw, p, boxes, s, manifest = _canvas(kind, _theme(data, player))
    box = lambda name: boxes[name]
    def put(name, value, size=24, color=None, max_lines=1):
        x,y,w,h=box(name); _text(draw,(x*s,y*s),value,_font(size*s),color or p["text"],w*s,max_lines=max_lines,spacing=4*s)
    title = "BOSS PROGRESS" if progress else "BOSS ENCOUNTER"
    put("header", title, 19, p["accent"])
    boss_id = str(boss.get("id", "default"))
    mode_text=json.loads((ROOT/"config/mode-text.json").read_text(encoding="utf-8"))["modes"].get(_theme(data, player),{})
    boss_text=mode_text.get("bosses",{}).get(boss_id,{})
    portrait_box=box("portrait")
    portrait=_boss_portrait(_theme(data, player),boss_id,(portrait_box[2]*s,portrait_box[3]*s))
    image.paste(portrait,(portrait_box[0]*s,portrait_box[1]*s),portrait)
    draw=ImageDraw.Draw(image,"RGBA")
    name=boss_text.get("name") or boss.get("name") or "—"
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
    if not progress and boss_text.get("taunt") and "taunt" in boxes:
        put("taunt", boss_text["taunt"], 19, p["text"], max_lines=2)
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
    image,draw,p,boxes,s,manifest=_canvas("boss-victory",_theme(data, player))
    def put(name,value,size=25,color=None):
        x,y,w,h=boxes[name]; _text(draw,(x*s,y*s),value,_font(size*s),color or p["text"],w*s,max_lines=2)
    bx,by,bw,bh=boxes["badge"]
    mode=_theme(data, player)
    badge_path=ROOT/"graphics"/f"assets/badges/{mode}/boss-{boss.get('id','')}.png"
    if not badge_path.is_file(): badge_path=ROOT/"graphics"/manifest["assets"]["badges"].get(f"boss-{boss.get('id','')}",manifest["assets"]["badges"]["default"])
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


def render_goal_victory(data: dict, out: str | Path) -> Path:
    player=data.get("player") if isinstance(data.get("player"),dict) else {}
    image,draw,p,boxes,s,manifest=_canvas("boss-victory",_theme(data,player))
    def put(name,value,size=25,color=None):
        x,y,w,h=boxes[name]; _text(draw,(x*s,y*s),str(value),_font(size*s,True),color or p["text"],w*s,max_lines=2)
    x,y,w,h=boxes["badge"]; draw.ellipse((x*s,y*s,(x+w)*s,(y+h)*s),fill=(*p["accent"],245),outline=(*p["success"],255),width=5*s)
    draw=ImageDraw.Draw(image,"RGBA"); goal=data.get("goal") if isinstance(data.get("goal"),dict) else {}
    target=goal.get("target"); target_text=f"{_compact_number(target)} followers" if isinstance(target,int) else "Goal complete"
    put("headline","FOLLOWER GOAL REACHED",31,p["accent"]); put("name",target_text,30)
    put("level","Season complete",24,p["success"]); put("handle",player.get("handle") or "—",20,p["muted"]); put("date",goal.get("reachedOn") or "—",20,p["muted"])
    put("days",f"Next season starts at {goal.get('current','—')} followers",19,p["muted"]); put("footer","X Quest · keep building at your pace",16,p["muted"])
    return _finish(image,out,tuple(manifest["cards"]["boss-victory"]["size"]))


def _mode_text(mode: str) -> dict:
    try:
        return json.loads((ROOT/"config/mode-text.json").read_text(encoding="utf-8"))["modes"].get(mode,{})
    except (OSError,ValueError,KeyError):
        return {}


def render_level_up(data: dict, out: str | Path) -> Path:
    player=data.get("player") if isinstance(data.get("player"),dict) else {}
    mode=_theme(data, player); level=data.get("level"); image,draw,p,b,s,manifest=_canvas("level-up",mode)
    _text(draw,(b['headline'][0]*s,b['headline'][1]*s),f"LEVEL {level if isinstance(level,int) else '—'} UNLOCKED",_font(44*s,True),p['accent'],b['headline'][2]*s,max_lines=1)
    icon=_level_icon(mode,level,(340*s,340*s)); x,y,_,_=b['icon']; image.alpha_composite(icon,(x*s+60*s,y*s+48*s)) if image.mode=='RGBA' else image.paste(icon,(x*s+60*s,y*s+48*s),icon); draw=ImageDraw.Draw(image,'RGBA')
    titles=manifest.get('levelTitles',{}).get(mode,[]); earned=titles[level-1] if isinstance(level,int) and 0<level<=len(titles) else '—'
    _text(draw,(b['title'][0]*s,b['title'][1]*s),earned,_font(48*s,True),p['text'],b['title'][2]*s,max_lines=2)
    boss=data.get('boss') if isinstance(data.get('boss'),dict) else {}; boss_name=boss.get('name') or data.get('defeatedBoss') or '—'
    modeboss=_mode_text(mode).get('bosses',{}).get(boss.get('id'),{}).get('name')
    _text(draw,(b['boss'][0]*s,b['boss'][1]*s),f"BOSS CLEARED · {modeboss or boss_name}",_font(23*s,True),p['muted'],b['boss'][2]*s,max_lines=1)
    _text(draw,(b['goal'][0]*s,b['goal'][1]*s),f"NEXT GOAL\n{data.get('nextGoal') or '—'}",_font(26*s,True),p['text'],b['goal'][2]*s,max_lines=3)
    if data.get('flavor'):
        _text(draw,(b['flavor'][0]*s,b['flavor'][1]*s),data['flavor'],_font(22*s,True),_subtitle_color(image,b['flavor'],s,p),b['flavor'][2]*s,max_lines=2)
    _text(draw,(b['footer'][0]*s,b['footer'][1]*s),'X QUEST · VERIFIED PROGRESS',_font(15*s,True),p['muted'])
    return _finish(image,out,tuple(manifest['cards']['level-up']['size']))


def render_boss_lost(data: dict, out: str | Path) -> Path:
    player=data.get('player') if isinstance(data.get('player'),dict) else {}; mode=_theme(data, player)
    boss=data.get('boss') if isinstance(data.get('boss'),dict) else {}; image,draw,p,b,s,manifest=_canvas('boss-lost',mode)
    art=_boss_portrait(mode,str(boss.get('id','default')),(280*s,280*s)).copy(); art.putalpha(art.getchannel('A').point(lambda v:v*0.46)); x,y,_,_=b['portrait']; image.alpha_composite(art,(x*s+30*s,y*s+30*s)) if image.mode=='RGBA' else image.paste(art,(x*s+30*s,y*s+30*s),art); draw=ImageDraw.Draw(image,'RGBA')
    modeboss=_mode_text(mode).get('bosses',{}).get(boss.get('id'),{}).get('name'); name=modeboss or boss.get('name') or '—'
    if mode=='meme': headline=f'{name} left you on read. Rematch tomorrow.'
    else: headline=f'The {name} escaped, for now.'
    _text(draw,(b['headline'][0]*s,b['headline'][1]*s),headline,_font(36*s,True),p['accent'],b['headline'][2]*s,max_lines=2)
    _text(draw,(b['name'][0]*s,b['name'][1]*s),name,_font(44*s,True),p['text'],b['name'][2]*s,max_lines=1)
    attempt=boss.get('attempts'); _text(draw,(b['attempt'][0]*s,b['attempt'][1]*s),f"ATTEMPT {attempt if isinstance(attempt,int) else '—'}",_font(24*s,True),p['muted'])
    _text(draw,(b['rematch'][0]*s,b['rematch'][1]*s),'Rematch starts on next sync.',_font(30*s,True),p['text'],b['rematch'][2]*s,max_lines=2)
    mercy='A gentler rematch is available after several attempts.' if isinstance(attempt,int) and attempt>3 else 'Every attempt adds useful evidence for the next plan.'
    _text(draw,(b['mercy'][0]*s,b['mercy'][1]*s),data.get('mercyNote') or mercy,_font(21*s),p['muted'],b['mercy'][2]*s,max_lines=3)
    if data.get('flavor'):
        _text(draw,(b['flavor'][0]*s,b['flavor'][1]*s),data['flavor'],_font(22*s,True),_subtitle_color(image,b['flavor'],s,p),b['flavor'][2]*s,max_lines=2)
    _text(draw,(b['footer'][0]*s,b['footer'][1]*s),'X QUEST · NO SHAME, JUST ANOTHER RUN',_font(15*s,True),p['muted'])
    return _finish(image,out,tuple(manifest['cards']['boss-lost']['size']))


def render_streak(data: dict, out: str | Path) -> Path:
    player=data.get('player') if isinstance(data.get('player'),dict) else {}; mode=_theme(data, player); image,draw,p,b,s,manifest=_canvas('streak',mode)
    x,y,w,h=b['flame']; cx,cy=(x+w//2)*s,(y+h//2)*s
    draw.ellipse((cx-85*s,cy-105*s,cx+85*s,cy+105*s),fill=(*p['accent'],45),outline=(*p['accent'],190),width=4*s)
    draw.polygon([(cx,cy-83*s),(cx+50*s,cy+3*s),(cx+20*s,cy+65*s),(cx,cy+45*s),(cx-21*s,cy+76*s),(cx-52*s,cy+15*s)],fill=(*p['success'],255),outline=(*p['onAccent'],255))
    draw.ellipse((cx-17*s,cy+18*s,cx+18*s,cy+55*s),fill=(*p['onAccent'],255))
    streak=data.get('streak') if isinstance(data.get('streak'),dict) else {}; current=streak.get('current'); best=streak.get('best')
    current_text=str(current) if isinstance(current,int) else '—'; best_text=str(best) if isinstance(best,int) else '—'
    _text(draw,(b['headline'][0]*s,b['headline'][1]*s),f"{current_text}-day streak",_font(46*s,True),p['title'],b['headline'][2]*s,max_lines=1)
    _text(draw,(b['best'][0]*s,b['best'][1]*s),f"BEST STREAK · {best_text} DAYS",_font(26*s,True),p['muted'],b['best'][2]*s,max_lines=1)
    if data.get('flavor'):
        _text(draw,(b['flavor'][0]*s,b['flavor'][1]*s),data['flavor'],_font(22*s,True),_subtitle_color(image,b['flavor'],s,p),b['flavor'][2]*s,max_lines=2)
    _text(draw,(b['footer'][0]*s,b['footer'][1]*s),'X QUEST · PROGRESS AT YOUR PACE',_font(15*s,True),p['muted'])
    return _finish(image,out,tuple(manifest['cards']['streak']['size']))


def render_feedback_thanks(data: dict, out: str | Path) -> Path:
    # Deliberately accepts no player or message fields: this is a generic thank-you.
    player=data.get('player') if isinstance(data.get('player'),dict) else {}
    image,draw,p,b,s,manifest=_canvas('feedback-thanks',_theme(data, player))
    x,y,w,h=b['icon']; draw.ellipse((x*s,y*s,(x+w)*s,(y+h)*s),fill=(255,255,255,245),outline=(30,18,43,255),width=8*s)
    draw.line(((x+60)*s,(y+132)*s,(x+105)*s,(y+175)*s,(x+190)*s,(y+72)*s),fill=(*p['success'],255),width=19*s,joint='curve')
    _text(draw,(b['headline'][0]*s,b['headline'][1]*s),'FEEDBACK RECEIVED',_font(42*s,True),p['title'],b['headline'][2]*s,max_lines=1)
    _text(draw,(b['body'][0]*s,b['body'][1]*s),'Thanks for helping shape the next quest. Your message stays private unless you choose to share it.',_font(25*s),p['body'],b['body'][2]*s,max_lines=4)
    _text(draw,(b['footer'][0]*s,b['footer'][1]*s),'X QUEST · COMMUNITY BUILT',_font(15*s,True),p['muted'])
    return _finish(image,out,tuple(manifest['cards']['feedback-thanks']['size']))


def render_gallery(out: str | Path) -> Path:
    """Create a deterministic contact sheet for every card and all three modes."""
    from tempfile import TemporaryDirectory
    manifest=_manifest(); fixture=json.loads((ROOT/'fixtures/demo/card.json').read_text(encoding='utf-8')); post=json.loads((ROOT/'fixtures/demo/post-alert.json').read_text(encoding='utf-8'))
    renderers={'quest':render_quest,'share':render_share,'report':render_report,'post':render_post_alert,'boss-encounter':render_boss_encounter,'boss-progress':render_boss_progress,'boss-victory':render_boss_victory,'boss-lost':render_boss_lost,'level-up':render_level_up,'streak':render_streak,'feedback-thanks':render_feedback_thanks,'map':render_map}
    cols=3; thumb_w=270; thumb_h=300; margin=24; rows=math.ceil(len(renderers)*3/cols)
    sheet=Image.new('RGB',(cols*thumb_w+2*margin,rows*(thumb_h+44)+2*margin),_rgb(manifest['palettes']['knight']['bg'])); draw=ImageDraw.Draw(sheet)
    with TemporaryDirectory() as tmp:
        index=0
        for mode in ('knight','pirate','meme'):
            for kind,renderer in renderers.items():
                sample=json.loads(json.dumps(fixture)); sample['player']['theme']=mode; sample['player']['level']=3; sample['level']=3; sample['streak']={'current':7,'best':14}
                if kind=='post': sample=post; sample['player']['theme']=mode
                elif kind=='map': sample={'player':{'theme':mode},'level':3,'xp':320,'followers':76,'followerGoal':1000,'dayNumber':12,'map':manifest['map']}
                elif kind in {'boss-encounter','boss-progress','boss-victory','boss-lost'}: sample={'player':{'theme':mode,'level':3},'boss':{'id':'echo-chamber-golem','name':'Echo Chamber Golem','levelGate':3,'hp':48,'maxHp':100,'daysLeft':2,'attempts':2,'status':'active','damageGuide':['A verified conversation','A reply back'],'todayDamage':['conversation · −20 HP'],'levelUnlocked':3,'wonOn':'2026-12-15','daysTaken':2}}
                elif kind=='level-up': sample={'player':{'theme':mode,'level':3},'level':3,'boss':{'id':'echo-chamber-golem','name':'Echo Chamber Golem'},'nextGoal':'Clear the next verified milestone.','flavor':'Keep the streak human-sized.'}
                elif kind=='streak': sample={'player':{'theme':mode},'streak':{'current':7,'best':14},'flavor':'Seven days of showing up.'}
                elif kind=='feedback-thanks': sample={'player':{'theme':mode}}
                sample.setdefault('flavor','One good move at a time.')
                card=renderer(sample,Path(tmp)/f'{mode}-{kind}.png')
                art=Image.open(card).convert('RGB'); art.thumbnail((thumb_w,thumb_h),Image.Resampling.LANCZOS)
                col=index%cols; row=index//cols; x=margin+col*thumb_w+(thumb_w-art.width)//2; y=margin+row*(thumb_h+44)
                sheet.paste(art,(x,y)); draw.text((margin+col*thumb_w+4,y+thumb_h+8),f'{mode.upper()} · {kind}',font=_font(14,True,mode),fill=(255,255,255)); index+=1
    path=Path(out); path.parent.mkdir(parents=True,exist_ok=True); sheet.save(path,'PNG',optimize=True); return path


def render_map(data: dict, out: str | Path) -> Path:
    player=data.get("player") if isinstance(data.get("player"),dict) else {}
    mode=_theme(data, player)
    image,draw,p,boxes,s,manifest=_canvas("map",mode)
    cfg=manifest["map"]; nodes=(data.get("map") or {}).get("nodes") or cfg["nodes"]; points=(data.get("map") or {}).get("path") or cfg["path"]
    mode_text=_mode_text(mode)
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
        status=node.get("state") or ("cleared" if nlevel<level else "current" if nlevel==level else "boss-active" if active and nlevel==level+1 else "locked")
        radius=int(cfg.get("nodeRadius",43))*s
        if status=="current":
            draw.ellipse((x-radius*1.55,y-radius*1.55,x+radius*1.55,y+radius*1.55),outline=(*p["accent"],110),width=7*s)
        fill=p["success"] if status=="cleared" else p["accent"] if status in {"current","boss-active"} else p["panel"]
        draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill=(*fill,240),outline=(*p["text"],210),width=3*s)
        if status=="current":
            icon=_level_icon(mode,level,(48*s,48*s))
            image.paste(icon,(int(x-24*s),int(y-24*s)),icon)
        if status == "cleared":
            # High-contrast vector check, independent of font glyph coverage.
            draw.line((x-15*s,y-1*s,x-4*s,y+11*s,x+17*s,y-15*s),fill=(*p["onAccent"],255),width=8*s,joint="curve")
            draw.line((x-15*s,y-1*s,x-4*s,y+11*s,x+17*s,y-15*s),fill=(*p["text"],255),width=3*s,joint="curve")
        elif status == "locked":
            draw.rounded_rectangle((x-14*s,y-4*s,x+14*s,y+17*s),radius=4*s,fill=(*p["onAccent"],255),outline=(*p["text"],255),width=2*s)
            draw.arc((x-10*s,y-20*s,x+10*s,y+6*s),180,360,fill=(*p["onAccent"],255),width=6*s)
            draw.arc((x-10*s,y-20*s,x+10*s,y+6*s),180,360,fill=(*p["text"],255),width=2*s)
        else:
            label=str(level) if status=="current" else "!"
            _text(draw,(x-12*s,y-19*s),label,_font(25*s,True),p["onAccent"],max_width=28*s,max_lines=1)
        node_label=node.get("label",str(node.get("milestone",'')))
        try: node_label=_compact_number(int(node_label))
        except (TypeError,ValueError): pass
        if mode=="meme" and node.get("bossId"):
            node_label=mode_text.get("bosses",{}).get(node["bossId"],{}).get("name",node_label)
        _text(draw,(x-110*s,y+54*s),node_label,_font(17*s),p["text"],220*s,max_lines=2,spacing=2*s)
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
    level_box=boxes.get("levelIcon")
    if level_box:
        icon=_level_icon(mode,level,(72*s,72*s)); image.alpha_composite(icon,(level_box[0]*s,level_box[1]*s)) if image.mode=="RGBA" else image.paste(icon,(level_box[0]*s,level_box[1]*s),icon); draw=ImageDraw.Draw(image,"RGBA")
    xp=data.get("xp"); followers=data.get("followers"); goal=data.get("followerGoal")
    footer=f"XP {xp if isinstance(xp,int) else '—'}  ·  FOLLOWERS {_compact_number(followers)} to {_compact_number(goal)}"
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
