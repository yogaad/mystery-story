"""Project validator -> validation_report.json.

Checks (each issue: code, severity error|warning|info, scene_id, message, hint):
  DUR  duration (total vs target, per scene vs narration length)
  WC   word count 130-150
  VIS  scene without visual / without focal point
  VAL  validity: theory shown as fact, unmarked myth, fact object not in sources,
       interpretation/myth showing clear humans, ending that answers without evidence
  PR   prompt contradicting narration or style
  TR   too many / too long transitions
  AUD  audio covering narration (volumes, SFX count, SFX on top of speech)
  MQ01-MQ12 motion quality checklist, ST01-ST10 staging rules (measured on the
       evaluated layer motion, so it checks what the viewer will actually see)
"""
import math
import os
import re

from . import library
from .engine.evaluate import eval_camera, eval_layer
from .models import word_count
from .storyboard import CUT_FAMILY, ZOOM_PRESETS, has_word
from .scriptgen import MARKERS

CERTAIN_WORDS = ["terbukti", "pasti", "sudah jelas", "tidak diragukan", "faktanya", "kebenarannya", "akhirnya diketahui", "terpecahkan",
                 "jawabannya adalah", "sebenarnya"]
ANSWER_WORDS = ["terpecahkan", "jawabannya", "terbukti", "akhirnya diketahui", "misteri selesai", "kebenarannya"]
IMAGE_ROLES = ("background", "midground", "subject", "character", "evidence", "foreground", "atmosphere", "light")


class Report:
    def __init__(self):
        self.issues = []

    def add(self, code, severity, message, scene=None, hint=""):
        self.issues.append({"code": code, "severity": severity, "scene_id": scene["id"] if scene else None,
                            "scene_index": scene.get("order") if scene else None, "message": message, "hint": hint})


def _has_any(text, words):
    t = (text or "").lower()
    return [w for w in words if has_word(t, w)]


# ------------------------------------------------------------------ motion measurement
def layer_activity(layer, duration, step=0.1):
    """Mean on-screen speed of a layer's own motion (relative units per second; rotation in deg/90)."""
    if layer.get("type") == "text":
        return 0.0
    n = max(2, int(duration / step))
    prev, total = None, 0.0
    for i in range(n + 1):
        st = eval_layer(layer, duration * i / n)
        v = (st["x"] + st["offset_x"], st["y"] + st["offset_y"], st["scale"], st["rotation"] / 90.0)
        if prev:
            total += math.sqrt(sum((a - b) ** 2 for a, b in zip(v, prev)))
        prev = v
    return total / max(duration, 1e-6)


def camera_stats(camera, duration):
    z0, z1 = eval_camera(camera, 0)["zoom"], eval_camera(camera, duration)["zoom"]
    peak = 0.0
    n = max(2, int(duration / 0.1))
    for i in range(n):
        a, b = eval_camera(camera, duration * i / n)["zoom"], eval_camera(camera, duration * (i + 1) / n)["zoom"]
        peak = max(peak, abs(b - a) / (duration / n))
    moves = [k for k in camera.get("keyframes", []) if k.get("property") in ("center", "zoom", "rotation")]
    avg = max([abs(k["to"] - k["from"]) / max(1e-6, k["end"] - k["start"]) for k in camera.get("keyframes", [])
               if k.get("property") == "zoom" and k["end"] > k["start"]] or [0.0])
    return {"zoom_delta": z1 - z0, "zoom_peak_speed": peak, "zoom_avg_speed": avg, "moves": moves}


_SIZES = {}


def layer_center_y(layer, W=1080, H=1920):
    """Visual centre (relative y) of an image layer, from its anchor and the asset's aspect ratio."""
    pos = layer.get("position", [0.5, 0.5])
    anchor = layer.get("anchor", [0.5, 0.5])
    asset = layer.get("asset")
    if not asset:
        return pos[1]
    if asset not in _SIZES:
        try:
            from PIL import Image
            with Image.open(os.path.join(library.ASSETS, asset)) as im:
                _SIZES[asset] = im.size
        except Exception:
            _SIZES[asset] = None
    sz = _SIZES[asset]
    if not sz:
        return pos[1]
    h_rel = layer.get("width", 1.0) * layer.get("scale", 1.0) * W * sz[1] / sz[0] / H
    return pos[1] - (anchor[1] - 0.5) * h_rel


