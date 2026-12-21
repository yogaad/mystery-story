"""Storyboard -> HyperFrames project (1080x1920, 30 fps): every scene becomes a timeline of beats pinned to seconds (a -> b).

  python -m mha.hf_export <project-id>      writes projects/<id>/hf/ (index.html, compositions/sNN.html, assets/)
  then:  render with `npx hyperframes render` inside that folder.

A beat is {type, t0, t1, ...} in scene-local seconds; its time comes from the narration (the chunk that names the thing) or from an
explicit "beats" list on the scene (the LLM may pin them itself: {"type", "cue": "<word>", "for": seconds, ...}). The picture and the
timings come from the existing project (AI picture, OSM map base, recipe params, subtitle chunks, mixed audio), so nothing is redrawn
by hand: the same storyboard drives any story (ship, plane, anything that sails or flies from A to B and is lost).
"""
import copy
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys

from . import audio, export, geomap, models, recipes, store
from .library import ASSETS

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1080, 1920
CALL_WORDS = {"radio": ("radio", "sinyal", "sos", "mayday", "telegram"), "phone": ("telepon", "menelepon", "telpon", "ponsel")}
SFX_GAIN, VOICE_GAIN, SFX_MAX = 10 ** (-9 / 20), 10 ** (4 / 20), 3.0   # effects -9 dB and at most 3 s; voice +4 dB
OVERLAP = 0.8   # a scene stays on screen this long under the next one (the wipe reveals it, never black)
VALIDITY_LABEL = {"theory": "TEORI · BELUM TERBUKTI", "myth": "MITOS / FIKSI"}
KB = [[1.08, 1.2, 30, -30, 20, -10], [1.2, 1.08, -30, 30, -10, 20], [1.06, 1.18, 0, 0, 30, -20], [1.18, 1.06, 0, 0, -20, 30]]


def _chunks(sc):
    return sc["subtitles"].get("chunks") or [{"text": sc["narration"], "start": 0.3, "end": sc["duration"] - 0.4}]


def cue_t(sc, word, default=0.6):
    """Seconds (scene-local) when the narration reaches `word`."""
    if sc.get('motion_version') == 2:
        from .motion_v2 import word_time
        return word_time(_chunks(sc), word, default)
    if word:
        for c in _chunks(sc):
            if word.lower() in c["text"].lower():
                return round(c["start"] + 0.05, 2)
    return default


def _find_call(sc):
    low = sc["narration"].lower()
    for kind, words in CALL_WORDS.items():
        w = next((w for w in words if w in low), None)
        if w:
            return kind, w
    return None, None


def _call_text(sc):
    ch = _chunks(sc)
    i = next((k for k, c in enumerate(ch) if c["text"].rstrip().endswith(":")), None)
    t = ch[i + 1]["text"] if i is not None and i + 1 < len(ch) else ch[-1]["text"]
    return t.strip().rstrip(".").upper()


def _asset(src, hf):
    """Copy an asset (path relative to assets/) into the hf project and return the hf-relative path."""
    dst = os.path.join(hf, "assets", src)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst):
        shutil.copy(os.path.join(ASSETS, src), dst)
    return "assets/" + src


