"""Layered art: Mary Celeste, empty deck seen from the stern under overcast light.

Each layer is a separate PNG on the same 1296x2304 canvas (1.2x a 1080x1920 frame),
so the engine can move them independently (hull rolls, sails lag, sea/sky stay).
Facts respected: two-masted brigantine, square sails on the foremast, fore-and-aft
gaff rig on the mainmast, deck empty, a hatch standing open (reported in 1872).
Run: python3 tools/art/mary_celeste_deck.py
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "assets", "scenes", "mary_celeste_deck")
CW, CH, SS = 1296, 2304, 2
VP = (560.0, 1000.0)        # vanishing point (= horizon height)
CL_BOTTOM = (820.0, 2304.0)  # ship centerline at the bottom edge


def S(v):
    return v * SS


def big(w=CW, h=CH):
    return Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))


def finish(img, name, blur=0.0):
    img = img.resize((CW, CH), Image.LANCZOS)
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    os.makedirs(OUT, exist_ok=True)
    img.save(os.path.join(OUT, name), optimize=True)
    return img


def noise(w, h, seed, cell, octaves=4):
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32); amp = 1.0; tot = 0.0
    for o in range(octaves):
        c = max(2, cell // 2 ** o)
        a = rng.random((max(2, h // c), max(2, w // c))).astype(np.float32)
        out += np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), np.float32) / 255 * amp
        tot += amp; amp *= 0.5
    out /= tot; out -= out.min(); out /= max(1e-6, out.max())
    return out


def to_img(rgb, alpha):
    a = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha, 0, 1)[..., None] * 255]).astype(np.uint8)
    return Image.fromarray(a, "RGBA")


def along(y):
    """x of the ship centerline at canvas height y."""
    t = (y - VP[1]) / (CL_BOTTOM[1] - VP[1])
    return VP[0] + (CL_BOTTOM[0] - VP[0]) * t


def deck_half_width(y):
    """half beam of the deck (in px) at canvas height y, ship tapers to the bow."""
    t = (y - VP[1]) / (CL_BOTTOM[1] - VP[1])  # 0 at VP, 1 at bottom
    beam = 1250 * t                             # perspective scaling
    bow = min(1.0, max(0.0, (y - 1090) / 260))  # taper near the bow
    return beam * (0.25 + 0.75 * bow ** 0.6)


# ------------------------------------------------------------------ sky
def sky():
    y = np.linspace(0, 1, CH, dtype=np.float32)[:, None]
    x = np.linspace(0, 1, CW, dtype=np.float32)[None, :]
    base = np.interp(y, [0, 0.35, 0.43, 1], [96, 150, 178, 160])
    glow = 26 * np.exp(-((x - 0.32) ** 2 / 0.05 + (y - 0.36) ** 2 / 0.02))  # diffuse sun behind clouds
    cl = noise(CW, CH, 3, 420, 5)
    band = noise(CW, CH // 6, 4, 120, 3)
    band = np.asarray(Image.fromarray((band * 255).astype(np.uint8)).resize((CW, CH)), np.float32) / 255
    v = base + glow + (cl - 0.5) * 34 + (band - 0.5) * 16 * (y < 0.45)
    rgb = np.dstack([v * 0.93, v * 0.98, v * 1.0])
    return finish(to_img(rgb, np.ones((CH, CW))), "sky.png")


# ------------------------------------------------------------------ sea (beyond the rails)
def sea():
    y0 = int(VP[1])
    h = CH - y0
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    n = noise(CW, h, 9, 26, 3)
    streak = noise(CW, max(2, h // 10), 10, 30, 2)
    streak = np.asarray(Image.fromarray((streak * 255).astype(np.uint8)).resize((CW, h)), np.float32) / 255
    v = np.interp(yy, [0, 0.04, 0.3, 1], [150, 112, 78, 52]) + (n - 0.5) * 18 + (streak - 0.5) * 22 * (1 - yy)
    rgb = np.dstack([v * 0.82, v * 0.94, v * 0.96])
    full = np.zeros((CH, CW, 3), np.float32); full[y0:] = rgb
    alpha = np.zeros((CH, CW), np.float32); alpha[y0:] = 1
    alpha[y0:y0 + 3] = np.linspace(0.3, 1, 3)[:, None]
    return finish(to_img(full, alpha), "sea.png")


# ------------------------------------------------------------------ deck (hull layer)
def deck_polygon():
    left, right = [], []
    for y in np.linspace(1090, CH + 40, 60):
        cx, hw = along(y), deck_half_width(y)
        left.append((cx - hw, y)); right.append((cx + hw, y))
    return left + right[::-1]


def deck():
    img = big(); d = ImageDraw.Draw(img)
    poly = deck_polygon()
    # base plank colour with vertical gradient (far = lighter, haze)
    mask = Image.new("L", (CW, CH), 0); ImageDraw.Draw(mask).polygon(poly, fill=255)
    m = np.asarray(mask, np.float32) / 255
    yy = np.linspace(0, 1, CH, dtype=np.float32)[:, None] * np.ones((1, CW), np.float32)
    xx = np.ones((CH, 1), np.float32) * np.arange(CW, dtype=np.float32)[None, :]
    # plank index from angle around the vanishing point
    ang = np.arctan2(xx - VP[0], np.maximum(1, yy * CH - VP[1]))
    plank = np.floor(ang / 0.028)
    rng = np.random.default_rng(21)
    tone = rng.uniform(-9, 9, 400)[(plank.astype(int) % 400)]
    seam = np.abs(((ang / 0.028) % 1.0) - 0.5) > 0.46
    grain = noise(CW, CH, 22, 8, 2)
    depth = np.clip((yy * CH - VP[1]) / (CH - VP[1]), 0, 1)
    v = 40 + 34 * (1 - depth) + tone + (grain - 0.5) * 12
    v = np.where(seam, v * 0.45, v)
    # butt joints: short dark cross lines staggered per plank
    row = np.floor(np.log(np.maximum(1, yy * CH - VP[1])) * 9 + (plank % 5) * 0.37)
    rowf = (np.log(np.maximum(1, yy * CH - VP[1])) * 9 + (plank % 5) * 0.37) % 1.0
    joint = (rowf < 0.035) & ((plank + row) % 3 == 0)
    v = np.where(joint, v * 0.55, v)
    # wet sheen: reflects bright sky, strongest mid-deck around the focal area (empty deck centre)
    fx, fy = along(1480), 1480
    focal = np.exp(-(((xx - fx) / 420) ** 2 + ((yy * CH - fy) / 360) ** 2))
    # wetness organised along the planks: noise looked up in (plank, log-distance) space
    pl = (ang / 0.028) + 200.0
    ld = np.log(np.maximum(1, yy * CH - VP[1])) * 22
    WN = noise(400, 300, 23, 18, 3)
    wet_n = WN[(ld.astype(int) % 300), (pl.astype(int) % 400)]
    streaks = rng.uniform(0.2, 1.0, 400)[(plank.astype(int) % 400)]  # each plank holds water differently
    sheen = (0.12 + 0.88 * focal) * (0.25 + 0.75 * np.clip((wet_n - 0.2) * 1.8, 0, 1)) * (0.5 + 0.5 * streaks)
    sheen = np.clip(sheen * (0.55 + 0.45 * (1 - depth)) * 1.6, 0, 1.1)
    v = v * (1 - 0.35 * np.clip((depth - 0.65) / 0.35, 0, 1))  # darker near the viewer, frames the lit centre
    # mast reflections in the wet planks (dark vertical smears below each mast base)
    for by, w in ((1560, 26), (1150, 14)):
        bx = along(by)
        refl = np.exp(-((xx - bx) / w) ** 2) * (yy * CH > by) * np.exp(-np.clip(yy * CH - by, 0, None) / 420)
        sheen = sheen * (1 - 0.75 * refl)
    r = v * 0.86 + sheen * 150
    g = v * 0.80 + sheen * 160
    b = v * 0.72 + sheen * 166
    deck_rgba = to_img(np.dstack([r, g, b]), m)
    img.alpha_composite(deck_rgba.resize(img.size, Image.LANCZOS))
    d = ImageDraw.Draw(img)

    # open main hatch (dark rectangle in perspective) just aft of the foremast, off-centre
    def quad(y1, y2, off1, off2):
        a, b = along(y1), along(y2)
        s1, s2 = deck_half_width(y1) / 1250, deck_half_width(y2) / 1250
        return [(S(a + off1[0] * s1), S(y1)), (S(a + off1[1] * s1), S(y1)), (S(b + off2[1] * s2), S(y2)), (S(b + off2[0] * s2), S(y2))]
    d.polygon(quad(1270, 1350, (-260, 30), (-260, 30)), fill=(46, 36, 26, 255))          # coaming
    d.polygon(quad(1280, 1338, (-232, 8), (-232, 8)), fill=(8, 7, 6, 255))               # dark opening
    d.polygon(quad(1350, 1362, (-262, 32), (-262, 32)), fill=(28, 22, 16, 255))          # coaming front face
    # hatch cover lying aside
    d.polygon(quad(1300, 1345, (60, 230), (60, 230)), fill=(70, 56, 40, 255))

    # bulwarks (side walls) + rail cap, both sides, follow the deck edge
    for side in (-1, 1):
        pts_in, pts_top = [], []
        for y in np.linspace(1095, CH + 40, 50):
            cx, hw = along(y), deck_half_width(y)
            t = (y - VP[1]) / (CL_BOTTOM[1] - VP[1])
            hgt = 260 * t
            ex = cx + side * hw
            pts_in.append((S(ex), S(y))); pts_top.append((S(ex + side * 0.18 * hgt), S(y - hgt)))
        d.polygon(pts_in + pts_top[::-1], fill=(34, 27, 21, 255))
        # stanchions
        for y in np.linspace(1120, CH, 24):
            cx, hw = along(y), deck_half_width(y); t = (y - VP[1]) / (CL_BOTTOM[1] - VP[1]); hgt = 260 * t
            ex = cx + side * hw
            d.line([(S(ex), S(y)), (S(ex + side * 0.18 * hgt), S(y - hgt))], fill=(22, 17, 13, 255), width=max(1, int(S(10 * t))))
        # lit rail cap (overcast top light)
        d.line(pts_top, fill=(150, 146, 136, 255), width=int(S(7)))
        d.line([(x, y + S(6)) for x, y in pts_top], fill=(60, 52, 44, 255), width=int(S(5)))
    # bow / bowsprit stub at the far end
    d.polygon([(S(along(1095) - 40), S(1095)), (S(along(1095) + 40), S(1095)), (S(along(1095) + 4), S(1010)), (S(along(1095) - 4), S(1010))], fill=(34, 28, 22, 255))
    d.line([(S(along(1080)), S(1060)), (S(along(1080) + 160), S(930))], fill=(30, 26, 22, 255), width=int(S(9)))
    return finish(img, "deck.png", 0.4)


# ------------------------------------------------------------------ masts + standing rigging (hull group)
MAIN = dict(base_y=1560, top_y=40, w0=30, w1=14)
FORE = dict(base_y=1150, top_y=150, w0=17, w1=8)


def mast_x(m, y):
    return along(m["base_y"]) - (m["base_y"] - y) * 0.01


def masts():
    img = big(); d = ImageDraw.Draw(img)
    rail_pts = lambda y, side: (along(y) + side * deck_half_width(y) * 1.02, y - 260 * (y - VP[1]) / (CL_BOTTOM[1] - VP[1]))
    for m, shroud_ys in ((FORE, (1170, 1210, 1250)), (MAIN, (1600, 1680, 1760))):
        tx = mast_x(m, m["top_y"] + 120)
        # shrouds from upper mast to rails
        for side in (-1, 1):
            for y in shroud_ys:
                rx, ry = rail_pts(y, side)
                d.line([(S(tx), S(m["top_y"] + 160)), (S(rx), S(ry))], fill=(28, 26, 24, 210), width=int(S(2.2 if m is MAIN else 1.4)))
            # ratlines (rungs)
            for k in range(1, 18):
                f = k / 18
                a = (tx + (rail_pts(shroud_ys[0], side)[0] - tx) * f, m["top_y"] + 160 + (rail_pts(shroud_ys[0], side)[1] - m["top_y"] - 160) * f)
                b = (tx + (rail_pts(shroud_ys[-1], side)[0] - tx) * f, m["top_y"] + 160 + (rail_pts(shroud_ys[-1], side)[1] - m["top_y"] - 160) * f)
                d.line([(S(a[0]), S(a[1])), (S(b[0]), S(b[1]))], fill=(30, 28, 25, 150), width=int(S(1)))
    # stays between masts and to the bowsprit
    d.line([(S(mast_x(MAIN, 80)), S(80)), (S(mast_x(FORE, 260)), S(260))], fill=(30, 28, 25, 220), width=int(S(2)))
    d.line([(S(mast_x(FORE, 170)), S(170)), (S(along(1080) + 160), S(930))], fill=(30, 28, 25, 220), width=int(S(1.6)))
    for m, col in ((FORE, (36, 31, 26, 255)), (MAIN, (40, 34, 28, 255))):
        y0, y1 = m["base_y"], m["top_y"]
        poly = [(S(mast_x(m, y0) - m["w0"] / 2), S(y0)), (S(mast_x(m, y0) + m["w0"] / 2), S(y0)),
                (S(mast_x(m, y1) + m["w1"] / 2), S(y1)), (S(mast_x(m, y1) - m["w1"] / 2), S(y1))]
        d.polygon(poly, fill=col)
        # cool rim light on the left edge from the bright overcast sky
        d.line([poly[0], poly[3]], fill=(128, 132, 130, 255), width=int(S(2.5 if m is MAIN else 1.5)))
        # mast collar at deck
        d.ellipse([S(mast_x(m, y0) - m["w0"] * 1.1), S(y0 - m["w0"] * 0.25), S(mast_x(m, y0) + m["w0"] * 1.1), S(y0 + m["w0"] * 0.25)], fill=(26, 21, 17, 255))
    # foremast yards (square rig)
    for y, half in ((330, 230), (520, 280), (720, 330)):
        x = mast_x(FORE, y)
        d.line([(S(x - half), S(y + 6)), (S(x + half), S(y - 6))], fill=(30, 26, 22, 255), width=int(S(8)))
    # mainmast gaff + boom with the furled mainsail bundle (fore-and-aft rig)
    mx = mast_x(MAIN, 560)
    d.line([(S(mx), S(560)), (S(mx + 300), S(330))], fill=(34, 29, 24, 255), width=int(S(10)))     # gaff
    # coiled rope at the mainmast base (belaying pin rail)
    cx, cy = mast_x(MAIN, 1580) + 48, 1588
    for r in range(6):
        d.ellipse([S(cx - 40 - r * 5), S(cy - 12 - r * 1.5), S(cx + 40 + r * 5), S(cy + 12 + r * 1.5)], outline=(62, 54, 42, 255), width=int(S(3)))
    return finish(img, "masts.png", 0.5)


# ------------------------------------------------------------------ sails (separate layer: lags the hull)
def sails():
    img = big(); d = ImageDraw.Draw(img)
    n = noise(CW, CH, 31, 90, 4)
    yards = ((330, 230), (520, 280), (720, 330))
    for i, (y, half) in enumerate(yards):
        x = mast_x(FORE, y)
        nxt = yards[i + 1] if i + 1 < len(yards) else (980, 360)
        bot = nxt[0] - 26
        belly = 22 + 10 * i
        loose = i == 2  # lowest sail hangs partly loose (clewline let go)
        pts = [(x - half, y + 8), (x + half, y - 4)]
        rb = (x + half * (0.95 if not loose else 0.7), bot - (40 if loose else 0))
        lb = (x - half * 1.02, bot)
        for k in range(12):
            f = k / 11
            px = rb[0] + (lb[0] - rb[0]) * f
            py = rb[1] + (lb[1] - rb[1]) * f + math.sin(f * math.pi) * belly
            pts.append((px, py))
        d.polygon([(S(a), S(b)) for a, b in pts], fill=(150, 146, 134, 238))
        # vertical seams + belly shading
        for k in range(1, 9):
            f = k / 9
            xa = x - half + 2 * half * f
            d.line([(S(xa), S(y + 4)), (S(lb[0] + (rb[0] - lb[0]) * f), S(bot + math.sin(f * math.pi) * belly - 4))], fill=(122, 118, 108, 160), width=int(S(1.5)))
    # jib (far, triangular, between foremast head and bowsprit)
    d.polygon([(S(mast_x(FORE, 260)), S(260)), (S(along(1080) + 150), S(940)), (S(mast_x(FORE, 900) + 40), S(900))], fill=(138, 136, 126, 200))
    img = img.resize((CW, CH), Image.LANCZOS)
    a = np.asarray(img, np.float32)
    yy = np.linspace(0, 1, CH, dtype=np.float32)[:, None, None]
    xx = np.linspace(0, 1, CW, dtype=np.float32)[None, :, None]
    shade = (0.8 + 0.28 * n[..., None]) * (1.1 - 0.35 * np.clip((yy - 0.14) / 0.3, 0, 1)) * (1.05 - 0.25 * xx)
    a[..., :3] = np.clip(a[..., :3] * shade, 0, 255)
    img = Image.fromarray(a.astype(np.uint8), "RGBA").filter(ImageFilter.GaussianBlur(0.6))
    img.save(os.path.join(OUT, "sails.png"), optimize=True)
    return img


# ------------------------------------------------------------------ foreground + atmosphere
def foreground():
    img = big(); d = ImageDraw.Draw(img)
    # dark taffrail corner bottom-left and a hanging block/rope at the top-left: frames the deck
    d.polygon([(0, S(1780)), (S(230), S(1990)), (S(300), S(CH)), (0, S(CH))], fill=(10, 9, 8, 255))
    # out-of-focus belaying pins on the near rail, bottom-left
    for k, (x, y) in enumerate(((150, 1900), (215, 1960), (280, 2025))):
        d.rectangle([S(x - 9), S(y - 120), S(x + 9), S(y)], fill=(12, 11, 10, 255))
        d.ellipse([S(x - 16), S(y - 140), S(x + 16), S(y - 108)], fill=(12, 11, 10, 255))
    d.line([(S(1296), S(1500)), (S(1050), S(CH))], fill=(10, 9, 8, 255), width=int(S(60)))
    return finish(img, "foreground.png", 3.0)


def mist():
    w, h = 2592, 900
    n = noise(w, h, 41, 380, 5)
    x = np.linspace(0, 1, w, dtype=np.float32)[None, :]
    edge = np.abs(np.cos(np.pi * x)); n = n * (1 - edge) + np.roll(n, w // 2, axis=1) * edge
    y = np.linspace(0, 1, h)[:, None]
    a = np.clip((n - 0.38) * 1.6, 0, 1) * np.exp(-((y - 0.5) ** 2) / 0.07) * 0.7
    img = to_img(np.dstack([np.full((h, w), 196.0), np.full((h, w), 204.0), np.full((h, w), 206.0)]), a)
    img.save(os.path.join(OUT, "mist.png"), optimize=True)


def main():
    sky(); sea(); deck(); masts(); sails(); foreground(); mist()
    print("layers ->", OUT, sorted(os.listdir(OUT)))


if __name__ == "__main__":
    main()
