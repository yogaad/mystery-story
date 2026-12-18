"""One picture per scene, automatically: our own footage first, an AI image (9ai gateway) only when no footage fits.

  prepare(project, generate=True) -> report
      for every scene without a picture yet:
        1. footage whose tags match the scene's footage_tags (set by the LLM's answer)  -> full screen, label "Foto arsip"
        2. otherwise an AI image made from the scene's image_prompt                      -> full screen, no label
      generate=False only does step 1 (no network); scenes that still need an AI image get image.source = "pending".
  Every scene that has an image_prompt (or footage_tags) and no hand-built recipe gets its picture (since 2026-12-18: the
  old limit of 4 left the other scenes on a flat drawn kit). The project setting "ai_images_max" only limits the optional
  pictures on recipe shots that leave a picture window. A picture fills the whole 9:16 frame for the whole scene; the
  tilted photo card is used only where the scene asks for it (picture_style "card").
  A generation that fails is tried once more; if it still fails the scene is marked image.source "failed" with the error,
  the report lists it, the validator flags it (IMG01) and mha.render refuses to render until it is made.
Footage is never generated and never picked by hand in Produksi: it is included only through the prompt's footage_tags.
"""
import re

from . import ai_images, footage, recipes, scene_ops
from .compile import compile_scene

MOVES = ["zoom_in", "pan_right", "zoom_out", "pan_up"]
MAX_PICTURES = 4   # optional pictures on recipe shots; scenes whose picture IS the shot are never limited
SHOW = 3.5   # seconds a picture stays on screen
BEAT_RANK = {"hook": 0, "evidence": 1, "climax": 2, "contradiction": 3, "escalation": 4, "context": 5, "theory": 6, "myth": 7}


def _window(sc):
    w = recipes.picture_window(sc)
    if w:
        return w
    return None, None   # the picture is the shot: full screen from the first frame to the last


def needs_picture(project):
    """Indexes of scenes whose picture is the shot: an image_prompt or footage_tags and no hand-built recipe."""
    return [i for i, s in enumerate(project["scenes"]) if not s.get("recipe_of") and not (s.get("recipe") or {}).get("id")
            and (s.get("stage") or {}).get("kind", "image") == "image"
            and ((s.get("image_prompt") or "").strip() or s.get("footage_tags"))]


def missing_pictures(project):
    """[(scene index, reason)] for scenes that need a picture and have none yet (pending / failed / no file)."""
    import os
    out = []
    for i in needs_picture(project):
        img = project["scenes"][i].get("image") or {}
        if img.get("source") not in ("ai", "footage") or not img.get("name"):
            out.append((i, img.get("error") or "gambar belum dibuat (%s)" % (img.get("source") or "kosong")))
        elif not any(os.path.exists(os.path.join(ai_images.OUT, img["name"] + suf)) for suf in ("_full.png", "_card.png")):
            out.append((i, "file gambar %s hilang" % img["name"]))
    return out


def _generate(project, sc, i, provider):
    """One picture: GPT Image once, Muse Image straight away when it fails (inside ai_images.fetch). No second round:
    retrying only made the user wait; when both fail the scene is marked failed and the render refuses it."""
    return ai_images.generate(image_name(project, sc["id"]), _prompt(project, sc), provider, ref=_prev_ref(project, i))


def _ai_image(r):
    """scene["image"] for a made picture, with the provider that made it (and why GPT was skipped, if it was)."""
    img = {"source": "ai", "name": r["name"], "provider": r["provider"]}
    if r.get("mode"):
        img["by"] = r["mode"]
    if r.get("fallback_reason"):
        img["fallback_reason"] = r["fallback_reason"][:300]
    return img


def pick_scenes(project, limit, taken=()):
    """Which scenes get a picture: strongest beats first, never two neighbours, never a recipe shot."""
    sc = project["scenes"]
    cand = [i for i, s in enumerate(sc) if i not in taken and not s.get("recipe_of")
            and (s.get("stage") or {}).get("kind", "image") == "image"   # a drawn stage (sky, mountain, road ...) needs no picture
            and (not (s.get("recipe") or {}).get("id") or recipes.picture_window(s))
            and ((s.get("image_prompt") or "").strip() or s.get("footage_tags"))]
    # scenes the LLM flagged (people acting, a specific object) first, then matching footage, then strong beats
    cand.sort(key=lambda i: (0 if sc[i].get("picture") else 1, 0 if sc[i].get("footage_tags") else 1, BEAT_RANK.get(sc[i].get("beat"), 9), i))
    out = []
    near = list(taken)
    for i in cand:
        if len(out) >= limit:
            break
        if not sc[i].get("picture") and any(abs(i - j) <= 1 for j in out + near):
            continue
        out.append(i)
    for i in cand:  # not enough far-apart scenes: allow neighbours
        if len(out) >= limit:
            break
        if i not in out:
            out.append(i)
    return set(out)


