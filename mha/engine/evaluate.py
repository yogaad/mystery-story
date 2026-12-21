"""Scene evaluation: scene JSON + time -> frame plan (list of draw ops).

This module is the contract between the browser preview (web/engine.js) and the
Python renderer (mha/engine/raster.py). Both engines read the SAME scene JSON
and must produce the same frame plan (positions, scale, time, easing, opacity,
keyframes, layer order). tests/test_parity.py enforces it via node.

Coordinates are relative (0..1 of frame width / height) and converted to pixels
only at the end, so any output resolution works.
"""
import math
from .easing import ease
from .noise import noise1, fbm

LAYER_DEFAULTS = {
    "position": [0.5, 0.5], "scale": 1.0, "rotation": 0.0, "opacity": 1.0,
    "blur": 0.0, "offset": [0.0, 0.0],
}
CAMERA_DEFAULTS = {
    "center": [0.5, 0.5], "zoom": 1.0, "rotation": 0.0, "focus_depth": 0.5, "dof": 0.0,
}
VECTOR_PROPS = {"position", "offset", "center"}
REF_WIDTH = 1080.0  # blur values are authored in px at 1080 width


def _lerp(a, b, u):
    return a + (b - a) * u


def eval_keyframes(keyframes, prop, base, t):
    """Value of `prop` at time t. Keyframes of other props are ignored.
    Before the first keyframe -> its `from`; between keyframes -> hold last `to`."""
    kfs = [k for k in (keyframes or []) if k.get("property") == prop]
    if not kfs:
        return base
    kfs.sort(key=lambda k: k.get("start", 0))
    if t < kfs[0].get("start", 0):
        return kfs[0]["from"]
    cur = kfs[0]
    for k in kfs:
        if k.get("start", 0) <= t:
            cur = k
    s, e = cur.get("start", 0), cur.get("end", 0)
    if e <= s or t >= e:
        return cur["to"]
    u = ease(cur.get("easing", "easeInOutSine"), (t - s) / (e - s), cur.get('motion_version', 1))
    if isinstance(cur["from"], (list, tuple)):
        return [_lerp(a, b, u) for a, b in zip(cur["from"], cur["to"])]
    return _lerp(cur["from"], cur["to"], u)


def _smoothstep(x):
    x = 0.0 if x < 0 else 1.0 if x > 1 else x
    return x * x * (3 - 2 * x)


def eval_motions(motions, t):
    """Procedural (secondary / loop / enter / exit) motion -> additive deltas + opacity multiplier."""
    add = {}
    mul = 1.0

    def put(prop, v):
        add[prop] = add.get(prop, 0.0) + v

    for m in motions or []:
        if m.get("enabled") is False:
            continue
        typ = m.get("type")
        start = m.get("start", 0.0)
        inten = m.get("intensity", 1.0)
        ramp = m.get("ramp", 0.0)
        if typ in ("oscillate", "noise", "drift"):
            if t < start:
                continue
            env = _smoothstep((t - start) / ramp) if ramp > 0 else 1.0
            for ch in m.get("channels", []):
                if typ == "oscillate":
                    lt = t - ch.get("lag", 0.0)
                    v = ch["amp"] * math.sin(2 * math.pi * (lt / ch["period"] + ch.get("phase", 0.0)))
                    put(ch["prop"], v * inten * env)
                elif typ == "noise":
                    n = noise1(t * ch.get("speed", 1.0), m.get("seed", 0) + ch.get("seed", 0)) * 2 - 1
                    put(ch["prop"], ch["amp"] * n * inten * env)
                else:  # drift: constant velocity, linear on purpose (fog, waves, particles)
                    put(ch["prop"], ch["velocity"] * (t - start) * inten)
        elif typ == "flicker":
            if t < start:
                continue
            n = fbm(t * m.get("speed", 3.0), m.get("seed", 0))
            mul *= 1 - m.get("amount", 0.2) * inten * n
        elif typ == "spin_settle":
            if t < start:
                continue
            lt = t - start
            v = m["amp"] * math.exp(-m.get("decay", 2.0) * lt) * math.cos(2 * math.pi * m.get("freq", 1.0) * lt)
            put(m.get("prop", "rotation"), v * inten)
        elif typ == "flash":
            last = None
            for ti in m.get("times", []):
                if ti <= t:
                    last = ti
            if last is not None:
                put(m.get("prop", "opacity"), m.get("amount", 1.0) * inten * math.exp(-m.get("decay", 8.0) * (t - last)))
        elif typ == "envelope":
            dur = max(1e-6, m.get("duration", 1.0))
            p = ease(m.get("easing", "easeOutQuint"), (t - start) / dur)
            w = (1 - p) if m.get("mode", "in") == "in" else p
            for prop, d in (m.get("delta") or {}).items():
                if prop == "opacity_mul":
                    mul *= 1 - (1 - d) * w
                else:
                    put(prop, d * w * inten)
    return add, mul