def _secondary_delays(scene):
    out = []
    for l in scene["layers"]:
        for m in l.get("motions", []):
            if m.get("start"):
                out.append(float(m["start"]))
            for c in m.get("channels", []) or []:
                if c.get("lag"):
                    out.append(float(c["lag"]))
        for k in l.get("keyframes", []):
            if k.get("property") in ("opacity", "reveal", "position", "scale") and k.get("start"):
                out.append(float(k["start"]))
    return out


# ------------------------------------------------------------------ checks
def check_duration(p, r):
    s = p["settings"]
    target, tol, wps = float(s.get("target_duration", 60)), float(s.get("duration_tolerance", 2)), float(s.get("words_per_second", 2.5))
    total = sum(float(sc["duration"]) for sc in p["scenes"])
    synced = ((p.get("audio") or {}).get("narration") or {}).get("sync", {}).get("source") == "whisper"
    if s.get("duration_mode") == "max":
        if total > target + tol:
            r.add("DUR01", "info" if synced else "warning", "Total durasi %.1f dtk, lebih dari maksimal %.0f dtk." % (total, target),
                  hint="Kurangi kata di naskah.")
    elif synced:
        # the recorded voice decides the length; the timeline cannot be shortened without cutting speech
        if abs(total - target) > tol:
            r.add("DUR01", "info", "Durasi %.1f dtk mengikuti rekaman suara (target %.0f dtk)." % (total, target),
                  hint="Untuk video lebih pendek: kurangi kata di naskah atau percepat TTS, lalu rekam ulang.")
    elif abs(total - target) > tol * 2.5:
        r.add("DUR01", "error", "Total durasi %.1f dtk, target %.0f dtk." % (total, target), hint="Ubah durasi scene di timeline.")
    elif abs(total - target) > tol:
        r.add("DUR01", "warning", "Total durasi %.1f dtk, target %.0f ± %.0f dtk." % (total, target, tol))
    for sc in p["scenes"]:
        need = word_count(sc.get("narration", "")) / wps
        if sc["duration"] < 1.5:
            r.add("DUR02", "error", "Scene terlalu pendek (%.1f dtk)." % sc["duration"], sc)
        synced = ((p.get("audio") or {}).get("narration") or {}).get("sync", {}).get("source") == "whisper"
        if need > sc["duration"] + 0.3 and not synced:  # after a Whisper sync the real voice decides the length
            r.add("DUR03", "error", "Narasi butuh %.1f dtk, scene hanya %.1f dtk." % (need, sc["duration"]), sc,
                  "Perpanjang scene atau pendekkan kalimat.")
        if sc["validity"] == "question" and sc["duration"] < library.validity_styles()["question"].get("min_duration", 4.0):
            r.add("DUR04", "warning", "Scene pertanyaan sebaiknya ditahan >= 4 dtk.", sc)
    return total


def check_words(p, r):
    s = p["settings"]
    wc = sum(word_count(sc.get("narration", "")) for sc in p["scenes"])
    lo, hi = s.get("word_min", 130), s.get("word_max", 150)
    synced = ((p.get("audio") or {}).get("narration") or {}).get("sync", {}).get("source") == "whisper"
    if (wc < lo or wc > hi) and synced:  # the voice is recorded: words can only change with a new recording
        r.add("WC01", "info", "Narasi %d kata (target %d–%d), sudah terekam." % (wc, lo, hi))
    elif wc < lo or wc > hi:
        r.add("WC01", "error" if (wc < lo - 20 or wc > hi + 20) else "warning", "Narasi %d kata, target %d–%d." % (wc, lo, hi))
    return wc


