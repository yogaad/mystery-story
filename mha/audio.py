"""Placeholder audio: synthesizes every sound from its recipe in data/sound_library.json and
data/music_library.json, then mixes music, ambience, SFX and (optional) narration following
audio_plan.json: music 25-35%, ambience 15-25%, max 3 primary SFX per scene, ducking under
speech, silence drop before the key fact. Real recordings can replace any sound later: put a
WAV at the sound's `filename` (under assets/) and it is used instead of the synth.
Only numpy + the stdlib wave module (no extra dependencies).
"""
import os
import subprocess
import wave
import zlib

import numpy as np

from . import library

SR = 44100


def _rng(seed):
    return np.random.default_rng(zlib.crc32(str(seed).encode()))


def _filter(x, lo=None, hi=None):
    """Brick-ish band filter in the frequency domain with soft edges (fast, no scipy)."""
    n = len(x)
    if n < 8:
        return x
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    g = np.ones_like(f)
    if hi:
        g *= 1 / (1 + (f / hi) ** 4)
    if lo:
        g *= 1 / (1 + (lo / np.maximum(f, 1e-3)) ** 4)
    return np.fft.irfft(X * g, n).astype(np.float32)


def _norm(x, peak=0.9):
    m = float(np.max(np.abs(x))) if len(x) else 0
    return (x * (peak / m)).astype(np.float32) if m > 1e-9 else x.astype(np.float32)


def _env(n, a=0.01, r=0.2):
    t = np.arange(n) / SR
    dur = n / SR
    e = np.minimum(1, t / max(a, 1e-4)) * np.minimum(1, np.maximum(0, (dur - t)) / max(r, 1e-4))
    return e.astype(np.float32)


def _decay(n, k):
    return np.exp(-np.arange(n) / SR * k).astype(np.float32)


def _hit(f, dur, k=6.0, noise=0.2, rng=None, drop=0.5):
    n = int(dur * SR)
    t = np.arange(n) / SR
    fr = f * (1 + drop * np.exp(-t * 18))
    ph = 2 * np.pi * np.cumsum(fr) / SR
    s = np.sin(ph) * _decay(n, k)
    if noise and rng is not None:
        s += _filter(rng.standard_normal(n).astype(np.float32), hi=2500) * _decay(n, 40) * noise
    return s.astype(np.float32)


def _place(buf, clip, at):
    i = int(at * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(clip))
    buf[i:j] += clip[: j - i]


