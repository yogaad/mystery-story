"""Compile authoring presets into explicit keyframes/motions inside the scene JSON.

Authoring fields (kept):   layer.presets, layer.enter, layer.exit, camera.preset
Compiled fields (rebuilt): entries marked {"auto": true} in keyframes/motions

After compile, the scene JSON contains everything the browser preview and the
Python renderer need. Neither engine reads preset files, so both read exactly the
same structure.
"""
import re
import math
import copy

from . import library

AUTO = "auto"


def _strip_auto(items):
    return [i for i in (items or []) if not i.get(AUTO)]


def compile_motion(name, *, intensity=None, delay=None, duration=None, start=None, scene_duration=8.0, seed=0, mode=None):
    """Return ('motion', dict) or ('keyframe', dict) for an animation preset."""
    p = library.animation_presets().get(name)
    if p is None:
        raise KeyError("unknown animation preset: %s" % name)
    inten = p.get("intensity", 1.0) if intensity is None else intensity
    st = p.get("delay", 0.0) if delay is None else delay
    if start is not None:
        st = start
    typ = p["type"]
    if typ == "keyframe":
        dur = p.get("duration", 2.0) if duration is None or duration == "loop" else duration
        dur = dur if isinstance(dur, (int, float)) else 2.0
        return "keyframe", {"property": p["property"], "from": p["from"], "to": p["to"], "start": round(st, 4),
                            "end": round(st + dur, 4), "easing": p.get("easing", "easeInOutSine"), "preset": name, AUTO: True}
    m = {"type": typ, "preset": name, "start": round(st, 4), "intensity": inten, AUTO: True}
    if typ in ("oscillate", "noise", "drift"):
        m["channels"] = copy.deepcopy(p["channels"])
        m["ramp"] = p.get("ramp", 1.0)
        if typ == "noise":
            m["seed"] = seed
    elif typ == "flicker":
        m.update(amount=p.get("amount", 0.2), speed=p.get("speed", 3.0), seed=seed)
    elif typ == "spin_settle":
        m.update(amp=p["amp"], decay=p.get("decay", 2.0), freq=p.get("freq", 1.0), prop=p.get("prop", "rotation"))
    elif typ == "flash":
        m.update(times=[round(st + x, 4) for x in p.get("times", [])], amount=p.get("amount", 1.0),
                 decay=p.get("decay", 8.0), prop="opacity")
        m["start"] = 0.0
    elif typ == "envelope":
        dur = p.get("duration", 1.0) if duration in (None, "loop") else duration
        m.update(duration=dur, delta=copy.deepcopy(p["delta"]), mode=mode or p.get("mode", "in"),
                 easing=p.get("easing", "easeOutQuint"))
    return "motion", m


def compile_layer(layer, scene_duration):
    layer["keyframes"] = _strip_auto(layer.get("keyframes"))
    layer["motions"] = _strip_auto(layer.get("motions"))
    seed = sum(ord(c) for c in layer.get("id", "")) % 997
    specs = list(layer.get("presets", []))
    if layer.get("enter"):
        e = dict(layer["enter"]); e.setdefault("mode", "in"); specs.append(e)
    if layer.get("exit"):
        x = dict(layer["exit"]); x.setdefault("mode", "out")
        dur = x.get("duration") or library.animation_presets().get(x.get("preset", x.get("name")), {}).get("duration", 1.5)
        if not isinstance(dur, (int, float)):
            dur = 1.5
        x.setdefault("start", max(0.0, scene_duration - dur))
        x["duration"] = dur
        specs.append(x)
    for i, spec in enumerate(specs):
        name = spec.get("preset") or spec.get("name")
        kind, item = compile_motion(name, intensity=spec.get("intensity"), delay=spec.get("delay"),
                                    duration=spec.get("duration"), start=spec.get("start"),
                                    scene_duration=scene_duration, seed=seed + i * 31, mode=spec.get("mode"))
        (layer["keyframes"] if kind == "keyframe" else layer["motions"]).append(item)
    return layer


def focus_point(scene):
    fid = (scene.get("staging") or {}).get("focal_point")
    for l in scene.get("layers", []):
        if l.get("id") == fid:
            return list(l.get("position", [0.5, 0.5]))
    return [0.5, 0.5]


MAX_ZOOM_SPEED = 0.035


