"""Automatic clean-up after an LLM import and after the Whisper sync, so a video passes validation without hand work.

  run(project) -> list of what was changed (human-readable, Indonesian)

Only fixes that do not change what the video *says*: camera choice (variety, no repeat, no zoom streak, allowed for
the validity), soft transitions, motion polish (secondary motion, breathing characters, depth), validity labels and
silhouettes, audio volumes, and a held ending. Text problems (theory without 'mungkin', myth without 'menurut cerita',
word count) cannot be fixed after recording: the research prompt and the import check prevent those.
"""
import re

from . import library, liven, recipes
from .compile import compile_scene
from .storyboard import ZOOM_PRESETS

# calm documentary moves, in order of preference; zoom family and non-zoom alternate well
CAMERA_POOL = ["slow_push_in", "parallax_drift", "slow_pull_out", "pan_right", "slow_reveal_drift", "tilt_up",
               "cinematic_push", "lateral_tracking", "focus_shift", "pan_left", "tilt_down", "follow_light",
               "hidden_observer_camera", "subtle_camera_breathing"]


def _cam(sc):
    return sc["camera"].get("preset") or sc["camera"].get("style")


def _hand_made(sc):
    return bool((sc.get("recipe") or {}).get("id") or sc.get("recipe_of"))


def fix_cameras(p, log):
    styles = library.validity_styles()
    presets = library.camera_presets()
    scenes = p["scenes"]
    want_distinct = (len(scenes) + 1) // 2
    for i, sc in enumerate(scenes):
        if _hand_made(sc) or (sc["camera"].get("style") and not sc["camera"].get("preset")):
            continue   # a hand-made camera move (recipe or liven): keep it
        v = styles.get(sc.get("validity", "fact"), {})
        forbidden, allowed = set(v.get("camera_forbidden", [])), v.get("camera_allowed")
        cur = sc["camera"].get("preset")
        prev = _cam(scenes[i - 1]) if i else None
        nxt = _cam(scenes[i + 1]) if i + 1 < len(scenes) and _hand_made(scenes[i + 1]) else None
        streak = 0
        for s in reversed(scenes[:i]):
            if _cam(s) in ZOOM_PRESETS:
                streak += 1
            else:
                break
        used = [_cam(s) for j, s in enumerate(scenes) if j != i]
        ok = lambda c: (c in presets and c not in forbidden and (not allowed or c in allowed) and c != prev and c != nxt  # noqa: E731
                        and not (c in ZOOM_PRESETS and streak >= 2))
        low_variety = len(set(_cam(s) for s in scenes)) < want_distinct and cur in used
        if cur and ok(cur) and not low_variety:
            continue
        fresh = [c for c in CAMERA_POOL if ok(c) and c not in used]
        pick = (fresh or [c for c in CAMERA_POOL if ok(c)] or [cur])[0]
        if pick != cur:
            sc["camera"] = {"preset": pick, "intensity": sc["camera"].get("intensity", 1.0), "keyframes": [], "motions": []}
            compile_scene(sc)
            log.append("scene %d: kamera %s -> %s" % (i + 1, cur or "-", pick))


def fix_transitions(p, log):
    """Every scene change is soft now (ensure_flow); before Dec 18 most were forced to cuts, which read as jumps."""
    ensure_flow(p, log)


# every scene change gets one of these soft transitions (user, Dec 18: "scene by scene harus ada sfx dan transisi");
# rotated so two changes in a row never look the same
SOFT_POOL = ["fog_wipe", "dissolve", "light_wipe", "shadow", "dip", "ink", "water_ripple", "focus_dissolve"]
PAPER_RECIPES = ("myth_newspaper", "log_page")
TR_MIN, TR_MAX = 0.35, 0.6
# sound on the new shot's first frame, by transition (the swell into the change plays on every change)
TR_ACCENT = {"page_turn": "paper_page_turn", "paper_texture": "paper_rustle", "dip": "impact_low_hit", "smash_to_black": "impact_low_hit",
             "time_jump": "impact_low_hit", "radio_interference": "radio_static", "water_ripple": "water_drip"}
SWELL, SWELL_PEAK = "reverse_swell", 2.3   # the swell's loudest point, seconds into the clip


def _papery(sc):
    rid = (sc.get("recipe") or {}).get("id") or sc.get("recipe_of") or ""
    return rid in PAPER_RECIPES or (sc.get("background") or {}).get("kit") in DOC_KITS


