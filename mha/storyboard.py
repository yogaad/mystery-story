"""Storyboard generator: script lines -> layered, animated scenes (scene JSON).

Rules come from data/ (templates, kits, validity styles, staging rules), so the
generator stays data-driven:
- each narration sentence gets a visual partner (kit + optional evidence object)
- validity drives look: fact = clear/stable, myth = sepia + paper + label,
  theory = blue fog + label, interpretation = desaturated silhouettes, question = static hold
- camera: never the same preset twice in a row, max 2 zoom-type scenes in a row,
  allowed/forbidden per validity
- transitions follow visual relations (map->sea match cut, radio->fog fog wipe,
  page->history page turn, cabin->archive light fade, close-up->wide pull out,
  fact->myth paper texture, theory->question fog reveal); >= 60% cut-family
- emotion curve [7,4,5,6,8,7,5,8,9,8] resampled to the scene count
"""
import copy
import re

from . import library, models, prompts, scene_ops
from .compile import compile_scene
from .models import word_count

ZOOM_PRESETS = {"slow_push_in", "slow_pull_out", "extreme_pull_out", "sudden_zoom", "cinematic_push", "cinematic_pull", "push_to_detail",
                "camera_stops_before_object"}
CUT_FAMILY = {"cut", "match_cut", "sound_bridge", "pull_out", "impact_cut", "silence_drop", "reverse_reveal", "freeze_frame",
              "evidence_montage", "ending_hold", "object_wipe"}
SFX_KEYWORDS = [
    (("radio", "sinyal", "transmisi", "sos", "pesan"), "radio_static"), (("log", "catatan", "buku", "jurnal", "halaman"), "paper_page_turn"),
    (("menulis", "ditulis", "tulisan"), "ink_pen_scratch"), (("jam", "waktu", "pukul"), "clock_tick"),
    (("sekoci",), "ocean_hull_lap"), (("tong", "alkohol", "muatan", "palka"), "metal_hatch_clank"), (("salju", "gunung", "angin"), "wind_low"),
    (("badai", "petir", "guntur", "waterspout"), "thunder_distant"), (("lonceng",), "ship_bell_distant"),
    (("langkah", "berjalan"), "footsteps_wood"), (("air", "pompa", "bocor"), "water_bilge_slosh"), (("foto", "koran", "cerpen", "arsip"), "archive_crackle"),
]
AMBIENCE_BY_GROUP = {"laut": "ocean_open_day", "kapal": "ocean_hull_lap", "interior": "silence_room_tone", "arsip": "archive_crackle",
                     "peta": "silence_room_tone", "pantai": "ocean_calm_night", "darat": "wind_low", "abstrak": "low_drone_sea"}
VISUAL_QUESTION = {"hook": "Apa yang salah dari gambar ini?", "context": "Di mana dan kapan?", "escalation": "Detail apa yang tidak cocok?",
                   "evidence": "Apa yang dikatakan benda ini?", "contradiction": "Mana catatan, mana cerita?", "myth": "Dari mana cerita ini berasal?",
                   "theory": "Mungkinkah begitu?", "climax": "Apa yang tetap tidak terjelaskan?", "open_ending": "Ke mana mereka pergi?"}


def _text(s):
    return (s or "").lower()


def has_word(text, word):
    """Whole-word match (so 'tent' does not match 'tentang', 'jam' not 'Benjamin')."""
    return re.search(r"(?<![\w])" + re.escape(word) + r"(?![\w])", text) is not None


def resample(curve, n):
    if n <= 1:
        return curve[:1]
    return [curve[round(i * (len(curve) - 1) / (n - 1))] for i in range(n)]