def compile_camera(scene):
    camv = scene.setdefault("camera", {})
    camv["keyframes"] = _strip_auto(camv.get("keyframes"))
    camv["motions"] = _strip_auto(camv.get("motions"))
    name = camv.get("preset")
    if not name:
        return camv
    p = library.camera_presets().get(name)
    if p is None:
        raise KeyError("unknown camera preset: %s" % name)
    e = dict(p["engine"])
    e.update(camv.get("params") or {})
    dur = float(scene.get("duration", 6.0))
    inten = camv.get("intensity", 1.0)
    delay = e.get("delay", 0.25)
    move_end = delay + max(0.0, dur * e.get("move_fraction", 0.9) - delay)
    focus = focus_point(scene)
    (p0x, p0y), (p1x, p1y) = e["pan"]
    c0 = [0.5 + p0x * inten, 0.5 + p0y * inten]
    tw = e.get("toward_focus", 0.0) * inten
    c1 = [0.5 + (focus[0] - 0.5) * tw + p1x * inten, 0.5 + (focus[1] - 0.5) * tw + p1y * inten]
    z0, z1 = e["zoom"]
    z0, z1 = 1 + (z0 - 1) * inten, 1 + (z1 - 1) * inten
    # MQ10: keep the average zoom speed calm (<= 0.035/s) in short scenes, except a deliberate sudden zoom
    span = move_end - delay
    if name != "sudden_zoom" and span > 0 and abs(z1 - z0) / span > MAX_ZOOM_SPEED:
        z1 = z0 + math.copysign(MAX_ZOOM_SPEED * span, z1 - z0)
    easing = p.get("easing", "easeInOutCubic")
    kf = camv["keyframes"]

    def add(prop, a, b):
        kf.append({"property": prop, "from": a, "to": b, "start": round(delay, 4), "end": round(move_end, 4),
                   "easing": easing, "preset": name, AUTO: True})

    if move_end > delay:
        if c0 != c1:
            add("center", [round(v, 5) for v in c0], [round(v, 5) for v in c1])
        if z0 != z1:
            add("zoom", round(z0, 5), round(z1, 5))
        r0, r1 = e.get("rotation", [0, 0])
        if r0 != r1:
            add("rotation", r0 * inten, r1 * inten)
        if e.get("focus_depth"):
            add("focus_depth", e["focus_depth"][0], e["focus_depth"][1])
    else:
        camv["center"], camv["zoom"] = c0, z0
    if e.get("dof"):
        camv["dof"] = e["dof"]
        if not e.get("focus_depth"):
            camv.setdefault("focus_depth", 0.55)
    if e.get("breathing"):
        _, m = compile_motion("subtle_camera_breathing", intensity=e["breathing"], start=0.0)
        camv["motions"].append(m)
    if e.get("handheld"):
        _, m = compile_motion("restrained_handheld", intensity=e["handheld"], start=0.0, seed=7)
        camv["motions"].append(m)
    return camv


TRANSITION_MASKS = {
    "fog_wipe": "placeholder/mask_fog_wipe.png", "fog_reveal": "placeholder/mask_fog_wipe.png",
    "page_turn": "placeholder/mask_page_turn.png", "paper_texture": "placeholder/mask_page_turn.png",
    "ink": "placeholder/mask_ink.png", "ink_spread": "placeholder/mask_ink.png",
    "radio_interference": "placeholder/mask_radio.png", "shadow": "placeholder/mask_shadow.png",
    "water_ripple": "placeholder/mask_ripple.png", "light_wipe": "placeholder/mask_light.png",
}


def compile_transition(tr):
    """Resolve a transition type to engine fields (mask, color, easing) from data/transitions.json."""
    if not tr:
        return {"type": "cut", "duration": 0.0}
    typ = tr.get("type", "cut")
    spec = library.transitions().get(typ, {})
    eng = spec.get("engine", {})
    tr["mask"] = eng.get("mask", TRANSITION_MASKS.get(typ))
    if eng.get("color"):
        tr["color"] = eng["color"]
    if eng.get("render"):
        tr["render_as"] = eng["render"]
    tr.setdefault("easing", eng.get("easing", "easeInOutSine"))
    if typ in ("cut", "match_cut", "sound_bridge", "pull_out", "impact_cut", "silence_drop"):
        tr["render_as"] = "cut"
    if tr.get("duration") is None:
        tr["duration"] = spec.get("duration", 0.6)
    return tr


_ILLUS_IDS = ("lbl_illus", "lbl_ai_", "thumb_lbl", "as_label_ai")
_ILLUS_TAIL = re.compile(r"\s*[·|\-]\s*ilustrasi\b.*$", re.I)


def strip_illustration_labels(scene):
    """No "Ilustrasi AI" / "ILUSTRASI · bukan arsip asli" / "Rute ilustrasi" ... wording on screen (user, Dec 18), also in
    projects saved before: such label layers and their dark pills go; a trailing " · ilustrasi ..." is cut off a text
    (the OSM credit stays). MITOS / FIKSI and TEORI labels are not touched. Returns the ids removed."""
    drop = set()
    for l in scene.get("layers", []):
        lid = l.get("id") or ""
        if lid.startswith(_ILLUS_IDS):
            drop.add(lid)
            continue
        txt = l.get("text")
        if l.get("type") == "text" and isinstance(txt, str) and "ilustrasi" in txt.lower():
            cut = _ILLUS_TAIL.sub("", txt).strip()
            if cut and "ilustrasi" not in cut.lower():
                l["text"] = cut
            else:
                drop.add(lid)
    if drop:
        scene["layers"] = [l for l in scene["layers"] if l.get("id") not in drop and l.get("id") not in {"bg_" + d for d in drop}]
    return sorted(drop)


def compile_scene(scene):
    from .subtitles import auto_chunks
    strip_illustration_labels(scene)
    dur = float(scene.get("duration", 6.0))
    sub = scene.setdefault("subtitles", {})
    if sub.get("auto", True):
        sub["chunks"] = auto_chunks(scene.get("narration", ""), dur)
    from .rig_actions import compile_rig_layer, apply_occluders
    for layer in scene.get("layers", []):
        if layer.get("type") == "rig":
            compile_rig_layer(layer, dur)
        else:
            compile_layer(layer, dur)
    apply_occluders(scene)
    compile_camera(scene)
    if scene.get('motion_v2'):
        from .motion_v2 import style
        style(scene)
    scene["transition_in"] = compile_transition(scene.get("transition_in"))
    scene["transition_out"] = compile_transition(scene.get("transition_out"))
    return scene


def compile_project(project):
    for sc in project.get("scenes", []):
        compile_scene(sc)
    return project
