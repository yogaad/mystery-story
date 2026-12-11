"""Cargo hold of a wooden brigantine (beat 3, "1.701 tong alkohol ... makanan dan air"), one-point perspective
looking forward along the keel:

  curved hull ribs (frames) and the ceiling planks between them, low deck beams overhead, an open hatch with a
  shaft of grey daylight, barrels lying fore-and-aft in lashed tiers on the left (their heads face us and shrink
  toward the vanishing point), provisions (casks, crates, water butts) on the right.

Layers (assets/scenes/ship_hold/, 1080x1920):
  hold.png         the whole hold, dim (lantern-less) light
  light_pool.png   a soft warm pool of lantern light (screen blend); the scene moves it onto what the narrator names
  lantern.png      the hanging lantern (pivot top centre), drawn on its own so it can sway
Positions in frame px of the things the light visits are printed as JSON (FOCUS) for the scene builder.

Run: python3 tools/art/ship_hold.py
"""
import json
import math
import os

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "assets", "scenes", "ship_hold")
W, H, SS = 1080, 1920, 3
VX, VY, F = 540.0, 1000.0, 900.0
INK = (34, 22, 16, 255)
FOG = (14, 10, 8)

# hull cross-section (X across, Y down; deck beams at -0.55, floor 0.75), left half mirrored
HALF = [(0.0, 0.75), (0.45, 0.75), (0.74, 0.66), (0.92, 0.44), (1.0, 0.12), (1.02, -0.22), (1.0, -0.55)]
SECTION = [(-x, y) for x, y in reversed(HALF[1:])] + HALF
BEAM_Y, DECK_Y = -0.55, -0.66
RIBS = [0.6 + 0.55 * i for i in range(14)]
FAR = RIBS[-1] + 0.3
HATCH = (-0.36, 0.36, 3.25, 4.35)   # x0, x1, z0, z1 of the open hatch overhead


def P(X, Y, z):
    return (VX + X * F / z) * SS, (VY + Y * F / z) * SS


def shade(c, k, z):
    """Colour c lit by k (0..1.4) and fogged with depth z."""
    f = min(1.0, max(0.0, (z - 1.0) / (FAR - 1.0))) ** 0.8 * 0.85
    return tuple(int(max(0, min(255, (ch * k) * (1 - f) + fo * f))) for ch, fo in zip(c, FOG)) + (255,)


PLANK, PLANK_D, RIB, BEAM = (128, 92, 58), (96, 66, 40), (110, 76, 46), (102, 70, 42)


def hull(d):
    # far bulkhead
    poly = [P(x, y, FAR) for x, y in SECTION] + [P(1.0, DECK_Y, FAR), P(-1.0, DECK_Y, FAR)]
    d.polygon(poly, fill=shade(PLANK_D, 0.7, FAR))
    for i in range(-9, 10):
        x = i * 0.11
        d.line([P(x, DECK_Y, FAR), P(x, 0.75, FAR)], fill=shade((60, 40, 24), 1, FAR), width=SS)
    zs = [FAR] + list(reversed(RIBS)) + [0.35]
    for za, zb in zip(zs, zs[1:]):            # far to near
        # hull planking between two frames: one quad per section segment, a seam on every edge
        for (x0, y0), (x1, y1) in zip(SECTION, SECTION[1:]):
            nx, ny = (y1 - y0), -(x1 - x0)
            k = 0.55 + 0.45 * max(0.0, -ny / math.hypot(nx, ny)) + 0.15 * (x0 > 0)
            q = [P(x0, y0, za), P(x1, y1, za), P(x1, y1, zb), P(x0, y0, zb)]
            d.polygon(q, fill=shade(PLANK, k, (za + zb) / 2))
            for t in (0.33, 0.66):  # plank seams run fore and aft
                xs, ys = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                d.line([P(xs, ys, za), P(xs, ys, zb)], fill=shade((52, 34, 20), 1, (za + zb) / 2), width=max(1, int(SS * 2.4 / zb)))
            d.line([P(x0, y0, za), P(x0, y0, zb)], fill=shade((40, 26, 16), 1, (za + zb) / 2), width=max(2, int(SS * 4 / zb)))
        # deck overhead between beams
        for x0, x1 in zip([i * 0.2 - 1.0 for i in range(10)], [i * 0.2 - 0.8 for i in range(10)]):
            in_hatch = HATCH[0] - 0.01 <= x0 and x1 <= HATCH[1] + 0.25 and za <= HATCH[3] + 0.01 and zb >= HATCH[2] - 0.01
            if in_hatch:
                continue
            d.polygon([P(x0, DECK_Y, za), P(x1, DECK_Y, za), P(x1, DECK_Y, zb), P(x0, DECK_Y, zb)], fill=shade(PLANK_D, 0.6, za))
            d.line([P(x0, DECK_Y, za), P(x0, DECK_Y, zb)], fill=shade((36, 24, 14), 1, za), width=max(1, int(SS * 3 / zb)))
        if zb in RIBS:
            rib(d, zb)


