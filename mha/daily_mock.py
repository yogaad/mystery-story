"""Fake LLM / TTS / Whisper / AI pictures for `python -m mha.daily run --mock` and the tests: the whole daily path runs
offline and free. The LLM answer is data/daily/mock_story.json (Patriot 1812, researched), bent to the plan it is asked for
(hook, opening, ending, thumbnail) so the gate and the QC see what a real answer would look like."""
import contextlib
import copy
import json
import os
import re
import subprocess
import tempfile
import wave
from unittest import mock

from . import ai_images, library, narration, relay

MOCK_FILE = os.path.join(library.DATA, "daily", "mock_story.json")
OPTS = {"story": None, "silent": False}   # set by mocked(): another mock answer file; silent = no voice-over (script timing only)


def story_for(plan, base=None):
    """The mock answer for a plan: the sample story with that hook, opening, ending and thumbnail."""
    src = base or json.load(open(OPTS["story"] or MOCK_FILE, encoding="utf-8"))
    d = copy.deepcopy(src["story"])
    scenes = sorted(d["scenes"], key=lambda s: s["scene"])
    route = next(s for s in scenes if s.get("recipe") == "route_map")["recipe_params"]
    if plan.get("hook") in src["hooks"]:
        d["script"][0]["text"] = src["hooks"][plan["hook"]]
    if plan.get("thumb") in src["thumbs"]:
        d["thumbnail"]["cta"] = src["thumbs"][plan["thumb"]]
    first, last = scenes[0], scenes[-1]
    op, end = plan.get("opening"), plan.get("ending")
    if op in (src.get("openings") or {}) or end in (src.get("endings") or {}):   # the mock file says how its story bends
        for sc, alt in ((first, (src.get("openings") or {}).get(op)), (last, (src.get("endings") or {}).get(end))):
            if alt:
                sc.update(json.loads(json.dumps(alt)))
                if alt.get("recipe") != "ai_scene":
                    sc.pop("image_prompt", None)
        return d
    if op == "place_map":
        first["recipe"], first["recipe_params"] = "place_map", {"place": dict(route["places"][0], cue=None), "title": "PATRIOT",
                                                                "subtitle": "Georgetown · 1812", "event": "approach"}
        first.pop("image_prompt", None)
    end = plan.get("ending")
    if end == "lost_map":
        last["recipe"], last["recipe_params"] = "lost_map", {"text": "Tak pernah ditemukan", "cue": "ditemukan", "people": 0}
    elif end == "crowd_count":
        last["recipe"], last["recipe_params"] = "crowd_count", {"count": 5, "label": "orang di kapal", "cue": "abad"}
    elif end == "ai_scene":
        last["recipe"], last["recipe_params"] = "ai_scene", {"label": "Tak pernah ditemukan", "cue": "ditemukan", "fx": "calm"}
    return d


def fake_llm(prompt):
    m = re.search(r"DAILY_PLAN: (\{[^}]*\})", prompt)
    return json.dumps(story_for(json.loads(m.group(1)) if m else {}), ensure_ascii=False)


SPOKEN = []   # texts voiced by fake_tts, heard back by fake_transcribe


def fake_tts(text):
    """Pink noise as long as a voice would take (words / 2.3 + 1 s): a real audio track for the audio checks. With
    OPTS['silent'] (run --mock --no-vo) it is silence of the same length: the video has no voice-over, the scene timing
    still comes from the script (words spread evenly, as fake_transcribe hears them)."""
    SPOKEN.append(text)
    dur = len(text.split()) / 2.3 + 1.0
    out = tempfile.mktemp(suffix=".mp3")
    src = "anullsrc=r=44100:cl=mono" if OPTS["silent"] else "anoisesrc=c=pink:a=0.08:d=%.2f" % dur
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", src, "-t", "%.2f" % dur, "-ar", "44100",
                    "-ac", "1", "-b:a", "64k", out], check=True)
    with open(out, "rb") as f:
        data = f.read()
    os.unlink(out)
    return data


