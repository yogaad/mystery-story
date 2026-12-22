"""One command a day: pick a ship case -> LLM script -> validation gate -> produce -> render -> QC -> score -> draft.

  python -m mha.daily run [--topic SLUG] [--date YYYY-MM-DD] [--seconds 75] [--renderer auto|hf|python] [--mock] [--no-render]
  python -m mha.daily status            last report + the ledger (what was made, which variants)
  python -m mha.daily topics            queue: which cases are still free
  python -m mha.daily add-topic SLUG "topic text" --kind hilang|ditemukan
  python -m mha.daily mark SLUG --status uploaded|used|skip [--note ...]

Quality lives here, not in the operator (Muse): the plan (hook, opening, ending, thumbnail, vanish variants) is chosen by
code from the ledger so no two videos repeat the same combination; the LLM answer must pass the gate (schema, sourced
facts, skeleton, plan) before anything is produced; the result must pass QC and score >= MIN_SCORE. A failed attempt is
retried ONCE with the reasons fed back to the LLM, then the day is HELD (exit 2). Nothing is ever uploaded: a passing
video lands as a draft in <MHA_DAILY_DIR>/<date>/<slug>/ with report.json + report.md.

Exit codes: 0 draft ready, 1 crash, 2 held (report says why), 3 no free topic, 4 another run is busy.
"""
import argparse
import contextlib
import datetime
import hashlib
import itertools
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import time
import traceback

from . import api_studio, hf_export, library, llm_io, models, picture_mix, recipes, render_gpu, scene_images, store, validator, vanish
from .library import ROOT

REPORT_FORMAT = "MHA_DAILY_REPORT_V1"
DAILY_DIR = os.environ.get("MHA_DAILY_DIR", os.path.join(ROOT, "daily"))
TOPICS_FILE = os.path.join(library.DATA, "daily", "topics.json")
MIN_SCORE = 80
ATTEMPTS = 2                 # first try + one retry, then hold
RECENT = 14                  # videos looked at for repetition
SIG_WINDOW = 30              # an identical plan signature is not allowed within this many videos
MAX_HELD = 2                 # a topic held this many times is skipped until Muse/the user asks for it again
EXIT_OK, EXIT_CRASH, EXIT_HELD, EXIT_EMPTY, EXIT_BUSY = 0, 1, 2, 3, 4
VOICE_WPS = 1.9              # words per second of the TTS voice (settings.voice_wps)
# Pictures per video follow mha.storyboard (60 % picture scenes, 40 % animation, no 3 of a kind in a row); the old
# MAX_PICTURES = 8 plus optional pictures over the maps made City of Glasgow nearly all pictures (19 Dec 2026).

# ------------------------------------------------------------------ plan options (the rotation)
HOOKS = {
    "pertanyaan": "Kalimat PERTAMA naskah berupa pertanyaan langsung ke penonton, diakhiri tanda tanya.",
    "angka": "Kalimat PERTAMA memuat satu angka mengejutkan dari sumber (jumlah orang, tahun, hari, jarak), ditulis dengan angka.",
    "kontras": "Kalimat PERTAMA berupa dua kalimat sangat pendek yang berlawanan, mis. 'Kapalnya utuh. Orangnya hilang.'",
    "momen_terakhir": "Kalimat PERTAMA membuka tepat di momen terakhir kapal terlihat atau pesan terakhirnya; scene 2 mundur ke awal.",
    "orang": "Kalimat PERTAMA memperkenalkan satu orang nyata di kapal itu (nama atau perannya) dan apa yang dipertaruhkan.",
}
HOOK_CHECK = {"pertanyaan": lambda t: "?" in t, "angka": lambda t: bool(re.search(r"\d", t)),
              "kontras": lambda t: len([s for s in re.split(r"[.!?]+", t) if s.strip()]) >= 2}
OPENINGS = {   # only shots HyperFrames draws (title_fog has no HyperFrames shot: it would open on an empty screen)
    "ai_scene": "Scene 1 WAJIB recipe ai_scene (gambar AI kapal dianimasikan layar penuh) dengan recipe_params title + subtitle + fx (calm|storm).",
    "place_map": "Scene 1 WAJIB recipe place_map sebagai hook: params place (name, lat, lon) tempat peristiwa, title, subtitle, event.",
}
ENDINGS = {   # id -> (instruction, kinds it fits); only shots HyperFrames draws
    "vanish_json": ("Scene TERAKHIR (validity question) WAJIB recipe vanish_json: kapal hilang dari kamus 4 tahap. Isi recipe_params "
                    "text (teks penutup 2-4 kata), cue (kata di narasi scene itu saat teks muncul), cue_danger, kind (steam|sail). "
                    "Varian animasi dipilih aplikasi, jangan isi spec.", ("hilang",)),
    "lost_map": ("Scene TERAKHIR (validity question) WAJIB recipe lost_map: peta rute yang sama, teks penutup, cue, people = jumlah orang "
                 "yang hilang menurut sumber (0 bila tidak jelas), people_label.", ("hilang",)),
    "crowd_count": ("Scene TERAKHIR (validity question) WAJIB recipe crowd_count: count = jumlah orang di kapal menurut sumber, label, cue, "
                    "note bila sumber berbeda.", ("hilang", "ditemukan")),
    "ai_scene": ("Scene TERAKHIR (validity question) WAJIB recipe ai_scene: gambar AI kapal kosong/terapung tanpa orang, recipe_params "
                 "label (teks penutup 2-4 kata) + cue, tanpa title.", ("ditemukan",)),
}
THUMBS = {
    "angka_tanya": "thumbnail.cta: satu baris memuat angka (tahun atau jumlah orang) dan baris terakhir pertanyaan pendek berakhiran '?'.",
    "kontras": "thumbnail.cta: dua frasa berlawanan, frasa pertama diakhiri titik, frasa kedua pertanyaan, mis. 'KAPAL UTUH. | AWAK HILANG?'.",
    "nama_tahun": "thumbnail.cta: nama kapal + tahun di baris pertama, pertanyaan pendek di baris terakhir.",
}
THUMB_CHECK = {"angka_tanya": lambda t: bool(re.search(r"\d", t)) and t.strip().endswith("?"),
               "kontras": lambda t: bool(re.search(r"\.\s*\|", t)) and t.strip().endswith("?"),
               "nama_tahun": lambda t: bool(re.search(r"\b1[5-9]\d\d|20\d\d\b", t))}
DIM_WEIGHT = {"ending": 3.0, "hook": 3.0, "opening": 2.0, "thumb": 1.0}
VANISH_WEIGHT = {"vanish": 3.0, "danger": 2.0, "aftermath": 2.0, "seen": 1.0}

# ------------------------------------------------------------------ skeleton (from tools/batch_kapal.py, HyperFrames-drawable only)
ALLOWED_RECIPES = {None, "ai_scene", "route_map", "place_map", "theory_map", "myth_newspaper", "crowd_count", "lost_map", "vanish_json",
                   "ship_beat"}