def rib(d, z):
    """A frame: a thick curved timber following the section, and a deck beam across the top."""
    w = 0.07
    pts_o = [P(x * 1.0, y, z) for x, y in SECTION]
    pts_i = [P(x * (1 - w), y - (w if abs(x) < 0.7 else 0), z) for x, y in SECTION]
    for a, b, c, e in zip(pts_o, pts_o[1:], pts_i[1:], pts_i):
        d.polygon([a, b, c, e], fill=shade(RIB, 1.0, z))
    d.line(pts_i, fill=shade((150, 108, 66), 1.0, z), width=max(1, int(SS * 5 / z)))   # lit inner edge
    d.line(pts_o, fill=INK, width=max(2, int(SS * 7 / z)))
    # deck beam, low, with its underside visible
    top, bot = BEAM_Y - 0.11, BEAM_Y
    poly = [P(-1.0, top, z), P(1.0, top, z), P(1.0, bot, z), P(-1.0, bot, z)]
    d.polygon(poly, fill=shade(BEAM, 0.9, z))
    d.polygon([P(-1.0, bot, z), P(1.0, bot, z), P(1.0, bot, z + 0.12), P(-1.0, bot, z + 0.12)], fill=shade(BEAM, 0.55, z))
    d.line([P(-1.0, bot, z), P(1.0, bot, z)], fill=INK, width=max(2, int(SS * 6 / z)))
    d.line([P(-1.0, top, z), P(1.0, top, z)], fill=INK, width=max(1, int(SS * 4 / z)))
    # knees where beam meets the side
    for s in (-1, 1):
        d.polygon([P(s * 0.99, bot, z), P(s * 0.78, bot, z), P(s * 1.0, bot + 0.2, z)], fill=shade(RIB, 0.85, z))
        d.line([P(s * 0.78, bot, z), P(s * 1.0, bot + 0.2, z)], fill=INK, width=max(1, int(SS * 4 / z)))


def hatch(img):
    """Open hatch: grey dusk daylight in the overhead and a soft shaft falling to the floor."""
    x0, x1, z0, z1 = HATCH
    d = ImageDraw.Draw(img)
    d.polygon([P(x0, DECK_Y, z0), P(x1, DECK_Y, z0), P(x1, DECK_Y, z1), P(x0, DECK_Y, z1)], fill=(150, 160, 170, 255))
    for x in (x0, x1):
        d.line([P(x, DECK_Y, z0), P(x, DECK_Y, z1)], fill=INK, width=SS * 3)
    for z in (z0, z1):
        d.line([P(x0, DECK_Y, z), P(x1, DECK_Y, z)], fill=INK, width=SS * 3)
    shaft = Image.new("L", img.size, 0)
    sd = ImageDraw.Draw(shaft)
    dx, dz = 0.15, -0.5  # light leans a little toward us and to the right
    sd.polygon([P(x0, DECK_Y, z0), P(x1, DECK_Y, z0), P(x1 + dx, 0.75, z0 + dz), P(x0 + dx, 0.75, z0 + dz)], fill=60)
    sd.polygon([P(x0, DECK_Y, z1), P(x1, DECK_Y, z1), P(x1 + dx, 0.75, z1 + dz), P(x0 + dx, 0.75, z1 + dz)], fill=40)
    sd.polygon([P(x0 + dx, 0.75, z0 + dz), P(x1 + dx, 0.75, z0 + dz), P(x1 + dx, 0.75, z1 + dz), P(x0 + dx, 0.75, z1 + dz)], fill=70)
    shaft = shaft.filter(ImageFilter.GaussianBlur(14 * SS))
    lay = Image.new("RGBA", img.size, (170, 182, 196, 0))
    lay.putalpha(shaft)
    return Image.alpha_composite(img, lay)


