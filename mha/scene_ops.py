"""Scene operations shared by the editor API and the storyboard generator."""
import copy
import math
import os
import uuid

from . import library, models
from .compile import compile_scene


def _layer_from_spec(spec, prefix="k_"):
    spec = copy.deepcopy(spec)
    lid = prefix + spec.pop("id")
    role = spec.pop("role")
    asset = spec.pop("asset", None)
    layer = models.new_layer(lid, role, asset, **spec)
    layer["from_kit"] = prefix == "k_"
    return layer


def apply_kit(scene, kit_id, keep_user_layers=True):
    """Replace kit layers (and default kit subject) with the given kit; keep user layers.
    User layers are inserted just before the kit's foreground/atmosphere-front layers so
    occlusion still works (subjects stay behind foreground obstruction)."""
    kit = library.scene_kits().get(kit_id)
    if kit is None:
        raise KeyError("kit tidak dikenal: " + kit_id)
    user = [l for l in scene.get("layers", []) if not l.get("from_kit")] if keep_user_layers else []
    kit_layers = [_layer_from_spec(s) for s in kit["layers"]]
    # split index: first layer with depth >= 0.75 (front fog, foreground, particles), vignette always last
    split = next((i for i, l in enumerate(kit_layers) if l["depth"] >= 0.75 or l["id"] == "k_vignette"), len(kit_layers))
    overlays = [l for l in user if l["role"] == "overlay" or l.get("type") == "text"]
    body = [l for l in user if l not in overlays]
    scene["layers"] = kit_layers[:split] + body + kit_layers[split:] + overlays
    scene["background"] = {"dict_id": scene.get("background", {}).get("dict_id"), "kit": kit_id, "description": kit["label"]}
    scene["grade"] = copy.deepcopy(kit["grade"])
    scene["color_palette"] = kit.get("color_palette") or scene.get("color_palette", [])
    scene.setdefault("lighting", {})["key"] = kit.get("lighting", "")
    scene.setdefault("atmosphere", {})["mood"] = kit.get("mood", "")
    focal = kit.get("focal_hint")
    st = scene.setdefault("staging", {})
    if focal and not any(l["id"] == st.get("focal_point") for l in body):
        st["focal_point"] = "k_" + focal
    return compile_scene(scene)


def add_object(scene, obj_id, position=None, depth=None, name=None):
    o = library.object_library().get(obj_id)
    if o is None:
        raise KeyError("objek tidak dikenal: " + obj_id)
    base = obj_id + "_" + uuid.uuid4().hex[:4]
    pos = position or [0.5, 0.55]
    d = depth if depth is not None else {"character": 0.6, "evidence": 0.65, "subject": 0.55}.get(o["role"], 0.6)
    main = models.new_layer(base, o["role"], o["asset"], name=name or o["label"], width=o["width"], anchor=list(o["anchor"]),
                            position=list(pos), depth=d, presets=copy.deepcopy(o.get("presets", [])), visibility=o.get("visibility", "clear"),
                            tags=list(o.get("tags", [])), library_id=obj_id)
    new = [main]
    for part in o.get("parts", []):
        new.append(models.new_layer(base + "_" + part["suffix"], part.get("role", o["role"]), part["asset"], name=o["label"] + " " + part["suffix"],
                                    width=o["width"] * part.get("width_mul", 1.0), anchor=list(o["anchor"]), position=list(pos), depth=d,
                                    blend=part.get("blend", "normal"), presets=[{"name": n} for n in part.get("presets", [])], library_id=obj_id))
    layers = scene.setdefault("layers", [])
    # insert before first foreground/front layer
    idx = next((i for i, l in enumerate(layers) if l.get("depth", 0) >= 0.75 or l["id"] == "k_vignette" or l.get("type") == "text"), len(layers))
    layers[idx:idx] = new
    compile_scene(scene)
    return new


def add_character(scene, rig_id, skin, position=None, facing=1, name=None, layer_id=None):
    """Add a rig character standing at `position` (ground point [x, y]); actions are added later."""
    rig = library.rigs().get(rig_id)
    if rig is None:
        raise KeyError("rig tidak dikenal: " + rig_id)
    gx, gy = position or [0.5, 0.705]
    lid = layer_id or "char_%s_%s" % (skin, uuid.uuid4().hex[:4])
    layer = models.new_layer(lid, "character", None, type="rig", name=name or rig["skins"].get(skin, skin).split(":")[0],
                             rig=copy.deepcopy(rig), rig_id=rig_id, skin=skin, facing=facing, depth=0.5, visibility="clear",
                             start_pose={"feet": {"L": [gx - 0.02 * facing, gy], "R": [gx + 0.02 * facing, gy]}}, actions=[])
    layers = scene.setdefault("layers", [])
    idx = next((i for i, l in enumerate(layers) if l.get("depth", 0) >= 0.75 or l["id"] == "k_vignette" or l.get("type") == "text"), len(layers))
    layers.insert(idx, layer)
    compile_scene(scene)
    return layer