def check_visuals(p, r):
    for sc in p["scenes"]:
        imgs = [l for l in sc["layers"] if l.get("type") != "text" and l.get("role") in IMAGE_ROLES and l.get("visible", True)]
        if not imgs:
            r.add("VIS01", "error", "Scene tanpa visual.", sc, "Pakai kit scene atau tambahkan objek.")
        elif not sc["background"].get("kit") and not any(l["role"] == "background" for l in imgs):
            r.add("VIS02", "warning", "Scene tanpa background.", sc)
        if sc.get("narration", "").strip() == "" and sc["validity"] != "question":
            r.add("VIS03", "info", "Scene tanpa narasi (visual saja).", sc)


def check_validity(p, r, notes_text):
    styles = library.validity_styles()
    objs = library.object_library()
    scenes = p["scenes"]
    for sc in scenes:
        v, text = sc["validity"], sc.get("narration", "")
        labels = [l for l in sc["layers"] if l["id"] == "validity_label" or (l.get("type") == "text" and l.get("role") == "overlay")]
        if v == "theory":
            if text.strip() and not _has_any(text, MARKERS["theory"]):
                r.add("VAL01", "error", "Teori ditulis seperti fakta (tidak ada kata dugaan/mungkin/teori).", sc,
                      "Tambahkan 'diduga', 'salah satu teori', atau 'mungkin'.")
            hard = _has_any(text, CERTAIN_WORDS)
            if hard:
                r.add("VAL01", "error", "Teori memakai kata pasti: %s." % ", ".join(hard), sc)
            if not labels:
                r.add("VAL01", "warning", "Scene teori tanpa label TEORI.", sc)
        if v == "myth":
            if not _has_any(text, MARKERS["myth"]) and "fiksi" not in text.lower():
                r.add("VAL02", "error", "Mitos tidak ditandai di narasi.", sc, "Tambahkan 'menurut cerita', 'legenda', atau 'fiksi'.")
            if not labels:
                r.add("VAL02", "error", "Scene mitos tanpa label MITOS / FIKSI di layar.", sc)
        if v == "fact":
            spec = _has_any(text, MARKERS["theory"] + MARKERS["myth"])
            if spec:
                r.add("VAL01", "warning", "Scene ditandai fakta tetapi memakai kata dugaan/mitos: %s." % ", ".join(spec), sc,
                      "Ubah validitas scene atau kalimatnya.")
            if not sc.get("source_ids"):
                r.add("VAL03", "warning", "Fakta tanpa sumber.", sc, "Isi sumber di tab Narasi.")
            for l in sc["layers"]:
                oid = l.get("library_id") or l.get("object_id")
                if l["role"] in ("evidence", "subject") and oid in objs and not l.get("from_kit"):
                    tags = objs[oid].get("tags", [])
                    if not any(has_word(notes_text, t) for t in tags):
                        r.add("VAL03", "warning", "Objek bukti '%s' tidak disebut di sumber/catatan riset." % objs[oid]["label"], sc,
                              "Hapus objek atau tambahkan catatan riset yang menyebutnya.")
        if v in ("interpretation", "myth", "theory"):
            for l in sc["layers"]:
                if l["role"] == "character" and l.get("visibility") != "silhouette":
                    r.add("VAL05", "error", "Karakter tampil jelas di scene %s (harus siluet)." % v, sc)
        if sc["validity"] != "fact" and styles.get(v, {}).get("camera_forbidden") and \
                sc["camera"].get("preset") in styles[v]["camera_forbidden"]:
            r.add("VAL06", "warning", "Kamera %s tidak cocok untuk %s." % (sc["camera"]["preset"], v), sc)
    if scenes:
        last = scenes[-1]
        if _has_any(last.get("narration", ""), ANSWER_WORDS) and not last.get("source_ids"):
            r.add("VAL07", "error", "Ending memberi jawaban tanpa bukti.", last, "Akhiri dengan pertanyaan atau sebut sumbernya.")
        elif last["validity"] not in ("question", "interpretation"):
            r.add("VAL07", "info", "Ending tidak terbuka (bukan pertanyaan).", last)


