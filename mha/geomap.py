"""Geographic maps for any story: land from OpenStreetMap polygons (data/geo/*.geojson, ODbL), Mercator, north up,
fitted to the places of the scene in the 9:16 frame. Used by the route_map and myth_map shot recipes.

  place(name_or_dict)            -> {"name", "lat", "lon"} or None (built-in gazetteer for common ports / regions)
  build(places, sea_route=True)  -> Map: base image asset, frame position of every place, a sea route between them
  Map.xy(lon, lat)               -> frame px

Everything rendered is cached under assets/scenes/geomap/<hash>_*.png (same places -> same files, no re-render).
A ship route never crosses land: it is searched on a coarse grid of the land mask (A*), then smoothed.
"""
import hashlib
import heapq
import json
import math
import os

from .library import ASSETS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEO = os.path.join(ROOT, "data", "geo", "north_atlantic_lands_osm.geojson")
GEO_WORLD = os.path.join(ROOT, "data", "geo", "world_land_ne50m.geojson")   # Natural Earth 50m (public domain)
ATLANTIC = (-100.0, 60.0, -45.0, 80.0)   # lon/lat box the OSM file covers well; a map reaching outside it uses the world file
OUT_REL = "scenes/geomap/"
W, H = 1080, 1920
FONT = os.path.join(ASSETS, "fonts", "Montserrat-VF.ttf")

SEA_TOP, SEA_LOW = (34, 52, 70), (18, 29, 42)
LAND, LAND_D, INK = (201, 180, 140), (168, 147, 108), (34, 26, 20)
GRID = (127, 151, 173, 60)

# name (lower case, also matched inside longer names) -> (lat, lon). Ports first; a country means its main port.
GAZETTEER = {
    "new york": (40.70, -74.01), "baltimore": (39.29, -76.61), "boston": (42.36, -71.05), "philadelphia": (39.95, -75.14),
    "norfolk": (36.85, -76.29), "miami": (25.76, -80.19), "bermuda": (32.30, -64.78), "san juan": (18.47, -66.11),
    "puerto rico": (18.47, -66.11), "barbados": (13.10, -59.62), "bahama": (25.05, -77.35), "nassau": (25.05, -77.35),
    "havana": (23.14, -82.36), "kuba": (23.14, -82.36), "cuba": (23.14, -82.36), "jamaika": (17.97, -76.79),
    "rio de janeiro": (-22.90, -43.17), "rio": (-22.90, -43.17), "salvador": (-12.97, -38.51), "bahia": (-12.97, -38.51),
    "brasil": (-22.90, -43.17), "brazil": (-22.90, -43.17), "buenos aires": (-34.60, -58.37), "montevideo": (-34.90, -56.16),
    "halifax": (44.65, -63.57), "newfoundland": (47.56, -52.71), "quebec": (46.81, -71.21),
    "liverpool": (53.41, -2.99), "southampton": (50.90, -1.40), "london": (51.50, -0.12), "plymouth": (50.37, -4.14),
    "queenstown": (51.85, -8.29), "cobh": (51.85, -8.29), "le havre": (49.49, 0.11), "cherbourg": (49.64, -1.62),
    "lisbon": (38.71, -9.14), "lisabon": (38.71, -9.14), "gibraltar": (36.14, -5.35), "genoa": (44.41, 8.93),
    "genova": (44.41, 8.93), "marseille": (43.30, 5.37), "napoli": (40.84, 14.25), "naples": (40.84, 14.25),
    "azores": (37.74, -25.67), "azore": (37.74, -25.67), "santa maria": (36.97, -25.10), "madeira": (32.65, -16.91),
    "kanari": (28.12, -15.43), "canary": (28.12, -15.43), "cape verde": (14.92, -23.51), "tanjung verde": (14.92, -23.51),
    "dakar": (14.69, -17.44), "lagos": (6.45, 3.39), "cape town": (-33.92, 18.42), "tanjung harapan": (-34.36, 18.47),
    "reykjavik": (64.15, -21.94), "islandia": (64.15, -21.94), "greenland": (64.18, -51.72), "oslo": (59.91, 10.75),
    "bergen": (60.39, 5.32), "hamburg": (53.55, 9.99), "rotterdam": (51.92, 4.48), "antwerp": (51.22, 4.40),
    "kopenhagen": (55.68, 12.57), "copenhagen": (55.68, 12.57),
    "new orleans": (29.95, -90.07), "galveston": (29.30, -94.80), "panama": (8.95, -79.55), "colon": (9.36, -79.90),
    "sydney": (-33.86, 151.21), "honolulu": (21.31, -157.86), "san francisco": (37.80, -122.42), "tokyo": (35.65, 139.84),
    "yokohama": (35.44, 139.64), "singapura": (1.26, 103.84), "singapore": (1.26, 103.84), "jakarta": (-6.10, 106.88),
    "batavia": (-6.10, 106.88), "surabaya": (-7.20, 112.73), "makassar": (-5.13, 119.41), "hong kong": (22.29, 114.17),
    "manila": (14.59, 120.97), "bombay": (18.94, 72.84), "mumbai": (18.94, 72.84), "colombo": (6.94, 79.84),
    "aden": (12.79, 44.98), "suez": (29.97, 32.55), "port said": (31.26, 32.30), "alexandria": (31.20, 29.92),
    "lae": (-6.73, 147.00), "howland": (0.81, -176.62),
    "hampton roads": (36.95, -76.33), "diamond shoals": (35.15, -75.30), "cape hatteras": (35.22, -75.53),
    "tanjung hatteras": (35.22, -75.53), "cape lookout": (34.58, -76.53), "outer banks": (35.56, -75.47),
    "chesapeake": (37.00, -76.10), "charleston": (32.78, -79.93), "savannah": (32.08, -81.09), "portland": (43.66, -70.25),
}