def add_extra(scene, rig_id, skin, position=None, scale=1.0, facing=1, enter_time=None, name=None, layer_id=None, depth=0.45):
    """Add a figuran (extra): the same rig layer as a character, marked cast "extra", with its own scale,
    facing and entry time. Extras have no dialogue and must not become the focal point (validator EXT*)."""
    fig = library.figuran()
    if skin in fig.get("skins", {}) and fig["skins"][skin].get("rig", rig_id) != rig_id:
        raise KeyError("skin %s bukan untuk rig %s" % (skin, rig_id))
    layer = add_character(scene, rig_id, skin, position=position, facing=facing, name=name or (fig.get("skins", {}).get(skin) or {}).get("label"),
                          layer_id=layer_id or "extra_%s_%s" % (skin, uuid.uuid4().hex[:4]))
    layer.update({"cast": "extra", "scale": scale, "depth": depth})
    if enter_time:
        layer["enter_time"] = float(enter_time)
    compile_scene(scene)
    return layer


def attach_prop(scene, layer_id, prop_key, attach_id=None, **override):
    """Attach a prop from data/figuran.json (e.g. the lantern) to a bone of a rig layer (layer.attach)."""
    prop = library.figuran()["props"].get(prop_key)
    if not prop or "attach" not in prop:
        raise KeyError("properti lampiran tidak dikenal: " + prop_key)
    layer = next(l for l in scene["layers"] if l["id"] == layer_id and l.get("type") == "rig")
    a = dict(prop["attach"], id=attach_id or prop_key, asset=prop["asset"], prop=prop_key)
    a.update(override)
    layer.setdefault("attach", []).append(a)
    compile_scene(scene)
    return a


def add_line(scene, a, b, layer_id="line", before=None, W=1080, H=1920, depth=0.5, name=None):
    """A taut rope between frame points a and b (relative units): the line image stretched and rotated."""
    prop = library.figuran()["props"]["line_taut"]
    dx, dy = (b[0] - a[0]) * W, (b[1] - a[1]) * H
    full = prop.get("length_px", 1600)  # the image is a fixed-thickness rope this long (at W=1080); show only what is needed
    layer = models.new_layer(layer_id, "midground", prop["asset"], name=name or prop["label"], width=full / 1080.0,
                             anchor=[0.0, 0.5], position=list(a), rotation=round(math.degrees(math.atan2(dy, dx)), 3),
                             reveal=round(min(1.0, math.hypot(dx, dy) * 1080.0 / W / full), 5), depth=depth, visibility="clear")
    layers = scene["layers"]
    idx = next((i for i, l in enumerate(layers) if l["id"] == before), len(layers)) if before else len(layers)
    layers.insert(idx, layer)
    compile_scene(scene)
    return layer


def add_action(scene, layer_id, action, start=None, end=None, params=None, dict_id=None):
    """Append a character action (walk_steps, stop_settle, head_turn, climb_aboard) to a rig layer."""
    spec = library.character_actions().get(action)
    if spec is None:
        raise KeyError("aksi tidak dikenal: " + action)
    layer = next((l for l in scene["layers"] if l["id"] == layer_id and l.get("type") == "rig"), None)
    if layer is None:
        raise KeyError("pilih layer karakter (rig)")
    acts = layer.setdefault("actions", [])
    t0 = start if start is not None else (max([a["end"] for a in acts], default=0.0))
    t1 = end if end is not None else t0 + spec["default_duration"]
    p = copy.deepcopy(spec["params"])
    p.update(params or {})
    from .rig_actions import ACTIONS
    acts.append({"action": action, "dict_id": dict_id or ACTIONS[action]["dict_id"], "start": round(t0, 3), "end": round(t1, 3), "params": p})
    compile_scene(scene)
    return acts[-1]


def add_scene(project, after_index=None, kit_id="open_sea_empty", narration="", validity="fact"):
    n = len(project["scenes"]) + 1
    sc = models.new_scene(n, narration=narration, validity=validity, duration=5.0)
    sc["id"] = "sc_" + uuid.uuid4().hex[:6]
    apply_kit(sc, kit_id)
    idx = len(project["scenes"]) if after_index is None else after_index + 1
    project["scenes"].insert(idx, sc)
    models.retime(project)
    return sc


