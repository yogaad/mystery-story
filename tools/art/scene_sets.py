"""Draw two reusable sets for character scenes (replaces the placeholder art of two kits):

  ship_deck          kit ship_deck_empty   (BACKGROUND_SHIP_DECK_EMPTY_003)
                     sky, far sea, wave strip, far bulwark + deck, mast, empty lifeboat cradle,
                     discovery-team boat, foreground coil, hanging rope, rail occluder
  lighthouse_room    kit lighthouse_stairs (BACKGROUND_LIGHTHOUSE_STAIRS_016)
                     whitewashed room, open door + sea light, peg rail with two empty pegs,
                     one oilskin, door light

Flat 2D documentary style, muted palette. Run: python3 tools/art/scene_sets.py
"""
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "assets", "scenes")
W, H = 1080, 1920
SS = 2
INK = (26, 22, 20, 255)


def rgb(h, a=255):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (a,)


def mix(a, b, u):
    return tuple(int(round(a[i] + (b[i] - a[i]) * u)) for i in range(len(a)))


class C:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def P(self, pts):
        return [(x * SS, y * SS) for x, y in pts]

    def _target(self, color):
        """Translucent colors are composited (ImageDraw would punch see-through holes)."""
        if color is not None and len(color) == 4 and color[3] < 255:
            lay = Image.new("RGBA", self.img.size, (0, 0, 0, 0))
            return lay, ImageDraw.Draw(lay)
        return None, self.d

    def _flush(self, lay):
        if lay is not None:
            self.img = Image.alpha_composite(self.img, lay)
            self.d = ImageDraw.Draw(self.img)

    def poly(self, pts, fill, outline=None, lw=3):
        lay, d = self._target(fill)
        d.polygon(self.P(pts), fill=fill)
        self._flush(lay)
        if outline:
            q = self.P(pts)
            self.d.line(q + [q[0]], fill=outline, width=lw * SS, joint="curve")

    def rect(self, x0, y0, x1, y1, fill, outline=None, lw=3):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], fill, outline, lw)

    def line(self, pts, fill=INK, lw=3):
        lay, d = self._target(fill)
        d.line(self.P(pts), fill=fill, width=max(1, int(lw * SS)), joint="curve")
        self._flush(lay)

    def ellipse(self, cx, cy, rx, ry, fill, outline=None, lw=3):
        self.d.ellipse([(cx - rx) * SS, (cy - ry) * SS, (cx + rx) * SS, (cy + ry) * SS], fill=fill,
                       outline=outline, width=lw * SS if outline else 0)

    def out(self):
        return self.img.resize((self.w, self.h), Image.LANCZOS)


