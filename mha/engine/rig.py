"""2D skeletal rig: scene JSON rig layer + time -> one image op per body part.

Shared contract with web/engine.js (evalRig / rigOps). Both engines read the same
layer JSON and must agree on every joint position, angle and draw order
(tests/test_rig_sailor.py checks parity through node).

Layer fields (type "rig"):
  rig        inline rig definition (copied from data/rigs/<id>.json so the scene JSON
             stays the single source of truth): bones, limbs, parts
  skin       replaces "{skin}" in part asset paths (one rig, many characters)
  facing     1 = faces right, -1 = mirrored (faces left)
  position   pelvis (hip joint) in relative frame units; keyframes "position" move it
  keyframes  also "rot.<bone>" (degrees, added to the bone's rest angle) and
             "ch.<name>" (pose channels such as head_turn 0..1)
  parts[].show  {"channel", "center", "width", "mode"} or a list of them (all must hold):
             drawing swaps such as head turn, torso turn or a facial expression
  motions    secondary motion may target "rot.<bone>" and "ch.<name>" too
  attach     props held by the character (a lantern, a coil of rope), drawn like parts:
             [{"id", "bone", "asset", "width", "pivot", "z", "at": 0..1 along the bone (default 1 = its end),
               "orient": "bone" (follows the bone, default) | "world" (keeps "angle", e.g. 90 = hangs straight down),
               "angle": deg, "axis": "down"}]. Keyframes/motions "rot.<attach id>" add to its angle (a lantern swing).
  contacts   {limb_id: {"mode": "always"|"plants", "blend": s, "plants": [
               {"t0", "t1", "pos": [x, y], "angle": deg, "lift": W units, "toe": deg, "easing"}]}}
             A planted effector does not move for t0 <= t <= t1: that is how feet stay
             locked to the deck. Legs use mode "always" (swing arcs between plants),
             hands use mode "plants" (IK only near a plant, FK pose otherwise).

Units: bone lengths, offsets, part widths and lift are fractions of frame width (W).
Positions are relative frame coordinates (x * W, y * H) like every other layer.
Angles are degrees, 0 = pointing toward the facing direction, 90 = down (y grows down).
"""
import math

from .easing import ease

AXIS = {"down": 90.0, "up": -90.0, "right": 0.0}


def _num(kfs, motions_add, prop, base, t, eval_keyframes):
    return eval_keyframes(kfs, prop, base, t) + motions_add.get(prop, 0.0)


def _blend_angle(a, b, w):
    d = b - a
    d -= 360.0 * math.floor((d + 180.0) / 360.0)  # same in JS (no % on negatives)
    return a + d * w


def contact_state(track, t):
    """Effector target at time t -> (weight, [x, y] relative, angle, lift in W units); weight 0 = FK pose."""
    plants = (track or {}).get("plants") or []
    if not plants:
        return 0.0, None, 0.0, 0.0
    mode = track.get("mode", "always")
    blend = track.get("blend", 0.15)
    for c in plants:
        if c["t0"] <= t <= c["t1"]:
            return 1.0, list(c["pos"]), c.get("angle", 0.0), 0.0
    prev = None
    nxt = None
    for c in plants:
        if c["t1"] < t:
            prev = c
        elif c["t0"] > t and nxt is None:
            nxt = c
    if mode == "always":
        if prev is None:
            return 1.0, list(nxt["pos"]), nxt.get("angle", 0.0), 0.0
        if nxt is None:
            return 1.0, list(prev["pos"]), prev.get("angle", 0.0), 0.0
        span = nxt["t0"] - prev["t1"]
        u = ease(nxt.get("easing", "easeInOutSine"), (t - prev["t1"]) / span if span > 0 else 1.0)
        arc = math.sin(math.pi * u)
        x = prev["pos"][0] + (nxt["pos"][0] - prev["pos"][0]) * u
        y = prev["pos"][1] + (nxt["pos"][1] - prev["pos"][1]) * u
        a0, a1 = prev.get("angle", 0.0), nxt.get("angle", 0.0)
        ang = a0 + (a1 - a0) * u + nxt.get("toe", 22.0) * arc * (1 - 1.6 * u)
        return 1.0, [x, y], ang, nxt.get("lift", 0.0) * arc
    # mode "plants": ramp out of the previous plant or into the next one
    w_out = 1.0 - (t - prev["t1"]) / blend if prev is not None and blend > 0 else 0.0
    w_in = 1.0 - (nxt["t0"] - t) / blend if nxt is not None and blend > 0 else 0.0
    if w_out <= 0 and w_in <= 0:
        return 0.0, None, 0.0, 0.0
    c = prev if w_out >= w_in else nxt
    w = max(w_out, w_in)
    w = w * w * (3 - 2 * w)
    return w, list(c["pos"]), c.get("angle", 0.0), 0.0


