"""Draw the body parts of the reusable side-view character rig (data/rigs/sailor.json).

One rig, several skins: mate (Dei Gratia mate), companion (second boarder), keeper
(relief lighthouse keeper). Cartoon 2D style: bold ink outline, flat colour with one
cel-shadow on the back side and a warm rim light on the front (key light from the front),
a slightly large head so the face reads on a phone.

Parts are drawn in rig units (fraction of frame width) around the joint they hang from,
so the pivot and width written back into the rig JSON always match the image.
Drawing swaps (no ghosting): head_side / head_side_alert / head_front / head_back(_alert)
on channels head_turn + alert, chest / chest_front on channel torso_turn.
Run: python3 tools/art/sailor_rig.py
"""
import json
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RIG = os.path.join(ROOT, "data", "rigs", "sailor.json")
OUT = os.path.join(ROOT, "assets", "rigs", "sailor")
PPW = 2700  # px per frame width in the part images (sharp up to scale ~2.5 at 1080 wide)
SS = 2      # supersampling

SKINS = {
    "mate": dict(coat="#25304f", coat_d="#171d33", coat_l="#4a5d8c", trousers="#5a3a28", trousers_d="#3f281b",
                 trousers_l="#7b533a", boot="#1d1715", boot_l="#4a3d36", skin="#e4a882", skin_d="#bf8060",
                 skin_l="#f6c9a6", hair="#3a2417", cap="#191c2c", cap_l="#3a4060", scarf="#c8322a", scarf_d="#8e1f1a",
                 shirt="#efe3c8", button="#d9ae4e", beard=None, stubble="#c99278", sideburns=True, coat_len=0.13,
                 cuff="#171d33", eye="#2b1a12", brows="#2d1b11"),
    "companion": dict(coat="#7a4f2f", coat_d="#57361f", coat_l="#a5713f", trousers="#3b3a40", trousers_d="#28272c",
                      trousers_l="#55545b", boot="#241b15", boot_l="#4d3e33", skin="#d99c76", skin_d="#b37555",
                      skin_l="#efbe9c", hair="#4a2e1c", cap="#1f2333", cap_l="#3e4462", scarf=None, scarf_d=None,
                      shirt="#d9ccae", button="#b59a62", beard="#4e301d", stubble=None, sideburns=False, coat_len=0.075,
                      cuff="#d9ccae", eye="#24160f", brows="#3a2414"),
    "keeper": dict(coat="#bdb5a3", coat_d="#958d7c", coat_l="#ddd6c6", trousers="#2c303a", trousers_d="#1f222a",
                   trousers_l="#454b59", boot="#1c1a19", boot_l="#45403b", skin="#dba98b", skin_d="#b5846a",
                   skin_l="#f0c8ad", hair="#8f8a84", cap="#1f2430", cap_l="#3d4558", scarf=None, scarf_d=None,
                   shirt="#bdb5a3", button="#c8a24a", beard="#a39d95", stubble=None, sideburns=False, coat_len=0.03,
                   cuff="#958d7c", knit=True, eye="#22180f", brows="#77726b"),
    # figuran (extras): same rig, quieter colours so they stay behind the lead in the read of a frame
    "crew": dict(coat="#55625a", coat_d="#3c463f", coat_l="#77857b", trousers="#4a4640", trousers_d="#34312c",
                 trousers_l="#615c54", boot="#211a16", boot_l="#4a3f37", skin="#cf9874", skin_d="#ab7556",
                 skin_l="#e6b897", hair="#2e2219", cap="#6b3b33", cap_l="#8d5249", scarf=None, scarf_d=None,
                 shirt="#c9bfa8", button="#9b8a64", beard=None, stubble="#b7876b", sideburns=False, coat_len=0.03,
                 cuff="#3c463f", knit=True, eye="#22160f", brows="#2a1b12"),
    "keeper_aide": dict(coat="#3a4048", coat_d="#272b31", coat_l="#58606b", trousers="#2f2c2a", trousers_d="#211f1d",
                        trousers_l="#47433f", boot="#1a1716", boot_l="#403a36", skin="#d6a284", skin_d="#b17c62",
                        skin_l="#ebc1a5", hair="#5b4a3c", cap="#24272d", cap_l="#434852", scarf=None, scarf_d=None,
                        shirt="#c5bba6", button="#8d8571", beard=None, stubble="#b88a72", sideburns=True, coat_len=0.1,
                        cuff="#272b31", eye="#22180f", brows="#4a3a2e"),
}
INK = "#1b1410"
LW = 0.0032   # outline width in rig units
RIM = 0.0024  # rim light width
HEAD = 1.16   # cartoon head size (drawing scale around the neck joint)