def find_scene(project, scene_id):
    for sc in project["scenes"]:
        if sc["id"] == scene_id:
            return sc
    raise KeyError("scene tidak ditemukan: " + scene_id)


def apply_atmosphere(scene, atmo_id):
    a = library.atmosphere_presets().get(atmo_id)
    if a is None:
        raise KeyError("atmosfer tidak dikenal: " + atmo_id)
    prefix = "a_%s_" % atmo_id
    scene["layers"] = [l for l in scene.get("layers", []) if not l["id"].startswith(prefix)]
    new = [_layer_from_spec(dict(s, id=atmo_id + "_" + s["id"]), prefix="a_") for s in a["layers"]]
    for l in new:
        l["from_kit"] = False
        l["atmosphere_preset"] = atmo_id
    layers = scene["layers"]
    vign = next((i for i, l in enumerate(layers) if l["id"] == "k_vignette" or l.get("type") == "text"), len(layers))
    back = [l for l in new if l["depth"] < 0.5]
    front = [l for l in new if l["depth"] >= 0.5]
    first_subject = next((i for i, l in enumerate(layers) if l["role"] in ("subject", "character", "evidence")), vign)
    layers[vign:vign] = front
    layers[first_subject:first_subject] = back
    presets = scene.setdefault("atmosphere", {}).setdefault("presets", [])
    if atmo_id not in presets:
        presets.append(atmo_id)
    return compile_scene(scene)


def _apply_figuran(scene, e, ref, layer_id):
    """Figuran entries: rig / skin add an extra, actions and props go on an extra (one is added if needed)."""
    t, key = ref.get("type"), ref.get("key")
    skins = library.figuran().get("skins", {})

    def target():
        rigs = [l for l in scene["layers"] if l.get("type") == "rig"]
        return next((l for l in rigs if l["id"] == layer_id), None) or next((l for l in rigs if l.get("cast") == "extra"), None) \
            or add_extra(scene, "sailor", next(iter(skins)), position=[0.3, 0.72], scale=0.8)

    if t == "rig":
        add_extra(scene, key, next(s for s, v in skins.items() if v.get("rig", key) == key), position=[0.3, 0.72], scale=0.8)
    elif t == "skin":
        add_extra(scene, ref["rig"], key, position=[0.3, 0.72], scale=0.8)
    elif t == "rig_action":
        add_action(scene, target()["id"], key, dict_id=e["id"])
    elif t == "attach":
        attach_prop(scene, target()["id"], key)
    elif t == "line":
        add_line(scene, [0.1, 0.6], [0.4, 0.72], layer_id="line_" + uuid.uuid4().hex[:4])


def apply_entry(scene, entry_id, layer_id=None):
    """Apply a dictionary entry to a scene through its engine_ref."""
    e = library.dictionary().get(entry_id)
    if e is None:
        raise KeyError("entri kamus tidak dikenal: " + entry_id)
    ref = e.get("engine_ref") or {}
    t, key = ref.get("type"), ref.get("key")
    if e.get("group") == "figuran":
        _apply_figuran(scene, e, ref, layer_id)
    elif t == "kit":
        apply_kit(scene, key)
        scene["background"]["dict_id"] = entry_id
    elif t == "camera":
        own = [k for k in scene.get("camera", {}).get("keyframes", []) if not k.get("auto")]
        scene["camera"] = {"preset": key, "intensity": 1.0, "keyframes": own, "motions": []}
    elif t == "motion":
        fid = (scene.get("staging") or {}).get("focal_point")
        target = next((l for l in scene["layers"] if l["id"] == layer_id), None) or next(
            (l for l in scene["layers"] if l["id"] == fid), None)
        if target is None:
            raise KeyError("pilih layer untuk preset gerak")
        target.setdefault("presets", []).append({"name": key})
    elif t == "transition":
        spec = library.transitions().get(key, {})
        scene["transition_in"] = {"type": key, "duration": spec.get("duration", 0.6)}
    elif t == "atmosphere":
        apply_atmosphere(scene, key)
    elif t == "rig":
        add_character(scene, key, ref.get("skin", ""))
    elif t == "rig_action":
        rig = next((l for l in scene["layers"] if l["id"] == layer_id and l.get("type") == "rig"), None) or next(
            (l for l in scene["layers"] if l.get("type") == "rig"), None)
        if rig is None:  # an action needs a character: place the default one
            rig = add_character(scene, "sailor", "mate")
        add_action(scene, rig["id"], key, dict_id=entry_id)
    elif t == "object":
        add_object(scene, key)
    elif t == "sound":
        snd = library.sound_library()["sounds"][key]
        if snd.get("loopable"):
            scene.setdefault("ambience", []).append({"sound_id": key, "volume": snd["volume_default"]})
        else:
            scene.setdefault("sound_effects", []).append({"sound_id": key, "start": 0.5, "volume": snd["volume_default"], "role": "primary"})
    else:
        raise KeyError("entri tanpa engine_ref")
    refs = scene.setdefault("dictionary_refs", [])
    if entry_id not in refs:
        refs.append(entry_id)
    return compile_scene(scene)