def group_lines(lines, max_scenes=12, min_words=6):
    """Merge very short consecutive lines of the same validity so scenes are not too fast."""
    groups = []
    for ln in lines:
        if groups and (word_count(groups[-1][-1]["text"]) < min_words or word_count(ln["text"]) < min_words) \
                and groups[-1][-1]["validity"] == ln["validity"] and len(groups) >= 1 and ln["beat"] not in ("hook", "open_ending") \
                and groups[-1][-1]["beat"] != "hook":
            groups[-1].append(ln)
        else:
            groups.append([ln])
    while len(groups) > max_scenes:
        # merge the shortest adjacent same-validity pair
        best = None
        for i in range(1, len(groups)):
            if groups[i][0]["validity"] == groups[i - 1][-1]["validity"]:
                w = sum(word_count(l["text"]) for l in groups[i] + groups[i - 1])
                best = (w, i) if best is None or w < best[0] else best
        if best is None:
            break
        i = best[1]
        groups[i - 1].extend(groups.pop(i))
    return groups


def pick_kit(text, beat_spec, validity, prev_kit, notes_text, used_kits=(), story_text=""):
    used_kits = list(used_kits)
    kits = library.scene_kits()
    t = _text(text)
    best, best_score = None, -1e9
    pref = (beat_spec or {}).get("kits", [])
    for k, kit in kits.items():
        score = sum(2.0 for tag in kit.get("tags", []) if has_word(t, tag))
        if k in pref:
            score += 1.5 - 0.3 * pref.index(k)
        score += min(3, sum(1 for tag in kit.get("tags", []) if has_word(story_text, tag))) * 0.8
        # a place kit that nothing in the story mentions does not belong in it (no sea in a mountain story)
        if kit.get("group") not in ("arsip", "peta", "abstrak", "interior") and \
                not any(has_word(story_text + " " + notes_text, tag) for tag in kit.get("tags", [])):
            score -= 2.0
        if validity == "fact" and not kit.get("fact_safe", True):
            score -= 5
        if validity == "myth" and k == "newspaper_desk":
            score += 1.0
        if validity == "question" and kit.get("group") == "abstrak":
            score += 1.0
        if k == prev_kit:
            score -= 2.5
        score -= 1.8 * used_kits.count(k)
        if k == "sea_night_ship" and validity == "fact" and not any(w in notes_text for w in ("malam", "night")):
            score -= 3  # do not invent night time for a fact scene
        if score > best_score:
            best, best_score = k, score
    return best


def pick_camera(beat_spec, kit_id, validity, prev_cams):
    styles = library.validity_styles().get(validity, {})
    allowed, forbidden = styles.get("camera_allowed"), set(styles.get("camera_forbidden", []))
    kit = library.scene_kits().get(kit_id, {})
    cands = list((beat_spec or {}).get("camera", [])) + list(kit.get("camera_suggestions", [])) + ["parallax_drift", "subtle_camera_breathing", "locked_off"]
    zoom_streak = 0
    for c in reversed(prev_cams):
        if c in ZOOM_PRESETS:
            zoom_streak += 1
        else:
            break
    for c in cands:
        if c in forbidden or (allowed and c not in allowed):
            continue
        if prev_cams and c == prev_cams[-1]:
            continue
        if c in ZOOM_PRESETS and zoom_streak >= 2:
            continue
        if c == "sudden_zoom" and "sudden_zoom" in prev_cams:
            continue
        return c
    return "subtle_camera_breathing"


def pick_transition(prev, cur, beat_spec):
    """Transition by visual/meaning relation between two scenes."""
    if prev is None:
        return "cut"
    pk, ck = prev["background"]["kit"] or "", cur["background"]["kit"] or ""
    pkit, ckit = library.scene_kits().get(pk, {}), library.scene_kits().get(ck, {})
    pv, cv = prev["validity"], cur["validity"]
    if pv == "theory" and cv == "question":
        return "fog_reveal"
    if cv == "myth" and pv != "myth":
        return "paper_texture"
    if pv == "myth" and cv != "myth":
        return "page_turn" if ckit.get("group") in ("arsip", "peta") else "cut"
    if pk == "map_table_overhead" and ckit.get("group") == "laut":
        return "match_cut"
    if pk == "radio_room" and any("fog" in l["id"] for l in cur["layers"]):
        return "fog_wipe"
    if pk in ("newspaper_desk",) or (pkit.get("group") == "arsip" and ckit.get("group") in ("laut", "kapal", "pantai")):
        return "page_turn"
    if pkit.get("group") == "interior" and ckit.get("group") == "arsip":
        return "light_fade"
    if pk in ("evidence_table_overhead",) and ckit.get("group") in ("laut", "darat", "pantai"):
        return "pull_out"
    if cv == "theory" and pv != "theory":
        return "fog_wipe"
    if cur["beat"] == "climax":
        return "silence_drop"
    return (beat_spec or {}).get("transition_in") if (beat_spec or {}).get("transition_in") in CUT_FAMILY else "cut"