def eval_layer(layer, t):
    """Layer state in relative units at local scene time t."""
    kf = layer.get("keyframes")
    pos = eval_keyframes(kf, "position", layer.get("position", LAYER_DEFAULTS["position"]), t)
    st = {
        "x": pos[0], "y": pos[1],
        "scale": eval_keyframes(kf, "scale", layer.get("scale", 1.0), t),
        "rotation": eval_keyframes(kf, "rotation", layer.get("rotation", 0.0), t),
        "opacity": eval_keyframes(kf, "opacity", layer.get("opacity", 1.0), t),
        "blur": eval_keyframes(kf, "blur", layer.get("blur", 0.0), t),
        "reveal": eval_keyframes(kf, "reveal", layer.get("reveal", 1.0), t),
    }
    off = eval_keyframes(kf, "offset", layer.get("offset", [0.0, 0.0]), t)
    st["offset_x"], st["offset_y"] = off[0], off[1]
    add, mul = eval_motions(layer.get("motions"), t)
    for k, v in add.items():
        if k in st:
            st[k] += v
    st["opacity"] = max(0.0, min(1.0, st["opacity"] * mul))
    st["blur"] = max(0.0, st["blur"])
    st["reveal"] = max(0.0, min(1.0, st["reveal"]))
    return st


def eval_camera(camera, t):
    camera = camera or {}
    kf = camera.get("keyframes")
    c = eval_keyframes(kf, "center", camera.get("center", CAMERA_DEFAULTS["center"]), t)
    st = {
        "x": c[0], "y": c[1],
        "zoom": eval_keyframes(kf, "zoom", camera.get("zoom", 1.0), t),
        "rotation": eval_keyframes(kf, "rotation", camera.get("rotation", 0.0), t),
        "focus_depth": eval_keyframes(kf, "focus_depth", camera.get("focus_depth", 0.5), t),
        "dof": eval_keyframes(kf, "dof", camera.get("dof", 0.0), t),
    }
    add, _ = eval_motions(camera.get("motions"), t)
    for k, v in add.items():
        if k in st:
            st[k] += v
    return st


def _parallax(layer):
    return layer.get("parallax", layer.get("depth", 0.5))


def project(layer, st, cam, W, H):
    """Relative layer state + camera -> pixel draw op."""
    p = _parallax(layer)
    z = cam["zoom"] ** p if cam["zoom"] > 0 else 1.0
    ccx = 0.5 + (cam["x"] - 0.5) * p
    ccy = 0.5 + (cam["y"] - 0.5) * p
    sx = (0.5 + (st["x"] - ccx) * z) * W
    sy = (0.5 + (st["y"] - ccy) * z) * H
    rot = st["rotation"]
    cr = cam["rotation"] * p
    if cr:
        a = math.radians(cr)
        dx, dy = sx - W / 2, sy - H / 2
        sx = W / 2 + dx * math.cos(a) - dy * math.sin(a)
        sy = H / 2 + dx * math.sin(a) + dy * math.cos(a)
        rot += cr
    blur = st["blur"] + cam["dof"] * abs(layer.get("depth", 0.5) - cam["focus_depth"]) * 10
    return {
        "id": layer["id"], "kind": "image", "asset": layer.get("asset"),
        "x": sx, "y": sy, "w": layer.get("width", 1.0) * st["scale"] * z * W,
        "anchor": list(layer.get("anchor", [0.5, 0.5])), "rot": rot,
        "opacity": st["opacity"], "blur": blur * W / REF_WIDTH,
        "blend": layer.get("blend", "normal"), "tile": layer.get("tile", False),
        "offset_x": st["offset_x"], "offset_y": st["offset_y"], "reveal": st["reveal"],
    }


def subtitle_at(scene, t):
    sub = scene.get("subtitles") or {}
    for ch in sub.get("chunks", []):
        if ch["start"] <= t < ch["end"]:
            fade = sub.get("fade", 0.15)
            a = min(1.0, (t - ch["start"]) / fade if fade else 1.0, (ch["end"] - t) / fade if fade else 1.0)
            return {"kind": "subtitle", "text": ch["text"], "opacity": max(0.0, a),
                    "y": sub.get("y", 0.8), "size": sub.get("size", 0.042),
                    "max_width": sub.get("max_width", 0.84), "color": sub.get("color", "#f2efe6")}
    return None