def image_name(project, suffix):
    """Unique file name per project + scene: the project part is shortened, the scene part never is
    (cutting the whole name made every scene of a long-named project write the same file)."""
    import hashlib
    pid = re.sub(r"[^\w-]", "", project["id"])
    base = pid if len(pid) <= 28 else pid[:21] + "-" + hashlib.sha1(pid.encode()).hexdigest()[:6]
    return base + "_" + re.sub(r"[^\w-]", "", suffix)


YEAR_RE = re.compile(r"\b(1[5-9]\d\d|20[0-2]\d)s?\b")
SHIP = {"steam": "the ship is a coal-fired steamship of that era: steel hull, funnel with smoke, no sails",
        "sail": "the ship is a wooden sailing ship of that era: masts, rigging and canvas sails, no funnel, no engine smoke"}
FRAME = {"scene": "Vertical 9:16 frame. One clear focal point in the upper two thirds; keep the bottom fifth simple and dark "
                  "(captions go there). Depth in three planes: dark foreground edge, the subject, hazy background",
         "thumb": "Vertical 9:16 thumbnail. One bold silhouette that reads at a glance, strong light-dark contrast; keep the top "
                  "third plain and dark (the title goes there); the subject sits in the middle"}
NEG = "No readable text, letters, numbers, logos or watermark"


MEDIUM_RE = re.compile(r"(?i)\b(?:2d\s+)?layered(?:\s+documentary)?\s+illustration\b|\bcinematic documentary\b|\bmuted palette\b")


def _clean(text):
    """The LLM's prompt with repeated phrases said once and the project's generic style words taken out: the medium
    (ai_images.STYLE) is named once at the end, so '2D layered illustration' here would fight the collage print."""
    out, seen = [], set()
    for part in re.split(r",\s*", text.strip().rstrip(".")):
        part = MEDIUM_RE.sub("", part).strip(" ;")
        k = part.strip().lower()
        if k and k not in seen:
            seen.add(k)
            out.append(part.strip())
    return ", ".join(out)


def _year(project, text):
    """The year this picture shows: one the prompt itself names (a later dive, a 1999 search) or the story's earliest."""
    own = [int(y) for y in YEAR_RE.findall(text)]
    if own:
        return min(own)
    story = " ".join([project.get("title") or "", project.get("topic") or "", project.get("visual_bible") or ""]
                     + [s.get("narration") or "" for s in project.get("scenes") or []])
    ys = [int(y) for y in YEAR_RE.findall(story)]
    return min(ys) if ys else None


def _prompt(project, sc, kind="scene"):
    """The image prompt the model gets, in the order it weighs words: the scene itself, the story's visual bible (same
    ship, people, place and light in every picture), the period (era-correct ship, clothes, lamps; nothing modern),
    the framing (subject clear of the captions, or of the thumbnail title), then what must not appear."""
    from . import vanish
    p = _clean(sc.get("image_prompt") or "")
    if not p:
        return ""
    parts = [p[:1].upper() + p[1:]]
    b = re.sub(r"[;,]\s*(?=[;,.]|$)", "", MEDIUM_RE.sub("", (project.get("visual_bible") or "")).strip()).strip(" ;,.")
    if b:
        parts.append("Keep identical in every picture of this story: " + b)
    yr = _year(project, p)
    low = (p + " " + b).lower()
    if yr and yr < 1990:
        era = "Period-accurate for %d: clothing, uniforms, lamps, tools and vessels of that time; nothing modern" % yr
        kind_ = vanish.story_facts(project).get("kind") if any(w in low for w in ("ship", "steamer", "vessel", "brig", "schooner", "liner")) else None
        if kind_ and not ("steam" in low and kind_ == "sail") and not ("sail" in low and kind_ == "steam"):
            era += "; " + SHIP[kind_]
        parts.append(era)
    parts.append(FRAME.get(kind, FRAME["scene"]))
    parts.append(NEG)
    return ". ".join(parts) + "."


def _prev_ref(project, i):
    """Name of the nearest earlier scene's AI picture, so this picture can be drawn from it."""
    return next((s["image"]["name"] for s in reversed(project["scenes"][:i]) if (s.get("image") or {}).get("source") == "ai" and s["image"].get("name")), None)


def _has_card(sc):
    img = sc.get("image") or {}
    return img.get("source") in ("footage", "ai") and any(l["id"] == "ai_" + img.get("name", "") for l in sc["layers"])


def upgrade_card(sc, move="zoom_in"):
    """A picture an older run put on as a tilted photo card becomes the full-screen picture (unless the scene asks for
    the card). Returns True when it changed."""
    n = (sc.get("image") or {}).get("name", "")
    lay = next((l for l in sc["layers"] if l["id"] == "ai_" + n), None)
    if not lay or sc.get("picture_style") == "card" or not str(lay.get("asset") or "").endswith("_card.png"):
        return False
    t_in, t_out = _window(sc)
    label = "Foto arsip" if sc["image"].get("source") == "footage" else None   # no "Ilustrasi AI" label (user, Dec 18)
    scene_ops.add_ai_card(sc, n, t_in=t_in, t_out=t_out, move=move, label=label)
    compile_scene(sc)
    return True


