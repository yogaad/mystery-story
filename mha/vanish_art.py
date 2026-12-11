"""Ship parts for the JSON vanish scenes (mha/vanish.py), drawn once with PIL and cached under assets/scenes/vanish/.

Every part of one ship is drawn on the SAME canvas (same size, same waterline), so all parts share position, width,
anchor and keyframes: the interpreter can fade the rigging, the lights and the wake at different times while the
ship still moves as one piece.

  ship_parts(kind) -> {"canvas": [w, h], "waterline": v, "parts": {"hull": rel, "rigging": rel, "lights": [rel, ...], ...}}
  night_dim()      -> small dark navy square, stretched over the frame to darken the night
"""
import os

from .library import ASSETS

REL = "scenes/vanish/"
INK = (10, 13, 18, 255)
LAMP = (255, 214, 150)


def _path(name):
    return os.path.join(ASSETS, REL, name)


def _save(im, name):
    os.makedirs(os.path.join(ASSETS, REL), exist_ok=True)
    im.save(_path(name), optimize=True)
    return REL + name


def _have(*names):
    return all(os.path.exists(_path(n)) for n in names)


def _lights_png(name, size, groups, ss=3):
    """One PNG per light group: warm dots (rects) with a soft glow, on the ship canvas."""
    from PIL import Image, ImageDraw, ImageFilter
    w, h = size
    out = []
    for k, rects in enumerate(groups, 1):
        fn = "%s_light_%d.png" % (name, k)
        if not _have(fn):
            glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            dg = ImageDraw.Draw(glow)
            for x0, y0, x1, y1 in rects:
                cx, cy, r = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0) * 1.8 + 6
                dg.ellipse([cx - r, cy - r, cx + r, cy + r], fill=LAMP + (110,))
            glow = glow.filter(ImageFilter.GaussianBlur(7))
            core = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
            dc = ImageDraw.Draw(core)
            for x0, y0, x1, y1 in rects:
                dc.rectangle([x0 * ss, y0 * ss, x1 * ss, y1 * ss], fill=LAMP + (255,))
            glow.alpha_composite(core.resize((w, h), Image.LANCZOS))
            _save(glow, fn)
        out.append(REL + fn)
    return out


def _wake_png(name, size, y, stern_x, direction, length, bow_x):
    """Pale foam at the waterline: a streak trailing behind the stern (direction -1 = trails to the left) and a small
    bow wave."""
    from PIL import Image, ImageDraw, ImageFilter
    fn = name + "_wake.png"
    if _have(fn):
        return REL + fn
    w, h = size
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for k in range(7):   # broken streaks, thinner and fainter further from the stern
        f0, f1 = k / 7.0, (k + 0.8) / 7.0
        xa, xb = stern_x + direction * length * f0, stern_x + direction * length * f1
        th = 7 * (1 - f0) + 2
        a = int(190 * (1 - f0) ** 1.3)
        yy = y - 2 + (k % 2) * 4
        d.rounded_rectangle([min(xa, xb), yy - th / 2, max(xa, xb), yy + th / 2], radius=th / 2, fill=(214, 228, 236, a))
    d.ellipse([bow_x - 26, y - 6, bow_x + 26, y + 6], fill=(214, 228, 236, 150))
    im = im.filter(ImageFilter.GaussianBlur(2.2))
    return _save(im, fn)


def _steam():
    from PIL import Image, ImageDraw, ImageFilter
    w, h, ox, oy, ss = 1200, 440, 150, 60, 3
    names = ("steam_hull.png", "steam_rigging.png", "steam_smoke.png")
    if not _have(*names):
        S = lambda pts: [((x + ox) * ss, (y + oy) * ss) for x, y in pts]  # noqa: E731
        hull = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(hull)
        d.polygon(S([(10, 205), (60, 222), (860, 222), (895, 200), (860, 318), (70, 318)]), fill=INK)   # hull
        d.polygon(S([(80, 165), (200, 165), (200, 222), (80, 222)]), fill=INK)                 # bridge house
        d.polygon(S([(95, 128), (185, 128), (185, 165), (95, 165)]), fill=INK)                 # wheelhouse
        d.polygon(S([(690, 168), (820, 168), (820, 222), (690, 222)]), fill=INK)               # aft house
        d.polygon(S([(728, 88), (770, 88), (776, 168), (722, 168)]), fill=INK)                 # funnel
        d.line(S([(60, 222), (860, 222)]), fill=(72, 86, 106, 255), width=2 * ss)              # moon rim on the deck line
        _save(hull.resize((w, h), Image.LANCZOS), names[0])
        rig = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(rig)
        for x in (290, 410, 530):                                                              # kingposts + derricks
            d.rectangle(S([(x, 120), (x + 14, 222)]), fill=INK)
            d.line(S([(x + 7, 212), (x + 78, 150)]), fill=INK, width=6 * ss)
        for x, top in ((230, 30), (640, 50)):                                                  # masts
            d.rectangle(S([(x, top), (x + 9, 222)]), fill=INK)
        d.line(S([(234, 34), (644, 54)]), fill=INK, width=2 * ss)                               # aerial
        _save(rig.resize((w, h), Image.LANCZOS), names[1])
        smoke = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(smoke)
        for k in range(6):   # puffs from the funnel, trailing aft (the ship heads left, smoke drifts right and up)
            cx, cy, r = 750 + ox + k * 42, 70 + oy - k * 9, 20 + k * 7
            d.ellipse([cx - r, cy - r * 0.7, cx + r, cy + r * 0.7], fill=(62, 70, 80, 150 - k * 18))
        _save(smoke.filter(ImageFilter.GaussianBlur(9)), names[2])
    P = lambda x, y: (x + ox, y + oy)  # noqa: E731
    groups = [   # masthead lamp, wheelhouse windows, aft house portholes, hull portholes (going out in this order by default)
        [P(231, 27) + P(238, 34)],
        [P(102 + 26 * i, 138) + P(114 + 26 * i, 146) for i in range(3)],
        [P(702 + 28 * i, 186) + P(711 + 28 * i, 194) for i in range(4)],
        [P(260 + 64 * i, 248) + P(267 + 64 * i, 255) for i in range(7)],
    ]
    lights = _lights_png("steam", (w, h), [[(a, b, c, e) for a, b, c, e in g] for g in groups])
    wake = _wake_png("steam", (w, h), 318 + oy, 860 + ox, +1, 300, 30 + ox)   # heads left: wake trails to the right
    return {"canvas": [w, h], "waterline": round((318 + oy) / h, 4),
            "parts": {"hull": REL + names[0], "rigging": REL + names[1], "smoke": REL + names[2], "wake": wake, "lights": lights}}