def save(img, *path):
    p = os.path.join(OUT, *path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    img.save(p, optimize=True)
    return img


def vgrad(w, h, top, bottom):
    im = Image.new("RGBA", (w, h))
    px = im.load()
    for y in range(h):
        c = mix(top, bottom, y / max(1, h - 1))
        for x in range(w):
            px[x, y] = c
    return im


def soft_blobs(im, rnd, n, color, ry=(20, 60), rx=(120, 380), y0=0, y1=None, blur=28):
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    y1 = y1 or im.height
    for _ in range(n):
        cx, cy = rnd.uniform(-100, im.width + 100), rnd.uniform(y0, y1)
        a, b = rnd.uniform(*rx), rnd.uniform(*ry)
        d.ellipse([cx - a, cy - b, cx + a, cy + b], fill=color)
    lay = lay.filter(ImageFilter.GaussianBlur(blur))
    return Image.alpha_composite(im, lay)


# ================================================================== SHIP DECK
SW = int(W * 1.2)  # sets are 1.2 frame widths wide so a camera move never shows an edge
HORIZON = 0.40
CAP = 0.535       # top of the far rail cap (relative y)
DECK_FAR = 0.615  # deck meets the far bulwark
GROUND = 0.705    # where characters stand


def ship_sky():
    h = int(H * 0.44)
    im = vgrad(SW, h, rgb("#6c777d"), rgb("#b8c0bf"))
    rnd = random.Random(7)
    im = soft_blobs(im, rnd, 26, (214, 219, 216, 70), ry=(18, 50), y0=40, y1=h - 60, blur=26)
    im = soft_blobs(im, rnd, 18, (88, 98, 104, 60), ry=(16, 40), y0=0, y1=h * 0.6, blur=30)
    return save(im, "ship_deck", "sky.png")


def ship_sea():
    h = int(H * 0.24)
    im = vgrad(SW, h, rgb("#9aa6a6"), rgb("#556469"))
    rnd = random.Random(11)
    d = ImageDraw.Draw(im)
    for i in range(260):
        y = (rnd.random() ** 1.6) * h
        ln = 8 + y * 0.35 * rnd.random()
        x = rnd.uniform(0, SW)
        d.line([(x, y), (x + ln, y + rnd.uniform(-0.6, 0.6))], fill=(210, 216, 212, int(50 + 70 * y / h)), width=1 + int(y / 120))
    return save(im, "ship_deck", "sea.png")


def ship_waves():
    """Tileable wave strip (drifts sideways)."""
    w, h = 1080, 120
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rnd = random.Random(5)
    for i in range(70):
        y = rnd.uniform(10, h - 10)
        x = rnd.uniform(0, w)
        ln = rnd.uniform(20, 70) * (0.5 + y / h)
        for dx in (0, -w, w):
            d.line([(x + dx, y), (x + dx + ln * 0.5, y - 3), (x + dx + ln, y)], fill=(225, 230, 226, 120), width=2)
    return save(im.filter(ImageFilter.GaussianBlur(0.6)), "ship_deck", "waves.png")


def ship_boat():
    """The discovery team's rowing boat: white hull, red sheer strake, one rower, oars out."""
    w, h = 300, 130
    c = C(w, h)
    c.poly([(36, 56), (150, 84), (258, 62)], (0, 0, 0, 0))
    for side in (-1, 1):
        c.line([(150 + side * 30, 66), (150 + side * 120, 112)], fill=rgb("#4b3a2c"), lw=4)  # oars
    c.poly([(18, 52), (282, 50), (262, 84), (232, 100), (66, 100), (36, 84)], rgb("#e3ddcf"), INK, 3)
    c.poly([(18, 52), (282, 50), (278, 60), (22, 62)], rgb("#9a3a2c"))
    c.line([(40, 86), (260, 84)], fill=rgb("#b7b0a2"), lw=2)
    # rower (seated, back to the bow)
    c.poly([(132, 54), (166, 54), (170, 22), (130, 22)], rgb("#3d3a3a"), INK, 2)
    c.ellipse(150, 13, 11, 12, rgb("#c99a7a"), INK, 2)
    c.poly([(137, 7), (164, 7), (162, 0), (139, 0)], rgb("#22252e"))
    c.line([(134, 34), (112, 50)], fill=rgb("#3d3a3a"), lw=7)
    c.line([(166, 34), (190, 50)], fill=rgb("#3d3a3a"), lw=7)
    im = c.out()
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([10, 92, 290, 118], fill=(40, 52, 56, 90))
    return save(Image.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)), im), "objects", "discovery_boat.png")


