"""Lighting test for the 3/4 key frame: overcast dusk just before night, lit by one warm lantern from the
cabin side (off frame, right, the same side the day key came from, so the cast shadows still agree).

Same drawings, pose and framing as tools/art/mary_celeste_3q.py; only light and colour change:
  - sky and sea re-rendered with a dusk palette: blue-grey sky, a pale band left at the horizon, dull sea
  - every other layer: cool, darker ambient (multiply after a light desaturation) that keeps the wood texture
  - lantern: warm fill falling off with distance + a warm rim on the silhouette edges that face the lantern
    (strong on the sailor's face side and on the two empty chocks, almost nothing on the rest of the deck)
Writes assets/scenes/mary_celeste_3q_dusk/<same layer names>.png + lantern_glow.png, so a scene can switch
lighting by changing the asset folder only.  Run: python3 tools/art/mary_celeste_3q_dusk.py [out.png]
"""
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

import mary_celeste_3q as m
from cartoon_kit import rgb

DUSK = dict(sky_top=(58, 68, 88), sky_low=(176, 174, 166), cloud_shade=rgb("#4c5568"), cloud=rgb("#6f7889"),
            sea_top=(92, 104, 116), sea_low=(22, 33, 48), horizon=rgb("#b9b6aa"), ripple=rgb("#7d8c9c", 120),
            whitecap=rgb("#9aa4ae", 110), glitter=rgb("#c8c2b0", 60), glitter_n=18)
MATTE = dict(DUSK, sky_top=(255, 0, 255), sky_low=(255, 0, 255), cloud_shade=rgb("#ff00ff"), cloud=rgb("#ff00ff"),
             sea_top=(255, 0, 255), sea_low=(255, 0, 255), horizon=rgb("#ff00ff"), ripple=rgb("#ff00ff"),
             whitecap=rgb("#ff00ff"), glitter=rgb("#ff00ff"))

LANTERN = (1180.0, 760.0)          # frame px, off the right edge at head height: the cabin side
WARM = np.array([1.0, 0.64, 0.34])
FALLOFF = 700.0                    # px where the lantern is at half strength
AMBIENT = np.array([0.56, 0.62, 0.77])
DESAT = 0.3
OUT = os.path.join(m.ROOT, "assets", "scenes", "mary_celeste_3q_dusk")
DAY = m.OUT

# per layer: lantern fill, rim strength, rim width (px), extra darkening of the ambient
LIGHT = {"boat": (0.0, 0.0, 0, 0.85), "chocks": (0.32, 1.5, 9, 1.0), "sailor_3q": (0.22, 1.6, 10, 1.0),
         "foreground": (0.05, 0.6, 6, 0.8), "background": (0.07, 0.0, 0, 1.0)}


def arr(img):
    return np.asarray(img.convert("RGBA"), np.float32) / 255.0


def falloff():
    y, x = np.mgrid[0:m.H, 0:m.W].astype(np.float32)
    d = np.hypot(x - LANTERN[0], y - LANTERN[1])
    return 1.0 / (1.0 + (d / FALLOFF) ** 2)


def ambient(c, k=1.0):
    g = c @ np.array([0.3, 0.59, 0.11], np.float32)
    c = c * (1 - DESAT) + g[..., None] * DESAT
    return c * AMBIENT * k


def rim(alpha, width):
    """Edge pixels of the shape that face the lantern: alpha minus alpha shifted toward the lantern."""
    ys, xs = np.nonzero(alpha > 0.5)
    if not len(xs) or not width:
        return np.zeros_like(alpha)
    dx, dy = LANTERN[0] - xs.mean(), LANTERN[1] - ys.mean()
    L = np.hypot(dx, dy)
    sx, sy = int(round(-dx / L * width)), int(round(-dy / L * width))
    shifted = np.roll(np.roll(alpha, sy, 0), sx, 1)
    r = np.clip(alpha - shifted, 0, 1)
    r = np.asarray(Image.fromarray((r * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5)), np.float32) / 255
    return r * alpha


