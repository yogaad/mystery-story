"""Drawn sets for the generic shots (cached PNGs under assets/scenes/generic/, drawn once with PIL, seeded so they
never change between renders).

  steel_hold()          -> dict of assets: back (riveted steel hold with an open hatch), girder (foreground beam)
  cargo(kind)           -> heap of ore / coal ("ore") or stacked crates ("crates"), anchored at the bottom
  hanging_lamp()        -> caged lamp on a cord, pivot at the top of the cord
  steamer()             -> dark side silhouette of an early 20th-century steamer / collier (waterline at the bottom)
"""
import math
import os
import random

from .library import ASSETS

REL = "scenes/generic/"
W, H = 1080, 1920


def _path(name):
    return os.path.join(ASSETS, REL, name)


def _save(im, name):
    os.makedirs(os.path.join(ASSETS, REL), exist_ok=True)
    im.save(_path(name), optimize=True)
    return REL + name


def _have(name):
    return os.path.exists(_path(name))


def steel_hold():
    from PIL import Image, ImageDraw, ImageFilter
    out = {"back": REL + "hold_steel_back.png", "girder": REL + "hold_steel_girder.png"}
    if not _have("hold_steel_back.png"):
        im = Image.new("RGBA", (W, H))
        d = ImageDraw.Draw(im)
        for y in range(H):  # darker toward the floor, a little light from the hatch at the top
            u = y / H
            c = (int(52 - 30 * u), int(56 - 32 * u), int(60 - 34 * u), 255)
            d.line([(0, y), (W, y)], fill=c)
        # hatch opening (dim night sky) with its beams
        hx0, hx1, hy0, hy1 = 300, 780, 0, 250
        d.rectangle([hx0, hy0, hx1, hy1], fill=(70, 84, 104, 255))
        for x in range(hx0, hx1 + 1, 120):
            d.rectangle([x - 9, hy0, x + 9, hy1], fill=(22, 24, 27, 255))
        d.rectangle([hx0 - 30, hy1, hx1 + 30, hy1 + 34], fill=(30, 32, 35, 255))
        # side walls in perspective: frames (ribs) and plate seams with rivets
        rnd = random.Random(1918)
        for k in range(9):
            x = 40 + k * 125
            d.rectangle([x, 290, x + 20, 1450], fill=(30, 33, 37, 255))
            d.line([(x + 20, 290), (x + 20, 1450)], fill=(78, 82, 88, 255), width=2)
        for y in range(380, 1450, 180):
            d.line([(0, y), (W, y)], fill=(24, 26, 29, 255), width=4)
            d.line([(0, y + 3), (W, y + 3)], fill=(70, 74, 80, 255), width=1)
            for x in range(20, W, 34):
                d.ellipse([x - 3, y - 12, x + 3, y - 6], fill=(84, 88, 92, 255))
        # rust streaks
        for _ in range(26):
            x, y = rnd.randint(0, W), rnd.randint(300, 1300)
            d.line([(x, y), (x + rnd.randint(-6, 6), y + rnd.randint(60, 200))], fill=(92, 54, 30, 90), width=rnd.randint(3, 8))
        # floor
        d.polygon([(0, 1450), (W, 1450), (W, H), (0, H)], fill=(20, 21, 23, 255))
        im = im.filter(ImageFilter.GaussianBlur(1.2))
        _save(im, "hold_steel_back.png")
    if not _have("hold_steel_girder.png"):
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.polygon([(0, 1180), (150, 1180), (60, H), (0, H)], fill=(10, 11, 12, 255))          # pillar left
        d.polygon([(0, 520), (W, 430), (W, 480), (0, 575)], fill=(12, 13, 15, 255))          # cross beam
        for x in range(30, W, 70):
            y = 548 - x * 90 / W
            d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(40, 42, 46, 255))
        d.polygon([(960, 1100), (W, 1060), (W, H), (1000, H)], fill=(9, 10, 11, 255))       # pillar right
        _save(im, "hold_steel_girder.png")
    return out


