"""Narration from your own recording + local Whisper (turbo) timing, so subtitles, cuts and on-screen text follow
the voice that is actually in the video.

  whisper_status()          which local Whisper is installed (mlx-whisper, openai-whisper, faster-whisper,
                            whisper.cpp) and how to install one; checked on the first run of the app
  save_narration(p, data)   store an uploaded WAV (or MP3/M4A via ffmpeg) as projects/<id>/narasi.wav and lock it
  transcribe(path)          word timestamps from the local Whisper  -> [{"word", "start", "end", "p"}]
  align(p, words)           match the script words (scene narration) to the heard words; unmatched script words
                            get interpolated times. Report: match ratio, per scene first/last word, words not heard
  apply(p, alignment)       subtitle chunks from the real word times; each narrated scene starts LEAD s before its
                            first word (cut on the boundary between scenes' speech); silent scenes keep their length
                            inside the gap when it fits (else flagged). Writes projects/<id>/subtitle.srt
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import wave
from difflib import SequenceMatcher

from . import models, relay, settings, store
from .library import ROOT
from .subtitles import split_phrases

LEAD, TAIL = 0.3, 0.45
BACKENDS = ("mlx", "openai", "faster", "cpp")
MODELS = {"mlx": "mlx-community/whisper-large-v3-turbo", "openai": "turbo", "faster": "large-v3-turbo",
          "cpp": "ggml-large-v3-turbo.bin"}


# ------------------------------------------------------------------ whisper availability
def _has(mod):
    import importlib.util
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError, ValueError):
        return False


def _faster_python():
    """Python that can import faster_whisper: this one, or the separate .venv-whisper (Python 3.12) next to the app."""
    import sys
    if _has("faster_whisper"):
        return sys.executable
    p = os.path.join(ROOT, ".venv-whisper", "bin", "python")
    return p if os.path.exists(p) else None


_FASTER_SCRIPT = (
    "import sys, json\nfrom faster_whisper import WhisperModel\n"
    "try:\n    m = WhisperModel(sys.argv[1], compute_type='int8', local_files_only=True)\nexcept Exception:\n    m = WhisperModel(sys.argv[1], compute_type='int8')\n"
    "segs, _ = m.transcribe(sys.argv[2], word_timestamps=True, language=sys.argv[3], vad_filter=True, condition_on_previous_text=False)\n"
    "out = []\n"
    "for s in segs:\n    out += [{'word': w.word, 'start': w.start, 'end': w.end, 'p': w.probability} for w in (s.words or [])]\n"
    "    print('P %.2f' % s.end, flush=True)\n"
    "print('R ' + json.dumps(out), flush=True)\n")


def _cpp_binary():
    for b in ("whisper-cli", "whisper-cpp", "main"):
        p = shutil.which(b)
        if p and (b != "main" or "whisper" in os.path.realpath(p)):
            return p
    return None


def _cpp_model():
    for d in (os.environ.get("WHISPER_CPP_MODELS", ""), os.path.join(ROOT, "models"), os.path.expanduser("~/.cache/whisper.cpp"),
              "/opt/homebrew/share/whisper-cpp/models", "/usr/local/share/whisper-cpp/models"):
        p = os.path.join(d, MODELS["cpp"]) if d else ""
        if p and os.path.exists(p):
            return p
    return None


def whisper_status():
    import platform
    found = {"mlx": _has("mlx_whisper"), "openai": _has("whisper"), "faster": bool(_faster_python()),
             "cpp": bool(_cpp_binary() and _cpp_model())}
    pref = settings.get("whisper_backend") or "auto"
    backend = pref if pref in BACKENDS and found.get(pref) else next((b for b in BACKENDS if found[b]), None)
    apple = platform.system() == "Darwin" and platform.machine() == "arm64"
    hint = ("pip3 install mlx-whisper   (Mac Apple Silicon, tercepat; model turbo diunduh otomatis saat pertama dipakai)"
            if apple else "pip3 install openai-whisper   (butuh ffmpeg; model 'turbo' diunduh otomatis saat pertama dipakai)")
    return {"available": backend is not None, "backend": backend, "found": found, "model": MODELS.get(backend or "", ""),
            "ffmpeg": bool(shutil.which("ffmpeg")), "install_hint": hint,
            "note": "Whisper mengubah suara menjadi teks bertimestamp; dipakai untuk menyinkronkan SRT dengan WAV narasi."}


def first_run_check():
    """Called when the server starts: report once whether a local Whisper exists (result kept in settings)."""
    st = whisper_status()
    try:
        settings.update({"whisper_checked": st["backend"] or "none"})
    except OSError:
        pass
    return st


# ------------------------------------------------------------------ narration file
def wav_duration(path):
    with wave.open(path) as w:
        return w.getnframes() / float(w.getframerate())


def save_narration(p, data, filename="narasi.wav"):
    """data: bytes of a WAV (or another format ffmpeg can read). Returns the project-relative path."""
    d = store.project_dir(p["id"])
    os.makedirs(d, exist_ok=True)
    out = os.path.join(d, "narasi.wav")
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        with open(out, "wb") as fh:
            fh.write(data)
    else:
        if not shutil.which("ffmpeg"):
            raise ValueError("File bukan WAV dan ffmpeg tidak ada untuk mengubahnya")
        with tempfile.NamedTemporaryFile(suffix=os.path.splitext(filename)[1] or ".bin", delete=False) as fh:
            fh.write(data)
            src = fh.name
        try:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", "44100", out], check=True)
        finally:
            os.unlink(src)
    relay.vary_wav(out)   # strong wave variation on every narration
    rel = os.path.relpath(out, ROOT)
    p["audio"]["narration"] = {"file": rel, "volume": 1.0, "voice": "rekaman/impor: " + filename, "locked": True,
                               "duration": round(wav_duration(out), 3),
                               "note": "satu WAV untuk preview, SRT dan MP4; timestamp dari WAV ini"}
    return rel


# ------------------------------------------------------------------ transcription
def transcribe(path, language=None, backend=None, progress=None):
    """progress(fraction 0..1) is called while the audio is being heard (faster-whisper only; others report 0 then 1)."""
    st = whisper_status()
    backend = backend or st["backend"]
    if not backend:
        raise RuntimeError("Whisper belum terpasang. " + st["install_hint"])
    language = language or settings.get("language") or "id"
    words = []
    if backend == "mlx":
        import mlx_whisper
        r = mlx_whisper.transcribe(path, path_or_hf_repo=MODELS["mlx"], word_timestamps=True, language=language)
        for s in r["segments"]:
            words += [{"word": w["word"], "start": w["start"], "end": w["end"], "p": w.get("probability", 1.0)} for w in s.get("words", [])]
    elif backend == "openai":
        import whisper
        m = whisper.load_model(MODELS["openai"])
        r = m.transcribe(path, word_timestamps=True, language=language)
        for s in r["segments"]:
            words += [{"word": w["word"], "start": w["start"], "end": w["end"], "p": w.get("probability", 1.0)} for w in s.get("words", [])]
    elif backend == "faster":
        total = max(0.1, wav_duration(path)) if path.lower().endswith(".wav") else 0
        pr = subprocess.Popen([_faster_python(), "-c", _FASTER_SCRIPT, MODELS["faster"], path, language],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        err = []
        import threading
        threading.Thread(target=lambda: err.append(pr.stderr.read()), daemon=True).start()
        for line in pr.stdout:
            if line.startswith("P ") and progress and total:
                progress(min(0.99, float(line[2:]) / total))
            elif line.startswith("R "):
                words = json.loads(line[2:])
        pr.wait()
        if pr.returncode:
            raise RuntimeError("faster-whisper gagal: " + (err[0] if err else "").strip()[-300:])
    else:
        with tempfile.TemporaryDirectory() as td:
            base = os.path.join(td, "out")
            subprocess.run([_cpp_binary(), "-m", _cpp_model(), "-f", path, "-l", language, "-ml", "1", "-oj", "-of", base],
                           check=True, capture_output=True)
            d = json.load(open(base + ".json", encoding="utf-8"))
        for s in d.get("transcription", []):
            t = s["offsets"]
            w = s["text"].strip()
            if w:
                words.append({"word": w, "start": t["from"] / 1000.0, "end": t["to"] / 1000.0, "p": 1.0})
    return [w for w in words if w["word"].strip()]


# ------------------------------------------------------------------ alignment
NUM = {"0": "nol", "1": "satu", "2": "dua", "3": "tiga", "4": "empat", "5": "lima", "6": "enam", "7": "tujuh", "8": "delapan", "9": "sembilan"}


def norm(w):
    w = w.lower().replace("’", "'")
    w = re.sub(r"[^\w']+", "", w)
    return w


def script_words(p):
    """[(scene_index, chunk_index, word)] in speaking order; chunks = the scene's subtitle phrases."""
    out = []
    for si, sc in enumerate(p["scenes"]):
        narr = (sc.get("narration") or "").strip()
        if not narr:
            continue
        for ci, ph in enumerate(split_phrases(narr)):
            for w in ph.split():
                out.append((si, ci, w))
    return out