def check_prompts(p, r):
    styles = library.validity_styles()
    style = p["settings"].get("style", {})
    forbidden = [w.lower() for w in style.get("forbidden", [])]
    for sc in p["scenes"]:
        if (sc.get("recipe") or {}).get("id") or sc.get("recipe_of"):
            continue  # hand-built shot: no image is generated from the prompt
        pr = (sc.get("image_prompt", "") + " " + sc.get("animation_prompt", "")).lower()
        if not pr.strip():
            r.add("PR01", "warning", "Prompt gambar/animasi kosong.", sc)
            continue
        bad = [w for w in forbidden if w in pr and ("no " + w) not in pr and ("avoid " + w) not in pr and ("without " + w) not in pr]
        if bad:
            r.add("PR02", "error", "Prompt tidak sesuai gaya: %s." % ", ".join(bad), sc)
        vs = styles.get(sc["validity"], {})
        miss = [w for w in vs.get("required_prompt_words", []) if not has_word(pr, w)]
        if miss:
            r.add("PR03", "warning", "Prompt %s kurang kata: %s." % (sc["validity"], ", ".join(miss)), sc)
        bad_v = [w for w in vs.get("forbidden_prompt_words", []) if has_word(pr, w) and not has_word(pr, "not " + w) and not has_word(pr, "never " + w)]
        if bad_v:
            r.add("PR03", "error", "Prompt %s bertentangan: %s." % (sc["validity"], ", ".join(bad_v)), sc)
        nar = sc.get("narration", "").lower()
        if ("night" in pr or "moon" in pr) and any(has_word(nar, w) for w in ("siang", "pagi", "matahari")):
            r.add("PR04", "warning", "Prompt malam, narasi siang.", sc)
        if style.get("no_faces") and re.search(r"\b(face close-up|portrait|wajah)\b", pr) and "no face" not in pr:
            r.add("PR05", "warning", "Prompt menyebut wajah padahal gaya tanpa wajah.", sc)


def check_transitions(p, r):
    tr = library.transitions()
    changes = p["scenes"][1:]
    if not changes:
        return
    # since Dec 18 every scene change should be soft (user: "scene by scene harus ada sfx dan transisi"); the renderer
    # adds one where it is missing (autofix.ensure_flow), these only tell the editor
    prev = None
    for s in changes:
        t = s["transition_in"]["type"]
        if t in tr and (tr[t].get("engine") or {}).get("render") in (None, "cut"):
            r.add("TR01", "warning", "Pergantian scene tanpa transisi (%s): terasa lompat." % t, s, "Pakai transisi lembut (fog_wipe, dissolve, ...).")
        elif t == prev:
            r.add("TR02", "warning", "Transisi %s sama dengan pergantian sebelumnya." % t, s)
        prev = t
    for s in changes:
        d = float(s["transition_in"].get("duration") or 0)
        if d > 0.3 * s["duration"]:
            r.add("TR03", "warning", "Transisi %.1f dtk terlalu panjang untuk scene %.1f dtk." % (d, s["duration"]), s)
        if s["transition_in"]["type"] not in tr:
            r.add("TR04", "error", "Transisi tidak dikenal: %s." % s["transition_in"]["type"], s)


def check_pictures(p, r):
    """A scene that needs a picture and has none (generation pending or failed, or the file is gone) must not be
    rendered with a placeholder: that was the grey box / drawn kit in the published Patriot video (Dec 18)."""
    from . import scene_images
    for i, why in scene_images.missing_pictures(p):
        src = (p["scenes"][i].get("image") or {}).get("source")
        if src in ("failed", "ai", "footage"):   # tried and failed, or its file is gone
            r.add("IMG01", "error", "Gambar scene gagal/hilang: %s." % why, p["scenes"][i], "Generate ulang gambar scene ini.")
        else:   # not made yet (Produksi makes it); the renderer refuses to render without it
            r.add("IMG02", "info", "Gambar scene belum dibuat.", p["scenes"][i])