# Only the recipes HyperFrames draws (hf_export.scene_spec). title_fog, silhouettes_to_empty, hold_lantern, cargo_hold, log_page,
# deck_discovery, myth_map and war_theory exist in the Python engine only: in HyperFrames they come out as an empty dark screen.
ALLOWED_BEATS = {"call", "label", "title"}
FORBID_STAGES = {"sky", "mountain", "road", "night"}
SKELETON = {
    "hilang": ("KERANGKA HILANG DI LAUT (urut): (1) pembuka sesuai rencana; (2) recipe route_map dengan params.places (koordinat lat/lon "
               "asal dan tujuan), vehicle ship, reached = tempat yang benar-benar dicapai; (3) pesan/sinyal terakhir bila ada: scene tanpa "
               "recipe dengan beat call kind radio; (4) pencarian/lokasi: recipe place_map; (5) teori lalu mitos (myth_newspaper) bila ada; "
               "(6) penutup sesuai rencana."),
    "ditemukan": ("KERANGKA DITEMUKAN TERAPUNG/DITINGGALKAN (urut): (1) pembuka sesuai rencana: kapal saat ditemukan; (2) recipe route_map "
                  "dengan params.places (lat/lon) dan reached sesuai; (3) bukti di kapal: scene tanpa recipe (picture true), tanpa orang; "
                  "(4) tempat penemuan: recipe place_map (event found atau aground); (5) teori atau myth_newspaper (legenda bertanda mitos); "
                  "(6) penutup sesuai rencana."),
}
ICE_RE = re.compile(r"\b(gunung es|es|bongkah es|hamparan es|menabrak|ditabrak|tabrakan|bertabrakan|iceberg)\b")
HAZARDS = {   # a picture/animation may only show a hazard the story itself names (Waratah review: an iceberg in a storm theory)
    "es": (("iceberg", "ice floe", "pack ice"), ("gunung es", "es", "bongkah es", "hamparan es")),
    "badai": (("storm", "gale", "hurricane", "typhoon", "lightning"), ("badai", "topan", "angin kencang", "ombak besar", "gelombang", "kilat")),
    "api": (("fire", "flames", "burning", "explosion"), ("api", "kebakaran", "terbakar", "meledak", "ledakan")),
    "kapal selam": (("submarine", "u-boat", "torpedo"), ("kapal selam", "torpedo", "u-boat")),
    "bajak laut": (("pirate",), ("bajak laut", "perompak", "pembajak")),
}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def today():
    return datetime.date.today().isoformat()


def words_for(seconds):
    return int(seconds * VOICE_WPS * 0.84), int(seconds * VOICE_WPS * 1.05)


# ------------------------------------------------------------------ files: topics, ledger, lock
def _read(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def ledger_path(root=None):
    return os.path.join(root or DAILY_DIR, "ledger.json")


def load_ledger(root=None):
    return _read(ledger_path(root), {"format": "MHA_DAILY_LEDGER_V1", "entries": []})["entries"]


def save_ledger(entries, root=None):
    _write(ledger_path(root), {"format": "MHA_DAILY_LEDGER_V1", "entries": entries})


def load_topics(root=None):
    base = _read(TOPICS_FILE, {"topics": []})["topics"]
    extra = _read(os.path.join(root or DAILY_DIR, "topics_extra.json"), {"topics": []})["topics"]
    seen, out = set(), []
    for t in extra + base:   # Muse's own additions first: it added them for a reason
        if t.get("slug") and t["slug"] not in seen:
            seen.add(t["slug"])
            out.append(t)
    return out


def topic_state(entries):
    """slug -> {'done': bool, 'held': n}. done = a draft was made, or the slug was marked uploaded/used/skip."""
    st = {}
    for e in entries:
        s = st.setdefault(e["slug"], {"done": False, "held": 0})
        if e.get("status") in ("draft", "uploaded", "used", "skip"):
            s["done"] = True
        elif e.get("status") == "held":
            s["held"] += 1
        elif e.get("status") == "retry":   # Muse/the user asked to try a held topic again
            s["held"] = 0
    return st


def pick_topic(topics, entries, want=None):
    if want:
        t = next((t for t in topics if t["slug"] == want), None)
        if t is None:
            raise KeyError("topik '%s' tidak ada di antrean (lihat `python -m mha.daily topics`)" % want)
        return t
    st = topic_state(entries)
    for t in topics:
        s = st.get(t["slug"], {"done": False, "held": 0})
        if t.get("produced_before") or s["done"] or s["held"] >= MAX_HELD:
            continue
        return t
    return None


@contextlib.contextmanager
def lock(root=None, stale_s=4 * 3600):
    path = os.path.join(root or DAILY_DIR, ".lock")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path) and time.time() - os.path.getmtime(path) > stale_s:
        os.unlink(path)   # a crashed run left it behind
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise BusyError("run lain masih berjalan (%s)" % path)
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            os.unlink(path)


class BusyError(RuntimeError):
    pass


# ------------------------------------------------------------------ plan: least-repeated combination
def _rng(*salt):
    return random.Random(int(hashlib.sha1("|".join(map(str, salt)).encode()).hexdigest()[:12], 16))


def signature(plan):
    return "|".join(str(plan.get(k)) for k in ("hook", "opening", "ending", "thumb"))


def recent_plans(entries, n=RECENT):
    return [e["plan"] for e in reversed(entries) if e.get("plan") and e.get("status") in ("draft", "uploaded")][:n]


def choose_plan(kind, entries, seed):
    """The combination of hook / opening / ending / thumbnail that repeats the recent videos least. Never the same
    signature as any of the last SIG_WINDOW videos, and no dimension equal to the video right before (when it can)."""
    recent = recent_plans(entries, SIG_WINDOW)
    sigs = {signature(p) for p in recent}
    endings = [e for e, (_, kinds) in ENDINGS.items() if kind in kinds]
    rows = []
    for hook, opening, ending, thumb in itertools.product(sorted(HOOKS), sorted(OPENINGS), endings, sorted(THUMBS)):
        plan = {"hook": hook, "opening": opening, "ending": ending, "thumb": thumb}
        pen = 1000.0 if signature(plan) in sigs else 0.0
        for i, prev in enumerate(recent[:RECENT]):
            for dim, w in DIM_WEIGHT.items():
                if prev.get(dim) == plan[dim]:
                    pen += w / (1.0 + i) + (10.0 if i == 0 else 0.0)
        rows.append((round(pen, 6), plan))
    best = min(r[0] for r in rows)
    pool = [p for pen, p in rows if pen == best]
    return dict(_rng(seed, "plan").choice(pool), penalty=best)


def vanish_combos(weather):
    lib = vanish.library_data()["beats"]
    facts = {"weather": weather}
    ok = lambda v: vanish._when_ok(v.get("when"), facts)   # noqa: E731
    out = []
    for s, d, v, a in itertools.product(sorted(lib["seen"]), sorted(lib["danger"]), sorted(lib["vanish"]), sorted(lib["aftermath"])):
        if not (ok(lib["seen"][s]) and ok(lib["danger"][d]) and ok(lib["vanish"][v]) and ok(lib["aftermath"][a])):
            continue
        if d not in lib["vanish"][v].get("after", [d]) or v not in lib["aftermath"][a].get("after", [v]):
            continue
        out.append({"seen": s, "danger": d, "vanish": v, "aftermath": a})
    return out


def choose_vanish(weather, entries, seed):
    """Vanish-kamus variants (seen / danger / vanish / aftermath) that fit the story's weather and repeat recent videos least."""
    recent = [e["plan"]["vanish"] for e in reversed(entries) if (e.get("plan") or {}).get("vanish") and e.get("status") in ("draft", "uploaded")]
    combos = vanish_combos(weather)
    if not combos:
        return None
    rows = []
    for c in combos:
        pen = 1000.0 if c in recent[:SIG_WINDOW] else 0.0
        for i, prev in enumerate(recent[:RECENT]):
            pen += sum(w / (1.0 + i) for b, w in VANISH_WEIGHT.items() if prev.get(b) == c[b])
        rows.append((round(pen, 6), c))
    best = min(r[0] for r in rows)
    return dict(_rng(seed, "vanish").choice([c for pen, c in rows if pen == best]))


# ------------------------------------------------------------------ LLM prompt notes
def story_hint(topic):
    """Research notes already checked for this case (stories/*.json), given to the LLM as its starting point."""
    if not topic.get("story"):
        return ""
    d = _read(os.path.join(ROOT, topic["story"]), {})
    if not d:
        return ""
    src = ["%s: %s %s" % (s.get("id"), s.get("title"), s.get("url") or "") for s in d.get("sources") or []]
    notes = ["[%s] %s (%s)" % (n.get("validity"), n.get("text"), ",".join(n.get("source_ids") or [])) for n in d.get("research_notes") or []]
    return ("RISET AWAL YANG SUDAH DICEK (pakai sebagai dasar, tetap cek ulang; boleh tambah sumber): SUMBER: %s. CATATAN: %s"
            % (" | ".join(src), " | ".join(notes)))