def align(p, words):
    S = script_words(p)
    a = [norm(w) for _, _, w in S]
    b = [norm(w["word"]) for w in words]
    sm = SequenceMatcher(None, a, b, autojunk=False)
    times = [None] * len(S)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            hw = words[blk.b + k]
            times[blk.a + k] = (hw["start"], hw["end"])
    # fuzzy pass inside replaced spans (numbers read out, small spelling differences): spread the heard time span
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "replace" and j2 > j1:
            t0, t1 = words[j1]["start"], words[j2 - 1]["end"]
            n = i2 - i1
            for k in range(n):
                times[i1 + k] = (t0 + (t1 - t0) * k / n, t0 + (t1 - t0) * (k + 1) / n)
    matched = sum(1 for blk in sm.get_matching_blocks() for _ in range(blk.size))
    # interpolate script words that were not heard at all
    known = [i for i, t in enumerate(times) if t]
    if not S:
        raise ValueError("Project ini belum punya naskah (0 scene), jadi tidak ada yang bisa disinkronkan. "
                         "Tempel JSON dari LLM di panel 1 lalu klik 'Import ke project ini', atau buka project yang sudah berisi naskah.")
    if not known:
        raise ValueError("Tidak ada kata naskah yang cocok dengan suara. Bahasa atau naskahnya berbeda?")
    for i, t in enumerate(times):
        if t is None:
            lo = max([k for k in known if k < i], default=None)
            hi = min([k for k in known if k > i], default=None)
            if lo is None:
                times[i] = (max(0.0, times[hi][0] - 0.3 * (hi - i)),) * 2
            elif hi is None:
                times[i] = (times[lo][1] + 0.3 * (i - lo),) * 2
            else:
                f = (i - lo) / (hi - lo)
                x = times[lo][1] + (times[hi][0] - times[lo][1]) * f
                times[i] = (x, x)
    missing = [S[i][2] for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag == "delete" for i in range(i1, i2)]
    extra = [words[j]["word"].strip() for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag == "insert" for j in range(j1, j2)]
    return {"script_words": len(S), "heard_words": len(words), "matched": matched,
            "match_ratio": round(matched / max(1, len(S)), 3), "not_heard": missing[:40], "not_in_script": extra[:40],
            "words": [{"scene": S[i][0], "chunk": S[i][1], "word": S[i][2], "start": round(t[0], 3), "end": round(t[1], 3)}
                      for i, t in enumerate(times)]}