def check_audio(p, r):
    snd = library.sound_library()
    sounds, rules = snd["sounds"], snd.get("rules", {})
    mmax, amax, smax = rules.get("music_max_ratio", 0.35), rules.get("ambience_max_ratio", 0.25), rules.get("max_primary_sfx_per_scene", 3)
    climax_drop = False
    for sc in p["scenes"]:
        m = sc.get("music") or {}
        if m.get("track_id") and float(m.get("volume", 0.3)) > mmax:
            r.add("AUD01", "error", "Musik %.2f menutupi narasi (maks %.2f)." % (m["volume"], mmax), sc)
        for a in sc.get("ambience", []):
            if float(a.get("volume", 0)) > amax:
                r.add("AUD02", "warning", "Ambience %s %.2f (maks %.2f)." % (a["sound_id"], a["volume"], amax), sc)
            if a["sound_id"] not in sounds:
                r.add("AUD05", "error", "Suara tidak dikenal: %s." % a["sound_id"], sc)
        sfx = sc.get("sound_effects", [])
        prim = [x for x in sfx if x.get("role", "primary") == "primary"]
        if len(prim) > smax:
            r.add("AUD03", "warning", "%d SFX utama (maks %d)." % (len(prim), smax), sc)
        chunks = (sc.get("subtitles") or {}).get("chunks", [])
        for x in sfx:
            if x["sound_id"] not in sounds:
                r.add("AUD05", "error", "Suara tidak dikenal: %s." % x["sound_id"], sc)
                continue
            if float(x.get("volume", 0.5)) > 0.6 and any(c["start"] <= x["start"] <= c["end"] for c in chunks):
                r.add("AUD04", "warning", "SFX %s keras (%.2f) tepat di atas narasi." % (x["sound_id"], x["volume"]), sc,
                      "Geser SFX ke jeda antar frasa atau turunkan volume.")
        if not sfx:
            r.add("AUD07", "warning", "Scene tanpa SFX.", sc, "Tiap scene minimal satu SFX (renderer menambah otomatis).")
        if m.get("silence_drop"):
            climax_drop = True
    if any(sc["beat"] == "climax" for sc in p["scenes"]) and not climax_drop:
        r.add("AUD06", "info", "Tidak ada silence drop sebelum fakta kunci (klimaks).")


