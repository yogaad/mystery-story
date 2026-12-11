"""Batch 11 cerita KAPAL (hanya kapal) -> MP4, dengan kerangka episode tetap dan gerbang QA per video.

  python tools/batch_kapal.py [--only waratah,baychimo] [--fps 30] [--seconds 90]

Konsistensi datang dari kerangka tetap, bukan beat bebas dari LLM: hanya recipe kapal yang dipakai K-benhavn, dua kerangka
(HILANG di laut / DITEMUKAN terapung), tanpa stage langit/gunung/jalan dan tanpa makro pesawat/mobil/pendaki. Storyboard yang
menyimpang diminta ulang SATU kali; yang tetap menyimpang ditandai gagal dan tidak dirender.
Hasil: scratchpad/uji/kapal_summary.json dan tabel di stdout. Berurutan, satu proses (tanpa rantai shell).
"""
import glob
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mha import ai_images, api_studio, hf_export, llm_io, store, validator  # noqa: E402

SK = os.environ.get("HF_SKILLS", "/Users/yogaapilogy/.claude/plugins/cache/hyperframes/hyperframes/0.10.15/skills")
OUT = os.environ.get("KAPAL_OUT", "/private/tmp/claude-501/-Users-yogaapilogy-mystery-history-animator/0f2aed6d-e278-48d6-bb6c-7b501f241499/scratchpad/uji")
ALLOWED_RECIPES = {None, "ai_scene", "title_fog", "route_map", "place_map", "theory_map", "myth_newspaper", "crowd_count", "lost_map", "vanish_horizon",
                   "silhouettes_to_empty", "hold_lantern", "cargo_hold", "deck_discovery", "myth_map", "war_theory"}
ALLOWED_BEATS = {"call", "label", "title"}
FORBID_STAGES = {"sky", "mountain", "road", "night"}

TOPICS = [   # slug, topik, kerangka
    ("waratah", "Hilangnya kapal uap SS Waratah di lepas pantai Afrika Selatan, 1909", "hilang"),
    ("atalanta", "Hilangnya kapal latih HMS Atalanta di Atlantik, 1880", "hilang"),
    ("naronic", "Hilangnya kapal kargo SS Naronic di Atlantik Utara, 1893", "hilang"),
    ("marine-sulphur-queen", "Hilangnya kapal tanker SS Marine Sulphur Queen di Selat Florida, 1963", "hilang"),
    ("conestoga", "Hilangnya kapal tunda USS Conestoga di Pasifik, 1921, dan bangkainya yang ditemukan 2016", "hilang"),
    ("erebus-terror", "Hilangnya kapal HMS Erebus dan HMS Terror dalam ekspedisi Franklin di Arktik, 1845", "hilang"),
    ("baychimo", "SS Baychimo, kapal hantu yang terapung di Arktik sejak 1931", "ditemukan"),
    ("joyita", "MV Joyita, kapal yang ditemukan terapung kosong di Pasifik, 1955", "ditemukan"),
    ("kaz-ii", "Kaz II, kapal layar yang ditemukan terapung tanpa awak di lepas Australia, 2007", "ditemukan"),
    ("lyubov-orlova", "Lyubov Orlova, kapal pesiar hantu yang hanyut di Atlantik Utara, 2013", "ditemukan"),
    ("ourang-medan", "SS Ourang Medan: kisah kapal berawak tewas yang beredar sebagai legenda (tandai sebagai mitos/legenda, sumbernya diragukan)", "ditemukan"),
]
SKELETON = {
    "hilang": ("KERANGKA HILANG DI LAUT (urut): (1) recipe ai_scene: gambar kapal di laut, judul dan subjudul; (2) recipe route_map dengan params.places "
               "(koordinat lat/lon asal dan tujuan) dan reached=1; (3) pesan/sinyal terakhir: scene tanpa recipe dengan beat call kind radio; "
               "(4) pencarian: recipe place_map (event approach); (5) teori: recipe theory_map (bila ada rute) lalu bila ada mitos recipe myth_newspaper; "
               "(6) penutup: recipe lost_map dengan people = jumlah orang di kapal."),
    "ditemukan": ("KERANGKA DITEMUKAN TERAPUNG/DITINGGALKAN (urut): (1) recipe ai_scene: kapal saat ditemukan; (2) recipe route_map dengan params.places "
                  "(koordinat lat/lon) dan reached sesuai; (3) bukti di kapal: scene tanpa recipe (gambar AI), tanpa orang; (4) tempat penemuan: recipe place_map "
                  "(event aground atau found); (5) teori: recipe theory_map atau myth_newspaper (legenda diberi tanda mitos); "
                  "(6) penutup: recipe crowd_count (jumlah awak) atau lost_map."),
}