def place(p):
    """A place from the LLM ({"name", "lat", "lon"}) or just a name looked up in the gazetteer."""
    if isinstance(p, dict):
        name = (p.get("name") or "").strip()
        try:
            lat, lon = float(p["lat"]), float(p["lon"])
            if -85 < lat < 85 and -180 <= lon <= 180:
                return dict(p, name=name, lat=lat, lon=lon)
        except (KeyError, TypeError, ValueError):
            pass
        hit = lookup(name)
        return dict(p, name=name, lat=hit[0], lon=hit[1]) if hit else None
    hit = lookup(str(p))
    return {"name": str(p), "lat": hit[0], "lon": hit[1]} if hit else None


def lookup(name):
    n = (name or "").lower()
    for k in sorted(GAZETTEER, key=len, reverse=True):  # longest key first: "rio de janeiro" before "rio"
        if len(k) <= 3:
            if any(w == k for w in n.replace(",", " ").split()):
                return GAZETTEER[k]
        elif k in n:
            return GAZETTEER[k]
    return None


def places_in(text):
    """Known places named in a text, in the order they are spoken (no repeats)."""
    t = " " + (text or "").lower() + " "
    found = []
    for k in sorted(GAZETTEER, key=len, reverse=True):
        i = t.find(k)
        if i < 0 or (len(k) <= 4 and not (not t[i - 1].isalnum() and not t[i + len(k)].isalnum())):
            continue
        ll = GAZETTEER[k]
        if any(abs(ll[0] - f[1][0]) < 0.5 and abs(ll[1] - f[1][1]) < 0.5 for f in found):
            continue
        if any(f[0] <= i < f[0] + len(f[2]) for f in found):  # inside a longer name already found
            continue
        found.append((i, ll, k))
    found.sort()
    return [{"name": k.title(), "lat": ll[0], "lon": ll[1], "cue": k} for _, ll, k in found]


# ------------------------------------------------------------------ projection
def merc(lat):
    lat = max(-84.0, min(84.0, lat))
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def inv_merc(m):
    return math.degrees(2 * math.atan(math.exp(m)) - math.pi / 2)


