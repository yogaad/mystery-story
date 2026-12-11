"""Split mas's painted opening shot (Mary Celeste, seen from the cabin doorway) into engine layers.

Input : assets/scenes/mary_celeste_doorway/source.png (mas's painting, 9:16)
Output: assets/scenes/mary_celeste_doorway/
          sky_sea.png   sky + pale sea, padded beyond the frame and filled behind the ship,
                        so it can tilt and heave with the ship's roll (the horizon moves, the ship holds)
          sail.png      sail cloth (moves a little late after the roll)
          ship.png      deck, mast, boom, rigging, bulwarks, hatch, chest, ropes (static)
          door.png      dark door frame on the left (foreground, static)
          sheen_far/mid/near.png  highlights of the wet planks, lit in turn = overcast light sweeping the deck
          mist.png      tileable low mist band for the horizon
        projects/mary-celeste-shot-pembuka/project.json (scene JSON for the engine)
Run: python3 tools/art/mary_celeste_doorway.py
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
D = os.path.join(ROOT, "assets", "scenes", "mary_celeste_doorway")
REL = "scenes/mary_celeste_doorway/"
W, H = 1080, 1920
PADX, PADY = 70, 124            # sky_sea padding (px each side) for the roll
HORIZON = 662 / 1672            # horizon height in the painting (relative)


def S(pts, sw, sh):
    """source-pixel polygon -> frame pixels"""
    return [(x * W / sw, y * H / sh) for x, y in pts]


def push_pull(rgb, known, levels=9):
    """Fill unknown pixels smoothly from known ones (pyramid push-pull)."""
    pyr = []
    c, k = rgb * known[..., None], known.astype(np.float32)
    for _ in range(levels):
        pyr.append((c, k))
        h, w = k.shape
        if h < 4 or w < 4:
            break
        h2, w2 = h // 2, w // 2
        c = c[: h2 * 2, : w2 * 2].reshape(h2, 2, w2, 2, 3).sum((1, 3))
        k = k[: h2 * 2, : w2 * 2].reshape(h2, 2, w2, 2).sum((1, 3))
    col = c / np.maximum(k, 1e-6)[..., None]
    mean = (rgb * known[..., None]).sum((0, 1)) / max(1.0, float(known.sum()))
    col = np.where((k > 0)[..., None], col, mean)   # coarsest cells with no known pixel: global mean
    for c, k in reversed(pyr[:-1]):
        h, w = k.shape
        up = np.asarray(Image.fromarray(np.clip(col, 0, 255).astype(np.uint8)).resize((w, h), Image.BILINEAR), np.float32)
        own = c / np.maximum(k, 1e-6)[..., None]
        a = np.clip(k, 0, 1)[..., None]
        col = own * a + up * (1 - a)
    return col


def soft(mask, r=1.0):
    return np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)), np.float32) / 255


def poly_mask(pts, sw, sh):
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).polygon(S(pts, sw, sh), fill=255)
    return np.asarray(m, np.float32) / 255 > 0.5


def rgba(rgb, a):
    a = np.clip(a, 0, 1)
    rgb = np.where((a > 0)[..., None], rgb, 0)
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), a * 255]).astype(np.uint8), "RGBA")


def build():
    src = Image.open(os.path.join(D, "source.png")).convert("RGB")
    sw, sh = src.size
    img = np.asarray(src.resize((W, H), Image.LANCZOS), np.float32)
    R, G, B = img[..., 0], img[..., 1], img[..., 2]
    lum = 0.3 * R + 0.59 * G + 0.11 * B
    yy, xx = np.mgrid[0:H, 0:W]

    # ---- regions, drawn in painting pixels (941x1672) and scaled to the frame
    door_edge = [(0, 0), (137, 0), (136, 600), (134, 1200), (131, 1672), (0, 1672)]
    sail_poly = [(138, 0), (600, 0), (612, 100), (640, 330), (665, 548), (560, 525), (420, 492), (322, 462), (232, 440), (138, 398)]
    mast_poly = [(231, 0), (323, 0), (323, 760), (231, 760)]
    above_bulwark = [(136, 0), (941, 0), (941, 740), (800, 722), (700, 712), (600, 700), (560, 670), (440, 645), (370, 660),
                     (230, 700), (136, 690)]
    door = poly_mask(door_edge, sw, sh)
    sailp = poly_mask(sail_poly, sw, sh) & ~poly_mask(mast_poly, sw, sh) & ~door
    upper = poly_mask(above_bulwark, sw, sh) & ~door & ~poly_mask(mast_poly, sw, sh)

    # sail cloth: light pixels inside the sail outline (dark ropes in front stay with the ship)
    sail = sailp & (lum > 92) & ~((B - R > 6) & (lum > 150))
    # sky + sea: light, not warm, above the bulwarks, outside the sail
    hy = HORIZON * H
    # thin dark ropes/spars in front of the sky: darker than the sky around them -> stay with the ship
    lmax = np.asarray(Image.fromarray(np.clip(lum, 0, 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(9)), np.float32)
    thin_dark = lum < lmax - 28
    sky = upper & ~sail & ~thin_dark & (((lum > 108) & (B - R >= -8)) | ((yy > hy - 4) & (lum > 78) & (B - R >= 0)))
    # keep the anti-aliased edge of every rope/spar in the static ship layer
    grow = np.asarray(Image.fromarray(((~sky) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)), np.float32) > 127
    sky &= ~grow
    sky &= ~sailp | (B - R > 6)   # blue sky seen through gaps of the sail outline
    # remove isolated specks
    sky = soft(sky.astype(np.float32), 0.8) > 0.5
    sail = soft(sail.astype(np.float32), 0.8) > 0.5

    a_sky, a_sail, a_door = soft(sky.astype(np.float32), 0.7), soft(sail.astype(np.float32), 0.7), soft(door.astype(np.float32), 0.6)
    a_sail = np.minimum(a_sail, 1 - a_sky)
    a_door = np.minimum(a_door, 1 - a_sky - a_sail)
    a_ship = np.clip(1 - a_sky - a_sail - a_door, 0, 1)

    os.makedirs(D, exist_ok=True)
    # sky/sea: padded canvas, everything not sky filled from the sky/sea around it
    PW, PH = W + 2 * PADX, H + 2 * PADY
    canvas = np.zeros((PH, PW, 3), np.float32)
    known = np.zeros((PH, PW), np.float32)
    canvas[PADY:PADY + H, PADX:PADX + W] = img
    known[PADY:PADY + H, PADX:PADX + W] = (a_sky > 0.95)
    # fill above and below the horizon separately so sky never bleeds into sea
    hp = int(PADY + hy)
    top = push_pull(canvas[:hp], known[:hp])
    bot = push_pull(canvas[hp:], known[hp:])
    filled = np.concatenate([top, bot], 0)
    filled = np.where(known[..., None] > 0, canvas, filled)
    rgba(filled, np.ones((PH, PW))).convert("RGB").save(os.path.join(D, "sky_sea.png"), optimize=True)

    rgba(img, a_sail).save(os.path.join(D, "sail.png"), optimize=True)
    rgba(img, a_ship).save(os.path.join(D, "ship.png"), optimize=True)
    rgba(img, a_door).save(os.path.join(D, "door.png"), optimize=True)

    # wet-plank highlights in three depth bands (far -> near); lit one after another
    deck = (~upper) & ~door & (yy > 0.45 * H)
    hl = np.clip((lum - 120) / 90, 0, 1) * deck
    hl = soft(hl, 1.2)
    for name, (y0, y1) in {"far": (0.43, 0.6), "mid": (0.55, 0.78), "near": (0.72, 1.0)}.items():
        band = np.clip(np.minimum((yy / H - y0) / 0.06, (y1 - yy / H) / 0.06), 0, 1)
        center = np.exp(-(((xx / W) - 0.55) / 0.33) ** 2)  # the light falls on the middle planks
        a = hl * band * center
        col = np.dstack([np.full((H, W), 235.0), np.full((H, W), 238.0), np.full((H, W), 240.0)])
        rgba(col, a).save(os.path.join(D, "sheen_%s.png" % name), optimize=True)

    # tileable mist band (seamless horizontally)
    mw, mh = 1600, 260
    rng = np.random.default_rng(5)
    n = np.zeros((mh, mw), np.float32)
    for cell, amp in ((200, 1.0), (90, 0.5), (40, 0.25)):
        g = rng.random((mh // cell + 2, mw // cell + 1)).astype(np.float32)
        g = np.concatenate([g, g[:, :1]], 1)
        n += amp * np.asarray(Image.fromarray((g * 255).astype(np.uint8)).resize((mw + cell, mh + cell), Image.BICUBIC),
                              np.float32)[:mh, :mw] / 255
    n = (n - n.min()) / (n.max() - n.min())
    prof = np.exp(-((np.linspace(-1, 1, mh)[:, None]) / 0.45) ** 2)
    a = np.clip(n * 1.3 - 0.25, 0, 1) * prof
    rgba(np.dstack([np.full((mh, mw), 200.0), np.full((mh, mw), 205.0), np.full((mh, mw), 209.0)]), a).save(
        os.path.join(D, "mist.png"), optimize=True)
    return {"sky": float(a_sky.mean()), "sail": float(a_sail.mean()), "ship": float(a_ship.mean()), "door": float(a_door.mean())}


def scene_json():
    from mha import models
    from mha.compile import compile_scene
    L = models.new_layer
    roll = 7.0    # one roll of the hull, seconds
    sky_w = (W + 2 * PADX) / W

    def roll_motion(lag=0.0, amp_rot=0.55, amp_y=0.0026, preset="hull_roll_horizon"):
        return {"type": "oscillate", "preset": preset, "start": 0.0, "intensity": 1.0, "ramp": 0.0,
                "channels": [{"prop": "rotation", "amp": amp_rot, "period": roll, "phase": 0.08, "lag": lag},
                             {"prop": "y", "amp": amp_y, "period": roll, "phase": 0.33, "lag": lag}]}

    def sheen(name, peak):
        return L("sheen_" + name, "light", REL + "sheen_%s.png" % name, name="Cahaya mendung di papan basah (%s)" % name,
                 width=1.0, depth=0.5, blend="screen", opacity=0.0,
                 keyframes=[{"property": "opacity", "from": 0.0, "to": 0.55, "start": max(0.0, peak - 1.3), "end": peak,
                             "easing": "easeInOutSine"},
                            {"property": "opacity", "from": 0.55, "to": 0.08, "start": peak, "end": peak + 1.6,
                             "easing": "easeInOutSine"}])

    sc = models.new_scene(1, narration="", validity="fact", duration=5.0, beat="hook")
    sc["id"] = "sc_01"
    sc["layers"] = [
        L("sky_sea", "background", REL + "sky_sea.png", name="Langit mendung + laut pucat", width=sky_w,
          anchor=[0.5, (PADY + HORIZON * H) / (H + 2 * PADY)], position=[0.5, HORIZON], depth=0.05,
          motions=[roll_motion()]),
        L("mist", "atmosphere", REL + "mist.png", name="Kabut tipis di cakrawala", width=1.5, position=[0.5, HORIZON + 0.004],
          depth=0.1, tile=True, opacity=0.38,
          motions=[roll_motion(), {"type": "drift", "preset": "atmospheric_drift", "start": 0.0, "intensity": 1.0,
                                   "channels": [{"prop": "offset_x", "velocity": 0.006}]}]),
        L("sail", "subject", REL + "sail.png", name="Layar kusam", width=1.0, anchor=[0.29, 0.0], position=[0.29, 0.0], depth=0.5,
          motions=[{"type": "oscillate", "preset": "cloth_sway", "start": 0.0, "intensity": 1.0, "ramp": 0.0,
                    "channels": [{"prop": "rotation", "amp": 0.32, "period": roll, "phase": 0.08, "lag": 0.4},
                                 {"prop": "x", "amp": 0.0011, "period": 2.3, "phase": 0.1, "lag": 0.0}]}]),
        L("ship", "subject", REL + "ship.png", name="Dek, tiang, tali (lambung)", width=1.0, depth=0.5),
        sheen("far", 1.4), sheen("mid", 2.6), sheen("near", 3.8),
        L("door", "foreground", REL + "door.png", name="Kusen pintu kabin", width=1.0, depth=1.0),
    ]
    sc["camera"] = {"preset": "locked_off", "intensity": 1.0, "keyframes": [], "motions": []}
    sc["grade"] = {"saturation": 1.0, "tint": None, "tint_opacity": 0.0}
    sc["subtitles"]["auto"] = False
    sc["subtitles"]["chunks"] = []
    sc["staging"].update({
        "focal_point": "ship", "visual_question": "Ke mana semua orang?",
        "eye_path": "kusen gelap (kiri) → papan basah yang tersapu cahaya → ruang kosong di dek → tiang dan layar",
        "foreground_shape": "kusen pintu kabin, membingkai sisi kiri",
        "background_depth": "laut pucat yang hampir menyatu dengan langit",
        "primary_motion": "lambung berguling: cakrawala miring dan naik-turun di balik pagar",
        "secondary_motion": "layar menyusul 0,4 dtk; cahaya mendung menyapu papan dari jauh ke dekat; kabut bergeser",
        "emotional_pause": "kamera diam; dek dibiarkan kosong",
    })
    compile_scene(sc)
    p = models.new_project("Mary Celeste: shot pembuka", "Shot pembuka dari ambang pintu kabin, dek kosong", None)
    p["id"] = "mary-celeste-shot-pembuka"
    p["scenes"] = [sc]
    models.retime(p)
    return p


if __name__ == "__main__":
    print(build())
    from mha import store
    print(store.save(scene_json())["id"])