def apply(p, al, lead=LEAD, tail=TAIL):
    """Retime scenes and subtitle chunks from aligned word times (absolute, in the narration WAV)."""
    by = {}
    for w in al["words"]:
        by.setdefault(w["scene"], {}).setdefault(w["chunk"], []).append(w)
    scenes = p["scenes"]
    narrated = sorted(by)
    total = p["audio"]["narration"].get("duration") or (max(w["end"] for w in al["words"]) + tail)
    first = {si: min(w["start"] for ch in by[si].values() for w in ch) for si in narrated}
    last = {si: max(w["end"] for ch in by[si].values() for w in ch) for si in narrated}
    # boundaries: a narrated scene starts `lead` before its first word, but never before the previous speech ended
    start = {}
    for k, si in enumerate(narrated):
        prev_end = last[narrated[k - 1]] if k else 0.0
        start[si] = max(prev_end + 0.05, first[si] - lead) if k else 0.0
    flags = []
    # silent scenes take their length out of the gap before the next narrated scene
    abs_start = [None] * len(scenes)
    for si in narrated:
        abs_start[si] = start[si]
    for i, sc in enumerate(scenes):
        if abs_start[i] is not None:
            continue
        nxt = next((j for j in range(i + 1, len(scenes)) if abs_start[j] is not None), None)
        prv = max([j for j in range(i) if abs_start[j] is not None], default=None)
        want = float(sc.get("duration", 1.5))
        if nxt is None:
            abs_start[i] = (last[narrated[-1]] + tail) if narrated else 0.0
            continue
        silent_run = [j for j in range(i, nxt) if abs_start[j] is None]
        gap_end = abs_start[nxt]
        gap_start = (last[prv] + 0.15) if prv is not None and prv in last else (abs_start[prv] if prv is not None else 0.0)
        need = sum(float(scenes[j].get("duration", 1.5)) for j in silent_run)
        if gap_end - gap_start < need and not sc.get("recipe_of"):  # recipe pre-shots take their time back later
            flags.append("scene %s tanpa narasi butuh %.1f dtk jeda di rekaman, hanya ada %.1f dtk" % (sc["id"], need, max(0, gap_end - gap_start)))
            # shift the next narrated scene's cut later is not possible without moving audio: squeeze
            scale = max(0.0, gap_end - gap_start) / need if need else 0
        else:
            scale = 1.0
        t = gap_end - need * scale
        for j in silent_run:
            abs_start[j] = t
            t += float(scenes[j].get("duration", 1.5)) * scale
        del want
    end_all = max(total, (last[narrated[-1]] + tail) if narrated else total)
    for i, sc in enumerate(scenes):
        s0 = abs_start[i]
        s1 = abs_start[i + 1] if i + 1 < len(scenes) else end_all
        dur = max(0.1, s1 - s0)
        if dur < 1.5 and not sc.get("recipe_of"):
            flags.append("scene %s jadi %.2f dtk (< 1,5)" % (sc["id"], dur))
        sc["duration"] = round(dur, 3)
        chunks = []
        if i in by:
            phrases = split_phrases(sc.get("narration", ""))
            for ci, ws in sorted(by[i].items()):
                c0 = min(w["start"] for w in ws)
                # word times relative to the chunk start (Whisper), so recipes can lock motion to one spoken word
                chunks.append({"text": phrases[ci] if ci < len(phrases) else " ".join(w["word"] for w in ws),
                               "start": round(c0 - s0, 3), "end": round(max(w["end"] for w in ws) - s0, 3),
                               "words": [{"w": w["word"], "at": round(w["start"] - c0, 3), "end": round(w["end"] - c0, 3)} for w in ws]})
        sc.setdefault("subtitles", {})
        sc["subtitles"]["auto"] = False
        sc["subtitles"]["chunks"] = chunks
    models.retime(p)
    p["audio"]["narration"]["sync"] = {"source": "whisper", "match_ratio": al["match_ratio"], "flags": flags,
                                       "not_heard": al["not_heard"][:20], "not_in_script": al["not_in_script"][:20]}
    srt_path = write_srt(p)
    return {"flags": flags, "srt": os.path.relpath(srt_path, ROOT), "duration": p["scenes"][-1]["end_time"] if scenes else 0}