def _soft(tr, typ):
    return typ in tr and (tr[typ].get("engine") or {}).get("render") not in (None, "cut")


def ensure_flow(p, log=None):
    """Make every scene change soft and audible, idempotent (safe to run again; also run by the renderer):
      - scene 2..n: a soft transition (cut / match cut / unknown -> one from SOFT_POOL, page turn on paper scenes),
        never the same type twice in a row, 0.35-0.6 s and at most a quarter of either scene;
      - a reverse swell peaking on each change (placed at the end of the scene before) + an accent on the new shot's
        first frame for page turn / dip / ripple / radio;
      - every scene has at least one sound of its own (a soft low hit at its start otherwise);
      - a hand-made camera with no motion breathes (no frozen tail after its keyframes end).
    Auto-added sounds carry "auto": "flow" and are rebuilt on each run."""
    log = [] if log is None else log
    tr = library.transitions()
    scenes = p.get("scenes", [])
    for sc in scenes:
        sc["sound_effects"] = [x for x in sc.get("sound_effects", []) if x.get("auto") != "flow"]
    prev_type = None
    for i, sc in enumerate(scenes):
        dur = float(sc.get("duration", 4.0))
        if i == 0:
            sc["transition_in"] = {"type": "cut", "duration": 0.0}
        else:
            t = sc.get("transition_in") or {}
            typ = t.get("type")
            if not _soft(tr, typ) or typ == prev_type:
                pool = SOFT_POOL[i % len(SOFT_POOL):] + SOFT_POOL[:i % len(SOFT_POOL)]
                if _papery(sc):
                    pool = ["page_turn"] + pool
                new = next(c for c in pool if c != prev_type and c in tr)
                log.append("%s: transisi %s -> %s" % (sc.get("id"), typ or "-", new))
                typ, d = new, float(tr[new].get("duration", 0.6))
            else:
                d = float(t.get("duration") or tr[typ].get("duration", 0.6))
            room = 0.25 * min(dur, float(scenes[i - 1].get("duration", 4.0)))
            d = round(max(min(TR_MIN, room), min(d, TR_MAX, room)), 2)
            sc["transition_in"] = {"type": typ, "duration": d}
            prev_type = typ
            prev = scenes[i - 1]
            pd = float(prev.get("duration", 4.0))
            prev["sound_effects"].append({"sound_id": SWELL, "start": round(max(0.0, pd - SWELL_PEAK + d / 2), 2), "volume": 0.35,
                                          "role": "transition", "auto": "flow"})
            if typ in TR_ACCENT:
                sc["sound_effects"].append({"sound_id": TR_ACCENT[typ], "start": 0.0, "volume": 0.4, "role": "transition", "auto": "flow"})
        cam = sc.get("camera") or {}
        if not cam.get("preset") and not cam.get("motions"):
            cam.setdefault("keyframes", [])
            cam["motions"] = [{"type": "oscillate", "preset": "subtle_camera_breathing", "start": 0.0, "intensity": 0.5,
                               "channels": [{"prop": "zoom", "amp": 0.006, "period": 6.3, "phase": 0.0, "lag": 0.0}], "ramp": 1.0}]
            sc["camera"] = cam
    for i, sc in enumerate(scenes):
        own = [x for x in sc["sound_effects"] if x.get("auto") != "flow"]
        if not own and not any(x.get("start", 0) < 0.5 for x in sc["sound_effects"] if x.get("auto") == "flow"):
            sc["sound_effects"].append({"sound_id": "impact_low_hit", "start": 0.0, "volume": 0.3, "role": "secondary", "auto": "flow"})
            log.append("%s: SFX pembuka ditambah" % sc.get("id"))
    return log


def fix_audio(p, log):
    snd = library.sound_library()
    rules, sounds = snd.get("rules", {}), snd["sounds"]
    mmax, amax, smax = rules.get("music_max_ratio", 0.35), rules.get("ambience_max_ratio", 0.25), rules.get("max_primary_sfx_per_scene", 3)
    for sc in p["scenes"]:
        m = sc.get("music") or {}
        if m.get("track_id") and float(m.get("volume", 0.3)) > mmax:
            m["volume"] = mmax
        sc["ambience"] = [a for a in sc.get("ambience", []) if a["sound_id"] in sounds and not sounds[a["sound_id"]].get("disabled")]
        for a in sc["ambience"]:
            a["volume"] = min(float(a.get("volume", 0.2)), amax)
        sfx = [x for x in sc.get("sound_effects", []) if x["sound_id"] in sounds and not sounds[x["sound_id"]].get("disabled")]
        chunks = (sc.get("subtitles") or {}).get("chunks", [])
        for x in sfx:  # loud SFX on top of speech: bring it down under the voice
            if float(x.get("volume", 0.5)) > 0.6 and any(c["start"] <= x["start"] <= c["end"] for c in chunks):
                x["volume"] = 0.55
        prim = [x for x in sfx if x.get("role", "primary") == "primary"]
        for x in prim[smax:]:
            x["role"] = "secondary"
        sc["sound_effects"] = sfx