def ship_deck():
    """Far bulwark (rail cap at CAP) and the deck down to the bottom of the frame."""
    top = 0.52
    h = int(H * (1 - top))
    c = C(SW, h)
    Y = lambda ry: (ry - top) * H
    cap0, cap1 = Y(CAP), Y(CAP) + 20
    far = Y(DECK_FAR)
    # bulwark planks
    c.rect(0, cap1, SW, far, rgb("#5e4a39"))
    for i in range(4):
        y = cap1 + (far - cap1) * (i + 1) / 4
        c.line([(0, y), (SW, y)], fill=rgb("#4a3a2d"), lw=2)
    for x in range(30, SW, 132):
        c.rect(x, cap1, x + 22, far, rgb("#4d3c2e"), INK, 2)
    # rail cap
    c.rect(-10, cap0, SW + 10, cap1, rgb("#8c7155"), INK, 3)
    c.line([(0, cap0 + 4), (SW, cap0 + 4)], fill=rgb("#a88d6e"), lw=3)
    # waterway
    c.rect(0, far - 6, SW, far + 10, rgb("#3f3226"))
    # deck planks converging to a far vanishing point
    vx, vy = SW * 0.5, -1500.0
    c.rect(0, far + 10, SW, h, rgb("#6b5847"))
    rnd = random.Random(3)
    yy = far + 10
    k = 0
    while yy < h:
        step = 10 + (yy - far) * 0.06
        shade = rgb("#6f5c4a") if k % 2 else rgb("#66523f")
        c.rect(0, yy, SW, yy + step, shade)
        c.line([(0, yy), (SW, yy)], fill=rgb("#4c3d30"), lw=1 + int((yy - far) / 260))
        yy += step
        k += 1
    for i in range(-30, 31):
        x_far = vx + i * 46
        t = (far + 10 - vy) / (h - vy)
        x0 = vx + (x_far - vx) * 1.0
        xb = vx + (x_far - vx) / t
        if i % 3 == 0:
            c.line([(x0, far + 10), (xb, h)], fill=(70, 56, 44, 120), lw=1)
    im = c.out()
    # wet sheen: soft pale bands on the deck
    sheen = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ds = ImageDraw.Draw(sheen)
    for cx, cy, rx, ry in ((SW * 0.42, far + 120, 380, 40), (SW * 0.6, far + 330, 460, 55), (SW * 0.35, far + 560, 420, 60)):
        ds.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(200, 205, 200, 46))
    im = Image.alpha_composite(im, sheen.filter(ImageFilter.GaussianBlur(30)))
    # darker towards the bottom (closer, shaded)
    shade = vgrad(SW, h, (0, 0, 0, 0), (12, 10, 8, 110))
    im = Image.alpha_composite(im, shade)
    save(im, "ship_deck", "deck.png")
    # occluder: same pixels as the left half of the bulwark + deck, drawn in front of a climbing rig
    oc = im.crop((0, int(Y(CAP) - 2), int(SW * 0.56), int(Y(0.79))))
    save(oc, "ship_deck", "rail_occluder.png")
    return im, {"top": top, "occ_y0": (int(Y(CAP) - 2)) / H + top, "occ_w": int(SW * 0.56), "occ_h": oc.height}


def ship_mast():
    w, h = 220, int(H * 0.66)
    c = C(w, h)
    c.rect(78, 0, 132, h - 30, rgb("#7a5f45"), INK, 3)
    c.rect(86, 0, 98, h - 30, rgb("#937658"))
    for y in (int(h * 0.38), int(h * 0.62)):
        c.rect(70, y, 140, y + 26, rgb("#5a4532"), INK, 2)
    c.rect(58, h - 40, 152, h, rgb("#5a4532"), INK, 3)  # mast step / partners
    return save(c.out(), "ship_deck", "mast.png")


def ship_shrouds():
    w, h = SW, int(H * 0.56)
    c = C(w, h)
    top = (SW * 0.95, 0)
    for x in (SW * 0.68, SW * 0.74, SW * 0.80):
        c.line([top, (x, h - 8)], fill=(48, 40, 34, 230), lw=3)
    for y in range(int(h * 0.55), h - 20, 46):
        u = y / h
        c.line([(top[0] + (SW * 0.68 - top[0]) * u, y), (top[0] + (SW * 0.80 - top[0]) * u, y)], fill=(60, 50, 42, 200), lw=2)
    return save(c.out(), "ship_deck", "shrouds.png")