def _kf(prop, a, b, s, e, easing="easeInOutSine"):
    return {"property": prop, "from": a, "to": b, "start": round(s, 3), "end": round(e, 3), "easing": easing}


def ensure_stock():
    """The two plain helper pictures under the gitignored assets/scenes/collage, made when missing: dim.png (black, under
    a photo card) and thumb_shade.png (dark top fading out, behind the thumbnail CTA). thumb_shade was never made by code
    before Dec 18, so a fresh server drew a grey box with a red X on the first frames."""
    from PIL import Image
    d = os.path.join(library.ASSETS, "scenes", "collage")
    os.makedirs(d, exist_ok=True)
    if not os.path.exists(os.path.join(d, "dim.png")):
        Image.new("RGBA", (108, 192), (0, 0, 0, 255)).save(os.path.join(d, "dim.png"))
    if not os.path.exists(os.path.join(d, "thumb_shade.png")):
        im = Image.new("RGBA", (108, 192), (0, 0, 0, 0))
        for y in range(192):
            a = max(0.0, 1.0 - y / 96.0)
            im.paste((0, 0, 0, int(185 * a * a)), (0, y, 108, y + 1))
        im.save(os.path.join(d, "thumb_shade.png"))


def picture_layer_ids(name):
    """Every layer id a scene picture (add_ai_card) may own."""
    return {"ai_bg_" + name, "ai_dim_" + name, "ai_" + name, "lbl_ai_" + name}


def add_ai_card(scene, name, t_in=None, t_out=None, move="zoom_in", fade=0.45, width=0.9, y=0.43, tilt=-1.2, label=None,
                style=None):
    """Put a scene picture (AI collage or footage photo, assets/scenes/collage/<name>...) on the scene from t_in to t_out,
    always moving (zoom_in, zoom_out, pan_right, pan_up), with a small "Foto arsip" label only when label is given (no "Ilustrasi AI" label: user, Dec 18).
    Replaces an earlier picture of the same name. Returns the picture layer.

    style "full" (default): the full-bleed 9:16 frame (<name>_full.png) covers the whole screen; the move never shows an
        edge (scale >= 1.02). A picture that starts at the scene start is there from frame 0 (the scene transition brings
        it in), so the drawn kit under it never flashes.
    style "card" (only when the scene asks: scene["picture_style"] == "card"): the old tilted photo card
        (<name>_card.png) over the same picture full-bleed and darkened, so no dead space or other drawing shows round it.
    The picture file must exist (FileNotFoundError otherwise): a missing picture is never replaced by a placeholder."""
    from . import ai_images
    style = style or scene.get("picture_style") or "full"
    dur = float(scene.get("duration", 4.0))
    t_in = 0.0 if t_in is None else max(0.0, float(t_in))
    t_out = dur if t_out is None else min(float(t_out), dur)
    ends = t_out < dur - 0.05
    starts = t_in > 0.05
    ids = picture_layer_ids(name)
    scene["layers"] = [l for l in scene["layers"] if l["id"] not in ids]
    full_asset = ai_images.ensure_full(name)

    def envelope(peak):
        k = [_kf("opacity", 0.0, peak, t_in, t_in + fade, "easeOutCubic")] if starts else []
        if ends:
            k.append(_kf("opacity", peak, 0.0, t_out - fade, t_out, "easeInCubic"))
        return k
    span = (t_in, t_out)

    def moving(layer, y0=0.5, s0=1.0):
        """Ken Burns on a full-frame layer: scale stays >= 1.02 + the pan, so no edge of the picture comes into view."""
        if move == "zoom_out":
            return [_kf("scale", s0 * 1.10, s0 * 1.02, *span)]
        if move == "pan_right":
            return [_kf("position", [0.52, y0], [0.48, y0], *span), _kf("scale", s0 * 1.06, s0 * 1.08, *span)]
        if move == "pan_up":
            return [_kf("position", [0.5, y0 + 0.015], [0.5, y0 - 0.015], *span), _kf("scale", s0 * 1.05, s0 * 1.07, *span)]
        return [_kf("scale", s0 * 1.02, s0 * 1.10, *span)]

    ls = scene["layers"]
    i = next((n for n, x in enumerate(ls) if x["id"] == "k_vignette" or x.get("type") == "text"), len(ls))
    if style == "card":
        if not os.path.exists(os.path.join(library.ASSETS, "scenes", "collage", name + "_card.png")):
            raise FileNotFoundError("kartu gambar '%s' belum ada" % name)
        back = models.new_layer("ai_bg_" + name, "overlay", full_asset, name="Gambar penuh di balik kartu", width=1.0, depth=0.0)
        back["opacity"] = 0.0 if starts else 1.0
        back["keyframes"] = envelope(1.0) + moving(back)
        ensure_stock()
        dim = models.new_layer("ai_dim_" + name, "overlay", "scenes/collage/dim.png", name="Gelapkan gambar di balik kartu",
                               width=1.3, depth=0.0)
        dim["opacity"], dim["keyframes"] = (0.0 if starts else 0.55), envelope(0.55)
        card = models.new_layer("ai_" + name, "overlay", "scenes/collage/%s_card.png" % name, name="Kartu foto: " + name,
                                width=width, position=[0.5, y], rotation=tilt, depth=0.0)
        card["opacity"] = 0.0 if starts else 1.0
        card["keyframes"] = envelope(1.0) + [_kf("scale", 0.97, 1.04, *span)]
        ls[i:i] = [back, dim, card]
    else:
        card = models.new_layer("ai_" + name, "overlay", full_asset, name="Gambar penuh layar: " + name,
                                width=1.0, position=[0.5, 0.5], depth=0.0)
        card["opacity"] = 0.0 if starts else 1.0
        card["keyframes"] = envelope(1.0) + moving(card)
        card["picture_style"] = "full"
        ls[i:i] = [card]
    if label and "ilustrasi" not in label.lower():
        lab = models.new_layer("lbl_ai_" + name, "overlay", None, type="text", name="Label gambar", position=[0.95, 0.035], depth=0.0)
        lab.update({"text": label, "size": 0.019, "color": "#e7e2d6", "align": "right", "font": "sans", "tracking": 0.0,
                    "opacity": 0.0 if starts else 1.0, "keyframes": envelope(1.0)})
        ls.append(lab)
    return card


