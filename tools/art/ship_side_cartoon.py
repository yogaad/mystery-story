"""Cartoon 2D ship-deck set, side view, for close character shots (kit ship_deck_empty,
BACKGROUND_SHIP_DECK_EMPTY_003) plus two props: the discovery team's rowboat and the pair of
empty lifeboat chocks.

Style: bold ink outlines on props, flat colour with one cel shadow, warm afternoon key light
from the right, sky and sea slightly softer than the deck so characters and props stand out.
Framing numbers (fractions of the 1080x1920 frame) are the ones the scene JSON uses:

  horizon 0.455, rail cap top 0.5665, bulwark foot 0.727, walking line (soles) 0.83
  chocks: anchor bottom-centre at [0.765, 0.80], width 0.42 (both chocks inside 0.555..0.975)

Wide layers are 1.2 frame widths (1296 px) so a later camera move never shows an edge.
Run: python3 tools/art/ship_side_cartoon.py
"""
import math
import os
import random
import sys

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scene_sets import C, rgb, mix, vgrad  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "assets", "scenes")
W, H = 1080, 1920
WW = 1296          # wide layer width
OX = (WW - W) // 2  # frame x -> wide image x
INK = rgb("#22160f")

HORIZON = int(0.455 * H)    # 874
CAP = int(round(0.5665 * H))  # 1088 rail cap top (hands go here)
CAP_B = CAP + 26
FOOT = int(0.727 * H)       # 1396 bulwark foot
DECK0 = FOOT + 22