def notes(kind, seconds):
    words = (110, 150) if seconds >= 90 else (40, 50)
    return ("Cerita KAPAL saja, video maksimal %d detik, %d-%d kata, 6-8 scene. %s "
            "HANYA pakai recipe: ai_scene, route_map (params.vehicle ship), place_map, theory_map, myth_newspaper, crowd_count, lost_map. "
            "Beat yang boleh HANYA: call (kind radio), label, title. DILARANG: stage sky/mountain/road/night, beat fly/drive/climb/camp/explode/fall/radar/whiteout/snow/vanish/shake/tent. "
            "Scene tanpa recipe memakai gambar AI. Tulis HANYA fakta yang punya sumber; teori bertanda mungkin/diduga; legenda bertanda menurut cerita."
            % (seconds, words[0], words[1], SKELETON[kind])), words


def gate_storyboard(data, seconds):
    """Pelanggaran kerangka (kosong = lolos)."""
    bad = []
    n = sum(len((l.get("text") or "").split()) for l in data.get("script") or [])
    if n > (150 if seconds >= 90 else 52):
        bad.append("naskah %d kata" % n)
    scenes = data.get("scenes") or []
    rid = [s.get("recipe") for s in scenes]
    for s in scenes:
        if s.get("recipe") not in ALLOWED_RECIPES:
            bad.append("recipe %s" % s.get("recipe"))
        if (s.get("stage") or {}).get("kind") in FORBID_STAGES:
            bad.append("stage %s" % s["stage"]["kind"])
        for b in s.get("beats") or []:
            if b.get("type") not in ALLOWED_BEATS:
                bad.append("beat %s" % b.get("type"))
    if "route_map" not in rid:
        bad.append("tanpa route_map")
    if not any(r in ("lost_map", "crowd_count", "place_map") for r in rid):
        bad.append("tanpa penutup peta/hitungan")
    last = (data.get("script") or [{}])[-1]
    if last.get("validity") != "question":
        bad.append("scene terakhir bukan pertanyaan")
    return bad


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def check_hf(hf):
    """hyperframes check -> (ok, jumlah content_overlap)."""
    subprocess.run(["node", os.path.join(SK, "hyperframes/scripts/plugin-cli.mjs"), "check", "--json"], cwd=hf, capture_output=True, text=True)
    files = glob.glob(os.path.join(hf, ".hyperframes/artifacts/checks/*.json"))
    d = json.load(open(max(files, key=os.path.getmtime)))
    overlaps = sum(1 for sec in ("layout",) for x in (d.get(sec) or {}).get("findings", []) if x["code"] == "content_overlap" and x["severity"] == "error")
    return bool(d.get("ok")), overlaps


