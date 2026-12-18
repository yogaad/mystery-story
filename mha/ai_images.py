"""AI still images for scenes (vintage collage cards) from the 9ai gateway: GPT Image 2.6 Sunburst (cx/gpt-image-2.6-sunburst)
first, Muse Image (muse-web/muse-image) straight away when that one call fails (no second GPT try: it only made the user
wait). Both fail = ImageError naming both reasons, and the render refuses that scene; there is no silent drawn fallback.

The key comes from mha.relay (keychain `aikeys set imeiji_api_key`) and is sent only to that API. Each image is
written to assets/scenes/collage/:
  raw/<name>.<ext>   the untouched download
  <name>.png         cropped to 1080x1920 (full screen)
  <name>_card.png    the picture part only (models often leave a blank paper strip), for a centred photo card
  manifest.json      provider, model, prompt, time per image (no keys)
Needs internet from the computer running the app.
"""
import base64
import io
import json
import os
import time
import urllib.request

from . import relay
from .library import ASSETS

OUT = os.path.join(ASSETS, "scenes", "collage")
W, H = 1080, 1920
IMG_URL = "https://9ai.imeijistudio.org/v1/images/generations"
IMG_MODEL = "cx/gpt-image-2.6-sunburst"
FALLBACK_MODEL = "muse-web/muse-image"   # "Muse Image" in the 9ai playground; same endpoint and key
STYLE = ("Medium: vintage newspaper halftone print, coarse dot screen and film grain, muted sepia and cold grey tones, moody "
         "documentary atmosphere. Full-bleed picture that fills the whole frame edge to edge: no border, no paper card, no torn "
         "edges, no creases or cracks, no tape or paper strips. No text, no watermark, no injured people, no blood, no bodies")
# (until 2026-12-18 the style asked for "torn paper edges with a few strips of faded red paper": shown full screen those
# edges read as a red patch and crack lines across the picture, the "cross" the user saw on the first scene)


class ImageError(Exception):
    pass


