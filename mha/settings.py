"""Local app settings (whisper and language).

Stored on this computer only, in <repo>/.mha/settings.json (file mode 600, ignored by git and never served over
HTTP). API keys for TTS and the LLM are not stored here: see mha/relay.py.
"""
import json
import os

from .library import ROOT

DIR = os.path.join(ROOT, ".mha")
PATH = os.path.join(DIR, "settings.json")
KEYS = {}
DEFAULTS = {"whisper_backend": "auto", "whisper_model": "turbo", "language": "id",
            "voice_wps": 1.9}  # words per second of the user's TTS voice, learned from each Whisper sync


def _read():
    try:
        with open(PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def get(name, default=None):
    if name in KEYS and os.environ.get(KEYS[name]):
        return os.environ[KEYS[name]]
    return _read().get(name, DEFAULTS.get(name, default))


def mask(v):
    if not v:
        return ""
    return v[:4] + "…" + v[-4:] if len(v) > 10 else "…" * 3


def public():
    """What the UI may see: options in full, keys masked, plus where each key comes from."""
    d = dict(DEFAULTS)
    raw = _read()
    d.update({k: v for k, v in raw.items() if k not in KEYS})
    for k, env in KEYS.items():
        src = "env" if os.environ.get(env) else ("file" if raw.get(k) else "")
        d[k] = {"set": bool(src), "source": src, "masked": mask(get(k))}
    return d


def update(changes):
    raw = _read()
    for k, v in (changes or {}).items():
        if k in KEYS:
            v = (v or "").strip()
            if v:
                raw[k] = v
            elif v == "" and changes.get(k + "_clear"):
                raw.pop(k, None)
        elif k in DEFAULTS:
            raw[k] = v
    os.makedirs(DIR, exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(raw, fh, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, PATH)
    return public()