def save(img, *path):
    p = os.path.join(OUT, *path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    img.save(p, optimize=True)
    return p


def X(x):
    return x + OX


# ------------------------------------------------------------------ sky, sea, waves
def sky():
    im = vgrad(WW, H, rgb("#5f9bd0"), rgb("#cfe4f0"))
    c = C(WW, H)
    c.img = im.resize((WW * 2, H * 2))
    c.d = ImageDraw.Draw(c.img)
    rnd = random.Random(7)
    for cx, cy, s in ((X(760), 560, 1.0), (X(1010), 690, 0.75), (X(260), 700, 0.6), (X(540), 780, 0.45)):
        puffs = [(cx + rnd.uniform(-170, 170) * s, cy + rnd.uniform(-35, 25) * s, rnd.uniform(55, 95) * s) for _ in range(9)]
        for px, py, r in puffs:
            c.ellipse(px, py + r * 0.28, r, r * 0.8, rgb("#b9d3e6"))
        for px, py, r in puffs:
            c.ellipse(px, py, r * 0.94, r * 0.74, rgb("#f7fafb"))
    im = c.out()
    glow = Image.new("RGBA", (WW, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([X(820), 380, X(1300), 860], fill=(255, 236, 190, 120))
    im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(90)))
    return save(im, "ship_side", "sky.png")


def sea():
    c = C(WW, H)
    top, bot = HORIZON, CAP + 60
    for y in range(top, bot, 2):
        u = (y - top) / (bot - top)
        col = mix(rgb("#5d93bf"), rgb("#1f527f"), min(1.0, u * 1.3))
        c.rect(0, y, WW, y + 2, col)
    c.rect(0, top, WW, top + 5, rgb("#9cc3dd"))
    rnd = random.Random(3)
    for _ in range(420):
        y = rnd.uniform(top + 8, bot)
        u = (y - top) / (bot - top)
        x = rnd.uniform(0, WW)
        L = 10 + 46 * u * rnd.uniform(0.5, 1.2)
        c.line([(x, y), (x + L * 0.5, y - 2 - 3 * u), (x + L, y)], fill=rgb("#8dbbdc", 200), lw=2 + 2 * u)
    for _ in range(140):  # sun glitter toward the light
        y = rnd.uniform(top + 6, bot)
        x = X(rnd.uniform(620, 1060))
        c.line([(x, y), (x + rnd.uniform(8, 26), y)], fill=rgb("#fff3cf", 230), lw=2.5)
    return save(c.out(), "ship_side", "sea.png")


def waves():
    """Moving whitecaps strip (tiled, drifts slowly)."""
    w, h = W, 200
    c = C(w, h)
    rnd = random.Random(11)
    for _ in range(120):
        y = rnd.uniform(10, h - 8)
        u = y / h
        x = rnd.uniform(0, w)
        L = 14 + 40 * u
        c.line([(x, y), (x + L * 0.45, y - 3 - 3 * u), (x + L, y)], fill=rgb("#e7f3fa", 210), lw=2 + 2 * u)
    return save(c.out(), "ship_side", "waves.png")


# ------------------------------------------------------------------ rigging: sail, boom, shrouds
def rigging():
    c = C(WW, H)
    foot = lambda x: 470 - 150 * (x / WW) + 34 * math.sin(math.pi * x / WW)
    pts = [(-10, -10), (WW + 10, -10)] + [(x, foot(x)) for x in range(WW + 10, -11, -24)]
    c.poly(pts, rgb("#efe2c3"))
    for i in range(14):  # cel shadow in the belly
        x = i * 100 - 40
        c.poly([(x, -10), (x + 40, -10), (x + 70, foot(x + 70)), (x + 30, foot(x + 30))], rgb("#e2d1ad"))
    for x in range(-60, WW + 60, 108):  # seams
        c.line([(x, -10), (x + 60, foot(x + 60) - 6)], fill=rgb("#cdb68d"), lw=3)
    c.line([(x, foot(x)) for x in range(-10, WW + 11, 12)], fill=rgb("#8f7450"), lw=6)
    # boom with highlight and reef points
    bpts = [(x, foot(x) + 26) for x in range(-20, WW + 21, 12)]
    c.line(bpts, fill=INK, lw=30)
    c.line(bpts, fill=rgb("#94603a"), lw=22)
    c.line([(x, y - 6) for x, y in bpts], fill=rgb("#c58a54"), lw=6)
    for x in range(30, WW, 70):
        y = foot(x)
        c.line([(x, y + 4), (x - 4, y + 30)], fill=rgb("#8f7450"), lw=3)
    # shrouds down to the chainplates on the rail cap (right side), with ratlines and deadeyes
    tops = [X(1220), X(1290), X(1360)]
    bots = [X(820), X(895), X(970)]
    for t, b in zip(tops, bots):
        c.line([(t, -10), (b, CAP - 34)], fill=rgb("#3a291d"), lw=6)
    for k in range(1, 20):
        y = 300 + k * 38
        if y > CAP - 60:
            break
        xs = [t + (b - t) * (y + 10) / (CAP - 24) for t, b in zip(tops, bots)]
        c.line([(xs[0], y), (xs[-1], y)], fill=rgb("#4d3828"), lw=3)
    for b in bots:
        c.ellipse(b, CAP - 30, 12, 15, rgb("#6b4429"), outline=INK, lw=3)
        c.line([(b, CAP - 16), (b, CAP + 4)], fill=rgb("#3f3f44"), lw=7)
    return save(c.out(), "ship_side", "rigging.png")


# ------------------------------------------------------------------ bulwark + deck
def deck():
    c = C(WW, H)
    # bulwark inner face (in shade: the key light comes from beyond the rail)
    c.rect(0, CAP_B, WW, FOOT, rgb("#8a5232"))
    strake = (FOOT - CAP_B) / 4
    for i in range(1, 4):
        y = CAP_B + i * strake
        c.line([(0, y), (WW, y)], fill=rgb("#5e321c"), lw=4)
        c.line([(0, y + 4), (WW, y + 4)], fill=rgb("#9c6340"), lw=2)
    rnd = random.Random(5)
    for i in range(4):
        for _ in range(9):
            x = rnd.uniform(0, WW)
            y = CAP_B + (i + 0.5) * strake
            c.line([(x, y - 8), (x + rnd.uniform(40, 120), y - 6)], fill=rgb("#7c472a"), lw=2)
    for x in range(X(-60), WW, 190):  # stanchions (light edge on the right)
        c.rect(x, CAP_B, x + 36, FOOT, rgb("#9a5e37"), outline=INK, lw=3)
        c.rect(x + 27, CAP_B + 3, x + 33, FOOT - 3, rgb("#c07f4c"))
        c.rect(x + 3, CAP_B + 3, x + 10, FOOT - 3, rgb("#7a4528"))
    c.line([(0, CAP_B), (WW, CAP_B)], fill=INK, lw=4)
    # rail cap: thick plank, lit top
    c.rect(-10, CAP, WW + 10, CAP_B, rgb("#b97f48"), outline=INK, lw=4)
    c.rect(-10, CAP + 3, WW + 10, CAP + 10, rgb("#e0aa6a"))
    c.rect(-10, CAP_B - 6, WW + 10, CAP_B - 2, rgb("#7d4c2b"))
    # waterway + scupper
    c.rect(-10, FOOT, WW + 10, DECK0, rgb("#6e3f22"), outline=INK, lw=3)
    for x in (X(120), X(560), X(990)):
        c.ellipse(x, FOOT - 12, 22, 9, rgb("#2b1a10"))
    # deck planks with perspective (seams spread toward the viewer)
    c.rect(0, DECK0, WW, H, rgb("#c48a50"))
    ys = [DECK0]
    gap = 22.0
    while ys[-1] < H:
        ys.append(ys[-1] + gap)
        gap *= 1.11
    tones = ["#c48a50", "#bb8149", "#cb935a", "#c08650"]
    for i, (a, b) in enumerate(zip(ys, ys[1:])):
        c.rect(0, a, WW, b, rgb(tones[i % 4]))
        c.line([(0, a), (WW, a)], fill=rgb("#7c4a29"), lw=2 + i * 0.35)
        off = rnd.uniform(0, 400)
        for x in range(int(off) - 400, WW, 400):  # butt joints and nails
            c.line([(x, a), (x - (b - a) * 0.25, b)], fill=rgb("#8a5531"), lw=2 + i * 0.3)
            for dx in (14, 26):
                c.ellipse(x + dx, a + (b - a) * 0.5, 2 + i * 0.25, 2 + i * 0.2, rgb("#6b3f22"))
    im = c.out()
    # cast shadow of the bulwark on the deck, warm light patches toward the right
    sh = Image.new("RGBA", (WW, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(sh)
    d.rectangle([0, DECK0, WW, DECK0 + 70], fill=(60, 30, 12, 110))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(18)))
    lt = Image.new("RGBA", (WW, H), (0, 0, 0, 0))
    ImageDraw.Draw(lt).polygon([(X(560), DECK0 + 60), (WW, DECK0 + 40), (WW, H), (X(700), H)], fill=(255, 214, 150, 46))
    im = Image.alpha_composite(im, lt.filter(ImageFilter.GaussianBlur(60)))
    p = save(im, "ship_side", "deck.png")
    # occluder: bulwark + deck below it where the mate climbs (frame x 100..460): hides his legs on the outside ladder
    occ = im.crop((X(100), CAP - 6, X(460), H))
    save(occ, "ship_side", "rail_occluder.png")
    return p


# ------------------------------------------------------------------ props
def chocks():
    """Two empty lifeboat chocks (saddles) on a keel skid, one cut gripe hanging, lighter deck
    where the boat sat. 460x260 at frame scale, bottom centre = deck contact."""
    w, h = 460, 270
    c = C(w, h)
    base = h - 8
    # clean patch of deck where the boat stood (less weathered)
    patch = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    ImageDraw.Draw(patch).rounded_rectangle([20, (base - 30) * 2, (w - 20) * 2, (base + 6) * 2], radius=30, fill=(236, 186, 122, 120))
    c.img = Image.alpha_composite(c.img, patch.filter(ImageFilter.GaussianBlur(10)))
    c.d = ImageDraw.Draw(c.img)
    # keel skid between the chocks
    c.rect(40, base - 26, w - 40, base, rgb("#a8693b"), outline=INK, lw=4)
    c.rect(44, base - 24, w - 44, base - 18, rgb("#d59a5a"))

    def chock(cx):
        hw = 82
        top = base - 205
        scoop = [(cx - hw, base - 24), (cx - hw, top + 20), (cx - hw + 14, top), (cx - hw + 40, top + 6)]
        for i in range(1, 12):  # concave scoop where the hull rested
            u = i / 12
            scoop.append((cx - hw + 40 + (2 * hw - 80) * u, top + 6 + 92 * math.sin(math.pi * u)))
        scoop += [(cx + hw - 40, top + 6), (cx + hw - 14, top), (cx + hw, top + 20), (cx + hw, base - 24)]
        c.poly(scoop, rgb("#cf9150"), outline=INK, lw=5)
        c.poly([(cx - hw + 5, base - 28), (cx - hw + 5, top + 22), (cx - hw + 30, top + 10), (cx - hw + 30, base - 28)], rgb("#9e6133"))
        inner = [(cx - hw + 40 + (2 * hw - 80) * (i / 12), top + 14 + 92 * math.sin(math.pi * i / 12)) for i in range(13)]
        c.line(inner, fill=rgb("#f0bc7c"), lw=6)
        c.line([(cx + hw - 6, top + 26), (cx + hw - 6, base - 30)], fill=rgb("#efb877"), lw=5)
        for yy in (base - 140, base - 90):  # grain
            c.line([(cx - hw + 34, yy), (cx + hw - 12, yy + 4)], fill=rgb("#a86b3b"), lw=3)
        # iron brackets + bolts at the foot
        for sx in (-1, 1):
            x0 = cx + sx * (hw - 2)
            c.poly([(x0, base - 72), (x0 + sx * 18, base - 72), (x0 + sx * 18, base - 24), (x0, base - 24)], rgb("#4a4c52"), outline=INK, lw=3)
            c.line([(x0 + sx * 4, base - 68), (x0 + sx * 4, base - 30)], fill=rgb("#8c8f96"), lw=3)
            for yy in (base - 60, base - 38):
                c.ellipse(x0 + sx * 10, yy, 4, 4, rgb("#9a9da3"), outline=INK, lw=2)
        c.rect(cx - hw - 8, base - 30, cx + hw + 8, base - 18, rgb("#4a4c52"), outline=INK, lw=3)

    chock(112)
    chock(w - 112)
    # cut gripe (lashing) hanging from the right chock, frayed end; a loose length on the deck
    gx = w - 112 + 74
    c.line([(gx, base - 196), (gx + 18, base - 150), (gx + 14, base - 112)], fill=INK, lw=13)
    c.line([(gx, base - 196), (gx + 18, base - 150), (gx + 14, base - 112)], fill=rgb("#d8c08c"), lw=7)
    for dx in (-6, 0, 6):
        c.line([(gx + 14, base - 112), (gx + 14 + dx, base - 100)], fill=rgb("#d8c08c"), lw=3)
    c.line([(20, base - 6), (60, base - 14), (100, base - 4), (130, base - 10)], fill=INK, lw=12)
    c.line([(20, base - 6), (60, base - 14), (100, base - 4), (130, base - 10)], fill=rgb("#d8c08c"), lw=6)
    return save(c.out(), "objects", "lifeboat_cradle_empty.png")


def rowboat():
    """The discovery team's wooden rowboat, side view: raised bow (right) with stem, curved
    sheer, lapstrake planks, thwarts and oars, sitting in the water."""
    w, h = 340, 150
    c = C(w, h)
    wl = 118  # waterline
    sheer = lambda x: 58 - 30 * ((x - 170) / 170) ** 2 - 14 * max(0.0, (x - 240) / 100) ** 2
    keel = lambda x: wl + 14 - 26 * ((x - 160) / 175) ** 4
    # far side interior + thwarts seen over the near gunwale
    c.poly([(30, sheer(30) + 6)] + [(x, sheer(x) - 8) for x in range(40, 311, 10)] + [(312, sheer(312) + 4)]
           + [(x, sheer(x) + 8) for x in range(310, 29, -10)], rgb("#d29a5f"), outline=INK, lw=3)
    for tx in (95, 165, 235):
        c.rect(tx - 9, sheer(tx) - 14, tx + 9, sheer(tx) + 4, rgb("#b27744"), outline=INK, lw=2)
    hull = [(x, sheer(x)) for x in range(20, 321, 10)] + [(324, sheer(320) - 6), (306, keel(306))] + \
           [(x, keel(x)) for x in range(300, 19, -10)] + [(14, sheer(20) + 4)]
    c.poly(hull, rgb("#8f5733"), outline=INK, lw=4)
    for k in (1, 2, 3):  # lapstrake lines follow the sheer
        c.line([(x, sheer(x) + k * 15) for x in range(24, 316, 8)], fill=rgb("#5f3820"), lw=3)
    c.line([(x, sheer(x) + 4) for x in range(22, 320, 8)], fill=rgb("#c98d55"), lw=5)  # gunwale
    c.line([(322, sheer(320) - 8), (330, sheer(320) - 22)], fill=INK, lw=8)  # stem head
    c.line([(322, sheer(320) - 8), (330, sheer(320) - 22)], fill=rgb("#8f5733"), lw=4)
    # two oars shipped along the boat, blades out past the stern
    for k, (x0, x1) in enumerate(((52, 300), (36, 280))):
        y0, y1 = sheer(x0) - 10 - 5 * k, sheer(x1) - 12 - 5 * k
        c.line([(x0 - 40, y0 + 6), (x1, y1)], fill=INK, lw=9)
        c.line([(x0 - 40, y0 + 6), (x1, y1)], fill=rgb("#dcb57c"), lw=5)
        c.ellipse(x0 - 44, y0 + 7, 18, 7, rgb("#dcb57c"), outline=INK, lw=2)
    im = c.out()
    # water over the lower hull (the boat sits in the sea, not on it); band fades out at both ends
    wat = Image.new("RGBA", (w, h), (38, 92, 136, 0))
    band = Image.new("RGBA", (w, h - wl), (38, 92, 136, 255))
    bd = ImageDraw.Draw(band)
    for x in range(0, w, 26):
        bd.arc([x, -6, x + 30, 8], 200, 340, fill=(220, 238, 248, 255), width=3)
    fade = Image.new("L", (w, h - wl), 0)
    fd = ImageDraw.Draw(fade)
    for x in range(w):
        u = min(1.0, min(x, w - x) / 60.0)
        fd.line([(x, 0), (x, h - wl)], fill=int(255 * u))
    band.putalpha(fade)
    wat.paste(band, (0, wl))
    im = Image.alpha_composite(im, wat)
    return save(im, "objects", "discovery_boat.png")


def fore_props():
    """Foreground framing (in shade): coiled rope bottom left, barrel cut by the bottom right edge."""
    c = C(WW, H)
    cx, cy = X(70), 1830
    for i in range(7, 0, -1):
        r = 40 + i * 22
        c.ellipse(cx, cy, r, r * 0.42, rgb("#6e5a3c"), outline=INK, lw=4)
        c.ellipse(cx, cy - 4, r - 8, (r - 8) * 0.42, rgb("#8a734e"))
    c.ellipse(cx, cy, 34, 14, rgb("#3b2e20"), outline=INK, lw=3)
    bx = X(1000)
    c.poly([(bx - 20, 1700), (bx + 230, 1700), (bx + 260, 1930), (bx - 50, 1930)], rgb("#6a3f22"), outline=INK, lw=5)
    for yy in (1740, 1880):
        c.line([(bx - 32, yy), (bx + 245, yy)], fill=rgb("#3d3f44"), lw=16)
        c.line([(bx - 32, yy - 4), (bx + 245, yy - 4)], fill=rgb("#7a7d84"), lw=3)
    c.ellipse(bx + 105, 1700, 128, 22, rgb("#7d4b29"), outline=INK, lw=5)
    return save(c.out(), "ship_side", "fore_props.png")


def main():
    for fn in (sky, sea, waves, rigging, deck, chocks, rowboat, fore_props):
        print(fn())


if __name__ == "__main__":
    main()