def synth(recipe, dur, seed="x"):
    """Return a mono float32 clip (peak ~0.9) for a synth recipe."""
    rng = _rng(seed)
    n = max(1, int(dur * SR))
    t = np.arange(n, dtype=np.float32) / SR
    ty = recipe.get("type")
    noise = lambda: rng.standard_normal(n).astype(np.float32)  # noqa: E731
    if ty == "noise_swell":
        rate = recipe.get("rate", 0.12)
        s = _filter(noise(), lo=60, hi=recipe.get("lp", 700)) * (0.55 + 0.45 * np.sin(2 * np.pi * rate * t + rng.uniform(0, 6)))
        s += _filter(noise(), lo=900, hi=2500) * 0.15 * np.clip(np.sin(2 * np.pi * rate * 1.7 * t), 0, 1) ** 3
    elif ty == "wind":
        mod = _filter(rng.standard_normal(n).astype(np.float32), hi=0.6)
        mod = 0.5 + 0.5 * mod / (np.max(np.abs(mod)) + 1e-9)
        s = _filter(noise(), lo=120, hi=recipe.get("lp", 400)) * mod
    elif ty == "creak":
        s = np.zeros(n, np.float32)
        ln = recipe.get("len", 2.5)
        for st in np.arange(0.1, dur, max(ln * 1.3, 1.2)):
            m = int(min(ln, dur - st) * SR)
            if m < 100:
                continue
            tt = np.arange(m) / SR
            f = recipe.get("f", 90) * (1 + 0.35 * np.sin(2 * np.pi * 0.7 * tt) + 0.1 * rng.standard_normal(m).cumsum() / np.sqrt(m))
            ph = np.cumsum(f) / SR
            saw = 2 * (ph - np.floor(ph)) - 1
            _place(s, (_filter(saw.astype(np.float32), lo=150, hi=1800) * _env(m, 0.25, 0.4)), st)
    elif ty == "bell":
        f = recipe.get("f", 520)
        s = sum(a * np.sin(2 * np.pi * f * k * t) * _decay(n, d) for k, a, d in ((1, 1, 0.8), (2.76, 0.5, 1.4), (5.4, 0.25, 2.5), (8.9, 0.1, 4)))
    elif ty == "metal":
        s = np.zeros(n, np.float32)
        for i in range(recipe.get("hits", 4)):
            c = _hit(recipe.get("f", 900) * rng.uniform(0.8, 1.3), 0.5, k=12, noise=0.6, rng=rng, drop=0.05)
            c += 0.4 * _hit(recipe.get("f", 900) * 2.7, 0.5, k=20, noise=0, drop=0)
            _place(s, c * rng.uniform(0.4, 1), 0.05 + i * dur / max(1, recipe.get("hits", 4)) * rng.uniform(0.6, 1))
    elif ty == "static":
        s = _filter(noise(), lo=800, hi=6000) * (0.6 + 0.4 * (rng.random(n) > 0.995).astype(np.float32).cumsum() % 2)
    elif ty == "tuning":
        f = 400 + 900 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.3 * t))
        s = 0.5 * np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.5 * _filter(noise(), lo=900, hi=5000)
    elif ty == "beep_cut":
        s = np.zeros(n, np.float32)
        for st in (0.1, 0.5, 0.9):
            m = int(0.25 * SR)
            _place(s, np.sin(2 * np.pi * recipe.get("f", 1000) * np.arange(m) / SR).astype(np.float32) * _env(m, 0.005, 0.01), st)
        _place(s, _filter(rng.standard_normal(int(0.3 * SR)).astype(np.float32), lo=800) * 0.4, 1.25)
    elif ty == "morse_sos":   # · · ·  – – –  · · ·  on a radio tone, over a thin static bed
        s = _filter(noise(), lo=900, hi=4500) * 0.08
        u, f = recipe.get("unit", 0.085), recipe.get("f", 720)
        st = 0.15
        while st < dur - 1.0:
            for sym in "...---...":
                m = int((u if sym == "." else 3 * u) * SR)
                tone = np.sin(2 * np.pi * f * np.arange(m) / SR).astype(np.float32) * _env(m, 0.004, 0.008)
                _place(s, tone * 0.9, st)
                st += (u if sym == "." else 3 * u) + u
            st += 7 * u
        s = _filter(s, lo=350, hi=3200)
    elif ty == "war_distant":   # far artillery thumps with long tails + muffled bursts of rifle / machine-gun fire
        s = _filter(noise(), lo=30, hi=160) * 0.12
        for st in (0.2, 1.4, 2.1, 3.6, 4.4):
            if st < dur - 0.5:
                m = int(min(2.5, dur - st) * SR)
                tt = np.arange(m) / SR
                boom = _filter(rng.standard_normal(m).astype(np.float32), hi=140) * np.exp(-tt * 2.2) * np.minimum(1, tt / 0.03)
                boom += np.sin(2 * np.pi * (42 - 12 * tt) * tt).astype(np.float32) * np.exp(-tt * 3.5) * 0.8
                _place(s, boom * rng.uniform(0.6, 1.0), st)
        for st in (0.8, 2.8, 4.0):
            for k in range(int(rng.integers(5, 9))):
                m = int(0.05 * SR)
                c = _filter(rng.standard_normal(m).astype(np.float32), lo=200, hi=1400) * _env(m, 0.002, 0.03)
                _place(s, c * 0.45, st + k * rng.uniform(0.08, 0.13))
    elif ty == "paper":
        s = np.zeros(n, np.float32)
        for i in range(recipe.get("n", 1)):
            m = int(min(0.6, dur) * SR)
            c = _filter(rng.standard_normal(m).astype(np.float32), lo=1500, hi=7000)
            c *= _env(m, 0.08, 0.3) * (0.5 + 0.5 * np.abs(np.sin(np.arange(m) / SR * 2 * np.pi * 9)))
            _place(s, c, 0.05 + i * 0.5)
    elif ty == "scratch":
        s = _filter(noise(), lo=2500, hi=8000) * (np.sin(2 * np.pi * 5.5 * t) > 0.2).astype(np.float32) * _env(n, 0.1, 0.4)
    elif ty == "steps":
        s = np.zeros(n, np.float32)
        for st in np.arange(0.2, dur - 0.3, 0.62):
            _place(s, _hit(recipe.get("f", 120), 0.35, k=18, noise=0.5, rng=rng), st)
    elif ty == "breath":
        s = _filter(noise(), lo=300, hi=1800) * np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 2
    elif ty in ("tick", "tick_stop"):
        s = np.zeros(n, np.float32)
        step = 60.0 / recipe.get("bpm", 60)
        stop = dur * 0.55 if ty == "tick_stop" else dur
        for i, st in enumerate(np.arange(0.05, stop, step)):
            _place(s, _hit(2400 if i % 2 else 2000, 0.05, k=90, noise=0.3, rng=rng, drop=0), st)
    elif ty == "drip":
        s = np.zeros(n, np.float32)
        st = 0.3
        while st < dur - 0.2:
            m = int(0.12 * SR)
            tt = np.arange(m) / SR
            _place(s, (np.sin(2 * np.pi * (1300 - 4000 * tt) * tt) * np.exp(-tt * 40)).astype(np.float32), st)
            st += rng.uniform(0.9, 2.2)
    elif ty == "thunder":
        s = _filter(noise(), hi=180) * _decay(n, 0.9) * np.minimum(1, t / 0.4)
        s += _filter(noise(), hi=900) * _decay(n, 4) * 0.3
    elif ty == "hit":
        s = _hit(recipe.get("f", 48), dur, k=2.2, noise=0.25, rng=rng, drop=1.0)
    elif ty == "knock":
        s = np.zeros(n, np.float32)
        for i in range(recipe.get("n", 3)):
            _place(s, _hit(140, 0.25, k=25, noise=0.6, rng=rng), 0.1 + i * 0.32)
    elif ty == "riser":
        f = 80 + 600 * (t / dur) ** 2
        s = (0.5 * np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.5 * _filter(noise(), lo=400, hi=4000)) * (t / dur) ** 2
    elif ty == "pulse":
        beat = 60.0 / recipe.get("bpm", 72)
        ph = (t % beat) / beat
        s = np.sin(2 * np.pi * recipe.get("f", 55) * t) * np.exp(-ph * 7)
    elif ty == "roomtone":
        s = _filter(noise(), lo=40, hi=300) * 0.6
    elif ty == "reverse_swell":
        s = (_filter(noise(), lo=200, hi=3000) * 0.5 + 0.5 * np.sin(2 * np.pi * 110 * t)) * (t / dur) ** 3
    elif ty == "drone":
        f = recipe.get("f", 55)
        s = np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * f * 1.5 * t + 0.3) + 0.3 * np.sin(2 * np.pi * (f * 2 + 0.4) * t)
        s *= 0.7 + 0.3 * np.sin(2 * np.pi * 0.07 * t)
    elif ty == "crackle":
        clicks = (rng.random(n) > 0.9993).astype(np.float32) * rng.uniform(-1, 1, n).astype(np.float32)
        s = _filter(clicks, lo=500, hi=6000) * 3 + _filter(noise(), lo=2000, hi=8000) * 0.08
    elif ty in ("pad", "pulse_pad"):
        root = recipe.get("root", 55)
        s = np.zeros(n, np.float32)
        for k, mult in enumerate(recipe.get("chord", [1, 1.5, 2])):
            for det in (-0.12, 0.12):
                s += np.sin(2 * np.pi * (root * mult + det) * t + k).astype(np.float32)
        s = _filter(s, hi=900) * (0.75 + 0.25 * np.sin(2 * np.pi * recipe.get("lfo", 0.05) * t))
        if ty == "pulse_pad":
            beat = 60.0 / recipe.get("bpm", 72)
            s += 0.6 * np.sin(2 * np.pi * root * t) * np.exp(-((t % beat) / beat) * 8)
    elif ty == "plucks":
        s = np.zeros(n, np.float32)
        step = 60.0 / recipe.get("bpm", 60)
        sc = recipe.get("scale", [1, 1.2, 1.5])
        for st in np.arange(0.1, dur, step):
            f = recipe.get("root", 523) * sc[int(rng.integers(len(sc)))]
            _place(s, _hit(f, min(1.5, step * 1.5), k=3.5, noise=0, drop=0), st)
    elif ty == "explosion":   # sharp crack, a falling low body, a sub thump and a tail of debris
        body = _filter(noise(), lo=30, hi=recipe.get("lp", 1100)) * np.exp(-t * 2.4)
        thump = np.sin(2 * np.pi * (60 - 34 * np.minimum(t, 1.4) / 1.4) * t) * np.exp(-t * 2.8)
        crack = _filter(noise(), lo=1400, hi=7500) * np.exp(-t * 16) * 0.8
        grit = _filter((rng.random(n) > 0.9993).astype(np.float32) * rng.uniform(-1, 1, n).astype(np.float32), lo=300, hi=5000) * 4 * np.exp(-t * 1.1)
        s = body * 1.1 + thump * 1.3 + crack + grit * 0.5
    elif ty == "engine":   # propeller / motor: a sawtooth at the firing rate with a slow rev wobble over a rumble
        f0 = recipe.get("f", 85) * (1 + 0.04 * np.sin(2 * np.pi * 0.31 * t))
        ph = np.cumsum(f0) / SR
        saw = 2 * (ph - np.floor(ph)) - 1
        am = 1 + 0.45 * np.sin(2 * np.pi * recipe.get("rpm", 22) * t)
        s = _filter((saw * am).astype(np.float32), lo=50, hi=recipe.get("hi", 900)) + 0.35 * _filter(noise(), lo=40, hi=420)
    elif ty == "whistle_fall":   # a falling whistle that ends in air noise
        f = 250 + 1900 * (1 - t / dur) ** 1.7
        s = 0.55 * np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.35 * _filter(noise(), lo=800, hi=5000) * (t / dur) ** 1.5
        s = s * np.minimum(1, t / 0.15)
    elif ty == "ping":   # radar ping with one echo
        m = int(0.9 * SR)
        tt = np.arange(m) / SR
        p1 = np.sin(2 * np.pi * recipe.get("f", 1250) * tt) * np.exp(-tt * 7)
        s = np.zeros(n, np.float32)
        _place(s, p1.astype(np.float32), 0.02)
        _place(s, (p1 * 0.35).astype(np.float32), 0.32)
    elif ty == "screech":   # tyres: band-limited noise with a wavering grip
        s = _filter(noise(), lo=1700, hi=5600) * (0.55 + 0.45 * np.sin(2 * np.pi * 11 * t + 1.0)) * _env(n, 0.05, 0.35)
    elif ty == "rumble":   # rock / avalanche: deep noise with slow surges and cracks of stone
        s = _filter(noise(), lo=25, hi=170) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.7 * t)) + 0.5 * _filter((rng.random(n) > 0.9985).astype(np.float32) * rng.uniform(-1, 1, n).astype(np.float32), lo=200, hi=2500) * 3
    else:
        s = _filter(noise(), hi=500) * 0.3
    s = np.asarray(s, np.float32)
    return _norm(s * _env(n, 0.02, 0.05))