def add_thumbnail(scene, name, lines, hold=0.3, accent_last=True):
    """Thumbnail frame at the very start of a scene: the full-screen AI image (assets/scenes/collage/<name>.png) with
    a short CTA (5-7 words, given as 1-3 lines), shown for `hold` seconds and then cut away. The image still moves
    (a slow push), with no label. Replaces an earlier thumbnail. Returns the image layer."""
    from . import ai_images
    try:
        asset = ai_images.ensure_full(name)
    except OSError:
        asset = "scenes/collage/%s.png" % name
    scene["layers"] = [l for l in scene["layers"] if not l["id"].startswith("thumb_")]
    hold = float(hold)
    off = [_kf("opacity", 1.0, 0.0, max(0.0, hold - 0.02), hold, "linear")]
    im = models.new_layer("thumb_" + name, "overlay", asset, name="Thumbnail: " + name,
                          width=1.0, position=[0.5, 0.5], depth=0.0)
    im["keyframes"] = off + [_kf("scale", 1.0, 1.025, 0.0, hold, "linear")]
    ensure_stock()
    shade = models.new_layer("thumb_shade", "overlay", "scenes/collage/thumb_shade.png", name="Bayangan teks thumbnail",
                             width=1.0, position=[0.5, 0.5], depth=0.0)
    shade["keyframes"] = list(off)
    ls = scene["layers"]
    i = next((n for n, x in enumerate(ls) if x.get("type") == "text"), len(ls))
    ls[i:i] = [im, shade]
    n = len(lines)
    y0 = 0.2 - 0.045 * (n - 1)
    for j, t in enumerate(lines):
        last = accent_last and j == n - 1 and n > 1
        l = models.new_layer("thumb_txt_%d" % j, "overlay", None, type="text", name="CTA thumbnail", position=[0.5, y0 + 0.09 * j], depth=0.0)
        l.update({"text": t, "size": 0.092 if last else 0.07, "color": "#ffd23f" if last else "#ffffff", "align": "center",
                  "font": "sans", "weight": 900 if last else 800, "tracking": 0.0, "stroke": 0.09, "stroke_color": "#0b0b0b",
                  "keyframes": list(off)})
        ls.append(l)
    return im