def build_notes(topic, plan, seconds, feedback=""):
    words = words_for(seconds)
    parts = [
        "Cerita KAPAL saja, video maksimal %d detik, %d-%d kata, 7-10 scene." % (seconds, words[0], words[1]),
        SKELETON[topic["kind"]],
        "Bangun ketegangan lewat urutan bukti: apa yang seharusnya terjadi, apa yang tercatat, lalu apa yang belum diketahui. "
        "Satu gagasan per kalimat. Sebut benda konkret saat dibahas; pakai kata yang sama persis sebagai cue. Jangan menambah "
        "benda demi animasi. Penutup kembali ke bukti pembuka. Pada route_map isi reached dengan jumlah tempat yang benar-benar "
        "dicapai, termasuk titik berangkat (1 bila hilang sebelum pelabuhan berikutnya).",
        "RENCANA HARI INI (wajib, dicek otomatis): HOOK: %s OPENING: %s PENUTUP: %s THUMBNAIL: %s"
        % (HOOKS[plan["hook"]], OPENINGS[plan["opening"]], ENDINGS[plan["ending"]][0], THUMBS[plan["thumb"]]),
        "HANYA pakai recipe: %s. Beat yang boleh HANYA: call (kind radio), label, title. DILARANG stage sky/mountain/road/night."
        % ", ".join(sorted(r for r in ALLOWED_RECIPES if r)),
        "STORYBOARD (dicek otomatis): 60%% scene bergambar AI (scene tanpa recipe atau ai_scene; WAJIB image_prompt), 40%% animasi "
        "(route_map, place_map, theory_map, myth_newspaper, crowd_count, lost_map, vanish_json, ship_beat). Jumlah scene bergambar: "
        "7 scene=4, 8=5, 9=5, 10=6. Tidak boleh 3 scene sejenis berturut-turut (maks 2 gambar lalu animasi, dst). Untuk animasi laut "
        "di tengah cerita pakai ship_beat: beat seen (berangkat/berlayar), danger (kabut/badai/es mulai), aftermath (pencarian, laut "
        "kosong). Scene animasi TIDAK diberi gambar.",
        "theory_map menggambar kapal menabrak GUNUNG ES: pakai HANYA bila teorinya es/tabrakan. Teori lain (badai, api, perang, bajak laut) "
        "pakai scene gambar (picture true) dengan beat label.",
        "Tulis HANYA fakta yang punya sumber dengan URL asli (minimal 3 sumber dari 2 situs berbeda); teori bertanda menduga/diduga + nama "
        "pengusulnya; legenda bertanda menurut cerita. Setiap kalimat fact/theory/myth WAJIB punya source_ids. Gambar hanya menampilkan "
        "bahaya yang disebut cerita (jangan gunung es kalau ceritanya badai).",
    ]
    hint = story_hint(topic)
    if hint:
        parts.append(hint)
    if feedback:
        parts.append("PERCOBAAN SEBELUMNYA DITOLAK, PERBAIKI: " + feedback)
    parts.append("DAILY_PLAN: " + json.dumps({k: plan[k] for k in ("hook", "opening", "ending", "thumb")}))
    return " ".join(parts), words


# ------------------------------------------------------------------ gate 1: the LLM answer
def _domain(url):
    m = re.match(r"https?://(?:www\.)?([^/]+)", url or "")
    return m.group(1).lower() if m else None


def _scenes_by_no(data):
    return sorted(data.get("scenes") or [], key=lambda s: s.get("scene") or 0)


def _lines_of(data, n):
    return [l for l in data.get("script") or [] if l.get("scene") == n]


def check_story(data, topic, plan, seconds, entries=()):
    """(errors, warnings) for an LLM answer. Errors reject it (retry once with these reasons, then hold)."""
    errors, warnings = [], []
    if not isinstance(data, dict):
        return ["jawaban LLM bukan objek JSON"], []
    rep = llm_io.check(data)
    errors += rep["errors"]
    warnings += rep["warnings"]
    script = data.get("script") or []
    scenes = _scenes_by_no(data)
    if not script or not scenes:
        return errors + ["script/scenes kosong"], warnings
    # facts and sources
    srcs = {s.get("id"): s for s in data.get("sources") or [] if s.get("id")}
    good = {k: s for k, s in srcs.items() if (s.get("url") or "").startswith("http") and "..." not in s.get("url", "")}
    if len(good) < 3:
        errors.append("sumber dengan URL asli hanya %d (minimal 3)" % len(good))
    if len({_domain(s["url"]) for s in good.values()}) < 2:
        errors.append("semua sumber dari satu situs (minimal 2 situs berbeda)")
    if not any((s.get("reliability") or "") in ("primer", "sekunder") for s in srcs.values()):
        errors.append("tidak ada sumber primer/sekunder")
    for i, l in enumerate(script):
        v = l.get("validity", "fact")
        ids = l.get("source_ids") or []
        if v in ("fact", "theory", "myth") and not ids:
            errors.append("kalimat %d (%s) tanpa source_ids: %s" % (i + 1, v, (l.get("text") or "")[:50]))
        bad = [x for x in ids if x not in srcs]
        if bad:
            errors.append("kalimat %d menyebut sumber yang tidak ada: %s" % (i + 1, ", ".join(bad)))
        if v == "fact" and ids and not any(x in good for x in ids):
            errors.append("kalimat %d (fakta) hanya bersandar ke sumber tanpa URL" % (i + 1))
    # words and ending
    lo, hi = words_for(seconds)
    n = sum(len((l.get("text") or "").split()) for l in script)
    if not lo <= n <= hi + 8:
        errors.append("naskah %d kata (harus %d-%d)" % (n, lo, hi))
    if script[-1].get("validity") != "question":
        errors.append("kalimat terakhir bukan pertanyaan (validity question)")
    # skeleton
    for s in scenes:
        if s.get("recipe") not in ALLOWED_RECIPES:
            errors.append("scene %s: recipe %s di luar kerangka" % (s.get("scene"), s.get("recipe")))
        if (s.get("stage") or {}).get("kind") in FORBID_STAGES:
            errors.append("scene %s: stage %s dilarang" % (s.get("scene"), s["stage"]["kind"]))
        for b in s.get("beats") or []:
            if b.get("type") not in ALLOWED_BEATS:
                errors.append("scene %s: beat %s dilarang" % (s.get("scene"), b.get("type")))
        if "cartoon" in (s.get("image_prompt") or "").lower():
            errors.append("scene %s: image_prompt memakai kata cartoon" % s.get("scene"))
    needs = picture_scenes(data)
    errors += picture_mix.issues(picture_mix.kinds(scenes))
    for n in needs:
        s = next(x for x in scenes if x.get("scene") == n)
        if not (s.get("image_prompt") or "").strip():
            errors.append("scene %s butuh gambar AI tapi image_prompt kosong" % n)
    rids = [s.get("recipe") for s in scenes]
    if "route_map" not in rids:
        errors.append("tanpa route_map")
    if rids[0] != plan["opening"]:
        errors.append("scene 1 harus recipe %s (rencana), dapat %s" % (plan["opening"], rids[0]))
    if rids[-1] != plan["ending"]:
        errors.append("scene terakhir harus recipe %s (rencana), dapat %s" % (plan["ending"], rids[-1]))
    for s in scenes:
        pr = s.get("recipe_params") or {}
        if s.get("recipe") == "route_map":
            pl = pr.get("places") or []
            if len(pl) < 2:
                errors.append("route_map butuh minimal 2 tempat dengan lat/lon")
            for p in pl:
                try:
                    lat, lon = float(p["lat"]), float(p["lon"])
                    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                        raise ValueError
                except (KeyError, TypeError, ValueError):
                    errors.append("route_map: koordinat %s tidak valid" % p.get("name"))
            if pr.get("vehicle") not in (None, "", "ship"):
                errors.append("route_map: vehicle harus ship (cerita kapal)")
        if s.get("recipe") == "theory_map":
            text = " ".join(l.get("text", "") for l in _lines_of(data, s.get("scene"))).lower()
            if not ICE_RE.search(text):
                errors.append("scene %s: theory_map menggambar gunung es, tapi teorinya bukan es/tabrakan" % s.get("scene"))
    errors += hazard_issues(data)
    # plan
    first = (script[0].get("text") or "")
    if plan["hook"] in HOOK_CHECK and not HOOK_CHECK[plan["hook"]](first):
        errors.append("kalimat pertama tidak sesuai hook '%s': %s" % (plan["hook"], first[:60]))
    cta = (data.get("thumbnail") or {}).get("cta") or ""
    nw = len(cta.replace("|", " ").split())
    if not 5 <= nw <= 7:
        errors.append("thumbnail.cta %d kata (harus 5-7)" % nw)
    elif not THUMB_CHECK[plan["thumb"]](cta):
        errors.append("thumbnail.cta tidak sesuai gaya '%s': %s" % (plan["thumb"], cta))
    vb = len((data.get("visual_bible") or "").split())
    if vb < 30:
        errors.append("visual_bible %d kata (minimal 30)" % vb)
    # repetition: the same case under another title
    mine = set(re.findall(r"\w{4,}", (data.get("title") or "").lower()))
    for e in entries:
        if e.get("slug") == topic["slug"] or e.get("status") not in ("draft", "uploaded"):
            continue
        theirs = set(re.findall(r"\w{4,}", (e.get("title") or "").lower()))
        if mine and theirs and len(mine & theirs) / len(mine | theirs) > 0.6:
            errors.append("judul terlalu mirip video %s (%s)" % (e.get("date"), e.get("title")))
    return errors, warnings