def ship_cradle():
    """Empty lifeboat cradle: two hull-shaped chocks, cut lashings, a clean boat-shaped patch where it sat."""
    w, h = 400, 190
    c = C(w, h)
    # clean patch: planks under the boat stayed paler and dry
    c.poly([(40, 168), (90, 152), (310, 150), (372, 164), (318, 182), (88, 184)], rgb("#8a7560", 255))
    c.line([(40, 168), (90, 152), (310, 150), (372, 164), (318, 182), (88, 184), (40, 168)], fill=rgb("#5d4a39"), lw=2)
    for y in (160, 168, 176):
        c.line([(70, y), (340, y - 2)], fill=rgb("#7a6551"), lw=1)
    for cx in (110, 300):
        # chock: block with a curved saddle cut for the hull
        c.poly([(cx - 46, 176), (cx - 46, 96), (cx - 36, 92), (cx - 24, 118), (cx, 128), (cx + 24, 118), (cx + 36, 92),
                (cx + 46, 96), (cx + 46, 176)], rgb("#7b5f45"), INK, 3)
        c.poly([(cx - 36, 92), (cx - 24, 118), (cx, 128), (cx + 24, 118), (cx + 36, 92), (cx + 30, 100), (cx, 118), (cx - 30, 100)],
               rgb("#9b7d5d"))
        c.rect(cx - 52, 170, cx + 52, 184, rgb("#4f3e30"), INK, 2)
        c.rect(cx - 6, 140, cx + 6, 152, rgb("#55585a"), INK, 1)  # iron bolt plate
        # cut lashing: hangs from the chock and ends frayed on the deck
        c.line([(cx + 40, 98), (cx + 50, 128), (cx + 46, 160), (cx + 58, 178)], fill=rgb("#a58f6c"), lw=5)
        for k in (-4, 0, 4):
            c.line([(cx + 58, 178), (cx + 64 + k, 186)], fill=rgb("#a58f6c"), lw=2)
    c.line([(150, 112), (176, 106), (194, 112)], fill=rgb("#a58f6c"), lw=4)  # loose gripe end draped between
    im = c.out()
    return save(im, "objects", "lifeboat_cradle_empty.png")


def ship_fore():
    """Foreground: rope coil (left) and bitts (right) at the very bottom; never above y 0.86."""
    w, h = SW, 300
    c = C(w, h)
    cx, cy = 150, 200
    for r in range(130, 30, -14):
        c.ellipse(cx, cy, r, r * 0.42, rgb("#9c8463"), rgb("#5f4c36"), 2)
    c.ellipse(cx, cy, 30, 12, rgb("#3a2f24"))
    bx = SW - 170
    c.rect(bx - 60, 80, bx - 10, 300, rgb("#4f3d2e"), INK, 3)
    c.rect(bx + 30, 80, bx + 80, 300, rgb("#4f3d2e"), INK, 3)
    c.rect(bx - 75, 70, bx + 95, 96, rgb("#5d4a38"), INK, 3)
    im = c.out().filter(ImageFilter.GaussianBlur(1.2))
    dark = vgrad(w, h, (0, 0, 0, 0), (0, 0, 0, 0))
    return save(im, "ship_deck", "fore_props.png")


def ship_rope():
    w, h = 140, 760
    c = C(w, h)
    c.line([(70, 0), (66, 260), (78, 520), (70, 740)], fill=rgb("#8b744f"), lw=12)
    c.line([(73, 0), (69, 260), (81, 520), (73, 740)], fill=rgb("#a68d63"), lw=4)
    return save(c.out(), "ship_deck", "rope_hanging.png")


# ================================================================== LIGHTHOUSE ROOM
FLOOR = 0.655


