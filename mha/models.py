"""Data model. The project JSON (with its scenes) is the single source of truth.

Project
  id, title, topic, mystery_type, template_id, settings, sources[], research_notes[],
  script{lines[]}, scenes[], audio{}
Scene (timeline unit)
  id, beat, start_time, end_time, duration, narration, validity, evidence_level, source_ids,
  intensity, background{}, layers[] (draw order), camera{}, motion{}, transition_in{}, transition_out{},
  atmosphere{}, lighting{}, color_palette[], grade{}, sound_effects[], music{}, subtitles{},
  image_prompt, animation_prompt, staging{focal_point, visual_question, eye_path, foreground_shape,
  background_depth, primary_motion, secondary_motion, emotional_pause}, dictionary_refs[]
Layer (object in a scene)
  id, name, role, type(image|text), asset, width, anchor, position[x,y], scale, rotation, opacity,
  blur, depth, parallax, blend, tile, offset, reveal, keyframes[], motions[], presets[], enter, exit,
  source_ref, visibility(clear|partial|silhouette|hidden), tags[]
Keyframe
  {"property": "position", "from": [0.45, 0.60], "to": [0.48, 0.58], "start": 0, "end": 5, "easing": "easeInOutSine"}
"""
import copy
import datetime
import re
import uuid

SCHEMA_VERSION = 1
VALIDITY = ["fact", "myth", "theory", "interpretation", "question"]
VALIDITY_LABEL = {"fact": "Fakta", "myth": "Mitos", "theory": "Teori", "interpretation": "Interpretasi",
                  "question": "Pertanyaan terbuka"}
EVIDENCE_LEVELS = ["documented", "reported", "disputed", "fictional", "speculative", "unknown"]
ROLES = ["background", "midground", "subject", "character", "evidence", "foreground", "atmosphere", "light", "overlay"]
BEATS = ["hook", "context", "escalation", "evidence", "contradiction", "myth", "theory", "climax", "open_ending"]
KEYFRAME_PROPS = ["position", "scale", "rotation", "opacity", "blur", "offset", "reveal"]
CAMERA_PROPS = ["center", "zoom", "rotation", "focus_depth", "dof"]

DEFAULT_SETTINGS = {
    "width": 1080, "height": 1920, "fps": 30, "target_duration": 60.0, "duration_tolerance": 2.0,
    "word_min": 130, "word_max": 150, "words_per_second": 2.5,
    "style": {
        "name": "layered_2d_documentary",
        "keywords": ["2D layered illustration", "cinematic documentary", "muted palette", "silhouette", "vertical 9:16"],
        "forbidden": ["photorealistic", "3d render", "gore", "monster", "ghost", "anime", "cartoon", "face close-up", "jump scare"],
        "no_faces": True,
    },
}

STAGING_KEYS = ["focal_point", "visual_question", "eye_path", "foreground_shape", "background_depth",
                "primary_motion", "secondary_motion", "emotional_pause"]


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def slugify(text):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:60] or "project-" + uuid.uuid4().hex[:6]


def new_layer(id, role, asset=None, **kw):
    layer = {
        "id": id, "name": kw.pop("name", id), "role": role, "type": kw.pop("type", "image"), "asset": asset,
        "width": 1.0, "anchor": [0.5, 0.5], "position": [0.5, 0.5], "scale": 1.0, "rotation": 0.0,
        "opacity": 1.0, "blur": 0.0, "depth": {"background": 0.05, "midground": 0.35, "subject": 0.55,
                                               "character": 0.6, "evidence": 0.65, "foreground": 1.15,
                                               "atmosphere": 0.5, "light": 0.3, "overlay": 0.0}.get(role, 0.5),
        "blend": "normal", "tile": False, "offset": [0.0, 0.0], "keyframes": [], "motions": [], "presets": [],
        "enter": None, "exit": None, "visibility": "clear" if role in ("subject", "evidence") else "silhouette",
        "source_ref": None, "tags": [],
    }
    layer.update(kw)
    return layer