def hazard_issues(data):
    """A scene picture showing a hazard (iceberg, storm, fire...) that neither its narration nor the research names."""
    story = " ".join([l.get("text", "") for l in data.get("script") or []] + [n.get("text", "") for n in data.get("research_notes") or []]).lower()
    out = []
    for s in _scenes_by_no(data):
        prompt = (s.get("image_prompt") or "").lower()
        for name, (en, idn) in HAZARDS.items():
            if any(re.search(r"\b%s\b" % re.escape(w), prompt) for w in en) and not any(re.search(r"\b%s\b" % re.escape(w), story) for w in idn):
                out.append("scene %s: gambar menampilkan %s, padahal cerita tidak menyebutnya" % (s.get("scene"), name))
    return out


def picture_scenes(data):
    """Scenes that need an AI picture: no recipe (the picture is the shot) or ai_scene (the picture, animated)."""
    return [s.get("scene") for s in _scenes_by_no(data) if not s.get("recipe") or s.get("recipe") == "ai_scene"]


def recent_kamus(entries, n=RECENT):
    """Kamus variant ids ('beat=variant') used by the recent videos, newest first: closing vanish combo + ship_beat scenes."""
    out = []
    for e in [e for e in reversed(entries) if e.get("plan") and e.get("status") in ("draft", "uploaded")][:n]:
        pl = e["plan"]
        out.append({"%s=%s" % (b, v) for b, v in (pl.get("vanish") or {}).items() if b in vanish.BEATS}
                   | {x.split(" ", 1)[-1] for x in pl.get("kamus") or []})
    return out


def choose_beat_variant(beat, weather, entries, seed, avoid=()):
    """A kamus variant for a ship_beat scene: fits the weather, not already used in this video when another fits, and
    used least by the recent videos (anti-repetition ledger), seeded among equals."""
    pool = vanish.library_data()["beats"][beat]
    cands = [k for k, v in sorted(pool.items()) if vanish._when_ok(v.get("when"), {"weather": weather})] or sorted(pool)
    recent = recent_kamus(entries)
    rows = []
    for k in cands:
        pen = (100.0 if k in avoid else 0.0) + sum(1.0 / (1.0 + i) for i, used in enumerate(recent) if "%s=%s" % (beat, k) in used)
        rows.append((round(pen, 6), k))
    best = min(r[0] for r in rows)
    return _rng(seed, "beat", beat, len(avoid)).choice([k for pen, k in rows if pen == best])


def inject_beats(data, entries, seed, weather, combo=None):
    """Variant, weather and seed for every ship_beat scene, so the kamus shows across the story and not only in the
    closing vanish. Returns ['s<no> beat=variant', ...] for the ledger."""
    used = {b: {v} for b, v in (combo or {}).items() if b in vanish.BEATS}
    out = []
    for s in _scenes_by_no(data):
        if s.get("recipe") != "ship_beat":
            continue
        pr = s.setdefault("recipe_params", {})
        beat = pr.get("beat") if pr.get("beat") in vanish.PARTS else "seen"
        own = " %s " % " ".join(l.get("text", "") for l in _lines_of(data, s.get("scene"))).lower()
        w = pr.get("weather") if pr.get("weather") in ("calm", "fog", "storm") else (vanish._weather_hint(own) or weather)
        vid = choose_beat_variant(beat, w, entries, seed, used.setdefault(beat, set()))
        used[beat].add(vid)
        pr.update({"beat": beat, "variant": vid, "weather": w, "seed": seed})
        out.append("s%s %s=%s" % (s.get("scene"), beat, vid))
    return out


def inject_plan(data, plan, entries, seed):
    """Engine-side choices written into the LLM answer: the vanish-kamus variants + seed for the closing vanish scene,
    and a kamus variant for every ship_beat scene (stored in data['_kamus'] for the ledger)."""
    text = " ".join(l.get("text", "") for l in data.get("script") or []).lower()
    if plan["ending"] != "vanish_json":
        data["_kamus"] = inject_beats(data, entries, seed, vanish._weather_hint(" %s " % text) or "calm")
        return None
    last = _scenes_by_no(data)[-1]
    pr = last.setdefault("recipe_params", {})
    text = " ".join(l.get("text", "") for l in data.get("script") or []).lower()
    own = " ".join(l.get("text", "") for l in _lines_of(data, last.get("scene"))).lower()
    weather = pr.get("weather") if pr.get("weather") in ("calm", "fog", "storm") else (vanish._weather_hint(" %s " % own) or vanish._weather_hint(" %s " % text) or "calm")
    combo = choose_vanish(weather, entries, seed)
    spec = vanish.load_spec("auto")
    spec["id"] = "daily"
    for b, vid in (combo or {}).items():
        spec["beats"][b]["variant"] = vid
    spec.setdefault("facts", {})["weather"] = weather
    pr.update({"spec": spec, "seed": seed, "weather": weather})
    data["_kamus"] = inject_beats(data, entries, seed, vanish._weather_hint(" %s " % text) or weather, combo)
    return dict(combo or {}, weather=weather)


# ------------------------------------------------------------------ produce + render
def new_project_id(date, slug):
    return re.sub(r"[^a-z0-9-]", "-", "daily-%s-%s" % (date, slug))


def produce(pid, data, timeout=3600):
    """The app's one-click production (TTS, Whisper sync, recipes, pictures, thumbnail, validation) into project `pid`."""
    p = models.new_project(data.get("title") or pid, data.get("topic", ""),
                           data.get("template_id") if data.get("template_id") in library.story_templates() else None)
    p["id"] = pid
    # every picture scene gets its picture (Sunburst then Muse Image); an animation scene never gets an optional picture over
    # its map/animation (storyboard 60/40: City of Glasgow's maps were covered by pictures, 19 Dec 2026)
    p["settings"]["ai_images_max"] = 0
    p["settings"]["auto_recipes"] = False   # the gate checked every shot: no automatic map/cargo shot on a picture scene
    need = set(picture_scenes(data))
    for s in data.get("scenes") or []:   # flagged first, so a map with a picture window never takes a plain scene's picture
        if s.get("scene") in need and not s.get("recipe"):
            s["picture"] = True
    store.save(p)
    api_studio.JOBS.pop("produce:" + pid, None)
    api_studio.produce(None, {"project_id": pid, "text": json.dumps(data, ensure_ascii=False)})
    t0 = time.time()
    while True:
        job = api_studio.JOBS.get("produce:" + pid) or {}
        if job.get("state") in ("done", "error"):
            break
        if time.time() - t0 > timeout:
            raise RuntimeError("produksi lebih dari %d dtk" % timeout)
        time.sleep(1)
    if job["state"] != "done":
        raise RuntimeError("produksi gagal: %s" % job.get("msg"))
    return job["result"]