def find_objects(text, kit_id, validity, notes_text, limit=2):
    objs = library.object_library()
    t = _text(text)
    found = []
    for oid, o in objs.items():
        if o["role"] == "character":
            continue
        if any(has_word(t, tag) for tag in o.get("tags", [])):
            # fact scenes: the object must also appear in the research notes
            if validity == "fact" and not any(has_word(notes_text, tag) for tag in o.get("tags", [])):
                continue
            found.append(oid)
    kit_assets = {l.get("asset") for l in library.scene_kits().get(kit_id, {}).get("layers", [])}
    found = [f for f in found if objs[f]["asset"] not in kit_assets]
    return found[:limit]


def add_label(scene, text, y=0.07):
    scene["layers"] = [l for l in scene["layers"] if l["id"] != "validity_label"]
    if not text:
        return
    scene["layers"].append(models.new_layer("validity_label", "overlay", None, type="text", text=text, position=[0.5, y], size=0.024,
                                            color="#e7e2d6", opacity=0.85, tracking=0.12, enter={"preset": "slow_reveal", "start": 0.2}))


def build_scene(idx, lines, beat_spec, prev, prev_cams, intensity, project, notes_text, settings, used_kits=()):
    text = " ".join(l["text"] for l in lines)
    validity = lines[0]["validity"]
    beat = lines[0]["beat"] or "context"
    sc = models.new_scene(idx + 1, narration=text, validity=validity, beat=beat)
    sc["id"] = "sc_%02d" % (idx + 1)
    sc["source_ids"] = sorted({s for l in lines for s in l.get("source_ids", [])})
    sc["evidence_level"] = {"fact": "documented" if sc["source_ids"] else "reported", "myth": "fictional", "theory": "speculative",
                            "interpretation": "unknown", "question": "unknown"}[validity]
    sc["script_line_ids"] = [l["id"] for l in lines]
    story = _text(project.get("topic", "") + " " + project.get("title", "") + " " + project.get("mystery_type", ""))
    kit = pick_kit(text, beat_spec, validity, prev["background"]["kit"] if prev else None, notes_text, used_kits, story)
    objs = find_objects(text, kit, validity, notes_text)
    if not objs and not library.scene_kits()[kit].get("focal_hint"):
        # an empty table/frame needs an object to look at; without one, pick a kit that has its own subject
        kit = pick_kit(text, beat_spec, validity, prev["background"]["kit"] if prev else None, notes_text, list(used_kits) + [kit] * 9, story)
        objs = find_objects(text, kit, validity, notes_text)
    # evidence objects belong on a surface (table, archive, map, interior), never pasted over a seascape:
    # move to the evidence table, or show the place without them
    kits = library.scene_kits()
    if objs and kits[kit].get("group") not in ("arsip", "peta", "interior"):
        objd = library.object_library()
        if validity == "fact" and any(objd[o]["role"] == "evidence" for o in objs) and \
                (prev is None or prev["background"]["kit"] != "evidence_table_overhead"):
            kit = "evidence_table_overhead"
            objs = find_objects(text, kit, validity, notes_text)
        elif kits[kit].get("focal_hint"):
            objs = []
    scene_ops.apply_kit(sc, kit)
    kit_d = library.scene_kits()[kit]
    overhead = kit in ("evidence_table_overhead", "map_table_overhead", "newspaper_desk")
    spots = [[0.5, 0.47], [0.7, 0.6]] if overhead else [[0.5, 0.56], [0.68, 0.6]]
    first_obj = None
    for i, oid in enumerate(objs):
        new = scene_ops.add_object(sc, oid, position=spots[i])
        for l in new:
            if not overhead:
                l["width"] *= 0.7
            if l["role"] in ("evidence", "subject"):
                l["enter"] = {"preset": "object_reveal" if i == 0 else "slow_reveal", "start": 0.4 + 0.3 * i}
                l["source_ref"] = sc["source_ids"][0] if sc["source_ids"] else None
        first_obj = first_obj or new[0]["id"]
    # atmosphere from the beat + validity overlay
    vs = library.validity_styles()[validity]
    atm = (beat_spec or {}).get("atmosphere")
    if atm and (validity in library.atmosphere_presets().get(atm, {}).get("validity", models.VALIDITY)):
        scene_ops.apply_atmosphere(sc, atm)
    if vs.get("overlay_atmosphere"):
        scene_ops.apply_atmosphere(sc, vs["overlay_atmosphere"])
    # interpretation/myth: humans only as silhouettes (never clear)
    for l in sc["layers"]:
        if l["role"] == "character" and validity in ("interpretation", "myth", "theory"):
            l["visibility"] = "silhouette"
    # look by validity
    if validity != "fact":
        sc["grade"] = copy.deepcopy(vs["grade"])
    sc["color_palette"] = vs.get("palette") or sc["color_palette"]
    add_label(sc, vs.get("label") if vs.get("label_required") else "")
    # camera
    cam = pick_camera(beat_spec, kit, validity, prev_cams)
    sc["camera"] = {"preset": cam, "intensity": 1.0 if validity != "question" else 0.6, "keyframes": [], "motions": []}
    # staging
    focal = first_obj or ("k_" + kit_d["focal_hint"] if kit_d.get("focal_hint") else "")
    sc["staging"].update({
        "focal_point": focal, "visual_question": VISUAL_QUESTION.get(beat, ""),
        "eye_path": " → ".join(x for x in [kit_d["label"], (focal or "").replace("k_", "")] if x),
        "foreground_shape": ", ".join(l["id"].replace("k_", "") for l in sc["layers"] if l["role"] == "foreground") or "tidak ada (kedalaman dari atmosfer)",
        "background_depth": ", ".join(l["id"].replace("k_", "") for l in sc["layers"] if l["role"] == "background"),
        "primary_motion": "kamera " + library.camera_presets()[cam]["label"],
        "secondary_motion": ", ".join(sorted({p["name"] for l in sc["layers"] if l["role"] in ("subject", "evidence") for p in l.get("presets", [])}))[:120]
                            or "atmosfer drift",
        "emotional_pause": "tahan 1.5 dtk terakhir" if beat in ("evidence", "open_ending", "climax") else "",
    })
    sc["intensity"] = intensity
    # audio: ambience by place, up to 3 primary SFX (beat + keywords)
    amb = "ocean_calm_night" if kit == "sea_night_ship" else AMBIENCE_BY_GROUP.get(kit_d.get("group"), "silence_room_tone")
    sc["ambience"] = [{"sound_id": amb, "volume": 0.2}]
    sfx = list((beat_spec or {}).get("sfx", []))
    t = _text(text)
    for words, sid in SFX_KEYWORDS:
        if any(has_word(t, w) for w in words) and sid not in sfx:
            sfx.append(sid)
    snd = library.sound_library()["sounds"]
    sfx = [s for s in sfx if s in snd and not snd[s]["loopable"] and not snd[s].get("disabled")][:2]
    sc["sound_effects"] = [{"sound_id": s, "start": round(0.3 + 0.9 * i, 2), "volume": snd[s]["volume_default"], "role": "primary"} for i, s in enumerate(sfx)]
    sc["music"] = {"track_id": None, "volume": 0.3, "silence_drop": beat == "climax"}
    return sc