class Proj:
    """Mercator fitted so that the given lon/lat box fills `box` (fraction of the frame), centred at (cx, cy)."""

    def __init__(self, lons, lats, box=(0.78, 0.5), center=(0.5, 0.47), pad=0.18, min_span=8.0):
        lo0, lo1, la0, la1 = min(lons), max(lons), min(lats), max(lats)
        if lo1 - lo0 < min_span:
            c = (lo0 + lo1) / 2
            lo0, lo1 = c - min_span / 2, c + min_span / 2
        if la1 - la0 < min_span * 0.7:
            c = (la0 + la1) / 2
            la0, la1 = c - min_span * 0.35, c + min_span * 0.35
        dlo, m0, m1 = lo1 - lo0, merc(la0), merc(la1)
        dm = m1 - m0
        self.lon_c = (lo0 + lo1) / 2
        self.m_c = (m0 + m1) / 2
        k_w = box[0] * W / (math.radians(dlo) * (1 + 2 * pad))
        k_h = box[1] * H / (dm * (1 + 2 * pad))
        self.k = min(k_w, k_h)
        self.cx, self.cy = center[0] * W, center[1] * H

    def xy(self, lon, lat):
        return (self.cx + self.k * math.radians(lon - self.lon_c), self.cy - self.k * (merc(lat) - self.m_c))

    def ll(self, x, y):
        return (self.lon_c + math.degrees((x - self.cx) / self.k), inv_merc(self.m_c - (y - self.cy) / self.k))

    def view(self):
        (lo0, la1), (lo1, la0) = self.ll(0, 0), self.ll(W, H)
        return lo0, lo1, la0, la1


_POLYS = None
_WORLD = None


def _load(path):
    with open(path, encoding="utf-8") as f:
        feats = json.load(f)["features"]
    polys = []
    for ft in feats:
        g = ft["geometry"]
        for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
            ring = poly[0]
            xs, ys = [p[0] for p in ring], [p[1] for p in ring]
            if max(ys) < -60:   # Antarctica: a big beige slab that only crowds a story map
                continue
            polys.append(((min(xs), max(xs), min(ys), max(ys)), ring))
    return polys


def _polys(view=None):
    """Land polygons for the map: the detailed Atlantic file, or the world file when the view leaves its box."""
    global _POLYS, _WORLD
    if view and (view[0] < ATLANTIC[0] or view[1] > ATLANTIC[1] or view[2] < ATLANTIC[2] or view[3] > ATLANTIC[3]):
        if _WORLD is None:
            _WORLD = _load(GEO_WORLD)
        return _WORLD
    if _POLYS is None:
        _POLYS = _load(GEO)
    return _POLYS


def land_mask(proj, ss=1):
    """Land as an L image (255 = land) at ss x frame size."""
    from PIL import Image, ImageDraw
    lo0, lo1, la0, la1 = proj.view()
    m = Image.new("L", (W * ss, H * ss), 0)
    d = ImageDraw.Draw(m)
    polys = _polys((lo0, lo1, la0, la1))
    for off in (0.0, 360.0, -360.0):   # a map across the date line (lon > 180) shows the land wrapped around
        for (x0, x1, y0, y1), ring in polys:
            if x1 + off < lo0 - 1 or x0 + off > lo1 + 1 or y1 < la0 - 1 or y0 > la1 + 1:
                continue
            pts = [proj.xy(lon + off, lat) for lon, lat in ring]
            if len(pts) > 2:
                d.polygon([(x * ss, y * ss) for x, y in pts], fill=255)
    return m


# ------------------------------------------------------------------ sea route
CELL = 12
MIN_SPAN = 3.0   # degrees: a short coastal voyage is shown close up (a few hundred km), not on half an ocean


def _sea_grid(proj):
    from PIL import ImageFilter
    m = land_mask(proj).filter(ImageFilter.MaxFilter(9))  # keep the route a little off the coast
    gw, gh = W // CELL, H // CELL
    small = m.resize((gw, gh))
    px = small.load()
    return gw, gh, [[px[x, y] > 40 for x in range(gw)] for y in range(gh)]