def export_hf(pid):
    """HyperFrames export + the spec of every scene (what HyperFrames will draw), for the static checks."""
    specs, orig = [], hf_export.scene_spec

    def capture(p, sc, i, hf):
        r = orig(p, sc, i, hf)
        specs.append(r[0])
        return r
    hf_export.scene_spec = capture
    try:
        hf = hf_export.export_project(pid)
    finally:
        hf_export.scene_spec = orig
    return hf, specs


HF_PACKAGE = render_gpu.hf_package(env=False)   # versi yang sudah diuji (hyperframes@0.10.41, dari render-gpu.json); ganti lewat env MHA_HF_PACKAGE
LAST_RENDER = {}   # where the last HyperFrames render ran: {"mode": "cloud"|"docker"|"host", ...} (mha.render_gpu)


def hf_cli():
    """The HyperFrames CLI command (env MHA_HF_CLI, e.g. 'npx hyperframes'), or None when it is not installed."""
    cmd = shlex.split(os.environ.get("MHA_HF_CLI") or "hyperframes")
    return cmd if shutil.which(cmd[0]) else None


def ensure_hf_cli():
    """HyperFrames CLI, installed with npm when missing (env MHA_HF_AUTO_INSTALL=0 turns that off).

    Video harian selalu dirender HyperFrames: kalau CLI tidak ada dan tidak bisa dipasang, run berhenti dengan error
    yang jelas. Tidak ada jatuh diam-diam ke renderer Python."""
    cli = hf_cli()
    if cli:
        return cli
    if os.environ.get("MHA_HF_CLI"):
        raise RuntimeError("HyperFrames CLI di MHA_HF_CLI tidak ditemukan: %s" % os.environ["MHA_HF_CLI"])
    if os.environ.get("MHA_HF_AUTO_INSTALL", "1") == "0":
        raise RuntimeError("HyperFrames CLI tidak terpasang dan MHA_HF_AUTO_INSTALL=0")
    pkg = os.environ.get("MHA_HF_PACKAGE") or HF_PACKAGE
    if not shutil.which("npm"):
        raise RuntimeError("HyperFrames CLI tidak terpasang dan npm tidak ada, pasang Node.js lalu: npm install -g %s" % pkg)
    log("HyperFrames CLI belum ada, memasang %s lewat npm" % pkg)
    r = subprocess.run(["npm", "install", "-g", pkg], capture_output=True, text=True, timeout=900)
    cli = hf_cli()
    if cli:
        return cli
    if shutil.which("npx"):   # npm global tidak bisa ditulis (izin): jalankan lewat npx dari cache
        return ["npx", "--yes", pkg]
    raise RuntimeError("gagal memasang HyperFrames (%s): %s" % (pkg, (r.stderr or r.stdout)[-400:]))


def _render_host(hf, out_rel, fps, crf):
    """HyperFrames CLI on this machine (MHA_HF_CLI or the auto install): the last resort of mha.render_gpu."""
    cli = ensure_hf_cli()
    os.makedirs(os.path.join(hf, "renders"), exist_ok=True)
    r = subprocess.run(cli + ["render", "-o", out_rel, "--fps", str(fps), "--crf", str(crf)], cwd=hf, capture_output=True, text=True, timeout=7200)
    if r.returncode != 0:
        raise RuntimeError("render HyperFrames gagal: %s" % (r.stderr or r.stdout)[-400:])
    return {"mode": "host"}


def render(pid, hf, renderer, out, fps=30):
    """renderer 'auto' dan 'hf' sama-sama memaksa HyperFrames. Lewat mha.render_gpu: saklar dashboard render-gpu
    aktif = render cloud, mati/tidak terhubung = image Docker worker yang sama, tanpa Docker = CLI di mesin ini
    (dipasang otomatis bila perlu). 'python' hanya dipakai kalau diminta jelas."""
    if renderer in ("auto", "hf"):
        renderer = "hf"
        LAST_RENDER.clear()
        LAST_RENDER.update(render_gpu.render_hf(hf, "renders/daily.mp4", fps=fps, crf=21, label=pid, host=_render_host))
        log("render HyperFrames di %s" % LAST_RENDER.get("mode"))
        shutil.copyfile(os.path.join(hf, "renders", "daily.mp4"), out)
    else:
        from . import render as prender
        prender.render(store.load(pid), out, fps=fps, hw=False, log=lambda *a: None)
    return renderer


def hf_overlaps(hf):
    """content_overlap errors from `hyperframes check --json`, or None when the CLI is not there."""
    cli = hf_cli()
    if not cli and LAST_RENDER.get("mode") in ("cloud", "docker"):   # render ran elsewhere: install the CLI here like before
        try:
            cli = ensure_hf_cli()
        except RuntimeError:
            cli = None
    if not cli:
        return None
    try:
        subprocess.run(cli + ["check", "--json"], cwd=hf, capture_output=True, text=True, timeout=600)
        d = os.path.join(hf, ".hyperframes", "artifacts", "checks")
        f = max((os.path.join(d, x) for x in os.listdir(d) if x.endswith(".json")), key=os.path.getmtime)
        rep = _read(f, {})
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return sum(1 for x in (rep.get("layout") or {}).get("findings", []) if x.get("code") == "content_overlap" and x.get("severity") == "error")


# ------------------------------------------------------------------ gate 2: QC
RUBRIC = [   # id, points, hard (failing it holds the video whatever the score), what it checks
    ("F1", 8, True, "Sumber: minimal 3 dengan URL asli dari 2 situs"),
    ("F2", 8, True, "Semua kalimat fakta/teori/mitos punya sumber"),
    ("F3", 4, True, "Validator aplikasi 0 error (label teori/mitos, durasi, visual)"),
    ("S1", 8, True, "Kerangka cerita + rencana hari ini (pembuka, penutup, route_map)"),
    ("S2", 4, False, "Jumlah kata dalam rentang"),
    ("S3", 3, True, "Penutup pertanyaan terbuka"),
    ("V1", 8, True, "Tidak ada scene kosong (latar gelap tanpa gambar/animasi di HyperFrames)"),
    ("V2", 5, True, "Gambar AI ada di disk dan bukan placeholder"),
    ("V3", 5, False, "Peta dan gambar masuk akal (koordinat, ikon kapal, bahaya sesuai cerita)"),
    ("V4", 5, True, "Video tanpa layar hitam lebih dari 1,5 dtk"),
    ("V5", 6, True, "Storyboard 60% gambar / 40% animasi, tidak 3 scene sejenis berturut-turut"),
    ("T1", 8, False, "Teks tidak bertumpuk (validator + label di atas caption + hyperframes check)"),
    ("A1", 8, True, "Ada trek audio dan cukup keras"),
    ("A2", 5, False, "Suara sinkron dengan naskah (Whisper)"),
    ("D1", 5, True, "Durasi 40 dtk sampai batas"),
    ("D2", 5, False, "Video 1080x1920"),
    ("R1", 3, False, "Kombinasi varian belum dipakai video terakhir"),
    ("R2", 2, False, "Hook sesuai rencana"),
]


def _ff(args, timeout=900):
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostats"] + args, capture_output=True, text=True, timeout=timeout)


