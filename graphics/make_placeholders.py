"""Build deterministic, replaceable art for X Quest's three visual modes."""
from __future__ import annotations
import json, math, random, zlib
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
ROOT=Path(__file__).resolve().parents[1]
MANIFEST=ROOT/'graphics/assets/manifest.json'


def rgb(value):
    value=value.lstrip('#'); return tuple(int(value[i:i+2],16) for i in (0,2,4))

def font(size=30):
    return ImageFont.truetype(str(ROOT/'graphics/assets/fonts/NotoSans.ttf'),size)

def save(image,path):
    if image.mode=='RGB':
        image=image.quantize(colors=32,method=Image.Quantize.FASTOCTREE,dither=Image.Dither.NONE)
    path.parent.mkdir(parents=True,exist_ok=True); image.save(path,optimize=True)
    if path.stat().st_size>300_000: raise ValueError(f'Generated asset exceeds 300 KB: {path}')

def _knight(size,palette,seed):
    w,h=size; top=rgb(palette['bg']); bot=(39,28,74); im=Image.new('RGB',size); px=im.load()
    for y in range(h):
        t=y/max(1,h-1); c=tuple(round(top[i]*(1-t)+bot[i]*t) for i in range(3))
        for x in range(w): px[x,y]=c
    d=ImageDraw.Draw(im,'RGBA'); accent=(*rgb(palette['accent']),42)
    step=max(36,min(w,h)//14)
    for y in range(-step,h+step,step):
        for x in range(-step,w+step,step):
            pts=[(x+step//2,y),(x+step,y+step//4),(x+step,y+3*step//4),(x+step//2,y+step),(x,y+3*step//4),(x,y+step//4)]
            d.line(pts+[pts[0]],fill=accent,width=max(1,step//70))
    glow=Image.new('RGBA',size,(0,0,0,0)); gd=ImageDraw.Draw(glow); gd.ellipse((w*.55,-h*.25,w*1.2,h*.4),fill=(*rgb(palette['accent']),40)); im=Image.alpha_composite(im.convert('RGBA'),glow.filter(ImageFilter.GaussianBlur(max(18,w//20))))
    return im

def _pirate(size,palette,seed):
    w,h=size; rng=random.Random(seed); base=rgb(palette['bg']); im=Image.new('RGB',size,base)
    d=ImageDraw.Draw(im,'RGBA'); ink=(*rgb(palette['muted']),46)
    # Sparse, seeded paper grain keeps the PNG compact while suggesting ink and fibers.
    for _ in range(max(80,(w*h)//1800)):
        x=rng.randrange(w); y=rng.randrange(h); length=rng.randrange(2,max(3,min(18,w//40)))
        d.line((x,y,x+length,y+rng.randrange(-2,3)),fill=(91,61,36,rng.randrange(10,38)),width=1)
    for inset in range(0,min(w,h)//4,8):
        alpha=max(0,30-inset//12)
        d.rectangle((inset,inset,w-1-inset,h-1-inset),outline=(93,55,31,alpha),width=3)
    for r in (min(w,h)//7,min(w,h)//5,min(w,h)//3): d.ellipse((w*.77-r,h*.2-r,w*.77+r,h*.2+r),outline=ink,width=max(2,w//500))
    cx,cy=int(w*.77),int(h*.2); d.line((cx,cy-min(w,h)//3,cx,cy+min(w,h)//3),fill=ink,width=3); d.line((cx-min(w,h)//3,cy,cx+min(w,h)//3,cy),fill=ink,width=3)
    return im

def _meme(size,palette,seed):
    w,h=size; rng=random.Random(seed); im=Image.new('RGB',size,rgb(palette['bg'])); d=ImageDraw.Draw(im,'RGBA'); colors=[(255,61,127,45),(35,221,187,36),(255,202,58,42),(75,94,255,30)]
    d.ellipse((w*.58,-h*.24,w*1.18,h*.42),fill=colors[seed%len(colors)])
    for i in range(4):
        pad=12+i*10; pts=[]
        for x,y in ((pad,pad),(w-pad,pad),(w-pad,h-pad),(pad,h-pad)):
            pts.append((x+rng.randint(-5,5),y+rng.randint(-5,5)))
        d.line(pts+[pts[0]],fill=(38,20,65,150-i*22),width=max(2,w//500))
    stickers=['lol','✓','real','no cap'];
    for i in range(3):
        x=rng.randrange(24,max(25,w-130)); y=rng.choice([rng.randrange(25,max(26,h//5)),rng.randrange(max(26,h*4//5),max(27,h-35))]); d.rounded_rectangle((x,y,x+104,y+38),radius=7,fill=(255,255,255,235),outline=(32,18,50,255),width=2); d.text((x+8,y+7),stickers[(seed+i)%4],font=font(max(13,w//75)),fill=(33,18,54,255))
    return im

def background(mode,card,size,palette,seed):
    im=(_knight if mode=='knight' else _pirate if mode=='pirate' else _meme)(size,palette,seed); d=ImageDraw.Draw(im,'RGBA'); w,h=size
    if mode=='pirate':
        for y in range(30,h,46): d.line((36,y,w-36,y-8),fill=(100,63,35,34),width=2)
    elif mode=='meme':
        d.rounded_rectangle((w*.035,h*.04,w*.965,h*.96),radius=25,outline=(255,255,255,230),width=max(4,w//180))
    else:
        d.rectangle((0,0,w,14),fill=(*rgb(palette['accent']),110))
    return im

def boss_art(mode,boss,size,palette):
    w,h=size; im=Image.new('RGBA',size,(0,0,0,0)); d=ImageDraw.Draw(im); seed=sum(map(ord,mode+boss)); rng=random.Random(seed); colors={'silent-lurker':(40,85,112,255),'echo-chamber-golem':(141,77,169,255),'gatekeeper':(199,121,39,255),'algorithm-dragon':(180,57,96,255),'default':(75,80,100,255)}; c=colors[boss]
    wobble=mode=='meme'; outline=(30,18,35,255) if wobble else (*rgb(palette['accent']),255); width=max(10,w//38)
    def poly(points,fill=c):
        if wobble: points=[(x+rng.randrange(-7,8),y+rng.randrange(-7,8)) for x,y in points]
        d.polygon(points,fill=fill,outline=outline,width=width)
    if mode=='pirate':
        d.ellipse((w*.14,h*.12,w*.86,h*.88),fill=(242,225,186,255),outline=outline,width=width)
    else: d.ellipse((w*.12,h*.1,w*.88,h*.9),fill=c,outline=outline,width=width)
    if boss=='silent-lurker':
        d.rectangle((w*.12,h*.62,w*.88,h*.9),fill=(70,49,44,255) if mode=='pirate' else c)
        for cx in (.39,.61): d.ellipse((w*(cx-.10),h*.38,w*(cx+.10),h*.59),fill=(250,248,232,255),outline=outline,width=max(6,width//2)); d.ellipse((w*(cx-.035),h*.41,w*(cx+.035),h*.56),fill=(26,31,42,255))
        if mode=='meme':
            for y in (h*.65,h*.75): d.line((w*.17,y,w*.82,y),fill=outline,width=5)
    elif boss=='echo-chamber-golem':
        if mode=='meme':
            # Reply Guy Prime: original generic fedora figure and hand-lettered sign.
            d.ellipse((w*.38,h*.23,w*.62,h*.47),fill=(238,193,146,255),outline=outline,width=width//2); d.polygon([(w*.30,h*.30),(w*.70,h*.30),(w*.61,h*.19),(w*.39,h*.19)],fill=(35,24,41,255),outline=outline); d.line((w*.5,h*.47,w*.5,h*.76),fill=outline,width=width); d.line((w*.5,h*.55,w*.28,h*.68),fill=outline,width=width); d.line((w*.5,h*.55,w*.72,h*.68),fill=outline,width=width); d.line((w*.5,h*.76,w*.34,h*.91),fill=outline,width=width); d.line((w*.5,h*.76,w*.66,h*.91),fill=outline,width=width); d.rounded_rectangle((w*.16,h*.68,w*.84,h*.91),radius=8,fill=(255,250,211,255),outline=outline,width=5); d.text((w*.2,h*.75),'400 replies,',font=font(max(15,w//24)),fill=(20,15,25,255)); d.text((w*.29,h*.82),'0 likes',font=font(max(15,w//24)),fill=(20,15,25,255))
        else:
            for y in (.34,.53,.71): d.rounded_rectangle((w*.25,h*y,w*.75,h*(y+.13)),radius=20,fill=(234,214,171,255),outline=outline,width=width//2)
    elif boss=='gatekeeper':
        d.rounded_rectangle((w*.25,h*.38,w*.75,h*.70),radius=24,fill=(245,245,238,255),outline=outline,width=width//2); d.polygon([(w*.42,h*.38),(w*.50,h*.20),(w*.58,h*.38)],fill=(255,206,56,255),outline=outline); d.ellipse((w*.39,h*.51,w*.45,h*.59),fill=(35,28,30,255)); d.ellipse((w*.55,h*.51,w*.61,h*.59),fill=(35,28,30,255));
        if mode=='meme': d.text((w*.26,h*.75),'QUOTE POST',font=font(max(16,w//28)),fill=outline)
    elif boss=='algorithm-dragon':
        # Cloud-like giant shrug with a face.
        for cx,cy,r in ((.31,.51,.20),(.49,.38,.25),(.68,.52,.21)): d.ellipse((w*(cx-r),h*(cy-r),w*(cx+r),h*(cy+r)),fill=c,outline=outline,width=width//2)
        d.line((w*.38,h*.52,w*.46,h*.55),fill=(255,255,255,255),width=width//2); d.line((w*.54,h*.55,w*.62,h*.52),fill=(255,255,255,255),width=width//2); d.arc((w*.43,h*.57,w*.58,h*.72),0,180,fill=(255,255,255,255),width=width//2)
    return im

def badge(mode,bid,palette):
    im=Image.new('RGBA',(512,512),(0,0,0,0)); d=ImageDraw.Draw(im); acc=rgb(palette['accent']); white=(255,255,255,255)
    if mode=='meme':
        d.ellipse((38,38,474,474),fill=white,outline=(31,18,47,255),width=14); d.ellipse((58,58,454,454),fill=(*acc,255),outline=(255,255,255,255),width=12)
        labels={'trailhead':'1ST','conversation-starter':'REPLY','back-for-more':'AGAIN','bridge-builder':'MUTUAL','first-breakout':'MILDLY VIRAL','steady-hand':'CONSISTENT','touched-grass':'OFFLINE','main-character-briefly':'1K+','they-replied':'THEY REPLIED','certified-yapper':'10 THREADS','ghost-busted':'GHOST BUSTED','mom-liked-it':'ONE LIKE'}; label=labels[bid]; d.text((256,224),label,font=ImageFont.truetype(str(ROOT/'graphics/assets/fonts/Bangers-Regular.ttf'),46 if len(label)>10 else 60),fill=(255,255,255,255),anchor='mm',stroke_width=2,stroke_fill=(28,14,43,255)); d.text((256,300),'VERIFIED',font=font(28),fill=(30,18,45,255))
    elif mode=='pirate':
        d.ellipse((34,34,478,478),fill=(240,225,189,255),outline=(93,59,33,255),width=18); d.ellipse((62,62,450,450),outline=(*acc,255),width=10)
        for angle in range(0,360,15):
            import math
            r1,r2=(195,218) if angle%30==0 else (202,214); a=math.radians(angle)
            d.line((256+r1*math.cos(a),256+r1*math.sin(a),256+r2*math.cos(a),256+r2*math.sin(a)),fill=(93,59,33,230),width=4)
        motif={'trailhead':'compass','conversation-starter':'speech','back-for-more':'return','bridge-builder':'bridge','first-breakout':'sun','steady-hand':'flag'}[bid]
        ink=(93,38,44,255); gold=(231,177,75,255)
        if motif=='compass':
            d.polygon([(256,130),(278,230),(380,256),(278,282),(256,382),(234,282),(132,256),(234,230)],fill=ink,outline=gold)
        elif motif=='speech':
            d.rounded_rectangle((145,164,367,322),radius=44,fill=(255,248,224,255),outline=ink,width=16); d.polygon([(205,306),(190,370),(264,321)],fill=(255,248,224,255),outline=ink);
            for x in (211,256,301): d.ellipse((x-10,234,x+10,254),fill=ink)
        elif motif=='return':
            d.arc((142,142,370,370),35,320,fill=ink,width=28); d.polygon([(335,130),(388,185),(313,190)],fill=gold,outline=ink)
        elif motif=='bridge':
            d.line((144,336,368,336),fill=ink,width=20); d.arc((150,160,362,372),180,360,fill=ink,width=22); d.line((174,267,174,350),fill=gold,width=15); d.line((338,267,338,350),fill=gold,width=15)
        elif motif=='sun':
            d.ellipse((194,194,318,318),fill=gold,outline=ink,width=12)
            for angle in range(0,360,45):
                import math
                a=math.radians(angle); d.line((256+78*math.cos(a),256+78*math.sin(a),256+142*math.cos(a),256+142*math.sin(a)),fill=ink,width=13)
        else:
            d.line((210,136,210,382),fill=ink,width=18); d.polygon([(220,148),(356,176),(220,224)],fill=(157,48,60,255),outline=gold); d.polygon([(210,380),(160,406),(260,406)],fill=gold,outline=ink)
    else:
        d.regular_polygon((256,250,205),n_sides=6,rotation=30,fill=(20,30,62,255),outline=(*acc,255),width=18); d.regular_polygon((256,245,130),n_sides=6,rotation=30,fill=(*acc,255))
        ink=(255,223,126,255); motifs={'trailhead':'star','conversation-starter':'speech','back-for-more':'loop','bridge-builder':'bridge','first-breakout':'burst','steady-hand':'flag'}
        motif=motifs[bid]
        if motif=='star': d.regular_polygon((256,245,68),n_sides=4,rotation=45,fill=ink)
        elif motif=='speech': d.rounded_rectangle((188,205,324,286),radius=22,fill=ink); d.polygon([(215,278),(198,316),(249,282)],fill=ink); [d.ellipse((216+x,239,228+x,251),fill=(20,30,62,255)) for x in (0,28,56)]
        elif motif=='loop': d.arc((188,178,326,316),35,320,fill=ink,width=18); d.polygon([(292,176),(337,203),(289,216)],fill=ink)
        elif motif=='bridge': d.arc((184,198,328,310),180,360,fill=ink,width=18); d.line((183,300,329,300),fill=ink,width=16); d.line((198,270,198,318),fill=ink,width=12); d.line((314,270,314,318),fill=ink,width=12)
        elif motif=='burst': d.regular_polygon((256,245,75),n_sides=12,rotation=15,fill=ink)
        else: d.line((218,184,218,312),fill=ink,width=12); d.polygon([(226,190),(314,210),(226,239)],fill=ink)
    return im

def extra_badge(bid,palette):
    im=Image.new('RGBA',(512,512),(0,0,0,0)); d=ImageDraw.Draw(im); c=rgb(palette['accent']);
    d.ellipse((24,24,488,488),fill=(255,255,255,255),outline=(31,18,47,255),width=18); d.ellipse((48,48,464,464),fill=(*c,255),outline=(255,255,255,255),width=12)
    glyph={'touched-grass':'GRASS','main-character-briefly':'1K+','they-replied':'?!','certified-yapper':'10x','ghost-busted':'BOO','mom-liked-it':'♥'}[bid]
    selected=font(105) if len(glyph)>2 else ImageFont.truetype(str(ROOT/'graphics/assets/fonts/Bangers-Regular.ttf'),105)
    d.text((256,235),glyph,font=selected,fill=(255,255,255,255),anchor='mm',stroke_width=2,stroke_fill=(31,18,47,255)); d.rounded_rectangle((108,330,404,378),radius=9,fill=(255,255,255,245),outline=(31,18,47,255),width=5); d.text((256,340),'VERIFIED',font=font(26),fill=(31,18,47,255),anchor='ma')
    return im

def level_icon(mode,level,palette):
    im=Image.new('RGBA',(256,256),(0,0,0,0)); d=ImageDraw.Draw(im); acc=rgb(palette['accent']); levels={'meme':['LURKER','POSTER','YAPPER','MAIN','FINAL']}
    if mode=='meme':
        d.rounded_rectangle((15,28,241,228),radius=24,fill=(255,255,255,255),outline=(35,19,53,255),width=10); d.rounded_rectangle((25,38,231,218),radius=18,fill=(*acc,255)); title=levels['meme'][level-1] if 1<=level<=len(levels['meme']) else 'UNRANKED'; rank=str(level) if level else '—'; d.text((128,122),title,font=ImageFont.truetype(str(ROOT/'graphics/assets/fonts/Bangers-Regular.ttf'),31),fill=(255,255,255,255),anchor='mm',stroke_width=1,stroke_fill=(25,13,39,255)); d.text((128,174),f'RANK {rank}',font=font(19),fill=(25,13,39,255),anchor='mm')
    elif mode=='pirate':
        d.ellipse((18,18,238,238),fill=(240,225,189,255),outline=(83,49,25,255),width=13); d.ellipse((38,38,218,218),outline=(*acc,255),width=7)
        for angle in range(0,360,45):
            import math
            a=math.radians(angle); d.line((128+48*math.cos(a),128+48*math.sin(a),128+84*math.cos(a),128+84*math.sin(a)),fill=(83,49,25,255),width=9)
        d.ellipse((103,103,153,153),fill=(124,38,58,255),outline=(255,242,206,255),width=5)
        label=str(level) if level else '?'; d.text((128,128),label,font=font(36),fill=(255,248,225,255),anchor='mm')
    else:
        d.polygon([(128,12),(223,65),(205,180),(128,244),(51,180),(33,65)],fill=(22,28,54,255),outline=(255,218,127,255),width=9); d.regular_polygon((128,121,64),n_sides=6,rotation=30,fill=(*acc,255)); d.text((128,123),str(level),font=font(62),fill=(255,255,255,255),anchor='mm')
    return im

def map_background(mode,palette):
    im=background(mode,'map',(1080,1350),palette,220)
    d=ImageDraw.Draw(im,'RGBA')
    if mode=='pirate':
        for x,y,r in ((200,440,130),(780,600,175),(480,1000,150),(880,1110,100)): d.ellipse((x-r,y-r,x+r,y+r),fill=(64,123,105,85),outline=(59,39,26,150),width=6)
        # A sea monster silhouette, tucked into the ocean.
        d.arc((90,760,390,1110),195,345,fill=(39,87,76,150),width=20); d.ellipse((125,850,155,880),fill=(39,87,76,180))
    elif mode=='meme':
        zones=['THE LURK SWAMP','REPLY GUY VALLEY','RATIO CLIFFS','ALGORITHM MT.','MAIN CHARACTER ISLAND']
        for i,label in enumerate(zones):
            y=240+i*205; x=80+(i%2)*420
            d.rounded_rectangle((x,y,x+400,y+55),radius=14,fill=(255,255,255,205),outline=(40,18,58,255),width=3); d.text((x+12,y+15),label,font=font(21),fill=(35,18,52,255))
    else:
        for i in range(16):
            y=180+i*80; d.line((0,y,1080,y-160),fill=(145,129,255,35),width=3)
    return im

def make_placeholders():
    m=json.loads(MANIFEST.read_text()); generated=[]
    for mode,palette in m['palettes'].items():
        for card,rel in m['assets']['backgrounds'][mode].items():
            size=tuple(m['cards'][card]['size']); path=ROOT/'graphics'/rel
            seed=zlib.crc32(f'{mode}:{card}'.encode())
            save(background(mode,card,size,palette,seed),path); generated.append(path)
        for bid,rel in m['assets']['bosses'][mode].items():
            path=ROOT/'graphics'/rel; art=boss_art(mode,bid,(512,512),palette); save(art,path); generated.append(path)
        for bid,rel in m['assets']['modeBadges'][mode].items():
            path=ROOT/'graphics'/rel; save(badge(mode,bid,palette),path); generated.append(path)
        for level,rel in m['assets']['modeLevels'][mode].items():
            path=ROOT/'graphics'/rel; save(level_icon(mode,int(level) if level!='default' else 0,palette),path); generated.append(path)
        path=ROOT/'graphics'/m['assets']['maps'][mode]; save(map_background(mode,palette),path); generated.append(path)
    # Mode-specific boss victory seals; byte-distinct art for each boss and mode.
    for mode,palette in m['palettes'].items():
        for boss_index,boss in enumerate(json.loads((ROOT/'config/bosses.json').read_text())['bosses']):
            path=ROOT/'graphics/assets/badges'/mode/f"boss-{boss['id']}.png"; im=Image.new('RGBA',(512,512),(0,0,0,0)); d=ImageDraw.Draw(im); c=rgb(palette['accent'])
            c=tuple((v+boss_index*37)%256 for v in c)
            if mode=='meme': d.ellipse((28,28,484,484),fill=(255,255,255,255),outline=(30,18,44,255),width=16); d.ellipse((55,55,457,457),fill=(*c,255),outline=(255,255,255,255),width=12); d.text((256,245),'GG',font=ImageFont.truetype(str(ROOT/'graphics/assets/fonts/Bangers-Regular.ttf'),100),fill='white',anchor='mm')
            else: d.regular_polygon((256,256,210),n_sides=6,rotation=30,fill=(*c,255),outline=(255,220,145,255),width=20); d.regular_polygon((256,256,155),n_sides=6,rotation=30,outline=(255,255,255,220),width=8)
            d.arc((86+boss_index*3,86,426,426),25+boss_index*25,155+boss_index*25,fill=(255,245,205,255),width=8)
            save(im,path); generated.append(path)
    # Unique fallback victory seals for legacy callers without a mode selection.
    for index,boss in enumerate(json.loads((ROOT/'config/bosses.json').read_text())['bosses']):
        path=ROOT/'graphics/assets/badges'/f"boss-{boss['id']}.png"
        im=Image.new('RGBA',(512,512),(0,0,0,0)); d=ImageDraw.Draw(im)
        colors=[(44,119,154,255),(137,70,157,255),(167,95,36,255),(152,51,77,255)]
        d.ellipse((30,30,482,482),fill=(245,232,200,255),outline=(54,37,31,255),width=18)
        d.regular_polygon((256,256,190),n_sides=8,rotation=index*11,fill=colors[index%len(colors)],outline=(255,247,222,255),width=12)
        if index==0: d.polygon([(256,120),(286,225),(390,256),(286,287),(256,392),(226,287),(122,256),(226,225)],fill=(255,220,122,255))
        elif index==1:
            for y in (188,242,296): d.rounded_rectangle((174,y,338,y+32),radius=10,fill=(255,238,199,255),outline=(42,28,45,255),width=5)
        elif index==2: d.polygon([(256,139),(293,223),(385,236),(318,300),(335,391),(256,349),(177,391),(194,300),(127,236),(219,223)],fill=(246,199,77,255),outline=(67,39,24,255))
        else:
            d.ellipse((188,188,324,324),outline=(255,239,191,255),width=18)
            for angle in range(0,360,45):
                import math
                a=math.radians(angle); d.line((256+78*math.cos(a),256+78*math.sin(a),256+162*math.cos(a),256+162*math.sin(a)),fill=(255,239,191,255),width=13)
        save(im,path); generated.append(path)
    legacy=ROOT/'graphics/assets/badges/generated-badge-sheet.png'
    if legacy.exists():
        dst=ROOT/'art-source/generated-badge-sheet.png'; dst.parent.mkdir(parents=True,exist_ok=True); legacy.replace(dst)
    return generated

if __name__=='__main__':
    paths=make_placeholders(); print(f'Generated {len(paths)} deterministic placeholder assets.')
