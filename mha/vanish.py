"""Ship-vanish scenes built from JSON (data/vanish/) instead of hand-written Python.

A vanish scene is DATA: four fixed beats, each picking one variant from the library, timed to the narration.

  seen       the ship is seen (sails on, or drifts nearly still)
  danger     a sign of danger (fog rolls in, lights flicker, a storm builds, the swell rises)
  vanish     the ship disappears (swallowed by fog, lights out one by one, a storm wave, shrinks into the horizon)
  aftermath  what is left (the wake, an empty sea, the '?', the closing text)

Files
  data/vanish/schema.json     JSON Schema of a scene spec (MHA_VANISH_V1) and of the library ($defs/library)
  data/vanish/library.json    ships, extra layers, cue words and the variants of each beat (tracks of keys/motions + sfx)
  data/vanish/pilots/*.json   ready specs: fog_swallow, lights_out, storm_wave, auto

This module is only a generic interpreter: it turns the JSON into the scene layers / keyframes / motions / camera /
sound_effects both renderers already read (mha/engine, web/engine.js, HyperFrames). It holds no animation of its own.

  load_spec(name_or_dict)          pilot id, path, or a dict
  validate_spec(spec) -> [errors]  schema + meaning (known variants, anchors, targets, easings, sounds)
  validate_library() -> [errors]
  build(sc, spec, pr, ch) -> report  fills the scene (kit, ship parts, tracks, camera, texts, sounds) in place
  check(sc) -> [issues]            motion-quality checks (MQ.. from motion_quality_checklist + V.. vanish rules)
  word_time(chunks, word)          seconds where a word is spoken in the scene (Whisper words when the chunk has them)
"""
import copy
import functools
import hashlib
import json
import os
import random
import re

from . import library, models, scene_ops, vanish_art
from .engine.easing import EASINGS
from .engine.evaluate import eval_keyframes, eval_layer

DIR = os.path.join(library.DATA, "vanish")
BEATS = ("seen", "danger", "vanish", "aftermath")
PARTS = {"seen": ("seen",), "danger": ("seen", "danger"), "aftermath": ("aftermath",)}   # one kamus beat as a scene of its own (recipe ship_beat)
ANCHORS = ("scene", "seen", "danger", "hold", "vanish", "aftermath")
CUES = ("danger", "vanish", "text")
TIME_RE = re.compile(r"^(?:(scene|seen|danger|hold|vanish|aftermath)\.(start|end)|cue:([a-z_]+))"
                     r"(?:\s*([+-])\s*(\d+(?:\.\d+)?|\$[a-z_]+)(%)?)?$")
STORM_WORDS = ("badai", "topan", "ombak besar", "gelombang tinggi", "angin kencang", "storm", "hurricane")
FOG_WORDS = ("kabut", "berkabut", "fog")
RADIO_WORDS = ("radio", "sinyal", "sos", "telegram", "pesan terakhir", "pesan radio")
MIN = {"seen": 0.7, "danger": 0.9, "aftermath": 1.4}
VANISH_FLOOR = 0.38             # the ship never starts to vanish before 38 % of the scene (seen + danger must read)
TAIL_MIN, TAIL_RATIO = 2.4, 0.3  # empty sea after the vanish: at most max(2.4 s, 30 % of the scene)
SHIP_PREFIX = "ship_"


# ------------------------------------------------------------------ data
@functools.lru_cache(None)
def library_data():
    with open(os.path.join(DIR, "library.json"), encoding="utf-8") as f:
        return json.load(f)


@functools.lru_cache(None)
def schema():
    with open(os.path.join(DIR, "schema.json"), encoding="utf-8") as f:
        return json.load(f)


def pilots():
    d = os.path.join(DIR, "pilots")
    return sorted(f[:-5] for f in os.listdir(d) if f.endswith(".json"))