def hull_pts(cx, cy, r, n=28):
    return [(cx + r * math.cos(a / n * 2 * math.pi), cy + r * math.sin(a / n * 2 * math.pi)) for a in range(n)]


def convex(points):
    pts = sorted(set(points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


STAVE, STAVE_D, STAVE_L, HOOP = (150, 100, 56), (104, 66, 34), (192, 138, 84), (60, 52, 46)


def barrel(d, X, Y, z, R=0.17, L=0.62, tone=1.0, head_only=False):
    """A cask lying fore-and-aft: body (bulging), hoops showing round the head, head with staves facing us."""
    bulge = 1.1
    rings = []
    for t in (0.0, 0.2, 0.5, 0.8, 1.0):
        zz = z + L * t
        rr = R * (1 + (bulge - 1) * math.sin(math.pi * t))
        cx, cy = P(X, Y, zz)
        rings.append((cx, cy, rr * F / zz * SS, zz))
    body = convex([p for cx, cy, r, _ in rings for p in hull_pts(cx, cy, r)])
    if not head_only:
        d.polygon(body, fill=shade(STAVE_D, tone, z + L / 2))
        d.line(body + body[:1], fill=INK, width=max(2, int(SS * 5 / z)))
    for cx, cy, r, zz in rings[1:4] if not head_only else []:
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=shade(HOOP, 1.3 * tone, zz), width=max(2, int(SS * 7 / z)))
    cx, cy, r, _ = rings[0]
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=shade(STAVE, tone, z), outline=INK, width=max(2, int(SS * 5 / z)))
    ri = r * 0.84
    d.ellipse([cx - ri, cy - ri, cx + ri, cy + ri], outline=shade(STAVE_D, tone, z), width=max(1, int(SS * 4 / z)))
    for k in (-0.5, -0.17, 0.17, 0.5):  # head boards
        x = cx + ri * k
        h = math.sqrt(max(0.0, ri * ri - (x - cx) ** 2))
        d.line([(x, cy - h), (x, cy + h)], fill=shade(STAVE_D, tone, z), width=max(1, int(SS * 3 / z)))
    d.arc([cx - ri, cy - ri, cx + ri, cy + ri], 200, 290, fill=shade(STAVE_L, tone, z), width=max(1, int(SS * 4 / z)))
    d.ellipse([cx - r * 0.09, cy + r * 0.45 - r * 0.09, cx + r * 0.09, cy + r * 0.45 + r * 0.09], fill=INK)  # bung


def lashing(d, path, z):
    """Rope round a tier, from an eyebolt on the floor at each end."""
    pts = [P(x, y, z) for x, y in path]
    d.line(pts, fill=INK, width=max(3, int(SS * 16 / z)), joint="curve")
    d.line(pts, fill=shade((206, 178, 120), 1.0, z), width=max(2, int(SS * 10 / z)), joint="curve")
    for a, b in zip(pts, pts[1:]):  # lay of the rope
        for t in [i / 8 for i in range(8)]:
            x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            q = SS * 4 / z
            d.line([(x - q, y + q), (x + q, y - q)], fill=shade((120, 96, 60), 1.0, z), width=max(1, int(SS * 2 / z)))
    for p in (pts[0], pts[-1]):
        r = SS * 9 / z
        d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], outline=INK, width=max(2, int(SS * 4 / z)))


