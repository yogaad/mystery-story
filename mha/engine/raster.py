"""Python rasterizer: draws a frame plan (from evaluate.py) with Pillow + numpy.

Matches web/engine.js in position, scale, timing, easing, opacity, keyframes and
layer order. Pixel output is not guaranteed identical to the browser canvas
(fonts, resampling and blur kernels differ).
"""
import math
import os
from collections import OrderedDict

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from ..library import ASSETS

DEFAULT_WEIGHT = {"sans": 600, "serif": 700, "mono": 400}
FONT_CANDIDATES = {
    "sans": ["assets/fonts/Montserrat-VF.ttf", "assets/fonts/subtitle.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
             "/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"],
    "serif": ["assets/fonts/Montserrat-VF.ttf", "assets/fonts/serif.ttf", "/System/Library/Fonts/Supplemental/Georgia Italic.ttf",
              "/System/Library/Fonts/Supplemental/Times New Roman Italic.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf"],
    "mono": ["assets/fonts/mono.ttf", "/System/Library/Fonts/Menlo.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"],
}


class _Lru(OrderedDict):
    """Dict that drops its least recently used entry past `cap`: a long video touches hundreds of big images and
    every render worker used to keep all of them (and every zoom step of them), which filled the 8 GB of RAM."""

    def __init__(self, cap):
        super().__init__()
        self.cap = cap

    def __getitem__(self, k):
        v = super().__getitem__(k)
        self.move_to_end(k)
        return v

    def __setitem__(self, k, v):
        super().__setitem__(k, v)
        self.move_to_end(k)
        while len(self) > self.cap:
            self.popitem(last=False)


class Assets:
    """Loads layer images from assets/. Missing files become a visible placeholder box so the
    app keeps running without final art."""

    def __init__(self, root=ASSETS):
        self.root = root
        self._img = _Lru(24)
        self._scaled = _Lru(24)
        self._fonts = {}
        self._opaque = {}
        self.patches = _Lru(10)   # ready-to-draw layer patches, keyed by everything that shapes them
        self.missing = set()

    def opaque(self, name):
        """True when the image has no transparent pixel (photos, AI art, backgrounds)."""
        if name not in self._opaque:
            a = self.image(name).getchannel("A").getextrema()
            self._opaque[name] = a[0] == 255
        return self._opaque[name]

    def rgb(self, name, s):
        """RGB copy of scaled(): resizing RGB skips Pillow's premultiply/unpremultiply round trip on RGBA."""
        src, s2 = self.scaled(name, s)
        key = ("rgb", name, src.size)
        if key not in self._scaled:
            self._scaled[key] = src.convert("RGB")
        return self._scaled[key], s2

    def image(self, name):
        if name in self._img:
            return self._img[name]
        img = None
        if name and name.startswith("flipx:"):
            self._img[name] = self.image(name[6:]).transpose(Image.FLIP_LEFT_RIGHT)
            return self._img[name]
        if name:
            path = name if os.path.isabs(name) else os.path.join(self.root, name)
            if os.path.exists(path):
                img = Image.open(path).convert("RGBA")
        if img is None:
            self.missing.add(name)
            img = Image.new("RGBA", (512, 512), (60, 70, 76, 150))
            d = ImageDraw.Draw(img)
            d.rectangle([4, 4, 507, 507], outline=(200, 120, 120, 220), width=6)
            d.line([(0, 0), (511, 511)], fill=(200, 120, 120, 160), width=4)
            d.line([(0, 511), (511, 0)], fill=(200, 120, 120, 160), width=4)
        self._img[name] = img
        return img

    def scaled(self, name, s):
        """Pre-downscaled source for strong minification (avoids aliasing)."""
        img = self.image(name)
        if s >= 0.6:
            return img, s
        q = min(1.0, max(0.05, 2 ** (math.ceil(math.log2(s * 1.25) * 4) / 4)))   # quarter-octave steps: a zoom reuses one copy, not one per frame
        key = (name, q)
        if key not in self._scaled:
            self._scaled[key] = img.resize((max(1, int(img.width * q)), max(1, int(img.height * q))), Image.LANCZOS)
        im = self._scaled[key]
        return im, s * img.width / im.width

    def mask(self, name, W, H):
        key = ("mask", name, W, H)
        if key not in self._scaled:
            m = self.image(name).convert("L").resize((W, H), Image.BILINEAR)
            self._scaled[key] = np.asarray(m, np.float32) / 255.0
        return self._scaled[key]

    def font(self, kind, size, weight=None):
        weight = int(weight or DEFAULT_WEIGHT.get(kind, 600))
        key = (kind, int(size), weight)
        if key in self._fonts:
            return self._fonts[key]
        f = None
        for cand in FONT_CANDIDATES.get(kind, FONT_CANDIDATES["sans"]):
            path = cand if os.path.isabs(cand) else os.path.join(os.path.dirname(self.root), cand)
            if os.path.exists(path):
                try:
                    f = ImageFont.truetype(path, int(size))
                    if path.endswith("-VF.ttf"):  # variable font (Montserrat): pick the weight
                        f.set_variation_by_axes([weight])
                    break
                except OSError:
                    continue
        if f is None:
            f = ImageFont.load_default(size=int(size))
        self._fonts[key] = f
        return f