def lh_room():
    w, h = SW, H
    c = C(w, h)
    fy = FLOOR * H
    c.rect(0, 0, w, fy, rgb("#c9c6bd"))
    # stone courses on the whitewashed wall
    rnd = random.Random(21)
    y = 0
    row = 0
    while y < fy:
        hh = rnd.randint(70, 96)
        c.line([(0, y), (w, y)], fill=(150, 146, 136, 200), lw=2)
        x = -rnd.randint(0, 120)
        while x < w:
            ww = rnd.randint(120, 220)
            c.line([(x, y), (x, y + hh)], fill=(156, 152, 142, 170), lw=2)
            if rnd.random() < 0.35:
                c.rect(x + 6, y + 6, x + ww - 6, y + hh - 6, (190, 187, 178, 120))
            x += ww
        y += hh
        row += 1
    # skirting + floor flags in perspective
    c.rect(0, fy - 26, w, fy, rgb("#8d887d"))
    c.rect(0, fy, w, h, rgb("#77736b"))
    yy = fy
    k = 0
    while yy < h:
        step = 26 + (yy - fy) * 0.12
        c.rect(0, yy, w, yy + step, rgb("#7b776f") if k % 2 else rgb("#726e66"))
        c.line([(0, yy), (w, yy)], fill=rgb("#57534c"), lw=2)
        yy += step
        k += 1
    vx, vy = w * 0.52, -1800
    for i in range(-14, 15):
        xf = vx + i * 120
        t = (fy - vy) / (h - vy)
        c.line([(xf, fy), (vx + (xf - vx) / t, h)], fill=(87, 83, 76, 160), lw=2)
    # open door on the right: daylight, grey sea and sky
    dx0, dx1, dy0 = w * 0.74, w * 0.92, H * 0.29
    c.rect(dx0 - 26, dy0 - 26, dx1 + 26, fy, rgb("#5a4f43"), INK, 3)
    c.rect(dx0, dy0, dx1, fy, rgb("#c3cdcf"))
    c.rect(dx0, H * 0.47, dx1, fy, rgb("#7f8f93"))
    c.rect(dx0, H * 0.545, dx1, fy, rgb("#5d5a52"))  # landing stones outside
    c.poly([(dx1, dy0), (dx1 + 70, dy0 + 40), (dx1 + 70, fy + 30), (dx1, fy)], rgb("#6d5c4a"), INK, 3)  # door leaf open inward
    # high window with the sea
    c.rect(w * 0.47, H * 0.12, w * 0.58, H * 0.26, rgb("#6a6359"), INK, 3)
    c.rect(w * 0.48, H * 0.13, w * 0.57, H * 0.25, rgb("#aebabc"))
    c.rect(w * 0.48, H * 0.2, w * 0.57, H * 0.25, rgb("#6f8084"))
    c.line([(w * 0.525, H * 0.13), (w * 0.525, H * 0.25)], fill=rgb("#6a6359"), lw=5)
    # spiral stair foot on the far left
    for i in range(7):
        y0 = fy - i * 58
        c.poly([(0, y0), (150 - i * 14, y0 - 6), (150 - i * 14, y0 - 58), (0, y0 - 52)], rgb("#a39e92"), INK, 2)
    c.rect(150, fy - 420, 168, fy, rgb("#3b3630"))
    im = c.out()
    # cold light from the door spreading on the floor
    lt = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(lt).polygon([(dx0, fy), (dx1, fy), (w * 0.86, h), (w * 0.38, h)], fill=(220, 228, 228, 70))
    im = Image.alpha_composite(im, lt.filter(ImageFilter.GaussianBlur(24)))
    im = Image.alpha_composite(im, vgrad(w, h, (0, 0, 0, 0), (10, 10, 12, 90)))
    return save(im, "lighthouse_room", "room.png")


def lh_pegs():
    """Peg rail with three long pegs; the oilskin is a separate layer on the first peg."""
    w, h = 460, 120
    c = C(w, h)
    c.rect(0, 26, w, 58, rgb("#5e4936"), INK, 3)
    c.line([(4, 32), (w - 4, 32)], fill=rgb("#7d6550"), lw=3)
    for x in (80, 230, 380):
        c.poly([(x - 12, 40), (x + 12, 40), (x + 18, 104), (x + 2, 114), (x - 8, 106)], rgb("#8a6c4f"), INK, 3)
        c.ellipse(x + 8, 108, 9, 8, rgb("#9c7b5a"), INK, 2)
    return save(c.out(), "objects", "peg_rail.png")


def lh_oilskin():
    w, h = 190, 470
    c = C(w, h)
    col, dk, hi = rgb("#c9a83c"), rgb("#9e8228"), rgb("#e0c768")
    c.poly([(80, 10), (110, 10), (150, 60), (176, 440), (14, 450), (36, 60)], col, INK, 3)
    c.poly([(36, 60), (70, 40), (64, 448), (14, 450)], dk)
    c.poly([(120, 50), (150, 60), (170, 430), (140, 436)], hi)
    c.line([(95, 30), (96, 440)], fill=dk, lw=3)
    c.ellipse(95, 12, 12, 10, rgb("#4e3e2f"), INK, 2)
    return save(c.out(), "objects", "oilskin_one.png")


def lh_door_light():
    w, h = 900, 900
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse([60, 60, w - 60, h - 60], fill=(235, 240, 238, 150))
    return save(im.filter(ImageFilter.GaussianBlur(120)), "lighthouse_room", "door_light.png")


def main():
    ship_sky(); ship_sea(); ship_waves(); ship_boat(); _, occ = ship_deck(); ship_mast(); ship_shrouds()
    ship_cradle(); ship_fore(); ship_rope()
    lh_room(); lh_pegs(); lh_oilskin(); lh_door_light()
    print("occluder", occ)


if __name__ == "__main__":
    main()