def tiers(d):
    """Alcohol casks on the left, lashed in tiers; rows go back into the dark."""
    R = 0.17
    for z in (4.1, 3.4, 2.7, 2.0, 1.35):
        tone = 1.0
        row = [(x, 0.75 - R, z, tone) for x in (-0.84, -0.49, -0.14)] + \
              [(x, 0.75 - R * 2.75, z + 0.02, tone * 0.95) for x in (-0.665, -0.315)]
        for x, y, zz, t in row:
            barrel(d, x, y, zz, R, tone=t)
        # lashing round the middle of the tier, then the heads again so the rope passes behind them
        top = 0.75 - R * 3.75
        lashing(d, [(-1.03, 0.75), (-1.02, 0.75 - R * 1.2), (-0.86, 0.75 - R * 2.6), (-0.665, top), (-0.315, top),
                    (-0.12, 0.75 - R * 2.4), (0.06, 0.75 - R * 0.9), (0.08, 0.75)], z + 0.3)
        for x, y, zz, t in row:
            barrel(d, x, y, zz, R, tone=t, head_only=True)


def box(d, x0, x1, y0, y1, z0, z1, col, tone=1.0, slats=True):
    """Crate: front face, top and side (the side toward the vanishing point is visible)."""
    front = [P(x0, y0, z0), P(x1, y0, z0), P(x1, y1, z0), P(x0, y1, z0)]
    top = [P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1)]
    side_x = x0 if (x0 + x1) / 2 > 0 else x1
    side = [P(side_x, y0, z0), P(side_x, y1, z0), P(side_x, y1, z1), P(side_x, y0, z1)]
    for poly, k in ((side, 0.7), (top, 1.15), (front, 0.95)):
        d.polygon(poly, fill=shade(col, k * tone, z0), outline=INK)
        d.line(poly + poly[:1], fill=INK, width=max(2, int(SS * 5 / z0)))
    if slats:
        for t in (0.33, 0.66):
            y = y0 + (y1 - y0) * t
            d.line([P(x0, y, z0), P(x1, y, z0)], fill=shade((70, 48, 28), 1, z0), width=max(1, int(SS * 3 / z0)))
        d.line([P(x0, y0, z0), P(x1, y1, z0)], fill=shade((70, 48, 28), 1, z0), width=max(1, int(SS * 3 / z0)))


def upright_cask(d, X, z, R=0.14, Hc=0.38, tone=1.0, col=(122, 96, 70)):
    """Water butt standing on the floor."""
    yb, yt = 0.75, 0.75 - Hc
    cx_b, cy_b = P(X, yb, z)
    cx_t, cy_t = P(X, yt, z)
    r = R * F / z * SS
    ry = r * 0.28
    d.rectangle([cx_b - r, cy_t, cx_b + r, cy_b], fill=shade(col, 0.85 * tone, z))
    d.ellipse([cx_b - r, cy_b - ry, cx_b + r, cy_b + ry], fill=shade(col, 0.85 * tone, z))
    for t in (0.2, 0.8):
        y = cy_t + (cy_b - cy_t) * t
        d.arc([cx_b - r, y - ry, cx_b + r, y + ry], 0, 180, fill=shade(HOOP, 1.3, z), width=max(2, int(SS * 6 / z)))
    d.line([(cx_b - r, cy_t), (cx_b - r, cy_b)], fill=INK, width=max(2, int(SS * 5 / z)))
    d.line([(cx_b + r, cy_t), (cx_b + r, cy_b)], fill=INK, width=max(2, int(SS * 5 / z)))
    d.arc([cx_b - r, cy_b - ry, cx_b + r, cy_b + ry], 0, 180, fill=INK, width=max(2, int(SS * 5 / z)))
    d.ellipse([cx_t - r, cy_t - ry, cx_t + r, cy_t + ry], fill=shade((150, 118, 84), tone, z), outline=INK, width=max(2, int(SS * 5 / z)))