def _draw_op(frame, op, assets, x=None, rot=None, offx=None):
    W, H = frame.size
    name = ("flipx:" + op["asset"]) if op.get("flip") and op.get("asset") else op["asset"]
    src_full = assets.image(name)
    iw, ih = src_full.size
    w = op["w"]
    if w <= 0.5:
        return
    h = w * ih / iw
    x0 = op["x"] if x is None else x
    y0 = op["y"]
    r = op["rot"] if rot is None else rot
    ox = op["offset_x"] if offx is None else offx
    oy = op["offset_y"]
    ax, ay = op["anchor"]
    if op.get("flip"):
        ax = 1.0 - ax
    rv = op.get("reveal", 1.0)
    if rv <= 0.001:
        return
    fast = (op["blur"] <= 0.3 and op["opacity"] >= 0.999 and op.get("blend", "normal") == "normal"
            and abs(math.sin(math.radians(r))) < 1e-9 and math.cos(math.radians(r)) > 0 and assets.opaque(name))
    src, s = assets.rgb(name, w / iw) if fast else assets.scaled(name, w / iw)
    if rv < 0.999:
        src = src.crop((0, 0, max(1, int(round(src.width * rv))), src.height))
    cr, sr = math.cos(math.radians(r)), math.sin(math.radians(r))
    # screen-space corners of the drawn rect for a tight bbox
    lx0, ly0 = -ax * w + ox * w, -ay * h + oy * h
    pts = []
    for px, py in ((lx0, ly0), (lx0 + w * rv, ly0), (lx0, ly0 + h), (lx0 + w * rv, ly0 + h)):
        pts.append((x0 + px * cr - py * sr, y0 + px * sr + py * cr))
    pad = int(math.ceil(op["blur"] * 3)) + 2
    bx0 = max(0, int(math.floor(min(p[0] for p in pts))) - pad)
    by0 = max(0, int(math.floor(min(p[1] for p in pts))) - pad)
    bx1 = min(W, int(math.ceil(max(p[0] for p in pts))) + pad)
    by1 = min(H, int(math.ceil(max(p[1] for p in pts))) + pad)
    if bx1 <= bx0 or by1 <= by0:
        return
    X0, Y0 = x0 - bx0, y0 - by0
    a, b = cr / s, sr / s
    c = (-cr * X0 - sr * Y0 - lx0) / s
    d, e = -sr / s, cr / s
    f = (sr * X0 - cr * Y0 - ly0) / s
    # a still layer (vignette, sky, base map, fog that only fades) gives the same patch frame after frame: reuse it
    key = (name, src.size, rv, fast, bx1 - bx0, by1 - by0, op["blur"], round(op["opacity"], 4)) + tuple(round(v, 4) for v in (a, b, c, d, e, f))
    hit = assets.patches.get(key)
    if hit is not None:
        assets.patches.move_to_end(key)
        if fast:
            if hit[0] is not None:
                frame.paste(hit[0], (bx0 + hit[1], by0 + hit[2]))
            return
        patch = hit
    elif abs(sr) < 1e-9 and cr > 0:   # no rotation (almost every layer): resize with a sub-pixel box, about 5x faster than the affine warp
        pw, ph = bx1 - bx0, by1 - by0
        if fast:   # opaque, plain layer: resize in RGB and paste straight onto the frame (same pixels, ~2x faster)
            u0, u1 = max(0, math.ceil(-c / a)), min(pw, math.floor((src.width - c) / a))
            v0, v1 = max(0, math.ceil(-f / e)), min(ph, math.floor((src.height - f) / e))
            if u1 > u0 and v1 > v0:
                box = (max(0.0, a * u0 + c), max(0.0, e * v0 + f), min(float(src.width), a * u1 + c), min(float(src.height), e * v1 + f))
                im = src.resize((u1 - u0, v1 - v0), Image.BILINEAR, box=box)
                frame.paste(im, (bx0 + u0, by0 + v0))
                assets.patches[key] = (im, u0, v0)
            else:
                assets.patches[key] = (None, 0, 0)
            return
        patch = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        u0, u1 = max(0, math.ceil(-c / a)), min(pw, math.floor((src.width - c) / a))
        v0, v1 = max(0, math.ceil(-f / e)), min(ph, math.floor((src.height - f) / e))
        if u1 > u0 and v1 > v0:
            box = (max(0.0, a * u0 + c), max(0.0, e * v0 + f), min(float(src.width), a * u1 + c), min(float(src.height), e * v1 + f))
            patch.paste(src.resize((u1 - u0, v1 - v0), Image.BILINEAR, box=box), (u0, v0))
    else:
        patch = src.transform((bx1 - bx0, by1 - by0), Image.AFFINE, (a, b, c, d, e, f), resample=Image.BILINEAR)
    if hit is None:
        if op["blur"] > 0.3:
            patch = patch.filter(ImageFilter.GaussianBlur(op["blur"]))
        if op["opacity"] < 0.999:
            al = patch.getchannel("A").point(lambda v, o=op["opacity"]: int(v * o))
            patch.putalpha(al)
        assets.patches[key] = patch
    blend = op.get("blend", "normal")
    if blend == "normal":
        frame.alpha_composite(patch, (bx0, by0))
        return
    box = (bx0, by0, bx1, by1)
    region = frame.crop(box).convert("RGB")
    alpha = patch.getchannel("A")
    if blend == "screen":
        prem = Image.composite(patch.convert("RGB"), Image.new("RGB", patch.size, 0), alpha)
        out = ImageChops.screen(region, prem)
    else:  # multiply
        tinted = Image.composite(patch.convert("RGB"), Image.new("RGB", patch.size, (255, 255, 255)), alpha)
        out = ImageChops.multiply(region, tinted)
    frame.paste(out.convert("RGBA"), box)