def prepare(project, generate=True, provider=None, progress=None):
    rep = {"footage": 0, "generated": 0, "pending": 0, "kit": 0, "failed": [], "scenes": [], "by": {"sunburst": 0, "muse": 0}}
    used = {(sc.get("image") or {}).get("footage_id") for sc in project["scenes"]}
    limit = int(project.get("settings", {}).get("ai_images_max", MAX_PICTURES))
    limit = max(limit, len(needs_picture(project)))   # a scene whose picture IS the shot is never left on a drawn kit
    limit -= sum(1 for sc in project["scenes"] if (sc.get("recipe") or {}).get("id") == "ai_scene")   # those are pictures too
    need = set(needs_picture(project))
    have = [i for i, sc in enumerate(project["scenes"]) if _has_card(sc)]
    if len(have) > max(limit, len(need)):  # older runs put a picture on every scene: keep the strongest beats, give the rest their kit back
        have.sort(key=lambda i: (0 if i in need else 1, BEAT_RANK.get(project["scenes"][i].get("beat"), 9), i))
        for i in have[max(limit, len(need)):]:
            sc = project["scenes"][i]
            n = sc["image"].get("name", "")
            sc["layers"] = [l for l in sc["layers"] if l["id"] not in scene_ops.picture_layer_ids(n)]
            sc["image"] = {"source": "kit"}
            compile_scene(sc)
        have = have[:max(limit, len(need))]
    base = set(have) | need   # every scene whose picture is the shot, then optional recipe windows
    chosen = base | pick_scenes(project, max(0, limit - len(base)), sorted(base))
    for i, sc in enumerate(project["scenes"]):
        row = {"scene": sc["id"], "source": None}
        rep["scenes"].append(row)
        if (sc.get("recipe") or {}).get("id") == "ai_scene":   # the shot IS the picture, animated: make it, then build the shot
            if not recipes._ai_full(sc):
                prompt = (sc.get("image_prompt") or "").strip()
                if not prompt or not generate:
                    row["source"] = "pending" if prompt else "none"
                    continue
                try:
                    r = _generate(project, sc, i, provider)
                except Exception as e:
                    sc["image"] = {"source": "failed", "error": str(e)}
                    rep["failed"].append({"scene": sc["id"], "error": str(e)})
                    row["source"] = "failed"
                    continue
                sc["image"] = _ai_image(r)
                rep["generated"] += 1
                row["by"] = r.get("mode")
                if r.get("mode") in rep["by"]:
                    rep["by"][r["mode"]] += 1
            recipes.apply_scene(sc)
            recipes.finish_validity(sc)
            row["source"] = "ai_scene"
            continue
        if sc.get("recipe_of") or ((sc.get("recipe") or {}).get("id") and not (recipes.picture_window(sc) and i in chosen)):
            row["source"] = "recipe"   # the hand-built shot is the picture; no card over it
            continue
        if _has_card(sc):
            row["source"] = sc["image"]["source"]
            upgrade_card(sc, MOVES[i % len(MOVES)])
            continue
        if i not in chosen:
            sc["image"] = {"source": "kit"}   # its own animated scene is enough
            row["source"] = "kit"
            rep["kit"] += 1
            continue
        move = MOVES[i % len(MOVES)]
        it = footage.resolve_scene(sc, used, move)
        if it:
            used.add(it["id"])
            rep["footage"] += 1
            row["source"] = "footage"
            compile_scene(sc)
            continue
        prompt = (sc.get("image_prompt") or "").strip()
        if not prompt:
            row["source"] = "none"
            continue
        if not generate:
            sc["image"] = {"source": "pending"}
            rep["pending"] += 1
            row["source"] = "pending"
            continue
        if progress:
            progress(min(len(chosen) - 1, rep["footage"] + rep["generated"] + len(rep["failed"])), len(chosen))
        try:
            r = _generate(project, sc, i, provider)
        except Exception as e:  # network / key problems: report, keep going with the other scenes (render refuses until made)
            sc["image"] = {"source": "failed", "error": str(e)}
            rep["failed"].append({"scene": sc["id"], "error": str(e)})
            row["source"] = "failed"
            continue
        t_in, t_out = _window(sc)
        scene_ops.add_ai_card(sc, r["name"], t_in=t_in, t_out=t_out, move=move)
        sc["image"] = _ai_image(r)
        compile_scene(sc)
        rep["generated"] += 1
        row["source"] = "ai"
        row["by"] = r.get("mode")
        if r.get("mode") in rep["by"]:
            rep["by"][r["mode"]] += 1
    return rep