def _sail():
    w, h = 1400, 1400
    groups = [   # stern lantern, cabin window, masthead lamp, bow lantern
        [(256, 916, 268, 930)],
        [(470, 946, 482, 956), (500, 946, 512, 956)],
        [(902, 168, 912, 178)],
        [(1146, 936, 1156, 948)],
    ]
    lights = _lights_png("sail", (w, h), groups)
    wake = _wake_png("sail", (w, h), 1092, 330, -1, 330, 1150)   # heads right: wake trails to the left
    return {"canvas": [w, h], "waterline": 0.78,
            "parts": {"hull": "placeholder/ship_hull.png", "rigging": "placeholder/ship_rigging.png", "wake": wake, "lights": lights}}


def ship_parts(kind):
    return _sail() if kind == "sail" else _steam()


def night_dim():
    from PIL import Image
    fn = "night_dim_tall.png"   # tall (18x40): at width 1.4 it covers the whole 9:16 frame, also with camera zoom/roll
    if not _have(fn):
        _save(Image.new("RGBA", (18, 40), (6, 10, 18, 255)), fn)
    return REL + fn


def wave_crest():
    """One big dark storm wave (opaque body, curling foam lip) that can rise in front of the ship and hide it."""
    import math
    from PIL import Image, ImageDraw, ImageFilter
    fn = "wave_crest.png"
    if _have(fn):
        return REL + fn
    W, H = 1800, 900
    S = 2   # draw at 2x, then downsample (smooth edges)

    def top(x):   # crest line (y in px): a broad crest in the middle, smaller swells at the sides
        u = x / W
        big = math.exp(-((u - 0.47) / 0.17) ** 2)
        return 250 - 190 * big + 34 * math.sin(u * 13.0 + 0.6) * (1 - big) + 10 * math.sin(u * 41.0)
    pts = [(x, top(x)) for x in range(0, W + 1, 6)]
    body = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(body)
    d.polygon([(x * S, y * S) for x, y in pts] + [(W * S, H * S), (0, H * S)], fill=(17, 25, 31, 255))
    body = body.resize((W, H), Image.LANCZOS)
    # darker toward the bottom, a little lighter just under the lip
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for y in range(H):
        a = int(150 * min(1.0, max(0.0, (y - 200) / 600.0)))
        sd.line([(0, y), (W, y)], fill=(4, 7, 10, a))
    body = Image.alpha_composite(body, Image.composite(shade, Image.new("RGBA", (W, H), (0, 0, 0, 0)), body.split()[3]))
    # foam along the lip, and a few streaks on the face of the wave
    foam = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fd = ImageDraw.Draw(foam)
    fd.line([(x, y + 4) for x, y in pts], fill=(170, 186, 192, 200), width=7)
    for k in range(9):
        y0 = 40 * k + 30
        fd.line([(x, top(x) + y0 + 6 * math.sin(x / 70.0 + k)) for x in range(0, W + 1, 8)], fill=(120, 138, 146, max(16, 70 - 7 * k)), width=3)
    foam = foam.filter(ImageFilter.GaussianBlur(2.2))
    foam.putalpha(Image.composite(foam.split()[3], Image.new("L", (W, H), 0), body.split()[3].point(lambda v: 255 if v > 8 else 0)))
    im = Image.alpha_composite(body, foam)
    return _save(im, fn)


def fog_bank():
    """The front fog with soft left/right edges, so a fog wall that slides in has no hard border (fog_front.png is made to tile)."""
    from PIL import Image
    from .library import ASSETS
    fn = "fog_bank.png"
    if _have(fn):
        return REL + fn
    im = Image.open(os.path.join(ASSETS, "placeholder/fog_front.png")).convert("RGBA")
    w, h = im.size
    edge = int(w * 0.28)
    ramp = Image.new("L", (w, 1))
    for x in range(w):
        d = min(x, w - 1 - x) / float(edge)
        ramp.putpixel((x, 0), int(255 * min(1.0, d) ** 1.6))
    r, g, b, a = im.split()
    a = Image.composite(a, Image.new("L", (w, h), 0), ramp.resize((w, h)))
    return _save(Image.merge("RGBA", (r, g, b, a)), fn)