def new_scene(index=1, narration="", validity="fact", duration=5.0, beat="context"):
    return {
        "id": "sc_%02d" % index, "beat": beat, "start_time": 0.0, "end_time": duration, "duration": duration,
        "narration": narration, "validity": validity, "evidence_level": "documented" if validity == "fact" else "unknown",
        "source_ids": [], "intensity": 5,
        "background": {"dict_id": None, "kit": None, "description": ""},
        "layers": [],
        "camera": {"preset": "subtle_camera_breathing", "intensity": 1.0, "keyframes": [], "motions": []},
        "motion": {"primary": None, "secondary": []},
        "transition_in": {"type": "cut", "duration": 0.0},
        "transition_out": {"type": "cut", "duration": 0.0},
        "atmosphere": {"mood": "", "fog_density": 0.0, "particles": None, "weather": None},
        "lighting": {"key": "", "temperature": "cool", "flicker": False},
        "color_palette": [], "grade": {"saturation": 1.0, "tint": None, "tint_opacity": 0.0},
        "sound_effects": [], "music": {"track_id": None, "volume": 0.3},
        "ambience": [],
        "subtitles": {"chunks": [], "y": 0.8, "size": 0.042, "max_width": 0.84, "fade": 0.15},
        "image_prompt": "", "animation_prompt": "",
        "staging": {k: "" for k in STAGING_KEYS},
        "dictionary_refs": [],
    }


def new_project(title, topic="", template_id=None):
    t = now_iso()
    return {
        "schema_version": SCHEMA_VERSION, "motion_version": 2, "id": slugify(title), "title": title, "topic": topic,
        "mystery_type": "", "template_id": template_id, "created_at": t, "updated_at": t,
        "settings": copy.deepcopy(DEFAULT_SETTINGS),
        "sources": [], "research_notes": [],
        "script": {"title": title, "lines": [], "word_count": 0},
        "scenes": [],
        "audio": {"narration": {"file": None, "volume": 1.0}, "music_volume": 0.3, "ambience_volume": 0.2,
                  "sfx_volume": 0.6},
    }


def _fill(dst, defaults):
    """Add missing keys from defaults (recursively for dicts). Never overwrites."""
    for k, v in defaults.items():
        if k not in dst:
            dst[k] = copy.deepcopy(v)
        elif isinstance(v, dict) and isinstance(dst[k], dict):
            _fill(dst[k], v)
    return dst


def retime(project):
    t = 0.0
    for i, sc in enumerate(project.get("scenes", [])):
        d = round(max(0.1, float(sc.get("duration", 4.0))), 3)
        sc["duration"] = d
        sc["start_time"] = round(t, 3)
        sc["end_time"] = round(t + d, 3)
        sc["order"] = i + 1
        t += d
    return round(t, 3)


def normalize_project(p):
    defaults = new_project(p.get("title", "Untitled"))
    defaults.pop("motion_version")  # opening a legacy project must not migrate it
    _fill(p, defaults)
    seen = set()
    for i, sc in enumerate(p.get("scenes", [])):
        _fill(sc, new_scene(i + 1))
        if sc["id"] in seen:
            sc["id"] = "sc_" + uuid.uuid4().hex[:6]
        seen.add(sc["id"])
        lids = set()
        for layer in sc.get("layers", []):
            _fill(layer, new_layer(layer.get("id", "layer"), layer.get("role", "midground")))
            if layer["id"] in lids:
                layer["id"] = layer["id"] + "_" + uuid.uuid4().hex[:4]
            lids.add(layer["id"])
    retime(p)
    return p


def word_count(text):
    return len(re.findall(r"[\w'’\-]+", text or "", flags=re.UNICODE))


def duplicate_scene(project, scene_id):
    scenes = project["scenes"]
    for i, sc in enumerate(scenes):
        if sc["id"] == scene_id:
            cp = copy.deepcopy(sc)
            cp["id"] = sc["id"] + "_copy" + uuid.uuid4().hex[:3]
            scenes.insert(i + 1, cp)
            retime(project)
            return cp
    raise KeyError(scene_id)


def delete_scene(project, scene_id):
    project["scenes"] = [s for s in project["scenes"] if s["id"] != scene_id]
    retime(project)


def move_scene(project, scene_id, new_index):
    scenes = project["scenes"]
    sc = next(s for s in scenes if s["id"] == scene_id)
    scenes.remove(sc)
    scenes.insert(max(0, min(new_index, len(scenes))), sc)
    retime(project)