def _post_sse(body):
    """PNG bytes from one gateway call. The gateway answers either with server-sent events whose last `done` event carries
    b64_json, or with plain JSON {"data": [{"b64_json": ...}]} (Output Format "JSON (Base64)")."""
    req = urllib.request.Request(IMG_URL, json.dumps(body).encode(), {
        "Content-Type": "application/json", "Authorization": "Bearer " + relay.key("imeiji_api_key"), "Accept": "text/event-stream, application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            raw = r.read().decode("utf-8")
    except Exception as e:
        raise ImageError("gateway gambar (%s): %s" % (body.get("model"), e)) from None
    return _b64_image(raw)


def _b64_image(raw):
    if raw.lstrip().startswith("{"):
        try:
            item = (json.loads(raw).get("data") or [{}])[0]
        except (ValueError, AttributeError, IndexError):
            item = {}
        if item.get("b64_json"):
            return base64.b64decode(item["b64_json"])
    for line in reversed(raw.splitlines()):
        if line.startswith("data:") and "b64_json" in line:
            try:
                return base64.b64decode(json.loads(line[5:])["data"][0]["b64_json"])
            except (ValueError, KeyError, IndexError, TypeError):
                break
    raise ImageError("gateway gambar tidak mengirim gambar: %s" % raw[-200:])


def ref_data_uri(name):
    """Earlier picture `name` as a small JPEG data URI (the reference the next picture is drawn from), or None."""
    from PIL import Image
    d = os.path.join(OUT, "raw")
    raw = [f for f in os.listdir(d) if f.rsplit(".", 1)[0] == name] if os.path.isdir(d) else []
    if not raw:
        return None
    im = Image.open(os.path.join(d, raw[0])).convert("RGB")
    im.thumbnail((768, 768))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _check(data):
    """The bytes must open as a picture: a broken answer counts as a failed call, so it falls back like one."""
    from PIL import Image
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.verify()
    except Exception as e:
        raise ImageError("gambar rusak dari gateway: %s" % e) from None
    return data


def _try(body):
    try:
        return _check(_post_sse(body)), None
    except ImageError as e:
        return None, str(e)
    except Exception as e:   # key lookup, decoding ... anything: still try the other provider
        return None, "%s: %s" % (type(e).__name__, e)


LAST = {}   # why the last fetch() fell back (for the manifest and the run log)


def fetch(prompt, ref=None):
    """GPT Image 2.6 Sunburst once (auto size/quality/background, high detail, prompt_extend, and the earlier picture as
    `image` so this one relates to it); if that call fails in any way, Muse Image once, straight away. Returns
    (png bytes, "sunburst" | "muse"); raises ImageError with both reasons when both fail."""
    new = {"model": IMG_MODEL, "prompt": prompt, "n": 1, "size": "auto", "quality": "auto", "background": "auto", "image_detail": "high",
           "output_format": "png", "watermark": True, "prompt_extend": True}
    if ref:
        new["image"] = ref
    LAST.clear()
    data, gpt_err = _try(new)
    if data:
        return data, "sunburst"
    LAST["fallback_reason"] = gpt_err
    data, muse_err = _try({"model": FALLBACK_MODEL, "prompt": prompt, "n": 1, "size": "auto"})
    if data:
        return data, "muse"
    raise ImageError("GPT Image gagal (%s); Muse Image juga gagal (%s)" % (gpt_err, muse_err))


def fit(data):
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert("RGB")
    s = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((x, y, x + W, y + H))


def card(data, pad=12):
    """Crop away the blank paper strip a model may leave at the bottom; width 1080."""
    import numpy as np
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert("RGB")
    a = np.asarray(im.convert("L"), np.float32)
    h, w = a.shape
    m = a[:, w // 4: 3 * w // 4].mean(1)
    sd = a[:, w // 4: 3 * w // 4].std(1)
    paper = np.median(m[-max(1, h // 20):])
    cut = h
    for y in range(h // 2, h - 20):
        if (np.abs(m[y:y + 20] - paper) < 14).all() and (sd[y:y + 20] < 16).all():
            cut = y
            break
    im = im.crop((0, 0, w, min(h, cut + pad)))
    return im.resize((1080, round(im.height * 1080 / im.width)), Image.LANCZOS)


def full(data, inset=0.055):
    """Full-bleed 9:16 frame (for the thumbnail): blank paper strip and torn paper edges cropped away, then cover-fit."""
    from PIL import Image
    c = card(data)
    dx, dy = int(c.width * inset), int(c.height * inset * 0.6)
    c = c.crop((dx, dy, c.width - dx, c.height - int(dy * 0.7)))
    s = max(W / c.width, H / c.height)
    c = c.resize((round(c.width * s), round(c.height * s)), Image.LANCZOS)
    x, y = (c.width - W) // 2, (c.height - H) // 2
    return c.crop((x, y, x + W, y + H))


def cover(im):
    """Cover-fit a picture into the 1080x1920 frame (crop the overflow, never letterbox)."""
    from PIL import Image
    im = im.convert("RGB")
    s = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((x, y, x + W, y + H))


def ensure_full(name):
    """assets/scenes/collage/<name>_full.png (the full-bleed 9:16 frame), built when missing: from raw/ (AI pictures)
    or, for a footage photo that only has its card, by cover-fitting the card. Raises FileNotFoundError when there is
    nothing to build it from: a scene must never fall back to a placeholder without anyone noticing."""
    out = os.path.join(OUT, name + "_full.png")
    if not os.path.exists(out):
        raw = [f for f in os.listdir(os.path.join(OUT, "raw")) if f.rsplit(".", 1)[0] == name] if os.path.isdir(os.path.join(OUT, "raw")) else []
        card_path = os.path.join(OUT, name + "_card.png")
        if raw:
            with open(os.path.join(OUT, "raw", raw[0]), "rb") as fh:
                full(fh.read()).save(out, optimize=True)
        elif os.path.exists(card_path):
            from PIL import Image
            cover(Image.open(card_path)).save(out, optimize=True)
        else:
            raise FileNotFoundError("gambar '%s' belum ada (raw/ dan _card.png kosong)" % name)
    fit_frame(out)
    return "scenes/collage/%s_full.png" % name


def fit_frame(path):
    """A _full.png that is not exactly 1080x1920 (an older or outside picture) is cover-fitted in place: a width-1.0
    layer of a shorter picture left the drawn kit showing in bands above and below it."""
    from PIL import Image
    with Image.open(path) as im:
        if im.size == (W, H):
            return False
        fixed = cover(im)
    fixed.save(path, optimize=True)
    return True


def save(name, data, model, prompt, fallback_reason=None):
    os.makedirs(os.path.join(OUT, "raw"), exist_ok=True)
    ext = "png" if data[:4] == b"\x89PNG" else "jpg"
    with open(os.path.join(OUT, "raw", "%s.%s" % (name, ext)), "wb") as fh:
        fh.write(data)
    fit(data).save(os.path.join(OUT, name + ".png"), optimize=True)
    card(data).save(os.path.join(OUT, name + "_card.png"), optimize=True)
    full(data).save(os.path.join(OUT, name + "_full.png"), optimize=True)
    mp = os.path.join(OUT, "manifest.json")
    try:
        man = json.load(open(mp, encoding="utf-8"))
    except (OSError, ValueError):
        man = {}
    man[name] = {"provider": model, "prompt": prompt, "created": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if fallback_reason:
        man[name]["fallback_reason"] = fallback_reason[:300]
    with open(mp, "w", encoding="utf-8") as fh:
        json.dump(man, fh, indent=1, ensure_ascii=False)
    return {"name": name, "provider": model, "asset": "scenes/collage/%s.png" % name, "card": "scenes/collage/%s_card.png" % name}


def generate(name, subject, provider=None, seed=1872, style=True, ref=None):   # provider/seed kept for the callers; one gateway only
    """`ref` = name of an earlier picture to draw this one from (continuity between scenes)."""
    prompt = subject.rstrip(" .") + (". " + STYLE if style else "")
    data, mode = fetch(prompt, ref_data_uri(ref) if ref else None)
    model = IMG_MODEL if mode == "sunburst" else FALLBACK_MODEL
    r = save(name, data, "%s (%s%s)" % (model, mode, ", ref " + ref if ref and mode == "sunburst" else ""), prompt,
             LAST.get("fallback_reason") if mode == "muse" else None)
    r["mode"] = mode
    if mode == "muse":
        r["fallback_reason"] = LAST.get("fallback_reason")
    print("gambar %s: %s%s" % (name, "GPT Image" if mode == "sunburst" else "Muse Image",
                               " (GPT gagal: %s)" % (LAST.get("fallback_reason") or "")[:160] if mode == "muse" else ""), flush=True)
    return r


def recrop_all():
    """Rebuild <name>.png and <name>_card.png from raw/ (e.g. after copying raw files from another computer)."""
    done = []
    for f in sorted(os.listdir(os.path.join(OUT, "raw"))):
        name = f.rsplit(".", 1)[0]
        with open(os.path.join(OUT, "raw", f), "rb") as fh:
            data = fh.read()
        fit(data).save(os.path.join(OUT, name + ".png"), optimize=True)
        card(data).save(os.path.join(OUT, name + "_card.png"), optimize=True)
        full(data).save(os.path.join(OUT, name + "_full.png"), optimize=True)
        done.append(name)
    return done