def route_ops(layer, st, cam, t, W, H):
    from bisect import bisect_left
    r = layer['route']
    pts, lengths = r['points'], r['lengths']
    dist = lengths[-1] * ease(r['easing'], (t-r['start'])/(r['end']-r['start']), 2)

    def sample(d):
        i = bisect_left(lengths, d, 1)
        u = (d-lengths[i-1]) / (lengths[i]-lengths[i-1])
        return i, [_lerp(a,b,u) for a,b in zip(pts[i-1], pts[i])]

    i, tip = sample(dist)
    ax, ay = sample(max(0, dist-16))[1]
    bx, by = sample(min(lengths[-1], dist+16))[1]
    st.update(x=tip[0]/1080, y=tip[1]/1920, rotation=st['rotation']+math.degrees(math.atan2(by-ay,bx-ax)))
    icon = project(layer, st, cam, W, H)
    line = []
    for x,y in pts[:i]+[tip]:
        op = project(layer, dict(st, x=x/1080, y=y/1920), cam, W, H)
        line.append([op['x'],op['y']])
    return {'kind':'trail', 'id':layer['id']+'_trail', 'points':line, 'w':7*W/1080,
            'color':'#e0533a' if r.get('hypothesis') else '#f2c46b'}, icon


def scene_plan(scene, t, W, H, hidden_roles=()):
    """Frame plan for one scene at local time t: {'images': [...], 'grade': {...}, 'texts': [...]}"""
    cam = eval_camera(scene.get("camera"), t)
    images, texts = [], []
    for layer in scene.get("layers", []):
        if layer.get("visible", True) is False or layer.get("role") in hidden_roles:
            continue
        st = eval_layer(layer, t)
        if layer.get('route'):
            trail, icon = route_ops(layer, st, cam, t, W, H)
            if t >= layer['route']['start']:
                images.append(trail)
            if st['opacity'] > .001:
                images.append(icon)
            continue
        if st["opacity"] <= 0.001:
            continue
        if layer.get("type", "image") == "text":
            texts.append({
                "id": layer["id"], "kind": "text", "text": layer.get("text", ""),
                "x": st["x"] * W, "y": st["y"] * H, "size": layer.get("size", 0.03) * W,
                "color": layer.get("color", "#ffffff"), "opacity": st["opacity"],
                "align": layer.get("align", "center"), "font": layer.get("font", "sans"),
                "tracking": layer.get("tracking", 0.0), "weight": layer.get("weight", 0),
                "stroke": layer.get("stroke", 0.0), "stroke_color": layer.get("stroke_color", "#000000"),
            })
        elif layer.get("type") == "rig":
            from .rig import rig_ops
            images.extend(rig_ops(layer, st, cam, W, H, t, eval_keyframes, eval_motions, project))
        else:
            images.append(project(layer, st, cam, W, H))
    sub = None if "subtitle" in hidden_roles else subtitle_at(scene, t)
    return {"camera": cam, "images": images, "grade": scene.get("grade") or {},
            "texts": texts, "subtitle": sub}


def timeline_scenes(project):
    """Assign absolute start/end to scenes in order (scene JSON stays the truth for duration)."""
    t = 0.0
    out = []
    for sc in project.get("scenes", []):
        d = float(sc.get("duration", 4.0))
        out.append((t, t + d, sc))
        t += d
    return out, t


def frame_plan(project, T, W, H, hidden_roles=()):
    """Plan for absolute project time T, including the scene transition overlap."""
    spans, total = timeline_scenes(project)
    if not spans:
        return {"scenes": [], "transition": None}
    T = max(0.0, min(T, total - 1e-6))
    idx = 0
    for i, (s, e, _) in enumerate(spans):
        if s <= T < e:
            idx = i
            break
    s, e, sc = spans[idx]
    cur = scene_plan(sc, T - s, W, H, hidden_roles)
    tr = sc.get("transition_in") or {}
    d = float(tr.get("duration", 0) or 0)
    typ = tr.get("type", "cut")
    if idx > 0 and d > 0 and typ not in ("cut", "match_cut", "sound_bridge") and tr.get("render_as") != "cut" and T - s < d:
        ps, pe, prev = spans[idx - 1]
        prev_plan = scene_plan(prev, T - ps, W, H, hidden_roles)
        progress = ease(tr.get("easing", "easeInOutSine"), (T - s) / d)
        return {"scenes": [prev_plan, cur],
                "transition": {"type": typ, "render_as": tr.get("render_as") or typ, "progress": progress, "mask": tr.get("mask"),
                               "softness": tr.get("softness", 0.15), "color": tr.get("color"), **({'direction':tr['direction']} if 'direction' in tr else {})},
                "scene_index": idx, "local_time": T - s}
    return {"scenes": [cur], "transition": None, "scene_index": idx, "local_time": T - s}