def check_motion(p, r):
    scenes = p["scenes"]
    # a hand-made camera (keyframes, no preset) is named by camera.style, e.g. "manual_route_map"
    cams = [sc["camera"].get("preset") or sc["camera"].get("style") for sc in scenes]
    cpre = library.camera_presets()
    zone = library.staging_rules()["rules"][6]["zone"]
    for i, sc in enumerate(scenes):
        d = float(sc["duration"])
        acts = {l["id"]: layer_activity(l, d) for l in sc["layers"] if l.get("type") != "text"}
        moving = [k for k, a in acts.items() if a > 0.0005]
        speeds = sorted({round(acts[k], 4) for k in moving})
        if len(moving) < 3 or len(speeds) < 2:
            r.add("MQ01", "warning", "Hanya %d layer bergerak; terasa seperti gambar statis digeser." % len(moving), sc,
                  "Tambahkan atmosfer atau secondary motion.")
        if i and cams[i] == cams[i - 1]:
            r.add("MQ02", "warning", "Preset kamera sama dengan scene sebelumnya (%s)." % cams[i], sc)
        roles = {l["role"] for l in sc["layers"]}
        if "background" not in roles or not ({"midground", "atmosphere"} & roles) or not ({"foreground", "atmosphere"} & roles):
            r.add("MQ07", "warning", "Kedalaman kurang: butuh background + midground/atmosfer + foreground.", sc)
        cs = camera_stats(sc["camera"], d)
        for k in cs["moves"]:
            if k.get("easing") == "linear":
                r.add("MQ08", "warning", "Kamera memakai easing linear.", sc)
                break
        if not sc["staging"].get("focal_point"):
            r.add("MQ09", "warning", "Focal point belum diisi.", sc)
            r.add("ST01", "warning", "Tidak ada focal point utama.", sc)
        if cams[i] != "sudden_zoom" and cs["zoom_avg_speed"] > 0.04 + 1e-6:
            r.add("MQ10", "warning", "Zoom terlalu cepat (%.3f/dtk, maks 0.04)." % cs["zoom_avg_speed"], sc)
        for l in sc["layers"]:
            if l["role"] == "character" and l.get("visible", True) and acts.get(l["id"], 0) < 0.0005:
                r.add("MQ06", "warning", "Karakter '%s' diam seperti cutout." % l.get("name", l["id"]), sc, "Tambahkan silhouette_hold.")
            if len([k for k in l.get("keyframes", []) if k["property"] == "position" and not k.get("auto")]) and \
                    not sc["staging"].get("primary_motion"):
                r.add("MQ05", "info", "Objek '%s' berpindah tanpa alasan tertulis (staging.primary_motion)." % l["id"], sc)
        delays = _secondary_delays(sc)
        if moving and not any(0.1 <= x <= 0.4 for x in delays):
            r.add("ST04", "info", "Tidak ada gerakan sekunder yang terlambat 0.1–0.4 dtk.", sc)
            r.add("MQ11", "info", "Semua elemen mulai bersamaan.", sc)
        subj = [acts[l["id"]] for l in sc["layers"] if l["role"] in ("subject", "character", "evidence") and l["id"] in acts]
        fg = [acts[l["id"]] for l in sc["layers"] if l["role"] == "foreground" and l["id"] in acts]
        if fg and subj and max(fg) > max(subj) * 1.5 + 0.002:
            r.add("ST06", "warning", "Foreground bergerak lebih banyak dari subjek.", sc)
        atm_back = [acts[l["id"]] for l in sc["layers"] if l["role"] == "atmosphere" and l.get("depth", 0.5) < 0.5 and l["id"] in acts]
        if atm_back and subj and min(atm_back) > max(subj) * 3 + 0.01:
            r.add("ST05", "info", "Atmosfer belakang bergerak lebih cepat dari subjek.", sc)
        focal = next((l for l in sc["layers"] if l["id"] == sc["staging"].get("focal_point")), None)
        if focal and focal.get("type") != "text" and focal["role"] in ("subject", "evidence", "character") and focal.get("width", 1) < 0.6:
            y = layer_center_y(focal)
            if zone[0] <= y <= zone[1]:
                r.add("ST08", "warning", "Focal point berada di area subtitle.", sc, "Naikkan objek di atas y 0.72.")
        for l in sc["layers"]:
            if l["role"] in ("subject", "evidence") and not l.get("from_kit") and l.get("type") != "text" and zone[0] + 0.02 <= layer_center_y(l) <= zone[1]:
                r.add("ST07", "info", "Objek '%s' berada di zona subtitle." % l["id"], sc)
        cam_spec = cpre.get(cams[i], {}).get("engine", {})
        if cams[i] in ZOOM_PRESETS and not cam_spec.get("toward_focus") and cams[i] not in ("slow_pull_out", "extreme_pull_out", "cinematic_pull"):
            r.add("ST02", "info", "Kamera tidak diarahkan ke focal point.", sc)
        own_moves = [k for k in sc["camera"].get("keyframes", []) if not k.get("auto") and k.get("property") in ("center", "zoom")]
        if own_moves and sc["camera"].get("preset") not in (None, "", "locked_off"):
            r.add("ST10", "info", "Preset kamera ditambah keyframe manual: pastikan tetap satu gerakan.", sc)
    if scenes and len(set(cams)) < 0.5 * len(scenes):
        r.add("MQ03", "warning", "Variasi kamera rendah (%d preset untuk %d scene)." % (len(set(cams)), len(scenes)))
    streak = 0
    for sc, c in zip(scenes, cams):
        streak = streak + 1 if c in ZOOM_PRESETS else 0
        if streak > 2:
            r.add("ST09", "warning", "Lebih dari 2 scene zoom berturut-turut.", sc)
    hot = [sc for sc in scenes if sc.get("intensity", 5) >= 8]
    if scenes and len(hot) / len(scenes) > 0.3 + 1e-9 and len(scenes) > 3:
        r.add("MQ12", "info", "%d dari %d scene di intensitas 8–9; kurva emosi datar." % (len(hot), len(scenes)))


