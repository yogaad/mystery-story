"""Picture/animation mix of the daily storyboard (user, 19 Dec 2026): about 60 % of the scenes carry an AI picture, about 40 % are
animation (map/route, ship at sea from the kamus, vanish, documents, counts). City of Glasgow came out nearly all
pictures: 6 picture scenes plus optional pictures laid over the maps, so the maps hardly showed.

  kind_of(scene)       "P" (picture) or "A" (animation), for an LLM answer scene (recipe / recipe_params) or a built scene
  target(n)            picture scenes wanted for n scenes: round(0.6 n)
  issues(kinds)        what breaks the rule (count, runs); [] = ok
  repair(data, ...)    turn excess picture scenes into ship_beat animation (kamus) so the count and the runs fit

Rules
  * pictures: target(n) - 1 .. target(n) (never more than 60 %; one fewer is allowed so a short story is not held for it)
  * a run of the same kind is at most MAX_RUN = 2 scenes. 60/40 means 1.5 pictures per animation on average, so runs of 2
    pictures are needed; a run of 3 pictures is the "gallery" City of Glasgow had. Two animations in a row are allowed
    (route_map then place_map is a natural pair), three are not.
  * an animation scene never gets an optional picture over its animation (the daily sets ai_images_max 0).
"""
import re

PICTURE_SHARE = 0.6
MAX_RUN = 2
SEARCH_RE = re.compile(r"\b(cari|mencari|pencarian|dicari|ditemukan|terdampar|tak pernah|tidak pernah|kosong|puing|sisa)\b")
DANGER_RE = re.compile(r"\b(badai|kabut|es|gunung es|ombak|gelombang|topan|angin|gelap|malam|sinyal|radio|pesan terakhir)\b")
CONVERT_RANK = {"context": 0, "escalation": 1, "evidence": 2, "theory": 3, "myth": 4, "contradiction": 5, "climax": 6, "hook": 9}


def target(n):
    return int(round(PICTURE_SHARE * n))


def kind_of(s):
    """Scene of an LLM answer (recipe = id string) or of a project (recipe = {id, params}, image = {source})."""
    r = s.get("recipe")
    rid = r.get("id") if isinstance(r, dict) else r
    if rid == "ai_scene":
        return "P"
    if isinstance(r, dict) or "image" in s:   # built project scene: what is actually on screen
        if (s.get("image") or {}).get("source") in ("ai", "footage"):
            return "P"
        return "A" if rid else "P"   # a plain scene with no picture is still a picture slot (blank = V1/V2 catch it)
    return "A" if rid else "P"


def kinds(scenes):
    return [kind_of(s) for s in scenes]


def runs(ks):
    """[(kind, start index, length)]"""
    out = []
    for i, k in enumerate(ks):
        if out and out[-1][0] == k:
            out[-1] = (k, out[-1][1], out[-1][2] + 1)
        else:
            out.append((k, i, 1))
    return out


def issues(ks):
    n = len(ks)
    if not n:
        return []
    out = []
    p, t = ks.count("P"), target(n)
    if p > t:
        out.append("storyboard: %d dari %d scene bergambar AI (maks %d = 60%%), sisanya harus animasi" % (p, n, t))
    elif p < t - 1:
        out.append("storyboard: hanya %d dari %d scene bergambar AI (minimal %d, target %d = 60%%)" % (p, n, t - 1, t))
    for k, i, ln in runs(ks):
        if ln > MAX_RUN:
            out.append("storyboard: scene %d-%d %s berturut-turut (%d, maks %d)"
                       % (i + 1, i + ln, "bergambar" if k == "P" else "animasi", ln, MAX_RUN))
    return out


def ratio_line(ks):
    n = len(ks) or 1
    return "%d gambar / %d animasi (%.0f%% / %.0f%%): %s" % (ks.count("P"), ks.count("A"), 100.0 * ks.count("P") / n,
                                                             100.0 * ks.count("A") / n, " ".join(ks))


def _beat_for(s, i, n, text):
    low = " %s " % text.lower()
    if i >= n / 2.0 and SEARCH_RE.search(low):
        return "aftermath"
    if DANGER_RE.search(low) or i >= n / 2.0:
        return "danger"
    return "seen"


def repair(data, lines_of, fixed=(0, -1)):
    """Turn picture scenes into ship_beat (a kamus beat as animation) while there are more pictures than the target, or a
    run of 3+ pictures, as long as the count stays in range. Scenes in `fixed` (opening, ending: the plan sets their recipe)
    and scenes the LLM flagged picture=true (people acting) are turned last / never. Returns [(scene no, beat)]."""
    scenes = sorted(data.get("scenes") or [], key=lambda s: s.get("scene") or 0)
    n = len(scenes)
    keep = {(f % n) for f in fixed} if n else set()
    done = []
    while True:
        ks = kinds(scenes)
        t, p = target(n), ks.count("P")
        long_runs = [(i, ln) for k, i, ln in runs(ks) if k == "P" and ln > MAX_RUN]
        if p <= t and not long_runs:
            break
        if p <= t - 1:   # converting more would go under the minimum: the LLM has to fix the run itself
            break
        cand = [i for i, k in enumerate(ks) if k == "P" and i not in keep and (scenes[i].get("recipe") or None) is None]
        if not cand:
            break

        def makes_animation_run(i):
            ks2 = ks[:i] + ["A"] + ks[i + 1:]
            return any(k == "A" and ln > MAX_RUN for k, _, ln in runs(ks2))

        def score(i):
            third = any(i - a == MAX_RUN for a, ln in long_runs)                 # the 3rd picture of a run breaks it best
            in_run = any(a <= i < a + ln for a, ln in long_runs)
            return (1 if makes_animation_run(i) else 0, 0 if third else 1 if in_run else 2, 1 if scenes[i].get("picture") else 0,
                    CONVERT_RANK.get(scenes[i].get("beat") or (lines_of(scenes[i].get("scene"))[:1] or [{}])[0].get("beat"), 5), i)
        i = min(cand, key=score)
        s = scenes[i]
        text = " ".join(l.get("text", "") for l in lines_of(s.get("scene")))
        beat = _beat_for(s, i, n, text)
        s["recipe"], s["recipe_params"] = "ship_beat", {"beat": beat}
        s.pop("picture", None)
        s["storyboard"] = "diubah jadi animasi kamus (%s): porsi 60/40" % beat
        done.append((s.get("scene"), beat))
    return done