def learn_speed(al):
    """Remember how fast this voice speaks (words/second), so the next research prompt asks for the right word count."""
    ws = al.get("words") or []
    spoken = (max(w["end"] for w in ws) - min(w["start"] for w in ws)) if ws else 0
    if spoken > 10:
        try:
            settings.update({"voice_wps": round(len(ws) / spoken, 2)})
        except OSError:
            pass


def write_srt(p, path=None):
    def ts(t):
        ms = int(round(max(0.0, t) * 1000))
        return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)
    out, n = [], 0
    for s in p["scenes"]:
        for c in s.get("subtitles", {}).get("chunks", []):
            n += 1
            out.append("%d\n%s --> %s\n%s\n" % (n, ts(s["start_time"] + c["start"]), ts(s["start_time"] + c["end"]), c["text"]))
    path = path or os.path.join(store.project_dir(p["id"]), "subtitle.srt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    return path


def sync_check(p):
    """Compare each subtitle chunk with the speech energy in the narration WAV (the same check used for v2)."""
    import numpy as np
    path = os.path.join(ROOT, p["audio"]["narration"]["file"])
    with wave.open(path) as w:
        sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, {2: np.int16, 4: np.int32}.get(sw, np.int16)).astype(np.float32)
    x = x.reshape(-1, ch).mean(1) / float(2 ** (8 * sw - 1))
    hop = int(0.01 * sr)
    n = len(x) // hop
    env = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1))
    thr = max(0.008, float(np.percentile(env, 60)) * 0.5)
    on = env > thr
    chunks = [(s["start_time"] + c["start"], s["start_time"] + c["end"], c["text"]) for s in p["scenes"] for c in s["subtitles"].get("chunks", [])]
    rows, worst = [], 0.0
    for k, (a, b, t) in enumerate(chunks):
        lo = max(a - 0.05, chunks[k - 1][1] + 0.1 if k else 0.0)
        hi = min(b + 0.15, chunks[k + 1][0] if k + 1 < len(chunks) else n * 0.01)
        idx = [i for i in range(int(lo * 100), min(n, int(hi * 100))) if on[i]]
        if not idx:
            rows.append({"text": t, "start": round(a, 2), "end": round(b, 2), "speech": None, "ok": False})
            worst = max(worst, 9.9)
            continue
        s0, s1 = idx[0] * 0.01, (idx[-1] + 1) * 0.01
        e = max(abs(s0 - a), abs(s1 - b))
        worst = max(worst, e)
        rows.append({"text": t, "start": round(a, 2), "end": round(b, 2), "speech": [round(s0, 2), round(s1, 2)], "error": round(e, 3),
                     "ok": e <= 0.25})
    return {"max_error_s": round(worst, 3), "bad": [r for r in rows if not r["ok"]], "rows": rows}