SOS_WORDS = ("panggilan darurat", "sinyal darurat", "sos", "minta tolong lewat radio", "mayday")
# word in the narration -> a sound exactly when it is said (sound, volume)
WORD_SFX = [
    (("jangkar", "rantai"), "metal_chain", 0.45),
    (("kandas", "karam", "menabrak", "beting", "terdampar"), "impact_low_hit", 0.5),
    (("tidak menemukan", "tak menemukan", "tidak ada awak", "tak seorang pun", "tidak ada", "hilang", "lenyap", "kosong"), "impact_low_hit", 0.45),
]
DOC_WORDS = ("surat", "catatan", "buku log", "log", "koran", "arsip", "dokumen", "laporan", "melapor", "halaman", "menulis", "peta")
DOC_KITS = ("evidence_table_overhead", "newspaper_desk", "archive_room", "office_lamp", "map_table_overhead")


def _has(low, w):
    return re.search(r"\b%s" % re.escape(w), low) is not None


def _at(sc, w, default=0.2):
    for c in (sc.get("subtitles") or {}).get("chunks") or []:
        if _has(c["text"].lower(), w):
            return c["start"]
    return default


def _amb(sc, sid, vol):
    if not any(a["sound_id"] == sid for a in sc.get("ambience", [])):
        sc.setdefault("ambience", []).append({"sound_id": sid, "volume": vol})


def fix_story_sfx(p, log):
    """Sounds the words ask for, so a video is never only voice + a page turn:
    emergency call -> Morse SOS; anchor -> chain; aground / missing / empty -> a low hit on that word (with a riser
    leading into it on evidence beats); sails -> wind in the rigging; waves -> water on the hull; a theory -> a tense
    pulse; the closing question -> a sub-bass bed and a riser into the end. Page / paper sounds only where there is paper."""
    scenes = p["scenes"]
    for i, sc in enumerate(scenes):
        low = (sc.get("narration") or "").lower()
        # sounds this pass placed on words are placed again (the words move when the timing changes)
        sc["sound_effects"] = sfx = [x for x in sc.get("sound_effects", []) if not x.get("auto_word")]
        made = _hand_made(sc)
        if (sc.get("recipe") or {}).get("id") == "lost_map":
            sc["sound_effects"] = [x for x in sfx if x["sound_id"] != "radio_sos_morse"]
            continue
        paper_shot = (sc.get("recipe") or {}).get("id") in ("myth_newspaper", "log_page", "route_map")
        if not paper_shot and not (not made and (any(_has(low, w) for w in DOC_WORDS) or sc["background"].get("kit") in DOC_KITS)):
            sc["sound_effects"] = sfx = [x for x in sfx if not x["sound_id"].startswith(("paper_", "ink_"))]
        w = next((w for w in SOS_WORDS if _has(low, w)), None)
        if w and not made and not any(x["sound_id"] == "radio_sos_morse" for x in sfx):
            sfx.insert(0, {"sound_id": "radio_sos_morse", "start": round(max(0.0, _at(sc, w) - 0.3), 2), "volume": 0.4, "role": "primary",
                           "auto_word": True})
            log.append("scene %d: SFX SOS" % (i + 1))
        for words, sid, vol in WORD_SFX:
            w = next((w for w in words if _has(low, w)), None)
            if not w or any(x["sound_id"] == sid for x in sfx):
                continue
            t = round(_at(sc, w) + 0.15, 2)
            if any(abs(float(x["start"]) - t) < 1.2 and x.get("role", "primary") == "primary" for x in sfx):
                continue   # another sound already lands on this moment
            sfx.append({"sound_id": sid, "start": t, "volume": vol, "role": "primary", "auto_word": True})
            if sid == "impact_low_hit" and sc.get("beat") in ("evidence", "climax", "hook") and t >= 3.9 \
                    and not any(x["sound_id"] == "tension_riser" for x in sfx):
                sfx.append({"sound_id": "tension_riser", "start": round(t - 3.9, 2), "volume": 0.3, "role": "secondary", "auto_word": True})
            log.append("scene %d: SFX %s pada '%s'" % (i + 1, sid, w))
        sea = any(_has(low, x) for x in ("kapal", "laut", "geladak", "dek", "pantai", "layar"))
        if _has(low, "layar") and sea:
            _amb(sc, "wind_rigging_whistle", 0.15)
        if any(_has(low, x) for x in ("gelombang", "ombak", "badai")):
            _amb(sc, "ocean_hull_lap", 0.22)
            if not any(x["sound_id"] == "thunder_distant" for x in sfx):
                sfx.append({"sound_id": "thunder_distant", "start": round(_at(sc, "gelombang", 0.3), 2), "volume": 0.35, "role": "secondary",
                            "auto_word": True})
        if sc.get("validity") == "theory" and not made:
            _amb(sc, "tension_pulse", 0.18)
        if i == len(scenes) - 1 and sc.get("validity") == "question":
            _amb(sc, "low_drone_sub", 0.2)
            d = float(sc.get("duration", 4.0))
            if d > 4.5 and not any(x["sound_id"] == "tension_riser" for x in sfx):
                sfx.append({"sound_id": "tension_riser", "start": round(d - 4.3, 2), "volume": 0.25, "role": "secondary", "auto_word": True})


