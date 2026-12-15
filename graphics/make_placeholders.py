"""Generate swappable vector-style placeholder art with Pillow."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "graphics/assets/manifest.json"


def _hex(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def make_placeholders() -> list[Path]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    generated = []
    for theme, palette in manifest["palettes"].items():
        for card, relative in manifest["assets"]["backgrounds"][theme].items():
            path = ROOT / "graphics" / relative
            if path.is_file():
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            width, height = manifest["cards"][card]["size"]
            image = Image.new("RGB", (width, height), _hex(palette["bg"]))
            draw = ImageDraw.Draw(image, "RGBA")
            accent = (*_hex(palette["accent"]), 38)
            for radius in (190, 250, 310):
                draw.ellipse((width * .72 - radius, -height * .18 - radius, width * .72 + radius, -height * .18 + radius), outline=accent, width=3)
            draw.polygon([(0, int(height * .76)), (width, int(height * .58)), (width, height), (0, height)], fill=(*_hex(palette["panel"]), 160))
            image.save(path, optimize=True)
            generated.append(path)

    badges = manifest["assets"]["badges"]
    for badge_id, relative in badges.items():
        path = ROOT / "graphics" / relative
        if path.is_file():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        image = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        palette = manifest["palettes"]["knight"]
        accent = _hex(palette["accent"] if badge_id != "default" else palette["muted"])
        # A simple shield and star are intentionally plain, replaceable placeholders.
        draw.polygon([(256, 30), (438, 102), (408, 330), (256, 480), (104, 330), (74, 102)], fill=(*_hex(palette["panel"]), 255), outline=accent, width=18)
        draw.regular_polygon((256, 250, 112), n_sides=6, rotation=30, fill=(*accent, 255))
        draw.ellipse((221, 215, 291, 285), fill=(*_hex(palette["bg"]), 255))
        image.save(path, optimize=True)
        generated.append(path)

    for level, relative in manifest["assets"]["levels"].items():
        path = ROOT / "graphics" / relative
        if path.is_file():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        image = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        accent = _hex(manifest["palettes"]["knight"]["accent"])
        draw.regular_polygon((128, 128, 104), n_sides=6, rotation=30, fill=(*accent, 255), outline=(244, 247, 251, 255), width=7)
        draw.ellipse((98, 98, 158, 158), fill=(*_hex(manifest["palettes"]["knight"]["bg"]), 255))
        image.save(path, optimize=True)
        generated.append(path)

    # Boss portraits, badges, and maps are clearly replaceable placeholder art.
    for mode, bosses in manifest["assets"]["bosses"].items():
        palette = manifest["palettes"][mode]
        accent = _hex(palette["accent"])
        for boss_id, relative in bosses.items():
            path = ROOT / "graphics" / relative
            if path.is_file():
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            image = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image)
            draw.ellipse((150, 150, 874, 874), fill=(*_hex(palette["panel"]), 245), outline=(*accent, 255), width=24)
            draw.regular_polygon((512, 510, 240), n_sides=6, rotation=30, fill=(*accent, 90), outline=(255, 255, 255, 210), width=12)
            label_font=ImageFont.truetype(str(ROOT/"graphics/assets/fonts/NotoSans.ttf"),size=52)
            draw.text((512, 950), "PLACEHOLDER", fill=(*accent, 255), anchor="ms",font=label_font)
            image.save(path, optimize=True)
            generated.append(path)
    for boss in json.loads((ROOT / "config/bosses.json").read_text(encoding="utf-8"))["bosses"]:
        path = ROOT / "graphics" / f"assets/badges/boss-{boss['id']}.png"
        if path.is_file():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        accent = _hex(manifest["palettes"]["knight"]["rarity"]["epic"])
        image = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.ellipse((28, 28, 484, 484), fill=(*accent, 45), outline=(*accent, 245), width=20)
        draw.regular_polygon((256, 256, 160), n_sides=8, rotation=22, fill=(*accent, 230), outline=(255, 238, 188, 255), width=12)
        label_font=ImageFont.truetype(str(ROOT/"graphics/assets/fonts/NotoSans.ttf"),size=22)
        draw.text((256, 450), "PLACEHOLDER", fill=(255, 255, 255, 255), anchor="ms",font=label_font)
        image.save(path, optimize=True)
        generated.append(path)
    for mode, relative in manifest["assets"]["maps"].items():
        path = ROOT / "graphics" / relative
        if path.is_file():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        width, height = 1080, 1350
        image = Image.new("RGB", (width, height), _hex(manifest["palettes"][mode]["bg"]))
        draw = ImageDraw.Draw(image)
        tint = (*_hex(manifest["palettes"][mode]["accent"]), 34)
        for x in range(-height, width, 120):
            draw.line((x, 0, x + height, height), fill=tint, width=2)
        label_font=ImageFont.truetype(str(ROOT/"graphics/assets/fonts/NotoSans.ttf"),size=22)
        draw.text((width // 2, height - 35), "MAP BACKGROUND PLACEHOLDER", fill=_hex(manifest["palettes"][mode]["muted"]), anchor="ms",font=label_font)
        image.save(path, optimize=True)
        generated.append(path)
    return generated


if __name__ == "__main__":
    paths = make_placeholders()
    print(f"Generated {len(paths)} placeholder assets.")