def eval_rig(layer, st, t, W, H, eval_keyframes, eval_motions):
    """Joint positions (px) and world angles for every bone, plus per-limb IK info."""
    rig = layer["rig"]
    f = -1.0 if layer.get("facing", 1) < 0 else 1.0
    s = st["scale"]
    kfs = layer.get("keyframes")
    add, _ = eval_motions(layer.get("motions"), t)
    rootx, rooty = st["x"] * W, st["y"] * H
    # IK targets, converted to the rig's local (unflipped) pixel space
    limb_of = {}
    ik = {}
    for lid, limb in (rig.get("limbs") or {}).items():
        w, pos, ang, lift = contact_state((layer.get("contacts") or {}).get(lid), t)
        ik[lid] = {"w": w, "angle": ang}
        if pos is not None:
            ik[lid]["world"] = [pos[0] * W, pos[1] * H - lift * W]
            ik[lid]["local"] = [(ik[lid]["world"][0] - rootx) * f, ik[lid]["world"][1] - rooty]
        for i, b in enumerate(limb["bones"]):
            limb_of[b] = (lid, i)
        if limb.get("effector"):
            limb_of[limb["effector"]] = (lid, 2)
    bones = {}
    for b in rig["bones"]:
        bid = b["id"]
        rot = _num(kfs, add, "rot." + bid, 0.0, t, eval_keyframes)
        length = b.get("length", 0.0) * W * s
        if b.get("parent") is None:
            x, y, a = 0.0, 0.0, b.get("rest", 0.0) + rot
        else:
            p = bones[b["parent"]]
            pa = math.radians(p["a"])
            at = b.get("at", 1.0) * p["len"]
            ox, oy = (b.get("offset") or [0.0, 0.0])
            ox, oy = ox * W * s, oy * W * s
            x = p["x"] + math.cos(pa) * (at + ox) - math.sin(pa) * oy
            y = p["y"] + math.sin(pa) * (at + ox) + math.cos(pa) * oy
            a = p["a"] + b.get("rest", 0.0) + rot
        if bid in limb_of:
            lid, idx = limb_of[bid]
            info = ik[lid]
            if info["w"] > 0 and "local" in info:
                if idx == 0:
                    limb = rig["limbs"][lid]
                    b2 = next(bb for bb in rig["bones"] if bb["id"] == limb["bones"][1])
                    L1, L2 = length, b2.get("length", 0.0) * W * s
                    tx, ty = info["local"]
                    dx, dy = tx - x, ty - y
                    d = math.hypot(dx, dy)
                    lo, hi = abs(L1 - L2) + 1e-6, L1 + L2 - 1e-6
                    dc = min(max(d, lo), hi)
                    base = math.atan2(dy, dx)
                    cosA = (L1 * L1 + dc * dc - L2 * L2) / (2 * L1 * dc) if L1 > 0 and dc > 0 else 1.0
                    A = math.acos(max(-1.0, min(1.0, cosA)))
                    a1 = base - limb.get("bend", 1) * A
                    kx, ky = x + L1 * math.cos(a1), y + L1 * math.sin(a1)
                    ex, ey = x + dc * math.cos(base), y + dc * math.sin(base)
                    info["a1"] = math.degrees(a1)
                    info["a2"] = math.degrees(math.atan2(ey - ky, ex - kx))
                    info["reach_error"] = abs(d - dc)
                    a = _blend_angle(a, info["a1"], info["w"])
                elif idx == 1 and "a2" in info:
                    a = _blend_angle(a, info["a2"], info["w"])
                elif idx == 2:
                    a = _blend_angle(a, info["angle"], info["w"])
        bones[bid] = {"x": x, "y": y, "a": a, "len": length}
    out = {}
    for bid, bn in bones.items():
        wa = bn["a"] if f > 0 else 180.0 - bn["a"]
        ea = math.radians(bn["a"])
        out[bid] = {"x": rootx + f * bn["x"], "y": rooty + bn["y"], "angle": wa,
                    "end": [rootx + f * (bn["x"] + bn["len"] * math.cos(ea)), rooty + bn["y"] + bn["len"] * math.sin(ea)],
                    "local_angle": bn["a"]}
    chans = {}
    for k in rig.get("channels", []):
        chans[k] = _num(kfs, add, "ch." + k, 0.0, t, eval_keyframes)
    limbs = {lid: {"w": v["w"], "target": v.get("world"), "reach_error": v.get("reach_error", 0.0)} for lid, v in ik.items()}
    return {"bones": out, "facing": f, "channels": chans, "limbs": limbs, "scale": s}


