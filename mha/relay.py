"""Outside services: TTS (relayrouter), LLM (9ai.imeijistudio.org, Opus 5.5) and the inaudible wave variation.

Keys come from the environment (RELAY_API_KEY / IMEIJI_API_KEY), then the `aikeys get <name>` CLI (keychain on the server),
then the macOS keychain entries made by `aikeys set` (service "aikeys:relay_api_key" / "aikeys:imeiji_api_key").
They are only sent to their own API and never logged.
"""
import json
import os
import random
import shutil
import subprocess
import urllib.request

from . import audio

TTS_URL = "https://api.relayrouter.ai/v1/audio/speech"
TTS_MODEL, VOICE = "eleven_v4_turbo", "mbdh5HInFmsjrJvieKX4"
LLM_URL = "https://9ai.imeijistudio.org/v1/chat/completions"
LLM_MODEL = "cc/claude-opus-5-5"
# output cap; a story JSON hit the old 16000 cap and came back cut mid-JSON (Derbyshire, 19 Dec). Env MHA_LLM_MAX_TOKENS overrides.
LLM_MAX_TOKENS = int(os.environ.get("MHA_LLM_MAX_TOKENS") or 32000)
# thinking is on by default and shares max_tokens with the answer; "low" leaves room for the JSON. Env MHA_LLM_EFFORT: low|medium|high, "off" = do not send.
LLM_EFFORT = os.environ.get("MHA_LLM_EFFORT") or "low"
# "strong" wave variation: pink noise at -48 dBFS + a slow +-0.3 % gain wobble; the digital fingerprint changes, the ear hears nothing
NOISE_DB, DRIFT = -48.0, 0.003


class KeyMissing(RuntimeError):
    pass


class LLMTruncated(RuntimeError):
    """The answer stopped at the max_tokens cap, so any JSON in it is cut off."""


def _aikeys(name):
    """`aikeys get <name>` (the user's key tool, also on Linux), or "" when it is not installed or has no such key."""
    exe = shutil.which("aikeys")
    if not exe:
        return ""
    try:
        r = subprocess.run([exe, "get", name], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ""
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    return lines[-1].strip() if r.returncode == 0 and lines else ""


def key(name):
    v = os.environ.get(name.upper()) or _aikeys(name)
    if not v:
        try:   # macOS keychain; Linux has no `security`
            r = subprocess.run(["security", "find-generic-password", "-a", os.environ.get("USER", ""), "-s", "aikeys:" + name, "-w"],
                               capture_output=True, text=True)
            v = r.stdout.strip()
        except OSError:
            v = ""
    if not v:
        raise KeyMissing("key %s belum ada: isi env %s atau `aikeys set %s`" % (name, name.upper(), name))
    return v


def _post(url, k, body, timeout):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + k})
    return urllib.request.urlopen(req, timeout=timeout)


def tts(text):
    """MP3 bytes of `text` in the fixed voice."""
    with _post(TTS_URL, key("relay_api_key"), {"model": TTS_MODEL, "input": text, "voice": VOICE, "response_format": "mp3"}, 300) as r:
        data = r.read()
    if len(data) < 1000:
        raise RuntimeError("TTS mengembalikan data kosong: %r" % data[:200])
    return data


def llm(prompt, max_tokens=None):
    """Answer text from Opus 5.5. The gateway streams server-sent events, so read both shapes.
    Raises LLMTruncated when the answer hit the max_tokens cap (finish_reason "length"/"max_tokens")."""
    cap = int(max_tokens or LLM_MAX_TOKENS)
    body = {"model": LLM_MODEL, "max_tokens": cap, "stream": True, "messages": [{"role": "user", "content": prompt}]}
    if LLM_EFFORT != "off":
        body["reasoning_effort"] = LLM_EFFORT
    with _post(LLM_URL, key("imeiji_api_key"), body, 900) as r:
        raw = r.read().decode("utf-8")
    if not raw.lstrip().startswith("data:"):
        c = json.loads(raw)["choices"][0]
        _check_finish(c.get("finish_reason"), cap)
        return c["message"]["content"]
    out, finish = [], None
    for line in raw.splitlines():
        if line.startswith("data:") and line[5:].strip() not in ("", "[DONE]"):
            for c in json.loads(line[5:]).get("choices") or []:
                out.append((c.get("delta") or {}).get("content") or "")
                finish = c.get("finish_reason") or finish
    if not finish:
        raise RuntimeError("jawaban LLM terputus sebelum selesai; coba lagi")
    _check_finish(finish, cap)
    return "".join(out)


def _check_finish(finish, cap):
    if finish in ("length", "max_tokens"):
        raise LLMTruncated("jawaban LLM terpotong di batas max_tokens=%d, JSON tidak lengkap; naikkan MHA_LLM_MAX_TOKENS "
                           "atau perkecil output" % cap)


def vary_wav(path, seed=None):
    """Rewrite a WAV in place (mono 16-bit 44.1 kHz) with the strong, inaudible variation."""
    seed = random.randrange(2 ** 31) if seed is None else seed
    amp = 10 ** (NOISE_DB / 20.0)
    ph = random.Random(seed).uniform(0, 6.28)
    tmp = path + ".var.wav"
    subprocess.run([audio._ffmpeg(), "-y", "-v", "error", "-i", path, "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=%g:seed=%d" % (amp, seed),
                    "-filter_complex", "[0:a]volume='1+%g*sin(2*PI*t/7+%g)':eval=frame[v];[v][1:a]amix=inputs=2:duration=first:normalize=0" % (DRIFT, ph),
                    "-ac", "1", "-ar", str(audio.SR), "-c:a", "pcm_s16le", tmp], check=True)
    os.replace(tmp, path)