def fake_transcribe(path, language=None, backend=None, progress=None):
    """The words last voiced, spread evenly over the WAV (a perfect listener)."""
    words = (SPOKEN[-1] if SPOKEN else "").split()
    try:
        with wave.open(path) as w:
            dur = w.getnframes() / float(w.getframerate())
    except (wave.Error, OSError, EOFError):
        dur = len(words) / 2.3 + 1.0
    step = (dur - 0.6) / max(1, len(words))
    return [{"word": x, "start": round(0.3 + i * step, 3), "end": round(0.3 + i * step + step * 0.8, 3), "p": 1.0} for i, x in enumerate(words)]


def fake_image(name, subject, provider=None, seed=1872, style=True, ref=None):
    """A sepia picture with the scene's subject written on it, saved like ai_images.save does."""
    from PIL import Image, ImageDraw
    h = sum(map(ord, name)) % 40
    img = Image.new("RGB", (1024, 1536))
    d = ImageDraw.Draw(img)
    for y in range(1536):
        t = y / 1536.0
        d.line([(0, y), (1024, y)], fill=(int(120 + 70 * t) - h, int(95 + 55 * t) - h, int(70 + 30 * t)))
    d.ellipse([312, 700, 712, 900], fill=(60, 45, 35))
    d.text((40, 60), "MOCK: " + subject[:70], fill=(240, 230, 210))
    os.makedirs(os.path.join(ai_images.OUT, "raw"), exist_ok=True)
    img.save(os.path.join(ai_images.OUT, "raw", name + ".png"))
    img.resize((540, 810)).save(os.path.join(ai_images.OUT, name + ".png"))
    img.resize((540, 810)).save(os.path.join(ai_images.OUT, name + "_card.png"))
    img.resize((1080, 1620)).save(os.path.join(ai_images.OUT, name + "_full.png"))
    mp = os.path.join(ai_images.OUT, "manifest.json")
    try:
        man = json.load(open(mp, encoding="utf-8"))
    except (OSError, ValueError):
        man = {}
    man[name] = {"provider": "mock" + (", ref " + ref if ref else ""), "prompt": subject}
    with open(mp, "w", encoding="utf-8") as f:
        json.dump(man, f, indent=1)
    return {"name": name, "provider": "mock"}


@contextlib.contextmanager
def mocked(story=None, silent=False):
    del SPOKEN[:]
    OPTS.update(story=story, silent=silent)
    with mock.patch.object(relay, "key", lambda name: "mock"), \
            mock.patch.object(relay, "llm", fake_llm), \
            mock.patch.object(relay, "tts", fake_tts), \
            mock.patch.object(narration, "whisper_status", lambda: {"available": True, "backend": "mock"}), \
            mock.patch.object(narration, "transcribe", fake_transcribe), \
            mock.patch.object(ai_images, "generate", fake_image):
        try:
            yield
        finally:
            OPTS.update(story=None, silent=False)


@contextlib.contextmanager
def sandbox(root):
    """For `run --mock` on a live server: the mock project goes to <root>/mock-projects (not the app's project list) and
    the fake pictures it adds to assets/scenes/collage are removed again afterwards, with their manifest entries."""
    from . import store
    before = set(os.listdir(ai_images.OUT)) if os.path.isdir(ai_images.OUT) else set()
    raw = os.path.join(ai_images.OUT, "raw")
    raw_before = set(os.listdir(raw)) if os.path.isdir(raw) else set()
    mp = os.path.join(ai_images.OUT, "manifest.json")
    manifest = open(mp, "rb").read() if os.path.exists(mp) else None
    old = store.PROJECTS
    store.PROJECTS = os.path.join(root, "mock-projects")
    os.makedirs(store.PROJECTS, exist_ok=True)
    try:
        yield
    finally:
        store.PROJECTS = old
        for d, keep in ((ai_images.OUT, before), (raw, raw_before)):
            if os.path.isdir(d):
                for f in set(os.listdir(d)) - keep:
                    if f != "manifest.json" and os.path.isfile(os.path.join(d, f)):
                        os.remove(os.path.join(d, f))
        if manifest is None:
            if os.path.exists(mp):
                os.remove(mp)
        else:
            with open(mp, "wb") as f:
                f.write(manifest)

