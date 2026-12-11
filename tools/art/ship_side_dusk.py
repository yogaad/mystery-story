"""Overcast dusk for the side-view deck shot (beat 4a) and the extras that appear in it, lit like the approved 3/4
dusk frame (tools/art/mary_celeste_3q_dusk.py): same ambient, same desaturation, same warm lantern hanging off
frame on the right (the cabin side), so the cut side -> 3/4 keeps one light.

Writes
  assets/scenes/ship_side_dusk/<same names as ship_side>.png   sky re-painted (blue-grey, pale band at the horizon),
                                                               sea and waves dulled, deck / rigging / rail relit
  assets/scenes/ship_side_dusk/discovery_boat.png, lifeboat_cradle_empty.png, lantern_glow.png
  assets/rigs/sailor/<skin>_dusk/*.png for mate, crew             (and registers the skins in data/rigs/sailor.json)
Run: python3 tools/art/ship_side_dusk.py [preview.png]
"""
import json
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageFilter

import mary_celeste_3q_dusk as q

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "assets", "scenes", "ship_side")
OBJ = os.path.join(ROOT, "assets", "scenes", "objects")
OUT = os.path.join(ROOT, "assets", "scenes", "ship_side_dusk")
RIG = os.path.join(ROOT, "assets", "rigs", "sailor")
W, H = 1080, 1920
OX = 108                      # the 1296-wide layers are drawn 1:1 with their centre on the frame centre
HORIZON = 870
LANTERN = (1150.0, 1020.0)    # frame px: off the right edge, above the rail, toward the chocks and his face
FALLOFF = 620.0
D = q.DUSK
SKINS = ("mate", "crew")


def falloff(w, h, ox=0, oy=0, scale=1.0):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.hypot(x * scale + ox - LANTERN[0], y * scale + oy - LANTERN[1])
    return 1.0 / (1.0 + (d / FALLOFF) ** 2)


def rim(alpha, width, cx, cy):
    """Edge of the shape facing the lantern (alpha minus alpha shifted toward it)."""
    dx, dy = LANTERN[0] - cx, LANTERN[1] - cy
    L = np.hypot(dx, dy) or 1.0
    sx, sy = int(round(-dx / L * width)), int(round(-dy / L * width))
    r = np.clip(alpha - np.roll(np.roll(alpha, sy, 0), sx, 1), 0, 1)
    r = np.asarray(Image.fromarray((r * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5)), np.float32) / 255
    return r * alpha


def lit(a, I, fill, k=1.0, rim_a=None, rim_k=0.0, dull=0.0):
    c, A = a[..., :3], a[..., 3]
    out = q.ambient(c, k)
    if dull:  # flatten highlights (glitter on the sea, sunlit tops)
        lum = out @ np.array([0.3, 0.59, 0.11], np.float32)
        over = np.clip(lum - 0.32, 0, None)
        out = out - over[..., None] * dull
    light = fill * I + (rim_k * rim_a * I if rim_a is not None else 0)
    out = out + c * q.WARM * light[..., None]
    return Image.fromarray((np.clip(np.dstack([out, A]), 0, 1) * 255).astype(np.uint8), "RGBA")


def sky():
    w = 1296
    y = np.arange(H, dtype=np.float32)[:, None]
    t = np.clip(y / HORIZON, 0, 1) ** 1.6
    top, low = np.array(D["sky_top"], np.float32), np.array(D["sky_low"], np.float32)
    col = top + (low - top) * t[..., None]
    col = np.repeat(col, w, 1)
    # heavy overcast: soft darker cloud masses, thinning toward the pale band at the horizon
    rng = np.random.default_rng(1872)
    n = Image.fromarray((rng.random((24, 14)) * 255).astype(np.uint8)).resize((w, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(40))
    n = np.asarray(n, np.float32) / 255
    k = np.clip(1 - y / (HORIZON * 0.92), 0, 1)
    shade = np.array(D["cloud_shade"][:3], np.float32)
    col = col * (1 - 0.55 * n[..., None] * k[..., None]) + shade * 0.55 * n[..., None] * k[..., None]
    band = np.exp(-((y - HORIZON + 40) / 60) ** 2)
    col = col + (np.array(D["horizon"][:3], np.float32) - col) * band[..., None] * 0.6
    col[HORIZON + 4:] = np.array(D["sea_low"], np.float32)
    return Image.fromarray(np.dstack([np.clip(col, 0, 255), np.full((H, w), 255.0)]).astype(np.uint8), "RGBA")


def sea_tone(a, lift=0.0):
    """Re-tone the day sea into the dusk sea palette by its brightness: dull grey-blue, highlights held down."""
    c, A = a[..., :3], a[..., 3]
    L = c @ np.array([0.3, 0.59, 0.11], np.float32)
    lo, hi = np.percentile(L[A > 0.5], [3, 97]) if (A > 0.5).any() else (0.0, 1.0)
    t = np.clip((L - lo) / max(1e-3, hi - lo), 0, 1) ** 1.2 * 0.85 + lift
    top, low = np.array(D["sea_top"], np.float32) / 255, np.array(D["sea_low"], np.float32) / 255
    out = low + (top - low) * t[..., None]
    return Image.fromarray((np.clip(np.dstack([out, A]), 0, 1) * 255).astype(np.uint8), "RGBA")


def glow():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.hypot(x - LANTERN[0], y - LANTERN[1])
    a = np.clip(1 - d / 560, 0, 1) ** 2 * 0.38
    rgbv = np.ones((H, W, 3), np.float32) * np.array([1.0, 0.72, 0.42])
    return Image.fromarray((np.dstack([rgbv, a]) * 255).astype(np.uint8), "RGBA")


def relight_skin(name):
    """Rig parts rotate, so no positional light: cool ambient plus an even warm lift from the near lantern."""
    src, dst = os.path.join(RIG, name), os.path.join(RIG, name + "_dusk")
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(src)):
        if f.endswith(".png"):
            a = q.arr(Image.open(os.path.join(src, f)))
            lit(a, np.ones(a.shape[:2], np.float32), 0.3, k=1.05).save(os.path.join(dst, f), optimize=True)
        else:
            shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    return dst