_FONT = {}


def _text_box(l, backed):
    """Rough on-screen box (relative x0, y0, x1, y1) of a text layer: Montserrat width + tracking, pill height when backed."""
    from PIL import ImageFont
    size = l["size"]
    px = max(8, int(round(size * 1080)))
    if px not in _FONT:
        _FONT[px] = ImageFont.truetype(os.path.join(library.ASSETS, "fonts", "Montserrat-VF.ttf"), px)
    w = (_FONT[px].getlength(l.get("text", "")) + (l.get("tracking") or 0.0) * px * len(l.get("text", ""))) / 1080 + (size * 1.1 if backed else 0.0)
    h = size * (1.75 if backed else 1.2) * 1080 / 1920
    x, y = l["position"]
    x0 = {"left": x, "right": x - w}.get(l.get("align", "center"), x - w / 2)
    return x0, y - h / 2, x0 + w, y + h / 2


def _text_window(l, dur):
    """(start, end) seconds a text layer is visible: from its first fade-in to its first fade-out (else the scene end)."""
    ks = [k for k in l.get("keyframes", []) if k["property"] == "opacity"]
    if l.get("opacity", 1.0) <= 0 and not ks:
        return None
    ins = [k["end"] for k in ks if k["from"] == 0 and k["to"] > 0.5]
    t0 = min(ins) if ins else 0.0
    outs = [k["start"] for k in ks if k["from"] > 0.5 and k["to"] < 0.5 and k["start"] >= t0 - 1e-6]
    return t0, (min(outs) if outs else dur)


def check_text_overlap(p, r):
    """Two on-screen texts (title, labels, place names) must not sit on top of each other while both are visible."""
    for sc in p["scenes"]:
        d = float(sc["duration"])
        ls = [l for l in sc["layers"] if l.get("type") == "text" and l.get("visible", True) and l.get("text")]
        backed = {l["id"] for l in ls if any(b["id"] == "bg_" + l["id"] for b in sc["layers"])}
        items = [(l, _text_box(l, l["id"] in backed), _text_window(l, d)) for l in ls]
        for i, (a, ba, wa) in enumerate(items):
            for b, bb, wb in items[i + 1:]:
                if not wa or not wb or min(wa[1], wb[1]) - max(wa[0], wb[0]) < 0.3:
                    continue
                if a["text"] == b["text"] and a["position"] == b["position"]:   # the same label repeated on each AI card
                    continue
                ox, oy = min(ba[2], bb[2]) - max(ba[0], bb[0]), min(ba[3], bb[3]) - max(ba[1], bb[1])
                if ox <= 0 or oy <= 0:
                    continue
                small = min((ba[2] - ba[0]) * (ba[3] - ba[1]), (bb[2] - bb[0]) * (bb[3] - bb[1]))
                if ox * oy > 0.1 * small:
                    r.add("TXT01", "warning", "Teks '%s' bertumpuk dengan '%s'." % (a["text"][:28], b["text"][:28]), sc,
                          "Geser salah satu teks (y) atau ubah waktu munculnya.")


