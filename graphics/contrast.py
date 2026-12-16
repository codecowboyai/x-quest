"""WCAG helpers used by graphics QA for manifest text slots."""
from __future__ import annotations
import json
import sys
from pathlib import Path
from PIL import Image, ImageStat
ROOT=Path(__file__).resolve().parents[1]

def luminance(color):
    def channel(value):
        value=value/255
        return value/12.92 if value<=0.04045 else ((value+0.055)/1.055)**2.4
    r,g,b=color[:3]
    return .2126*channel(r)+.7152*channel(g)+.0722*channel(b)

def contrast_ratio(first,second):
    a,b=sorted((luminance(first),luminance(second)),reverse=True)
    return (a+.05)/(b+.05)

def manifest_text_contrasts(manifest_path: Path|str=ROOT/'graphics/assets/manifest.json'):
    path=Path(manifest_path); manifest=json.loads(path.read_text(encoding='utf-8')); root=path.parent.parent
    rows=[]
    for mode,palette in manifest['palettes'].items():
        accent=tuple(int(palette['accent'].lstrip('#')[i:i+2],16) for i in (0,2,4))
        for surface in ('bg','panel'):
            background=tuple(int(palette[surface].lstrip('#')[i:i+2],16) for i in (0,2,4))
            rows.append({'mode':mode,'card':'palette','slot':f'accent on {surface}','ratio':contrast_ratio(accent,background),'minimum':4.5,'background':background,'foreground':accent})
        for card,definition in manifest['cards'].items():
            background=root/manifest['assets']['backgrounds'][mode][card]
            with Image.open(background) as opened:
                image=opened.convert('RGB')
                for slot,box in definition.get('boxes',{}).items():
                    x,y,w,h=box; crop=image.crop((x,y,x+w,y+h))
                    background_color=tuple(round(value) for value in ImageStat.Stat(crop).mean)
                    title=slot in {'title','headline','name'}
                    foreground=tuple(int(palette.get('title' if title else 'body',palette['text']).lstrip('#')[i:i+2],16) for i in (0,2,4))
                    rows.append({'mode':mode,'card':card,'slot':slot,'ratio':contrast_ratio(foreground,background_color),'minimum':3.0 if title else 4.5,'background':background_color,'foreground':foreground})
                    if mode=='meme':
                        accent=tuple(int(palette['accent'].lstrip('#')[i:i+2],16) for i in (0,2,4))
                        rows.append({'mode':mode,'card':card,'slot':f'accent text · {slot}','ratio':contrast_ratio(accent,background_color),'minimum':4.5,'background':background_color,'foreground':accent})
    return rows


def main() -> int:
    rows=manifest_text_contrasts()
    print(f"{'MODE':<8} {'CARD':<18} {'SLOT':<20} {'RATIO':>7} {'MIN':>5} RESULT")
    failures=[]
    for row in rows:
        ok=row['ratio']>=row['minimum']
        print(f"{row['mode']:<8} {row['card']:<18} {row['slot']:<20} {row['ratio']:>7.2f} {row['minimum']:>5.1f} {'PASS' if ok else 'FAIL'}")
        if not ok: failures.append(row)
    print(f"\n{len(rows)-len(failures)}/{len(rows)} text slots pass WCAG contrast thresholds.")
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
