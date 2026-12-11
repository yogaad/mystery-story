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
from .validator import CUT_FAMILY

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
    tr = library.transitions()
    scenes = p["scenes"][1:]
    soft = [s for s in scenes if s["transition_in"]["type"] not in CUT_FAMILY]
    dis = [s for s in scenes if tr.get(s["transition_in"]["type"], {}).get("engine", {}).get("render") == "dissolve"]
    budget = int(0.4 * len(scenes))
    for s in scenes:
        t = s["transition_in"]
        too_many = s in soft and len(soft) > budget
        too_many_dis = s in dis and len(dis) > 2
        too_long = float(t.get("duration") or 0) > 0.3 * float(s["duration"])
        unknown = t["type"] not in tr
        if too_many or too_many_dis or too_long or unknown:
            if s in soft:
                soft.remove(s)
            if s in dis:
                dis.remove(s)
            log.append("%s: transisi %s -> cut" % (s["id"], t["type"]))
            s["transition_in"] = {"type": "cut", "duration": 0.0}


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
    for sc in p["scenes"]:
        compile_scene(sc)
    models.retime(p)
    return log
