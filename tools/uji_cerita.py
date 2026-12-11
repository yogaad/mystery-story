"""Uji satu cerita 30 detik dari topik sampai MP4 (HyperFrames): LLM -> TTS -> Whisper -> gambar -> hf_export -> render.

  python tools/uji_cerita.py pesawat|gunung|mobil [--fps 30]

Setiap cerita memaksa efek yang berbeda (pesawat: rute + radar + jatuh + ledakan; gunung: pendaki + tenda + badai + longsor;
mobil: jalan + lenyap + ban berdecit). Hasil: projects/<id>/hf/renders/uji.mp4. Dipakai untuk menguji konsistensi pipeline.
"""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mha import api_studio, hf_export, store  # noqa: E402

SK = os.environ.get("HF_SKILLS", "/Users/yogaapilogy/.claude/plugins/cache/hyperframes/hyperframes/0.10.15/skills")
COMMON = ("Video 30 detik, 4-5 scene saja, total 46-58 kata (suara TTS ±1,9 kata/detik, 30 detik = maks 58 kata). Pakai 'stage' dan 'beats' (lihat aturan ANIMASI PER DETIK) di SETIAP scene supaya ada animasi, "
          "bukan hanya gambar diam; gambar AI (stage image) maksimal 2 scene. Hook di kalimat pertama. Teori wajib bertanda mungkin/diduga. ")
STORIES = {
    "pesawat": ("Hilangnya pesawat Amelia Earhart di Samudra Pasifik, 1937",
                COMMON + "Scene: (1) hook gambar AI + judul; (2) recipe route_map dengan params.vehicle=plane dari Lae (Papua Nugini) ke Pulau Howland "
                "(koordinat lat/lon), reached=1; (3) stage sky: beat fly lalu radar dengan lost_at dan beat call radio terakhir; "
                "(4) teori: stage sky tone storm, beat fall (vehicle plane) lalu explode atau shake; (5) penutup pertanyaan terbuka dengan stamp LOST."),
    "gunung": ("Insiden Dyatlov Pass 1959: sembilan pendaki hilang di Pegunungan Ural",
               COMMON + "Scene: (1) hook gambar AI; (2) stage mountain tone dusk: beat climb (pendaki naik) dan beat camp (tenda menyala); "
               "(3) stage mountain tone night: beat whiteout (badai salju) dan label; (4) teori longsor salju: beat shake dengan rumble true; "
               "(5) penutup: beat people (9 orang) lalu stamp. Jangan menggambarkan jenazah."),
    "mobil": ("Satu kasus nyata mobil yang hilang bersama penumpangnya di jalan raya terpencil (pilih kasus yang terdokumentasi dengan sumber jelas)",
              COMMON + "Scene: (1) hook gambar AI; (2) recipe route_map dengan params.vehicle=car (koordinat lat/lon asal dan tujuan jalan raya itu), reached=1; "
              "(3) stage road: beat drive lalu beat vanish (vehicle car) saat narasi bilang mobil lenyap; "
              "(4) teori: stage night atau road, beat shake atau explode kecil bila ada dugaan kecelakaan (beri tanda teori); (5) penutup pertanyaan terbuka dengan stamp."),
}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def render(pid, fps):
    hf = hf_export.export_project(pid)
    log("export:", hf)
    os.makedirs(os.path.join(hf, "renders"), exist_ok=True)
    subprocess.run(["node", os.path.join(SK, "hyperframes/scripts/plugin-cli.mjs"), "render", "-o", "renders/uji.mp4", "--skill=hyperframes", "--fps", fps, "--crf", "21"],
                   cwd=hf, check=True)
    log("selesai:", os.path.join(hf, "renders", "uji.mp4"))


def main():
    key = sys.argv[1]
    fps = sys.argv[sys.argv.index("--fps") + 1] if "--fps" in sys.argv else "30"
    if key == "--redo":   # re-export and render an existing project (no LLM, voice or pictures)
        return render(sys.argv[2], fps)
    topic, notes = STORIES[key]
    log("LLM:", topic)
    gen = api_studio.llm_generate(None, {"topic": topic, "seconds": 30, "words": [46, 58], "notes": notes})
    text = gen["text"]
    r = api_studio.produce(None, {"text": text})
    pid = r["project_id"]
    log("project", pid, "warnings:", len(r.get("warnings") or []))
    for w in (r.get("warnings") or [])[:8]:
        log("  warn:", w[:140])
    while True:
        j = api_studio.JOBS.get("produce:" + pid, {})
        if j.get("state") in ("done", "error"):
            break
        time.sleep(3)
    log("produce:", j.get("state"), j.get("msg"))
    if j.get("state") != "done":
        sys.exit(1)
    p = store.load(pid)
    for sc in p["scenes"]:
        log(" scene", sc["id"], round(sc["duration"], 1), (sc.get("recipe") or {}).get("id") or (sc.get("stage") or {}).get("kind") or sc["image"].get("source"),
            [b["type"] for b in sc.get("beats") or []], "|", sc["narration"][:60])
    log("validasi:", j["result"]["validation"])
    hf = hf_export.export_project(pid)
    log("export:", hf)
    out = os.path.join(hf, "renders")
    os.makedirs(out, exist_ok=True)
    subprocess.run(["node", os.path.join(SK, "hyperframes/scripts/plugin-cli.mjs"), "render", "-o", "renders/uji.mp4", "--skill=hyperframes", "--fps", fps, "--crf", "21"],
                   cwd=hf, check=True)
    log("selesai:", os.path.join(out, "uji.mp4"))


if __name__ == "__main__":
    main()