def _ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def load_file(path, dur=None):
    """Decode any audio file to mono float32 at SR via ffmpeg (None if missing/failed)."""
    if not path or not os.path.isfile(path):
        return None
    try:
        out = subprocess.run([_ffmpeg(), "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                             capture_output=True, check=True).stdout
        x = np.frombuffer(out, np.float32).copy()
        return x[: int(dur * SR)] if dur else x
    except Exception:
        return None


_CACHE = {}


def clip(sound_id, dur):
    """A sound clip: a real file at the sound's filename if present, otherwise the synth recipe."""
    snd = library.sound_library()["sounds"].get(sound_id) or library.music_library()["tracks"].get(sound_id)
    if snd is None or snd.get("disabled"):  # disabled sounds (the farting "creak" synth) are silent everywhere
        return np.zeros(int(dur * SR), np.float32)
    key = (sound_id, round(dur, 2))
    if key not in _CACHE:
        real = load_file(os.path.join(library.ASSETS, snd.get("filename", "")))
        if real is not None and len(real):
            reps = int(np.ceil(dur * SR / len(real))) if snd.get("loopable", True) else 1
            x = np.tile(real, reps)[: int(dur * SR)]
        else:
            base = dur if snd.get("loopable", True) else min(dur, float(snd.get("duration", 2.0)))
            x = synth(snd["synth"], base, seed=sound_id)
        _CACHE[key] = _norm(x)
    # the cache key rounds to 0.01 s, so two close lengths share one clip: always hand back exactly the samples asked
    # for (a few samples off made mix() crash on long videos)
    x = _CACHE[key]
    n = int(dur * SR)
    return x[:n] if len(x) >= n else np.concatenate([x, np.zeros(n - len(x), np.float32)])


def _ramp_gain(n, points):
    """Piecewise-linear gain curve from [(time, gain), ...]."""
    if not points:
        return np.ones(n, np.float32)
    ts = np.array([p[0] for p in points]) * SR
    gs = np.array([p[1] for p in points])
    return np.interp(np.arange(n), ts, gs).astype(np.float32)


def mix(plan, narration_path=None, offset=0.0, duration=None):
    """Mix an audio_plan (from export.audio_plan_json) into a mono float32 track."""
    D = duration or plan["duration"]
    n = int(np.ceil(D * SR)) + 1
    rules = plan["mix_rules"]
    music = np.zeros(n, np.float32)
    amb = np.zeros(n, np.float32)
    sfx = np.zeros(n, np.float32)
    for m in plan["music"]:
        s, e = max(0, m["start"] - offset), min(D, m["end"] - offset)
        if e <= s:
            continue
        c = clip(m["track_id"], e - s + 0.01) * _env(int((e - s + 0.01) * SR), 1.5, 1.5)
        _place(music, c * min(m["volume"], rules["music_ratio"][1]), s)
    for a in plan["ambience"]:
        s, e = max(0, a["start"] - offset), min(D, a["end"] - offset)
        if e <= s:
            continue
        L = e - s + 0.6
        c = clip(a["sound_id"], L) * _env(int(L * SR), 0.4, 0.6)
        _place(amb, c * min(a["volume"], rules["ambience_ratio"][1]), max(0, s - 0.3))
    for x in plan["sfx"]:
        t = x["time"] - offset
        if t < 0 or t >= D:
            continue
        snd = library.sound_library()["sounds"].get(x["sound_id"], {})
        L = min(float(snd.get("duration", 2.0)), float(x.get("max_dur", 1e9)))   # an entry may cap its own length (tail faded)
        c = clip(x["sound_id"], L)
        if L < float(snd.get("duration", 2.0)):
            c = c * _env(len(c), 0.01, min(0.4, L / 3))
        _place(sfx, c * min(float(x.get("volume", 0.5)), rules["sfx_peak_max"]), t)
    # silence drop: music falls away before the key fact, then returns
    pts = [(0, 1.0)]
    for d in plan.get("silence_drops", []):
        t = d["time"] - offset
        pts += [(max(0, t - d["duration"] - 0.15), 1.0), (max(0, t - d["duration"]), d["music_to"]), (t + 0.2, d["music_to"]), (t + 1.6, 1.0)]
    pts.sort()
    music *= _ramp_gain(n, pts)
    # ducking under speech (narration has priority)
    duck = 10 ** (rules["duck_db_under_narration"] / 20.0)
    g = np.ones(n, np.float32)
    for a, b in plan["narration"]["speech_windows"]:
        i, j = int(max(0, a - offset - 0.1) * SR), int(max(0, b - offset + 0.15) * SR)
        g[i:j] = duck
    k = int(0.12 * SR)
    g = np.convolve(g, np.ones(k, np.float32) / k, mode="same").astype(np.float32)
    music *= g
    amb *= 0.4 * g * g   # the sea bed is a noise floor: held well below the voice and ducked twice as deep as the music
    out = music + amb + sfx
    vo = load_file(narration_path, None)
    if vo is not None:
        vo = vo[int(offset * SR):]
        loud = np.abs(vo) > 0.02
        if loud.any():   # a TTS voice is quiet and peaky: bring its speech level to RMS 0.16 (about -16 dBFS)
            vo = vo * min(0.16 / max(float(np.sqrt(np.mean(vo[loud] ** 2))), 1e-4), 8.0)
        _place(out, vo * plan["narration"].get("volume", 1.0), 0)
    return np.tanh(out * 1.1).astype(np.float32) * 0.95


def write_wav(path, x):
    x16 = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(x16.tobytes())
    return path