def cargo(kind):
    from PIL import Image, ImageDraw, ImageFilter
    name = "cargo_%s.png" % kind
    if _have(name):
        return REL + name
    rnd = random.Random(306 if kind == "ore" else 44)
    cw, ch = 1300, 620
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if kind == "crates":
        for row, (y, n) in enumerate(((ch - 200, 6), (ch - 390, 5), (ch - 570, 3))):
            for i in range(n):
                x = 60 + i * 200 + row * 100 + rnd.randint(-10, 10)
                c = rnd.randint(-12, 12)
                d.rectangle([x, y, x + 190, y + 190], fill=(112 + c, 82 + c, 50 + c, 255), outline=(40, 28, 18, 255), width=6)
                for k in range(1, 4):
                    d.line([(x, y + k * 47), (x + 190, y + k * 47)], fill=(70, 50, 30, 255), width=3)
                d.line([(x, y), (x + 190, y + 190)], fill=(60, 42, 26, 255), width=8)
    else:
        top = lambda x: ch - 40 - 470 * math.exp(-((x - cw / 2) / (cw * 0.3)) ** 2) - 20 * math.sin(x / 37)  # noqa: E731
        d.polygon([(0, ch)] + [(x, top(x)) for x in range(0, cw + 1, 10)] + [(cw, ch)], fill=(30, 28, 32, 255))
        for _ in range(1500):  # lumps: dark grey-violet with a metallic edge (manganese / coal)
            x = rnd.uniform(0, cw)
            y = rnd.uniform(top(x), ch)
            r = rnd.uniform(6, 22)
            g = rnd.randint(22, 58)
            d.ellipse([x - r, y - r * 0.8, x + r, y + r * 0.8], fill=(g, g - 4, g + 6, 255))
            if rnd.random() < 0.35:
                d.arc([x - r, y - r * 0.8, x + r, y + r * 0.8], 200, 300, fill=(g + 60, g + 56, g + 70, 255), width=2)
        mask = Image.new("L", im.size, 0)
        ImageDraw.Draw(mask).polygon([(0, ch)] + [(x, top(x)) for x in range(0, cw + 1, 10)] + [(cw, ch)], fill=255)
        im.putalpha(Image.composite(im.getchannel("A"), Image.new("L", im.size, 0), mask.filter(ImageFilter.GaussianBlur(2))))
    return _save(im, name)


def hanging_lamp():
    from PIL import Image, ImageDraw
    name = "hanging_lamp.png"
    if not _have(name):
        w, h = 120, 520
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.line([(60, 0), (60, 400)], fill=(20, 20, 22, 255), width=4)
        d.ellipse([20, 395, 100, 505], fill=(255, 214, 140, 255))
        for x in (30, 60, 90):
            d.line([(x, 395), (x, 505)], fill=(28, 26, 24, 255), width=5)
        d.rectangle([28, 385, 92, 402], fill=(28, 26, 24, 255))
        d.rectangle([28, 500, 92, 512], fill=(28, 26, 24, 255))
        _save(im, name)
    return REL + name


def steamer():
    from PIL import Image, ImageDraw
    name = "steamer_silhouette.png"
    if not _have(name):
        ss = 3
        w, h = 900, 330
        im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        S = lambda pts: [(x * ss, y * ss) for x, y in pts]  # noqa: E731
        ink = (10, 13, 18, 255)
        d.polygon(S([(10, 205), (60, 222), (860, 222), (895, 200), (860, 318), (70, 318)]), fill=ink)   # hull, raised bow and stern
        d.polygon(S([(80, 165), (200, 165), (200, 222), (80, 222)]), fill=ink)                 # bridge house
        d.polygon(S([(95, 128), (185, 128), (185, 165), (95, 165)]), fill=ink)                 # wheelhouse
        d.polygon(S([(690, 168), (820, 168), (820, 222), (690, 222)]), fill=ink)               # aft house
        d.polygon(S([(728, 88), (770, 88), (776, 168), (722, 168)]), fill=ink)                 # funnel
        for x in (290, 410, 530):                                                              # three pairs of heavy kingposts
            d.rectangle(S([(x, 120), (x + 14, 222)]), fill=ink)
            d.line(S([(x + 7, 212), (x + 78, 150)]), fill=ink, width=6 * ss)                  # derrick boom, angled (no crossbar)
        for x, top in ((230, 30), (640, 50)):                                                  # masts
            d.rectangle(S([(x, top), (x + 9, 222)]), fill=ink)
        d.line(S([(234, 34), (644, 54)]), fill=ink, width=2 * ss)                               # aerial between the masts
        d.line(S([(60, 222), (860, 222)]), fill=(72, 86, 106, 255), width=2 * ss)              # moon rim on the deck line
        im = im.resize((w, h), Image.LANCZOS)
        _save(im, name)
    return REL + name


