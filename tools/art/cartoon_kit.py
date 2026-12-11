"""Small drawing kit for cartoon 2D illustration with PIL (shared by the 3/4 key-frame art).

  smooth(points)            Catmull-Rom curve through key points (a repeated point = a corner)
  Pen.shape(...)            filled shape with automatic cel shadow / rim light that follow the form
                            (shape minus itself shifted toward / away from the light) and an ink
                            outline whose weight varies with the edge direction (thin toward the
                            light, heavy on the shadow side)
  Pen.stroke(...)           tapered ink line (fold lines, details)
  Pen.soft(...)             soft translucent shape (contact / cast shadows, glows)

All coordinates are final-image pixels; drawing happens at SS x supersampling.
"""
import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter

SS = 3
LIGHT = (0.62, -0.78)  # direction toward the key light (right, up)
INK = (34, 22, 16, 255)


def rgb(h, a=255):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (a,)


def smooth(pts, closed=True, n=10):
    """Catmull-Rom spline through pts. Repeating a point makes a sharp corner."""
    if len(pts) < 3:
        return list(pts)
    P = list(pts)
    m = len(P)
    out = []
    rng = range(m) if closed else range(m - 1)
    for i in rng:
        p0 = P[(i - 1) % m] if closed else P[max(i - 1, 0)]
        p1 = P[i]
        p2 = P[(i + 1) % m] if closed else P[i + 1]
        p3 = P[(i + 2) % m] if closed else P[min(i + 2, m - 1)]
        if p1 == p2:
            continue
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    if not closed:
        out.append(P[-1])
    return out


def _area(pts):
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))


class Pen:
    def __init__(self, w, h, ox=0, oy=0):
        """Canvas of w x h px whose top-left sits at frame position (ox, oy); draw in frame coordinates."""
        self.w, self.h = w, h
        self.ox, self.oy = ox, oy
        self.img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))

    def S(self, pts):
        return [((x - self.ox) * SS, (y - self.oy) * SS) for x, y in pts]

    def _mask(self, pts):
        m = Image.new("L", self.img.size, 0)
        ImageDraw.Draw(m).polygon(self.S(pts), fill=255)
        return m

    def _paint(self, mask, color):
        lay = Image.new("RGBA", self.img.size, color[:3] + (0,))
        a = mask if len(color) < 4 or color[3] == 255 else mask.point(lambda v: v * color[3] // 255)
        lay.putalpha(a)
        self.img = Image.alpha_composite(self.img, lay)

    def outline(self, pts, wmin=2.5, wmax=7.0, closed=True, color=INK):
        """Ink line with weight from the edge normal vs the light (heavier on the shadow side)."""
        if len(pts) < 2:
            return
        d = ImageDraw.Draw(self.img)
        sgn = 1.0 if _area(pts) > 0 else -1.0
        segs = list(zip(pts, pts[1:] + ([pts[0]] if closed else [])))
        ws = []
        for (x0, y0), (x1, y1) in segs:
            dx, dy = x1 - x0, y1 - y0
            L = math.hypot(dx, dy) or 1.0
            nx, ny = (dy / L) * sgn, (-dx / L) * sgn  # outward normal (y down)
            lit = max(0.0, -(nx * LIGHT[0] + ny * LIGHT[1]))
            ws.append(wmin + (wmax - wmin) * lit)  # lit = how much the edge faces away from the light
        for i, ((x0, y0), (x1, y1)) in enumerate(segs):
            w = ws[i] * SS
            (a0, b0), (a1, b1) = self.S([(x0, y0), (x1, y1)])
            d.line([(a0, b0), (a1, b1)], fill=color, width=max(1, int(round(w))))
            r = w / 2
            d.ellipse([a1 - r, b1 - r, a1 + r, b1 + r], fill=color)

    def shape(self, pts, fill, shade=None, light=None, sd=(-14, 12), ld=(6, -6), ink=(2.5, 7.0), smooth_pts=True):
        """Filled form. sd/ld: offsets (px) used to carve the cel shadow (away from the light) and rim light."""
        poly = smooth(pts) if smooth_pts else list(pts)
        m = self._mask(poly)
        self._paint(m, fill)
        if shade:
            sh = ImageChops.subtract(m, ImageChops.offset(m, -sd[0] * SS, -sd[1] * SS))
            self._paint(sh, shade)
        if light:
            li = ImageChops.subtract(m, ImageChops.offset(m, -ld[0] * SS, -ld[1] * SS))
            self._paint(li, light)
        if ink:
            self.outline(poly, *ink)
        return poly

    def flat(self, pts, fill, ink=None, smooth_pts=False):
        poly = smooth(pts) if smooth_pts else list(pts)
        self._paint(self._mask(poly), fill)
        if ink:
            self.outline(poly, *ink)
        return poly

    def stroke(self, pts, w0=4.0, w1=1.5, color=INK, smooth_pts=True, taper_both=True):
        line = smooth(pts, closed=False) if smooth_pts and len(pts) > 2 else list(pts)
        d = ImageDraw.Draw(self.img)
        n = len(line)
        for i in range(n - 1):
            u = i / max(1, n - 2)
            w = (w1 + (w0 - w1) * math.sin(math.pi * u)) if taper_both else (w0 + (w1 - w0) * u)
            w *= SS
            (x0, y0), (x1, y1) = line[i], line[i + 1]
            (a0, b0), (a1, b1) = self.S([(x0, y0), (x1, y1)])
            d.line([(a0, b0), (a1, b1)], fill=color, width=max(1, int(round(w))))
            r = w / 2
            d.ellipse([a1 - r, b1 - r, a1 + r, b1 + r], fill=color)

    def ellipse(self, cx, cy, rx, ry, fill, ink=None):
        d = ImageDraw.Draw(self.img)
        (a0, b0), (a1, b1) = self.S([(cx - rx, cy - ry), (cx + rx, cy + ry)])
        d.ellipse([a0, b0, a1, b1], fill=fill)
        if ink:
            pts = [(cx + rx * math.cos(a / 40 * 2 * math.pi), cy + ry * math.sin(a / 40 * 2 * math.pi)) for a in range(40)]
            self.outline(pts, *ink)

    def soft(self, pts, color, blur=12, smooth_pts=True):
        poly = smooth(pts) if smooth_pts else list(pts)
        m = self._mask(poly).filter(ImageFilter.GaussianBlur(blur * SS))
        self._paint(m, color)

    def out(self):
        return self.img.resize((self.w, self.h), Image.LANCZOS)