def _nearest_sea(grid, gw, gh, c):
    x0, y0 = c
    for r in range(0, 40):
        best = None
        for y in range(y0 - r, y0 + r + 1):
            for x in range(x0 - r, x0 + r + 1):
                if 0 <= x < gw and 0 <= y < gh and not grid[y][x] and max(abs(x - x0), abs(y - y0)) == r:
                    dd = (x - x0) ** 2 + (y - y0) ** 2
                    if best is None or dd < best[0]:
                        best = (dd, (x, y))
        if best:
            return best[1]
    return c


def _astar(grid, gw, gh, a, b, strict=False):
    openq = [(0.0, a)]
    g = {a: 0.0}
    came = {}
    steps = [(1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]
    while openq:
        _, cur = heapq.heappop(openq)
        if cur == b:
            path = [cur]
            while cur in came:
                cur = came[cur]
                path.append(cur)
            return path[::-1]
        for dx, dy, c in steps:
            n = (cur[0] + dx, cur[1] + dy)
            if not (0 <= n[0] < gw and 0 <= n[1] < gh) or grid[n[1]][n[0]]:
                continue
            if strict and dx and dy and (grid[cur[1]][n[0]] or grid[n[1]][cur[0]]):
                continue
            ng = g[cur] + c
            if ng < g.get(n, 1e18):
                g[n] = ng
                came[n] = cur
                heapq.heappush(openq, (ng + math.hypot(b[0] - n[0], b[1] - n[1]), n))
    return None


def _visible(grid, a, b):
    n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) * 2) + 1
    for i in range(n + 1):
        x = a[0] + (b[0] - a[0]) * i / n
        y = a[1] + (b[1] - a[1]) * i / n
        if grid[int(round(y))][int(round(x))]:
            return False
    return True


def coast_clear(mask, pts, radius):
    """Check the entire swept hull, including between vertices and around bends."""
    from PIL import Image, ImageDraw, ImageChops
    footprint = Image.new('L', mask.size)
    draw = ImageDraw.Draw(footprint)
    draw.line(list(map(tuple, pts)), fill=255, width=2*radius+1, joint='curve')
    for x,y in (pts[0],pts[-1]):
        draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill=255)
    return ImageChops.multiply(mask,footprint).getbbox() is None