def check_extras(p, r):
    """Figuran (cast "extra"): no dialogue, never the focal point, smaller than the lead in the same shot,
    and its actions must not start before it enters."""
    rules = library.figuran().get("rules", {})
    ratio = rules.get("max_scale_ratio", 0.85)
    for sc in p["scenes"]:
        rigs = [l for l in sc["layers"] if l.get("type") == "rig"]
        extras = [l for l in rigs if l.get("cast") == "extra"]
        leads = [l for l in rigs if l.get("cast") != "extra"]
        for l in extras:
            nm = l.get("name", l["id"])
            if sc["staging"].get("focal_point") == l["id"]:
                r.add("EXT01", "warning", "Figuran '%s' dijadikan focal point." % nm, sc, "Arahkan focal point ke karakter utama atau bukti.")
            if l.get("dialogue") or l.get("speech"):
                r.add("EXT02", "error", "Figuran '%s' punya dialog." % nm, sc, "Figuran tanpa dialog.")
            if leads and l.get("scale", 1.0) > ratio * max(x.get("scale", 1.0) for x in leads) + 1e-6:
                r.add("EXT03", "warning", "Figuran '%s' sebesar karakter utama (skala %.2f)." % (nm, l.get("scale", 1.0)), sc,
                      "Kecilkan (maks %.0f%% skala karakter utama) atau letakkan lebih jauh." % (ratio * 100))
            enter = l.get("enter_time") or 0.0
            for a in l.get("actions", []):
                if a["start"] < enter - 1e-6:
                    r.add("EXT04", "warning", "Aksi %s figuran '%s' mulai sebelum figuran masuk (%.2f dtk)." % (a["action"], nm, enter), sc)


def validate(project):
    r = Report()
    p = project
    notes_text = " ".join([n.get("text", "") for n in p.get("research_notes", [])] +
                          [s.get("title", "") + " " + s.get("notes", "") for s in p.get("sources", [])] +
                          # a fact line that cites a source is itself a sourced claim
                          [sc.get("narration", "") for sc in p.get("scenes", []) if sc.get("validity") == "fact" and sc.get("source_ids")]).lower()
    if not p.get("scenes"):
        r.add("VIS00", "error", "Project belum punya scene.")
        return finish(p, r, 0, 0)
    total = check_duration(p, r)
    wc = check_words(p, r)
    check_visuals(p, r)
    check_validity(p, r, notes_text)
    check_prompts(p, r)
    check_transitions(p, r)
    check_audio(p, r)
    check_pictures(p, r)
    check_motion(p, r)
    from .motion_v2 import route_error
    from .geomap import land_conflict
    for sc in p['scenes']:
        if land_conflict(sc):
            r.add('MAP02','error',f"{sc['id']}: jalur kapal memotong daratan")
        gap = route_error(sc)
        if gap > 4:
            r.add('MAP01','error',f"{sc['id']}: pusat ikon meleset {gap:.2f} px (>4 px)")
    check_text_overlap(p, r)
    check_extras(p, r)
    return finish(p, r, total, wc)


def finish(p, r, total, wc):
    order = {"error": 0, "warning": 1, "info": 2}
    r.issues.sort(key=lambda i: (order[i["severity"]], i["scene_index"] if i["scene_index"] is not None else -1, i["code"]))
    counts = {k: sum(1 for i in r.issues if i["severity"] == k) for k in order}
    checklist = []
    codes = {i["code"] for i in r.issues if i["severity"] != "info"}
    for item in library.motion_checklist()["items"]:
        checklist.append({"id": item["id"], "text": item["text"], "pass": item["id"] not in codes})
    for rule in library.staging_rules()["rules"]:
        checklist.append({"id": rule["id"], "text": rule["rule"], "pass": rule["id"] not in codes})
    return {
        "project_id": p.get("id"), "title": p.get("title"),
        "summary": {"scenes": len(p.get("scenes", [])), "duration": round(total, 2), "word_count": wc,
                    "errors": counts["error"], "warnings": counts["warning"], "info": counts["info"],
                    "ok": counts["error"] == 0},
        "issues": r.issues, "checklist": checklist,
    }