def fix_ending(p, log):
    """A question at the end is held (>= 4 s); the extra time is silence after the last word, so the sync stays."""
    if not p["scenes"]:
        return
    last = p["scenes"][-1]
    need = library.validity_styles().get("question", {}).get("min_duration", 4.0)
    if last.get("validity") == "question" and float(last["duration"]) < need:
        log.append("scene terakhir ditahan %.1f -> %.1f dtk" % (last["duration"], need))
        last["duration"] = need
        if _hand_made(last):
            recipes.apply_scene(last)
        compile_scene(last)


NIGHT_KITS = {"sea_night_ship", "storm_sea", "lighthouse_island", "night_window_rain", "empty_horizon_dusk", "cabin_lantern"}
DAY_TO_NIGHT = {"sea_day_ship": "sea_night_ship", "open_sea_empty": "empty_horizon_dusk"}
DAY_AMBIENCE = {"ocean_open_day": "ocean_calm_night"}


def fix_time_of_day(p, log):
    """One time of day per video: when the story plays at dusk/night (hand-built shots are dusk), daylight sets are
    switched to their dusk/night version (no blue sky with white clouds between two night shots)."""
    from . import scene_ops
    night = any(_hand_made(sc) or sc["background"].get("kit") in NIGHT_KITS for sc in p["scenes"])
    if not night:
        return
    for i, sc in enumerate(p["scenes"]):
        for a in sc.get("ambience", []):
            a["sound_id"] = DAY_AMBIENCE.get(a["sound_id"], a["sound_id"])
        if _hand_made(sc):
            continue
        kit = sc["background"].get("kit")
        if kit in DAY_TO_NIGHT:
            scene_ops.apply_kit(sc, DAY_TO_NIGHT[kit], keep_user_layers=True)
            log.append("scene %d: %s -> %s (malam)" % (i + 1, kit, DAY_TO_NIGHT[kit]))
        assets = [l.get("asset") or "" for l in sc["layers"]]
        if any(a.startswith("scenes/ship_side/") for a in assets):
            recipes.dusk_side(sc)
            log.append("scene %d: dek siang -> dek senja" % (i + 1))
        compile_scene(sc)


def run(p):
    from . import models
    log = []
    fix_ending(p, log)
    fix_time_of_day(p, log)
    models.retime(p)
    for sc in p["scenes"]:
        recipes.finish_validity(sc)
        if not _hand_made(sc):
            recipes.polish(sc, None)
    for i, sc in enumerate(p["scenes"]):
        if not _hand_made(sc):
            liven.liven(sc, i)
    fix_cameras(p, log)
    fix_transitions(p, log)
    fix_story_sfx(p, log)
    fix_audio(p, log)
    ensure_flow(p, [])   # again: fix_audio may have dropped a sound
    for sc in p["scenes"]:
        compile_scene(sc)
    models.retime(p)
    return log