def water_grid(proj, radius):
    import numpy as np
    mask = land_mask(proj)
    # Integral image: reject a cell if its neighbourhood contains even one land pixel.
    pad = radius + CELL
    a = np.pad(np.asarray(mask)>0, pad, constant_values=True).cumsum(0,dtype=np.int32).cumsum(1,dtype=np.int32)
    y,x = np.mgrid[CELL//2:H:CELL,CELL//2:W:CELL]
    hi = 2*pad
    grid = ((a[y+hi,x+hi]-a[y,x+hi]-a[y+hi,x]+a[y,x])>0).tolist()
    return mask, grid


class NoPassage(ValueError):
    pass


def voyage(proj, places, width):
    """Use a smaller symbol in narrow channels, never relax clearance for a given symbol."""
    for size in (width, width*.75, width*.5, width*.33, 14):
        try:
            return offshore(proj, places, math.ceil(size*.55)), size
        except NoPassage:
            if size == 14:
                raise


def offshore(proj, places, radius):
    """Route on the final map, leaving space for the icon. Never snap back onto a city."""
    mask,grid = water_grid(proj,radius)
    gw,gh = W//CELL,H//CELL
    ports = []
    for p in places:
        px,py = proj.xy(p['lon'],p['lat'])
        cell = _nearest_sea(grid,gw,gh,(int(px//CELL),int(py//CELL)))
        if not (0<=cell[0]<gw and 0<=cell[1]<gh) or grid[cell[1]][cell[0]]:
            raise NoPassage('MAP02: tidak ada perairan aman dekat pelabuhan')
        ports.append(cell)
    legs = []
    for src,dst in zip(ports,ports[1:]):
        path = _astar(grid,gw,gh,src,dst,strict=True)
        if not path or len(path)<2:
            raise NoPassage('MAP02: jalur laut terputus atau pelabuhan berimpit')
        for cells in (_pull(grid,path),path):
            pts = [((x+.5)*CELL,(y+.5)*CELL) for x,y in cells]
            for n in range(3,-1,-1):
                smooth = _chaikin(pts,n)
                if coast_clear(mask,smooth,radius):
                    break
            else:
                continue
            legs.append(smooth)
            break
        else:
            raise NoPassage('MAP02: lambung kapal memotong daratan')
    return legs


def anchorage(proj, x, y):
    """Find a sheltered point and a clear approach for a small rescue craft."""
    mask,grid = water_grid(proj,52)
    cx,cy = _nearest_sea(grid,W//CELL,H//CELL,(int(x//CELL),int(y//CELL)))
    if grid[cy][cx]:
        return None, None
    pt = ((cx+.5)*CELL,(cy+.5)*CELL)
    for i in range(16):
        angle = math.pi+i*math.pi/8
        src = (pt[0]+226*math.cos(angle),pt[1]+226*math.sin(angle))
        if 60<src[0]<W-60 and 60<src[1]<H-60 and coast_clear(mask,[src,pt],54):
            return pt,src
    return pt,None


def land_conflict(sc):
    if not sc.get('coast_projection'):
        return False
    proj = Proj([0],[0])
    proj.lon_c,proj.m_c,proj.k,proj.cx,proj.cy = sc['coast_projection']
    mask = land_mask(proj)
    return any(not coast_clear(mask,l['route']['points'],math.ceil(l['width']*W*.55))
               for l in sc['layers'] if l.get('route'))


def _pull(grid, path):
    """String pulling: keep only the turns needed to stay at sea."""
    out = [path[0]]
    i = 0
    while i < len(path) - 1:
        j = len(path) - 1
        while j > i + 1 and not _visible(grid, path[i], path[j]):
            j -= 1
        out.append(path[j])
        i = j
    return out


def _chaikin(pts, n=3):
    for _ in range(n):
        if len(pts) < 3:
            return pts
        new = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            new += [(0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]), (0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1])]
        new.append(pts[-1])
        pts = new
    return pts


def sea_leg(proj, grid_info, a_ll, b_ll):
    """lon/lat points of a sea route from a to b (straight line when no route is found)."""
    gw, gh, grid = grid_info
    pa, pb = proj.xy(*a_ll), proj.xy(*b_ll)
    ca = _nearest_sea(grid, gw, gh, (min(gw - 1, max(0, int(pa[0] // CELL))), min(gh - 1, max(0, int(pa[1] // CELL)))))
    cb = _nearest_sea(grid, gw, gh, (min(gw - 1, max(0, int(pb[0] // CELL))), min(gh - 1, max(0, int(pb[1] // CELL)))))
    path = _astar(grid, gw, gh, ca, cb)
    if not path:
        return [a_ll, b_ll]
    pts = [((x + 0.5) * CELL, (y + 0.5) * CELL) for x, y in _pull(grid, path)]
    pts = [pa] + pts[1:-1] + [pb]
    return [proj.ll(x, y) for x, y in _chaikin(pts)]


# ------------------------------------------------------------------ the map
class Map:
    def __init__(self, key, proj, base, legs):
        self.key, self.proj, self.base, self.legs = key, proj, base, legs

    def xy(self, lon, lat):
        return self.proj.xy(lon, lat)


def _key(places, extra):
    s = json.dumps([[round(p["lat"], 3), round(p["lon"], 3)] for p in places] + [extra], sort_keys=True)
    return hashlib.sha1(s.encode()).hexdigest()[:10]


def build(places, sea_route=True, box=(0.8, 0.5), min_span=None):
    """Fit a map to the places; with sea_route, legs[i] = lon/lat points from place i to place i+1 at sea."""
    lons, lats = [p["lon"] for p in places], [p["lat"] for p in places]
    span = min_span or MIN_SPAN
    key = _key(places, [sea_route, box, span])
    cache = os.path.join(ASSETS, OUT_REL, key + "_legs.json")
    if os.path.exists(cache):
        with open(cache) as f:
            legs = [[tuple(q) for q in leg] for leg in json.load(f)]
    else:
        legs = []
        if sea_route and len(places) > 1:
            wide = Proj(lons, lats, box=(0.6, 0.38), pad=0.25, min_span=span)  # route search with room to go around a cape
            gi = _sea_grid(wide)
            for a, b in zip(places, places[1:]):
                legs.append(sea_leg(wide, gi, (a["lon"], a["lat"]), (b["lon"], b["lat"])))
        else:
            legs = [[(a["lon"], a["lat"]), (b["lon"], b["lat"])] for a, b in zip(places, places[1:])]
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        with open(cache, "w") as f:
            json.dump(legs, f)
    all_ll = [q for leg in legs for q in leg] + [(p["lon"], p["lat"]) for p in places]
    proj = Proj([q[0] for q in all_ll], [q[1] for q in all_ll], box=box, min_span=span)
    base = OUT_REL + key + "_base.png"
    if not os.path.exists(os.path.join(ASSETS, base)):
        _render_base(proj, os.path.join(ASSETS, base))
    return Map(key, proj, base, legs)


def _render_base(proj, path):
    from PIL import Image, ImageDraw, ImageFilter
    ss = 2
    im = Image.new("RGBA", (W * ss, H * ss))
    d = ImageDraw.Draw(im)
    for y in range(H * ss):
        u = y / (H * ss)
        d.line([(0, y), (W * ss, y)], fill=tuple(int(a + (b - a) * u) for a, b in zip(SEA_TOP, SEA_LOW)) + (255,))
    lo0, lo1, la0, la1 = proj.view()
    step = 10 if lo1 - lo0 > 25 else 5
    grid = Image.new("RGBA", im.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for lat in range(int(la0 // step) * step, int(la1) + step, step):
        y = proj.xy(0, lat)[1] * ss
        gd.line([(0, y), (W * ss, y)], fill=GRID, width=2)
    for lon in range(int(lo0 // step) * step, int(lo1) + step, step):
        x = proj.xy(lon, 0)[0] * ss
        gd.line([(x, 0), (x, H * ss)], fill=GRID, width=2)
    im = Image.alpha_composite(im, grid)
    land = land_mask(proj, ss)
    ring = land.filter(ImageFilter.MaxFilter(5))
    ink = Image.new("RGBA", im.size, INK + (0,))
    ink.putalpha(ring)
    im = Image.alpha_composite(im, ink)
    fill = Image.new("RGBA", im.size, LAND + (0,))
    fill.putalpha(land)
    im = Image.alpha_composite(im, fill)
    shade = land.filter(ImageFilter.GaussianBlur(16))
    sh = Image.new("RGBA", im.size, LAND_D + (0,))
    sh.putalpha(Image.composite(Image.eval(shade, lambda v: 255 - v), Image.new("L", land.size, 0), land))
    im = Image.alpha_composite(im, sh)
    im = im.resize((W, H), Image.LANCZOS)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path, optimize=True)


# ------------------------------------------------------------------ small images for the animation
def line_pieces(key, pts, color=(242, 196, 107), width=7, dashed=False, piece=34.0, tag="t"):
    """A polyline (frame px) cut into short pieces, each saved as a small image: (asset, centre, length so far).
    Revealed one after the other, they draw the line as the ship moves."""
    from PIL import Image, ImageDraw
    dense = []
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 3))
        dense += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n)]
    dense.append(pts[-1])
    out, run, acc, s_at = [], [dense[0]], 0.0, 0.0
    total = 0.0
    chunks = []
    for a, b in zip(dense, dense[1:]):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        run.append(b)
        acc += L
        total += L
        if acc >= piece:
            chunks.append((run, s_at))
            run, s_at, acc = [b], total, 0.0
    if len(run) > 1:
        chunks.append((run, s_at))
    for k, (run, s0) in enumerate(chunks):
        if dashed and k % 2:
            continue
        pad = width + 6
        x0, y0 = min(p[0] for p in run) - pad, min(p[1] for p in run) - pad
        x1, y1 = max(p[0] for p in run) + pad, max(p[1] for p in run) + pad
        rel = OUT_REL + "%s_%s%d.png" % (key, tag, k)
        full = os.path.join(ASSETS, rel)
        if not os.path.exists(full):
            ss = 3
            im = Image.new("RGBA", (int((x1 - x0) * ss) + 1, int((y1 - y0) * ss) + 1), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            loc = [((x - x0) * ss, (y - y0) * ss) for x, y in run]
            # ink edge without end caps (a cap would show as a dark notch where two pieces meet); round caps on the colour
            for w, col, caps in ((width + 3.5, INK + (255,), dashed), (width, tuple(color) + (255,), True)):
                d.line(loc, fill=col, width=int(w * ss), joint="curve")
                r = w * ss / 2
                for x, y in ((loc[0], loc[-1]) if caps else ()):
                    d.ellipse([x - r, y - r, x + r, y + r], fill=col)
            im = im.resize((max(1, int(x1 - x0)), max(1, int(y1 - y0))), Image.LANCZOS)
            im.save(full)
        out.append((rel, ((x0 + x1) / 2, (y0 + y1) / 2), (x1 - x0), s0))
    return out, total


def polyline_px(m, leg):
    return [m.xy(lon, lat) for lon, lat in leg]


def ship_icon(facing_left, kind=None):
    """Small ship silhouette (steamer / sailing ship neutral), facing the direction of travel."""
    from PIL import Image, ImageDraw
    rel = OUT_REL + ("ship_l.png" if facing_left else "ship_r.png")
    if kind in ('steam', 'sail'):
        rel = OUT_REL + 'nav_' + kind + '.png'
    full = os.path.join(ASSETS, rel)
    if not os.path.exists(full):
        ss = 4
        w, h = 120, 76
        im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        S = lambda pts: [(x * ss, y * ss) for x, y in pts]  # noqa: E731
        glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([10 * ss, 40 * ss, 110 * ss, 74 * ss], fill=(242, 196, 107, 70))
        im = Image.alpha_composite(im, glow)
        d = ImageDraw.Draw(im)
        hull = [(14, 46), (106, 46), (96, 62), (24, 62)]
        house = [(40, 34), (80, 34), (80, 46), (40, 46)]
        funnel = [(56, 20), (66, 20), (66, 34), (56, 34)]
        mast = [(30, 14), (32, 14), (32, 46), (30, 46)]
        mast2 = [(88, 18), (90, 18), (90, 46), (88, 46)]
        for poly, col in ((hull, (238, 226, 200)), (house, (238, 226, 200)), (funnel, (217, 71, 47)), (mast, (238, 226, 200)),
                          (mast2, (238, 226, 200))):
            d.polygon(S(poly), fill=col + (255,), outline=INK + (255,), width=2 * ss)
        if kind in ('steam', 'sail'):
            # Top view: bow points along +X; centre stays on the track at every heading.
            im = Image.new('RGBA', im.size)
            d = ImageDraw.Draw(im)
            d.polygon(S([(5,18),(77,14),(99,23),(117,38),(99,53),(77,62),(5,58)]),
                      fill='#f9e6b7', outline='#152536', width=4*ss)
            if kind == 'steam':
                d.rectangle(S([(20,26),(82,50)]), fill='#213c4b')
                for x in (38,64):
                    d.ellipse(S([(x-8,30),(x+8,46)]), fill='#dc6942', outline='#fff1cc', width=2*ss)
            else:
                for x in (22,56):
                    d.polygon(S([(x,3),(x+30,38),(x,73),(x+6,38)]), fill='#fffaf0', outline='#182e40', width=3*ss)
        im = im.resize((w, h), Image.LANCZOS)
        if facing_left:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        im.save(full)
    return rel


def marker(kind):
    """Round place marker: 'stop' (warm disc), 'end' (light disc), 'lost' (red ring with '?')."""
    from PIL import Image, ImageDraw, ImageFont
    rel = OUT_REL + "marker_%s.png" % kind
    full = os.path.join(ASSETS, rel)
    if not os.path.exists(full):
        ss, s = 4, 72
        im = Image.new("RGBA", (s * ss, s * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        c = s * ss / 2
        if kind == "aground":   # stranded here: red ring with a cross
            for r, col, wd in ((28, INK, 9), (28, (224, 83, 58), 5)):
                d.ellipse([c - r * ss, c - r * ss, c + r * ss, c + r * ss], outline=col + (255,), width=wd * ss)
            for a, b in (((c - 18 * ss, c - 18 * ss), (c + 18 * ss, c + 18 * ss)), ((c - 18 * ss, c + 18 * ss), (c + 18 * ss, c - 18 * ss))):
                d.line([a, b], fill=INK + (255,), width=9 * ss)
                d.line([a, b], fill=(224, 83, 58, 255), width=5 * ss)
        elif kind == "lost":
            for r, col in ((30, INK), (27, (224, 83, 58))):
                d.ellipse([c - r * ss, c - r * ss, c + r * ss, c + r * ss], outline=col + (255,), width=(8 if col == INK else 5) * ss)
            f = ImageFont.truetype(FONT, 30 * ss)
            try:
                f.set_variation_by_axes([800])
            except Exception:
                pass
            d.text((c, c + ss), "?", font=f, fill=(255, 214, 160, 255), anchor="mm", stroke_width=2 * ss, stroke_fill=INK + (255,))
        else:
            col = (242, 196, 107) if kind == "stop" else (232, 220, 192)
            r = 15
            d.ellipse([c - (r + 4) * ss, c - (r + 4) * ss, c + (r + 4) * ss, c + (r + 4) * ss], fill=INK + (255,))
            d.ellipse([c - r * ss, c - r * ss, c + r * ss, c + r * ss], fill=col + (255,))
            d.ellipse([c - 5 * ss, c - 5 * ss, c + 5 * ss, c + 5 * ss], fill=INK + (255,))
        im = im.resize((s, s), Image.LANCZOS)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        im.save(full)
    return rel


def area(key, pts, color=(224, 83, 58), alpha=60):
    """Filled polygon (frame px) over the whole frame, for a region such as a myth's triangle."""
    from PIL import Image, ImageDraw
    rel = OUT_REL + "%s_area.png" % key
    full = os.path.join(ASSETS, rel)
    if not os.path.exists(full):
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(im).polygon(pts, fill=tuple(color) + (alpha,))
        im.save(full)
    return rel


def person_icon():
    """Small light person marker for a map (head + shoulders), readable on the dark sea."""
    from PIL import Image, ImageDraw
    rel = OUT_REL + "person.png"
    full = os.path.join(ASSETS, rel)
    if not os.path.exists(full):
        ss, w, h = 4, 34, 46
        im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        S = lambda *v: [x * ss for x in v]  # noqa: E731
        d.ellipse(S(9, 2, 25, 18), fill=INK + (255,))
        d.rounded_rectangle(S(3, 18, 31, 45), radius=10 * ss, fill=INK + (255,))
        d.ellipse(S(11, 4, 23, 16), fill=(238, 226, 200, 255))
        d.rounded_rectangle(S(5, 20, 29, 43), radius=9 * ss, fill=(238, 226, 200, 255))
        im.resize((w, h), Image.LANCZOS).save(full)
    return rel


def lifeboat_icon():
    """Small rowing boat for a map (seen from the side)."""
    from PIL import Image, ImageDraw
    rel = OUT_REL + "lifeboat.png"
    full = os.path.join(ASSETS, rel)
    if not os.path.exists(full):
        ss, w, h = 4, 70, 34
        im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        S = lambda pts: [(x * ss, y * ss) for x, y in pts]  # noqa: E731
        d.polygon(S([(2, 14), (68, 14), (56, 31), (14, 31)]), fill=INK + (255,))
        d.polygon(S([(6, 16), (64, 16), (54, 28), (16, 28)]), fill=(238, 226, 200, 255))
        for x in (24, 35, 46):
            d.ellipse([(x - 4) * ss, 4 * ss, (x + 4) * ss, 12 * ss], fill=INK + (255,))   # heads of the people rowing
        d.line(S([(20, 20), (4, 33)]), fill=INK + (255,), width=3 * ss)
        im.resize((w, h), Image.LANCZOS).save(full)
    return rel