def register_skins():
    p = os.path.join(ROOT, "data", "rigs", "sailor.json")
    with open(p, encoding="utf-8") as fh:
        rig = json.load(fh)
    for s in SKINS:
        rig["skins"][s + "_dusk"] = rig["skins"][s].split(":")[0] + " (senja, lentera): " + rig["skins"][s].split(":", 1)[-1].strip()
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(rig, fh, indent=1, ensure_ascii=False)


def main(preview=None):
    os.makedirs(OUT, exist_ok=True)
    I = falloff(1296, H, -OX)
    out = {"sky": sky()}
    out["sea"] = sea_tone(q.arr(Image.open(os.path.join(SRC, "sea.png"))))
    out["waves"] = sea_tone(q.arr(Image.open(os.path.join(SRC, "waves.png"))), lift=0.1)
    out["rigging"] = lit(q.arr(Image.open(os.path.join(SRC, "rigging.png"))), I, 0.05, k=0.72)
    deck = q.arr(Image.open(os.path.join(SRC, "deck.png")))
    out["deck"] = lit(deck, I, 0.14, k=1.0, rim_a=rim(deck[..., 3], 8, 648, 1400), rim_k=0.9)
    out["fore_props"] = lit(q.arr(Image.open(os.path.join(SRC, "fore_props.png"))), I, 0.06, k=0.8)
    if os.path.exists(os.path.join(SRC, "rail_occluder.png")):
        ro = q.arr(Image.open(os.path.join(SRC, "rail_occluder.png")))
        out["rail_occluder"] = lit(ro, np.full(ro.shape[:2], 0.3, np.float32), 0.06, k=0.9)
    # objects: one light value at their place in the frame
    cr = q.arr(Image.open(os.path.join(OBJ, "lifeboat_cradle_empty.png")))
    Ic = float(falloff(1, 1, 826, 1440)[0, 0])
    out["lifeboat_cradle_empty"] = lit(cr, np.full(cr.shape[:2], Ic, np.float32), 0.35, rim_a=rim(cr[..., 3], 9, 826 - 1080, 1440), rim_k=1.6)
    bt = q.arr(Image.open(os.path.join(OBJ, "discovery_boat.png")))
    bl = lit(bt, np.zeros(bt.shape[:2], np.float32), 0.0, k=0.7)
    b = q.arr(bl)
    b[..., :3] = b[..., :3] * 0.5 + np.array(D["sea_top"], np.float32) / 255 * 0.5 * 0.7
    water = np.clip((bt[..., 2] - bt[..., 0] - 0.12) * 4, 0, 1)
    b[..., 3] *= 1 - water
    out["discovery_boat"] = Image.fromarray((np.clip(b, 0, 1) * 255).astype(np.uint8), "RGBA")
    out["lantern_glow"] = glow()
    for n, im in out.items():
        im.save(os.path.join(OUT, n + ".png"), optimize=True)
    for s in SKINS:
        relight_skin(s)
    register_skins()
    if preview:
        comp = Image.new("RGBA", (1296, H))
        for n in ("sky", "sea", "rigging", "deck", "fore_props"):
            comp = Image.alpha_composite(comp, out[n])
        comp = comp.crop((OX, 0, OX + W, H))
        comp.alpha_composite(out["lantern_glow"])
        comp.convert("RGB").save(preview)
    return OUT


if __name__ == "__main__":
    print(main(sys.argv[1] if len(sys.argv) > 1 else None))
