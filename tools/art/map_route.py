"""Route map for Mary Celeste (beat 2): North Atlantic from OpenStreetMap land polygons, north up, Mercator.

Data: data/geo/north_atlantic_lands_osm.geojson (clipped from OpenStreetMap land polygons, ODbL 1.0;
attribution must be shown on screen: "© kontributor OpenStreetMap").

Layers (assets/scenes/map_route/, all 1080x1920 frame size unless noted):
  base.png          sea, graticule, land, coast ink, region names
  route_track.png   illustrative track New York -> last log position -> where Dei Gratia found her (solid)
  route_plan.png    the planned rest of the voyage to Genoa, never sailed (dashed)
  marker_a.png, marker_b.png, marker_found.png   small marker images (pivot = centre)
Positions of the markers / labels are exported in POINTS (frame px) for the scene builder.

Facts used (checked 2026-11-30, Wikipedia "Mary Celeste", RMG, Smithsonian): left New York 7 Nov 1872 for Genoa;
last log entry 25 Nov 1872 off Santa Maria, Azores (37°1'N 25°1'W); found by Dei Gratia 4 Dec 1872 (land time)
at 38°20'N 17°15'W. The track between those points is not known: the scene labels it "Rute ilustrasi".
Run: python3 tools/art/map_route.py
"""
import json
import math
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from cartoon_kit import INK, Pen, rgb, smooth

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "assets", "scenes", "map_route")
GEO = os.path.join(ROOT, "data", "geo", "north_atlantic_lands_osm.geojson")
W, H = 1080, 1920
LON0, LON1 = -80.0, 16.0
K = W / math.radians(LON1 - LON0)          # px per radian
LAT_C, Y_C = 36.0, 800.0                   # this latitude sits at this frame y
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_I = "/usr/share/fonts/truetype/dejavu/../liberation/LiberationSerif-Italic.ttf"


def merc(lat):
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def XY(lon, lat):
    return ((lon - LON0) / (LON1 - LON0) * W, Y_C - K * (merc(lat) - merc(LAT_C)))


PLACES = {
    "new_york": (-74.01, 40.70),
    "santa_maria": (-25.02, 37.02),      # last log entry, 25 Nov 1872
    "found": (-17.25, 38.333),           # Dei Gratia, 4 Dec 1872
    "gibraltar": (-5.6, 35.95),
    "genoa": (8.93, 44.41),
}
POINTS = {k: tuple(round(v, 1) for v in XY(*ll)) for k, ll in PLACES.items()}

SEA_TOP, SEA_LOW = (32, 48, 64), (20, 31, 44)
LAND, LAND_D, LAND_L = rgb("#c9b48c"), rgb("#a8936c"), rgb("#ddcba4")
TRACK, PLAN = rgb("#f2c46b"), rgb("#e8dcc0")


def base():
    im = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(im)
    for y in range(H):
        u = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * u) for a, b in zip(SEA_TOP, SEA_LOW)) + (255,))
    pen = Pen(W, H)
    pen.img = im.resize((W * 3, H * 3))
    for lat in range(0, 71, 10):  # graticule
        y = XY(0, lat)[1]
        if 0 < y < H:
            pen.stroke([(0, y), (W, y)], 1.4, 1.4, color=rgb("#7f97ad", 70), smooth_pts=False, taper_both=False)
    for lon in range(-80, 21, 10):
        x = XY(lon, 0)[0]
        pen.stroke([(x, 0), (x, H)], 1.4, 1.4, color=rgb("#7f97ad", 70), smooth_pts=False, taper_both=False)
    with open(GEO) as f:
        polys = json.load(f)["features"][0]["geometry"]["coordinates"]
    land = Image.new("L", (W * 3, H * 3), 0)
    ld = ImageDraw.Draw(land)
    for poly in polys:
        pts = [XY(lon, lat) for lon, lat in poly[0]]
        ld.polygon([(x * 3, y * 3) for x, y in pts], fill=255)
    # coast ink: dilate the land mask a little and keep the ring
    ring = land.filter(ImageFilter.MaxFilter(7))
    ink = Image.new("RGBA", land.size, INK[:3] + (0,))
    ink.putalpha(ring)
    pen.img = Image.alpha_composite(pen.img, ink)
    fill = Image.new("RGBA", land.size, LAND[:3] + (0,))
    fill.putalpha(land)
    pen.img = Image.alpha_composite(pen.img, fill)
    # soft inner shade along the coast so the land reads as a form, not a flat cut-out
    shade = land.filter(ImageFilter.GaussianBlur(18))
    sh = Image.new("RGBA", land.size, LAND_D[:3] + (0,))
    sh.putalpha(Image.composite(Image.eval(shade, lambda v: 255 - v), Image.new("L", land.size, 0), land))
    pen.img = Image.alpha_composite(pen.img, sh)
    im = pen.out()
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT_I, 30)
    for txt, lon, lat in (("Amerika Utara", -67, 53), ("Eropa", 4, 46.5), ("Afrika", -9, 22), ("Samudra Atlantik", -48, 27),
                          ("Azores", -27.5, 40.2)):
        x, y = XY(lon, lat)
        size = 30 if txt != "Azores" else 24
        ff = ImageFont.truetype(FONT_I, size)
        col = (88, 72, 48, 255) if txt not in ("Samudra Atlantik", "Azores") else (186, 204, 220, 255)
        d.text((x, y), txt, font=ff, fill=col, anchor="mm")
    del f
    return save(im, "base.png")