def provisions(d):
    """Right side: crates of bread and salt meat, sacks, water butts."""
    for z in (3.9, 3.1):
        box(d, 0.42, 0.86, 0.75 - 0.36, 0.75, z, z + 0.5, (140, 108, 70), 0.9)
    box(d, 0.5, 0.86, 0.75 - 0.62, 0.75 - 0.36, 3.1, 3.5, (132, 100, 64), 0.85)
    for X, z in ((0.25, 2.8), (0.62, 2.45), (0.36, 2.2)):
        upright_cask(d, X, z)
    box(d, 0.44, 0.9, 0.75 - 0.3, 0.75, 1.65, 2.1, (146, 112, 72))
    box(d, 0.5, 0.84, 0.75 - 0.55, 0.75 - 0.3, 1.7, 2.05, (138, 104, 66), 0.95)
    # sacks slumped against the crates
    for X, z in ((0.3, 1.7), (0.18, 1.9)):
        cx, cy = P(X, 0.75, z)
        s = F / z * SS
        poly = [(cx - 0.12 * s, cy), (cx - 0.13 * s, cy - 0.12 * s), (cx - 0.05 * s, cy - 0.22 * s), (cx + 0.06 * s, cy - 0.2 * s),
                (cx + 0.12 * s, cy - 0.1 * s), (cx + 0.12 * s, cy)]
        d.polygon(poly, fill=shade((168, 146, 104), 1.0, z), outline=INK)
        d.line(poly + poly[:1], fill=INK, width=max(2, int(SS * 5 / z)))


def floor_planks(d):
    """Dunnage boards on the floor run fore and aft between the near edge and the far bulkhead."""
    for i in range(-10, 11):
        x = i * 0.045
        d.line([P(x, 0.75, 0.36), P(x, 0.75, FAR)], fill=(48, 32, 20, 255), width=SS * 2)


def build():
    img = Image.new("RGBA", (W * SS, H * SS), FOG + (255,))
    d = ImageDraw.Draw(img)
    hull(d)
    floor_planks(d)
    img = hatch(img)
    d = ImageDraw.Draw(img)
    provisions(d)
    tiers(d)
    out = img.resize((W, H), Image.LANCZOS)
    # dim the whole hold a touch; the lantern pool brings the named cargo up
    out = Image.blend(out, Image.new("RGBA", (W, H), FOG + (255,)), 0.18)
    vig = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vig).ellipse([-260, 80, W + 260, H - 120], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(160))
    dark = Image.new("RGBA", (W, H), (6, 4, 3, 255))
    out = Image.composite(out, dark, vig)
    return out


def light_pool():
    im = Image.new("RGBA", (900, 900), (0, 0, 0, 0))
    m = Image.new("L", (900, 900), 0)
    ImageDraw.Draw(m).ellipse([150, 150, 750, 750], fill=255)
    m = m.filter(ImageFilter.GaussianBlur(120))
    col = Image.new("RGBA", (900, 900), (255, 170, 84, 255))
    col.putalpha(m.point(lambda v: int(v * 0.85)))
    return col


def lantern():
    w, h = 90, 230
    im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = SS
    d.line([(45 * s, 0), (45 * s, 70 * s)], fill=INK, width=4 * s)
    d.polygon([(25 * s, 70 * s), (65 * s, 70 * s), (72 * s, 86 * s), (18 * s, 86 * s)], fill=(150, 112, 52, 255), outline=INK)
    d.rectangle([22 * s, 86 * s, 68 * s, 170 * s], fill=(255, 214, 130, 255), outline=INK, width=3 * s)
    d.ellipse([37 * s, 112 * s, 53 * s, 148 * s], fill=(255, 250, 228, 255))
    for x in (30, 45, 60):
        d.line([(x * s, 88 * s), (x * s, 168 * s)], fill=(120, 86, 40, 255), width=3 * s)
    d.polygon([(16 * s, 170 * s), (74 * s, 170 * s), (70 * s, 190 * s), (20 * s, 190 * s)], fill=(150, 112, 52, 255), outline=INK)
    return im.resize((w, h), Image.LANCZOS)


def focus():
    """Where the light pool sits for each thing the narrator names (frame px)."""
    casks = P(-0.49, 0.42, 1.45)
    prov = P(0.6, 0.45, 1.95)
    return {"casks": [round(casks[0] / SS, 1), round(casks[1] / SS, 1)], "provisions": [round(prov[0] / SS, 1), round(prov[1] / SS, 1)]}


def save(im, name):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name)
    im.save(p, optimize=True)
    return p


if __name__ == "__main__":
    save(build(), "hold.png")
    save(light_pool(), "light_pool.png")
    save(lantern(), "lantern.png")
    print(json.dumps(focus()))