def durations(scenes, target, wps):
    """Scale scene lengths to the target while every scene keeps time to speak its narration."""
    need, raw = [], []
    qmin = library.validity_styles()["question"].get("min_duration", 4.0)
    spoken = sum(word_count(sc["narration"]) for sc in scenes) / wps
    breath = max(0.0, min(0.35, (target - spoken) / max(1, len(scenes))))
    for sc in scenes:
        w = word_count(sc["narration"])
        pad = {"hook": 0.4, "evidence": 1.0, "climax": 1.0, "open_ending": 2.0, "question": 2.0}.get(sc["beat"], 0.6)
        n = max(2.0, w / wps + breath)
        if sc["validity"] == "question":
            n = max(n, qmin)
        need.append(n)
        raw.append(max(2.5, w / wps + pad))
    k = target / sum(raw)
    d = [max(n, r * k) for n, r in zip(need, raw)]
    for _ in range(20):  # take any excess from scenes that have slack
        over = sum(d) - target
        if abs(over) < 0.005:
            break
        if over > 0:
            slack = [x - n for x, n in zip(d, need)]
            tot = sum(slack)
            if tot <= 1e-6:
                break
            d = [x - over * s / tot for x, s in zip(d, slack)]
        else:
            d = [x + (-over) * x / sum(d) for x in d]
    d = [round(x, 2) for x in d]
    diff = round(target - sum(d), 2)
    i = max(range(len(d)), key=lambda j: d[j] - need[j])
    d[i] = round(d[i] + diff, 2)
    for sc, x in zip(scenes, d):
        sc["duration"] = x