def submarine():
    """Side silhouette of a WW1-era submarine at the waterline (low hull, conning tower, deck gun)."""
    from PIL import Image, ImageDraw
    name = "submarine_silhouette.png"
    if not _have(name):
        ss, w, h = 3, 900, 220
        im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        S = lambda pts: [(x * ss, y * ss) for x, y in pts]  # noqa: E731
        ink = (8, 11, 15, 255)
        d.polygon(S([(10, 190), (80, 168), (820, 168), (890, 182), (860, 205), (60, 205)]), fill=ink)    # hull
        d.polygon(S([(380, 168), (395, 110), (500, 110), (520, 168)]), fill=ink)                        # conning tower
        d.rectangle(S([(430, 40), (436, 110)]), fill=ink)                                              # periscope
        d.rectangle(S([(436, 40), (452, 48)]), fill=ink)
        d.rectangle(S([(470, 60), (474, 110)]), fill=ink)
        d.polygon(S([(250, 168), (258, 150), (290, 150), (296, 168)]), fill=ink)                        # deck gun
        d.line(S([(270, 154), (330, 140)]), fill=ink, width=5 * ss)
        d.line(S([(120, 168), (380, 120), (500, 112), (800, 168)]), fill=ink, width=2 * ss)              # net cutter wire
        d.line(S([(80, 168), (820, 168)]), fill=(64, 78, 98, 255), width=2 * ss)                          # moon rim
        im = im.resize((w, h), Image.LANCZOS)
        _save(im, name)
    return REL + name