def run_one(slug, topic, kind, seconds, fps):
    row = {"slug": slug, "kind": kind, "pass": False, "fail": []}
    ns, words = notes(kind, seconds)
    text = None
    for attempt in (1, 2):
        gen = api_studio.llm_generate(None, {"topic": topic, "seconds": seconds, "words": list(words), "notes": ns})
        data = llm_io.extract_json(gen["text"])
        bad = gate_storyboard(data, seconds)
        log(slug, "storyboard percobaan", attempt, "pelanggaran:", bad or "-")
        if not bad:
            text = gen["text"]
            break
    if text is None:
        row["fail"].append("storyboard menyimpang: %s" % bad)
        return row
    r = api_studio.produce(None, {"text": text})
    pid = r["project_id"]
    row["project"] = pid
    while True:
        j = api_studio.JOBS.get("produce:" + pid, {})
        if j.get("state") in ("done", "error"):
            break
        time.sleep(3)
    if j.get("state") != "done":
        row["fail"].append("produce: %s" % j.get("msg"))
        return row
    p = store.load(pid)
    v = validator.validate(p)["summary"]
    dur = round(sum(s["duration"] for s in p["scenes"]), 1)
    manifest = json.load(open(os.path.join(ai_images.OUT, "manifest.json")))
    names = [s["image"]["name"] for s in p["scenes"] if (s.get("image") or {}).get("source") == "ai"]
    chained = sum(1 for n in names if "ref" in (manifest.get(n, {}).get("provider") or ""))
    rids = [(s.get("recipe") or {}).get("id") for s in p["scenes"]]
    hf = hf_export.export_project(pid)
    ok, overlaps = check_hf(hf)
    row.update({"duration": dur, "errors": v["errors"], "warnings": v["warnings"], "recipes": rids, "pictures": len(names), "chained": chained,
                "hf_ok": ok, "overlaps": overlaps})
    if dur > seconds + 3:
        row["fail"].append("durasi %.1f > %d" % (dur, seconds))
    if v["errors"] or v["warnings"]:
        row["fail"].append("validator %d error %d warning" % (v["errors"], v["warnings"]))
    if not ok or overlaps:
        row["fail"].append("hyperframes check ok=%s overlap=%d" % (ok, overlaps))
    if any(r not in ALLOWED_RECIPES for r in rids):
        row["fail"].append("recipe di luar kerangka")
    if names and len(names) > 1 and chained < len(names) - 1:
        row["fail"].append("gambar tidak berantai (%d/%d)" % (chained, len(names) - 1))
    os.makedirs(os.path.join(hf, "renders"), exist_ok=True)
    subprocess.run(["node", os.path.join(SK, "hyperframes/scripts/plugin-cli.mjs"), "render", "-o", "renders/uji.mp4", "--skill=hyperframes", "--fps", str(fps), "--crf", "21"],
                   cwd=hf, check=True, capture_output=True)
    mp4 = os.path.join(hf, "renders", "uji.mp4")
    sheet = os.path.join(OUT, "sheet_%s.png" % slug)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp4, "-vf", "fps=1/%.1f,scale=216:-1,tile=8x2" % max(2.0, dur / 16), "-frames:v", "1", "-update", "1", sheet])
    row.update({"mp4": mp4, "sheet": sheet, "pass": not row["fail"]})
    return row


def main():
    only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None
    fps = int(sys.argv[sys.argv.index("--fps") + 1]) if "--fps" in sys.argv else 30
    seconds = int(sys.argv[sys.argv.index("--seconds") + 1]) if "--seconds" in sys.argv else 90
    os.makedirs(OUT, exist_ok=True)
    sp = os.path.join(OUT, "kapal_summary.json")
    done = {r["slug"]: r for r in json.load(open(sp))} if os.path.exists(sp) else {}
    for slug, topic, kind in TOPICS:
        if only and slug not in only:
            continue
        if done.get(slug, {}).get("pass"):
            log(slug, "sudah lolos, dilewati")
            continue
        log("MULAI", slug)
        try:
            row = run_one(slug, topic, kind, seconds, fps)
        except Exception as e:   # one failing topic never stops the batch
            row = {"slug": slug, "kind": kind, "pass": False, "fail": ["exception: %s" % e]}
        done[slug] = row
        json.dump(list(done.values()), open(sp, "w"), ensure_ascii=False, indent=1)
        log(slug, "LOLOS" if row["pass"] else "GAGAL %s" % row["fail"], row.get("duration"), row.get("sheet", ""))
    log("RINGKASAN")
    for slug, row in done.items():
        print("%-22s %-9s %-6s dur=%-5s err/warn=%s/%s pict=%s chain=%s hf=%s ovl=%s %s" % (slug, row.get("kind"), "LOLOS" if row["pass"] else "GAGAL", row.get("duration"),
              row.get("errors"), row.get("warnings"), row.get("pictures"), row.get("chained"), row.get("hf_ok"), row.get("overlaps"), "; ".join(row["fail"])))


if __name__ == "__main__":
    main()
