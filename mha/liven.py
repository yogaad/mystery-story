"""Life for the ordinary kit scenes (scenes without a hand-built recipe), so no shot is a still with drifting fog.

  liven(scene, index)   (idempotent: everything it adds is tagged and replaced on the next run, e.g. after a sync)

  - on-screen text appears when its word is spoken (not from frame 0), on a dark pill, with a small rise
  - the main prop (the evidence / subject object) enters: fade + settle, then a warm spotlight comes up on it
  - lamps flicker, a radio's signal light blinks, a light shaft breathes
  - the camera moves toward the prop: push in / lateral drift / pull back, alternating between scenes
"""
from . import recipes
from .compile import compile_scene

TAG = "lv"
FLICKER_IDS = ("k_glow", "k_lamp_glow", "k_dial_glow", "k_lantern_glow")


def _tag(x):
    x[TAG] = True
    return x


def _strip(sc):
    sc["layers"] = [l for l in sc["layers"] if not l["id"].startswith("lv_")]
    for l in sc["layers"]:
        l["keyframes"] = [k for k in l.get("keyframes", []) if not k.get(TAG)]
        l["motions"] = [m for m in l.get("motions", []) if not m.get(TAG)]
        if "lv_opacity" in l:
            l["opacity"] = l.pop("lv_opacity")
    if (sc["camera"].get("style") or "").startswith("manual_lv_"):
        sc["camera"] = {"preset": "subtle_camera_breathing", "intensity": 1.0, "keyframes": [], "motions": []}


def _cue_for(ch, txt):
    words = [w.strip(".,:;!?·—-\"'()").lower() for w in txt.split()]
    for w in sorted((w for w in words if len(w) >= 4 and not w.isdigit()), key=len, reverse=True):
        for c in ch:
            if w in c["text"].lower():
                return c
    for w in words:
        if w.isdigit():
            for c in ch:
                if w in c["text"]:
                    return c
    return ch[0]


def main_prop(sc):
    cand = [l for l in sc["layers"] if l.get("type") != "text" and l.get("asset") and l["role"] in ("evidence", "subject")
            and l.get("visible", True) and not l["id"].startswith(recipes.KEEP_PREFIX)]
    own = [l for l in cand if not l.get("from_kit")]
    return (own or cand or [None])[0]


def liven(sc, index=0):
    _strip(sc)
    ch = recipes.chunks_of(sc)
    dur = float(sc.get("duration", 4.0))
    add_after = []
    # 1. on-screen text on its word
    for t in [l for l in sc["layers"] if l.get("type") == "text" and l["id"].startswith("llm_text_")]:
        c = _cue_for(ch, t.get("text", ""))
        ts = max(0.25, min(dur - 1.0, c["start"] + 0.1))
        t["lv_opacity"] = t.get("opacity", 1.0)
        t["opacity"] = 1.0
        x, y = t["position"]
        t["keyframes"] += [_tag(recipes.kf("opacity", 0.0, 1.0, ts, ts + 0.45, "easeOutCubic")),
                           _tag(recipes.kf("position", [x, y + 0.01], [x, y], ts, ts + 0.65, "easeOutCubic"))]
        bg = recipes.pill(t)
        bg["id"] = "lv_bg_" + t["id"]
        bg["opacity"] = 1.0
        bg["keyframes"] = [_tag(recipes.kf("opacity", 0.0, 1.0, ts, ts + 0.45, "easeOutCubic"))]
        add_after.append((t["id"], bg, True))
    # 2. the prop enters and gets a light on it
    prop = main_prop(sc)
    if prop:
        x, y = prop["position"]
        prop["lv_opacity"] = prop.get("opacity", 1.0)
        op = prop["lv_opacity"]
        prop["opacity"] = op
        prop["keyframes"] += [_tag(recipes.kf("opacity", 0.0, op, 0.3, 0.85, "easeOutCubic")),
                              _tag(recipes.kf("scale", 0.93, 1.0, 0.3, 1.3, "easeOutCubic")),
                              _tag(recipes.kf("position", [x, y + 0.015], [x, y], 0.3, 1.3, "easeOutCubic"))]
        spot = recipes.img("lv_spot", "light", "placeholder/warm_glow.png", (x, y), max(0.5, min(1.2, prop.get("width", 0.5) * 1.6)),
                           depth=prop.get("depth", 0.5), blend="screen", name="Sorot cahaya ke benda utama")
        spot["opacity"] = 0.0
        spot["keyframes"] = [_tag(recipes.kf("opacity", 0.0, 0.55, 1.0, 2.0, "easeInOutSine"))]
        spot["motions"] = [_tag(m) for m in recipes.flicker(0.05, 0.9)]
        add_after.append((prop["id"], spot, False))
        sc["staging"]["focal_point"] = prop["id"]
        sc["staging"].setdefault("primary_motion", "benda utama masuk ke frame dan disorot")
    # 3. practical lights
    for l in sc["layers"]:
        if l["id"] in FLICKER_IDS:
            l["motions"] = l.get("motions", []) + [_tag(m) for m in recipes.flicker(0.07, 0.7)]
        elif l["id"] == "k_signal":   # a radio light that keeps searching
            l["motions"] = l.get("motions", []) + [_tag({"type": "oscillate", "preset": "signal_blink", "start": 0.0, "intensity": 1.0, "ramp": 0.2,
                                                         "channels": [{"prop": "opacity", "amp": 0.35, "period": 1.1, "phase": 0.0, "lag": 0.0}]})]
        elif l["id"] == "k_light_shaft":
            l["motions"] = l.get("motions", []) + [_tag({"type": "oscillate", "preset": "shaft_breathing", "start": 0.0, "intensity": 1.0, "ramp": 0.5,
                                                         "channels": [{"prop": "opacity", "amp": 0.12, "period": 5.5, "phase": 0.0, "lag": 0.0},
                                                                      {"prop": "rotation", "amp": 0.8, "period": 9.0, "phase": 0.2, "lag": 0.0}]})]
    for after_id, layer, text_before in add_after:
        ls = sc["layers"]
        i = next(k for k, l in enumerate(ls) if l["id"] == after_id)
        ls.insert(i if text_before else i + 1, layer)
    # 4. camera toward the prop
    if prop and not sc["camera"].get("keyframes"):
        x, y = prop["position"]
        tgt = [0.5 + 0.35 * (x - 0.5), 0.5 + 0.35 * (min(y, 0.62) - 0.5)]
        dz = min(0.1, 0.035 * dur)
        kind = ("push", "drift", "pull")[index % 3]
        if kind == "push":
            keys = [recipes.kf("zoom", 1.0, 1.0 + dz, 0.2, dur - 0.1, "easeInOutCubic"), recipes.kf("center", [0.5, 0.5], tgt, 0.2, dur - 0.1, "easeInOutCubic")]
        elif kind == "drift":
            keys = [recipes.kf("zoom", 1.06, 1.06 + dz / 2, 0.0, dur, "easeInOutSine"),
                    recipes.kf("center", [tgt[0] - 0.03, tgt[1]], [tgt[0] + 0.03, tgt[1]], 0.0, dur, "easeInOutSine")]
        else:
            keys = [recipes.kf("zoom", 1.0 + dz, 1.0, 0.2, dur - 0.1, "easeInOutCubic"), recipes.kf("center", tgt, [0.5, 0.5], 0.2, dur - 0.1, "easeInOutCubic")]
        sc["camera"] = {"preset": None, "style": "manual_lv_%s_%s" % (kind, prop["id"].replace("k_", "")), "intensity": 1.0,
                        "keyframes": keys, "motions": []}
    compile_scene(sc)