def _route(pts, color, dashed=False, width=7.0):
    pen = Pen(W, H)
    line = smooth(pts, closed=False, n=24)
    if dashed:
        acc, on, seg = 0.0, True, []
        for a, b in zip(line, line[1:]):
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            seg.append(a)
            acc += L
            if acc > (16 if on else 11):
                seg.append(b)
                if on and len(seg) > 1:
                    pen.stroke(seg, width * 0.75 + 2.5, width * 0.75 + 2.5, color=INK, smooth_pts=False, taper_both=False)
                    pen.stroke(seg, width * 0.75, width * 0.75, color=color, smooth_pts=False, taper_both=False)
                on, acc, seg = not on, 0.0, []
    else:
        pen.stroke(line, width + 3.5, width + 3.5, color=INK, smooth_pts=False, taper_both=False)
        pen.stroke(line, width, width, color=color, smooth_pts=False, taper_both=False)
    return pen.out()


def routes():
    P = POINTS
    track = [P["new_york"], XY(-62, 40.2), XY(-45, 38.9), P["santa_maria"], P["found"]]
    plan = [P["found"], XY(-11, 37.0), P["gibraltar"], XY(1.5, 37.6), XY(6.2, 41.0), P["genoa"]]
    save(_route(track, TRACK), "route_track.png")
    save(_route(plan, PLAN, dashed=True, width=5.0), "route_plan.png")


def markers():
    for name, fill, letter in (("marker_a", rgb("#f2c46b"), "A"), ("marker_b", rgb("#e8dcc0"), "B")):
        pen = Pen(64, 64)
        pen.ellipse(32, 32, 24, 24, fill, ink=(3, 4))
        im = pen.out()
        ImageDraw.Draw(im).text((32, 33), letter, font=ImageFont.truetype(FONT_B, 28), fill=(34, 22, 16, 255), anchor="mm")
        save(im, name + ".png")
    pen = Pen(96, 96)  # where she was found: a red ring with a cross, unlike the A/B discs
    pen.ellipse(48, 48, 30, 30, rgb("#d9472f", 0), ink=None)
    for r, w in ((30, 9), (30, 5)):
        pen.stroke([(48 + r * math.cos(a / 30 * 2 * math.pi), 48 + r * math.sin(a / 30 * 2 * math.pi)) for a in range(31)],
                   w, w, color=INK if w == 9 else rgb("#e0533a"), smooth_pts=False, taper_both=False)
    for a, b in (((30, 48), (66, 48)), ((48, 30), (48, 66))):
        pen.stroke([a, b], 6, 6, color=INK, smooth_pts=False, taper_both=False)
        pen.stroke([a, b], 3, 3, color=rgb("#e0533a"), smooth_pts=False, taper_both=False)
    save(pen.out(), "marker_found.png")


def save(im, name):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name)
    im.save(p, optimize=True)
    return p


if __name__ == "__main__":
    base()
    routes()
    markers()
    print(json.dumps(POINTS))
