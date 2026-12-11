"""Mary Celeste key frame, three-quarter view: the moment the sailor realises the ship's boat is gone.

The deck is built in a real two-point perspective (camera 1.75 m above the deck, horizon at
y = 520 px, vanishing points left and far right) so the rail, planks, the two empty chocks and
the cast shadows all agree. The sailor is a one-off illustrated 3/4 pose (the side-view rig
cannot turn to this angle). Every element is a separate PNG (1080x1920, transparent) so the
frame can be laid out as scene layers:

  background.png   sky, clouds, sea, sail and boom, bulwark and deck
  boat.png         the discovery team's rowboat, far out beyond the rail
  shadows.png      contact + cast shadows (sailor boots, chocks, skids) - multiply
  chocks.png       the two empty lifeboat chocks on their skids, cut lashing, clean deck patch
  sailor_3q.png    the sailor, three-quarter pose, leaning toward the chocks
  foreground.png   rope coil and barrel framing the bottom corners

Run: python3 tools/art/mary_celeste_3q.py  (also writes the composite frame)
"""
import math
import os
import random
import sys

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cartoon_kit import INK, Pen, rgb, smooth  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "assets", "scenes", "mary_celeste_3q")
W, H = 1080, 1920

# ------------------------------------------------------------------ camera
CX, HY, F, CAMZ = 540.0, 520.0, 1776.0, 1.75
_tl = math.atan((-341 - CX) / F)
_tr = _tl + math.pi / 2
UX = (math.sin(_tl), math.cos(_tl))  # world X (along the ship, toward the bow = left VP)
UY = (math.sin(_tr), math.cos(_tr))  # world Y (across the ship, toward the rail = right VP)
YR = 2.67       # inner face of the bulwark
RAIL_Z = 0.86   # cap height
SUN = (-0.28, -0.85)  # shadow offset on the deck per metre of height (toward the viewer, left)


def P(X, Y, Z=0.0):
    r = X * UX[0] + Y * UY[0]
    d = X * UX[1] + Y * UY[1]
    return (CX + F * r / d, HY - F * (Z - CAMZ) / d)


def depth(X, Y):
    return X * UX[1] + Y * UY[1]


def save(img, name):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name)
    img.save(p, optimize=True)
    return p


# sky and sea colours: the day palette; tools/art/mary_celeste_3q_dusk.py swaps it for the dusk test
DAY = dict(sky_top=(86, 146, 205), sky_low=(192, 221, 238), cloud_shade=rgb("#b8d2e6"), cloud=rgb("#f4f8fa"),
           sea_top=(88, 140, 186), sea_low=(26, 74, 118), horizon=rgb("#a8c9de"), ripple=rgb("#9cc6e0", 210),
           whitecap=rgb("#f2f8fb", 230), glitter=rgb("#fff1c8", 230), glitter_n=160)
PAL = dict(DAY)