def _cut(pts, frac):
    L = [0.0]
    for a, b in zip(pts, pts[1:]):
        L.append(L[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    want, out = L[-1] * frac, [pts[0]]
    for k in range(1, len(pts)):
        if L[k] >= want:
            u = (want - L[k - 1]) / max(1e-6, L[k] - L[k - 1])
            out.append((pts[k - 1][0] + (pts[k][0] - pts[k - 1][0]) * u, pts[k - 1][1] + (pts[k][1] - pts[k - 1][1]) * u))
            return out
        out.append(pts[k])
    return out


def _curve(kind, a, b, n=48):
    """Polyline between two map points: a plane arcs over the globe, a car winds like a road."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / L, dx / L
    sgn = -1 if ny > 0 else 1   # an arc bulges upward on screen
    out = []
    for i in range(n + 1):
        u = i / n
        bulge = sgn * math.sin(math.pi * u) * 0.12 * L if kind == "plane" else math.sin(u * math.pi * 5) * 0.02 * L + math.sin(u * math.pi * 11) * 0.008 * L
        out.append([a[0] + dx * u + nx * bulge, a[1] + dy * u + ny * bulge])
    return out


def _route(P, kind):
    """(map, polyline px, place px) for the voyage through P by ship (sea route), plane (arc) or car (road)."""
    if kind in ("plane", "car"):
        if max(p["lon"] for p in P) - min(p["lon"] for p in P) > 180:   # a route over the date line: unwrap the western longitudes
            P = [dict(p, lon=p["lon"] + 360 if p["lon"] < 0 else p["lon"]) for p in P]
        m = geomap.build(P, sea_route=False, min_span=7.0 if kind == "car" else 12.0)
        xy = [m.xy(p["lon"], p["lat"]) for p in P]
        pts = []
        for a, b in zip(xy, xy[1:]):
            seg = _curve(kind, a, b)
            pts += seg if not pts else seg[1:]
        return m, pts, xy
    m = geomap.build(P)
    return m, [list(q) for q in geomap.polyline_px(m, m.legs[0])], [m.xy(p["lon"], p["lat"]) for p in P]


def _plen(pts):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def _ambient(bg, beats, dur):
    """A drawn stage never sits empty: with no vehicle / climber / weather beat, a slow one is added (a car on the road,
    a plane in the sky, snow on the mountain)."""
    kinds = {b["type"] for b in beats}
    if bg.get("t") == "road" and not kinds & {"sidevehicle", "fall", "vanish"}:
        beats.append({"type": "sidevehicle", "vehicle": "car", "t0": 0.3, "t1": dur - 0.3, "x0": -250, "x1": 1350, "y0": 1252, "size": 330})
    elif bg.get("t") == "sky" and not kinds & {"sidevehicle", "fall", "vanish"}:
        beats.append({"type": "sidevehicle", "vehicle": "plane", "t0": 0.3, "t1": dur - 0.3, "x0": -250, "x1": 1350, "y0": 760, "y1": 680, "size": 380})
    elif bg.get("t") == "mountain" and not kinds & {"snow", "whiteout", "sail", "tent"}:
        beats.append({"type": "snow", "t0": 0.0, "t1": dur, "n": 90})


def _voyage(P, sc, pr, hf, dur):
    """Route map: marker at A, planned line to B, the vehicle sails from A (a dot with a trail) while the camera sails with it."""
    kind = pr.get("vehicle") if pr.get("vehicle") in ("plane", "car") else "ship"
    m, pts, xy = _route(P, kind)
    reached = max(1, min(len(P), int(pr.get("reached") or len(P))))
    full = reached >= len(P)
    sail = pts if full else [list(q) for q in _cut(pts, 0.34 if kind == "ship" else 0.55)]
    t_go = 0.9
    t_end = dur - 0.9 if full else max(t_go + 3.0, round(dur * 0.5, 2))   # lost voyage: sail half the scene, leave time for the sinking and the '?'

    beats = [{"type": "marker", "t0": 0.4, "x": xy[0][0], "y": xy[0][1], "text": P[0]["name"].replace(" (tujuan)", ""), "zs": 0.6},
             {"type": "plan", "t0": 0.8, "t1": dur, "pts": pts},
             {"type": "marker", "t0": cue_t(sc, P[-1].get("cue") or P[-1]["name"], 3.0), "x": xy[-1][0], "y": xy[-1][1], "text": P[-1]["name"], "zs": 0.6, "dy": -70},
             {"type": "sail", "t0": t_go, "t1": t_end, "pts": sail, "vehicle": kind, "size": {"ship": 190, "plane": 110, "car": 150}[kind], "follow": 1.7 if _plen(pts) > 450 else 2.3 if _plen(pts) > 200 else 3.0,
              "fadeAt": None if full else t_end, "road": kind == "car"}]
    if pr.get("title"):
        beats.append({"type": "label", "t0": 0.3, "text": pr["title"], "y": 400})
    if not full:
        end = sail[-1]
        if kind == "ship":
            beats.append({"type": "sink", "t0": t_end, "t1": t_end + 2.4, "x": end[0], "y": end[1], "vehicle": "ship", "size": 190})
        else:   # a plane or a car does not sink: it dissolves where the signal / the road ended, and a '?' marks the spot
            beats.append({"type": "vanish", "t0": t_end, "t1": t_end + 1.8, "x": end[0], "y": end[1], "vehicle": kind, "size": 140})
            beats.append({"type": "marker", "kind": "q", "t0": t_end + 1.9, "x": end[0], "y": end[1], "zs": 0.6})
        beats.append({"type": "label", "world": True, "t0": t_end + 2.5, "text": "Posisi terakhir tak diketahui", "x": end[0], "y": end[1] + 110, "zs": 0.6, "gold": True})
    cam = {"cx": xy[0][0], "cy": xy[0][1], "z": 1.7}
    return {"t": "map", "src": _asset(m.base, hf), "cam": cam}, beats


def _place(sc, pr, hf, dur):
    """One place: the camera glides in from the wide sea to the spot; a search vehicle sweeps around it."""
    tp = recipes._target_place(pr, sc, pr.get("route_places"), pr.get("route_reached"))
    m = geomap.build([tp], sea_route=False, min_span=recipes.DIVE_SPANS[-1])
    x, y = m.xy(tp["lon"], tp["lat"])
    sweep = [[x - 330, y + 150], [x - 120, y + 40], [x + 140, y + 120], [x + 260, y - 40], [x + 40, y - 160], [x - 90, y - 40], [x + 10, y + 20]]
    beats = [{"type": "cam", "t0": 0.2, "t1": min(3.0, dur * 0.4), "cx": x, "cy": y, "z": 1.9, "ease": "power2.inOut"},
             {"type": "marker", "t0": 0.8, "x": x, "y": y, "text": pr.get("label") or tp["name"], "dy": 90, "zs": 0.55},
             {"type": "sail", "t0": 1.2, "t1": dur - 0.6, "pts": sweep, "vehicle": "ship", "size": 150, "color": "#8fb4c8", "w": 5, "bob": True}]
    if pr.get("date"):
        beats.append({"type": "label", "t0": 0.3, "text": pr["date"], "y": 400, "gold": True})
    for k, yy in (("label_1", 480), ("label_2", 560)):
        if pr.get(k):
            beats.append({"type": "label", "t0": cue_t(sc, pr.get("cue_" + k[-1]), 1.5), "text": pr[k], "y": yy})
    return {"t": "map", "src": _asset(m.base, hf), "cam": {"cx": x, "cy": y, "z": 1.0}}, beats


def _lost(P, sc, pr, hf, dur):
    """Closing shot: the last known place, the crew appear around it and fade one by one, the vehicle sinks, '?' and LOST."""
    kind = pr.get("vehicle") if pr.get("vehicle") in ("plane", "car") else "ship"
    m, pts, _xy = _route(P, kind)
    end = _cut(pts, 0.34 if kind == "ship" else 0.55)[-1]
    n = max(0, min(22, int(pr.get("people") or 0)))
    t_sink = cue_t(sc, pr.get("cue") or "lenyap", dur * 0.45)
    beats = [{"type": "cam", "t0": 0.0, "t1": dur - 0.2, "cx": end[0], "cy": end[1], "z": 2.2, "ease": "sine.inOut"}]
    if pr.get("text"):
        beats.append({"type": "label", "t0": 0.3, "text": pr["text"], "y": 400})
    if n:
        beats.append({"type": "people", "t0": 0.6, "t1": 2.6, "n": n, "x": 540, "y": 940, "ring": 230,
                      "fade_at": max(3.0, t_sink - 1.5), "fade_for": 3.0, "op": 0.9})
        beats.append({"type": "label", "t0": 1.2, "text": pr.get("people_label") or "%d orang · tak pernah ditemukan" % n, "y": 480, "gold": True})
    if kind == "ship":
        beats.append({"type": "sink", "t0": t_sink, "t1": t_sink + 2.4, "x": end[0], "y": end[1], "vehicle": "ship", "size": 190})
    beats.append({"type": "stamp", "t0": min(dur - 1.2, t_sink + 2.6), "text": "LOST", "y": 1250})
    return {"t": "map", "src": _asset(m.base, hf), "cam": {"cx": end[0], "cy": end[1], "z": 2.2}}, beats


STAGES = ("sky", "mountain", "night", "sea", "road")
PEAK = {"x": 540, "y": 640, "w": 1000, "base": 1480}



def _steam(p):
    """Side view ship: a steamer (funnel, no sails) when the story says so, else the sailing hull."""
    from .recipes import ship_kind
    return ship_kind(" ".join([p.get("title") or ""] + [s.get("narration") or "" for s in p.get("scenes", [])])) == "steam"

def _setting(p):
    """Where the story happens, from its scenes: 'mountain', 'land' (air / road) or 'sea' (the default)."""
    scenes = (p or {}).get("scenes") or []
    kinds = {(s.get("stage") or {}).get("kind") for s in scenes}
    vehicles = {((s.get("recipe") or {}).get("params") or {}).get("vehicle") for s in scenes}
    if "mountain" in kinds:
        return "mountain"
    if kinds & {"sky", "road"} or vehicles & {"plane", "car"}:
        return "land"
    return "sea"


CAP_TOP = 1390                                  # index.html .cap: top 1390 px, 44 px text, 1.25 line height, 12 px padding
CAP_BAND = (CAP_TOP - 14, CAP_TOP + 3 * 55 + 24 + 14)   # where a caption of up to 3 lines sits, with a small gap
LABEL_H = 70                                    # a label pill: 38 px text + 2 x 16 px padding


def _in_band(y):
    """A label centred at y touches the caption band."""
    return y + LABEL_H / 2 > CAP_BAND[0] and y - LABEL_H / 2 < CAP_BAND[1]


def _off_band(y):
    """A label the LLM put where the captions are moves just above them (same side of the frame)."""
    return CAP_BAND[0] - LABEL_H / 2 - 6 if _in_band(y) else y


def _frac(v, size):
    """A coordinate the LLM gave as a fraction of the frame (<= 1.5) becomes pixels; anything bigger is already pixels."""
    return v * size if isinstance(v, (int, float)) and abs(v) <= 1.5 else v


def _norm(b):
    b = dict(b)
    for k in ("x", "x0", "x1"):
        if k in b:
            b[k] = _frac(b[k], W)
    for k in ("y", "y0", "y1"):
        if k in b:
            b[k] = _frac(b[k], H)
    for k in ("bx", "by"):
        if k in b:
            b[k] = _frac(b[k], 700)
    return b


def _zigzag(pk, steps=6, top=0.14):
    """Switchbacks up the big peak, from its foot to just under the summit: [(x, y)] in px."""
    pts = [[pk["x"] - pk["w"] * 0.34, pk["base"] - 40]]
    for k in range(1, steps + 1):
        u = k / steps
        y = pk["base"] - 40 - (pk["base"] - 40 - (pk["y"] + (pk["base"] - pk["y"]) * top)) * u
        half = (pk["w"] * 0.34) * (1 - u) + 20
        pts.append([pk["x"] + (half if k % 2 else -half) * 0.9, y])
    return pts


def _expand(b, bg, dur):
    """Macro beats the LLM can name -> the beats the renderer plays. Everything else passes through."""
    t = b["type"]
    t0 = b.get("t0", 0.6)
    t1 = b.get("t1") or dur - 0.3
    pk = bg.get("peak") or PEAK
    if t == "fly":
        return [{"type": "sidevehicle", "vehicle": "plane", "t0": t0, "t1": t1, "x0": b.get("x0", -250), "x1": b.get("x1", 1350), "y0": b.get("y0", 700),
                 "y1": b.get("y1", 620), "size": b.get("size", 380), "until": b.get("until")}]
    if t == "drive":
        return [{"type": "sidevehicle", "vehicle": "car", "t0": t0, "t1": t1, "x0": b.get("x0", -250), "x1": b.get("x1", 1350), "y0": b.get("y0", 1252),
                 "size": b.get("size", 330), "until": b.get("until")}]
    if t == "climb":
        zz = _zigzag(pk)
        frac = float(b.get("to", 1.0))
        pts = _cut(zz, frac) if frac < 1 else zz
        return [{"type": "sail", "vehicle": "hiker", "t0": t0, "t1": t1, "pts": pts, "size": 54, "color": "#efe6d2", "w": 5, "bob": False}]
    if t == "label" and "y" not in b:
        return [dict(b, y=780)]   # lower third, above the captions
    if t == "fall":
        out = [dict(b, t1=b.get("t1") or t0 + 2.6, size=b.get("size", 320))]
        if b.get("boom", True) and b.get("vehicle") in ("plane", "car"):
            out.append({"type": "explode", "t0": round(out[0]["t1"], 2), "x": b.get("x1", 540), "y": b.get("y1", 1500), "scale": b.get("scale", 1.0)})
        return out
    if t == "people" and not b.get("world"):
        small = int(b.get("n", 1)) <= 6
        return [dict(b, y=b.get("y", 720), scale=b.get("scale", 2.2 if small else 1), gap=b.get("gap", 120 if small else 54), rows=b.get("rows", 1 if small else 2))]
    if t == "camp":
        zz = _zigzag(pk)
        x, y = _cut(zz, float(b.get("at", 0.6)))[-1]
        return [{"type": "tent", "t0": t0, "t1": t1, "x": x, "y": y, "size": 110}]
    return [b]


def _beat_sound(b, dur):
    """(effects [(id, vol, t)], ambience [(id, vol, t0, t1)]) the beat calls for: nothing to author by hand."""
    t, a, e = b["type"], b.get("t0", 0.0), b.get("t1") or dur
    sfx, amb = [], []
    veh = b.get("vehicle")
    if t == "explode":
        sfx += [("explosion_big", 1.0, a + 0.02)] + ([("metal_crash", 0.7, a + 0.12)] if b.get("vehicle") else [])
    elif t == "fall":
        sfx.append(("whistle_fall", 0.8, a))
    elif t == "radar":
        lost = b.get("lost_at", e - 1.5)
        sfx += [("radar_ping", 0.8, round(x, 2)) for x in [a + 0.6 + 2 * k for k in range(int((lost - a) // 2) + 1)] if x < lost]
        sfx.append(("radio_signal_lost", 0.7, lost))
    elif t in ("whiteout", "snow"):
        amb.append(("wind_blizzard", 0.3, a, e))
    elif t == "vanish":
        sfx.append(("tire_screech", 0.8, a) if veh == "car" else ("radio_signal_lost", 0.7, a))
    elif t == "shake" and b.get("rumble"):
        sfx.append(("rock_rumble", 0.9, a))
    elif t in ("sail", "sidevehicle") and veh in ("plane", "car"):
        amb.append(("engine_prop" if veh == "plane" else "engine_car", 0.25, a, e))
    return sfx, amb


CLIP_RECIPES = ("vanish_json", "vanish_horizon", "ship_beat")   # drawn only by the Python engine: HyperFrames plays them as a video clip
CLIP_FPS = 30


def _render_clip(q, out, hold):
    """Python render of the one-scene project q -> silent mp4 without captions (HyperFrames adds its own), last frame held
    `hold` s so the next scene can wipe over it."""
    from . import render
    raw = out + ".raw.mp4"
    render.render(q, raw, fps=CLIP_FPS, with_audio=False, hidden_roles=("subtitle",), log=lambda *a: None)
    if hold > 0:
        subprocess.run([audio._ffmpeg(), "-y", "-v", "error", "-i", raw, "-vf", "tpad=stop_mode=clone:stop_duration=%.2f" % hold,
                        "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], check=True)
        os.remove(raw)
    else:
        os.replace(raw, out)


def _scene_clip(p, sc, i, hf):
    """hf-relative path of the scene rendered as a clip; cached by the scene's content (a re-export renders only what changed)."""
    s = copy.deepcopy(sc)
    s["transition_in"] = {"type": "cut", "duration": 0.0}
    s["transition_out"] = {"type": "cut", "duration": 0.0}
    q = copy.deepcopy(p)
    q["scenes"] = [s]
    models.retime(q)
    hold = OVERLAP if i + 1 < len(p["scenes"]) else 0.0
    key = hashlib.sha1(json.dumps([s, q.get("settings"), hold], sort_keys=True, default=str).encode()).hexdigest()[:10]
    rel = "assets/clips/%s_%s.mp4" % (sc["id"], key)
    out = os.path.join(hf, rel)
    if not os.path.exists(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        tmp = out[:-4] + ".tmp.mp4"
        _render_clip(q, tmp, hold)
        os.replace(tmp, out)
    return rel


def scene_spec(p, sc, i, hf):
    """(spec, extra_sfx) for one scene: background + beats in scene-local seconds."""
    dur = round(float(sc["duration"]), 2)
    rid = (sc.get("recipe") or {}).get("id")
    pr = (sc.get("recipe") or {}).get("params") or {}
    v = sc.get("validity", "fact")
    sfx = []
    bg, beats = {"t": "night"}, []
    img = sc.get("image") or {}
    ai = img.get("name") and img.get("source") == "ai"
    if rid in ("route_map", "lost_map", "theory_map") and not (pr.get("places") or recipes._places(pr, sc)):
        rid = None
    if rid in CLIP_RECIPES:
        bg = {"t": "video", "src": _scene_clip(p, sc, i, hf), "dur": round(dur + (OVERLAP if i + 1 < len(p["scenes"]) else 0.0), 2)}
        sfx += [(x["sound_id"], x.get("volume", 0.35), x["start"]) for x in sc.get("sound_effects") or []]
    elif sc.get('motion_v2') and (any(l.get('route') for l in sc['layers']) or
            (rid in ('place_map','route_map','lost_map') and (pr.get('vehicle') or 'ship')=='ship' and
             any(l['id']=='map_base' for l in sc['layers']))):
        layers = []
        for layer in sc['layers']:
            layer = dict(layer)
            if layer.get('asset'):
                src = layer['asset']
                if os.path.isabs(src) or '..' in src.split('/'):
                    raise ValueError('Invalid map asset')
                layer['asset'] = _asset(src,hf)
            layers.append(layer)
        bg = {'t':'navigation', 'scene':{'camera':sc['camera'], 'layers':layers}}
        sfx += [(x['sound_id'], x.get('volume',.35), x['start']) for x in sc.get('sound_effects') or []]
    elif rid == "route_map":
        bg, beats = _voyage(recipes._places(pr, sc), sc, pr, hf, dur)
        sfx += [("ocean_hull_lap", 0.4, 0.2)]
        if int(pr.get("reached") or 99) < len(recipes._places(pr, sc)):
            sfx += [("water_bilge_slosh", 0.6, max(3.9, round(dur * 0.5, 2)) + 0.3)]
    elif rid == "place_map":
        bg, beats = _place(sc, pr, hf, dur)
    elif rid == "lost_map":
        bg, beats = _lost(recipes._places(pr, sc), sc, pr, hf, dur)
        sfx += [("radio_signal_lost", 0.5, max(0.0, cue_t(sc, pr.get("cue") or "lenyap", dur * 0.45) - 0.4)),
                ("impact_low_hit", 1.0, min(dur - 1.2, cue_t(sc, pr.get("cue") or "lenyap", dur * 0.45) + 2.6) + 0.18)]
    elif rid == "theory_map":
        hit = cue_t(sc, pr.get("cue_1") or "gunung es", dur * 0.4)
        bg = {"t": "sea", "horizon": 1180}
        beats = [{"type": "sideship", "steam": _steam(p), "t0": 0.2, "t1": dur - 0.3, "hit": max(2.0, hit + 0.8), "berg": True, "x1": 300}]
        if pr.get("label"):
            beats.append({"type": "label", "t0": 0.4, "text": pr["label"], "y": 420, "gold": True})
        beats.append({"type": "label", "t0": hit - 0.2, "text": pr.get("text_1") or "Menabrak gunung es?", "y": 500})
        if pr.get("text_2"):
            beats.append({"type": "label", "t0": cue_t(sc, pr.get("cue_2"), dur * 0.7), "text": pr["text_2"], "y": 580})
        beats.append({"type": "flash", "t0": max(2.0, hit + 0.8)})
        sfx += [("impact_low_hit", 0.5, max(2.0, hit + 0.8)), ("water_bilge_slosh", 0.5, max(2.0, hit + 1.8)), ("low_drone_sea", 0.3, 0.2)]
    elif rid == "crowd_count":
        n = int(pr.get("count") or 10)
        t0 = cue_t(sc, pr.get("cue") or str(n), 1.0)
        t1 = min(dur - 1.0, t0 + 2.8)
        where = _setting(p)
        if where == "sea":   # a ship at sea: the people stand on its deck
            bg = {"t": "sea", "horizon": 1180}
            beats = [{"type": "sideship", "steam": _steam(p), "t0": 0.0, "t1": dur, "x0": 270, "x1": 290},
                     {"type": "people", "t0": t0, "t1": t1, "n": 22, "x": 540, "y": 1040, "rows": 2, "gap": 30, "rowgap": -44}]
        else:   # on the snow at the foot of the peak, or in the dark of an empty road / sky
            bg = {"t": "mountain", "tone": "night", "open": i > 0, "peak": PEAK, "fog": False} if where == "mountain" else {"t": "night"}
            beats = [{"type": "people", "t0": t0, "t1": t1, "n": min(n, 22), "x": 540, "y": 1340 if where == "mountain" else 1000, "rows": 2, "gap": 46, "rowgap": -60}]
        beats.append({"type": "count", "t0": t0, "t1": t1, "from": 0, "to": n, "label": pr.get("label") or "orang", "y": 420})
        if pr.get("note"):
            beats.append({"type": "label", "t0": round(t1 + 0.4, 2), "text": pr["note"], "y": 830, "gold": True})
    elif rid == "myth_newspaper":
        head = (pr.get("headline") or pr.get("question") or "").strip().rstrip("?")
        bg = {"t": "paper", "open": True}
        beats = [{"type": "paper", "t0": 0.3, "masthead": pr.get("masthead") or "Kabar Harian", "headline": head.upper(),
                  "deck": pr.get("deck") or "Laporan yang tidak pernah dikonfirmasi"},
                 {"type": "stamp", "t0": cue_t(sc, pr.get("cue_source") or "dikonfirmasi", dur * 0.6), "text": "MITOS / FIKSI", "y": 660}]
        sfx += [("reverse_swell", 0.7, 0.0), ("paper_rustle", 0.5, 0.5), ("impact_low_hit", 1.0, cue_t(sc, pr.get("cue_source") or "dikonfirmasi", dur * 0.6) + 0.18)]
    elif (sc.get("stage") or {}).get("kind") in STAGES:
        st = sc["stage"]
        bg = {"t": st["kind"], "tone": st.get("tone") or ("night" if st["kind"] in ("night", "road") else "dusk"), "open": i > 0}
        if st["kind"] == "mountain":
            bg["peak"] = dict(PEAK, **(st.get("peak") or {}))
        if st["kind"] == "sea":
            bg["horizon"] = 1180
    elif ai:
        src = _asset("scenes/collage/%s_full.png" % img["name"], hf)
        bg = {"t": "image", "src": src, "kb": KB[i % len(KB)], "open": i > 0, "frame": False}   # full-bleed, no photo border (Dec 18)
        if i > 0:
            sfx.append(("reverse_swell", 0.7, 0.0))
        kind, word = _find_call(sc)
        if rid == "ai_scene":
            bg.update({"water": True, "rain": pr.get("fx") == "storm", "fog": True})
            beats.append({"type": "title", "t0": 1.0, "t1": None, "text": pr.get("title") or "", "sub": pr.get("subtitle") or ""})
            if pr.get("label"):
                beats.append({"type": "label", "t0": cue_t(sc, pr.get("cue"), dur - 2), "text": pr["label"], "y": 660, "gold": True, "after_title": True})
            if pr.get("fx") == "storm":
                for t in (1.6, dur * 0.62):
                    beats.append({"type": "flash", "t0": round(t, 2)})
                    sfx.append(("thunder_distant", 0.45, round(t + 0.2, 2)))
        elif kind:
            t0 = cue_t(sc, word, 1.0)
            beats.append({"type": "call", "kind": "radio" if kind == "radio" else "phone", "t0": max(0.4, t0 - 0.2), "t1": dur - 0.3, "text": _call_text(sc),
                          "label": "PESAN RADIO TERAKHIR" if kind == "radio" else "PANGGILAN MASUK", "type_at": 2.2, "type_for": 1.8, "lost": True})
            sfx += [("radio_tuning", 0.5, max(0.4, t0 - 0.2)), ("radio_static", 0.4, max(0.4, t0 + 0.4)), ("radio_signal_lost", 0.5, dur - 1.2)]
        else:
            d = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", sc["narration"])
            if d:
                beats.append({"type": "label", "t0": 0.4, "text": d.group(0), "y": 420, "gold": True})
            bg["fog"] = v != "fact"
    if i > 0:
        bg["open"] = True
        if not any(s[0] == "reverse_swell" for s in sfx):
            sfx.append(("reverse_swell", 0.5, 0.0))
    if v in VALIDITY_LABEL and rid not in ("myth_newspaper",) + CLIP_RECIPES:   # a clip carries its own labels
        beats.append({"type": "label", "t0": 0.2, "text": VALIDITY_LABEL[v], "y": 330, "gold": True})
    if v == "myth" and rid == "myth_newspaper":
        beats.append({"type": "label", "t0": 0.2, "text": VALIDITY_LABEL[v], "y": 330, "gold": True})
    amb = []
    for b in sc.get("beats") or []:   # the LLM pinned its own beats: {"type", "cue" | "t0", "for" | "t1", ...}
        b = dict(b)
        b["t0"] = cue_t(sc, b.pop("cue", None), b.get("t0", 0.6)) if "cue" in b or "t0" not in b else b["t0"]
        if "for" in b:
            b["t1"] = round(b["t0"] + float(b.pop("for")), 2)
        for x in _expand(_norm(b), bg, dur):
            if x["type"] in ("stamp", "people", "count") and any(o["type"] == x["type"] for o in beats):
                continue   # the recipe already draws it (a closing map brings its own people and LOST stamp)
            x["t0"] = round(float(x.get("t0", 0.6)), 2)
            beats.append(x)
            fx, am = _beat_sound(x, dur)
            sfx += fx
            amb += am
    _ambient(bg, beats, dur)
    # a full-screen panel never covers a vehicle that is still crossing the frame: it waits until the vehicle is gone
    movers = [b for b in beats if b["type"] in ("sidevehicle", "fall", "sideship")]
    for b in beats:
        if b["type"] in ("call", "radar", "paper", "count"):
            for m in movers:
                m1 = m.get("t1") or dur
                if m["t0"] <= b["t0"] < m1 and m1 + 0.3 < dur - 1.0:
                    shift = round(m1 + 0.3 - b["t0"], 2)
                    for k in ("t0", "t1", "lost_at"):
                        if b.get(k) is not None:
                            b[k] = round(b[k] + shift, 2)
    # a radar's "contact lost" falls inside its own run
    for b in beats:
        if b["type"] == "radar":
            end = b.get("t1") or dur
            b["lost_at"] = round(min(max(b.get("lost_at", end - 1.5), b["t0"] + 1.2), end - 0.7), 2)
    # labels stay out of the caption band and are stacked, never printed on top of each other or of a caption
    lab = sorted((b for b in beats if b["type"] == "label" and not b.get("world")), key=lambda b: b["t0"])
    for i2, b in enumerate(lab):
        b["y"] = _off_band(float(b.get("y", 0)))
        near = [o for o in lab[:i2] if b["t0"] < (o.get("t1") or dur) and o["t0"] < (b.get("t1") or dur)]
        for _ in range(len(near) * 2 + 1):
            o = next((o for o in near if abs(b["y"] - float(o["y"])) < 78), None)
            if o is None:
                break
            b["y"] = float(o["y"]) + 84 if not _in_band(float(o["y"]) + 84) else min(float(x["y"]) for x in near) - 84
    # people standing in the frame (not in the moving world) keep their feet above the captions
    for b in beats:
        if b["type"] == "people" and not b.get("world") and not b.get("ring"):
            s, y = float(b.get("scale") or 1), float(b.get("y") or 1000)
            rows, rg = int(b.get("rows") or 1), float(b.get("rowgap") or 70)
            bottom = y + 66 * s + max(0.0, (rows - 1) * rg)
            if bottom > CAP_BAND[0]:
                b["y"] = round(y - (bottom - CAP_BAND[0]), 1)
    # full-screen panels (call, radar, paper, count, whiteout) never play on top of each other: the later one waits for the earlier
    panels = sorted((b for b in beats if b["type"] in ("call", "radar", "paper", "count", "whiteout")), key=lambda b: b["t0"])
    for prev, nxt in zip(panels, panels[1:]):
        end = prev.get("t1") or dur
        if nxt["t0"] < end - 0.05 and nxt["type"] != "whiteout":
            shift = round(end + 0.2 - nxt["t0"], 2)
            nxt["t0"] = round(nxt["t0"] + shift, 2)
            if nxt.get("t1"):
                nxt["t1"] = round(nxt["t1"] + shift, 2)
            if nxt.get("lost_at") is not None:
                nxt["lost_at"] = round(nxt["lost_at"] + shift, 2)
    spec = {"dur": dur, "bg": bg, "beats": beats}
    if sc.get('motion_v2'):
        spec['motion'] = sc['motion_v2']
        spec['transition'] = sc.get('transition_in') or {}
        if bg['t'] == 'image':
            for layer in sc.get('layers', []):
                if layer.get('motif'):
                    src = layer['asset']
                    if not re.fullmatch(r'motifs/[a-z_]+\.png', src):
                        raise ValueError('Invalid motif asset')
                    spec.setdefault('motifs', []).append(dict(layer, asset=_asset(src,hf)))
    th = _thumb(p, hf) if i == 0 else None
    if th:
        spec["thumb"] = th
    return spec, sfx, amb


def _thumb(p, hf):
    """First 0.3 s: the thumbnail picture with the LLM's hook (thumbnail_plan.cta, lines split by '|')."""
    plan = p.get("thumbnail_plan") or {}
    lines = [x.strip() for x in (plan.get("cta") or "").split("|") if x.strip()]
    if not lines:
        return None
    from . import scene_images
    name = scene_images.image_name(p, "thumb")
    if not os.path.exists(os.path.join(ASSETS, "scenes/collage/%s_full.png" % name)):
        return None
    colors = ["#ffffff", "#ffd84a", "#ff4b3a"]
    sizes = [130, 150, 190]
    return {"src": _asset("scenes/collage/%s_full.png" % name, hf), "hold": 0.3,
            "lines": [{"text": t, "color": colors[min(k, 2)] if len(lines) > 1 else "#ffd84a", "size": sizes[min(k, 2)]} for k, t in enumerate(lines)]}


def _composition(spec, cid, runtime):
    bg = spec.get("bg") or {}
    clip = ('<video id="clip_CID" src="%s" data-start="0" data-duration="%.2f" data-track-index="0" muted playsinline></video>'
            % (bg["src"], bg["dur"])) if bg.get("t") == "video" else ""   # static media: HyperFrames finds and seeks it; the runtime moves it into the stage
    return ("<template>\n<style>\n" + CSS + "\n</style>\n"
            + '<div id="root" data-composition-id="CID" data-width="1080" data-height="1920">' + clip + '</div>\n<script>\n' + runtime + "\n"
            + '(function(){var R=document.querySelector(\'[data-composition-id="CID"]\');var tl=gsap.timeline({paused:true});'
            + "MHA.build(tl,R," + json.dumps(spec, ensure_ascii=False) + ');window.__timelines["CID"]=tl;})();\n</script>\n</template>\n').replace("CID", cid)


CSS = open(os.path.join(HERE, "hf", "style.css"), encoding="utf-8").read() if os.path.exists(os.path.join(HERE, "hf", "style.css")) else ""


def export_project(pid):
    p = store.load(pid)
    hf = os.path.join(store.project_dir(pid), "hf")
    os.makedirs(os.path.join(hf, "compositions"), exist_ok=True)
    runtime = open(os.path.join(HERE, "hf", "runtime.js"), encoding="utf-8").read()
    if any(sc.get('motion_v2') for sc in p['scenes']):
        with open(os.path.join(HERE,'..','web','engine.js'),encoding='utf-8') as source:
            runtime = source.read() + '\n' + runtime
    css = open(os.path.join(HERE, "hf", "style.css"), encoding="utf-8").read()
    global CSS
    CSS = css
    t, hosts, caps, extra, extra_amb = 0.0, [], [], [], []
    for i, sc in enumerate(p["scenes"]):
        spec, sfx, amb = scene_spec(p, sc, i, hf)
        if not sfx:   # every scene has at least one sound (user, Dec 18)
            sfx = [("reverse_swell", 0.5, 0.0) if i else ("impact_low_hit", 0.5, 0.0)]
        cid = "s%02d" % (i + 1)
        with open(os.path.join(hf, "compositions", cid + ".html"), "w", encoding="utf-8") as f:
            f.write(_composition(spec, cid, runtime))
        d = spec["dur"]
        hosts.append('<div id="%s" data-composition-id="%s" data-composition-src="compositions/%s.html" data-start="%.2f" data-duration="%.2f" '
                     'data-track-index="1" data-track-kind="graphics" data-width="1080" data-height="1920"></div>'
                     % (cid, cid, cid, t, d + (OVERLAP if i + 1 < len(p["scenes"]) else 0.0)))
        for c in _chunks(sc):
            caps.append('<div class="clip cap" data-start="%.2f" data-duration="%.2f" data-track-index="2"><span>%s</span></div>'
                        % (t + c["start"], max(0.3, min(c["end"], sc["duration"]) - c["start"]), c["text"].replace("<", "&lt;")))
        extra += [{"sound_id": s, "volume": v, "role": "secondary", "time": round(t + at, 2), "scene": sc["id"]} for s, v, at in sfx]
        extra_amb += [{"sound_id": s, "volume": v, "start": round(t + a0, 2), "end": round(t + a1, 2), "scene": sc["id"]} for s, v, a0, a1 in amb]
        t += d
    plan = export.audio_plan_json(p)
    plan["sfx"] = [s for s in plan["sfx"] if s.get("scene") not in {sc["id"] for sc in p["scenes"] if sc.get("recipe") or sc.get("image", {}).get("source") == "ai"}] + extra
    plan["ambience"] = list(plan.get("ambience") or []) + extra_amb
    for x in plan["sfx"]:
        x["volume"] = round(float(x.get("volume", 0.5)) * SFX_GAIN, 3)
        x["max_dur"] = 1.2 if x["sound_id"] == "reverse_swell" else SFX_MAX
    plan["narration"]["volume"] = round(plan["narration"].get("volume", 1.0) * VOICE_GAIN, 3)
    os.makedirs(os.path.join(hf, "assets"), exist_ok=True)
    audio.write_wav(os.path.join(hf, "assets", "mix.wav"), audio.mix(plan, p["audio"]["narration"].get("file"), duration=t))
    page = INDEX % {"dur": t, "hosts": "\n      ".join(hosts), "caps": "\n      ".join(caps), "css": css}
    with open(os.path.join(hf, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    for name in ("hyperframes.json", "package.json"):
        if not os.path.exists(os.path.join(hf, name)):
            with open(os.path.join(hf, name), "w") as f:
                f.write(json.dumps({"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json", "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"}}
                                   if name == "hyperframes.json" else {"name": "mha-hf", "private": True, "type": "module"}, indent=2))
    return hf


INDEX = """<!doctype html>
<html lang="id">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      html, body { margin: 0; width: 1080px; height: 1920px; overflow: hidden; background: #0d1620; }
      #root { position: absolute; inset: 0; font-family: Montserrat, sans-serif; }
      .cap { position: absolute; left: 150px; right: 150px; top: 1390px; text-align: center; z-index: 50; }
      .cap span { display: inline-block; background: rgba(10,15,22,.78); color: #f2efe6; font: 600 44px/1.25 Montserrat, sans-serif; padding: 12px 26px; border-radius: 22px; }
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="%(dur).2f" data-width="1080" data-height="1920">
      %(hosts)s
      %(caps)s
      <audio id="mix" src="assets/mix.wav" data-start="0" data-duration="%(dur).2f" data-track-index="3" data-volume="1"></audio>
    </div>
    <script>
      const tl = gsap.timeline({ paused: true });
      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
  </body>
</html>
"""

if __name__ == "__main__":
    print(export_project(sys.argv[1]))