def stamp(text, color=(214, 64, 44)):
    """Rubber stamp with a double frame (like the MITOS / FIKSI stamp), for any short text."""
    import hashlib
    from PIL import Image, ImageDraw, ImageFont
    name = "stamp_%s.png" % hashlib.sha1(text.encode()).hexdigest()[:8]
    if not _have(name):
        f = ImageFont.truetype(os.path.join(ASSETS, "fonts", "Montserrat-VF.ttf"), 120)
        try:
            f.set_variation_by_axes([850])
        except Exception:
            pass
        tw = int(f.getlength(text))
        w, h = tw + 140, 230
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        c = color + (235,)
        d.rounded_rectangle([8, 8, w - 8, h - 8], radius=18, outline=c, width=12)
        d.rounded_rectangle([30, 30, w - 30, h - 30], radius=10, outline=c, width=5)
        d.text((w / 2, h / 2 + 4), text, font=f, fill=c, anchor="mm")
        rnd = random.Random(text)
        px = im.load()
        for _ in range(w * h // 9):   # worn ink
            x, y = rnd.randrange(w), rnd.randrange(h)
            r, g, b, a = px[x, y]
            if a:
                px[x, y] = (r, g, b, int(a * rnd.uniform(0.0, 0.6)))
        _save(im, name)
    return REL + name


def creepy_eye():
    """A watching eye for a myth (drawn as legend, not as fact): 'eye' (sclera + lids) and 'iris' (moves on its own)."""
    from PIL import Image, ImageDraw, ImageFilter
    out = {"eye": REL + "myth_eye.png", "iris": REL + "myth_eye_iris.png", "glow": REL + "myth_eye_glow.png"}
    if not _have("myth_eye.png"):
        w, h, ss = 600, 300, 3
        im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        top = [(x, h / 2 - 118 * math.sin(math.pi * x / w) ** 0.9) for x in range(0, w + 1, 6)]
        bot = [(x, h / 2 + 100 * math.sin(math.pi * x / w) ** 0.9) for x in range(w, -1, -6)]
        S = lambda pts: [(x * ss, y * ss) for x, y in pts]  # noqa: E731
        d.polygon(S(top + bot), fill=(214, 206, 176, 255))
        rnd = random.Random(1945)
        for _ in range(14):   # veins
            x0 = rnd.choice([rnd.uniform(40, 170), rnd.uniform(430, 560)])
            y0 = h / 2 + rnd.uniform(-40, 40)
            pts = [(x0, y0)]
            for _ in range(5):
                x0 += (12 if x0 < w / 2 else -12) + rnd.uniform(-6, 6)
                y0 += rnd.uniform(-10, 10)
                pts.append((x0, y0))
            d.line(S(pts), fill=(150, 40, 34, 200), width=2 * ss)
        shade = Image.new("L", im.size, 0)
        ImageDraw.Draw(shade).polygon(S(top + bot), fill=255)
        inner = shade.filter(ImageFilter.GaussianBlur(28 * ss))
        dark = Image.new("RGBA", im.size, (40, 20, 18, 255))
        dark.putalpha(Image.composite(Image.eval(inner, lambda v: int((255 - v) * 0.85)), Image.new("L", im.size, 0), shade))
        im = Image.alpha_composite(im, dark)
        d = ImageDraw.Draw(im)
        d.line(S(top), fill=(12, 8, 8, 255), width=9 * ss)
        d.line(S(bot), fill=(12, 8, 8, 255), width=6 * ss)
        im.resize((w, h), Image.LANCZOS).save(_path("myth_eye.png"))
        # iris + slit pupil
        ir = Image.new("RGBA", (220 * ss, 220 * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(ir)
        c = 110 * ss
        for r, col in ((92, (120, 18, 14)), (80, (196, 58, 30)), (56, (236, 150, 52)), (30, (250, 206, 96))):
            d.ellipse([c - r * ss, c - r * ss, c + r * ss, c + r * ss], fill=col + (255,))
        d.ellipse([c - 16 * ss, c - 74 * ss, c + 16 * ss, c + 74 * ss], fill=(6, 4, 4, 255))
        d.ellipse([c + 26 * ss, c - 52 * ss, c + 44 * ss, c - 34 * ss], fill=(255, 245, 220, 220))
        # the iris is cut by the lids: mask with the eye shape when it sits in the middle
        ir = ir.resize((220, 220), Image.LANCZOS)
        ir.save(_path("myth_eye_iris.png"))
        g = Image.new("RGBA", (900, 600), (0, 0, 0, 0))
        ImageDraw.Draw(g).ellipse([150, 120, 750, 480], fill=(224, 70, 40, 150))
        g.filter(ImageFilter.GaussianBlur(70)).save(_path("myth_eye_glow.png"))
    return out


def smoke_plume():
    """A tall, soft column of grey smoke (dense at the bottom, thinning upward), for a fire / blast on a picture."""
    from PIL import Image, ImageDraw, ImageFilter
    name = "smoke_plume.png"
    if not _have(name):
        w, h = 520, 1000
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        rnd = random.Random(1921)
        for k in range(70):
            u = k / 70
            y = h - 60 - u * (h - 160)
            x = w / 2 + math.sin(u * 5.0) * 40 * u + rnd.uniform(-30, 30) * (0.4 + u)
            r = 50 + 120 * u + rnd.uniform(-15, 15)
            g = int(150 + 60 * u + rnd.uniform(-14, 14))   # light grey: reads over a dark hull and a grey sky
            a = int(220 * (1 - 0.75 * u))
            d.ellipse([x - r, y - r * 0.8, x + r, y + r * 0.8], fill=(g, g, g, a))
        im = im.filter(ImageFilter.GaussianBlur(18))
        _save(im, name)
    return REL + name