def probe(mp4):
    """Streams, size, duration, loudness and black segments of a rendered video."""
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", mp4], capture_output=True, text=True)
    info = json.loads(r.stdout or "{}")
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    out = {"width": v.get("width"), "height": v.get("height"), "duration": float((info.get("format") or {}).get("duration") or 0),
           "audio": bool(a), "mean_volume": None, "black": []}
    if a:
        m = re.search(r"mean_volume:\s*(-?[\d.]+)", _ff(["-i", mp4, "-af", "volumedetect", "-vn", "-f", "null", "-"]).stderr)
        out["mean_volume"] = float(m.group(1)) if m else None
    err = _ff(["-i", mp4, "-vf", "blackdetect=d=1.5:pix_th=0.06", "-an", "-f", "null", "-"]).stderr
    out["black"] = [(float(a_), float(b_)) for a_, b_ in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)]
    return out


TEXT_BEATS = {"label", "title", "call", "caption", "pill"}


def blank_scenes(p, specs):
    """Scenes HyperFrames would draw as an empty dark background: no picture, no map, no clip, no animation; words alone
    (labels, a title, a radio call) on the dark background still read as an empty scene (Waratah review, scenes 1/3/7)."""
    out = []
    for sc, spec in zip(p["scenes"], specs):
        bg = spec.get("bg") or {}
        beats = [b for b in spec.get("beats") or [] if b.get("type") not in TEXT_BEATS]
        if bg.get("t") == "night" and not beats and not spec.get("clip"):
            out.append(sc["id"])
        elif bg.get("t") in ("image", "video") and not bg.get("src"):
            out.append(sc["id"])
    return out


def label_overlaps(specs):
    """Labels inside the caption band, or two labels on screen at the same height at the same time."""
    out = []
    for i, spec in enumerate(specs):
        labels = [b for b in spec.get("beats") or [] if b.get("type") == "label" and isinstance(b.get("y"), (int, float))]
        for b in labels:
            if hf_export._in_band(b["y"]):
                out.append("scene %d: label '%s' di area caption" % (i + 1, b.get("text")))
        for a, b in itertools.combinations(labels, 2):
            ta, tb = (a.get("t0", 0), a.get("t1") or spec.get("dur", 99)), (b.get("t0", 0), b.get("t1") or spec.get("dur", 99))
            if abs(a["y"] - b["y"]) < hf_export.LABEL_H and ta[0] < tb[1] and tb[0] < ta[1]:
                out.append("scene %d: label '%s' menimpa '%s'" % (i + 1, a.get("text"), b.get("text")))
    return out


def map_issues(p, data):
    out = []
    for sc in p["scenes"]:
        rid = (sc.get("recipe") or {}).get("id")
        pr = (sc.get("recipe") or {}).get("params") or {}
        if rid in ("route_map", "lost_map"):
            pl = recipes._places(pr, sc) or []
            if len(pl) < 2:
                out.append("%s: peta tanpa 2 tempat" % sc["id"])
            if len({(round(float(x.get("lat", 0)), 1), round(float(x.get("lon", 0)), 1)) for x in pl}) < len(pl):
                out.append("%s: dua tempat di koordinat yang sama" % sc["id"])
            if pr.get("vehicle") not in (None, "", "ship"):
                out.append("%s: ikon %s di cerita kapal" % (sc["id"], pr.get("vehicle")))
    return out + hazard_issues(data)


def qc(pid, data, story_errors, plan, specs, entries, hf=None, mp4=None, seconds=75):
    """List of {id, ok, points, max, hard, detail} following RUBRIC. Render checks are None (skipped) without a video."""
    p = store.load(pid)
    v = validator.validate(p)
    vs = v["summary"]
    rows = {}

    def put(cid, ok, detail=""):
        rows[cid] = (ok, detail)
    se = " ".join(story_errors)
    put("F1", not re.search(r"sumber dengan URL|satu situs|primer/sekunder", se), "")
    put("F2", not re.search(r"tanpa source_ids|sumber yang tidak ada|tanpa URL", se), "")
    put("F3", vs["errors"] == 0, "%d error, %d peringatan: %s" % (vs["errors"], vs["warnings"],
                                                                 "; ".join(i["message"][:80] for i in v["issues"] if i["severity"] == "error")[:300]))
    put("S1", not re.search(r"kerangka|route_map|harus recipe|stage|beat|gambar AI", se), "")
    put("S2", "kata (harus" not in se, "%d kata" % vs["word_count"])
    put("S3", "bukan pertanyaan" not in se, "")
    blank = blank_scenes(p, specs)
    put("V1", not blank, ", ".join(blank))
    man = _read(os.path.join(_collage(), "manifest.json"), {})
    missing = []
    for sc in p["scenes"]:
        img = sc.get("image") or {}
        if img.get("source") == "ai":
            n = img.get("name")
            if not os.path.isfile(os.path.join(_collage(), n + ".png")) or (man.get(n) or {}).get("placeholder"):
                missing.append(sc["id"])
        elif img.get("source") in ("pending", "failed") or ((sc.get("recipe") or {}).get("id") == "ai_scene" and img.get("source") != "ai"):
            missing.append(sc["id"])
    put("V2", not missing, ", ".join(missing))
    ks = picture_mix.kinds([sc for sc in p["scenes"] if not sc.get("recipe_of")])
    sb = picture_mix.issues(ks)
    put("V5", not sb, "; ".join(sb) or picture_mix.ratio_line(ks))
    mi = map_issues(p, data)
    from .motion_v2 import route_error
    gaps = [route_error(sc) for sc in p['scenes'] if any(l.get('route') for l in sc.get('layers', []))]
    mi.extend(i['message'] for i in v['issues'] if i['code'] in ('MAP01','MAP02'))
    put("V3", not mi, "; ".join(mi) or (f"Pusat ikon: maks {max(gaps):.2f} px / 4 px (0,1 s)" if gaps else ''))
    ov = label_overlaps(specs)
    text_warn = [i["message"][:80] for i in v["issues"] if i["code"].startswith("TXT") and i["severity"] != "info"]
    n_hf = hf_overlaps(hf) if hf and mp4 else None
    put("T1", not ov and not text_warn and not n_hf, "; ".join(ov + text_warn + (["hyperframes check: %d overlap" % n_hf] if n_hf else [])))
    sync = ((p["audio"].get("narration") or {}).get("sync") or {})
    err = sync.get("max_error_s")
    put("A2", err is not None and err <= 0.35, "selisih maks %s dtk" % err)
    dur = vs["duration"]
    put("D1", 40 <= dur <= seconds + 15, "%.1f dtk (batas %d)" % (dur, seconds + 15))
    prev = recent_plans(entries, 1)
    put("R1", not prev or signature(prev[0]) != signature(plan), "")
    put("R2", "tidak sesuai hook" not in se, plan["hook"])
    if mp4:
        pr = probe(mp4)
        black = [(a, b) for a, b in pr["black"] if b - a > 1.5]
        put("V4", not black, ", ".join("%.1f-%.1f dtk" % x for x in black))
        loud = pr["audio"] and pr["mean_volume"] is not None and pr["mean_volume"] > -40
        put("A1", loud, "audio=%s, rata-rata %s dB" % (pr["audio"], pr["mean_volume"]))
        put("D2", (pr["width"], pr["height"]) == (1080, 1920), "%sx%s, %.1f dtk" % (pr["width"], pr["height"], pr["duration"]))
    else:
        for cid in ("V4", "A1", "D2"):
            put(cid, None, "dilewati: belum dirender")
    out = []
    for cid, pts, hard, name in RUBRIC:
        ok, detail = rows[cid]
        out.append({"id": cid, "name": name, "ok": ok, "points": pts if ok else 0, "max": pts, "hard": hard, "detail": detail})
    return out, vs


