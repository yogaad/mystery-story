"""Rough cut of the 60 s Mary Celeste story with a synthetic Indonesian narration.

Takes the eight scenes of projects/mary-celeste-1872 and replaces the visual of beat 4 (the missing lifeboat)
with the two new shots from pelaut_sadar_cut.py: the mate's last steps (side-view rig, no narration) and the
cut to the 3/4 key frame; the line "Satu-satunya sekoci hilang..." starts once the surprise has been held and the
camera starts easing toward the empty chocks.

Narration: espeak-ng with the MBROLA Indonesian voice (mb-id1), generated per scene, so every scene's length is
set from its real speech length (lead-in + speech + tail). The subtitle chunks are laid over the same speech span,
which also gives the music ducking its speech windows. Written to projects/<id>/narasi.wav.

Needs: espeak-ng, mbrola, mbrola-id1 (apt) -- only to (re)generate the voice; the WAV is kept with the project.
Run: python3 tools/scenes/mary_celeste_rough_cut.py
"""
import copy
import os
import re
import subprocess
import sys
import tempfile
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mha import library, models, store  # noqa: E402
from mha.compile import compile_scene  # noqa: E402
from mha.subtitles import auto_chunks  # noqa: E402
import pelaut_sadar_cut as cut  # noqa: E402

PID = "mary-celeste-rough-cut"
SOURCE = "mary-celeste-1872"
VOICE, SPEED = "mb-id1", 178   # words per minute given to espeak-ng
SR = 22050
LEAD, TAIL = 0.3, 0.45         # silence before / after the line inside each scene
REACT_HOLD = 1.2               # 3/4 shot: hold the surprise this long before the line starts

# spoken forms where the written form reads badly in TTS (the subtitles keep the written form)
SPOKEN = [(r"\b1\.701\b", "seribu tujuh ratus satu"), (r"\b1872\b", "delapan belas tujuh puluh dua"),
          (r"\b1884\b", "delapan belas delapan puluh empat"), (r"\b25\b", "dua puluh lima")]


def spoken(text):
    for pat, rep in SPOKEN:
        text = re.sub(pat, rep, text)
    return text


def tts(text, path):
    subprocess.run(["espeak-ng", "-v", VOICE, "-s", str(SPEED), "-w", path, spoken(text)], check=True)
    with wave.open(path) as w:
        sr, n, raw = w.getframerate(), w.getnframes(), w.readframes(w.getnframes())
    x = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    if sr != SR:
        x = np.interp(np.arange(int(len(x) * SR / sr)) * sr / SR, np.arange(len(x)), x).astype(np.float32)
    # trim the synthesiser's own leading / trailing silence so timing is exact
    nz = np.where(np.abs(x) > 0.01)[0]
    x = x[max(0, nz[0] - 200): nz[-1] + 400] if len(nz) else x
    return x / max(1e-6, np.abs(x).max()) * 0.8


def set_speech(sc, lead, speech, duration):
    sc["duration"] = round(duration, 3)
    sc["subtitles"]["auto"] = False
    sc["subtitles"]["chunks"] = auto_chunks(sc["narration"], duration, lead_in=lead, tail=max(0.05, duration - lead - speech))


def build():
    library.clear_cache()
    src = store.load(SOURCE)
    p = copy.deepcopy(src)
    p["id"] = PID
    p["title"] = "Mary Celeste (rough cut dengan narasi)"
    tmp = tempfile.mkdtemp(prefix="mha_vo_")
    old = p["scenes"]
    beat4 = next(s for s in old if s["id"] == "sc_04")
    side, q = cut.shot_side(p), cut.shot_3q(p)
    side.update({"id": "sc_04a", "narration": "", "ambience": [{"sound_id": "ocean_hull_lap", "volume": 0.2}],
                 "sound_effects": [{"sound_id": "footsteps_wood", "start": 0.0, "volume": 0.35, "role": "primary"}]})
    q.update({"id": "sc_04b", "narration": beat4["narration"], "ambience": [{"sound_id": "ocean_hull_lap", "volume": 0.2}],
              "sound_effects": [{"sound_id": "wood_creak_01", "start": 0.2, "volume": 0.3, "role": "secondary"}],
              "music": beat4.get("music"), "source_ids": beat4.get("source_ids", [])})
    q["subtitles"]["auto"] = False
    scenes = []
    for sc in old:
        scenes += [side, q] if sc["id"] == "sc_04" else [sc]
    clips = {}
    for sc in scenes:
        if sc.get("narration"):
            clips[sc["id"]] = tts(sc["narration"], os.path.join(tmp, sc["id"] + ".wav"))
    words = sum(len(s["narration"].split()) for s in scenes if s.get("narration"))
    wps = round(words / sum(len(x) / SR for x in clips.values()), 2)
    for sc in scenes:
        x = clips.get(sc["id"])
        if x is None:
            continue
        sp = len(x) / SR
        lead = REACT_HOLD if sc["id"] == "sc_04b" else LEAD
        # the validator budgets words / wps per scene: never cut a scene shorter than that
        dur = max(lead + sp + TAIL, len(sc["narration"].split()) / wps - 0.25)
        if sc["id"] == "sc_04b":
            dur = max(dur, cut.SHOT2)
            # the push-in toward the chocks runs under the whole line
            for k in sc["camera"]["keyframes"]:
                k["end"] = round(dur - 0.2, 3)
        set_speech(sc, lead, sp, dur)
        clips[sc["id"]] = (lead, x)
    p["scenes"] = scenes
    for sc in scenes:
        compile_scene(sc)
    total = models.retime(p)
    # one narration track on the project timeline
    vo = np.zeros(int(np.ceil(total * SR)) + SR, np.float32)
    for sc in scenes:
        c = clips.get(sc["id"])
        if c:
            i = int((sc["start_time"] + c[0]) * SR)
            vo[i:i + len(c[1])] += c[1]
    p["settings"].update({"target_duration": 60.0, "duration_tolerance": 5.0, "words_per_second": wps})
    d = store.project_dir(PID)
    os.makedirs(d, exist_ok=True)
    rel = os.path.join("projects", PID, "narasi.wav")
    with wave.open(os.path.join(ROOT, rel), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(vo, -1, 1) * 32767).astype(np.int16).tobytes())
    p["audio"]["narration"] = {"file": rel, "volume": 1.0, "voice": "espeak-ng %s, %d wpm (sintetis, sementara)" % (VOICE, SPEED)}
    return p, total


if __name__ == "__main__":
    pr, T = build()
    store.save(pr)
    for s in pr["scenes"]:
        print("%-6s %5.2f-%5.2f  %s" % (s["id"], s["start_time"], s["end_time"], s.get("narration", "")[:60]))
    print("total %.2f s, wps %.2f" % (T, pr["settings"]["words_per_second"]))
