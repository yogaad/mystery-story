"""Draw transparent, independently animated parts at 2x. Run from repo root."""
import math
import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

out = Path('assets/motifs')
out.mkdir(parents=True, exist_ok=True)
ink, brass, gold, ivory = '#142533', '#ad7040', '#efbb63', '#fff2cb'
rng = random.Random(31)


def start(w, h):
    global im, d
    im = Image.new('RGBA', (2*w, 2*h))
    d = ImageDraw.Draw(im)


def save(name, blur=0):
    src = im.filter(ImageFilter.GaussianBlur(blur*2)) if blur else im
    src.resize((im.width//2, im.height//2), Image.Resampling.LANCZOS).save(out/(name+'.png'))


start(1080, 1200)
for r in range(1080, 0, -8):
    d.ellipse((1080-r,1200-r,1080+r,1200+r), fill=(4,16,28,int(220*(1-(r/1080)**3))))
save('shadow', 16)

start(640,640)
for r, col in [(604,ink),(590,brass),(581,gold),(575,ink),(539,brass),(531,'#0c202a')]:
    d.ellipse((640-r,640-r,640+r,640+r),fill=col)
for i in range(96):
    a=i*math.pi/48
    x,y=math.cos(a),math.sin(a)
    r=512 if i%4 else 490
    d.line((640+524*x,640+524*y,640+r*x,640+r*y),fill='#73989d',width=3)
    if i%8==0:
        u,v=640+556*x,640+556*y
        d.ellipse((u-12,v-12,u+12,v+12),fill=brass,outline=gold,width=3)
for r in (180,360,466):
    d.ellipse((640-r,640-r,640+r,640+r),outline='#26505b',width=2)
save('housing')
start(480,480)
for i in range(4):
    blade=Image.new('RGBA',im.size)
    b=ImageDraw.Draw(blade)
    b.polygon([(441,480),(330,349),(268,186),(301,92),(411,32),(545,28),(657,81),(676,161),(541,366),(525,480)],fill=brass,outline=ink,width=9)
    b.polygon([(455,432),(344,319),(289,182),(321,108),(421,51),(548,49),(630,88),(476,239)],fill=gold)
    b.line([(312,159),(347,107),(428,67),(507,59)],fill=ivory,width=9)
    im.alpha_composite(blade.rotate(i*90))
for r,col in [(107,ink),(93,gold),(73,brass),(55,ink),(28,ivory)]:
    d.ellipse((480-r,480-r,480+r,480+r),fill=col)
save('rotor')

start(520,420)
d.rounded_rectangle((18,22,1020,820),30,fill='#67402b',outline=ink,width=12)
for x,sign in [(520,-1),(520,1)]:
    def point(u,v): return x+sign*u,v-27*math.sin(math.pi*u/465)
    d.polygon([point(u,v) for v,us in [(70,range(0,466,5)),(770,range(465,-1,-5))] for u in us],fill='#ecd1a1' if sign>0 else '#d7b581')
    for y in range(158,735,47):
        for u in range(44,414,7):
            d.line([point(u,y),point(u+7,y)],fill='#a9916b',width=2)
        for u in range(50,rng.randrange(235,405),65):
            d.line([point(u+j,y-9+rng.randrange(-15,9)) for j in range(0,60,5)],fill='#604d39',width=4)
    d.line([point(42,108),point(286,86)],fill=ink,width=13)
d.line((520,70,520,770),fill='#937047',width=10)
save('ledger')
start(200,24)
d.polygon([(0,20),(215,4),(398,11),(392,36),(104,42),(4,38)],fill=(183,54,28,165))
save('underline')

start(300,480)
d.ellipse((205,30,395,256),outline=ink,width=36)
d.ellipse((205,30,395,256),outline=gold,width=8)
d.rounded_rectangle((112,240,488,800),102,fill='#763b20',outline=ink,width=30)
for r in range(156,1,-2):
    d.ellipse((300-r,520-1.55*r,300+r,520+1.55*r),fill=(255,211-r//2,113-r//2))
d.polygon([(70,292),(180,185),(211,148),(389,148),(420,185),(530,292)],fill=ink,outline=gold,width=10)
for y in (289,765,840):
    d.rounded_rectangle((64,y,536,y+57),22,fill=ink,outline=brass,width=10)
for x in (113,453):
    d.rectangle((x,340,x+34,770),fill=ink,outline=brass,width=5)
for x in (150,450):d.line((x,345,600-x,765),fill=ink,width=16)
save('lamp')
start(800,360)
for x in range(0,1600,4):
    h=x*.21
    d.rectangle((x,360-h,x+4,360+h),fill=(255,200,95,int(143*(1-x/1600))))
save('beam',12)
start(400,400)
for r in range(395,0,-4):d.ellipse((400-r,400-r,400+r,400+r),fill=(255,206,76,int(230*(1-r/400)**2)))
save('glow',6)

start(660,540)
for pts,col in [([(48,380),(300,170),(476,226),(618,22),(760,190),(882,130),(1264,380)],'#b3d6dc'),
                ([(48,380),(300,170),(213,340),(632,380)],'#edf9f1'),([(476,226),(618,22),(560,274),(422,378)],'#fffef2'),
                ([(618,22),(760,190),(644,376),(560,274)],'#6ca0b6'),([(760,190),(882,130),(817,380),(644,376)],'#e4f7f6'),
                ([(48,380),(1264,380),(1097,604),(828,686),(647,1046),(406,844),(311,600)],'#21536b'),
                ([(48,380),(648,380),(406,844)],'#467f94'),([(648,380),(828,686),(647,1046),(406,844)],'#173b53'),
                ([(648,380),(1264,380),(828,686)],'#316882')]:d.polygon(pts,fill=col)
full = im
im = full.crop((0,0,1320,380))
save('berg')
im = full.crop((0,380,1320,1080))
save('submerged')
start(800,72)
for i in range(4):
    d.line([(x,28+i*25+9*math.sin(.026*x+i)) for x in range(10+i*87,1580-i*95,3)],fill=(175,230,237,228-i*49),width=7-i)
save('waterline')