# ------------------------------------------------------------------ background
def background(name="background.png"):
    im = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(im)
    for y in range(int(HY) + 1):  # sky
        u = y / HY
        c = tuple(int(a + (b - a) * u) for a, b in zip(PAL["sky_top"], PAL["sky_low"]))
        d.line([(0, y), (W, y)], fill=c + (255,))
    pen = Pen(W, H)
    pen.img = im.resize((W * 3, H * 3))
    rnd = random.Random(4)
    for cx, cy, s in ((760, 300, 1.0), (1010, 400, 0.8), (600, 430, 0.55), (300, 470, 0.5)):  # soft clouds near the horizon
        puffs = [(cx + rnd.uniform(-160, 160) * s, cy + rnd.uniform(-40, 20) * s, rnd.uniform(50, 85) * s) for _ in range(10)]
        for px, py, r in puffs:
            pen.ellipse(px, py + r * 0.3, r, r * 0.75, PAL["cloud_shade"])
        for px, py, r in puffs:
            pen.ellipse(px, py, r * 0.92, r * 0.7, PAL["cloud"])
        pen.flat([(cx - 200 * s, cy + 18 * s), (cx + 200 * s, cy + 18 * s), (cx + 200 * s, cy + 60 * s), (cx - 200 * s, cy + 60 * s)],
                 tuple(int(v) for v in (184, 210, 230)) + (0,))
    # sea
    sea_top = HY
    for y in range(int(sea_top), int(sea_top) + 700, 3):
        u = min(1.0, (y - sea_top) / 420)
        c = tuple(int(a + (b - a) * u) for a, b in zip(PAL["sea_top"], PAL["sea_low"]))
        pen.flat([(0, y), (W, y), (W, y + 3), (0, y + 3)], c + (255,))
    pen.flat([(0, sea_top), (W, sea_top), (W, sea_top + 4), (0, sea_top + 4)], PAL["horizon"])
    for _ in range(520):
        y = rnd.uniform(sea_top + 6, sea_top + 640)
        u = (y - sea_top) / 640
        x = rnd.uniform(-20, W)
        L = 8 + 60 * u * rnd.uniform(0.5, 1.2)
        pen.stroke([(x, y), (x + L * 0.5, y - 2 - 4 * u), (x + L, y)], 1.0 + 2.5 * u, 0.6, color=PAL["ripple"])
    for _ in range(60):  # whitecaps
        y = rnd.uniform(sea_top + 30, sea_top + 600)
        u = (y - sea_top) / 600
        x = rnd.uniform(0, W)
        pen.stroke([(x, y), (x + 14 + 30 * u, y - 3), (x + 30 + 50 * u, y + 1)], 2 + 4 * u, 1, color=PAL["whitecap"])
    for _ in range(PAL["glitter_n"]):  # glitter toward the sun (right)
        y = rnd.uniform(sea_top + 4, sea_top + 300)
        x = rnd.uniform(640, W)
        pen.stroke([(x, y), (x + rnd.uniform(8, 26), y)], 2.5, 1.2, color=PAL["glitter"], smooth_pts=False)
    # sail across the top (left high corner), boom along its foot
    foot = [(-40, 330), (120, 300), (360, 236), (620, 164), (880, 100), (1120, 40)]
    sail = [(-40, -40), (1120, -40)] + smooth(list(reversed(foot)), closed=False)
    pen.flat(sail, rgb("#efe1c1"), ink=(2.0, 4.0))
    for k in range(9):
        x = -40 + k * 150
        pen.stroke([(x + 40, -20), (x + 100, 180 - k * 18)], 3, 1.5, color=rgb("#d7c39d"))
    pen.soft([(-40, 200), (300, 160), (560, 100), (900, 40), (1120, 0), (1120, 70), (880, 130), (600, 200), (330, 270), (-40, 360)],
             rgb("#c9b48b", 150), blur=14)
    boom = smooth(foot, closed=False)
    pen.stroke([(x, y + 22) for x, y in boom], 26, 22, smooth_pts=False)
    pen.stroke([(x, y + 22) for x, y in boom], 18, 15, color=rgb("#8e5a33"), smooth_pts=False)
    pen.stroke([(x, y + 16) for x, y in boom], 5, 3, color=rgb("#c58b55"), smooth_pts=False)
    pen.stroke([(980, 140), (1040, 360), (1090, 520)], 4, 3, color=rgb("#3d2b1e"))  # sheet rope
    # ---------------- ship: deck first (everything below the rail foot)
    deck_poly = [P(1.0, YR), P(400, YR), (-200, HY + 2), (-200, H + 50), (W + 300, H + 50), (W + 300, P(1.0, YR)[1])]
    pen.flat(deck_poly, rgb("#c58a51"))
    tones = ["#c58a51", "#bd8249", "#cc955c", "#c08650", "#c88e55"]
    Y = YR
    k = 0
    while Y > -8:
        y1 = Y - 0.17
        xa = max(1.0, (1.3 - UY[1] * y1) / UX[1])  # stay in front of the camera
        quad = [P(xa, Y), P(300, Y), P(300, y1), P(xa, y1)]
        pen.flat(quad, rgb(tones[k % 5]))
        pen.stroke([P(xa, y1), P(300, y1)], 3.2, 1.0, color=rgb("#7e4b29"), smooth_pts=False, taper_both=False)
        off = (k * 1.37) % 2.6
        for X in [xa + off + j * 2.6 for j in range(14)]:
            a, b = P(X, Y), P(X, y1)
            dd = depth(X, Y)
            pen.stroke([a, b], max(0.6, 5.5 / dd), max(0.6, 5.5 / dd), color=rgb("#8a5531"), smooth_pts=False)
            for e in (0.2, 0.75):
                nx, ny = P(X + 0.07, Y - 0.17 * e)
                pen.ellipse(nx, ny, max(0.6, 4.5 / dd), max(0.5, 3.2 / dd), rgb("#6e3f22"))
        Y = y1
        k += 1
    # bulwark inner face (in shade: the sun is beyond the rail)
    Xs = [1.0 + i * 0.25 for i in range(0, 1600)]
    face = [P(1.0, YR, 0), P(400, YR, 0), P(400, YR, RAIL_Z - 0.06), P(1.0, YR, RAIL_Z - 0.06)]
    pen.flat(face, rgb("#8b5333"))
    for z in (0.2, 0.4, 0.6):
        pen.stroke([P(1.0, YR, z), P(400, YR, z)], 4, 1, color=rgb("#5f331d"), smooth_pts=False, taper_both=False)
        pen.stroke([P(1.0, YR, z - 0.02), P(400, YR, z - 0.02)], 2, 0.5, color=rgb("#a2683f"), smooth_pts=False, taper_both=False)
    for X in [1.3 + i * 1.05 for i in range(60)]:  # stanchions: lit side face toward the viewer
        x0, x1 = X, X + 0.12
        yi = YR - 0.09
        front = [P(x0, yi, 0), P(x1, yi, 0), P(x1, yi, RAIL_Z - 0.06), P(x0, yi, RAIL_Z - 0.06)]
        side = [P(x0, yi, 0), P(x0, YR, 0), P(x0, YR, RAIL_Z - 0.06), P(x0, yi, RAIL_Z - 0.06)]
        pen.flat(side, rgb("#6f3f24"))
        pen.flat(front, rgb("#a3663b"), ink=(1.5, 3.5) if depth(X, YR) < 12 else None)
    # waterway along the foot
    pen.flat([P(1.0, YR - 0.12, 0), P(400, YR - 0.12, 0), P(400, YR, 0.06), P(1.0, YR, 0.06)], rgb("#6f3e21"))
    # rail cap: lit top, darker fascia
    pen.flat([P(1.0, YR - 0.03, RAIL_Z), P(400, YR - 0.03, RAIL_Z), P(400, YR + 0.16, RAIL_Z), P(1.0, YR + 0.16, RAIL_Z)], rgb("#e2ae70"))
    pen.flat([P(1.0, YR - 0.03, RAIL_Z), P(400, YR - 0.03, RAIL_Z), P(400, YR - 0.03, RAIL_Z - 0.07), P(1.0, YR - 0.03, RAIL_Z - 0.07)],
             rgb("#a76c3e"))
    pen.stroke([P(1.0, YR - 0.03, RAIL_Z), P(400, YR - 0.03, RAIL_Z)], 6, 1.5, smooth_pts=False, taper_both=False)
    pen.stroke([P(1.0, YR - 0.03, RAIL_Z - 0.07), P(400, YR - 0.03, RAIL_Z - 0.07)], 5, 1.2, smooth_pts=False, taper_both=False)
    pen.stroke([P(1.0, YR, 0), P(400, YR, 0)], 5, 1.0, smooth_pts=False, taper_both=False)
    im = pen.out()
    # warm sunlight on the deck toward the right, shadow strip of the bulwark on the deck
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).polygon([P(1.0, YR), P(400, YR), P(400, YR - 0.32), P(1.0, YR - 0.32)], fill=(70, 34, 14, 120))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(6)))
    return save(im, name)