def score(checks):
    """0-100 over the checks that ran (skipped ones are left out of the total), and the hard failures."""
    ran = [c for c in checks if c["ok"] is not None]
    total = sum(c["max"] for c in ran) or 1
    return round(100.0 * sum(c["points"] for c in ran) / total, 1), [c["id"] for c in ran if c["hard"] and not c["ok"]]


def _collage():
    from . import ai_images
    return ai_images.OUT


# ------------------------------------------------------------------ one attempt, one day
def attempt(topic, plan, date, seconds, entries, renderer, render_video, out_dir, feedback="", n=1):
    """One full try. Returns a dict with ok / problems / checks / score / paths."""
    seed = "%s-%s" % (date, topic["slug"])
    res = {"attempt": n, "ok": False, "problems": [], "warnings": []}
    notes, words = build_notes(topic, plan, seconds, feedback)
    log("percobaan %d: minta naskah ke LLM (%s)" % (n, topic["slug"]))
    try:
        gen = api_studio.llm_generate(None, {"topic": topic["topic"], "seconds": seconds, "words": list(words), "notes": notes,
                                             "template_id": "ship_vanished" if topic["kind"] == "hilang" else None})
        data = llm_io.extract_json(gen["text"])
    except Exception as e:
        res["problems"].append("LLM gagal: %s" % e)
        return res
    fixed = picture_mix.repair(data, lambda no: _lines_of(data, no))
    if fixed:
        log("percobaan %d: storyboard, scene %s diubah jadi animasi kamus" % (n, ", ".join("%s (%s)" % x for x in fixed)))
    errors, warnings = check_story(data, topic, plan, seconds, entries)
    res["warnings"] = warnings + ["storyboard: scene %s diubah dari gambar jadi animasi kamus %s" % x for x in fixed]
    res["vanish"] = inject_plan(data, plan, entries, seed)
    res["kamus"] = data.pop("_kamus", [])
    res["storyboard"] = picture_mix.ratio_line(picture_mix.kinds(_scenes_by_no(data)))
    _write(os.path.join(out_dir, "story_attempt%d.json" % n), data)
    res["title"] = data.get("title")
    if errors:
        res["problems"] = errors
        log("percobaan %d: naskah ditolak gerbang (%d masalah)" % (n, len(errors)))
        return res
    pid = new_project_id(date, topic["slug"])
    res["project_id"] = pid
    log("percobaan %d: produksi %s (TTS, Whisper, gambar, thumbnail)" % (n, pid))
    try:
        prod = produce(pid, data)
    except Exception as e:
        res["problems"].append(str(e))
        return res
    res["thumbnail"] = prod.get("thumbnail")
    res["images"] = {k: prod.get("images", {}).get(k) for k in ("footage", "generated", "kit", "failed")}
    hf, specs = export_hf(pid)
    res["hf"] = hf
    checks, vs = qc(pid, data, errors, plan, specs, entries, seconds=seconds)
    sc, hard = score(checks)
    if hard:   # no point rendering a video that is held anyway
        res.update(checks=checks, score=sc, hard_fail=hard, problems=_problems(checks))
        log("percobaan %d: QC sebelum render gagal %s" % (n, hard))
        return res
    mp4 = None
    if render_video:
        mp4 = os.path.join(out_dir, "video.mp4")
        log("percobaan %d: render (%s)" % (n, renderer))
        try:
            res["renderer"] = render(pid, hf, renderer, mp4)
            if res["renderer"] == "hf":
                res["render_at"] = LAST_RENDER.get("mode")
        except Exception as e:
            res["problems"].append("render gagal: %s" % e)
            return res
        checks, vs = qc(pid, data, errors, plan, specs, entries, hf=hf, mp4=mp4, seconds=seconds)
        sc, hard = score(checks)
        _stills(mp4, out_dir, vs["duration"])
    res.update(checks=checks, score=sc, hard_fail=hard, duration=vs["duration"], words=vs["word_count"], mp4=mp4)
    res["ok"] = not hard and sc >= MIN_SCORE
    if not res["ok"]:
        res["problems"] = _problems(checks) + ([] if hard else ["skor %.0f di bawah %d" % (sc, MIN_SCORE)])
    _write(os.path.join(out_dir, "story.json"), data)
    return res


def _problems(checks):
    return ["%s %s%s" % (c["id"], c["name"], (": " + c["detail"]) if c["detail"] else "") for c in checks if c["ok"] is False]


def _stills(mp4, out_dir, dur):
    _ff(["-y", "-v", "error", "-ss", "0.1", "-i", mp4, "-frames:v", "1", "-q:v", "3", os.path.join(out_dir, "thumbnail.jpg")])
    _ff(["-y", "-v", "error", "-i", mp4, "-vf", "fps=1/%.2f,scale=216:-1,tile=8x2" % max(2.0, dur / 16), "-frames:v", "1", "-q:v", "4",
         os.path.join(out_dir, "sheet.jpg")])


def run(topic_slug=None, date=None, seconds=75, renderer="auto", render_video=True, root=None, min_score=None):
    """The daily run. Returns (exit_code, report)."""
    global MIN_SCORE
    if min_score is not None:
        MIN_SCORE = int(min_score)
    root = root or DAILY_DIR
    date = date or today()
    entries = load_ledger(root)
    topic = pick_topic(load_topics(root), entries, topic_slug)
    if topic is None:
        rep = {"format": REPORT_FORMAT, "date": date, "status": "empty", "reason": "antrean topik habis: tambah dengan add-topic"}
        _write(os.path.join(root, "latest.json"), rep)
        return EXIT_EMPTY, rep
    out_dir = os.path.join(root, date, topic["slug"])
    os.makedirs(out_dir, exist_ok=True)
    plan = choose_plan(topic["kind"], entries, "%s-%s" % (date, topic["slug"]))
    log("topik %s, rencana %s" % (topic["slug"], signature(plan)))
    attempts, feedback = [], ""
    t0 = time.time()
    for n in range(1, ATTEMPTS + 1):
        res = attempt(topic, plan, date, seconds, entries, renderer, render_video, out_dir, feedback, n)
        attempts.append(res)
        if res["ok"]:
            break
        feedback = "; ".join(res["problems"])[:1500]
    best = attempts[-1]
    status = "draft" if best["ok"] else "held"
    if best["ok"] and not render_video:
        status = "checked"   # passed every check that ran, but there is no video to approve
    plan_out = dict({k: plan[k] for k in ("hook", "opening", "ending", "thumb")}, vanish=best.get("vanish"), kamus=best.get("kamus") or [])
    rep = {"format": REPORT_FORMAT, "date": date, "status": status, "slug": topic["slug"], "topic": topic["topic"], "kind": topic["kind"],
           "title": best.get("title"), "score": best.get("score"), "min_score": MIN_SCORE, "hard_fail": best.get("hard_fail") or [],
           "problems": best.get("problems") or [], "plan": plan_out, "project_id": best.get("project_id"), "duration": best.get("duration"),
           "words": best.get("words"), "renderer": best.get("renderer"), "render_at": best.get("render_at"), "thumbnail_result": best.get("thumbnail"), "images": best.get("images"),
           "checks": best.get("checks") or [], "warnings": best.get("warnings") or [], "storyboard": best.get("storyboard"),
           "attempts": [{"attempt": a["attempt"], "ok": a["ok"], "score": a.get("score"), "problems": a["problems"][:12]} for a in attempts],
           "files": {k: os.path.join(out_dir, f) for k, f in (("video", "video.mp4"), ("thumbnail", "thumbnail.jpg"), ("sheet", "sheet.jpg"),
                                                                ("story", "story.json"), ("report_md", "report.md")) if os.path.exists(os.path.join(out_dir, f))},
           "upload": "JANGAN upload otomatis: tunggu persetujuan user (2 minggu pertama)", "seconds_taken": round(time.time() - t0)}
    _write(os.path.join(out_dir, "report.json"), rep)
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(rep))
    rep["files"]["report_md"] = os.path.join(out_dir, "report.md")
    _write(os.path.join(root, "latest.json"), rep)
    entries.append({"date": date, "slug": topic["slug"], "title": rep["title"], "status": status, "score": rep["score"], "plan": plan_out,
                    "project_id": rep["project_id"], "dir": out_dir})
    save_ledger(entries, root)
    return (EXIT_OK if status in ("draft", "checked") else EXIT_HELD), rep


