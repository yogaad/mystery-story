"""Generate PLACEHOLDER layer art + transition masks into assets/placeholder/.

Placeholder art exists only to test the engine and layout. It is NOT final art.
Replace any file with real layered art of the same name (PNG with alpha), or point
a layer's `asset` at your own file. Masks (mask_*.png) are engine assets, not art.

Run: python3 tools/make_placeholders.py
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "placeholder")


def noise2(w, h, seed, cell, octaves=4, tile_x=False):
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        c = max(4, cell // (2 ** o))
        gw, gh = max(2, w // c), max(2, h // c)
        a = rng.random((gh, gw)).astype(np.float32)
        arr = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), np.float32) / 255
        out += arr * amp
        tot += amp
        amp *= 0.5
    out /= tot
    if tile_x:  # seamless in x: crossfade with a half-width roll
        x = np.linspace(0, 1, w, dtype=np.float32)[None, :]
        edge = np.abs(np.cos(np.pi * x))  # 1 at both edges, 0 in the middle
        out = out * (1 - edge) + np.roll(out, w // 2, axis=1) * edge
    out -= out.min()
    out /= max(1e-6, out.max())
    return out


def save(img, name):
    os.makedirs(OUT, exist_ok=True)
    img.save(os.path.join(OUT, name), optimize=True)


def rgba(arr_rgb, alpha):
    a = np.dstack([np.clip(arr_rgb, 0, 255), np.clip(alpha, 0, 1)[..., None] * 255]).astype(np.uint8)
    return Image.fromarray(a, "RGBA")


def vgrad(w, h, stops):
    y = np.linspace(0, 1, h, dtype=np.float32)
    out = np.zeros((h, 3), np.float32)
    for c in range(3):
        out[:, c] = np.interp(y, [s[0] for s in stops], [s[1][c] for s in stops])
    return np.repeat(out[:, None, :], w, axis=1)


def sky_night():
    w, h = 1300, 2300
    arr = vgrad(w, h, [(0, (6, 12, 20)), (0.45, (16, 32, 44)), (0.62, (30, 52, 62)), (1, (10, 20, 28))])
    cl = noise2(w, h, 11, 420)[..., None]
    arr = arr * (0.85 + 0.3 * cl)
    rng = np.random.default_rng(5)
    img = rgba(arr, np.ones((h, w)))
    d = ImageDraw.Draw(img)
    for _ in range(140):
        x, y = rng.integers(0, w), rng.integers(0, int(h * 0.5))
        b = int(rng.integers(70, 170))
        d.point((int(x), int(y)), fill=(b, b, b + 10, 255))
    save(img, "sky_night.png")


def moon():
    s = 300
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
    r = np.sqrt((xx - s / 2) ** 2 + (yy - s / 2) ** 2)
    disc = np.clip((s * 0.3 - r) / 2.5, 0, 1)
    tex = noise2(s, s, 3, 60)
    col = np.dstack([225 + tex * 20, 228 + tex * 18, 215 + tex * 15])
    save(rgba(col, disc), "moon.png")
    g = 700
    yy, xx = np.mgrid[0:g, 0:g].astype(np.float32)
    r = np.sqrt((xx - g / 2) ** 2 + (yy - g / 2) ** 2) / (g / 2)
    a = np.clip(1 - r, 0, 1) ** 2.2
    save(rgba(np.dstack([a * 150, a * 170, a * 175]), np.ones((g, g))), "moon_glow.png")  # screen-blend layer


def sea_far():
    w, h = 1400, 900
    arr = vgrad(w, h, [(0, (22, 40, 48)), (0.25, (14, 28, 36)), (1, (4, 10, 14))])
    n = noise2(w, h, 21, 30, 3)
    streak = noise2(w, h // 8, 22, 40, 2)
    streak = np.asarray(Image.fromarray((streak * 255).astype(np.uint8)).resize((w, h)), np.float32) / 255
    arr = arr * (0.85 + 0.25 * n[..., None] * streak[..., None])
    alpha = np.ones((h, w)); alpha[:4] = np.linspace(0, 1, 4)[:, None]
    save(rgba(arr, alpha), "sea_far.png")


def sea_mid():
    w, h = 2160, 700  # tileable in x
    n = noise2(w, h, 31, 160, 4, tile_x=True)
    y = np.linspace(0, 1, h)[:, None]
    ridges = np.sin((np.arange(w)[None, :] / w) * 2 * math.pi * 6 + n * 6 + y * 40) * 0.5 + 0.5
    base = np.dstack([np.full((h, w), 8.0), np.full((h, w), 18.0), np.full((h, w), 24.0)])
    hl = (ridges ** 6) * (0.3 + 0.7 * (1 - y)) * 60
    arr = base + hl[..., None] * np.array([0.6, 0.85, 0.9])
    alpha = np.clip(y * 3, 0, 1) * 0.92 * np.ones((1, w))
    save(rgba(arr, alpha), "sea_waves_mid.png")


def _ship_canvas():
    return Image.new("RGBA", (1400, 1400), (0, 0, 0, 0))


def ship():
    """Brigantine silhouette. Hull and rigging share one canvas (same pivot) so the
    rigging layer can lag the hull roll (follow-through)."""
    dark = (7, 11, 14, 255)
    hull = _ship_canvas(); d = ImageDraw.Draw(hull)
    wl = 1090  # waterline in canvas px == anchor y 0.78
    d.polygon([(250, wl - 120), (1180, wl - 130), (1120, wl + 10), (330, wl + 10)], fill=dark)
    d.polygon([(1180, wl - 130), (1330, wl - 190), (1335, wl - 178), (1175, wl - 112)], fill=dark)  # bowsprit
    d.rectangle([420, wl - 160, 560, wl - 120], fill=dark)  # deckhouse
    d.rectangle([520, 220, 534, wl - 120], fill=dark)  # main mast
    d.rectangle([900, 160, 914, wl - 120], fill=dark)  # fore mast
    for x in range(300, 1150, 18):
        d.line([(x, wl - 132), (x, wl - 150)], fill=dark, width=3)
    d.line([(300, wl - 150), (1150, wl - 160)], fill=dark, width=4)
    save(hull.filter(ImageFilter.GaussianBlur(0.8)), "ship_hull.png")
    rig = _ship_canvas(); r = ImageDraw.Draw(rig)
    sail = (24, 33, 38, 245)
    for top, bot, x0, x1 in [(200, 330, 830, 990), (350, 520, 810, 1010), (545, 760, 790, 1030)]:
        r.polygon([(x0 + 10, top), (x1 - 10, top), (x1 + 8, bot), (x0 - 8, bot)], fill=sail)
    r.polygon([(534, 300), (534, 900), (300, 890)], fill=(20, 28, 33, 240))  # main gaff sail
    r.polygon([(914, 170), (1320, 905), (930, 860)], fill=(18, 26, 31, 235))  # jib
    line = (14, 20, 24, 255)
    for a, b in [((527, 230), (260, 960)), ((527, 230), (1180, 960)), ((907, 170), (1330, 905)), ((907, 170), (420, 960))]:
        r.line([a, b], fill=line, width=3)
    save(rig.filter(ImageFilter.GaussianBlur(0.6)), "ship_rigging.png")
    # moon reflection (screen): broken horizontal glints, narrowing toward the horizon
    w, h = 900, 520
    img = Image.new("RGBA", (w, h), (0, 0, 0, 255)); d = ImageDraw.Draw(img)
    rng = np.random.default_rng(41)
    for _ in range(420):
        y = float(rng.uniform(0, 1)) ** 1.6
        spread = 60 + 380 * y
        cx = w / 2 + float(rng.normal(0, spread * 0.45))
        ln = 8 + 70 * y * float(rng.uniform(0.3, 1))
        b = int(90 + 120 * (1 - y) * float(rng.uniform(0.4, 1)))
        yy = y * (h - 10) + 4
        d.line([(cx - ln / 2, yy), (cx + ln / 2, yy)], fill=(b, int(b * 1.05), int(b * 1.08), 255), width=1 + int(3 * y))
    save(img.filter(ImageFilter.GaussianBlur(1.4)), "moon_reflection.png")


def fog(name, seed, density, h=1200):
    w = 2160
    n = noise2(w, h, seed, 520, 5, tile_x=True)
    y = np.linspace(0, 1, h)[:, None]
    band = np.exp(-((y - 0.55) ** 2) / 0.06)
    a = np.clip((n - 0.35) * 1.8, 0, 1) * band * density
    col = np.dstack([np.full((h, w), 170.0), np.full((h, w), 186.0), np.full((h, w), 190.0)])
    save(rgba(col, a), name)


def foreground_rail():
    w, h = 1400, 900
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    c = (2, 4, 6, 255)
    d.polygon([(0, 520), (w, 600), (w, h), (0, h)], fill=c)  # dark deck edge
    d.rectangle([0, 470, w, 500], fill=c)  # rail
    for x in range(40, w, 170):
        d.rectangle([x, 480, x + 26, 620], fill=c)
    d.ellipse([980, 380, 1220, 560], outline=c, width=26)  # coiled rope
    save(img.filter(ImageFilter.GaussianBlur(2.2)), "foreground_rail.png")
    rope = Image.new("RGBA", (400, 1300), (0, 0, 0, 0)); rd = ImageDraw.Draw(rope)
    pts = [(200 + 30 * math.sin(i / 12), i * 10) for i in range(131)]
    rd.line(pts, fill=c, width=16)
    save(rope.filter(ImageFilter.GaussianBlur(2.5)), "foreground_rope.png")


def particles():
    w, h = 2160, 1920
    rng = np.random.default_rng(9)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    for _ in range(260):
        x, y = rng.integers(0, w), rng.integers(0, h)
        r = float(rng.uniform(1.0, 3.2)); a = int(rng.integers(40, 130))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(200, 210, 215, a))
    save(img.filter(ImageFilter.GaussianBlur(1.2)), "dust_particles.png")


def vignette():
    w, h = 540, 960
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    v = np.clip(((xx - w / 2) / (w * 0.72)) ** 2 + ((yy - h / 2) / (h * 0.62)) ** 2, 0, 1)
    m = 255 * (1 - 0.7 * v ** 1.4)
    save(rgba(np.dstack([m, m, m]), np.ones((h, w))), "vignette.png")  # multiply layer


def masks():
    w, h = 270, 480
    x = np.linspace(0, 1, w)[None, :]; y = np.linspace(0, 1, h)[:, None]
    n = noise2(w, h, 51, 90, 4)
    def m(arr, name):
        arr = (arr - arr.min()) / max(1e-6, arr.max() - arr.min())
        Image.fromarray((arr * 255).astype(np.uint8), "L").resize((540, 960), Image.BICUBIC).save(os.path.join(OUT, name))
    m(x * 0.75 + n * 0.25 + 0 * y, "mask_fog_wipe.png")
    m((x + (1 - y)) / 2 * 0.92 + n * 0.08, "mask_page_turn.png")
    r = np.sqrt((x - 0.5) ** 2 + ((y - 0.5) * 1.6) ** 2)
    m(r * 0.6 + n * 0.4, "mask_ink.png")
    bands = noise2(8, h, 52, 4, 3)[:, :1] * np.ones((1, w))
    m(bands * 0.8 + n * 0.2, "mask_radio.png")
    m(y * 0.85 + n * 0.15 + 0 * x, "mask_shadow.png")
    m(np.abs(np.sin(r * 18)) * 0.25 + r * 0.75, "mask_ripple.png")
    m(1 - y * 0.7 - n * 0.3 + 0 * x, "mask_light.png")


# ============================================================== more placeholder kits
INK = (6, 9, 12, 255)


def canvas(w, h):
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))


def grad_img(w, h, stops, noise_amt=0.12, seed=1, cell=300):
    arr = vgrad(w, h, stops)
    if noise_amt:
        arr = arr * (1 - noise_amt + noise_amt * 2 * noise2(w, h, seed, cell)[..., None])
    return rgba(arr, np.ones((h, w)))


def skies():
    save(grad_img(1300, 2300, [(0, (58, 66, 72)), (0.5, (110, 120, 124)), (0.62, (132, 140, 140)), (1, (70, 78, 80))], 0.18, 12, 380), "sky_overcast.png")
    save(grad_img(1300, 2300, [(0, (20, 22, 38)), (0.45, (70, 58, 74)), (0.6, (150, 104, 80)), (1, (40, 34, 40))], 0.12, 13, 380), "sky_dusk.png")
    save(grad_img(1300, 2300, [(0, (18, 24, 34)), (0.5, (52, 66, 82)), (0.62, (96, 110, 122)), (1, (180, 190, 196))], 0.10, 14, 380), "sky_snow.png")
    sea = vgrad(1400, 900, [(0, (78, 92, 96)), (0.3, (48, 62, 68)), (1, (16, 26, 30))])
    sea = sea * (0.88 + 0.24 * noise2(1400, 900, 15, 24, 3)[..., None])
    save(rgba(sea, np.ones((900, 1400))), "sea_day.png")


def silhouettes_land():
    # far mountains / snow slope
    w, h = 1600, 900
    img = canvas(w, h); d = ImageDraw.Draw(img)
    rng = np.random.default_rng(3)
    pts = [(0, h)]
    for x in range(0, w + 80, 80):
        pts.append((x, 260 + 160 * math.sin(x / 260) + float(rng.uniform(-50, 50))))
    pts.append((w, h))
    d.polygon(pts, fill=(150, 160, 170, 255))
    save(img.filter(ImageFilter.GaussianBlur(3)), "mountains_far.png")
    img = canvas(w, h); d = ImageDraw.Draw(img)
    d.polygon([(0, 380), (500, 300), (1000, 420), (1600, 340), (1600, h), (0, h)], fill=(205, 212, 218, 255))
    save(img.filter(ImageFilter.GaussianBlur(1.5)), "snow_slope.png")
    # forest layers
    for name, col, seed, base in [("forest_back.png", (40, 52, 50, 255), 4, 420), ("forest_mid.png", (16, 22, 22, 255), 5, 300)]:
        img = canvas(w, h); d = ImageDraw.Draw(img); r = np.random.default_rng(seed)
        d.rectangle([0, base + 260, w, h], fill=col)
        for _ in range(38):
            x = float(r.uniform(0, w)); top = base - float(r.uniform(0, 220)); bw = float(r.uniform(40, 90))
            d.polygon([(x, top), (x - bw, base + 280), (x + bw, base + 280)], fill=col)
            d.rectangle([x - 6, base + 200, x + 6, base + 300], fill=col)
        save(img.filter(ImageFilter.GaussianBlur(2 if seed == 4 else 0.8)), name)
    # village
    img = canvas(w, h); d = ImageDraw.Draw(img)
    for i, x in enumerate(range(60, w, 230)):
        hh = 160 + (i % 3) * 40
        d.rectangle([x, 600 - hh, x + 170, 640], fill=INK)
        d.polygon([(x - 20, 600 - hh), (x + 85, 600 - hh - 110), (x + 190, 600 - hh)], fill=INK)
        if i % 2 == 0:
            d.rectangle([x + 60, 600 - hh + 50, x + 100, 600 - hh + 100], fill=(30, 28, 24, 255))
    d.rectangle([0, 630, w, h], fill=INK)
    save(img.filter(ImageFilter.GaussianBlur(0.8)), "village_houses.png")
    # harbor / pier
    img = canvas(w, h); d = ImageDraw.Draw(img)
    d.rectangle([0, 520, 1100, 560], fill=INK)
    for x in range(30, 1100, 120):
        d.rectangle([x, 540, x + 18, 760], fill=INK)
    d.rectangle([1150, 300, 1450, 560], fill=INK); d.polygon([(1130, 300), (1300, 200), (1470, 300)], fill=INK)
    for x in (300, 700):
        d.rectangle([x, 380, x + 10, 520], fill=INK)
    save(img.filter(ImageFilter.GaussianBlur(0.8)), "harbor_pier.png")
    # lighthouse on rock island
    img = canvas(1000, 1600); d = ImageDraw.Draw(img)
    d.polygon([(80, 1600), (200, 1180), (420, 1100), (700, 1150), (900, 1300), (980, 1600)], fill=INK)
    d.polygon([(430, 1140), (470, 520), (590, 520), (630, 1140)], fill=(14, 18, 20, 255))
    d.rectangle([450, 440, 610, 520], fill=INK); d.polygon([(440, 440), (530, 370), (620, 440)], fill=INK)
    d.rectangle([475, 455, 585, 505], fill=(200, 190, 150, 255))
    d.rectangle([640, 1060, 820, 1150], fill=INK); d.polygon([(630, 1060), (730, 1000), (830, 1060)], fill=INK)
    save(img.filter(ImageFilter.GaussianBlur(0.8)), "lighthouse_island.png")
    g = 900; yy, xx = np.mgrid[0:g, 0:g].astype(np.float32)
    ang = np.arctan2(yy - g / 2, xx - g / 2); r = np.sqrt((xx - g / 2) ** 2 + (yy - g / 2) ** 2) / (g / 2)
    beam = np.clip(1 - np.abs(ang) / 0.18, 0, 1) * np.clip(1 - r, 0, 1) ** 0.7 + np.clip(1 - r * 5, 0, 1)
    save(rgba(np.dstack([beam * 210, beam * 200, beam * 160]), np.ones((g, g))), "light_beam.png")
    # ice / arctic ships
    img = canvas(w, h); d = ImageDraw.Draw(img)
    d.polygon([(0, 500), (300, 470), (420, 520), (800, 480), (1200, 530), (1600, 490), (1600, h), (0, h)], fill=(190, 200, 208, 255))
    for x in (200, 900, 1300):
        d.polygon([(x, 500), (x + 60, 400), (x + 140, 505)], fill=(170, 182, 192, 255))
    save(img.filter(ImageFilter.GaussianBlur(1.5)), "ice_field.png")
    # beach + jungle
    img = canvas(w, h); d = ImageDraw.Draw(img)
    d.polygon([(0, 600), (700, 560), (1600, 640), (1600, h), (0, h)], fill=(120, 108, 90, 255))
    save(img.filter(ImageFilter.GaussianBlur(2)), "beach_sand.png")
    img = canvas(w, h); d = ImageDraw.Draw(img); r = np.random.default_rng(8)
    d.rectangle([0, 520, 600, h], fill=INK)
    for _ in range(14):
        x = float(r.uniform(0, 600)); top = float(r.uniform(80, 300))
        d.line([(x, 560), (x + 40, top)], fill=INK, width=12)
        for k in range(7):
            a = k / 7 * math.pi * 2
            d.line([(x + 40, top), (x + 40 + 140 * math.cos(a), top + 60 * math.sin(a) + 40)], fill=INK, width=10)
    save(img.filter(ImageFilter.GaussianBlur(1.0)), "jungle_edge.png")


def interiors():
    w, h = 1300, 2300
    # wooden cabin wall
    n = noise2(w, h, 70, 30, 3)
    planks = (np.sin(np.arange(h)[:, None] / h * math.pi * 40) > 0.96) * 0.5
    arr = np.dstack([46 + n * 30, 32 + n * 20, 22 + n * 14]) * (1 - planks[..., None] * np.ones((1, w, 1)) * 0.6)
    save(rgba(arr, np.ones((h, w))), "cabin_wall.png")
    img = canvas(600, 700); d = ImageDraw.Draw(img)
    d.rounded_rectangle([40, 40, 560, 660], 40, outline=(20, 14, 10, 255), width=40)
    d.line([(300, 40), (300, 660)], fill=(20, 14, 10, 255), width=24); d.line([(40, 350), (560, 350)], fill=(20, 14, 10, 255), width=24)
    save(img, "cabin_window_frame.png")
    sky = grad_img(560, 640, [(0, (30, 44, 54)), (1, (70, 84, 90))], 0.1, 71, 120)
    save(sky, "cabin_window_view.png")
    # table top (overhead)
    n = noise2(1300, 2300, 72, 50, 4)
    grain = np.sin(np.arange(1300)[None, :] / 9 + n * 12) * 0.5 + 0.5
    arr = np.dstack([60 + grain * 26 + n * 20, 40 + grain * 18 + n * 14, 26 + grain * 10])
    save(rgba(arr, np.ones((2300, 1300))), "table_wood.png")
    # paper map (overhead)
    w2, h2 = 1100, 1500
    paper = np.dstack([196 + noise2(w2, h2, 73, 80, 4) * 30] * 3) * np.array([1.0, 0.93, 0.78])
    img = rgba(paper, np.ones((h2, w2))); d = ImageDraw.Draw(img)
    for i in range(0, w2, 110):
        d.line([(i, 0), (i, h2)], fill=(150, 130, 100, 110), width=1)
    for j in range(0, h2, 110):
        d.line([(0, j), (w2, j)], fill=(150, 130, 100, 110), width=1)
    coast = [(0, 200), (120, 260), (180, 420), (140, 600), (230, 800), (160, 1000), (90, 1200), (0, 1300)]
    d.line(coast, fill=(90, 70, 50, 255), width=5)
    d.line([(1100, 500), (980, 620), (1010, 800), (930, 960), (1000, 1150), (1100, 1260)], fill=(90, 70, 50, 255), width=5)
    for cx, cy in [(720, 760), (760, 720), (690, 800)]:
        d.ellipse([cx - 14, cy - 9, cx + 14, cy + 9], outline=(90, 70, 50, 255), width=4)
    save(img, "paper_map.png")
    route = canvas(w2, h2); d = ImageDraw.Draw(route)
    pts = [(170, 430), (330, 520), (520, 640), (700, 760), (860, 820)]
    d.line(pts, fill=(150, 30, 26, 255), width=9, joint="curve")
    d.ellipse([850, 810, 872, 832], fill=(150, 30, 26, 255))
    save(route, "map_route.png")
    # archive shelves
    img = canvas(1300, 2300); d = ImageDraw.Draw(img); r = np.random.default_rng(9)
    d.rectangle([0, 0, 1300, 2300], fill=(24, 22, 20, 255))
    for y in range(120, 2300, 300):
        d.rectangle([0, y, 1300, y + 24], fill=(10, 9, 8, 255))
        x = 20
        while x < 1280:
            bw = int(r.integers(30, 80)); bh = int(r.integers(150, 260)); c = int(r.integers(40, 90))
            d.rectangle([x, y - bh, x + bw, y], fill=(c, int(c * 0.85), int(c * 0.7), 255)); x += bw + 6
    save(img.filter(ImageFilter.GaussianBlur(0.6)), "archive_shelves.png")
    # newspaper page
    w3, h3 = 1000, 1400
    paper = np.dstack([200 + noise2(w3, h3, 74, 60, 4) * 25] * 3) * np.array([1.0, 0.95, 0.84])
    img = rgba(paper, np.ones((h3, w3))); d = ImageDraw.Draw(img)
    d.rectangle([60, 70, 940, 190], fill=(40, 36, 30, 255))
    for col in range(3):
        for y in range(260, 1340, 26):
            x0 = 60 + col * 300
            d.line([(x0, y), (x0 + 260 - (y * 7 % 60), y)], fill=(70, 64, 56, 200), width=8)
    d.rectangle([370, 300, 640, 560], fill=(90, 84, 74, 255))
    save(img, "newspaper_page.png")
    # radio room panel
    img = canvas(1300, 1500); d = ImageDraw.Draw(img)
    d.rectangle([60, 300, 1240, 1200], fill=(26, 30, 30, 255))
    for i in range(6):
        cx = 200 + i * 180
        d.ellipse([cx - 55, 520, cx + 55, 630], fill=(12, 14, 14, 255), outline=(70, 76, 72, 255), width=4)
        d.line([(cx, 575), (cx + 35, 545)], fill=(170, 160, 120, 255), width=5)
    d.rectangle([160, 760, 1140, 900], fill=(40, 46, 40, 255))
    d.rectangle([180, 780, 1120, 880], fill=(150, 140, 90, 255))
    for x in range(200, 1120, 40):
        d.line([(x, 790), (x, 820 + (x % 80) // 4)], fill=(40, 36, 20, 255), width=3)
    save(img.filter(ImageFilter.GaussianBlur(0.5)), "radio_panel.png")
    # cave / basement walls
    n = noise2(1300, 2300, 75, 200, 5)
    save(rgba(np.dstack([20 + n * 40, 18 + n * 34, 16 + n * 28]), np.ones((2300, 1300))), "cave_wall.png")
    img = canvas(1300, 2300); d = ImageDraw.Draw(img)
    n2 = noise2(1300, 2300, 76, 60, 3)
    base = rgba(np.dstack([34 + n2 * 20, 33 + n2 * 18, 30 + n2 * 16]), np.ones((2300, 1300)))
    d = ImageDraw.Draw(base)
    for y in range(0, 2300, 90):
        off = 0 if (y // 90) % 2 else 90
        for x in range(-off, 1300, 180):
            d.rectangle([x, y, x + 176, y + 86], outline=(18, 17, 15, 255), width=4)
    save(base, "basement_wall.png")
    # cave mouth foreground
    img = canvas(1400, 2000); d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 1400, 2000], fill=INK)
    d.ellipse([260, 300, 1140, 1600], fill=(0, 0, 0, 0))
    save(img.filter(ImageFilter.GaussianBlur(12)), "cave_mouth.png")
    # door frame foreground
    img = canvas(1400, 2400); d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 380, 2400], fill=INK); d.rectangle([1020, 0, 1400, 2400], fill=INK); d.rectangle([0, 0, 1400, 220], fill=INK)
    save(img.filter(ImageFilter.GaussianBlur(4)), "door_frame.png")


def objects():
    def obj(name, w, h, draw, blur=0.6):
        img = canvas(w, h); draw(ImageDraw.Draw(img), w, h)
        save(img.filter(ImageFilter.GaussianBlur(blur)) if blur else img, name)
    obj("logbook.png", 800, 600, lambda d, w, h: (d.rectangle([40, 40, 760, 560], fill=(70, 46, 30, 255)), d.rectangle([60, 60, 395, 540], fill=(214, 200, 168, 255)),
        d.rectangle([405, 60, 740, 540], fill=(208, 194, 160, 255)), [d.line([(90, y), (360 - (y % 50), y)], fill=(80, 70, 60, 200), width=4) for y in range(110, 520, 32)],
        [d.line([(435, y), (700 - (y % 70), y)], fill=(80, 70, 60, 200), width=4) for y in range(110, 300, 32)]))
    obj("slate_log.png", 700, 520, lambda d, w, h: (d.rectangle([20, 20, 680, 500], fill=(90, 62, 38, 255)), d.rectangle([50, 50, 650, 470], fill=(38, 44, 46, 255)),
        [d.line([(90, y), (560 - (y * 3 % 120), y)], fill=(190, 194, 186, 220), width=5) for y in range(110, 430, 46)]))
    obj("compass_body.png", 500, 500, lambda d, w, h: (d.ellipse([20, 20, 480, 480], fill=(120, 90, 50, 255)), d.ellipse([60, 60, 440, 440], fill=(214, 204, 176, 255)),
        [d.line([(250, 70), (250, 100)], fill=(60, 50, 40, 255), width=4)]))
    obj("compass_needle.png", 500, 500, lambda d, w, h: (d.polygon([(250, 90), (268, 250), (232, 250)], fill=(150, 34, 28, 255)), d.polygon([(250, 410), (268, 250), (232, 250)], fill=(40, 40, 44, 255)),
        d.ellipse([238, 238, 262, 262], fill=(80, 70, 50, 255))))
    obj("sextant.png", 700, 600, lambda d, w, h: (d.pieslice([60, 60, 640, 640], 200, 340, outline=(150, 120, 70, 255), width=18), d.line([(350, 350), (120, 160)], fill=(150, 120, 70, 255), width=14),
        d.line([(350, 350), (580, 160)], fill=(150, 120, 70, 255), width=14), d.rectangle([330, 300, 370, 400], fill=(110, 90, 50, 255))))
    def barrel(d, w, h):
        d.ellipse([60, 20, 440, 140], fill=(70, 46, 28, 255)); d.rectangle([60, 80, 440, 620], fill=(84, 56, 34, 255)); d.ellipse([60, 560, 440, 680], fill=(70, 46, 28, 255))
        for y in (160, 350, 540):
            d.rectangle([56, y, 444, y + 22], fill=(40, 36, 32, 255))
    obj("barrel.png", 500, 700, barrel)
    obj("lifeboat.png", 900, 400, lambda d, w, h: (d.polygon([(40, 140), (860, 140), (760, 330), (140, 330)], fill=(24, 28, 30, 255)), d.line([(60, 150), (840, 150)], fill=(60, 64, 60, 255), width=8)))
    obj("lifeboat_empty_davits.png", 900, 600, lambda d, w, h: ([d.line([(x, 560), (x, 120), (x + 120, 60)], fill=INK, width=18) for x in (160, 640)],
        d.line([(280, 60), (280, 300)], fill=(40, 40, 40, 255), width=4), d.line([(760, 60), (760, 260)], fill=(40, 40, 40, 255), width=4)))
    def lantern(d, w, h):
        d.rectangle([150, 30, 250, 60], fill=INK); d.arc([140, 0, 260, 80], 180, 360, fill=INK, width=8)
        d.polygon([(120, 80), (280, 80), (260, 330), (140, 330)], fill=(30, 26, 20, 200)); d.ellipse([170, 160, 230, 260], fill=(255, 196, 110, 255)); d.rectangle([110, 330, 290, 370], fill=INK)
    obj("lantern.png", 400, 400, lantern, 0.8)
    g = 800; yy, xx = np.mgrid[0:g, 0:g].astype(np.float32)
    r = np.sqrt((xx - g / 2) ** 2 + (yy - g / 2) ** 2) / (g / 2); a = np.clip(1 - r, 0, 1) ** 1.8
    save(rgba(np.dstack([a * 255, a * 170, a * 90]), np.ones((g, g))), "warm_glow.png")
    obj("pocket_watch.png", 500, 600, lambda d, w, h: (d.ellipse([60, 120, 440, 500], fill=(150, 120, 60, 255)), d.ellipse([90, 150, 410, 470], fill=(220, 212, 190, 255)),
        d.ellipse([220, 40, 280, 130], outline=(150, 120, 60, 255), width=14), d.line([(250, 310), (250, 200)], fill=(30, 30, 30, 255), width=8)))
    obj("letter.png", 700, 900, lambda d, w, h: (d.rectangle([40, 40, 660, 860], fill=(218, 206, 176, 255)), [d.line([(90, y), (600 - (y * 5 % 140), y)], fill=(60, 50, 80, 210), width=4) for y in range(120, 800, 40)]))
    obj("photo_old.png", 700, 860, lambda d, w, h: (d.rectangle([20, 20, 680, 840], fill=(226, 216, 190, 255)), d.rectangle([70, 70, 630, 700], fill=(110, 98, 80, 255)),
        d.ellipse([250, 200, 330, 290], fill=(60, 52, 44, 255)), d.rectangle([240, 290, 340, 560], fill=(60, 52, 44, 255)),
        d.ellipse([380, 220, 450, 300], fill=(60, 52, 44, 255)), d.rectangle([370, 300, 460, 560], fill=(60, 52, 44, 255))), 1.2)
    obj("radio_set.png", 800, 600, lambda d, w, h: (d.rectangle([40, 120, 760, 560], fill=(40, 34, 28, 255)), d.rectangle([80, 170, 480, 330], fill=(170, 150, 90, 255)),
        [d.ellipse([x, 400, x + 90, 490], fill=(20, 18, 16, 255)) for x in (120, 300, 520)], d.line([(600, 120), (700, 10)], fill=INK, width=8)))
    obj("tent_torn.png", 1000, 600, lambda d, w, h: (d.polygon([(60, 520), (480, 120), (940, 520)], fill=(120, 110, 96, 255)), d.line([(420, 220), (470, 480)], fill=(30, 30, 30, 255), width=10),
        d.line([(560, 260), (600, 470)], fill=(30, 30, 30, 255), width=8), d.rectangle([0, 520, 1000, 600], fill=(210, 216, 222, 255))), 1.0)
    obj("footprints.png", 600, 1200, lambda d, w, h: [d.ellipse([280 + 60 * (i % 2) - 25 + i * 3, 1150 - i * 95 - 30, 280 + 60 * (i % 2) + 25 + i * 3, 1150 - i * 95 + 30], fill=(110, 120, 130, 200)) for i in range(12)], 2)
    obj("key_old.png", 600, 300, lambda d, w, h: (d.ellipse([30, 70, 190, 230], outline=(140, 110, 60, 255), width=26), d.rectangle([180, 135, 560, 165], fill=(140, 110, 60, 255)),
        d.rectangle([480, 165, 510, 230], fill=(140, 110, 60, 255)), d.rectangle([530, 165, 556, 210], fill=(140, 110, 60, 255))))
    obj("oilskin_coat.png", 600, 1100, lambda d, w, h: (d.line([(300, 10), (300, 80)], fill=INK, width=8), d.polygon([(200, 90), (400, 90), (470, 1040), (130, 1040)], fill=(110, 100, 50, 255)),
        d.polygon([(200, 90), (120, 500), (170, 520), (230, 200)], fill=(96, 88, 44, 255)), d.polygon([(400, 90), (480, 500), (430, 520), (370, 200)], fill=(96, 88, 44, 255))), 1.2)
    obj("bottle_message.png", 300, 700, lambda d, w, h: (d.rectangle([110, 40, 190, 160], fill=(60, 90, 80, 200)), d.rounded_rectangle([60, 150, 240, 660], 40, fill=(60, 100, 86, 190)),
        d.rectangle([110, 260, 190, 560], fill=(214, 200, 160, 230))))
    obj("ship_wheel.png", 700, 700, lambda d, w, h: (d.ellipse([110, 110, 590, 590], outline=(60, 40, 24, 255), width=40), d.ellipse([300, 300, 400, 400], fill=(60, 40, 24, 255)),
        [d.line([(350 + 330 * math.cos(k * math.pi / 4), 350 + 330 * math.sin(k * math.pi / 4)), (350, 350)], fill=(60, 40, 24, 255), width=22) for k in range(8)]))
    obj("anchor.png", 600, 800, lambda d, w, h: (d.line([(300, 80), (300, 680)], fill=INK, width=40), d.ellipse([250, 20, 350, 120], outline=INK, width=24),
        d.arc([80, 380, 520, 760], 0, 180, fill=INK, width=40), d.line([(180, 200), (420, 200)], fill=INK, width=30)))


def characters():
    def fig(name, w, h, draw, blur=1.0):
        img = canvas(w, h); draw(ImageDraw.Draw(img)); save(img.filter(ImageFilter.GaussianBlur(blur)), name)
    def standing(d, cap=False, coat=True):
        d.ellipse([215, 70, 305, 170], fill=INK)
        if cap:
            d.rectangle([200, 60, 320, 95], fill=INK); d.rectangle([185, 90, 335, 104], fill=INK)
        d.polygon([(190, 180), (330, 180), (370, 700 if coat else 560), (150, 700 if coat else 560)], fill=INK)
        d.rectangle([185, 680, 240, 1000], fill=INK); d.rectangle([280, 680, 335, 1000], fill=INK)
        d.polygon([(190, 190), (140, 560), (175, 570), (215, 260)], fill=INK); d.polygon([(330, 190), (380, 560), (345, 570), (305, 260)], fill=INK)
    fig("silhouette_standing.png", 520, 1020, lambda d: standing(d))
    fig("silhouette_captain.png", 520, 1020, lambda d: standing(d, cap=True))
    fig("silhouette_back_far.png", 520, 1020, lambda d: standing(d, coat=False), 2.0)
    def seated(d):
        d.ellipse([210, 160, 300, 260], fill=INK); d.polygon([(180, 270), (320, 270), (350, 620), (160, 620)], fill=INK)
        d.polygon([(310, 300), (470, 470), (450, 500), (300, 380)], fill=INK); d.rectangle([140, 600, 500, 650], fill=INK)
    fig("silhouette_seated_writing.png", 600, 800, seated)
    def group(d):
        for i, x in enumerate(range(40, 900, 150)):
            s = 0.8 + (i % 3) * 0.1; y0 = 300 - int(80 * s)
            d.ellipse([x + 30, y0, x + 30 + 70 * s, y0 + 70 * s], fill=INK)
            d.polygon([(x, y0 + 80 * s), (x + 130 * s, y0 + 80 * s), (x + 150 * s, 700), (x - 20, 700)], fill=INK)
    fig("silhouette_group.png", 1000, 720, group, 1.4)
    def robed(d):
        d.ellipse([220, 60, 300, 150], fill=(10, 30, 22, 255)); d.polygon([(260, 40), (180, 1000), (360, 1000)], fill=(10, 30, 22, 230))
    fig("silhouette_robed_far.png", 520, 1020, robed, 3.0)
    def hands(d):
        d.polygon([(0, 500), (260, 380), (340, 400), (330, 440), (60, 600)], fill=INK)
        for k in range(4):
            d.line([(300, 400 + k * 12), (420, 360 + k * 22)], fill=INK, width=16)
    fig("hands_reach.png", 500, 600, hands, 1.5)


def textures():
    w, h = 540, 960
    paper = np.dstack([200 + noise2(w, h, 81, 40, 5) * 50] * 3) * np.array([1.0, 0.9, 0.72])
    save(rgba(paper, np.ones((h, w))), "paper_texture.png")  # multiply layer
    n = noise2(w * 2, h, 82, 6, 2)
    g = (n > 0.62) * 0.5
    save(rgba(np.dstack([g * 255] * 3), g), "film_grain.png")  # tiled
    rain = canvas(1080, 1920); d = ImageDraw.Draw(rain); r = np.random.default_rng(83)
    for _ in range(500):
        x, y = float(r.uniform(0, 1080)), float(r.uniform(0, 1920)); ln = float(r.uniform(20, 60))
        d.line([(x, y), (x - 4, y + ln)], fill=(190, 200, 210, 90), width=2)
    save(rain, "rain_streaks.png")
    smoke = noise2(1200, 1600, 84, 300, 5)
    y = np.linspace(0, 1, 1600)[:, None]; x = np.linspace(-1, 1, 1200)[None, :]
    a = np.clip(smoke - 0.35, 0, 1) * 1.6 * np.clip(1 - np.abs(x) * 1.2, 0, 1) * y
    save(rgba(np.dstack([np.full((1600, 1200), 120.0)] * 3), a), "smoke_column.png")
    shadow = canvas(1400, 2400); d = ImageDraw.Draw(shadow)
    d.polygon([(300, 0), (900, 0), (1300, 2400), (100, 2400)], fill=(0, 0, 0, 170))
    save(shadow.filter(ImageFilter.GaussianBlur(90)), "shadow_shape.png")
    q = canvas(1400, 900); d = ImageDraw.Draw(q)
    save(q, "empty.png")


def main():
    os.makedirs(OUT, exist_ok=True)
    sky_night(); moon(); sea_far(); sea_mid(); ship()
    fog("fog_back.png", 61, 0.75); fog("fog_front.png", 62, 0.55, 1000)
    foreground_rail(); particles(); vignette(); masks()
    skies(); silhouettes_land(); interiors(); objects(); characters(); textures()
    print("placeholders ->", OUT, len(os.listdir(OUT)), "files")


if __name__ == "__main__":
    sys.exit(main())