# the side of the face toward the lantern (frame px): cheek, nose and brow catch a soft warm key
FACE_KEY = dict(cx=412, cy=628, rx=34, ry=58, strength=1.1)


def face_key():
    y, x = np.mgrid[0:m.H, 0:m.W].astype(np.float32)
    f = FACE_KEY
    d = ((x - f["cx"]) / f["rx"]) ** 2 + ((y - f["cy"]) / f["ry"]) ** 2
    return np.clip(1 - d, 0, 1) ** 0.7 * f["strength"]


def relight(name, src, I, mask_keep=None, under=None):
    a = arr(src)
    c, A = a[..., :3], a[..., 3]
    fill, rim_k, rim_w, k = LIGHT[name]
    out = ambient(c, k)
    light = (fill + rim_k * rim(A, rim_w)) * I
    if name == "sailor_3q":
        light = light + face_key() * I
    out = out + c * WARM * light[..., None]
    if mask_keep is not None:  # sky and sea keep their dusk palette colours
        out = out * (1 - mask_keep[..., None]) + c * mask_keep[..., None]
    if name == "boat" and under is not None:  # far away on the sea: sink into the dusk sea under it
        out = out * 0.45 + under[..., :3] * 0.55
        # the painted day-water patch around the hull would show as a lighter box: let the dusk sea through
        water = np.clip((c[..., 2] - c[..., 0] - 0.12) * 4, 0, 1)
        A = A * (1 - water)
    return Image.fromarray((np.clip(np.dstack([out, A]), 0, 1) * 255).astype(np.uint8), "RGBA")


def glow():
    """Faint warm spill at the right edge where the lantern hangs out of frame."""
    I = falloff()
    y, x = np.mgrid[0:m.H, 0:m.W].astype(np.float32)
    d = np.hypot(x - LANTERN[0], y - LANTERN[1])
    a = np.clip(1 - d / 520, 0, 1) ** 2 * 0.35
    rgbv = np.ones((m.H, m.W, 3), np.float32) * np.array([1.0, 0.72, 0.42])
    del I
    return Image.fromarray((np.dstack([rgbv, a]) * 255).astype(np.uint8), "RGBA")


def main(preview=None):
    os.makedirs(OUT, exist_ok=True)
    m.OUT = OUT
    m.PAL = MATTE
    matte = arr(Image.open(m.background("_matte.png")))
    os.remove(os.path.join(OUT, "_matte.png"))
    sky = np.clip(1 - (np.abs(matte[..., 0] - 1) + matte[..., 1] + np.abs(matte[..., 2] - 1)) * 2, 0, 1)
    m.PAL = DUSK
    bg = Image.open(m.background("_dusk_raw.png"))
    os.remove(os.path.join(OUT, "_dusk_raw.png"))
    m.OUT = DAY
    I = falloff()
    layers = {"background": relight("background", bg, I, sky)}
    under = arr(layers["background"])
    for n in ("boat", "chocks", "sailor_3q", "foreground"):
        layers[n] = relight(n, Image.open(os.path.join(DAY, n + ".png")), I, under=under)
    # overcast: contact shadows stay, the long cast shadows get softer
    sh = arr(Image.open(os.path.join(DAY, "shadows.png")))
    sh[..., 3] *= 0.85
    layers["shadows"] = Image.fromarray((sh * 255).astype(np.uint8), "RGBA")
    layers["lantern_glow"] = glow()
    for n, im in layers.items():
        im.save(os.path.join(OUT, n + ".png"), optimize=True)
    if preview:
        comp = layers["background"]
        for n in ("boat", "shadows", "chocks", "sailor_3q", "foreground", "lantern_glow"):
            comp = Image.alpha_composite(comp, layers[n])
        comp.convert("RGB").save(preview)
    return OUT


if __name__ == "__main__":
    print(main(sys.argv[1] if len(sys.argv) > 1 else None))