def report_md(rep):
    ok = {True: "lolos", False: "GAGAL", None: "dilewati"}
    lines = ["# Laporan harian %s: %s" % (rep["date"], rep.get("title") or rep.get("slug")), "",
             "- **Status:** %s" % {"draft": "DRAFT siap dicek user (belum diupload)", "held": "DITAHAN, tidak lanjut",
                                   "checked": "lolos cek, tanpa video (--no-render)"}.get(rep["status"], rep["status"]),
             "- **Skor:** %s / 100 (batas %s)" % (rep.get("score"), rep.get("min_score")),
             "- **Topik:** %s (%s)" % (rep.get("topic"), rep.get("kind")),
             "- **Rencana:** hook %(hook)s, pembuka %(opening)s, penutup %(ending)s, thumbnail %(thumb)s" % rep["plan"]]
    if rep["plan"].get("vanish"):
        lines.append("- **Kamus kapal hilang:** %s" % ", ".join("%s=%s" % kv for kv in rep["plan"]["vanish"].items()))
    if rep["plan"].get("kamus"):
        lines.append("- **Kamus di scene lain:** %s" % ", ".join(rep["plan"]["kamus"]))
    if rep.get("storyboard"):
        lines.append("- **Storyboard:** %s" % rep["storyboard"])
    lines += ["- **Durasi:** %s dtk, %s kata, renderer %s" % (rep.get("duration"), rep.get("words"), rep.get("renderer")),
              "- **Percobaan:** %d" % len(rep["attempts"]), ""]
    if rep["problems"]:
        lines += ["## Masalah", ""] + ["- %s" % p for p in rep["problems"]] + [""]
    lines += ["## QC", "", "| Cek | Hasil | Poin | Keterangan |", "|---|---|---|---|"]
    for c in rep["checks"]:
        lines.append("| %s %s%s | %s | %s/%s | %s |" % (c["id"], c["name"], " (wajib)" if c["hard"] else "", ok[c["ok"]], c["points"], c["max"],
                                                     (c["detail"] or "").replace("|", "/")))
    lines += ["", "## File", ""] + ["- %s: `%s`" % kv for kv in rep["files"].items()]
    lines += ["", rep["upload"], ""]
    return "\n".join(lines)


# ------------------------------------------------------------------ CLI
def _status(root):
    latest = _read(os.path.join(root, "latest.json"), None)
    entries = load_ledger(root)
    if latest:
        print("Terakhir: %s %s status=%s skor=%s" % (latest.get("date"), latest.get("slug"), latest.get("status"), latest.get("score")))
        for p in latest.get("problems") or []:
            print("  -", p)
        if latest.get("files", {}).get("report_md"):
            print("  laporan:", latest["files"]["report_md"])
    print("Ledger (%d):" % len(entries))
    for e in entries[-10:]:
        print("  %s %-22s %-8s skor=%-5s %s" % (e["date"], e["slug"], e["status"], e.get("score"), signature(e.get("plan") or {})))
    return EXIT_OK


def _topics(root):
    st = topic_state(load_ledger(root))
    for t in load_topics(root):
        s = st.get(t["slug"], {"done": False, "held": 0})
        state = "sudah" if s["done"] else "lama" if t.get("produced_before") else "ditahan %dx" % s["held"] if s["held"] else "bebas"
        print("%-22s %-10s %-11s %s" % (t["slug"], t["kind"], state, t["topic"]))
    return EXIT_OK


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m mha.daily", description="Video kapal harian otomatis (naskah, validasi, render, QC, skor).")
    sub = ap.add_subparsers(dest="cmd")
    r = sub.add_parser("run", help="buat video hari ini")
    r.add_argument("--topic", help="slug topik (default: topik bebas berikutnya)")
    r.add_argument("--date", help="tanggal folder (default hari ini)")
    r.add_argument("--seconds", type=int, default=75)
    r.add_argument("--renderer", choices=("auto", "hf", "python"), default="auto", help="auto/hf = HyperFrames (dipasang otomatis lewat npm kalau belum ada); python hanya kalau diminta")
    r.add_argument("--no-render", action="store_true", help="semua cek kecuali render")
    r.add_argument("--min-score", type=int, default=MIN_SCORE)
    r.add_argument("--mock", action="store_true", help="LLM/TTS/Whisper/gambar tiruan (uji tanpa API berbayar)")
    r.add_argument("--mock-story", help="dengan --mock: file jawaban LLM tiruan lain (mis. data/daily/mock_city_of_glasgow.json)")
    r.add_argument("--no-vo", action="store_true", help="dengan --mock: tanpa suara narasi (hening), waktu scene dari naskah")
    sub.add_parser("status", help="laporan terakhir + ledger")
    sub.add_parser("topics", help="antrean topik")
    a = sub.add_parser("add-topic", help="tambah topik ke antrean (file di folder harian, bukan repo)")
    a.add_argument("slug")
    a.add_argument("topic")
    a.add_argument("--kind", choices=("hilang", "ditemukan"), required=True)
    m = sub.add_parser("mark", help="tandai topik di ledger")
    m.add_argument("slug")
    m.add_argument("--status", choices=("uploaded", "used", "skip", "retry"), required=True)
    m.add_argument("--note", default="")
    ap.add_argument("--root", default=None, help="folder harian (default env MHA_DAILY_DIR atau <repo>/daily)")
    for p in sub.choices.values():   # `--root` also after the subcommand (run ... --root X), as the playbook writes it
        p.add_argument("--root", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    root = args.root or DAILY_DIR
    if args.cmd == "status":
        return _status(root)
    if args.cmd == "topics":
        return _topics(root)
    if args.cmd == "add-topic":
        if not re.match(r"^[a-z0-9-]{2,40}$", args.slug):
            print("slug hanya huruf kecil, angka, '-'")
            return EXIT_CRASH
        path = os.path.join(root, "topics_extra.json")
        d = _read(path, {"format": "MHA_DAILY_TOPICS_V1", "topics": []})
        d["topics"] = [t for t in d["topics"] if t["slug"] != args.slug] + [{"slug": args.slug, "topic": args.topic, "kind": args.kind}]
        _write(path, d)
        print("ditambah:", args.slug)
        return EXIT_OK
    if args.cmd == "mark":
        entries = load_ledger(root)
        entries.append({"date": today(), "slug": args.slug, "status": args.status, "note": args.note})
        save_ledger(entries, root)
        print("ditandai:", args.slug, args.status)
        return EXIT_OK
    if args.cmd != "run":
        ap.print_help()
        return EXIT_CRASH
    try:
        with lock(root):
            ctx = contextlib.nullcontext()
            if args.mock:
                from . import daily_mock
                ctx = contextlib.ExitStack()
                ctx.enter_context(daily_mock.sandbox(root))
                ctx.enter_context(daily_mock.mocked(args.mock_story, args.no_vo))
            with ctx:
                code, rep = run(args.topic, args.date, args.seconds, args.renderer, not args.no_render, root, args.min_score)
    except BusyError as e:
        print(e)
        return EXIT_BUSY
    except Exception:
        traceback.print_exc()
        _write(os.path.join(root, "latest.json"), {"format": REPORT_FORMAT, "date": args.date or today(), "status": "crash",
                                                   "reason": traceback.format_exc()[-1500:]})
        return EXIT_CRASH
    print(json.dumps({k: rep.get(k) for k in ("date", "status", "slug", "title", "score", "hard_fail", "problems")}, ensure_ascii=False, indent=1))
    if rep.get("files", {}).get("report_md"):
        print("laporan:", rep["files"]["report_md"])
    return code


if __name__ == "__main__":
    sys.exit(main())