def draw_image_op(frame, op, assets):
    if op.get("tile"):
        src = assets.image(op["asset"])
        w = op["w"]
        if w <= 1:
            return
        fx = op["offset_x"] - math.floor(op["offset_x"])
        left = op["x"] - op["anchor"][0] * w + fx * w
        while left > 0:
            left -= w
        W = frame.size[0]
        x = left
        while x < W:
            _draw_op(frame, dict(op, w=w + 1), assets, x=x + op["anchor"][0] * w, rot=0.0, offx=0.0)
            x += w
        return
    _draw_op(frame, op, assets)


_SAT = np.array([0.213, 0.715, 0.072], np.float32)


def apply_grade(frame_rgb, grade):
    """Saturation (Rec.709 luma mix, one 3x3 matrix) and tint, done as Pillow integer ops: ~5x faster than float32 numpy."""
    s = grade.get("saturation", 1.0)
    tint, to = grade.get("tint"), grade.get("tint_opacity", 0.0)
    if (s is None or s == 1.0) and not (tint and to):
        return frame_rgb
    im = frame_rgb
    if s is not None and s != 1.0:
        m = (0.213 + 0.787 * s, 0.715 - 0.715 * s, 0.072 - 0.072 * s, 0,
             0.213 - 0.213 * s, 0.715 + 0.285 * s, 0.072 - 0.072 * s, 0,
             0.213 - 0.213 * s, 0.715 - 0.715 * s, 0.072 + 0.928 * s, 0)
        im = im.convert("RGB", m)
    if tint and to:
        k = [1 - to + to * int(tint[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        im = Image.merge("RGB", [ch.point([min(255, int(v * kk + 0.5)) for v in range(256)]) for ch, kk in zip(im.split(), k)])
    return im


def _hex(c, alpha=255):
    c = c.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), alpha)


def wrap_lines(font, text, max_w):
    words = str(text).split()
    lines, line = [], ""
    for wd in words:
        test = (line + " " + wd) if line else wd
        if font.getlength(test) > max_w and line:
            lines.append(line)
            line = wd
        else:
            line = test
    if line:
        lines.append(line)
    return lines


def draw_texts(img, plan, assets):
    W, H = img.size
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    for tx in plan["texts"]:
        font = assets.font(tx.get("font", "sans"), max(6, tx["size"]), tx.get("weight"))
        a = int(255 * tx["opacity"])
        text = tx["text"]
        if tx.get("tracking"):
            text = (" " if tx["tracking"] > 0.08 else " ").join(text)
        anchor = {"center": "mm", "left": "lm", "right": "rm"}.get(tx.get("align", "center"), "mm")
        sw = int(round((tx.get("stroke") or 0.0) * tx["size"]))
        if sw > 0:
            d.text((tx["x"], tx["y"]), text, font=font, fill=_hex(tx["color"], a), anchor=anchor,
                   stroke_width=sw, stroke_fill=_hex(tx.get("stroke_color") or "#000000", a))
        else:
            d.text((tx["x"], tx["y"]), text, font=font, fill=_hex(tx["color"], a), anchor=anchor)
    s = plan.get("subtitle")
    if s:
        size = s["size"] * W
        font = assets.font("sans", max(8, size))
        lines = wrap_lines(font, s["text"], s["max_width"] * W)
        lh = size * 1.28
        y = s["y"] * H - (len(lines) - 1) * lh / 2
        a = int(255 * s["opacity"])
        # soft scrim so subtitles stay readable over light art (paper, maps, sky)
        tw = max(d.textlength(ln, font=font) for ln in lines)
        d.rectangle([W / 2 - tw / 2 - size * 0.6, y - lh / 2 - size * 0.25, W / 2 + tw / 2 + size * 0.6,
                     y - lh / 2 - size * 0.25 + lh * len(lines) + size * 0.5], fill=(0, 0, 0, int(a * 0.34)))
        for ln in lines:
            d.text((W / 2 + size * 0.05, y + size * 0.07), ln, font=font, fill=(0, 0, 0, int(a * 0.55)), anchor="mm")
            d.text((W / 2, y), ln, font=font, fill=_hex(s["color"], a), anchor="mm")
            y += lh
    img = img.convert("RGBA")
    img.alpha_composite(overlay)
    return img.convert("RGB")


def draw_scene_plan(plan, W, H, assets):
    frame = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    for op in plan["images"]:
        if op.get('kind') == 'trail':
            ImageDraw.Draw(frame).line(list(map(tuple, op['points'])), fill=op['color'], width=max(1, round(op['w'])), joint='curve')
            continue
        draw_image_op(frame, op, assets)
    rgb = apply_grade(frame.convert("RGB"), plan.get("grade") or {})
    return draw_texts(rgb, plan, assets)


def draw_frame(fp, W, H, assets):
    if not fp["scenes"]:
        return Image.new("RGB", (W, H), 0)
    if not fp.get("transition"):
        return draw_scene_plan(fp["scenes"][0], W, H, assets)
    a = np.asarray(draw_scene_plan(fp["scenes"][0], W, H, assets), np.float32)
    b = np.asarray(draw_scene_plan(fp["scenes"][1], W, H, assets), np.float32)
    tr = fp["transition"]
    p = tr["progress"]
    typ = tr.get("render_as") or tr["type"]
    if typ == "dissolve":
        out = a + (b - a) * p
    elif typ in ("dip", "light_fade"):
        col = np.array(_hex(tr.get("color") or ("#f3e6c8" if typ == "light_fade" else "#000000"))[:3], np.float32)
        base, k = (a, p * 2) if p < 0.5 else (b, (1 - p) * 2)
        out = base + (col - base) * k
    else:
        if not tr.get("mask"):
            out = a if p < 0.5 else b
        else:
            m = assets.mask(tr["mask"], W, H)
            if tr.get('direction') == 'left':
                m = m[:, ::-1]
            sft = max(1e-3, tr.get("softness", 0.15))
            al = np.clip((p * (1 + sft) - m) / sft, 0, 1)[..., None]
            out = a + (b - a) * al
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")