def rig_ops(layer, st, cam, W, H, t, eval_keyframes, eval_motions, project):
    """Image ops for a rig layer, back to front by part z."""
    pose = eval_rig(layer, st, t, W, H, eval_keyframes, eval_motions)
    f = pose["facing"]
    skin = layer.get("skin", "")
    from .evaluate import eval_keyframes, eval_motions
    rig_parts = layer["rig"].get("parts", [])
    allp = list(rig_parts) + [dict(a, attached=True) for a in (layer.get("attach") or [])]
    parts = sorted(enumerate(allp), key=lambda ip: (ip[1].get("z", 0), ip[0]))
    add, _ = eval_motions(layer.get("motions"), t)
    ops = []
    for _, part in parts:
        bn = pose["bones"].get(part["bone"])
        if bn is None:
            continue
        alpha = 1.0
        show = part.get("show")
        conds = show if isinstance(show, list) else ([show] if show else [])
        for cond in conds:  # several conditions multiply (e.g. head turn AND expression)
            v = pose["channels"].get(cond["channel"], 0.0)
            if cond.get("mode") == "swap":  # drawing swap (2D head turn), no ghosting
                alpha *= 1.0 if abs(v - cond["center"]) < cond["width"] / 2 else 0.0
            else:
                alpha *= max(0.0, 1.0 - abs(v - cond["center"]) / cond["width"])
        if alpha <= 0.001:
            continue
        rot = f * (bn["local_angle"] - AXIS[part.get("axis", "down")])
        x, y = bn["x"], bn["y"]
        if part.get("attached"):
            extra = _num(layer.get("keyframes"), add, "rot." + part["id"], 0.0, t, eval_keyframes)
            base = part.get("angle", 90.0) if part.get("orient") == "world" else bn["local_angle"]
            rot = f * (base + extra - AXIS[part.get("axis", "down")])
            at = part.get("at", 1.0)
            x = bn["x"] + (bn["end"][0] - bn["x"]) * at
            y = bn["y"] + (bn["end"][1] - bn["y"]) * at
        pl = {"id": layer["id"] + "." + part["id"], "asset": part["asset"].replace("{skin}", skin),
              "width": part["width"], "anchor": part.get("pivot", [0.5, 0.0]),
              "depth": layer.get("depth", 0.5), "parallax": layer.get("parallax", layer.get("depth", 0.5)),
              "blend": "normal"}
        pst = {"x": x / W, "y": y / H, "scale": pose["scale"], "rotation": rot,
               "opacity": st["opacity"] * alpha, "blur": st["blur"], "offset_x": 0.0, "offset_y": 0.0, "reveal": 1.0}
        op = project(pl, pst, cam, W, H)
        op["flip"] = bool(part.get("flip", False)) != (f < 0)
        op["layer"] = layer["id"]
        ops.append(op)
    return ops
