"""Footage library: our own photos, sorted by category and tags, kept in assets/footage/.

  add(data, filename, title, category, tags)  -> item     (also builds the photo card used by scenes)
  find(tags)                                  -> item or None   best match by tag overlap (needs >= 1 shared tag)
  tag_digest()                                -> {tag: count}   the tags an outside LLM may ask for (see llm_io)
  resolve_scene(scene, pid_hint)              -> "footage" | "none"   attach a matching photo to a scene, no network

Each item: {id, title, category, tags[], file, created}. The scene card is assets/scenes/collage/ft_<id>_card.png so the
existing photo-card layer (scene_ops.add_ai_card) shows it unchanged.
Footage is never generated here: it only enters a video when the LLM's scene asks for it by tag (footage_tags).
"""
import json
import os
import re
import time

from . import ai_images, scene_ops
from .library import ASSETS

DIR = os.path.join(ASSETS, "footage")
INDEX = os.path.join(DIR, "index.json")
CATEGORIES = ["tokoh", "tempat", "kapal & kendaraan", "dokumen & arsip", "benda", "peta", "suasana", "lainnya"]


def norm_tag(t):
    return re.sub(r"\s+", " ", str(t).strip().lower().replace("#", ""))


def norm_tags(tags):
    if isinstance(tags, str):
        tags = re.split(r"[,\n]", tags)
    out = []
    for t in tags or []:
        t = norm_tag(t)
        if t and t not in out:
            out.append(t)
    return out


def _load():
    try:
        with open(INDEX, encoding="utf-8") as fh:
            return json.load(fh).get("items", [])
    except (OSError, ValueError):
        return []


def _save(items):
    os.makedirs(DIR, exist_ok=True)
    with open(INDEX, "w", encoding="utf-8") as fh:
        json.dump({"items": items}, fh, indent=1, ensure_ascii=False)


def list_items():
    return _load()


def card_name(item):
    return "ft_" + item["id"]


def add(data, filename, title="", category="lainnya", tags=()):
    if data[:4] not in (b"\x89PNG", b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1", b"\xff\xd8\xff\xdb", b"\xff\xd8\xff\xee") and data[8:12] != b"WEBP":
        raise ValueError("file bukan gambar (PNG/JPG/WEBP)")
    items = _load()
    n = 1 + max([int(i["id"][2:]) for i in items if re.fullmatch(r"fp\d+", i["id"])] or [0])
    iid = "fp%04d" % n
    ext = "png" if data[:4] == b"\x89PNG" else ("webp" if data[8:12] == b"WEBP" else "jpg")
    os.makedirs(DIR, exist_ok=True)
    rel = "footage/%s.%s" % (iid, ext)
    with open(os.path.join(ASSETS, rel), "wb") as fh:
        fh.write(data)
    item = {"id": iid, "title": (title or os.path.splitext(os.path.basename(filename))[0])[:80],
            "category": category if category in CATEGORIES else "lainnya", "tags": norm_tags(tags), "file": rel,
            "created": time.strftime("%Y-%m-%dT%H:%M:%S")}
    _build_card(item, data)
    _save(items + [item])
    return item


def _build_card(item, data):
    """Photo card (width 1080, no paper-strip trimming: real photos have none) next to the AI collages."""
    import io
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert("RGB")
    im = im.resize((1080, max(1, round(im.height * 1080 / im.width))), Image.LANCZOS)
    os.makedirs(ai_images.OUT, exist_ok=True)
    im.save(os.path.join(ai_images.OUT, card_name(item) + "_card.png"), optimize=True)


def update(iid, title=None, category=None, tags=None):
    items = _load()
    it = next((i for i in items if i["id"] == iid), None)
    if not it:
        raise KeyError(iid)
    if title is not None:
        it["title"] = title[:80]
    if category is not None and category in CATEGORIES:
        it["category"] = category
    if tags is not None:
        it["tags"] = norm_tags(tags)
    _save(items)
    return it


def delete(iid):
    items = _load()
    it = next((i for i in items if i["id"] == iid), None)
    if not it:
        raise KeyError(iid)
    for f in (os.path.join(ASSETS, it["file"]), os.path.join(ai_images.OUT, card_name(it) + "_card.png")):
        try:
            os.remove(f)
        except OSError:
            pass
    _save([i for i in items if i["id"] != iid])


def tag_digest():
    d = {}
    for it in _load():
        for t in it["tags"]:
            d[t] = d.get(t, 0) + 1
    return dict(sorted(d.items()))


def find(tags, used=()):
    """Item sharing the most tags with `tags` (ties: not yet `used`, then oldest). None when nothing shares a tag."""
    want = set(norm_tags(tags))
    best, score = None, (0, 0)
    for it in _load():
        s = (len(want & set(it["tags"])), 0 if it["id"] in used else 1)
        if s[0] and s > score:
            best, score = it, s
    return best


def resolve_scene(scene, used=(), move="zoom_in"):
    """Footage first: if a photo matches the scene's footage_tags, put it on the scene as a photo card.
    Returns the item, or None (the scene then waits for an AI image made from its image_prompt)."""
    it = find(scene.get("footage_tags") or [], used)
    if not it or not os.path.isfile(os.path.join(ai_images.OUT, card_name(it) + "_card.png")):
        return None
    from . import recipes
    d = float(scene.get("duration", 4.0))
    t_in, t_out = recipes.picture_window(scene) or (None, None)   # no window: the photo is the shot, full screen
    scene_ops.add_ai_card(scene, card_name(it), t_in=t_in, t_out=t_out, move=move, label="Foto arsip")
    scene["image"] = {"source": "footage", "footage_id": it["id"], "name": card_name(it)}
    return it