class Canvas:
    """Draw in rig units with the joint at (0, 0); bbox fixes the image extent; sc scales the drawing."""

    def __init__(self, bbox, sc=1.0):
        self.x0, self.y0, self.x1, self.y1 = bbox
        self.k = PPW * SS
        self.sc = sc
        self.img = Image.new("RGBA", (int(round((self.x1 - self.x0) * self.k)), int(round((self.y1 - self.y0) * self.k))), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def P(self, pts):
        return [((x * self.sc - self.x0) * self.k, (y * self.sc - self.y0) * self.k) for x, y in pts]

    def w(self, lw):
        return max(1, int(round(lw * self.k)))

    def poly(self, pts, fill, outline=INK, lw=LW):
        self.d.polygon(self.P(pts), fill=fill)
        if outline:
            q = self.P(pts)
            self.d.line(q + [q[0]], fill=outline, width=self.w(lw), joint="curve")
            r = self.w(lw) / 2
            for x, y in q:
                self.d.ellipse([x - r, y - r, x + r, y + r], fill=outline)

    def ellipse(self, cx, cy, rx, ry, fill, outline=INK, lw=LW):
        box = self.P([(cx - rx, cy - ry), (cx + rx, cy + ry)])
        self.d.ellipse([box[0], box[1]], fill=fill, outline=outline, width=self.w(lw) if outline else 0)

    def line(self, pts, fill=INK, lw=LW):
        q = self.P(pts)
        self.d.line(q, fill=fill, width=self.w(lw), joint="curve")
        r = self.w(lw) / 2
        for x, y in (q[0], q[-1]):
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=fill)

    def save(self, path):
        im = self.img.resize((max(1, self.img.width // SS), max(1, self.img.height // SS)), Image.LANCZOS)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        im.save(path, optimize=True)
        return [round(-self.x0 / (self.x1 - self.x0), 4), round(-self.y0 / (self.y1 - self.y0), 4)], round(self.x1 - self.x0, 4)


def capsule(c, L, w0, w1, fill, shade, rim=None, round_end=True):
    """Tapered limb from (0,0) down to (0,L): fill, back-side cel shadow, front rim light, outline."""
    pts = [(-w0 / 2, 0), (w0 / 2, 0), (w1 / 2, L), (-w1 / 2, L)]
    c.ellipse(0, 0, w0 / 2, w0 / 2, fill, outline=None)
    if round_end:
        c.ellipse(0, L, w1 / 2, w1 / 2, fill, outline=None)
    c.poly(pts, fill, outline=None)
    c.poly([(-w0 / 2, 0.0), (-w0 * 0.12, 0.0), (-w1 * 0.16, L), (-w1 / 2, L)], shade, outline=None)
    if rim:
        c.line([(w0 / 2 - RIM * 0.9, w0 * 0.15), (w1 / 2 - RIM * 0.9, L - w1 * 0.1)], fill=rim, lw=RIM)
    c.line([(-w0 / 2, 0), (-w1 / 2, L)])
    c.line([(w0 / 2, 0), (w1 / 2, L)])
    box0 = c.P([(-w0 / 2, -w0 / 2), (w0 / 2, w0 / 2)])
    c.d.arc([box0[0], box0[1]], 180, 360, fill=INK, width=c.w(LW))
    if round_end:
        box1 = c.P([(-w1 / 2, L - w1 / 2), (w1 / 2, L + w1 / 2)])
        c.d.arc([box1[0], box1[1]], 0, 180, fill=INK, width=c.w(LW))


def darker(img, k=0.72):
    r, g, b, a = img.split()
    f = lambda ch: ch.point(lambda v: int(v * k))
    return Image.merge("RGBA", (f(r), f(g), f(b), a))


# ------------------------------------------------------------------ limbs
def upper_arm(s):
    c = Canvas((-0.026, -0.026, 0.026, 0.11))
    capsule(c, 0.084, 0.042, 0.035, s["coat"], s["coat_d"], s["coat_l"])
    if s.get("knit"):
        for y in (0.02, 0.04, 0.06):
            c.line([(-0.016, y), (0.016, y + 0.002)], fill=s["coat_d"], lw=0.0016)
    return c


def forearm(s):
    c = Canvas((-0.023, -0.023, 0.023, 0.1))
    capsule(c, 0.077, 0.036, 0.032, s["coat"], s["coat_d"], s["coat_l"])
    c.poly([(-0.0175, 0.062), (0.0175, 0.062), (0.0185, 0.08), (-0.0185, 0.08)], s["cuff"])
    if not s.get("knit"):
        c.ellipse(0.011, 0.071, 0.0032, 0.0032, s["button"], lw=0.0013)
    return c


def hand(s):
    """Cartoon mitten hand: palm, separate thumb forward, two finger creases, cel shade."""
    c = Canvas((-0.02, -0.008, 0.024, 0.052))
    palm = [(-0.012, 0.0), (0.012, 0.0), (0.0145, 0.016), (0.0135, 0.033), (0.008, 0.042), (-0.003, 0.044),
            (-0.011, 0.038), (-0.0135, 0.022)]
    c.poly(palm, s["skin"])
    c.poly([(-0.012, 0.002), (-0.006, 0.002), (-0.007, 0.036), (-0.011, 0.036), (-0.0132, 0.022)], s["skin_d"], outline=None)
    c.line([(-0.012, 0.0), (-0.0135, 0.022), (-0.011, 0.038), (-0.003, 0.044), (0.008, 0.042), (0.0135, 0.033), (0.0145, 0.016), (0.012, 0.0)])
    thumb = [(0.009, 0.006), (0.019, 0.013), (0.021, 0.021), (0.016, 0.024), (0.009, 0.018)]
    c.poly(thumb, s["skin"])
    c.line([(-0.004, 0.03), (0.009, 0.031)], fill=s["skin_d"], lw=0.0017)
    c.line([(-0.005, 0.036), (0.007, 0.0375)], fill=s["skin_d"], lw=0.0017)
    return c


def thigh(s):
    c = Canvas((-0.03, -0.03, 0.03, 0.145))
    capsule(c, 0.115, 0.054, 0.043, s["trousers"], s["trousers_d"], s["trousers_l"])
    return c


def shin(s):
    c = Canvas((-0.025, -0.025, 0.025, 0.135))
    capsule(c, 0.112, 0.045, 0.037, s["trousers"], s["trousers_d"], s["trousers_l"], round_end=False)
    c.poly([(-0.0195, 0.07), (0.0195, 0.07), (0.0205, 0.112), (-0.0205, 0.112)], s["boot"])
    c.line([(0.016, 0.075), (0.017, 0.114)], fill=s["boot_l"], lw=0.0024)
    c.line([(-0.0195, 0.078), (0.0195, 0.078)], fill=s["boot_l"], lw=0.0016)
    return c


def boot(s):
    """Ankle at (0,0); sole bottom at y = +0.012 (rig ankle_height); chunky toe toward +x, heel block."""
    c = Canvas((-0.028, -0.03, 0.07, 0.018))
    upper = [(-0.02, -0.026), (0.015, -0.026), (0.02, -0.008), (0.042, -0.004), (0.057, 0.0), (0.062, 0.006),
             (0.061, 0.0085), (-0.022, 0.0085), (-0.022, -0.004)]
    c.poly(upper, s["boot"])
    c.poly([(0.02, -0.006), (0.042, -0.002), (0.055, 0.002), (0.05, 0.004), (0.03, 0.001), (0.019, -0.002)], s["boot_l"], outline=None)
    c.poly([(-0.022, 0.0075), (0.062, 0.0075), (0.0615, 0.012), (-0.022, 0.012)], "#0e0b0a")  # sole
    c.poly([(-0.022, 0.0075), (-0.006, 0.0075), (-0.006, 0.012), (-0.022, 0.012)], "#2b2320", outline=None)  # heel
    c.line([(0.013, -0.024), (0.017, -0.006)], fill=s["boot_l"], lw=0.0018)
    return c


# ------------------------------------------------------------------ body
def coat_skirt(s):
    L = s["coat_len"]
    c = Canvas((-0.055, -0.012, 0.055, L + 0.012))
    if s.get("knit"):
        c.poly([(-0.039, 0.0), (0.039, 0.0), (0.041, L), (-0.041, L)], s["coat"])
        c.poly([(-0.039, 0.0), (-0.024, 0.0), (-0.025, L), (-0.041, L)], s["coat_d"], outline=None)
        for x in (-0.03, -0.018, -0.006, 0.006, 0.018, 0.03):
            c.line([(x, 0.004), (x, L - 0.003)], fill=s["coat_d"], lw=0.0015)
        c.line([(-0.039, 0.0), (-0.041, L), (0.041, L), (0.039, 0.0)])
        return c
    body = [(-0.039, 0.0), (0.037, 0.0), (0.05, L), (0.004, L + 0.004), (-0.048, L)]
    c.poly(body, s["coat"])
    c.poly([(-0.038, 0.004), (-0.02, 0.004), (-0.026, L), (-0.047, L - 0.001)], s["coat_d"], outline=None)
    c.line([(0.004, 0.006), (0.004, L + 0.003)], fill=s["coat_d"], lw=0.0022)  # back vent
    c.line([(0.035, 0.006), (0.047, L - 0.004)], fill=s["coat_l"], lw=RIM)
    c.line(body + [body[0]])
    return c


def pelvis(s):
    # axis up: hip joint at (0,0), waist at (0,-0.062)
    c = Canvas((-0.048, -0.076, 0.048, 0.02))
    body = [(-0.038, 0.012), (0.038, 0.012), (0.04, -0.068), (-0.036, -0.068)]
    c.poly(body, s["coat"])
    c.poly([(-0.037, 0.01), (-0.022, 0.01), (-0.022, -0.066), (-0.035, -0.066)], s["coat_d"], outline=None)
    c.line([(0.036, 0.008), (0.038, -0.064)], fill=s["coat_l"], lw=RIM)
    if not s.get("knit"):
        c.poly([(-0.037, -0.03), (0.039, -0.03), (0.039, -0.041), (-0.037, -0.041)], s["coat_d"], outline=None)
        c.ellipse(0.031, -0.012, 0.0042, 0.0042, s["button"], lw=0.0013)
        c.ellipse(0.017, -0.012, 0.0042, 0.0042, s["button"], lw=0.0013)
    else:
        for y in (-0.01, -0.025, -0.04, -0.055):
            c.line([(-0.034, y), (0.036, y)], fill=s["coat_d"], lw=0.0013)
    c.line(body + [body[0]])
    return c


def _scarf_tail(c, s):
    if s.get("scarf"):
        c.poly([(0.016, -0.104), (0.034, -0.1), (0.04, -0.074), (0.031, -0.07), (0.026, -0.088)], s["scarf"])
        c.poly([(0.031, -0.096), (0.039, -0.077), (0.033, -0.075)], s["scarf_d"], outline=None)


def chest(s):
    # axis up: waist at (0,0), neck base at (0,-0.104); front is +x
    c = Canvas((-0.054, -0.124, 0.056, 0.014))
    body = [(-0.036, 0.007), (0.038, 0.007), (0.047, -0.05), (0.043, -0.092), (0.028, -0.11), (-0.026, -0.113),
            (-0.043, -0.096), (-0.045, -0.05)]
    c.poly(body, s["coat"], outline=None)
    c.poly([(-0.043, -0.094), (-0.026, -0.11), (-0.016, -0.108), (-0.027, -0.004), (-0.035, 0.006), (-0.044, -0.05)],
           s["coat_d"], outline=None)
    c.line([(0.044, -0.088), (0.045, -0.05), (0.037, 0.003)], fill=s["coat_l"], lw=RIM)
    if s.get("knit"):
        for y in range(1, 9):
            yy = -0.012 * y
            c.line([(-0.04, yy), (0.042, yy + 0.002)], fill=s["coat_d"], lw=0.0014)
        c.poly([(-0.02, -0.113), (0.026, -0.11), (0.028, -0.099), (-0.02, -0.101)], s["coat_d"])
        c.line(body + [body[0]])
        return c
    c.poly([(0.012, -0.108), (0.031, -0.103), (0.039, -0.07), (0.022, -0.05)], s["coat_l"])  # lapel
    c.poly([(0.018, -0.108), (0.031, -0.106), (0.029, -0.088)], s["shirt"], outline=None)
    for y in (-0.064, -0.042, -0.02):
        c.ellipse(0.036, y, 0.0042, 0.0042, s["button"], lw=0.0013)
    c.line([(0.0, -0.046), (0.0, -0.004)], fill=s["coat_d"], lw=0.0018)
    c.line(body + [body[0]])
    _scarf_tail(c, s)
    return c


def chest_front(s):
    """Upper body turned toward the viewer (3/4): both lapels, buttons in two rows, scarf knot centred."""
    c = Canvas((-0.058, -0.124, 0.058, 0.014))
    body = [(-0.044, 0.007), (0.044, 0.007), (0.05, -0.05), (0.046, -0.094), (0.03, -0.112), (-0.03, -0.112),
            (-0.046, -0.094), (-0.05, -0.05)]
    c.poly(body, s["coat"], outline=None)
    c.poly([(-0.046, -0.094), (-0.03, -0.112), (-0.022, -0.11), (-0.032, -0.004), (-0.044, 0.006), (-0.05, -0.05)],
           s["coat_d"], outline=None)
    if s.get("knit"):
        for y in range(1, 9):
            yy = -0.012 * y
            c.line([(-0.046, yy), (0.046, yy)], fill=s["coat_d"], lw=0.0014)
        c.poly([(-0.024, -0.112), (0.024, -0.112), (0.026, -0.1), (-0.024, -0.1)], s["coat_d"])
        c.line(body + [body[0]])
        return c
    c.poly([(-0.02, -0.11), (0.0, -0.07), (-0.024, -0.05), (-0.034, -0.096)], s["coat_l"])
    c.poly([(0.02, -0.11), (0.0, -0.07), (0.024, -0.05), (0.034, -0.096)], s["coat_l"])
    c.poly([(-0.016, -0.11), (0.016, -0.11), (0.0, -0.075)], s["shirt"], outline=None)
    for x in (-0.013, 0.013):
        for y in (-0.044, -0.026, -0.008):
            c.ellipse(x, y, 0.0042, 0.0042, s["button"], lw=0.0013)
    c.line(body + [body[0]])
    if s.get("scarf"):
        c.poly([(-0.006, -0.108), (0.008, -0.108), (0.012, -0.08), (0.004, -0.06), (-0.004, -0.062), (0.0, -0.084)], s["scarf"])
    return c


def neck(s):
    c = Canvas((-0.03, -0.034, 0.034, 0.012))
    c.poly([(-0.011, 0.004), (0.012, 0.004), (0.011, -0.028), (-0.01, -0.028)], s["skin_d"])
    if s.get("scarf"):
        c.poly([(-0.02, 0.007), (0.022, 0.007), (0.022, -0.012), (-0.019, -0.014)], s["scarf"])
        c.poly([(-0.02, 0.007), (-0.008, 0.007), (-0.008, -0.013), (-0.019, -0.014)], s["scarf_d"], outline=None)
        c.ellipse(0.019, -0.002, 0.0075, 0.0068, s["scarf"])  # knot
        c.line([(-0.02, 0.007), (0.022, 0.007)])
    elif s.get("knit"):
        c.poly([(-0.017, 0.007), (0.018, 0.007), (0.017, -0.013), (-0.016, -0.013)], s["coat"])
        c.line([(-0.016, -0.004), (0.017, -0.004)], fill=s["coat_d"], lw=0.0013)
    else:
        c.poly([(-0.015, 0.007), (0.017, 0.007), (0.015, -0.009), (-0.013, -0.009)], s["shirt"])
    return c


# ------------------------------------------------------------------ heads (drawn at HEAD scale)
def _cap_side(c, s):
    crown = [(-0.033, -0.05), (-0.032, -0.07), (-0.016, -0.083), (0.016, -0.083), (0.031, -0.07), (0.031, -0.058), (-0.033, -0.053)]
    c.poly(crown, s["cap"])
    c.poly([(-0.012, -0.08), (0.016, -0.081), (0.026, -0.072), (0.006, -0.073)], s["cap_l"], outline=None)
    c.poly([(0.024, -0.063), (0.05, -0.058), (0.048, -0.052), (0.022, -0.055)], "#0d0e16")  # peak
    c.line([(0.027, -0.0615), (0.046, -0.0575)], fill=s["cap_l"], lw=0.0014)
    c.line([(-0.032, -0.059), (0.031, -0.061)], fill="#0d0e16", lw=0.0024)


def _blob(c, shapes, fill, lw=LW):
    """Union of ellipses/polygons with one merged ink outline (ink pass grown by lw, then fill)."""
    g = lw / c.sc
    for kind, v in shapes:
        if kind == "e":
            cx, cy, rx, ry = v
            c.ellipse(cx, cy, rx + g, ry + g, INK, outline=None)
        else:
            c.poly(v, INK, outline=INK, lw=lw * 2)
    for kind, v in shapes:
        if kind == "e":
            c.ellipse(*v, fill, outline=None)
        else:
            c.poly(v, fill, outline=None)


def _eye(c, s, x, y, alert, look=1.0):
    ry = 0.0068 if alert else 0.0056
    c.ellipse(x, y, 0.0052, ry, "#fbf6ee", lw=0.0016)
    c.ellipse(x + 0.0016 * look, y + (0.0016 if alert else 0.0005), 0.0026, 0.0029 if alert else 0.0031, s["eye"], outline=None)
    c.ellipse(x + 0.0024 * look, y - 0.0009, 0.0008, 0.0008, "#ffffff", outline=None)


def head_side(s, alert=False):
    # axis up: jaw/neck joint at (0,0); face toward +x (light from the front)
    c = Canvas((-0.05, -0.105, 0.064, 0.016), sc=HEAD)
    # hair at the nape, under the cap
    _blob(c, [("p", [(-0.032, -0.056), (-0.012, -0.062), (-0.006, -0.03), (-0.018, -0.016), (-0.033, -0.03)])], s["hair"])
    face = [("e", (0.001, -0.04, 0.029, 0.033)), ("e", (0.016, -0.017, 0.013, 0.012)), ("e", (0.004, -0.014, 0.013, 0.013))]
    _blob(c, face, s["skin"])
    # cel shadow at the back of the head: darker skin, then the lit face drawn over it
    c.ellipse(-0.006, -0.036, 0.021, 0.026, s["skin_d"], outline=None)
    c.ellipse(0.005, -0.041, 0.024, 0.029, s["skin"], outline=None)
    c.ellipse(0.016, -0.017, 0.012, 0.011, s["skin"], outline=None)
    _blob(c, [("p", [(0.024, -0.051), (0.041, -0.033), (0.038, -0.027), (0.026, -0.028)])], s["skin"], lw=LW * 0.8)  # nose
    c.ellipse(0.034, -0.03, 0.002, 0.0015, s["skin_d"], outline=None)
    c.ellipse(-0.008, -0.037, 0.0068, 0.0092, s["skin"], lw=0.0019)  # ear
    c.line([(-0.009, -0.041), (-0.006, -0.034)], fill=s["skin_d"], lw=0.0016)
    if s.get("sideburns"):
        c.poly([(-0.001, -0.052), (0.006, -0.052), (0.005, -0.038), (0.0, -0.036)], s["hair"], outline=None)
    _eye(c, s, 0.019, -0.046, alert)
    by = -0.0595 if alert else -0.0555
    c.line([(0.011, by + 0.0012), (0.018, by - 0.0016), (0.027, by + 0.0004)], fill=s["brows"], lw=0.0036)
    if s.get("beard"):
        _blob(c, [("p", [(-0.005, -0.033), (0.008, -0.029), (0.022, -0.027), (0.033, -0.024), (0.03, -0.008), (0.017, 0.006),
                         (0.002, 0.005), (-0.009, -0.012)])], s["beard"], lw=LW * 0.8)
        mouth = (0.028, -0.019)
    else:
        mouth = (0.027, -0.0205)
    if alert:
        c.ellipse(mouth[0], mouth[1], 0.0028, 0.0034, "#5a2a20", lw=0.0013)
    else:
        c.line([(mouth[0] - 0.006, mouth[1] - 0.0005), (mouth[0] + 0.003, mouth[1] - 0.0012)], fill="#7a3f30", lw=0.0021)
    _cap_side(c, s)
    return c


def head_side_alert(s):
    return head_side(s, alert=True)


def head_front(s):
    c = Canvas((-0.052, -0.106, 0.052, 0.016), sc=HEAD)
    c.ellipse(-0.031, -0.039, 0.0068, 0.0095, s["skin"], lw=0.0019)
    c.ellipse(0.031, -0.039, 0.0068, 0.0095, s["skin"], lw=0.0019)
    _blob(c, [("e", (0.0, -0.04, 0.029, 0.033)), ("e", (0.0, -0.016, 0.019, 0.016))], s["skin"])
    c.ellipse(-0.01, -0.038, 0.02, 0.03, s["skin_d"], outline=None)
    c.ellipse(0.003, -0.04, 0.026, 0.031, s["skin"], outline=None)
    c.ellipse(0.002, -0.017, 0.017, 0.014, s["skin"], outline=None)
    if s.get("sideburns"):
        for x in (-0.026, 0.021):
            c.poly([(x, -0.052), (x + 0.005, -0.052), (x + 0.005, -0.038), (x, -0.038)], s["hair"], outline=None)
    for x in (-0.011, 0.011):
        _eye(c, s, x, -0.045, True, look=-0.4)
        c.line([(x - 0.0075, -0.0575), (x + 0.0075, -0.0585)], fill=s["brows"], lw=0.0036)
    c.line([(0.0, -0.043), (0.004, -0.031), (-0.002, -0.03)], fill=s["skin_d"], lw=0.0022)
    if s.get("beard"):
        _blob(c, [("p", [(-0.028, -0.03), (-0.012, -0.024), (0.012, -0.024), (0.028, -0.03), (0.021, -0.004), (0.0, 0.009),
                         (-0.021, -0.004)])], s["beard"], lw=LW * 0.8)
        c.ellipse(0.0, -0.018, 0.0028, 0.0028, "#3a1a12", lw=0.0012)
    else:
        c.ellipse(0.0, -0.0195, 0.003, 0.0034, "#5a2a20", lw=0.0013)
    c.poly([(-0.034, -0.053), (-0.032, -0.072), (-0.013, -0.085), (0.013, -0.085), (0.032, -0.072), (0.034, -0.053)], s["cap"])
    c.poly([(-0.014, -0.082), (0.012, -0.083), (0.022, -0.075), (-0.004, -0.074)], s["cap_l"], outline=None)
    c.poly([(-0.028, -0.057), (0.028, -0.057), (0.032, -0.05), (-0.032, -0.05)], "#0d0e16")
    return c


PARTS = {
    "upper_arm": upper_arm, "forearm": forearm, "hand": hand, "thigh": thigh, "shin": shin, "boot": boot,
    "coat_skirt": coat_skirt, "pelvis": pelvis, "chest": chest, "chest_front": chest_front, "neck": neck,
    "head_side": head_side, "head_side_alert": head_side_alert, "head_front": head_front,
}
BACK = {"upper_arm", "forearm", "hand", "thigh", "shin", "boot"}

HT = lambda c: {"channel": "head_turn", "center": c, "width": 0.5, "mode": "swap"}
AL = lambda c: {"channel": "alert", "center": c, "width": 1.0, "mode": "swap"}
TT = lambda c: {"channel": "torso_turn", "center": c, "width": 1.0, "mode": "swap"}


def rig_parts():
    """Part list (draw order back to front). Pivot/width are filled from the drawings."""
    P = lambda pid, bone, asset, axis, z, **kw: dict(id=pid, bone=bone, asset="rigs/sailor/{skin}/%s.png" % asset, axis=axis, z=z, **kw)
    return [
        P("upper_arm_L", "upper_arm_L", "upper_arm_back", "down", 1),
        P("forearm_L", "forearm_L", "forearm_back", "down", 2),
        P("hand_L", "hand_L", "hand_back", "down", 3),
        P("thigh_L", "thigh_L", "thigh_back", "down", 4),
        P("shin_L", "shin_L", "shin_back", "down", 5),
        P("foot_L", "foot_L", "boot_back", "right", 6),
        P("thigh_R", "thigh_R", "thigh", "down", 7),
        P("shin_R", "shin_R", "shin", "down", 8),
        P("foot_R", "foot_R", "boot", "right", 9),
        P("coat", "coat", "coat_skirt", "down", 10),
        P("pelvis", "pelvis", "pelvis", "up", 11),
        P("chest", "chest", "chest", "up", 12, show=[TT(0.0)]),
        P("chest_front", "chest", "chest_front", "up", 12, show=[TT(1.0)]),
        P("neck", "neck", "neck", "up", 13),
        P("head_side", "head", "head_side", "up", 14, show=[HT(0.0), AL(0.0)]),
        P("head_side_alert", "head", "head_side_alert", "up", 14, show=[HT(0.0), AL(1.0)]),
        P("head_front", "head", "head_front", "up", 15, show=[HT(0.5)]),
        P("head_back", "head", "head_side", "up", 16, flip=True, show=[HT(1.0), AL(0.0)]),
        P("head_back_alert", "head", "head_side_alert", "up", 16, flip=True, show=[HT(1.0), AL(1.0)]),
        P("upper_arm_R", "upper_arm_R", "upper_arm", "down", 17),
        P("forearm_R", "forearm_R", "forearm", "down", 18),
        P("hand_R", "hand_R", "hand", "down", 19),
    ]


def main():
    with open(RIG, encoding="utf-8") as f:
        rig = json.load(f)
    meta = {}
    # part pivots are shared by all skins and taken from the last skin drawn: keep "keeper" last so the
    # approved placement (e.g. the coat skirt) stays exactly as it was when the extras skins were added
    order = [k for k in SKINS if k != "keeper"] + ["keeper"]
    for skin in order:
        s = SKINS[skin]
        for name, fn in PARTS.items():
            c = fn(s)
            path = os.path.join(OUT, skin, name + ".png")
            pivot, width = c.save(path)
            meta[name] = (pivot, width)
            if name in BACK:
                darker(Image.open(path).convert("RGBA")).save(os.path.join(OUT, skin, name + "_back.png"), optimize=True)
                meta[name + "_back"] = (pivot, width)
    rig["parts"] = rig_parts()
    for p in rig["parts"]:
        key = os.path.basename(p["asset"])[:-4]
        p["pivot"], p["width"] = meta[key]
    rig["channels"] = ["head_turn", "alert", "torso_turn"]
    rig["version"] = 2
    rig["ankle_height"] = 0.012
    rig["skins"] = {
        "mate": "Mualim: mantel kapal biru tua dua baris kancing, syal merah, topi pet hitam, celana cokelat, sepatu bot",
        "companion": "Rekan: jaket cokelat, janggut, topi pet",
        "keeper": "Penjaga mercusuar pengganti: sweter rajut abu, janggut abu, topi pet",
        "crew": "Figuran awak Dei Gratia: sweter rajut hijau zaitun, topi kupluk merah tua",
        "keeper_aide": "Figuran penjaga mercusuar: mantel kelabu gelap, topi pet",
    }
    with open(RIG, "w", encoding="utf-8") as f:
        json.dump(rig, f, ensure_ascii=False, indent=1)
    print("parts:", len(meta), "skins:", list(SKINS))


if __name__ == "__main__":
    main()