def load_spec(ref):
    """Pilot id ('fog_swallow'), a path to a JSON file, a JSON string, or a dict (copied)."""
    if isinstance(ref, dict):
        return copy.deepcopy(ref)
    ref = (ref or "auto").strip()
    if ref.startswith("{"):
        return json.loads(ref)
    path = ref if ref.endswith(".json") and os.path.exists(ref) else os.path.join(DIR, "pilots", ref + ".json")
    if not os.path.exists(path):
        raise KeyError("pilot adegan hilang tidak dikenal: %s (ada: %s)" % (ref, ", ".join(pilots())))
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------ validation (JSON Schema subset, no dependency)
_TYPES = {"object": lambda v: isinstance(v, dict), "array": lambda v: isinstance(v, list),
          "string": lambda v: isinstance(v, str), "boolean": lambda v: isinstance(v, bool), "null": lambda v: v is None,
          "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
          "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)}


def check_schema(value, node, root=None, path="$"):
    """Validate `value` against a JSON Schema node. Supports the keywords data/vanish/schema.json uses:
    $ref (local), const, enum, type, required, properties, additionalProperties, minProperties, items,
    minItems, maxItems, minimum, maximum, maxLength, pattern. Returns a list of 'path: message'."""
    root = root or node
    if "$ref" in node:
        ref = root
        for part in node["$ref"][2:].split("/"):
            ref = ref[part]
        return check_schema(value, ref, root, path)
    errs = []
    if "const" in node and value != node["const"]:
        errs.append("%s: harus %r" % (path, node["const"]))
    if "enum" in node and not any(value == e and type(value) is type(e) for e in node["enum"]):
        errs.append("%s: %r bukan salah satu dari %s" % (path, value, node["enum"]))
    t = node.get("type")
    if t and not any(_TYPES[x](value) for x in (t if isinstance(t, list) else [t])):
        return errs + ["%s: tipe harus %s" % (path, t)]
    if isinstance(value, str):
        if "maxLength" in node and len(value) > node["maxLength"]:
            errs.append("%s: maksimal %d karakter" % (path, node["maxLength"]))
        if "pattern" in node and not re.search(node["pattern"], value):
            errs.append("%s: %r tidak cocok pola %s" % (path, value, node["pattern"]))
    elif _TYPES["number"](value):
        if "minimum" in node and value < node["minimum"]:
            errs.append("%s: minimal %s" % (path, node["minimum"]))
        if "maximum" in node and value > node["maximum"]:
            errs.append("%s: maksimal %s" % (path, node["maximum"]))
    elif isinstance(value, list):
        if len(value) < node.get("minItems", 0):
            errs.append("%s: minimal %d item" % (path, node["minItems"]))
        if "maxItems" in node and len(value) > node["maxItems"]:
            errs.append("%s: maksimal %d item" % (path, node["maxItems"]))
        if "items" in node:
            for i, v in enumerate(value):
                errs += check_schema(v, node["items"], root, "%s[%d]" % (path, i))
    elif isinstance(value, dict):
        for k in node.get("required", []):
            if k not in value:
                errs.append("%s: '%s' wajib ada" % (path, k))
        if len(value) < node.get("minProperties", 0):
            errs.append("%s: kosong" % path)
        props = node.get("properties", {})
        extra = node.get("additionalProperties", True)
        for k, v in value.items():
            if k in props:
                errs += check_schema(v, props[k], root, "%s.%s" % (path, k))
            elif extra is False:
                errs.append("%s: kunci '%s' tidak dikenal" % (path, k))
            elif isinstance(extra, dict):
                errs += check_schema(v, extra, root, "%s.%s" % (path, k))
    return errs


def _sound_ids():
    s = library.sound_library().get("sounds", {})
    return {x["id"] for x in s} if isinstance(s, list) else set(s)


def _targets(lib):
    kit = library.scene_kits()[lib["kit"]["id"]]
    kit_ids = {l["id"] for l in kit["layers"]} - set(lib["kit"]["drop"])
    return {"ship", "hull", "rigging", "smoke", "wake", "lights", "camera"} | kit_ids | set(lib["extras"])


def _times_in(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("at", "until") and isinstance(v, str):
                yield v
            elif k == "times":
                yield from (x for x in v if isinstance(x, str))
            else:
                yield from _times_in(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _times_in(v)


def _params_in(obj):
    if isinstance(obj, str):
        yield from re.findall(r"\$([a-z_]+)", obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _params_in(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _params_in(v)


def validate_variant(beat, vid, v, lib=None):
    lib = lib or library_data()
    errs = []
    where = "%s.%s" % (beat, vid)
    targets = _targets(lib)
    sounds = _sound_ids()
    for t in _times_in(v):
        m = TIME_RE.match(t.strip())
        if not m:
            errs.append("%s: waktu '%s' tidak dikenal" % (where, t))
        elif m.group(3) and m.group(3) not in CUES:
            errs.append("%s: cue '%s' tidak dikenal (pakai %s)" % (where, m.group(3), ", ".join(CUES)))
    for p in set(_params_in(v.get("tracks", []))):
        if p not in (v.get("params") or {}):
            errs.append("%s: param $%s tidak punya nilai default di params" % (where, p))
    for tr in v.get("tracks", []):
        tg = tr.get("target", "")
        if tg not in targets and not re.match(r"^light_\d+$", tg):
            errs.append("%s: target '%s' tidak dikenal" % (where, tg))
        for k in tr.get("keys", []):
            if sum(1 for x in ("to", "by", "mul") if x in k) != 1:
                errs.append("%s/%s: key %s butuh tepat satu dari to/by/mul" % (where, tg, k.get("prop")))
            if k.get("ease", "easeInOutSine") not in EASINGS:
                errs.append("%s/%s: easing '%s' tidak dikenal" % (where, tg, k.get("ease")))
            if tg == "camera" and k.get("prop") not in ("zoom", "center", "rotation"):
                errs.append("%s/camera: prop '%s' bukan prop kamera" % (where, k.get("prop")))
            if tg != "camera" and k.get("prop") in ("zoom", "center"):
                errs.append("%s/%s: prop '%s' hanya untuk camera" % (where, tg, k.get("prop")))
    for s in v.get("sfx", []):
        if s["sound"] not in sounds:
            errs.append("%s: suara '%s' tidak ada di sound_library" % (where, s["sound"]))
    return errs


def validate_library(lib=None):
    lib = lib or library_data()
    errs = check_schema(lib, schema()["$defs"]["library"], schema(), "library")
    if errs:
        return errs
    for name, e in lib["extras"].items():
        if e["asset"].startswith("@") and not callable(getattr(vanish_art, e["asset"][1:], None)):
            errs.append("library.extras.%s: gambar '%s' tidak ada di vanish_art" % (name, e["asset"]))
    for kind, ship in lib["ships"].items():
        if kind not in ("steam", "sail"):
            errs.append("library.ships: jenis '%s' tidak dikenal" % kind)
        if ship.get("heading") not in (1, -1):
            errs.append("library.ships.%s: heading harus 1 atau -1" % kind)
    for k, beat in enumerate(BEATS):
        for vid, v in lib["beats"][beat].items():
            errs += validate_variant(beat, vid, v, lib)
            for a in v.get("after", []):
                if k == 0 or a not in lib["beats"][BEATS[k - 1]]:
                    errs.append("%s.%s: after '%s' bukan varian tahap %s" % (beat, vid, a, BEATS[k - 1] if k else "sebelumnya"))
    return errs


def validate_spec(spec, lib=None):
    lib = lib or library_data()
    errs = check_schema(spec, schema())
    if errs:
        return errs
    for beat in BEATS:
        b = spec["beats"][beat]
        if b["variant"] != "auto" and b["variant"] not in lib["beats"][beat]:
            errs.append("beats.%s: varian '%s' tidak ada (ada: %s)" % (beat, b["variant"], ", ".join(sorted(lib["beats"][beat]))))
        if "duration" in b and beat != "vanish":
            errs.append("beats.%s: duration hanya untuk tahap vanish" % beat)
    sounds = _sound_ids()
    for a in spec.get("ambience", []):
        if a not in sounds:
            errs.append("ambience: suara '%s' tidak ada di sound_library" % a)
    return errs


# ------------------------------------------------------------------ timing
def _norm(s):
    return re.sub(r"[^\w]+", " ", (s or "").lower()).strip()


def word_time(ch, word):
    """Scene time (s) where `word` (or phrase) is spoken: the Whisper word time when the chunk keeps its words,
    else the chunk start plus the word's share of the chunk text. None when no chunk says it."""
    w = _norm(word)
    if not w:
        return None
    first = w.split()[0]
    for c in ch:
        txt = _norm(c.get("text"))
        m = re.search(r"(?:^| )" + re.escape(w), txt)
        if not m:
            continue
        i = m.start() + (1 if m.group(0).startswith(" ") else 0)
        ws = c.get("words") or []
        k = len(txt[:i].split())   # chunk words are the script words of this chunk, in order
        if k < len(ws) and _norm(ws[k].get("w")).startswith(first[:3]):
            return round(c["start"] + float(ws[k]["at"]), 3)
        for x in ws:
            if _norm(x.get("w")).startswith(first):
                return round(c["start"] + float(x["at"]), 3)
        return round(c["start"] + (c["end"] - c["start"]) * i / max(1, len(txt)), 3)
    return None


def _cue(spec, lib, ch, name, D, ratio):
    c = (spec.get("cues") or {}).get(name) or {}
    for w in ([c["word"]] if c.get("word") else []) + lib.get("cue_words", {}).get(name, []):
        t = word_time(ch, w)
        if t is not None:
            return t + c.get("offset", 0.0), w
    return D * c.get("ratio", ratio), None


def resolve_timing(spec, lib, ch, D, vanish_dur):
    """Beat windows (s) from the cue words, with minimum lengths so the four beats always read."""
    need = MIN["seen"] + MIN["danger"] + 0.8 + MIN["aftermath"]
    f = min(1.0, D / need)
    mins = {k: v * f for k, v in MIN.items()}
    tv, wv = _cue(spec, lib, ch, "vanish", D, 0.45)
    td, wd = _cue(spec, lib, ch, "danger", D, 0.2)
    tt, wt = _cue(spec, lib, ch, "text", D, 0.7)
    vd = max(0.8 * f, min(vanish_dur, D - mins["seen"] - mins["danger"] - mins["aftermath"]))
    if wv:   # keep the cue word: a late word shortens the vanish (down to 60 %) before the start moves off the word
        vd = max(min(vd, 0.8 * f), min(vd, max(vanish_dur * 0.6, D - mins["aftermath"] - tv)))
    vs = min(max(tv, mins["seen"] + mins["danger"], VANISH_FLOOR * D), D - mins["aftermath"] - vd)
    tail = max(TAIL_MIN, TAIL_RATIO * D)
    if D - vs - vd > tail:   # an early vanish word would leave seconds of still sea: a slower vanish first, then a later one
        vd = max(vd, min(vanish_dur * 1.4, 4.0, D - tail - vs))
        vs = max(vs, D - tail - vd)
    if wd and mins["seen"] <= td <= vs - mins["danger"]:
        ds = td
    else:
        ds = min(max(vs * 0.42, mins["seen"]), vs - mins["danger"])
    hold = min(float(spec.get("hold", 0.45)), (vs - ds) * 0.5)
    ve = vs + vd
    T = {"scene": [0.0, D], "seen": [0.0, ds], "danger": [ds, vs], "hold": [vs - hold, vs], "vanish": [vs, ve], "aftermath": [ve, D]}
    T = {k: [round(a, 3), round(b, 3)] for k, (a, b) in T.items()}
    text_at = min(max(tt, ve + 0.2), D - 0.9)
    cues = {"vanish": round(vs, 3), "danger": round(ds, 3), "text": round(text_at, 3)}
    rep = {"vanish_word": wv, "vanish_word_at": round(tv, 3) if wv else None, "danger_word": wd if ds == td else None,
           "text_word": wt, "vanish_shifted": round(vs - tv, 3) if wv and abs(vs - tv) > 0.05 else 0.0}
    return T, cues, rep


def parse_time(expr, T, cues, params, D):
    m = TIME_RE.match(expr.strip())
    if not m:
        raise ValueError("waktu tidak dikenal: %s" % expr)
    anchor, edge, cue, sign, num, pct = m.groups()
    if cue:
        base, span = cues[cue], D
    else:
        a, b = T[anchor]
        base, span = (a if edge == "start" else b), b - a
    off = 0.0
    if sign:
        v = float(params[num[1:]]) if num.startswith("$") else float(num)
        off = (v / 100.0 * span if pct else v) * (1 if sign == "+" else -1)
    return round(max(0.0, min(D, base + off)), 3)


# ------------------------------------------------------------------ choice (facts + seed)
def _rng(seed, *salt):
    return random.Random(int(hashlib.sha1("|".join([str(seed)] + [str(s) for s in salt]).encode()).hexdigest()[:12], 16))


def _when_ok(when, facts):
    return all(facts.get(k) in v for k, v in (when or {}).items())


def choose(beat, want, facts, seed, lib=None, prev=None):
    """Variant id for a beat: the one asked for, else a seeded pick among those whose 'when' fits the facts and whose
    'after' (when set) names the variant picked for the beat before (prev), so danger -> vanish -> aftermath read as one."""
    lib = lib or library_data()
    pool = lib["beats"][beat]
    if want and want != "auto":
        return want
    cands = [(k, v) for k, v in sorted(pool.items()) if _when_ok(v.get("when"), facts)] or sorted(pool.items())
    if prev:
        cands = [(k, v) for k, v in cands if prev in v.get("after", [prev])] or cands

    def w(v):   # a variant made for these facts (its 'when' matched) counts double against the generic ones
        return max(0.0, v.get("weight", 1.0)) * (2.0 if v.get("when") else 1.0)
    total = sum(w(v) for _, v in cands)
    x = _rng(seed, "pick", beat).random() * total
    for k, v in cands:
        x -= w(v)
        if x <= 0:
            return k
    return cands[-1][0]


NEG_RE = re.compile(r"(?:tidak|tak|tanpa|bukan|belum|no|without)\s+(?:\w+\s+){0,2}$")


def _mentions(low, words):
    """(said, denied): a word is said plainly, or only after a negation ('tidak punya radio', 'tanpa badai')."""
    said = denied = False
    for w in words:
        for m in re.finditer(re.escape(w), low):
            if NEG_RE.search(low[max(0, m.start() - 40):m.start()]):
                denied = True
            else:
                said = True
    return said, denied


def _kind_hint(text, years=True):
    """'steam' / 'sail' when the text says it (ship words, or a year when years=True), else None. One scene's year can be a
    later one ('Tahun 1999, pemburu bangkai...'), so a scene goes by ship words only; the whole story by its earliest year."""
    from .recipes import SAIL_WORDS, STEAM_WORDS, ship_kind
    t = " " + (text or "").lower() + " "
    if any(w in t for w in SAIL_WORDS + STEAM_WORDS) or (years and re.search(r"\b(1[6-9]\d\d|20\d\d)\b", t)):
        return ship_kind(text)
    return None


def _weather_hint(low):
    for name, words in (("storm", STORM_WORDS), ("fog", FOG_WORDS)):
        if _mentions(low, words)[0]:
            return name
    return None


def story_facts(p):
    """What the whole story says (title, topic, every scene's narration): ship kind, weather, radio, and a seed key that
    differs per video. Stored on the vanish scene (sc['story']) so a rebuild of that scene alone still knows it."""
    text = " ".join([p.get("title") or "", p.get("topic") or ""] + [s.get("narration") or "" for s in p.get("scenes") or []])
    low = " %s " % text.lower()
    said, denied = _mentions(low, RADIO_WORDS)
    return {"key": str(p.get("id") or p.get("title") or ""), "kind": _kind_hint(text), "weather": _weather_hint(low),
            "radio": False if _mentions(low, ("radio",))[1] else (said or None)}


def facts_of(spec, sc, pr):
    """Ship kind, weather and radio: recipe params > spec > what this scene says > what the whole story says (sc['story'])."""
    from .recipes import ship_kind
    text = " %s %s " % (sc.get("narration", ""), pr.get("text", ""))
    low = text.lower()
    story = sc.get("story") or {}
    f = dict(spec.get("facts") or {})
    kind = pr.get("kind") or (spec.get("ship") or {}).get("kind") or "auto"
    weather = pr.get("weather") or f.get("weather") or "auto"
    radio = pr.get("radio", f.get("radio", "auto"))
    if kind not in ("steam", "sail"):
        kind = _kind_hint(text, years=False) or story.get("kind") or ship_kind(text)
    if weather not in ("calm", "fog", "storm"):
        weather = _weather_hint(low) or story.get("weather") or "calm"
    if isinstance(radio, str):
        radio = {"true": True, "ya": True, "false": False, "tidak": False}.get(radio.lower())
        if radio is None:   # this scene's own words win; else the whole story ('tidak punya radio' anywhere = no radio)
            said, denied = _mentions(low, RADIO_WORDS)
            radio = True if said else False if denied else bool(story.get("radio"))
    return {"kind": kind, "weather": weather, "radio": bool(radio)}


def _params(v, override, seed, beat):
    p = dict(v.get("params") or {})
    r = _rng(seed, "jitter", beat)
    for k, j in sorted((v.get("jitter") or {}).items()):
        if k in p:
            p[k] = round(p[k] + (r.random() * 2 - 1) * j, 4)
    p.update(override or {})
    return p


def _val(x, params):
    if isinstance(x, str) and x.startswith("$"):
        return float(params[x[1:]])
    if isinstance(x, list):
        return [_val(a, params) for a in x]
    return x


# ------------------------------------------------------------------ scene building
class _Scene:
    """Bookkeeping while one scene is built: layers by id, mirror, timing."""

    def __init__(self, sc, lib, T, cues, D, heading, seed):
        self.sc, self.lib, self.T, self.cues, self.D, self.h, self.seed = sc, lib, T, cues, D, heading, seed
        self.by = {l["id"]: l for l in sc["layers"]}
        self.notes = []

    def mx(self, x):
        return x if self.h > 0 else round(1.0 - x, 4)

    def mpos(self, p):
        return [self.mx(p[0]), p[1]]

    def t(self, expr, params, shift=0.0):
        return round(max(0.0, min(self.D, parse_time(expr, self.T, self.cues, params, self.D) + shift)), 3)

    def ship_layers(self):
        return [l for l in self.sc["layers"] if l["id"].startswith(SHIP_PREFIX)]

    def extra(self, name):
        lid = "vx_" + name
        if lid in self.by:
            return self.by[lid]
        e = self.lib["extras"][name]
        asset = getattr(vanish_art, e["asset"][1:])() if e["asset"].startswith("@") else e["asset"]   # '@name' = drawn by vanish_art
        l = models.new_layer(lid, e["role"], asset, name=e.get("label", name), position=self.mpos(e["position"]), width=e["width"],
                             anchor=list(e.get("anchor", [0.5, 0.5])), depth=e.get("depth", 0.5), opacity=e.get("opacity", 1.0),
                             blend=e.get("blend", "normal"), tile=e.get("tile", False))
        l["motions"] = [dict(copy.deepcopy(m), start=0.0, intensity=1.0) for m in e.get("motions", [])]
        ls = self.sc["layers"]
        if e.get("place") == "front_of_ship":
            ships = self.ship_layers()
            i = ls.index(ships[-1]) + 1 if ships else len(ls)
        else:
            i = next((k for k, x in enumerate(ls) if x["id"] == "k_vignette"), len(ls))
        ls.insert(i, l)
        self.by[lid] = l
        return l

    def resolve(self, target):
        """Target name -> list of layers (or ['camera'])."""
        if target == "camera":
            return ["camera"]
        if target == "ship":
            return self.ship_layers()
        if target == "lights":
            return [l for l in self.ship_layers() if l["id"].startswith(SHIP_PREFIX + "light_")]
        if target in ("hull", "rigging", "smoke", "wake") or target.startswith("light_"):
            l = self.by.get(SHIP_PREFIX + target)
            return [l] if l else []
        if target in self.lib["extras"]:
            return [self.extra(target)]
        l = self.by.get("k_" + target)
        return [l] if l else []


_BASE = {"position": [0.5, 0.5], "scale": 1.0, "rotation": 0.0, "opacity": 1.0, "blur": 0.0, "offset": [0.0, 0.0], "reveal": 1.0,
         "zoom": 1.0, "center": [0.5, 0.5]}


def _value_at(obj, prop, t):
    base = obj.get(prop, _BASE[prop])
    return eval_keyframes(obj.get("keyframes"), prop, copy.deepcopy(base), t)


def _put_segment(obj, seg, notes):
    """Add a keyframe segment; a segment of the same prop already running at its start is cut there (value kept)."""
    kfs = obj.setdefault("keyframes", [])
    p, s, e = seg["property"], seg["start"], seg["end"]
    keep = []
    for k in kfs:
        if k.get("property") != p or k.get("auto"):
            keep.append(k)
            continue
        if k["end"] <= s or k["start"] >= e:
            if k["start"] >= e or k["end"] <= s:
                keep.append(k)
            continue
        if k["start"] < s:   # running into the new one: stop it where the new one starts
            cut = dict(k, end=s)
            cut["to"] = eval_keyframes([k], p, k["from"], s)
            cut["to"] = [round(x, 5) for x in cut["to"]] if isinstance(cut["to"], list) else round(cut["to"], 5)
            keep.append(cut)
        else:
            notes.append("%s.%s %.2f-%.2f tertimpa" % (obj.get("id", "camera"), p, k["start"], k["end"]))
    keep.append(seg)
    obj["keyframes"] = sorted(keep, key=lambda k: (k.get("property"), k.get("start", 0)))


def _rounded(v):
    return [round(x, 5) for x in v] if isinstance(v, list) else round(v, 5)


def _apply_key(S, obj, key, params, shift, is_camera):
    prop = key["prop"]
    t0 = S.t(key["at"], params, shift)
    t1 = max(S.t(key["until"], params, shift), min(S.D, t0 + 0.05))
    cur = _value_at(obj, prop, t0)
    if "to" in key:
        v = _val(key["to"], params)
        if prop in ("position", "center"):
            v = S.mpos(v)
        elif prop == "rotation" and not is_camera:
            v = v * S.h
    elif "by" in key:
        d = _val(key["by"], params)
        v = [cur[0] + d[0] * S.h, cur[1] + d[1]] if isinstance(cur, list) else cur + d[0]
    else:
        v = cur * float(_val(key["mul"], params))
    seg = {"property": prop, "from": _rounded(cur), "to": _rounded(v), "start": t0, "end": t1, "easing": key.get("ease", "easeInOutSine")}
    _put_segment(obj, seg, S.notes)


def _motion(S, m, params, shift):
    m = copy.deepcopy(m)
    for k in list(m):
        if isinstance(m[k], str) and m[k].startswith("$"):
            m[k] = float(params[m[k][1:]])
    m["start"] = S.t(m.pop("at"), params, shift) if "at" in m else 0.0
    if "times" in m:
        m["times"] = [S.t(x, params, shift) for x in m["times"]]
        m["start"] = 0.0
    m.setdefault("intensity", 1.0)
    if m["type"] in ("oscillate", "noise", "drift"):
        m.setdefault("ramp", 0.6)
    return m


def _apply_track(S, tr, params, beat):
    objs = S.resolve(tr["target"])
    if not objs:
        return
    each = tr.get("each") or {}
    stagger = float(_val(each.get("stagger", 0.0), params))
    order = list(range(len(objs)))
    if each.get("order") == "reverse":
        order.reverse()
    elif each.get("order") == "seeded":
        _rng(S.seed, "order", beat, tr["target"]).shuffle(order)
    for rank, i in enumerate(order):
        obj = objs[i]
        cam = obj == "camera"
        o = S.sc["camera"] if cam else obj
        shift = rank * stagger
        for key in tr.get("keys", []):
            _apply_key(S, o, key, params, shift, cam)
        for m in tr.get("motions", []):
            o.setdefault("motions", []).append(_motion(S, m, params, shift))


def _ship(S, kind, spec):
    cfg = S.lib["ships"][kind]
    art = vanish_art.ship_parts(kind)
    pos = S.mpos((spec.get("ship") or {}).get("position") or cfg["position"])
    width = (spec.get("ship") or {}).get("width") or cfg["width"]
    anchor = [0.5, art["waterline"]]
    names = {"hull": "Lambung kapal (siluet simbolis)", "rigging": "Tiang & tali", "smoke": "Asap cerobong", "wake": "Buih bekas kapal"}
    out = []
    for part in S.lib["part_order"]:
        assets = art["parts"].get(part)
        if not assets:
            continue
        for k, a in enumerate(assets if isinstance(assets, list) else [assets], 1):
            lid = SHIP_PREFIX + ("light_%d" % k if part == "lights" else part)
            l = models.new_layer(lid, "light" if part == "lights" else "subject", a, name=names.get(part, "Lampu kapal %d" % k),
                                 position=list(pos), width=width, anchor=list(anchor), depth=0.55,
                                 visibility="silhouette", opacity=0.75 if part == "smoke" else 1.0)
            l["motions"] = [dict(copy.deepcopy(m), start=0.0, intensity=1.0) for m in cfg.get("motions", [])]
            if part == "smoke":
                l["motions"].append({"type": "drift", "preset": "smoke_trail", "start": 0.0, "intensity": 1.0, "ramp": 0.5,
                                     "channels": [{"prop": "x", "velocity": -0.004 * S.h}]})
            out.append(l)
    ls = S.sc["layers"]
    i = next((k for k, l in enumerate(ls) if l["id"] == "k_waves_front"), len(ls))
    ls[i:i] = out
    for l in out:
        S.by[l["id"]] = l
    return out


def build(sc, spec, pr=None, ch=None):
    """Fill `sc` from a vanish spec (dict). pr = recipe params (text, kind, weather, radio, seed, cue words) win over the
    spec. Returns the report also stored in sc['vanish']."""
    from . import recipes
    pr = pr or {}
    lib = library_data()
    spec = copy.deepcopy(spec)
    for name, key in (("vanish", "cue_vanish"), ("danger", "cue_danger"), ("text", "cue")):
        if pr.get(key):
            spec.setdefault("cues", {}).setdefault(name, {})["word"] = pr[key]
    errs = validate_spec(spec, lib)
    if errs:
        raise ValueError("JSON adegan hilang tidak valid: " + "; ".join(errs[:6]))
    ch = ch if ch is not None else recipes.chunks_of(sc)
    D = float(sc["duration"])
    seed = str(pr.get("seed") or spec.get("seed") or (sc.get("story") or {}).get("key") or sc.get("id") or "0")   # per video, not per scene id
    facts = facts_of(spec, sc, pr)
    part = pr.get("part") or None
    if part is not None and part not in PARTS:
        raise ValueError("part harus salah satu dari %s" % ", ".join(PARTS))
    on = PARTS[part] if part else BEATS
    picks, prev = {}, None
    for beat in BEATS:
        b = spec["beats"][beat]
        vid = prev = choose(beat, b["variant"], facts, seed, lib, prev)
        v = lib["beats"][beat][vid]
        picks[beat] = (vid, v, _params(v, b.get("params"), seed, beat))
    vdur = spec["beats"]["vanish"].get("duration") or picks["vanish"][1].get("duration") or 2.4
    if part:
        T, cues, cue_rep = part_timing(part, D)
    else:
        T, cues, cue_rep = resolve_timing(spec, lib, ch, D, vdur)

    scene_ops.apply_kit(sc, lib["kit"]["id"], keep_user_layers=False)
    drop = {"k_" + x for x in lib["kit"]["drop"]}
    sc["layers"] = [l for l in sc["layers"] if l["id"] not in drop]
    heading = lib["ships"][facts["kind"]]["heading"]
    S = _Scene(sc, lib, T, cues, D, heading, seed)
    _ship(S, facts["kind"], spec)

    # camera: slow push that stops at the hold, then stays (MQ10: never faster than 0.04 zoom/s)
    cam = spec.get("camera") or {}
    z0 = float(cam.get("start", 1.0))
    t_push0, t_push1 = 0.2, (max(0.6, D - 0.2) if part else max(0.6, T["hold"][0]))
    z1 = min(float(cam.get("push", 1.06)), z0 + 0.038 * (t_push1 - t_push0))
    recipes.manual_camera(sc, [recipes.kf("zoom", round(z0, 4), round(z1, 4), t_push0, t_push1, "easeInOutSine"),
                               recipes.kf("center", S.mpos([0.47, 0.54]), S.mpos([0.52, 0.53]), t_push0, t_push1, "easeInOutSine")],
                          breathing=False)
    sc["camera"]["style"] = "manual_vanish_json"

    for beat in on:
        vid, v, params = picks[beat]
        for tr in v.get("tracks", []):
            _apply_track(S, tr, params, beat)
    if part == "aftermath":   # the ship is already gone: only its wake is left, and the variant fades that
        sc["layers"] = [l for l in sc["layers"] if not l["id"].startswith(SHIP_PREFIX) or l["id"] == SHIP_PREFIX + "wake"]

    # texts: closing text on its cue word, the '?' after the ship is gone, the honesty label from the start
    txt = {} if part else (spec.get("text") or {})   # a single beat is B-roll mid-story: no closing text, no '?'
    if part:
        txt["question"] = False
    closing = None if part else (pr.get("text") if pr.get("text") is not None else txt.get("closing"))
    T_ = []
    if closing:
        T_.append(recipes.fade_in(recipes.text("lbl_close", closing, 0.5, 0.115, 0.046, font="serif", name="Teks penutup"),
                                  cues["text"], 0.6, dy=0.008))
    if txt.get("question", True):
        q = recipes.text("lbl_q", "?", 0.5, 0.32, 0.14, color="#ffd9a0", font="sans", name="Tanda tanya")
        q["weight"] = 800
        T_.append(recipes.fade_in(q, round(min(D - 0.8, T["aftermath"][0] + 0.5), 3), 0.8))
    if txt.get("label") and "ilustrasi" not in str(txt["label"]).lower():   # no "Ilustrasi ..." label on screen (user, Dec 18)
        T_.append(recipes.fade_in(recipes.text("lbl_note", txt["label"], 0.5, 0.06, 0.022, color="#c9d3dc",
                                               tracking=0.05, name="Label"), 0.2))
    sc["layers"] += [recipes._with_pill(t) for t in T_ if t["id"] == "lbl_close"] + T_

    # sound: ambience + the beats' cues (only those whose facts match), never before 0 or in the last 0.2 s
    sfx = []
    for beat in on:
        vid, v, params = picks[beat]
        for s in v.get("sfx", []):
            if _when_ok(s.get("when"), facts):
                at = min(D - 0.2, S.t(s["at"], params))
                sfx.append({"sound_id": s["sound"], "start": round(at, 2), "volume": s.get("volume", 0.35), "role": s.get("role", "secondary"),
                            "beat": beat})
    sc["sound_effects"] = sorted(sfx, key=lambda x: x["start"])
    sc["ambience"] = [{"sound_id": a, "volume": 0.2} for a in (spec.get("ambience") or ["ocean_calm_night"])]

    if part:
        return _part_report(sc, spec, seed, facts, picks, on, part, T, lib, S)
    labels = {b: picks[b][1]["label"] for b in BEATS}
    sc["background"] = {"dict_id": None, "kit": lib["kit"]["id"], "description": "Laut malam; kapal hilang (simbolis, JSON: %s)" % picks["vanish"][0]}
    sc["staging"].update({"focal_point": SHIP_PREFIX + "hull", "visual_question": "Ke mana kapal itu pergi?",
                          "primary_motion": "%s; lalu %s" % (labels["seen"], labels["vanish"].lower()),
                          "secondary_motion": labels["danger"], "emotional_pause": "diam %.1f dtk sebelum hilang" % (T["hold"][1] - T["hold"][0]),
                          "note": "simbolis; tidak menggambarkan tenggelam atau penyebab hilangnya"})
    rep = {"format": "MHA_VANISH_REPORT_V1", "spec": spec.get("id"), "seed": seed, "facts": facts,
           "variants": {b: picks[b][0] for b in BEATS}, "params": {b: picks[b][2] for b in BEATS if picks[b][2]},
           "timing": T, "cues": dict(cue_rep, at=cues), "notes": S.notes}
    sc["vanish"] = rep
    return rep


def part_timing(part, D):
    """Beat windows for one kamus beat played as its own scene: the active beats fill the scene, the rest sit at its edge."""
    D = float(D)
    if part == "seen":
        ds = D
    elif part == "danger":
        ds = round(min(max(0.3 * D, MIN["seen"]), max(MIN["seen"], D - MIN["danger"])), 3)
    else:
        ds = 0.0
    edge = 0.0 if part == "aftermath" else D
    T = {"scene": [0.0, D], "seen": [0.0, ds], "danger": [ds, edge], "hold": [edge, edge], "vanish": [edge, edge],
         "aftermath": [edge, D]}
    T = {k: [round(a, 3), round(b, 3)] for k, (a, b) in T.items()}
    return T, {"vanish": edge, "danger": ds, "text": D}, {"part": part}


def _part_report(sc, spec, seed, facts, picks, on, part, T, lib, S):
    beat = on[-1]
    label = picks[beat][1]["label"]
    sc["background"] = {"dict_id": None, "kit": lib["kit"]["id"], "description": "Laut malam; kamus kapal tahap %s (%s)" % (part, picks[beat][0])}
    sc["staging"].update({"focal_point": SHIP_PREFIX + ("wake" if part == "aftermath" else "hull"),
                          "visual_question": "Apa yang terjadi di laut?" if part != "aftermath" else "Ke mana kapal itu?",
                          "primary_motion": label, "secondary_motion": picks["seen"][1]["label"] if part == "danger" else "",
                          "note": "simbolis; satu tahap kamus kapal hilang sebagai animasi di tengah cerita"})
    rep = {"format": "MHA_VANISH_REPORT_V1", "spec": spec.get("id"), "part": part, "seed": seed, "facts": facts,
           "variants": {b: picks[b][0] for b in on}, "params": {b: picks[b][2] for b in on if picks[b][2]},
           "timing": T, "cues": {"part": part}, "notes": S.notes}
    sc["vanish"] = rep
    return rep


# ------------------------------------------------------------------ quality checks
def _opacity_zero_at(layer):
    """First time the layer's own keyframes take its opacity to ~0, else None."""
    for k in sorted((k for k in layer.get("keyframes", []) if k.get("property") == "opacity"), key=lambda k: k["start"]):
        if k["to"] <= 0.02 and k["from"] > 0.02:
            return k["end"]
    return None


def check(sc):
    """Motion-quality issues of a built vanish scene: the scene-level MQ/ST checks of mha.validator, plus
      V01 hold: ship and camera still during the hold before the vanish
      V02 layered: ship parts disappear at >= 3 different moments
      V03 gone: the ship (all but the wake) is gone soon after the vanish beat, the wake before the end
      V04 cue: the vanish starts on its cue word; moved more than 0.6 s EARLIER (scene too short) = warning. Later is by
          design: an early word is held until VANISH_FLOOR of the scene and the still tail is kept short
      V05 aftermath: at least 1.2 s of empty sea after the vanish
      V06 keyframes: known easings, no overlapping segments of one property"""
    from . import validator
    rep = sc.get("vanish") or {}
    T = rep.get("timing")
    issues = []
    r = validator.Report()
    validator.check_motion({"scenes": [sc]}, r)
    issues += [dict(i, scene_id=sc.get("id")) for i in r.issues if i["code"] not in ("MQ02", "MQ03", "MQ04", "MQ12")]
    if not T:
        return issues + [{"code": "V00", "severity": "error", "message": "scene ini tidak dibangun dari JSON adegan hilang"}]
    if rep.get("part"):   # one beat as B-roll: the ship does not vanish here, so V01-V05 do not apply
        return issues
    D = float(sc["duration"])

    def add(code, sev, msg):
        issues.append({"code": code, "severity": sev, "scene_id": sc.get("id"), "message": msg})
    ships = [l for l in sc["layers"] if l["id"].startswith(SHIP_PREFIX)]
    h0, h1 = T["hold"]
    for l in ships:
        for p in ("position", "scale"):
            a, b = _value_at(l, p, h0 + 0.01), _value_at(l, p, h1 - 0.01)
            d = max(abs(x - y) for x, y in zip(a, b)) if isinstance(a, list) else abs(a - b)
            if d > 0.002:
                add("V01", "warning", "Kapal (%s) masih bergerak saat jeda sebelum hilang (%.3f)." % (l["id"], d))
                break
    if abs(_value_at(sc["camera"], "zoom", h0 + 0.01) - _value_at(sc["camera"], "zoom", h1 - 0.01)) > 0.002:
        add("V01", "warning", "Kamera masih zoom saat jeda sebelum hilang.")
    if h1 - h0 < 0.25:
        add("V01", "warning", "Jeda sebelum hilang terlalu pendek (%.2f dtk)." % (h1 - h0))
    gone = sorted({round(t / 0.1) * 0.1 for t in (_opacity_zero_at(l) for l in ships if l["id"] != SHIP_PREFIX + "wake") if t is not None})
    if len(gone) < 3 or gone[-1] - gone[0] < 0.3:
        add("V02", "warning", "Bagian kapal hilang hampir bersamaan (%s); kurang berlapis." % ", ".join("%.1f" % g for g in gone))
    t_check = min(D - 0.05, T["aftermath"][0] + 0.3)
    for l in ships:
        if l["id"] == SHIP_PREFIX + "wake":
            if eval_layer(l, D - 0.05)["opacity"] > 0.05:
                add("V03", "warning", "Buih kapal masih terlihat di akhir scene.")
        elif eval_layer(l, t_check)["opacity"] > 0.05:
            add("V03", "error", "%s masih terlihat setelah tahap hilang." % l["id"])
    cues = rep.get("cues") or {}
    if cues.get("vanish_word") and (cues.get("vanish_shifted") or 0) < -0.6:
        add("V04", "warning", "Hilang dimulai %.1f dtk sebelum kata '%s' (scene terlalu pendek di sekitarnya)." % (-cues["vanish_shifted"], cues["vanish_word"]))
    if T["aftermath"][1] - T["aftermath"][0] < 1.2:
        add("V05", "warning", "Sisa setelah hilang hanya %.1f dtk." % (T["aftermath"][1] - T["aftermath"][0]))
    for o in [sc["camera"]] + sc["layers"]:
        segs = sorted((k for k in o.get("keyframes", []) if not k.get("auto")), key=lambda k: (k["property"], k["start"]))
        for a, b in zip(segs, segs[1:]):
            if a["property"] == b["property"] and b["start"] < a["end"] - 1e-6:
                add("V06", "error", "%s.%s: keyframe tumpang tindih (%.2f < %.2f)." % (o.get("id", "camera"), a["property"], b["start"], a["end"]))
        for k in segs:
            if k.get("easing", "easeInOutSine") not in EASINGS:
                add("V06", "error", "%s.%s: easing '%s' tidak dikenal." % (o.get("id", "camera"), k["property"], k.get("easing")))
    return issues