# ------------------------------------------------------------------ the discovery boat (far, beyond the rail)
def boat():
    pen = Pen(W, H)
    cx, cy, s = 905, 655, 0.92  # waterline centre, scale
    T = lambda pts: [(cx + x * s, cy + y * s) for x, y in pts]
    # 3/4 view rowboat, bow toward the right and away from us
    hull = T([(-112, -18), (-60, -4), (10, 4), (80, -6), (128, -40), (138, -52), (128, -36), (96, 10), (30, 26), (-50, 22), (-108, 6)])
    inner = T([(-104, -20), (-50, -16), (20, -14), (80, -22), (124, -44), (84, -34), (20, -32), (-50, -32), (-100, -26)])
    pen.shape(hull, rgb("#8b5733"), shade=rgb("#5f3a20"), light=rgb("#b9804c"), sd=(-6, 6), ld=(3, -3), ink=(1.4, 3.6))
    pen.shape(inner, rgb("#d6a067"), shade=rgb("#b07a48"), sd=(4, 4), ink=(1.0, 2.0))
    for x in (-58, 0, 56):  # thwarts
        pen.flat(T([(x - 6, -14), (x + 8, -16), (x + 14, -32), (x, -31)]), rgb("#a46b3d"), ink=(0.8, 1.6))
    for k, (a, b) in enumerate((((-130, -46), (60, -36)), ((-124, -40), (70, -28)))):  # oars shipped, blades out
        pen.stroke(T([a, b]), 4.2, 3.4, color=INK, smooth_pts=False)
        pen.stroke(T([a, b]), 2.4, 2.0, color=rgb("#e0bd85"), smooth_pts=False)
    pen.ellipse(cx - 132 * s, cy - 44 * s, 13 * s, 5 * s, rgb("#e0bd85"), ink=(0.8, 1.6))
    for i in range(4):
        pen.stroke(T([(-40 + i * 50, -8 + i * 2), (-10 + i * 50, -12 + i * 2)]), 1.8, 0.8, color=rgb("#5f3a20"))
    im = pen.out()
    # water laps over the lower hull, small wake
    wat = Pen(W, H)
    wat.flat(T([(-150, 8), (160, -8), (170, 40), (-160, 50)]), rgb("#2c5f8e"))
    for i in range(7):
        x = -140 + i * 45
        wat.stroke(T([(x, 6 - i * 2), (x + 20, 2 - i * 2), (x + 40, 5 - i * 2)]), 2.5, 1, color=rgb("#e8f3f9", 230))
    w2 = wat.out()
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).ellipse([cx - 175 * s, cy - 6 * s, cx + 175 * s, cy + 42 * s], fill=255)
    w2.putalpha(Image.composite(w2.split()[3], Image.new("L", (W, H), 0), m.filter(ImageFilter.GaussianBlur(8))))
    im = Image.alpha_composite(im, w2)
    # atmospheric distance: slightly lighter and bluer
    haze = Image.new("RGBA", (W, H), (150, 185, 210, 0))
    haze.putalpha(im.split()[3].point(lambda v: v * 50 // 255))
    im = Image.alpha_composite(im, haze)
    return save(im, "boat.png")


# ------------------------------------------------------------------ chocks
CH_X = (2.9, 4.2)      # near / far chock (along the ship)
CH_Y = (1.5, 2.45)     # inboard end / rail end
CH_T = 0.17            # thickness along X
SKID_Y = (1.62, 2.28)


def chock_profile(n=16):
    """(y, z) of the top edge: high horns at both ends, a deep scoop where the hull sat."""
    y0, y1 = CH_Y
    pts = [(y0, 0.12), (y0, 0.56), (y0 + 0.07, 0.6), (y0 + 0.16, 0.56)]
    for i in range(1, n):
        u = i / n
        pts.append((y0 + 0.16 + (y1 - y0 - 0.32) * u, 0.56 - 0.31 * math.sin(math.pi * u) ** 0.8))
    pts += [(y1 - 0.16, 0.56), (y1 - 0.07, 0.62), (y1, 0.58), (y1, 0.12)]
    return pts


def chocks():
    pen = Pen(W, H)
    # clean, less weathered patch of deck where the boat stood
    patch = [P(CH_X[0] - 0.3, SKID_Y[0] - 0.05), P(CH_X[1] + 0.6, SKID_Y[0] - 0.05), P(CH_X[1] + 0.6, SKID_Y[1] + 0.05),
             P(CH_X[0] - 0.3, SKID_Y[1] + 0.05)]
    pen.soft(patch, rgb("#eab77a", 120), blur=8, smooth_pts=False)
    lit, mid, dark, top_c = rgb("#d99a58"), rgb("#b9773f"), rgb("#8a5330"), rgb("#f0be7e")
    iron, iron_l = rgb("#4a4c53"), rgb("#8f939b")
    # skids along the ship under both chocks (far one first)
    for ys in reversed(SKID_Y):
        xa, xb = CH_X[0] - 0.35, CH_X[1] + 0.55
        hgt, wd = 0.13, 0.12
        top = [P(xa, ys, hgt), P(xb, ys, hgt), P(xb, ys + wd, hgt), P(xa, ys + wd, hgt)]
        side = [P(xa, ys, 0), P(xb, ys, 0), P(xb, ys, hgt), P(xa, ys, hgt)]
        end = [P(xa, ys, 0), P(xa, ys + wd, 0), P(xa, ys + wd, hgt), P(xa, ys, hgt)]
        pen.flat(side, mid, ink=(1.5, 4.5))
        pen.flat(top, top_c, ink=(1.5, 3.5))
        pen.flat(end, lit, ink=(1.5, 4.5))
        for X in (CH_X[0] + 0.5, CH_X[1] + 0.35):
            a, b = P(X, ys, 0.02), P(X, ys, 0.11)
            pen.ellipse((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 4, 4, iron_l, ink=(1, 1.5))
    for X in reversed(CH_X):  # far chock first
        prof = chock_profile()
        xb = X + CH_T
        # top band (scoop surface) between front and back edges
        band = [P(X, y, z) for y, z in prof[1:-1]] + [P(xb, y, z) for y, z in reversed(prof[1:-1])]
        pen.flat(band, top_c, ink=None)
        # back face peeks above the scoop only at the horns: draw back face first under the band
        face = [P(X, CH_Y[0], 0.0)] + [P(X, y, z) for y, z in prof] + [P(X, CH_Y[1], 0.0)]
        pen.shape(face, lit, shade=mid, light=top_c, sd=(-16, 10), ld=(0, -6), ink=(2.0, 6.0), smooth_pts=False)
        end = [P(X, CH_Y[0], 0), P(xb, CH_Y[0], 0), P(xb, CH_Y[0], 0.56), P(X + 0.07, CH_Y[0], 0.6), P(X, CH_Y[0], 0.56)]
        pen.flat(end, dark, ink=(2.0, 6.0))
        # grain lines following the scoop
        for k in (0.07, 0.14):
            pen.stroke([P(X, y, z - k) for y, z in prof[4:-4]], 2.2, 0.8, color=rgb("#a9693a"))
        pen.stroke([P(X, CH_Y[0] + 0.1, 0.3), P(X, CH_Y[0] + 0.1, 0.48)], 2, 0.8, color=rgb("#a9693a"))
        # iron knees where the chock meets the skids
        for ys in SKID_Y:
            q = [P(X - 0.005, ys - 0.02, 0.13), P(X - 0.005, ys + 0.14, 0.13), P(X - 0.005, ys + 0.14, 0.23), P(X - 0.005, ys - 0.02, 0.23)]
            pen.flat(q, iron, ink=(1.2, 3.0))
            for yb in (ys + 0.02, ys + 0.1):
                cxy = P(X - 0.006, yb, 0.18)
                dd = depth(X, yb)
                pen.ellipse(cxy[0], cxy[1], 14 / dd, 14 / dd, iron_l, ink=(0.8, 1.5))
            pen.stroke([P(X - 0.006, ys - 0.01, 0.215), P(X - 0.006, ys + 0.13, 0.215)], 2, 1, color=iron_l, smooth_pts=False)
    # cut lashing (gripe) hanging from the near chock's outboard horn, frayed end
    X = CH_X[0]
    a = P(X - 0.01, CH_Y[1] - 0.05, 0.6)
    b = P(X - 0.02, CH_Y[1] - 0.02, 0.4)
    c = P(X - 0.03, CH_Y[1] - 0.06, 0.24)
    pen.stroke([a, b, c], 14, 10)
    pen.stroke([a, b, c], 8, 6, color=rgb("#dcc48f"))
    for dx in (-7, 0, 7):
        pen.stroke([c, (c[0] + dx, c[1] + 16)], 3, 1, color=rgb("#dcc48f"))
    # loose cut end on the deck by the near chock
    r0, r1, r2 = P(X - 0.25, 1.95), P(X - 0.5, 1.75), P(X - 0.4, 1.5)
    pen.stroke([r0, r1, r2], 12, 8)
    pen.stroke([r0, r1, r2], 7, 5, color=rgb("#dcc48f"))
    return save(pen.out(), "chocks.png")


# ------------------------------------------------------------------ shadows
def shadows():
    pen = Pen(W, H)
    dark = (60, 30, 12)
    sx, sy = SUN
    for X in CH_X:  # cast shadow of each chock (silhouette projected along the sun)
        pts = []
        for y, z in chock_profile(8):
            pts.append(P(X + sx * z, y + sy * z))
        pts = [P(X, CH_Y[0])] + pts + [P(X, CH_Y[1]), P(X + CH_T, CH_Y[1]), P(X + CH_T, CH_Y[0])]
        pen.soft(pts, dark + (110,), blur=4, smooth_pts=False)
        pen.soft([P(X - 0.03, CH_Y[0] - 0.02), P(X + CH_T + 0.03, CH_Y[0] - 0.02), P(X + CH_T + 0.03, CH_Y[1] + 0.02),
                  P(X - 0.03, CH_Y[1] + 0.02)], dark + (170,), blur=3, smooth_pts=False)  # contact
    for ys in SKID_Y:
        pen.soft([P(CH_X[0] - 0.38, ys - 0.03), P(CH_X[1] + 0.58, ys - 0.03), P(CH_X[1] + 0.58 + sx * 0.13, ys + sy * 0.13),
                  P(CH_X[0] - 0.38 + sx * 0.13, ys + sy * 0.13)], dark + (120,), blur=3, smooth_pts=False)
    # sailor: long cast shadow toward the lower left, dark contact under both boots
    (hx, hy) = SAILOR_GROUND
    tip = (hx + sx * 1.7, hy + sy * 1.7)
    body = [P(hx - 0.25, hy + 0.15), P(hx + 0.25, hy - 0.15), P(tip[0] + 0.25, tip[1] - 0.05), P(tip[0] + 0.05, tip[1] - 0.25),
            P(tip[0] - 0.2, tip[1] + 0.05)]
    pen.soft(body, dark + (95,), blur=9)
    for poly, alpha, blur in SAILOR_CONTACT:
        pen.soft(poly, dark + (alpha,), blur=blur, smooth_pts=True)
    im = pen.out().filter(ImageFilter.GaussianBlur(1.5))
    return save(im, "shadows.png")


# sailor placement (world ground point between his feet, and the boot contact ellipses in px)
SAILOR_GROUND = (3.75, 0.85)
# contact shadows hug only the sole parts that touch the deck: the whole flat front sole, the ball of the back foot,
# and a faint separate patch under the lifted back heel
SAILOR_CONTACT = [
    ([(300, 1468), (346, 1474), (366, 1476), (436, 1486), (456, 1476), (462, 1484), (438, 1494), (346, 1482), (298, 1476)], 240, 1),
    ([(298, 1470), (440, 1486), (464, 1482), (440, 1498), (302, 1484)], 90, 3),
    ([(232, 1402), (280, 1408), (292, 1410), (280, 1416), (236, 1412)], 220, 2),
    ([(220, 1400), (294, 1406), (290, 1420), (226, 1416)], 100, 5),
    ([(160, 1400), (200, 1406), (196, 1414), (158, 1408)], 55, 5),
]


# ------------------------------------------------------------------ foreground
def foreground():
    pen = Pen(W, H)
    # coil of rope, bottom left (in shade)
    cx, cy = 70, 1790
    for i in range(7, 0, -1):
        r = 34 + i * 21
        pen.ellipse(cx, cy, r, r * 0.45, rgb("#8c7048"), ink=(2, 5))
        pen.ellipse(cx + 3, cy - 4, r - 9, (r - 9) * 0.45, rgb("#ae8f5e"))
    pen.ellipse(cx, cy, 30, 13, rgb("#3b2e20"), ink=(1.5, 3))
    # barrel, bottom right, cut by the frame
    bx = 930
    body = [(bx, 1660), (bx + 200, 1650), (bx + 230, 1760), (bx + 220, 1960), (bx - 10, 1960), (bx - 26, 1760)]
    pen.shape(body, rgb("#7c4a29"), shade=rgb("#5a321b"), light=rgb("#a2653a"), sd=(-26, 0), ld=(8, 0), ink=(3, 8))
    for yy in (1700, 1860):
        pen.stroke([(bx - 22, yy), (bx + 120, yy + 6), (bx + 228, yy)], 16, 14, smooth_pts=True, taper_both=False)
        pen.stroke([(bx - 20, yy - 2), (bx + 120, yy + 4), (bx + 226, yy - 2)], 9, 8, color=rgb("#5b5e66"), taper_both=False)
    pen.ellipse(bx + 100, 1655, 102, 24, rgb("#8f5a33"), ink=(2.5, 5))
    im = pen.out()
    return save(im, "foreground.png")


if __name__ == "__main__":
    from sailor_3q import sailor  # noqa: E402
    for fn in (background, boat, chocks, shadows, foreground):
        print(fn())
    print(sailor(os.path.join(OUT, "sailor_3q.png")))