def generate(project, lines=None, groups=None):
    """groups: optional list of line lists, one per scene (e.g. from an imported LLM plan); default: group_lines()."""
    lines = lines if lines is not None else project.get("script", {}).get("lines", [])
    if not lines:
        raise ValueError("Naskah kosong. Buat naskah dulu.")
    from .scriptgen import assign_beats
    template = library.story_templates().get(project.get("template_id") or "", None) or library.story_templates()["unsolved_history"]
    assign_beats(lines, template)
    settings = project["settings"]
    notes_text = _text(" ".join(n.get("text", "") for n in project.get("research_notes", [])) + " " + " ".join(l["text"] for l in lines))
    if groups is None:
        groups = group_lines(lines, max_scenes=max(template["recommended_scene_count"] + 2, 8))
    curve = resample(template.get("emotion_curve") or library.staging_rules()["emotion_curve_10"], len(groups))
    beats = template["beats"]
    scenes, prev, cams = [], None, []
    for i, g in enumerate(groups):
        beat = g[0]["beat"]
        spec = next((b for b in beats if b["beat"] == beat), None) or beats[min(i, len(beats) - 1)]
        sc = build_scene(i, g, spec, prev, cams, curve[i], project, notes_text, settings, [s["background"]["kit"] for s in scenes])
        tr = pick_transition(prev, sc, spec)
        dur = library.transitions().get(tr, {}).get("duration", 0.0)
        sc["transition_in"] = {"type": tr, "duration": dur}
        if prev is not None:
            prev["transition_out"] = {"type": tr, "duration": dur}
        if tr == "pull_out":
            sc["camera"]["preset"] = "slow_pull_out"
        cams.append(sc["camera"]["preset"])
        scenes.append(sc)
        prev = sc
    # transition mix: >= 60% cut family, max 2 dissolves
    changes = scenes[1:]
    soft = [s for s in changes if s["transition_in"]["type"] not in CUT_FAMILY]
    while changes and len(soft) / len(changes) > 0.4:
        s = soft.pop(0)
        s["transition_in"] = {"type": "cut", "duration": 0.0}
    # music: one bed for the whole piece, chosen by template mood
    track = "low_choir_legend" if project.get("template_id") == "local_legend" else (
        "pulse_investigation" if project.get("template_id") in ("last_radio", "plane_vanished", "last_witness") else "drone_cold_sea")
    scenes[0]["music"]["track_id"] = track
    if scenes[-1]["validity"] == "question":
        scenes[-1]["music"]["track_id"] = "ending_suspended"
    durations(scenes, float(settings.get("target_duration", 60)), float(settings.get("words_per_second", 2.5)))
    for sc in scenes:
        compile_scene(sc)
        pr = prompts.build(project, sc)
        sc["image_prompt"], sc["animation_prompt"] = pr["image_prompt"], pr["animation_prompt"]
    project["scenes"] = scenes
    project["script"]["lines"] = lines
    models.retime(project)
    return project
