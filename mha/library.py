"""Loads static data (presets, dictionary, sounds, templates) from data/."""
import functools
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
ASSETS = os.path.join(ROOT, "assets")


def _load(name, default=None):
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        return {} if default is None else default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@functools.lru_cache(None)
def motion_motifs():
    return _load('motion_motifs.json')


@functools.lru_cache(None)
def camera_presets():
    return _load("camera_presets.json")


@functools.lru_cache(None)
def animation_presets():
    return _load("animation_presets.json")


@functools.lru_cache(None)
def transitions():
    return _load("transitions.json")


@functools.lru_cache(None)
def sound_library():
    return _load("sound_library.json")


@functools.lru_cache(None)
def music_library():
    return _load("music_library.json")


@functools.lru_cache(None)
def story_templates():
    return _load("story_templates.json")


@functools.lru_cache(None)
def scene_kits():
    return _load("scene_kits.json")


@functools.lru_cache(None)
def object_library():
    return _load("object_library.json")


@functools.lru_cache(None)
def atmosphere_presets():
    return _load("atmosphere_presets.json")


@functools.lru_cache(None)
def validity_styles():
    return _load("validity_styles.json")


@functools.lru_cache(None)
def staging_rules():
    return _load("staging_rules.json")


@functools.lru_cache(None)
def motion_checklist():
    return _load("motion_quality_checklist.json")


@functools.lru_cache(None)
def rigs():
    """Character rigs from data/rigs/*.json, keyed by file name (e.g. 'sailor')."""
    out = {}
    for path in sorted(glob.glob(os.path.join(DATA, "rigs", "*.json"))):
        with open(path, encoding="utf-8") as f:
            out[os.path.basename(path)[:-5]] = json.load(f)
    return out


@functools.lru_cache(None)
def figuran():
    """Extras: rigs, skins, actions and props that can be combined in a scene (data/figuran.json)."""
    return _load("figuran.json", {"skins": {}, "props": {}, "rules": {}})


@functools.lru_cache(None)
def character_actions():
    return _load("character_actions.json")


@functools.lru_cache(None)
def dictionary():
    """All dictionary entries from data/dictionary/*.json, keyed by id."""
    out = {}
    for path in sorted(glob.glob(os.path.join(DATA, "dictionary", "*.json"))):
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        for e in doc.get("entries", []):
            out[e["id"]] = e
    return out


def clear_cache():
    for fn in (camera_presets, animation_presets, transitions, sound_library, music_library, story_templates,
               scene_kits, object_library, figuran, atmosphere_presets, validity_styles, staging_rules, motion_checklist, dictionary,
               character_actions, rigs):
        fn.cache_clear()
