"""Shot recipes: the hand-built scenes of the Mary Celeste rough cut v2 (tools/scenes/mary_celeste_v2.py) as reusable
building blocks, so a story imported from an outside LLM gets the same look instead of a generic kit.

The LLM picks a recipe per scene (`recipe` + `recipe_params` in MHA_IMPORT_V1, ids listed in the dictionary under
`shot_recipes`). The scene keeps its narration; the recipe builds the layers, camera and on-screen text, and times
every reveal from the scene's subtitle chunks (the words that are actually spoken). Because the chunks change when
Whisper syncs the WAV, `apply_project` is run again after every sync: the recipe is rebuilt on the new timing.

  RECIPES                 id -> {label, use_when, params{name: help}, pre_shot}
  digest()                what the LLM sees (id -> one line with params)
  set_recipe(sc, id, params)
  apply_project(p)        (re)build every recipe scene, insert/refresh its silent pre-shot, retime the project

A recipe with `pre_shot` also puts a short silent shot before its scene (the mate's last steps before the 3/4 shot;
the ten silhouettes before the empty deck), id "<scene id>_pre", rebuilt together with it.
Layers the user or the image step added on top (AI / footage cards, thumbnail) are kept across rebuilds.
"""
import copy
import hashlib
import json
import math
import os
import re

from . import models, scene_ops
from .compile import compile_scene
from .library import ASSETS

W, H = 1080, 1920
# ship side set (tools/art/ship_side_cartoon.py, tools/scenes/character_tests.py)
CAP = 1088 / 1920      # rail cap top
DECK = 0.83            # walking line (soles)
SCALE = 1.55
CHOCKS = [0.765, 0.80]
# deck shots (tools/scenes/pelaut_sadar_cut.py)
SHOT1, SHOT2 = 1.55, 3.45
FRONT_SOLE = [362 / 1080, 1472 / 1920]
CHOCK_FOCUS = [0.545, 0.55]
# map points (frame px) from tools/art/map_route.py; hold focus from tools/art/ship_hold.py
MAP = {"new_york": [67.4, 732.5], "found": [705.9, 767.1], "genoa": [1000.5, 675.8]}
HOLD = {"casks": [235.9, 1260.7], "provisions": [816.9, 1207.7]}
PEOPLE_X = [0.10, 0.19, 0.27, 0.37, 0.47, 0.53, 0.62, 0.71, 0.80, 0.90]
KEEP_PREFIX = ("ai_", "ai_dim_", "lbl_ai_", "thumb")

RECIPES = {
    "title_fog": {
        "label": "Pembuka: kapal di laut berkabut, judul besar + keterangan tempat/tahun muncul setelah kapal terbaca",
        "use_when": "scene pertama (hook)",
        "picture": True,   # after the title, the scene's footage / AI picture of the ship is shown (5 s -> 15 s)
        "params": {"title": "judul besar, mis. MARY CELESTE", "subtitle": "keterangan kecil, mis. Atlantik Utara · 1872"}},
    "route_map": {
        "label": "Peta geografis asli (OpenStreetMap) untuk rute MANA PUN: penanda tiap tempat muncul saat disebut, kapal kecil "
                 "berlayar lewat laut dan menggambar jejaknya; tempat yang tak pernah dicapai digambar putus-putus, kapal memudar dan muncul tanda '?'",
        "use_when": "narasi menyebut dua tempat atau lebih dalam satu perjalanan (asal, singgah, tujuan)",
        "params": {"places": "WAJIB, urut perjalanan: [{\"name\": \"Barbados\", \"lat\": 13.1, \"lon\": -59.6, \"cue\": \"kata di narasi saat tempat ini disebut\"}, ...]",
                   "reached": "berapa tempat pertama yang benar-benar dicapai (mis. 2 bila kapal hilang sebelum tempat ke-3); kosong = semua",
                   "stranded": "true bila kapal kandas / ditemukan di tempat terakhir yang dicapai (bukan hilang di laut)",
                   "title": "judul kecil peta, mis. Rute USS Cyclops, 1918",
                   "vehicle": "ship (laut, default) | plane (arc penerbangan) | car (jalan berkelok): apa yang bergerak dari tempat ke tempat"}},
    "hold_lantern": {
        "label": "Palka kapal kayu: rusuk lambung, tong terikat; cahaya lentera berpindah ke benda yang disebut narator",
        "use_when": "narasi tentang muatan / persediaan yang masih ada",
        "params": {"label_1": "WAJIB, label kiri (tong), mis. 1.701 tong alkohol",
                   "label_2": "WAJIB bila narasi menyebut persediaan, label kanan, mis. Makanan & air 6 bulan",
                   "cue_1": "kata saat label kiri muncul (mis. tong)", "cue_2": "kata saat cahaya pindah ke kanan (mis. makanan)"}},
    "deck_discovery": {
        "label": "Dua shot dek senja: langkah terakhir pelaut (shot samping, tanpa narasi) lalu potong ke 3/4: kaget melihat dua penyangga sekoci kosong",
        "use_when": "momen penemuan bahwa sekoci / sesuatu hilang dari kapal",
        "params": {}, "pre_shot": SHOT1},
    "myth_newspaper": {
        "label": "Mitos: koran ilustrasi + pertanyaan besar di atas, cap MITOS / FIKSI menghantam, lalu sumber yang benar",
        "use_when": "kalimat myth yang langsung dibantah (validity myth lalu fact)",
        "params": {"question": "pertanyaan mitos, mis. Sarapan masih hangat?", "source_1": "baris sumber 1", "source_2": "baris sumber 2",
                   "cue_source": "kata saat sumber muncul (mis. Doyle)",
                   "headline": "judul besar di koran, bunyi mitosnya (maks 12 kata), mis. Kapal hantu terlihat di lepas pantai",
                   "masthead": "nama koran fiktif (opsional)", "deck": "satu baris di bawah judul (opsional)"}},
    "log_page": {
        "label": "Close-up halaman buku log (rekonstruksi), baris terakhir disorot + teks 'Catatan terakhir · tanggal' saat narator menyebutnya",
        "use_when": "narasi menyebut catatan / entri log terakhir",
        "params": {"label": "Catatan terakhir · 25 November 1872", "cue": "kata saat baris disorot (mis. 25 November)"}},
    "silhouettes_to_empty": {
        "label": "Penutup: siluet simbolis orang-orang di dek (shot pendek tanpa narasi), match cut ke dek yang sama kosong + teks penutup",
        "use_when": "scene terakhir: orang yang hilang tak pernah ditemukan",
        "params": {"count": "jumlah siluet 1-10", "text": "teks penutup, mis. Tak satu pun ditemukan."}, "pre_shot": 1.6},
    "myth_map": {
        "label": "Mitos tentang suatu wilayah laut: peta asli, batas wilayah digambar sisi demi sisi, nama wilayah, lalu cap MITOS / FIKSI",
        "use_when": "kalimat myth tentang tempat/laut (mis. Segitiga Bermuda)",
        "params": {"name": "nama wilayah, mis. Segitiga Bermuda", "places": "titik sudut wilayah [{\"name\", \"lat\", \"lon\"}] (Bermuda otomatis)",
                   "question": "pertanyaan kecil di atas (boleh kosong)"}},
    "crowd_count": {
        "label": "Jumlah orang: siluet simbolis memenuhi dek baris demi baris, angka besar naik sampai jumlahnya",
        "use_when": "narasi menyebut jumlah orang (awak, penumpang, korban), mis. 306 orang di kapal",
        "params": {"count": "angka, mis. 306", "label": "keterangan di bawah angka, mis. orang di kapal",
                   "cue": "kata saat angka disebut (mis. 306)", "note": "catatan kecil (boleh kosong), mis. Jumlah pasti berbeda antar sumber",
                   "cue_note": "kata saat catatan muncul"}},
    "cargo_hold": {
        "picture": True, "picture_at": (0.45, 4.0),   # after the animated hold, the scene's AI / footage picture for 4 s
        "label": "Palka baja kapal uap: cahaya dari lubang palka, lampu gantung berayun ikut kapal, cahayanya menyapu muatan; label muatan muncul saat disebut",
        "use_when": "narasi tentang muatan kapal (bijih, batu bara, peti); untuk tong/alkohol pakai hold_lantern",
        "params": {"kind": "ore (bijih/batu bara) | crates (peti) | casks (tong -> palka kayu)", "label": "mis. Muatan: bijih mangan",
                   "cue": "kata saat label muncul (mis. mangan)", "label_2": "label kecil kedua (boleh kosong)", "cue_2": "kata saat label kedua muncul"}},
    "lost_map": {
        "label": "Penutup di peta: rute yang diketahui digambar cepat, kapal berlayar di ruas terakhir, berkedip lalu hilang; tanda '?' + cap LOST + teks penutup",
        "use_when": "scene terakhir cerita kapal hilang yang punya route_map (pakai tempat yang sama)",
        "params": {"text": "teks penutup, mis. Setelah Barbados", "cue": "kata saat teks muncul",
                   "people": "jumlah awak yang hilang (ikon orang di peta yang memudar satu per satu; 0 = tanpa)",
                   "people_label": "mis. 11 awak · tak pernah ditemukan",
                   "places": "kosong = ambil dari route_map", "reached": "kosong = ambil dari route_map", "stranded": "kosong = ambil dari route_map"}},
    "ai_scene": {
        "label": "Gambar AI scene ini dibedah dan dianimasikan layar penuh: gambar mendekat pelan, air di bawah kapal bergerak sendiri, "
                 "kabut melintas, hujan + kilat (fx storm), atau peristiwa: bangkai disingkirkan (kilatan, asap naik, layar meredup)",
        "use_when": "pembuka yang paling visual (kapal di badai / kandas) dan scene benda nyata yang tidak cocok di peta (bangkai, kapal ditemukan)",
        "params": {"title": "judul besar (hanya pembuka)", "subtitle": "keterangan judul", "fx": "calm | storm",
                   "event": "kosong | removed", "label": "keterangan kecil", "cue": "kata saat keterangan / peristiwa"}},
    "place_map": {
        "picture": True, "picture_at": (0.55, 3.5),   # after the dive and the event, the scene's picture for 3.5 s
        "label": "Satu lokasi di peta asli: kamera menukik dari laut lepas ke titik itu, lalu peristiwanya di peta: kapal ditemukan / "
                 "kandas (miring), perahu penyelamat tertahan gelombang lalu sampai, atau bangkai disingkirkan (kilatan, kapal hilang). "
                 "Bisa jadi pembuka (title + subtitle). Boleh dipakai sampai 3 kali per video",
        "use_when": "scene yang terjadi di SATU tempat: penemuan, kandas, penyelamatan, pemeriksaan kapal, nasib bangkai; juga hook",
        "params": {"place": "{\"name\", \"lat\", \"lon\"} (kosong = tempat dari narasi / tempat terakhir route_map)",
                   "event": "found | aground | approach | removed", "label": "nama tempat di peta, mis. Kandas · Diamond Shoals",
                   "date": "tanggal kecil di atas, mis. 4 Februari 1921", "title": "judul besar (hanya untuk hook)", "subtitle": "keterangan judul",
                   "label_1": "keterangan 1, mis. Gelombang tinggi", "cue_1": "kata saat keterangan 1",
                   "label_2": "keterangan 2, mis. 4 Februari · tim naik", "cue_2": "kata saat keterangan 2 / saat perahu sampai / bangkai disingkirkan"}},
    "theory_map": {
        "label": "Teori di peta rute yang sama: titik '?' tempat awak mungkin pergi, sekoci menjauh, lalu kapal kosong bergerak putus-putus ke tempat kandas; cap BELUM PASTI",
        "use_when": "kalimat theory tentang urutan kejadian di perjalanan (awak meninggalkan kapal, kapal diarahkan/terbawa ke beting) dan ada route_map",
        "params": {"label": "judul kecil, mis. Dugaan Kapten Ballance", "text_1": "mis. Awak meninggalkan kapal?", "cue_1": "kata saat dugaan 1",
                   "text_2": "mis. Diarahkan ke beting?", "cue_2": "kata saat dugaan 2", "cue_no": "kata saat dugaan tak dipastikan"}},
    "war_theory": {
        "label": "Teori serangan masa perang: laut malam, siluet kapal selam muncul, lampu sorot, kilatan meriam + suara perang; cap TIDAK TERBUKTI saat dibantah",
        "use_when": "kalimat theory tentang serangan musuh / perang (validity theory)",
        "params": {"label": "judul kecil, mis. Dugaan serangan", "cue": "kata saat perang mulai (mis. perang)",
                   "cue_no": "kata saat dugaan dibantah (mis. tidak mendukung)"}},
    "vanish_horizon": {
        "label": "Penutup: malam, kapal (siluet simbolis) berlayar menjauh ke cakrawala, mengecil dan hilang di kabut; teks penutup + tanda tanya besar",
        "use_when": "scene terakhir (pertanyaan) cerita kapal yang hilang / tak pernah tiba",
        "params": {"text": "teks penutup, mis. Setelah Barbados", "kind": "steam (kapal uap/baja) | sail (kapal layar)", "cue": "kata saat teks muncul"}},
    "vanish_json": {
        "label": "Kapal hilang dari JSON (data/vanish): 4 tahap terlihat > tanda bahaya > hilang > sisa, varian dipilih dari fakta cerita "
                 "(kabut menelan, lampu padam satu per satu, ombak badai, mengecil ke cakrawala), dikunci ke kata narasi; teks penutup + tanda tanya",
        "use_when": "scene kapal hilang / tak pernah tiba (biasanya pertanyaan penutup cerita laut)",
        "params": {"spec": "auto | fog_swallow | lights_out | storm_wave (pilot di data/vanish/pilots) atau JSON MHA_VANISH_V1",
                   "text": "teks penutup", "kind": "steam | sail", "weather": "calm | fog | storm", "radio": "true | false",
                   "cue": "kata saat teks muncul", "cue_vanish": "kata saat kapal mulai hilang, mis. lenyap",
                   "cue_danger": "kata tanda bahaya, mis. badai", "seed": "angka/teks agar pilihan varian tetap sama"}},
    "ship_beat": {
        "label": "Animasi kapal di laut dari kamus kapal hilang (data/vanish), SATU tahap sebagai scene sendiri: seen (kapal berlayar), "
                 "danger (kabut/badai/ombak/lampu berkedip mulai), aftermath (laut kosong, sisa buih); kapal tidak hilang di scene ini",
        "use_when": "scene di tengah cerita laut tanpa gambar AI: berangkat/berlayar (seen), tanda bahaya (danger), pencarian/laut kosong (aftermath)",
        "params": {"beat": "seen | danger | aftermath", "variant": "id varian kamus (diisi aplikasi)", "kind": "steam | sail",
                   "weather": "calm | fog | storm", "seed": "diisi aplikasi"}},
}


def digest():
    return {k: "%s. Pakai untuk: %s. recipe_params: %s" % (v["label"], v["use_when"], json.dumps(v["params"], ensure_ascii=False))
            for k, v in RECIPES.items()}


def set_recipe(sc, rid, params=None):
    if rid not in RECIPES:
        raise KeyError(rid)
    legacy = {"label_a", "label_b", "label_found", "cue_a", "cue_b"} if rid == "route_map" else {"places", "reached", "stranded", "route_places", "route_reached"}   # v2 hand-drawn map
    sc["recipe"] = {"id": rid, "params": {k: v for k, v in (params or {}).items() if k in RECIPES[rid]["params"] or k == "count" or k in legacy}}


# ------------------------------------------------------------------ helpers (as in mary_celeste_v2.py)
def kf(prop, a, b, s, e, easing="easeInOutSine"):
    return {"property": prop, "from": a, "to": b, "start": round(s, 3), "end": round(e, 3), "easing": easing}


def fade_in(layer, s, d=0.45, dy=0.0):
    layer["opacity"] = 1.0
    layer["keyframes"] = layer.get("keyframes", []) + [kf("opacity", 0.0, 1.0, s, s + d, "easeOutCubic")]
    if dy:
        x, y = layer["position"]
        layer["keyframes"].append(kf("position", [x, y + dy], [x, y], s, s + d + 0.2, "easeOutCubic"))
    return layer


def text(lid, txt, x, y, size, color="#efe6d2", align="center", font="sans", tracking=0.0, name=None):
    l = models.new_layer(lid, "overlay", None, type="text", name=name or txt, position=[x, y], depth=0.0)
    l.update({"text": txt, "size": size, "color": color, "align": align, "font": font, "tracking": tracking})
    return l


def img(lid, role, asset, pos, width, anchor=(0.5, 0.5), depth=None, name=None, **kw):
    l = models.new_layer(lid, role, asset, name=name or lid, position=list(pos), width=width, anchor=list(anchor), **kw)
    if depth is not None:
        l["depth"] = depth
    return l


def before_vignette(sc, layers):
    ls = sc["layers"]
    i = next((k for k, l in enumerate(ls) if l["id"] == "k_vignette"), len(ls))
    ls[i:i] = layers


def move_before(sc, layer_id, before_id):
    ls = sc["layers"]
    lay = next(l for l in ls if l["id"] == layer_id)
    ls.remove(lay)
    ls.insert(next(i for i, l in enumerate(ls) if l["id"] == before_id), lay)


def move_after(sc, layer_id, after_id):
    ls = sc["layers"]
    lay = next(l for l in ls if l["id"] == layer_id)
    ls.remove(lay)
    ls.insert(next(i for i, l in enumerate(ls) if l["id"] == after_id) + 1, lay)


def manual_camera(sc, keyframes=(), breathing=True):
    sc["camera"] = {"preset": None, "intensity": 1.0, "keyframes": list(keyframes), "motions": []}
    if breathing:
        sc["camera"]["motions"].append({"type": "oscillate", "preset": "subtle_camera_breathing", "start": 0.0, "intensity": 0.3,
                                        "channels": [{"prop": "zoom", "amp": 0.003, "period": 7.1, "phase": 0.0, "lag": 0.0}],
                                        "ramp": 1.0})


def flicker(amp=0.06, period=0.8):
    return [{"type": "oscillate", "preset": "lantern_flicker", "start": 0.0, "intensity": 0.5,
             "channels": [{"prop": "opacity", "amp": amp, "period": period, "phase": 0.0, "lag": 0.0}], "ramp": 0.3}]


def chunks_of(sc):
    ch = sc["subtitles"].get("chunks") or []
    if ch:
        return ch
    d = float(sc.get("duration", 4.0))
    return [{"text": sc.get("narration", ""), "start": 0.3, "end": max(0.4, d - 0.45)}]


def cue(ch, word, fallback):
    """Chunk containing `word` (case-insensitive); otherwise chunk number `fallback` (clamped)."""
    if word:
        w = word.lower()
        for c in ch:
            if w in c["text"].lower():
                return c
    return ch[max(0, min(len(ch) - 1, fallback))]


def pill(t):
    """Rounded dark backing sized to text layer t (written once per text)."""
    from PIL import Image, ImageDraw, ImageFont
    size = t["size"] * W
    font = os.path.join(ASSETS, "fonts", "Montserrat-VF.ttf")
    f = ImageFont.truetype(font, int(round(size)))
    try:
        f.set_variation_by_axes([t.get("weight") or 600])
    except Exception:
        pass
    tw = f.getlength(t["text"])
    w, h = int(tw + size * 1.1), int(size * 1.75)
    rel = "scenes/map_route/pill_%s.png" % hashlib.sha1(("%s|%s" % (t["text"], size)).encode()).hexdigest()[:10]
    if not os.path.exists(os.path.join(ASSETS, rel)):
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(im).rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=(14, 20, 28, 190))
        im.save(os.path.join(ASSETS, rel))
    x, y = t["position"]
    cx = {"left": x * W + tw / 2, "right": x * W - tw / 2}.get(t["align"], x * W)
    return img("bg_" + t["id"], "overlay", rel, (cx / W, y), w / W, depth=t.get("depth", 0.0), name="Latar label " + t["text"])


def label_img(lid, txt, x, y, size, color="#efe6d2", anchor=(0.5, 0.5), depth=1.0, name=None):
    """A label drawn into one picture (dark pill + text): unlike a text layer it moves and zooms with the map under the camera."""
    from PIL import Image, ImageDraw, ImageFont
    px = int(round(size * W))
    f = ImageFont.truetype(os.path.join(ASSETS, "fonts", "Montserrat-VF.ttf"), px)
    try:
        f.set_variation_by_axes([600])
    except Exception:
        pass
    tw = f.getlength(txt)
    w, h = int(tw + px * 1.1), int(px * 1.75)
    rel = "scenes/map_route/lbl_%s.png" % hashlib.sha1(("%s|%s|%s" % (txt, px, color)).encode()).hexdigest()[:12]
    if not os.path.exists(os.path.join(ASSETS, rel)):
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=(14, 20, 28, 205))
        d.text((w / 2, h / 2), txt, font=f, fill=color, anchor="mm")
        im.save(os.path.join(ASSETS, rel))
    return img(lid, "overlay", rel, (x, y), w / W, anchor=anchor, depth=depth, name=name or txt)


def dusk_side(sc):
    """Side-view deck set in its dusk version, with the lantern spill."""
    for l in sc["layers"]:
        a = l.get("asset") or ""
        if a.startswith("scenes/ship_side/"):
            l["asset"] = a.replace("scenes/ship_side/", "scenes/ship_side_dusk/")
        elif a in ("scenes/objects/discovery_boat.png", "scenes/objects/lifeboat_cradle_empty.png"):
            l["asset"] = "scenes/ship_side_dusk/" + os.path.basename(a)
        if l["id"] in ("k_mist_far", "k_dust_far"):
            l["opacity"] = min(l.get("opacity", 1.0), 0.3)
        if l.get("type") == "rig" and not l["skin"].endswith("_dusk"):
            l["skin"] += "_dusk"
    glow = img("lantern_glow", "light", "scenes/ship_side_dusk/lantern_glow.png", (0.5, 0.5), 1.0, depth=0.0,
               name="Lentera hangat (kanan, dari kabin)")
    glow["motions"] = flicker()
    before_vignette(sc, [glow])
    sc["grade"] = {"saturation": 1.0, "tint": None, "tint_opacity": 0.0}


# ------------------------------------------------------------------ recipes (scene with narration)
def r_title_fog(sc, pr, ch):
    scene_ops.apply_kit(sc, "sea_day_ship", keep_user_layers=False)
    lead = ch[0]["start"] if ch else 0.3
    t1 = text("title", pr.get("title") or "", 0.5, 0.105, 0.074, font="serif", tracking=0.06, name="Judul")
    t2 = text("subtitle_place", pr.get("subtitle") or "", 0.5, 0.165, 0.034, color="#c9d3dc", font="serif", name="Keterangan")
    fade_in(t1, max(1.1, lead + 0.8), 0.9, dy=0.01)
    fade_in(t2, max(1.6, lead + 1.3), 0.8, dy=0.008)
    sc["layers"] += [l for l in (t1, t2) if l["text"]]


def r_route_map(sc, pr, ch):
    d = "scenes/map_route/"
    c_a = cue(ch, pr.get("cue_a") or "New York", 1)
    c_b = cue(ch, pr.get("cue_b") or "Genoa", 2)
    t_a = c_a["start"] + 0.35
    t_track0 = t_a + 0.3
    t_b = max(c_b["start"] + 0.25, t_track0 + 0.6)
    t_track1 = max(t_track0 + 0.4, c_b["start"] - 0.1)
    L = [img("map_base", "background", d + "base.png", (0.5, 0.5), 1.0, depth=0.05, name="Peta Atlantik Utara (OSM)"),
         img("route_track", "evidence", d + "route_track.png", (0.5, 0.5), 1.0, depth=0.05, name="Rute ilustrasi (dilayari)"),
         img("route_plan", "evidence", d + "route_plan.png", (0.5, 0.5), 1.0, depth=0.05, name="Sisa rute rencana")]
    L[1]["keyframes"] = [kf("reveal", MAP["new_york"][0] / W, MAP["found"][0] / W + 0.01, t_track0, t_track1, "easeInOutSine")]
    L[1]["reveal"] = 0.0
    L[2]["keyframes"] = [kf("reveal", MAP["found"][0] / W, 1.0, t_b, t_b + 1.1, "easeInOutSine")]
    L[2]["reveal"] = 0.0
    for lid, asset, p, t, wpx in (("marker_a", "marker_a.png", MAP["new_york"], t_a, 64),
                                  ("marker_found", "marker_found.png", MAP["found"], t_track1, 96),
                                  ("marker_b", "marker_b.png", MAP["genoa"], t_b, 64)):
        m = img(lid, "evidence", d + asset, (p[0] / W, p[1] / H), wpx / W, depth=0.05)
        m["opacity"] = 0.0
        m["keyframes"] = [kf("opacity", 0.0, 1.0, t, t + 0.2), kf("scale", 1.6, 1.0, t, t + 0.35, "easeOutBack")]
        if lid == "marker_found":  # the place where it was found keeps a slow pulse after it lands
            m["motions"] = [{"type": "oscillate", "preset": "marker_pulse", "start": round(t + 0.45, 3), "intensity": 1.0, "ramp": 0.5,
                             "channels": [{"prop": "scale", "amp": 0.06, "period": 1.8, "phase": 0.0, "lag": 0.0}]}]
        L.append(m)
    T = [text("lbl_a", pr.get("label_a") or "A — New York", 0.075, MAP["new_york"][1] / H + 0.03, 0.034, align="left", name="Label A"),
         text("lbl_found", pr.get("label_found") or "Ditemukan", 0.64, MAP["found"][1] / H + 0.042, 0.03, color="#ffb3a1", name="Label penemuan"),
         text("lbl_b", pr.get("label_b") or "B — Genoa (tujuan)", 0.975, MAP["genoa"][1] / H - 0.036, 0.032, align="right", name="Label B"),
         text("lbl_title", pr.get("title") or "Rute pelayaran", 0.5, 0.075, 0.036, font="serif", name="Judul peta"),
         text("lbl_osm", "Peta: © kontributor OpenStreetMap (ODbL)", 0.5, 0.962, 0.019, color="#aab6c2", name="Atribusi OSM")]
    fade_in(T[0], t_a + 0.1)
    fade_in(T[1], t_track1 + 0.1)
    fade_in(T[2], t_b + 0.1)
    fade_in(T[3], t_track0 + 0.4)
    fade_in(T[4], 0.1, 0.6)
    fade_in(T[5], 0.1, 0.6)
    for t in T[:3]:
        pl = pill(t)
        ox = pl["position"][0] - t["position"][0]   # left/right aligned text: the pill sits off the text's anchor by this much
    pl["keyframes"] = [dict(k) for k in t["keyframes"] if k["property"] == "opacity"]
    for k in t["keyframes"]:
        if k["property"] == "position":
            pl["keyframes"].append(dict(k, **{f: [k[f][0] + ox, k[f][1]] for f in ("from", "to") if isinstance(k.get(f), list)}))
        L.append(pl)
    sc["layers"] = L + T
    sc["background"] = {"dict_id": None, "kit": None, "description": "Peta rute dari data OpenStreetMap (ODbL)"}
    manual_camera(sc, breathing=False)
    sc["staging"].update({"focal_point": "route_track", "visual_question": "Ke mana kapal ini berlayar?"})


def r_hold_lantern(sc, pr, ch):
    d = "scenes/ship_hold/"
    c1 = cue(ch, pr.get("cue_1") or "tong", 0)
    c2 = cue(ch, pr.get("cue_2") or "makanan", len(ch) - 1)
    if c2["start"] <= c1["start"]:
        c2 = ch[-1]
    dur = float(sc["duration"])
    pool = img("lantern_pool", "light", d + "light_pool.png", (HOLD["casks"][0] / W, HOLD["casks"][1] / H), 0.78, depth=0.6,
               name="Cahaya lentera (mengikuti narasi)", blend="screen")
    pool["keyframes"] = [kf("opacity", 0.0, 0.95, 0.0, c1["start"] + 0.2, "easeOutCubic")]
    if c2 is not c1:
        pool["keyframes"].append(kf("position", [HOLD["casks"][0] / W, HOLD["casks"][1] / H],
                                    [HOLD["provisions"][0] / W, HOLD["provisions"][1] / H], c2["start"] - 0.25, c2["start"] + 0.6, "easeInOutCubic"))
    pool["opacity"] = 0.0
    pool["motions"] = flicker(0.05, 0.9)
    dust = img("dust", "atmosphere", "placeholder/dust_particles.png", (0.5, 0.5), 2.0, depth=0.5, opacity=0.35)
    dust["motions"] = [{"type": "drift", "preset": "atmospheric_drift", "start": 0.0, "intensity": 0.6,
                        "channels": [{"prop": "offset_x", "velocity": 0.004}], "ramp": 0}]
    labels, backs = [], []
    if pr.get("label_1"):
        labels.append(fade_in(text("lbl_casks", pr["label_1"], 0.30, 0.47, 0.048, color="#ffd9a0", name="Label kiri"), c1["start"] + 0.4, dy=0.006))
    if pr.get("label_2") and c2 is not c1:
        labels.append(fade_in(text("lbl_food", pr["label_2"], 0.70, 0.43, 0.046, color="#ffd9a0", name="Label kanan"), c2["start"] + 0.3, dy=0.006))
    for t in labels:  # dark rounded backing so the label reads over the lit casks
        pl = pill(t)
        ox = pl["position"][0] - t["position"][0]   # left/right aligned text: the pill sits off the text's anchor by this much
    pl["keyframes"] = [dict(k) for k in t["keyframes"] if k["property"] == "opacity"]
    for k in t["keyframes"]:
        if k["property"] == "position":
            pl["keyframes"].append(dict(k, **{f: [k[f][0] + ox, k[f][1]] for f in ("from", "to") if isinstance(k.get(f), list)}))
        backs.append(pl)
    labels = backs + labels
    sc["layers"] = [img("hold", "background", d + "hold.png", (0.5, 0.5), 1.0, depth=0.5, name="Palka kapal kayu"),
                    pool, dust, img("k_vignette", "overlay", "placeholder/vignette.png", (0.5, 0.5), 1.0, depth=0.0,
                                    blend="multiply", opacity=0.7)] + labels
    manual_camera(sc, [kf("zoom", 1.0, 1.06, 0.2, dur - 0.2, "easeInOutCubic"),
                       kf("center", [0.47, 0.5], [0.53, 0.5], max(0.2, c2["start"] - 0.3), dur - 0.2, "easeInOutCubic")])
    sc["background"] = {"dict_id": None, "kit": None, "description": "Palka kapal kayu: rusuk lambung, balok rendah, tong terikat"}
    sc["staging"].update({"focal_point": "lantern_pool", "visual_question": "Apa yang masih ada di palka?"})


def r_deck_discovery(sc, pr, ch):
    """The 3/4 dusk shot: cut in as the front foot lands, jolt, held beat, camera eases to the empty chocks."""
    d = "scenes/mary_celeste_3q_dusk/"
    dur = max(float(sc["duration"]), SHOT2)
    full = dict(width=1.0, anchor=[0.5, 0.5], position=[0.5, 0.5], depth=1.0)
    L = [models.new_layer("q_bg", "background", d + "background.png", name="Langit, laut, layar, pagar dan dek (3/4)", **full),
         models.new_layer("q_boat", "subject", d + "boat.png", name="Perahu tim penemu di balik pagar", **full),
         models.new_layer("q_shadows", "midground", d + "shadows.png", name="Bayangan", **full),
         models.new_layer("q_chocks", "evidence", d + "chocks.png", name="Dua penyangga sekoci kosong", **full),
         models.new_layer("q_sailor", "character", d + "sailor_3q.png", name="Mualim, pose ilustrasi 3/4", width=1.0,
                          anchor=FRONT_SOLE, position=FRONT_SOLE, depth=1.0, visibility="clear"),
         models.new_layer("q_fore", "foreground", d + "foreground.png", name="Gulungan tali dan tong", **full)]
    L[4]["keyframes"] = [kf("scale", 1.006, 0.995, 0.0, 0.12, "easeOutQuad"), kf("scale", 0.995, 1.012, 0.12, 0.34, "easeOutBack"),
                         kf("scale", 1.012, 1.0, 0.34, 0.95, "easeInOutSine")]
    glow = img("q_lantern_glow", "light", d + "lantern_glow.png", (0.5, 0.5), 1.0, depth=1.0, name="Lentera hangat")
    glow["motions"] = flicker()
    sc["layers"] = L + [glow]
    sc["camera"] = {"preset": None, "style": "manual_push_to_chocks", "intensity": 1.0, "motions": [],
                    "keyframes": [kf("center", [0.5, 0.5], CHOCK_FOCUS, 1.2, dur - 0.2, "easeInOutCubic"),
                                  kf("zoom", 1.0, 1.12, 1.2, dur - 0.2, "easeInOutCubic")]}
    sc["grade"] = {"saturation": 1.0, "tint": None, "tint_opacity": 0.0}
    sc["background"] = {"dict_id": None, "kit": None, "description": "Dek senja, tiga perempat (ilustrasi key frame)"}
    sc["transition_in"] = {"type": "match_cut", "duration": 0.0}
    sc["staging"].update({"focal_point": "q_chocks", "visual_question": "Sekocinya ke mana?"})


def _paper_img(masthead, headline, deck):
    """A newspaper page with real, readable text (masthead, headline, deck) and columns of grey text lines: the paper says something."""
    import random
    from PIL import Image, ImageDraw, ImageFont
    w, h = 864, 1190
    rel = "scenes/mc_docs/paper_%s.png" % hashlib.sha1(("%s|%s|%s" % (masthead, headline, deck)).encode()).hexdigest()[:12]
    if os.path.exists(os.path.join(ASSETS, rel)):
        return rel
    def font(size, bold=True):
        for c in ("/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf", "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"):
            if os.path.exists(c):
                return ImageFont.truetype(c, size)
        f = ImageFont.truetype(os.path.join(ASSETS, "fonts", "Montserrat-VF.ttf"), int(size * 0.8))
        try:
            f.set_variation_by_axes([800])
        except Exception:
            pass
        return f
    im = Image.new("RGB", (w, h), (226, 212, 180))
    rnd = random.Random(hashlib.sha1(headline.encode()).hexdigest())
    d = ImageDraw.Draw(im)
    for _ in range(2500):   # paper grain
        x, y = rnd.randrange(w), rnd.randrange(h)
        v = rnd.randint(-14, 8)
        d.point((x, y), fill=(226 + v, 212 + v, 180 + v))
    d.rectangle([34, 34, w - 35, 150], fill=(26, 21, 16))
    d.text((w / 2, 92), masthead.upper(), font=font(54), fill=(236, 226, 200), anchor="mm")
    d.line([34, 162, w - 35, 162], fill=(40, 32, 24), width=3)
    words, lines, cur = headline.upper().split(), [], ""
    hf = font(66)
    for wd in words:
        t = (cur + " " + wd).strip()
        if d.textlength(t, font=hf) > w - 90 and cur:
            lines.append(cur)
            cur = wd
        else:
            cur = t
    lines.append(cur)
    y = 200
    for ln in lines[:4]:
        d.text((w / 2, y), ln, font=hf, fill=(28, 22, 16), anchor="mt")
        y += 78
    d.line([60, y + 8, w - 60, y + 8], fill=(40, 32, 24), width=2)
    if deck:
        d.text((w / 2, y + 28), deck, font=font(30), fill=(70, 58, 44), anchor="mt")
        y += 70
    y += 50
    colw = (w - 100) // 3
    for c in range(3):   # filler columns: grey lines of varying length
        x0, yy = 50 + c * (colw + 8), y
        while yy < h - 70:
            d.line([x0, yy, x0 + int(colw * rnd.uniform(0.7, 1.0)), yy], fill=(120, 106, 86), width=5)
            yy += 17
    im.save(os.path.join(ASSETS, rel))
    return rel


def r_myth_newspaper(sc, pr, ch):
    d = "scenes/mc_docs/"
    scene_ops.apply_kit(sc, "newspaper_desk", keep_user_layers=False)
    dur = float(sc["duration"])
    keep = [l for l in sc["layers"] if l["id"] in ("k_table", "k_shadow_drift", "k_dust_far", "k_vignette")]
    head = (pr.get("headline") or pr.get("question") or "").strip().rstrip("?")
    paper = img("newspaper", "evidence", _paper_img(pr.get("masthead") or "Kabar Harian", head, pr.get("deck") or "Laporan yang tidak pernah dikonfirmasi")
                if head else d + "newspaper.png", (0.5, 0.46), 0.74, depth=0.6, rotation=-1.5, name="Koran ilustrasi (bukan arsip asli)")
    stamp = img("stamp", "overlay", d + "stamp_myth.png", (0.62, 0.53), 0.52, depth=0.6, name="Cap MITOS / FIKSI")
    c_q = ch[0]
    c_fake = ch[1] if len(ch) > 1 else ch[0]
    c_src = cue(ch, pr.get("cue_source"), len(ch) - 1)
    ts = c_fake["start"] + 0.15 if c_fake is not c_q else c_q["end"] - 0.2
    stamp["opacity"] = 0.0
    stamp["keyframes"] = [kf("opacity", 0.0, 1.0, ts, ts + 0.12), kf("scale", 1.45, 1.0, ts, ts + 0.22, "easeOutQuad")]
    T = []
    if pr.get("question"):
        T.append(fade_in(text("q", pr["question"], 0.5, 0.105, 0.06, color="#ffe6b8", font="serif", name="Pertanyaan"), c_q["start"] + 0.05, 0.35, dy=0.01))
    for i, k in enumerate(("source_1", "source_2")):
        if pr.get(k):
            T.append(fade_in(text("src%d" % (i + 1), pr[k], 0.5, 0.64 + 0.03 * i, 0.026, color="#3a2a1c", name="Sumber %d" % (i + 1)),
                             c_src["start"] + 0.2 + 0.15 * i))
    paper["keyframes"] = [kf("position", [0.5, 0.53], [0.5, 0.48], 0.0, 0.8, "easeOutQuint"), kf("rotation", -3.0, -1.5, 0.0, 0.9, "easeOutQuint"),
                          kf("scale", 1.0, 1.04, 0.8, dur, "easeInOutSine")]
    paper["motions"] = [_osc("paper_sway", "rotation", 0.35, 6.2, ramp=1.0, start=0.9)]
    sweep = img("lamp_sweep", "light", "placeholder/warm_glow.png", (0.2, 0.35), 1.4, depth=0.1, blend="screen", opacity=0.3, name="Cahaya lampu bergeser")
    sweep["keyframes"] = [kf("position", [0.2, 0.35], [0.8, 0.5], 0.0, dur, "easeInOutSine")]
    sweep["motions"] = flicker(0.05, 0.9)
    sc["layers"] = keep[:-1] + [paper, stamp, sweep] + keep[-1:] + T
    manual_camera(sc, [kf("zoom", 1.0, 1.06, 0.2, dur - 0.2, "easeInOutCubic"), kf("center", [0.5, 0.5], [0.53, 0.5], 0.2, dur - 0.2, "easeInOutCubic")])
    sc["staging"].update({"focal_point": "stamp", "visual_question": pr.get("question") or "Benarkah?"})


def r_log_page(sc, pr, ch):
    d = "scenes/mc_docs/"
    scene_ops.apply_kit(sc, "evidence_table_overhead", keep_user_layers=False)
    dur = float(sc["duration"])
    with open(os.path.join(ASSETS, "scenes", "mc_docs", "meta.json"), encoding="utf-8") as fh:
        meta = json.load(fh)["logbook"]
    keep = [l for l in sc["layers"] if l["id"] in ("k_table", "k_shadow_drift", "k_dust_far", "k_lamp_glow", "k_dust", "k_vignette")]
    pw, py = 0.92, 0.45
    ph_px = pw * W * meta["size"][1] / meta["size"][0]
    top = py * H - ph_px / 2
    r = meta["rows"]["25 Nov 1872"]
    row_y = (top + (r[1] + r[3]) / 2 * ph_px) / H
    page = img("logbook", "evidence", d + "logbook.png", (0.5, py), pw, depth=0.6, name="Buku log (rekonstruksi ilustrasi)")
    hl = img("log_highlight", "evidence", d + "log_highlight.png", (0.5, row_y), 0.84, depth=0.6, blend="multiply", name="Sorotan baris terakhir")
    c = cue(ch, pr.get("cue"), len(ch) - 1)
    th = c["start"] + 0.15
    hl["opacity"], hl["reveal"] = 0.0, 0.0
    hl["keyframes"] = [kf("opacity", 0.0, 1.0, th, th + 0.15), kf("reveal", 0.0, 1.0, th, th + 0.5, "easeOutCubic")]
    T = []
    if pr.get("label"):
        T.append(fade_in(text("lbl_last", pr["label"], 0.5, 0.10, 0.042, color="#ffe6b8", font="serif", name="Catatan terakhir"), c["start"] + 0.25, 0.4, dy=0.008))
    sc["layers"] = keep[:-1] + [page, hl] + keep[-1:] + T
    zc = min(row_y, 0.5)
    manual_camera(sc, [kf("zoom", 1.0, 1.12, 0.2, dur - 0.1, "easeInOutCubic"),
                       kf("center", [0.5, 0.5], [0.5, max(0.5 / 1.12, zc)], 0.2, dur - 0.1, "easeInOutCubic")])
    sc["staging"].update({"focal_point": "log_highlight", "visual_question": "Apa yang terakhir ditulis?"})


def _ending_set(sc):
    scene_ops.apply_entry(sc, "BACKGROUND_SHIP_DECK_EMPTY_003")
    cr = next((l for l in sc["layers"] if l["id"] == "k_davits"), None)
    if cr:
        cr.update({"name": "Dua penyangga sekoci kosong", "library_id": "lifeboat_cradle_empty"})
    dusk_side(sc)
    manual_camera(sc, breathing=False)


def r_silhouettes_to_empty(sc, pr, ch):
    """Main scene: the same deck, empty, with the closing line."""
    sc["layers"] = []
    _ending_set(sc)
    dur = float(sc["duration"])
    sc["transition_in"] = {"type": "match_cut", "duration": 0.0}
    if pr.get("text"):
        t = text("lbl_none", pr["text"], 0.5, 0.25, 0.05, font="serif", name="Teks penutup")
        fade_in(t, max(0.3, ch[0]["end"] - 0.55), 0.5, dy=0.008)
        sc["layers"].append(t)
    manual_camera(sc, [kf("zoom", 1.0, 1.05, 0.6, dur - 0.1, "easeInOutSine")], breathing=False)
    sc["staging"].update({"focal_point": "k_davits", "visual_question": "Ke mana mereka pergi?"})


# ------------------------------------------------------------------ generic shots (any story, any place)
def _places(pr, sc):
    from . import geomap
    out = [q for q in (geomap.place(p) for p in (pr.get("places") or [])) if q]
    if len(out) < 2:
        out = geomap.places_in(sc.get("narration", ""))
    return out


def _with_pill(t):
    pl = pill(t)
    ox = pl["position"][0] - t["position"][0]   # left/right aligned text: the pill sits off the text's anchor by this much
    pl["keyframes"] = [dict(k) for k in t["keyframes"] if k["property"] == "opacity"]
    for k in t["keyframes"]:
        if k["property"] == "position":
            pl["keyframes"].append(dict(k, **{f: [k[f][0] + ox, k[f][1]] for f in ("from", "to") if isinstance(k.get(f), list)}))
    pl["opacity"] = t.get("opacity", 1.0)
    return pl


def _named_at(ch, places, dur):
    """Time each place is spoken (its chunk), in order and at least 0.9 s apart."""
    times, last = [], 0.0
    n = len(places)
    for i, p in enumerate(places):
        fb = round(i * (len(ch) - 1) / max(1, n - 1))
        c = cue(ch, p.get("cue") or p["name"], fb)
        t = c["start"] + 0.3
        t = max(t, last + 0.9) if i else max(0.4, t)
        times.append(min(t, dur - 0.5))
        last = times[-1]
    return times


def _sail(layer, pts, t0, t1):
    """Position keyframes so the layer moves along pts (frame px) at constant speed from t0 to t1."""
    L = [0.0]
    for a, b in zip(pts, pts[1:]):
        L.append(L[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    tot = L[-1] or 1.0
    step = max(1, len(pts) // 60)
    idx = list(range(0, len(pts), step))
    if idx[-1] != len(pts) - 1:
        idx.append(len(pts) - 1)
    for a, b in zip(idx, idx[1:]):
        layer["keyframes"].append(kf("position", [pts[a][0] / W, pts[a][1] / H], [pts[b][0] / W, pts[b][1] / H],
                                     t0 + (t1 - t0) * L[a] / tot, t0 + (t1 - t0) * L[b] / tot, "linear"))
    layer["position"] = [pts[0][0] / W, pts[0][1] / H]


def _cut_at(pts, frac):
    """The first `frac` of a polyline (by length)."""
    L = [0.0]
    for a, b in zip(pts, pts[1:]):
        L.append(L[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    want = L[-1] * frac
    out = [pts[0]]
    for k in range(1, len(pts)):
        if L[k] >= want:
            u = (want - L[k - 1]) / max(1e-6, L[k] - L[k - 1])
            out.append((pts[k - 1][0] + (pts[k][0] - pts[k - 1][0]) * u, pts[k - 1][1] + (pts[k][1] - pts[k - 1][1]) * u))
            return out
        out.append(pts[k])
    return out


def r_route_geo(sc, pr, ch):
    """Real map (OSM) fitted to the places; markers appear as each place is named, a ship sails the sea route and draws
    its track behind it. Places after `reached` were never reached: the plan is dashed, the ship fades out on the way
    and a '?' marks where it was last known to be heading."""
    from . import geomap
    P = _places(pr, sc)
    dur = float(sc["duration"])
    m = geomap.build(P)
    reached = max(1, min(len(P), int(pr.get("reached") or len(P))))
    ending = bool(pr.get("ending"))
    nav = sc.get('motion_version') == 2 and (pr.get('vehicle') or 'ship') == 'ship'
    if nav and pr.get('reached') in (0,'0'):
        reached = 1
    stranded = bool(pr.get("stranded"))   # ran aground at the last reached place (it did not sail on and vanish)   # closing shot: the known voyage is replayed fast, the last leg is sailed slowly and lost
    times = [0.15 + 0.12 * i for i in range(len(P))] if ending else _named_at(ch, P, dur)
    if nav and not ending:
        from .motion_v2 import word_time
        for i, place in enumerate(P):
            at = word_time(ch, place.get('cue') or place['name'], (.1+.78*i/max(1,len(P)-1))*dur)
            times[i] = min(dur-.45, max(times[i-1]+.9 if i else .15, at))
    named = list(times)   # when each place is spoken (its label appears then)
    if not ending:
        times[0] = min(.4,times[0]) if nav else .4
    L = [img("map_base", "background", m.base, (0.5, 0.5), 1.0, depth=0.05, name="Peta (OpenStreetMap)")]
    tracks, ships, marks, T = [], [], [], []
    cam_pts = [(0.5, 0.5)]
    xs = [m.xy(p["lon"], p["lat"])[0] / W for p in P]
    follow = max(xs) - min(xs) > 0.4   # a wide route is too small in a 9:16 frame: the camera closes in and sails with the ship
    legs = len(P) - 1
    if nav:
        try:
            sea, symbol = geomap.voyage(m.proj, P, 86 / (1.8 if follow else 1.0))
        except geomap.NoPassage:
            # Peta selebar ini menutup selat sempit (mis. Inggris ke Arktik Kanada), atau dua tempat jatuh di titik
            # yang sama. Daripada video harian gagal atau kapal digambar menembus daratan: penanda tempat saja.
            follow, legs = False, 0
    ZC = 1.8 if follow else 1.0
    DM = 1.0 if follow else 0.05   # parallax depth of everything that belongs to the map: 1.0 = moves with the camera
    L[0]["depth"] = DM
    if nav:
        sc['coast_projection'] = [m.proj.lon_c,m.proj.m_c,m.proj.k,m.proj.cx,m.proj.cy]
    legs_t = []
    for i in range(legs):
        pts = sea[i] if nav else geomap.polyline_px(m, m.legs[i])
        t0 = times[i] + 0.25
        t1 = max(t0 + 1.0, times[i + 1] - 0.05)
        lost = i + 1 >= reached
        if nav and not ending and not lost:
            t1 = max(t0+.25, times[i+1])
        if ending and not lost:   # already known: drawn quickly
            t0, t1 = 0.1 + 0.25 * i, 0.35 + 0.25 * i
            if nav:
                t0,t1 = .25+dur*.48*i/(len(P)-1), .25+dur*.48*(i+1)/(len(P)-1)
        elif ending and lost:
            t0 = 0.2 + 0.25 * i + 0.4
        if lost:   # never arrived: the planned route dashed and faint, the ship sails a third of it and is gone
            if i == reached - 1:
                tp = times[i + 1] if stranded else times[i] + 0.4
                for k, (rel, c, wpx, s0) in enumerate(geomap.line_pieces(m.key, pts, color=(232, 220, 192), width=5, dashed=True, tag=("sea2_p%d_" if nav else "p%d_") % i)[0]):
                    l = img("plan_%d_%d" % (i, k), "evidence", rel, (c[0] / W, c[1] / H), wpx / W, depth=0.05, name="Rute rencana (tak pernah selesai)")
                    if nav:
                        l['depth'] = DM
                    l["opacity"] = 0.0
                    l["keyframes"] = [kf("opacity", 0.0, 0.6, tp, tp + 0.5)]
                    tracks.append(l)
                if stranded:   # the ship never sailed this leg: it stays aground at the last place
                    continue
                part = _cut_at(pts, 0.32)
                t1 = min(dur - 0.6, t0 + (max(2.6, dur * 0.42) if ending else 2.6))
                pts = part
            else:
                continue
        if nav:
            from .motion_v2 import route
            t1 = min(dur-.05, max(t0+.1, t1))
            t0 = min(t0, t1-.1)
            pieces = []
        else:
            pieces, total = geomap.line_pieces(m.key, pts, tag="t%d_" % i + ("x" if lost else ""))
        legs_t.append((t0, t1, pts))
        for k, (rel, c, wpx, s0) in enumerate(pieces):
            l = img("track_%d_%d" % (i, k), "evidence", rel, (c[0] / W, c[1] / H), wpx / W, depth=DM, name="Jejak pelayaran (ilustrasi)")
            ts = t0 + (t1 - t0) * s0 / max(1.0, total)
            l["opacity"] = 0.0
            l["keyframes"] = [kf("opacity", 0.0, 1.0, ts, ts + 0.12)]
            tracks.append(l)
        ship = img("ship_%d" % i, "subject", geomap.ship_icon(pts[-1][0] < pts[0][0]), (0.5, 0.5), (110 if follow else 120) / W, anchor=(0.5, 0.78),
                   depth=DM, name="Kapal (penanda)")
        ship["opacity"] = 0.0
        ship["keyframes"] = [kf("opacity", 0.0, 1.0, t0 - 0.15, t0 + 0.05)]
        if nav:
            kind = sc.get('story',{}).get('kind') or ship_kind(sc.get('narration',''))
            ship.update(route=route(pts, t0, t1), anchor=[.5,.5], asset=geomap.ship_icon(False, kind),
                        width=symbol/W, position=[pts[0][0]/W,pts[0][1]/H])
        else:
            _sail(ship, pts, t0, t1)
        if lost:
            ship["keyframes"].append(kf("opacity", 1.0, 0.0, t1 - 0.5, t1 + 0.3, "easeInQuad"))
            q = img("lost_mark", "evidence", geomap.marker("lost"), (pts[-1][0] / W, pts[-1][1] / H), 84 / W, depth=0.05,
                    name="Posisi terakhir tak diketahui")
            q["opacity"] = 0.0
            if nav:
                q['depth'] = DM
            q["keyframes"] = [kf("opacity", 0.0, 1.0, t1, t1 + 0.25), kf("scale", 1.6, 1.0, t1, t1 + 0.4, "easeOutBack")]
            q["motions"] = [{"type": "oscillate", "preset": "marker_pulse", "start": round(t1 + 0.5, 3), "intensity": 1.0, "ramp": 0.5,
                             "channels": [{"prop": "scale", "amp": 0.07, "period": 1.6, "phase": 0.0, "lag": 0.0}]}]
            marks.append(q)
        elif stranded and i + 2 == reached:   # arrives where it ran aground: lists over and stays
            ship["keyframes"].append(kf("rotation", 0.0, -14.0, t1, t1 + 0.6, "easeOutBack"))
        elif i + 2 < len(P):  # hand over to the next leg's ship at the stop
            ship["keyframes"].append(kf("opacity", 1.0, 0.0, times[i + 1] + 0.2, times[i + 1] + 0.35))
        ships.append(ship)
        cam_pts.append((pts[-1][0] / W, pts[-1][1] / H))
    placed, labs = [], []
    for i, p in enumerate(P):
        x, y = m.xy(p["lon"], p["lat"])
        kind = "aground" if stranded and i == reached - 1 else ("stop" if i < reached else "end")
        mk = img("place_%d" % i, "evidence", geomap.marker(kind), (x / W, y / H), 56 / W, depth=DM, name="Penanda " + p["name"])
        t = times[i]
        mk["opacity"] = 0.0
        mk["keyframes"] = [kf("opacity", 0.0, 1.0, t, t + 0.2), kf("scale", 1.7, 1.0, t, t + 0.35, "easeOutBack")]
        marks.append(mk)
        label = p.get("label") or (p["name"] + (" (tujuan)" if i >= reached and "(tujuan)" not in p["name"] else ""))
        below = y / H < 0.8   # under the marker: the ship and its track run above the waterline, so the label never covers them
        lw = (len(label) * 0.034 / ZC * 0.6 + 0.06) / 2
        lx = min(max(x / W, 0.02 + lw), 0.98 - lw)
        ly = y / H + (0.05 if below else -0.05)
        for _ in range(4):   # labels that would overlap are moved apart
            if not any(abs(ly - q[2]) < 0.04 and abs(lx - q[0]) < lw + q[1] for q in placed):
                break
            ly += 0.045
        placed.append((lx, lw, ly))
        if ending and follow and i >= reached:   # closing shot, camera close on the ship: the unreached port is off frame
            continue
        tn = named[i]
        if nav:
            tn = max(t,tn) + .04*(i%4)
            ly = max(.02,min(.98,ly))
        tl = label_img("lbl_place_%d" % i, label, lx, ly, 0.034 / ZC, depth=DM, name="Label " + p["name"])
        tl["opacity"] = 0.0
        tl["keyframes"] = [kf("opacity", 0.0, 1.0, tn + 0.1, tn + 0.55, "easeOutCubic"), kf("position", [lx, ly + 0.01], [lx, ly], tn + 0.1, tn + 0.6, "easeOutCubic")]
        labs.append(tl)
    if pr.get("title"):
        labs.append(fade_in(label_img("lbl_title", pr["title"], 0.5, 0.075, 0.036, depth=0.0, name="Judul peta"), 0.1, 0.6))
    T.append(fade_in(text("lbl_osm", "Peta: © kontributor OpenStreetMap (ODbL)", 0.5, 0.962, 0.019, color="#aab6c2", name="Atribusi OSM"), 0.1, 0.6))
    backs = []
    haze = img("map_haze", "atmosphere", "placeholder/fog_back.png", (0.5, 0.5), 2.0, depth=0.15, opacity=0.18, tile=True,
               name="Kabut tipis di atas laut")
    haze["motions"] = [{"type": "drift", "preset": "atmospheric_drift", "start": 0.0, "intensity": 0.6,
                        "channels": [{"prop": "offset_x", "velocity": 0.004}], "ramp": 0}]
    sc["layers"] = L + [haze] + tracks + marks + ships + labs + backs + T
    sc["background"] = {"dict_id": None, "kit": None, "description": "Peta rute dari data OpenStreetMap (ODbL)"}
    # camera follows the voyage a little (a quarter of the way toward each stop) and closes in slowly
    if follow and legs_t:   # the ship sits in the upper-middle of the frame, clear of the subtitle zone; the camera glides along its track
        def cc(pt):
            return [min(max(pt[0] / W, 0.5 / ZC), 1 - 0.5 / ZC), min(max(pt[1] / H + 0.07 / ZC, 0.5 / ZC), 1 - 0.5 / ZC)]
        keys = [kf("zoom", ZC, ZC * 1.05, 0.0, dur - 0.1, "easeInOutSine")]
        prev = cc(legs_t[0][2][0])
        keys.append(kf("center", prev, prev, 0.0, max(0.2, legs_t[0][0] - 0.4), "easeInOutSine"))
        for t0, t1, pts in legs_t:
            a, b = cc(pts[0]), cc(pts[-1])
            keys.append(kf("center", a, b, max(t0 - 0.4, 0.1), t1 + 0.2, "easeInOutSine"))
        sc["camera"] = {"preset": None, "style": "manual_route_follow", "intensity": 1.0, "keyframes": keys, "motions": []}
        sc["staging"].update({"focal_point": ships[0]["id"] if ships else "map_base", "visual_question": "Ke mana kapal ini berlayar?",
                              "primary_motion": "kamera mengikuti kapal di sepanjang rute"})
        if ending:
            lm = next((l for l in marks if l["id"] == "lost_mark"), None)
            last = next((l for l in marks if l["id"] == "place_%d" % (reached - 1)), None)
            _lost_ending(sc, pr, ch, dur, lm, tuple((lm or last)["position"]) if (lm or last) else (0.5, 0.5), DM)
        return
    keys, prev = [], (0.5, 0.5)
    for i, c in enumerate(cam_pts[1:]):
        tgt = (0.5 + 0.25 * (c[0] - 0.5), 0.5 + 0.25 * (c[1] - 0.5))
        s = times[i] + 0.25
        e = min(dur - 0.1, max(s + 1.0, (times[i + 1] if i + 1 < len(times) else dur) + 0.2))
        keys.append(kf("center", list(prev), list(tgt), s, e, "easeInOutSine"))
        prev = tgt
    keys.append(kf("zoom", 1.0, 1.1, 0.2, dur - 0.1, "easeInOutSine"))
    sc["camera"] = {"preset": None, "style": "manual_route_follow", "intensity": 1.0, "keyframes": keys, "motions": []}
    if ending:
        lm = next((l for l in marks if l["id"] == "lost_mark"), None)
        last = next((l for l in marks if l["id"] == "place_%d" % (reached - 1)), None)
        anchor = tuple((lm or last)["position"]) if (lm or last) else (0.5, 0.5)
        _lost_ending(sc, pr, ch, dur, lm, anchor, DM if follow else None)
        return
    sc["staging"].update({"focal_point": ships[0]["id"] if ships else "map_base", "visual_question": "Ke mana kapal ini berlayar?",
                          "primary_motion": "kapal bergerak mengikuti rute ilustrasi"})


def _lost_ending(sc, pr, ch, dur, lost_mark, anchor, follow_depth=None):
    """Closing shot on the map. The crew appear as small figures around the ship's last known place and fade out one by
    one (they were never found); then the '?' / LOST stamp, the closing text, the radio signal dropping."""
    from . import geomap
    t_lost = lost_mark["keyframes"][0]["start"] if lost_mark else dur * 0.62
    ax, ay = anchor
    n = max(0, min(12, int(pr.get("people") or 0)))
    people = []
    if n:
        t_in, t_out0 = 1.1, max(2.6, dur * 0.34)
        t_out1 = max(t_out0 + 1.0, t_lost - 0.2)
        for k in range(n):
            ang = -math.pi / 2 + 2 * math.pi * k / n
            r = 0.085 + 0.018 * (k % 2)
            x, y = ax + r * math.cos(ang) * 1.0, ay + r * math.sin(ang) * 0.5625
            l = img("crew_%d" % k, "evidence", geomap.person_icon(), (x, y), 44 / W, depth=follow_depth or 0.05, name="Awak (simbol, tak ditemukan)")
            ti = t_in + 0.08 * k
            to = t_out0 + (t_out1 - t_out0) * ((k * 7) % n) / n
            dx, dy = 0.025 * math.cos(ang), 0.025 * math.sin(ang) * 0.5625
            l["opacity"] = 0.0
            l["keyframes"] = [kf("opacity", 0.0, 1.0, ti, ti + 0.25), kf("scale", 1.6, 1.0, ti, ti + 0.35, "easeOutBack"),
                              kf("opacity", 1.0, 0.0, to, to + 0.6, "easeInQuad"), kf("position", [x, y], [x + dx, y + dy], to, to + 0.6, "easeInQuad")]
            l["motions"] = [_osc("crew_bob", "y", 0.0015, 2.3 + 0.17 * k, phase=0.1 * k, ramp=0.3)]
            people.append(l)
    q = None
    if not lost_mark:
        q = img("lost_mark", "evidence", geomap.marker("lost"), (ax + 0.07, ay - 0.04), 84 / W, depth=follow_depth or 0.05, name="Ke mana awaknya?")
        q["opacity"] = 0.0
        q["keyframes"] = [kf("opacity", 0.0, 1.0, t_lost, t_lost + 0.25), kf("scale", 1.6, 1.0, t_lost, t_lost + 0.4, "easeOutBack")]
        q["motions"] = [_osc("marker_pulse", "scale", 0.07, 1.6, ramp=0.5, start=t_lost + 0.5)]
    sx = 0.3 if ax > 0.5 else 0.7   # on the other side of the last place, clear of its labels
    st = img("stamp_lost", "overlay", _stamp("LOST"), (0.5, 0.62) if follow_depth else (sx, min(0.66, max(0.3, ay - 0.1))), 0.52, depth=0.0 if follow_depth else 0.05,
             rotation=-7.0, name="Cap LOST")
    st["opacity"] = 0.0
    ts = min(dur - 0.7, t_lost + 0.5)
    st["keyframes"] = [kf("opacity", 0.0, 1.0, ts, ts + 0.1), kf("scale", 1.5, 1.0, ts, ts + 0.22, "easeOutQuad")]
    sc["layers"] = [l for l in sc["layers"] if l["id"] not in ("lbl_title", "lbl_illus", "lbl_note")]
    T = []
    if pr.get("text"):
        c = cue(ch, pr.get("cue"), 0)
        T.append(fade_in(text("lbl_close", pr["text"], 0.5, 0.09, 0.044, font="serif", name="Teks penutup"), max(0.3, c["start"] + 0.2), 0.6, dy=0.008))
    T.append(fade_in(text("lbl_note", "Posisi awak tidak diketahui" if n else "Posisi hilang tidak diketahui",
                          0.5, 0.15, 0.032, color="#ffd27a", name="Keterangan"), 0.4))
    if n:
        T.append(fade_in(text("lbl_people", pr.get("people_label") or "%d awak · tak pernah ditemukan" % int(pr["people"]), 0.5, 0.23, 0.034,
                              color="#ffd9a0", name="Awak hilang"), max(t_in + 0.6, t_out0 - 0.6)))
    sc["layers"] += people + ([q] if q else []) + [st] + [_with_pill(t) for t in T if t["id"] in ("lbl_close", "lbl_people", "lbl_note")] + T
    if not follow_depth:   # (on a map the camera already follows the ship: it stays on the last known place)
        sc["camera"] = {"preset": None, "style": "manual_lost_map", "intensity": 1.0, "motions": [],
                        "keyframes": [kf("zoom", 1.0, min(1.25, 1.0 + 0.035 * dur), 0.2, dur - 0.1, "easeInOutSine"),
                                      kf("center", [0.5, 0.5], [0.5 + 0.5 * (ax - 0.5), 0.5 + 0.5 * (ay - 0.5)], 0.2, dur - 0.1, "easeInOutSine")]}
    sc["sound_effects"] = [{"sound_id": "radio_signal_lost", "start": round(max(0.0, t_lost - 0.6), 2), "volume": 0.4, "role": "primary"},
                           {"sound_id": "impact_low_hit", "start": round(ts, 2), "volume": 0.5, "role": "primary"}]
    sc["staging"].update({"focal_point": "stamp_lost", "visual_question": "Ke mana mereka pergi?",
                          "note": "posisi hilang / posisi awak tidak diketahui; ikon orang simbolis"})


def r_theory_map(sc, pr, ch):
    """A theory about what happened on the voyage, drawn on the same map as hypotheses (dashed, '?', 'dugaan'):
    where the crew may have left the ship (a lifeboat rows away), then the empty ship steered onto the shoal;
    'BELUM PASTI' lands when the narration says it was never confirmed."""
    from . import geomap
    P = _places(pr, sc)
    dur = float(sc["duration"])
    if len(P) < 2:
        return r_war_theory(sc, pr, ch) if any(w in sc.get("narration", "").lower() for w in WAR_WORDS) else None
    reached = max(2, min(len(P), int(pr.get("reached") or len(P))))
    P = P[reached - 2:reached]   # close-up on the leg where it happened
    reached = 2
    m = geomap.build(P, box=(0.62, 0.36), min_span=1.4)
    pts = geomap.polyline_px(m, m.legs[0])
    if sc.get('motion_version') == 2:
        legs, symbol = geomap.voyage(m.proj,P,86)
        pts = legs[0]
        sc['coast_projection'] = [m.proj.lon_c,m.proj.m_c,m.proj.k,m.proj.cx,m.proj.cy]
    known = _cut_at(pts, 0.45)
    rest = list(reversed(_cut_at(list(reversed(pts)), 0.55)))
    ab = known[-1]
    tgt = pts[-1]
    c1 = cue(ch, pr.get("cue_1") or "meninggalkan", 0)
    c2 = cue(ch, pr.get("cue_2") or "beting", min(1, len(ch) - 1))
    c3 = cue(ch, pr.get("cue_no") or "tidak memastikan", len(ch) - 1)
    t1 = max(0.6, c1["start"] + 0.1)
    t2 = max(t1 + 2.2, c2["start"])
    t3 = min(dur - 0.8, max(t2 + 2.0, c3["start"] + 0.2))
    L = [img("map_base", "background", m.base, (0.5, 0.5), 1.0, depth=0.05, name="Peta (OpenStreetMap)")]
    haze = img("map_haze", "atmosphere", "placeholder/fog_back.png", (0.5, 0.5), 2.0, depth=0.15, opacity=0.2, tile=True, name="Kabut tipis")
    haze["motions"] = [{"type": "drift", "preset": "atmospheric_drift", "start": 0.0, "intensity": 0.6,
                        "channels": [{"prop": "offset_x", "velocity": 0.004}], "ramp": 0}]
    lay = [haze]
    tag = ('sea2_tk%d_' if sc.get('motion_version')==2 else 'tk%d_') % reached
    for k, (rel, c, wpx, s0) in enumerate(geomap.line_pieces(m.key, known, tag=tag)[0]):   # the known part of the voyage
        l = img("known_%d" % k, "evidence", rel, (c[0] / W, c[1] / H), wpx / W, depth=0.05, name="Rute yang diketahui")
        l["opacity"] = 0.0
        l["keyframes"] = [kf("opacity", 0.0, 1.0, 0.2, 0.6)]
        lay.append(l)
    pieces, total = geomap.line_pieces(m.key, rest, color=(224, 83, 58), width=5, dashed=True, tag="th%d_" % reached)
    for k, (rel, c, wpx, s0) in enumerate(pieces):   # the hypothesis: dashed red
        l = img("guess_%d" % k, "evidence", rel, (c[0] / W, c[1] / H), wpx / W, depth=0.05, name="Dugaan: kapal diarahkan ke beting")
        ts = t2 + 1.6 * s0 / max(1.0, total)
        l["opacity"] = 0.0
        l["keyframes"] = [kf("opacity", 0.0, 1.0, ts, ts + 0.12)]
        lay.append(l)
    for i, p in enumerate(P[:reached]):
        x, y = m.xy(p["lon"], p["lat"])
        mk = img("place_%d" % i, "evidence", geomap.marker("stop"), (x / W, y / H), 50 / W, depth=0.05, name="Penanda " + p["name"])
        mk["opacity"] = 0.0
        mk["keyframes"] = [kf("opacity", 0.0, 1.0, 0.2, 0.5)]
        lay.append(mk)
    ship = img("ship", "subject", geomap.ship_icon(tgt[0] < ab[0]), (ab[0] / W, ab[1] / H), 120 / W, anchor=(0.5, 0.78), depth=0.05,
               name="Kapal (penanda)")
    ship["opacity"] = 0.0
    ship["keyframes"] = [kf("opacity", 0.0, 1.0, 0.3, 0.6)]
    if sc.get('motion_version') == 2:
        from .motion_v2 import route
        lay = [l for l in lay if not l['id'].startswith('guess_')]
        ship.update(route=dict(route(rest,t2,t2+1.6), hypothesis=True), anchor=[.5,.5], width=symbol/W,
                    asset=geomap.ship_icon(False,sc.get('story',{}).get('kind') or ship_kind(sc.get('narration',''))))
    else:
        _sail(ship, rest, t2, t2 + 1.6)
    ship["keyframes"].append(kf("rotation", 0.0, -14.0, t2 + 1.6, t2 + 2.2, "easeOutBack"))
    zone = img("abandon_zone", "evidence", geomap.marker("lost"), (ab[0] / W, ab[1] / H + 0.03), 84 / W, depth=0.05, name="Di sini awak pergi? (dugaan)")
    zone["opacity"] = 0.0
    zone["keyframes"] = [kf("opacity", 0.0, 1.0, t1, t1 + 0.25), kf("scale", 1.6, 1.0, t1, t1 + 0.4, "easeOutBack")]
    boat = img("lifeboat", "subject", geomap.lifeboat_icon(), (ab[0] / W, ab[1] / H + 0.01), 70 / W, depth=0.05, name="Sekoci awak (dugaan)")
    away = -0.11 if ab[0] > W * 0.35 else 0.11
    boat["opacity"] = 0.0
    boat["keyframes"] = [kf("opacity", 0.0, 1.0, t1 + 0.3, t1 + 0.6),
                         kf("position", [ab[0] / W, ab[1] / H + 0.01], [ab[0] / W + away, ab[1] / H + 0.05], t1 + 0.3, t1 + 2.4, "easeInOutSine"),
                         kf("opacity", 1.0, 0.0, t1 + 1.8, t1 + 2.6, "easeInQuad")]
    boat["motions"] = [_osc("boat_bob", "rotation", 4.0, 1.4, ramp=0.3)]
    gx, gy = tgt
    ag = img("aground", "evidence", geomap.marker("aground"), (gx / W, gy / H), 60 / W, depth=0.05, name="Kandas (dugaan urutan)")
    ag["opacity"] = 0.0
    ag["keyframes"] = [kf("opacity", 0.0, 1.0, t2 + 1.6, t2 + 1.85), kf("scale", 1.7, 1.0, t2 + 1.6, t2 + 2.0, "easeOutBack")]
    stp = img("stamp_unsure", "overlay", props_stamp("BELUM PASTI"), (0.5, 0.62 if gy / H < 0.5 else 0.3), 0.7, depth=0.05, rotation=-6.0,
              name="Cap BELUM PASTI")
    stp["opacity"] = 0.0
    stp["keyframes"] = [kf("opacity", 0.0, 1.0, t3, t3 + 0.1), kf("scale", 1.5, 1.0, t3, t3 + 0.22, "easeOutQuad")]
    T = []
    if pr.get("label"):
        T.append(fade_in(text("lbl_theory", pr["label"], 0.5, 0.115, 0.044, font="serif", name="Judul teori"), 0.3, 0.6, dy=0.008))
    T.append(fade_in(text("lbl_g1", pr.get("text_1") or "Awak meninggalkan kapal?", ab[0] / W + 0.05, ab[1] / H + 0.075, 0.03,
                          color="#ffd9a0", align="left" if ab[0] < W * 0.55 else "right", name="Dugaan 1"), t1 + 0.2))
    T.append(fade_in(text("lbl_g2", pr.get("text_2") or "Diarahkan ke beting?", gx / W - 0.05, gy / H - 0.055, 0.03,
                          color="#ffb3a1", align="right" if gx > W * 0.45 else "left", name="Dugaan 2"), t2 + 1.7))
    T.append(fade_in(text("lbl_osm", "Peta: © kontributor OpenStreetMap (ODbL)", 0.5, 0.962, 0.019, color="#aab6c2",
                          name="Atribusi OSM"), 0.1, 0.6))
    for t in T:   # keep the guess labels inside the frame
        x, y = t["position"]
        t["position"] = [min(0.95, max(0.05, x)), y]
        for k in t["keyframes"]:
            if k["property"] == "position":
                k["from"], k["to"] = [t["position"][0], k["from"][1]], [t["position"][0], k["to"][1]]
    backs = [_with_pill(t) for t in T if t["id"] in ("lbl_theory", "lbl_g1", "lbl_g2")]
    sc["layers"] = L + lay + [zone, boat, ag, ship, stp] + backs + T
    sc["background"] = {"dict_id": None, "kit": None, "description": "Peta dugaan dari data OpenStreetMap (ODbL)"}
    cx, cy = (ab[0] + gx) / 2 / W, (ab[1] + gy) / 2 / H
    sc["camera"] = {"preset": None, "style": "manual_theory_map", "intensity": 1.0, "motions": [],
                    "keyframes": [kf("zoom", 1.0, min(1.2, 1.0 + 0.03 * dur), 0.2, dur - 0.1, "easeInOutSine"),
                                  kf("center", [0.5, 0.5], [0.5 + 0.5 * (cx - 0.5), 0.5 + 0.5 * (cy - 0.5)], 0.2, dur - 0.1, "easeInOutSine")]}
    sc["grade"] = {"saturation": 0.8, "tint": "#3a2a2a", "tint_opacity": 0.08}
    sc["sound_effects"] = [{"sound_id": "ocean_hull_lap", "start": round(t1 + 0.3, 2), "volume": 0.3, "role": "secondary"},
                           {"sound_id": "impact_low_hit", "start": round(t2 + 1.6, 2), "volume": 0.45, "role": "primary"},
                           {"sound_id": "impact_low_hit", "start": round(t3, 2), "volume": 0.35, "role": "primary"}]
    sc["ambience"] = [{"sound_id": "tension_pulse", "volume": 0.18}, {"sound_id": "ocean_calm_night", "volume": 0.15}]
    sc["staging"].update({"focal_point": "ship", "visual_question": "Apa yang terjadi lebih dulu?",
                          "primary_motion": "sekoci menjauh, lalu kapal kosong bergerak ke beting (dugaan)",
                          "note": "dugaan Kapten Ballance; urutan tidak dipastikan penyelidikan"})


DIVE_SPANS = (26.0, 14.0, 7.5, 4.0, 2.0)   # degrees shown by each map level of the dive (wide ocean -> the spot)


def _target_place(pr, sc, route_places=None, reached=None):
    from . import geomap
    if pr.get("place"):
        q = geomap.place(pr["place"])
        if q:
            return q
    P = _places(pr, sc)
    if not P:
        P = geomap.places_in(sc.get("narration", ""))
    if P:
        return P[0]
    if route_places:
        k = max(1, min(len(route_places), int(reached or len(route_places)))) - 1
        return geomap.place(route_places[k])
    return None


def r_place_map(sc, pr, ch):
    """One place on the real map: the camera dives from the open ocean to the spot (map levels cross-fading while they
    grow), then what happened there plays on the map: the ship found / aground, a rescue boat held off by the waves and
    finally reaching it, or the wreck removed. Date chip + place label; a footage / AI picture may follow for a few seconds."""
    from . import geomap
    dur = float(sc["duration"])
    tp = _target_place(pr, sc, pr.get("route_places"), pr.get("route_reached"))
    if not tp:
        return r_title_fog(sc, pr, ch) if pr.get("title") else None
    # one close map, no dive (a multi-level zoom made people dizzy)
    m = geomap.build([tp], sea_route=False, min_span=DIVE_SPANS[-1])
    x, y = m.xy(tp["lon"], tp["lat"])
    fx, fy = x / W, y / H
    L = [img("map_base", "background", m.base, (0.5, 0.5), 1.0, depth=0.05, name="Peta (OpenStreetMap)")]
    t_land = 0.5
    haze = img("map_haze", "atmosphere", "placeholder/fog_back.png", (0.5, 0.5), 2.0, depth=0.15, opacity=0.2, tile=True, name="Kabut tipis di atas laut")
    haze["motions"] = [{"type": "drift", "preset": "atmospheric_drift", "start": 0.0, "intensity": 0.6,
                        "channels": [{"prop": "offset_x", "velocity": 0.005}], "ramp": 0}]
    ev = pr.get("event") or "found"
    lay = [haze]
    ring = img("spot", "evidence", geomap.marker("aground" if ev in ("aground", "approach", "removed") else "stop"), (fx, fy + 0.012), 64 / W,
               depth=0.05, name="Lokasi " + tp["name"])
    ring["opacity"] = 0.0
    ring["keyframes"] = [kf("opacity", 0.0, 1.0, t_land, t_land + 0.2), kf("scale", 1.8, 1.0, t_land, t_land + 0.4, "easeOutBack")]
    ring["motions"] = [_osc("marker_pulse", "scale", 0.06, 1.8, ramp=0.5, start=t_land + 0.5)]
    ship = img("ship", "subject", geomap.ship_icon(False), (fx, fy), 150 / W, anchor=(0.5, 0.8), depth=0.05, name="Kapal (penanda)")
    if sc.get('motion_version') == 2:
        ship.update(asset=geomap.ship_icon(False,sc.get('story',{}).get('kind') or ship_kind(sc.get('narration',''))), width=90/W,anchor=[.5,.5])
    ship["opacity"] = 0.0
    ship["keyframes"] = [kf("opacity", 0.0, 1.0, t_land + 0.1, t_land + 0.4)]
    if ev in ("aground", "approach", "removed"):
        ship["keyframes"].append(kf("rotation", 0.0, -14.0, t_land + 0.2, t_land + 0.8, "easeOutBack"))
        ship["rotation"] = -14.0
    ship["motions"] = [_osc("ship_rock", "rotation", 1.5, 2.6, ramp=0.5, start=t_land + 0.8)]
    lay += [ring, ship]
    safe = sc.get('motion_version') == 2
    if safe:
        port, approach = geomap.anchorage(m.proj,x,y)
        if port:
            ship['position'] = [port[0]/W,port[1]/H]
        else:
            lay.remove(ship)
    T = []
    c1 = cue(ch, pr.get("cue_1"), 0)
    c2 = cue(ch, pr.get("cue_2"), len(ch) - 1)
    t1 = max(t_land + 0.3, c1["start"] + 0.1)
    t2 = max(t1 + (1.5 if ev == "approach" else 1.0), c2["start"] + 0.1)
    if ev == "approach":   # rescue boat: held off by the waves, then reaches the ship
        bx, by = fx - 0.2, fy + 0.07
        boat = img("rescue_boat", "subject", geomap.lifeboat_icon(), (bx, by), 90 / W, depth=0.05, name="Perahu tim penyelamat")
        boat["opacity"] = 0.0
        boat["keyframes"] = [kf("opacity", 0.0, 1.0, t_land + 0.3, t_land + 0.7),
                             kf("position", [bx, by], [bx + 0.04, by - 0.01], t_land + 0.3, t2 - 0.3, "easeInOutSine"),
                             kf("position", [bx + 0.04, by - 0.01], [fx - 0.05, fy + 0.02], t2 - 0.3, t2 + 1.4, "easeInOutCubic")]
        boat["motions"] = [_osc("boat_pitch", "rotation", 7.0, 1.1, ramp=0.3), _osc("boat_heave", "y", 0.004, 1.3, phase=0.2, ramp=0.3)]
        if safe and approach:
            sx,sy = approach[0]/W,approach[1]/H
            tx,ty = ship['position']
            boat['keyframes'] = boat['keyframes'][:1]+[kf('position',[sx,sy],[sx*.42+tx*.58,sy*.42+ty*.58],t_land+.3,min(dur,t2+1.4))]
        # (no wave texture on the map: the side-view waves sat over the land too and ended in a hard edge mid frame)
        lay = lay + ([boat] if not safe or approach else [])
    if ev == "removed":   # the wreck is cleared away: a flash, the ship sinks out of the map
        flash = img("flash", "light", "placeholder/warm_glow.png", (fx, fy - 0.01), 0.45, depth=0.05, blend="screen", opacity=0.0, name="Kilatan")
        flash["keyframes"] = [kf("opacity", 0.0, 1.0, t2, t2 + 0.08, "easeOutQuad"), kf("opacity", 1.0, 0.0, t2 + 0.1, t2 + 1.2, "easeOutCubic")]
        ship["keyframes"] += [kf("opacity", 1.0, 0.0, t2 + 0.1, t2 + 1.4, "easeInQuad"), kf("position", [fx, fy], [fx, fy + 0.025], t2 + 0.1, t2 + 1.4, "easeInQuad")]
        lay.append(flash)
        if safe:
            ship['keyframes'].pop()  # fade in place; a downward screen offset may cross the shore
    for k, c, tt in (("label_1", c1, t1), ("label_2", c2, t2)):
        if pr.get(k):
            T.append(fade_in(text("lbl_ev_" + k[-1], pr[k], 0.5, 0.235 + (0.05 if k == "label_2" else 0.0), 0.034, color="#ffd9a0",
                                  name="Keterangan " + k[-1]), tt))
    if pr.get("title"):
        T.append(fade_in(text("title", pr["title"], 0.5, 0.105, 0.074, font="serif", tracking=0.06, name="Judul"), t_land, 0.9, dy=0.01))
        if pr.get("subtitle"):
            T.append(fade_in(text("subtitle_place", pr["subtitle"], 0.5, 0.165, 0.034, color="#c9d3dc", font="serif", name="Keterangan"), t_land + 0.4, 0.8))
    elif pr.get("date"):
        T.append(fade_in(text("lbl_date", pr["date"], 0.5, 0.12, 0.04, color="#f2c46b", font="serif", tracking=0.04, name="Tanggal"), 0.3, 0.6, dy=0.008))
    right = fx < 0.6
    lab = pr.get("label") or tp["name"]
    lw = len(lab) * 0.034 * 0.6 + 0.04   # rough text width (+ pill padding) as a fraction of the frame
    lx = min(fx + 0.07, 0.97 - lw) if right else max(fx - 0.07, 0.03 + lw)   # keep the name inside the frame
    T.append(fade_in(text("lbl_spot", lab, lx, fy - 0.045, 0.034,
                          align="left" if right else "right", name="Nama tempat"), t_land + 0.2))
    T.append(fade_in(text("lbl_osm", "Peta: © kontributor OpenStreetMap (ODbL)", 0.5, 0.962, 0.019, color="#aab6c2", name="Atribusi OSM"), 0.1, 0.6))
    backs = [_with_pill(t) for t in T if t["id"] in ("lbl_spot", "lbl_date", "lbl_ev_1", "lbl_ev_2")]
    sc["layers"] = L + lay + backs + T
    sc["background"] = {"dict_id": None, "kit": None, "description": "Peta lokasi dari data OpenStreetMap (ODbL)"}
    # a picture fits where the map is not telling something: between the landing and the event, or after the event
    t_ev = t2 if (ev in ("approach", "removed") or pr.get("label_2")) else dur
    slots = [(t_land + 0.6, t_ev - 0.4), (t_ev + 1.6, dur - 0.4)]
    ok = [(a, min(b, a + 3.5)) for a, b in slots if b - a >= 2.4]
    sc["picture_slot"] = list(ok[0]) if ok else None
    zc = [0.5 + 0.4 * (fx - 0.5), 0.5 + 0.4 * (fy - 0.5)]
    sc["camera"] = {"preset": None, "style": "manual_place_map", "intensity": 1.0, "motions": [],
                    "keyframes": [kf("zoom", 1.0, min(1.12, 1.0 + 0.03 * max(1.0, dur - t_land)), t_land, dur - 0.1, "easeInOutSine"),
                                  kf("center", [0.5, 0.5], zc, t_land, dur - 0.1, "easeInOutSine")]}
    sfx = [{"sound_id": "impact_low_hit", "start": round(t_land, 2), "volume": 0.4, "role": "primary"}]
    if ev == "approach":
        sfx.append({"sound_id": "ocean_hull_lap", "start": round(t_land, 2), "volume": 0.35, "role": "secondary"})
    if ev == "removed":
        sfx.append({"sound_id": "thunder_distant", "start": round(t2, 2), "volume": 0.45, "role": "primary"})
    sc["sound_effects"] = sfx
    sc["staging"].update({"focal_point": "ship", "visual_question": "Di mana ini terjadi?",
                          "primary_motion": "peristiwa di lokasi itu dimainkan di peta"})


def _ai_full(sc):
    n = (sc.get("image") or {}).get("name")
    if not n or (sc.get("image") or {}).get("source") != "ai":
        return None
    rel = "scenes/collage/" + n + "_full.png"
    if os.path.exists(os.path.join(ASSETS, rel)):
        from . import ai_images
        ai_images.fit_frame(os.path.join(ASSETS, rel))   # always the whole 9:16 frame (Dec 18)
        return rel
    rel = "scenes/collage/" + n + ".png"
    return rel if os.path.exists(os.path.join(ASSETS, rel)) else None


def _band(rel, y0, y1, tag):
    """The same picture with only a horizontal band kept (soft edges): moved on its own it brings that part to life
    (water heaving under the hull) while the rest stays put."""
    from PIL import Image
    out = rel.replace(".png", "_%s.png" % tag)
    full = os.path.join(ASSETS, out)
    if not os.path.exists(full):
        im = Image.open(os.path.join(ASSETS, rel)).convert("RGBA")
        w, h = im.size
        a = Image.new("L", (1, h))
        for y in range(h):
            u = y / h
            v = 0.0 if u < y0 else 1.0 if u > y0 + 0.05 and u < y1 - 0.02 else (u - y0) / 0.05 if u <= y0 + 0.05 else max(0.0, (y1 - u) / 0.02)
            a.putpixel((0, y), int(255 * max(0.0, min(1.0, v))))
        im.putalpha(a.resize((w, h)))
        im.save(full)
    return out


def r_ai_scene(sc, pr, ch):
    """The scene's AI picture taken apart and animated (benchmark: the picture itself, brought to life): full screen,
    a slow push, the water band below the hull heaving on its own, weather over it (rain, drifting fog, a far
    lightning flash) or the event of the scene (the wreck cleared: flash, smoke rising, the picture going dark).
    Until the picture exists (before 'Buat gambar') the fog opening stands in."""
    rel = _ai_full(sc)
    if not rel:
        return r_title_fog(sc, pr, ch)
    dur = float(sc["duration"])
    fx = pr.get("fx") or "calm"
    base = img("as_full", "background", rel, (0.5, 0.5), 1.0, depth=0.05, name="Ilustrasi AI (layar penuh)")
    push = [kf("scale", 1.04, 1.12, 0.0, dur, "easeInOutSine"), kf("position", [0.51, 0.5], [0.49, 0.5], 0.0, dur, "easeInOutSine")]
    base["keyframes"] = list(push)
    L = [base]
    if pr.get("water", True):
        wb = img("as_water", "midground", _band(rel, 0.76, 1.0, "water"), (0.5, 0.5), 1.0, depth=0.2, name="Air di bawah kapal (bergerak sendiri)")
        wb["keyframes"] = list(push)
        wb["motions"] = [_osc("water_heave", "y", 0.0035, 3.1, ramp=0.4), _osc("water_sway", "x", 0.002, 4.7, phase=0.3, ramp=0.4)]
        L.append(wb)
    fog = img("as_fog", "atmosphere", "placeholder/fog_back.png", (0.5, 0.62), 2.2, depth=0.3, tile=True, opacity=0.32, name="Kabut melintas")
    fog["motions"] = [{"type": "drift", "preset": "atmospheric_drift", "start": 0.0, "intensity": 1.0,
                       "channels": [{"prop": "offset_x", "velocity": 0.012}], "ramp": 0}, _osc("breathing_fog", "opacity", 0.08, 7.0)]
    L.append(fog)
    sfx = []
    if fx == "storm":
        rain = img("as_rain", "atmosphere", "placeholder/rain_streaks.png", (0.5, 0.5), 1.3, depth=0.8, tile=True, opacity=0.28, name="Hujan")
        rain["motions"] = [{"type": "drift", "preset": "rain_fall", "start": 0.0, "intensity": 1.0,
                            "channels": [{"prop": "offset_x", "velocity": -0.05}], "ramp": 0}, _osc("rain_flicker", "opacity", 0.06, 0.35)]
        L.append(rain)
        for k, t in enumerate((1.6, dur * 0.62)):
            if t < dur - 0.6:
                fl = img("as_lightning_%d" % k, "light", "placeholder/moon_glow.png", (0.3 + 0.4 * k, 0.18), 1.6, depth=0.05, blend="screen",
                         opacity=0.0, name="Kilat jauh")
                fl["keyframes"] = [kf("opacity", 0.0, 0.85, t, t + 0.05, "easeOutQuad"), kf("opacity", 0.85, 0.1, t + 0.06, t + 0.14),
                                   kf("opacity", 0.1, 0.6, t + 0.2, t + 0.24), kf("opacity", 0.6, 0.0, t + 0.26, t + 0.9, "easeOutCubic")]
                L.append(fl)
                sfx.append({"sound_id": "thunder_distant", "start": round(t + 0.25, 2), "volume": 0.4, "role": "secondary"})
    T = []
    if pr.get("event") == "removed":
        c = cue(ch, pr.get("cue") or "disingkirkan", 0)
        te = c["start"] + 0.2
        flash = img("as_flash", "light", "placeholder/warm_glow.png", (0.55, 0.62), 1.3, depth=0.05, blend="screen", opacity=0.0, name="Kilatan")
        flash["keyframes"] = [kf("opacity", 0.0, 1.0, te, te + 0.06, "easeOutQuad"), kf("opacity", 1.0, 0.0, te + 0.1, te + 1.4, "easeOutCubic")]
        smoke = img("as_smoke", "atmosphere", "placeholder/fog_front.png", (0.5, 0.66), 1.8, depth=0.3, tile=True, opacity=0.0,
                    name="Asap menyebar dari bangkai")
        smoke["keyframes"] = [kf("opacity", 0.0, 0.85, te + 0.1, te + 1.6, "easeOutCubic"),
                              kf("position", [0.5, 0.68], [0.5, 0.5], te + 0.1, dur, "easeOutSine"), kf("scale", 0.8, 1.5, te + 0.1, dur, "easeOutSine")]
        smoke["motions"] = [{"type": "drift", "preset": "smoke_drift", "start": 0.0, "intensity": 1.0,
                             "channels": [{"prop": "offset_x", "velocity": 0.02}], "ramp": 0}]
        smoke2 = img("as_smoke_2", "atmosphere", "placeholder/fog_back.png", (0.5, 0.58), 2.0, depth=0.3, tile=True, opacity=0.0,
                     name="Asap tipis di atas")
        smoke2["keyframes"] = [kf("opacity", 0.0, 0.6, te + 0.6, te + 2.4, "easeOutCubic"), kf("position", [0.5, 0.6], [0.5, 0.36], te + 0.6, dur, "easeOutSine")]
        smoke2["motions"] = [{"type": "drift", "preset": "smoke_drift", "start": 0.0, "intensity": 1.0,
                              "channels": [{"prop": "offset_x", "velocity": -0.012}], "ramp": 0}]
        dim = img("as_dim", "overlay", "scenes/collage/dim.png", (0.5, 0.5), 1.3, depth=0.0, opacity=0.0, name="Gelap setelah bangkai hilang")
        dim["keyframes"] = [kf("opacity", 0.0, 0.35, te + 2.0, min(dur - 0.1, te + 4.5), "easeInOutSine")]
        L += [smoke, smoke2, flash, dim]
        sfx += [{"sound_id": "impact_low_hit", "start": round(te, 2), "volume": 0.5, "role": "primary"},
                {"sound_id": "thunder_distant", "start": round(te + 0.05, 2), "volume": 0.45, "role": "primary"}]
        if pr.get("label"):
            T.append(fade_in(text("as_label", pr["label"], 0.5, 0.12, 0.044, color="#ffd9a0", font="serif", name="Keterangan"), te + 0.4, dy=0.008))
    elif pr.get("label"):
        c = cue(ch, pr.get("cue"), 0)
        ly = 0.235 if pr.get("title") else 0.12   # under title + subtitle when the scene has them (they sit at 0.105 / 0.165)
        T.append(fade_in(text("as_label", pr["label"], 0.5, ly, 0.044, color="#ffd9a0", font="serif", name="Keterangan"), c["start"] + 0.3, dy=0.008))
    if pr.get("title"):
        lead = ch[0]["start"] if ch else 0.3
        T.append(fade_in(text("title", pr["title"], 0.5, 0.105, 0.074, font="serif", tracking=0.06, name="Judul"), max(1.0, lead + 0.8), 0.9, dy=0.01))
        if pr.get("subtitle"):
            T.append(fade_in(text("subtitle_place", pr["subtitle"], 0.5, 0.165, 0.034, color="#c9d3dc", font="serif", name="Keterangan"),
                             max(1.5, lead + 1.3), 0.8, dy=0.008))
    grain = img("as_grain", "atmosphere", "placeholder/film_grain.png", (0.5, 0.5), 1.0, depth=0.9, tile=True, opacity=0.12, name="Butir film")
    grain["motions"] = [{"type": "drift", "preset": "grain", "start": 0.0, "intensity": 1.0, "channels": [{"prop": "offset_x", "velocity": 0.4}], "ramp": 0}]
    vig = img("k_vignette", "overlay", "placeholder/vignette.png", (0.5, 0.5), 1.0, depth=0.0, blend="multiply", opacity=0.75)
    backs = [_with_pill(t) for t in T if t["id"] == "as_label"]
    sc["layers"] = L + [grain, vig] + backs + T
    sc["grade"] = {"saturation": 0.0, "tint": None, "tint_opacity": 0.0}   # the picture is black and white: so is everything over it
    manual_camera(sc, [], breathing=True)
    sc["camera"]["style"] = "manual_ai_scene"
    sc["sound_effects"] = sfx
    if fx == "storm":
        sc["ambience"] = [{"sound_id": "ocean_hull_lap", "volume": 0.22}, {"sound_id": "wind_rigging_whistle", "volume": 0.15}]
    sc["background"] = {"dict_id": None, "kit": None, "description": "Ilustrasi AI dianimasikan (lapisan air, cuaca)"}
    sc["staging"].update({"focal_point": "as_full", "visual_question": "Apa yang terjadi di sini?",
                          "primary_motion": "gambar mendekat pelan; air, kabut, hujan bergerak sendiri"})


def props_stamp(t):
    from . import props
    return props.stamp(t)


def _stamp(t):
    from . import props
    return props.stamp(t)


def r_lost_map(sc, pr, ch):
    if len(_places(pr, sc)) < 2:   # no voyage known: the sea ending instead
        return r_vanish_horizon(sc, dict(pr, kind=pr.get("kind") or ship_kind(sc.get("narration", ""))), ch)
    return r_route_geo(sc, dict(pr, ending=True), ch)


def r_route_map_any(sc, pr, ch):
    """route_map: the real map with a sailing ship whenever two places are known; else the old hand-drawn Atlantic map."""
    if len(_places(pr, sc)) < 2:
        return r_route_map(sc, pr, ch)
    return r_route_geo(sc, pr, ch)


BERMUDA = [{"name": "Miami", "lat": 25.76, "lon": -80.19}, {"name": "Bermuda", "lat": 32.30, "lon": -64.78},
           {"name": "San Juan", "lat": 18.47, "lon": -66.11}]


def r_myth_map(sc, pr, ch):
    """A myth about a stretch of sea: the real map, the area drawn edge by edge, its name, then the MITOS stamp."""
    from . import geomap
    P = [q for q in (geomap.place(p) for p in (pr.get("places") or [])) if q]
    txt = (sc.get("narration", "") + " " + (pr.get("name") or "")).lower()
    if len(P) < 3 and "bermuda" in txt:
        P = BERMUDA
    if len(P) < 3:
        P = (P + BERMUDA)[:3]
    dur = float(sc["duration"])
    m = geomap.build(P, sea_route=False, box=(0.72, 0.4))
    pts = [m.xy(p["lon"], p["lat"]) for p in P]
    t0 = ch[0]["start"] + 0.3
    t1 = min(dur - 1.0, t0 + 1.8)
    L = [img("map_base", "background", m.base, (0.5, 0.5), 1.0, depth=0.05, name="Peta laut (OpenStreetMap)")]
    haze = img("map_haze", "atmosphere", "placeholder/fog_back.png", (0.5, 0.5), 2.0, depth=0.15, opacity=0.22, tile=True,
               name="Kabut tipis di atas laut")
    haze["motions"] = [{"type": "drift", "preset": "atmospheric_drift", "start": 0.0, "intensity": 0.6,
                        "channels": [{"prop": "offset_x", "velocity": 0.005}], "ramp": 0},
                       {"type": "oscillate", "preset": "breathing_fog", "start": 0.0, "intensity": 0.6, "ramp": 1.0,
                        "channels": [{"prop": "opacity", "amp": 0.06, "period": 7.0, "phase": 0.0, "lag": 0.0}]}]
    fill = img("area_fill", "evidence", geomap.area(m.key, pts), (0.5, 0.5), 1.0, depth=0.05, name="Wilayah dalam cerita")
    fill["opacity"] = 0.0
    fill["keyframes"] = [kf("opacity", 0.0, 1.0, t1, t1 + 0.6)]
    fill["motions"] = [{"type": "oscillate", "preset": "area_pulse", "start": round(t1 + 0.7, 3), "intensity": 1.0, "ramp": 0.6,
                        "channels": [{"prop": "opacity", "amp": 0.18, "period": 2.4, "phase": 0.0, "lag": 0.0}]}]
    edges = []
    pieces, total = geomap.line_pieces(m.key, pts + [pts[0]], color=(224, 83, 58), width=6, tag="edge")
    for k, (rel, c, wpx, s0) in enumerate(pieces):
        l = img("edge_%d" % k, "evidence", rel, (c[0] / W, c[1] / H), wpx / W, depth=0.05, name="Batas wilayah mitos")
        ts = t0 + (t1 - t0) * s0 / max(1.0, total)
        l["opacity"] = 0.0
        l["keyframes"] = [kf("opacity", 0.0, 1.0, ts, ts + 0.1)]
        edges.append(l)
    cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    c_fake = ch[1] if len(ch) > 1 else ch[0]
    ts = max(t1 + 0.4, c_fake["start"] + 0.15)
    stamp = img("stamp", "overlay", "scenes/mc_docs/stamp_myth.png", (cx / W, cy / H + 0.11), 0.5, depth=0.05, rotation=-6.0,
                name="Cap MITOS / FIKSI")
    stamp["opacity"] = 0.0
    stamp["keyframes"] = [kf("opacity", 0.0, 1.0, ts, ts + 0.12), kf("scale", 1.45, 1.0, ts, ts + 0.22, "easeOutQuad")]
    T = [fade_in(text("lbl_area", pr.get("name") or ("Segitiga Bermuda" if P == BERMUDA else "Wilayah dalam cerita"),
                      cx / W, cy / H, 0.04, color="#ffe6b8", font="serif", name="Nama wilayah"), t1 + 0.2, 0.5, dy=0.008)]
    for i, p in enumerate(P):
        x, y = pts[i]
        T.append(fade_in(text("lbl_v%d" % i, p["name"], x / W, y / H + (0.028 if y > cy else -0.028), 0.026, color="#e8dcc0",
                              name="Titik " + p["name"]), t0 + 0.6 * i / len(P) * (t1 - t0) / 0.6))
    if pr.get("question"):
        T.append(fade_in(text("q", pr["question"], 0.5, 0.125, 0.044, color="#ffe6b8", font="serif", name="Pertanyaan"), 0.3, 0.4))
    T.append(fade_in(text("lbl_osm", "Peta: © kontributor OpenStreetMap (ODbL)", 0.5, 0.962, 0.019, color="#aab6c2", name="Atribusi OSM"), 0.1, 0.6))
    backs = [_with_pill(t) for t in T if t["id"] == "lbl_area"]
    eye = []
    if pr.get("eye", True):   # the legend's 'watching sea': a slow, unsettling eye inside the area (it is the myth, stamped as such)
        from . import props
        e = props.creepy_eye()
        ex, ey = cx / W, cy / H - 0.02
        te = t1 + 0.1
        glow = img("eye_glow", "light", e["glow"], (ex, ey), 0.62, depth=0.05, blend="screen", name="Cahaya mata (mitos)")
        glow["opacity"] = 0.0
        glow["keyframes"] = [kf("opacity", 0.0, 0.9, te, te + 1.2, "easeInOutSine")]
        glow["motions"] = [_osc("eye_glow_pulse", "opacity", 0.2, 2.2, ramp=0.5, start=te + 1.2)]
        white = img("eye", "evidence", e["eye"], (ex, ey), 0.3, depth=0.05, name="Mata menyeramkan (simbol mitos)")
        iris = img("eye_iris", "evidence", e["iris"], (ex, ey), 0.088, depth=0.05, name="Pupil (bergerak)")
        for l in (white, iris):
            l["opacity"] = 0.0
            l["keyframes"] = [kf("opacity", 0.0, 0.95, te, te + 0.9, "easeInOutSine"), kf("scale", 0.7, 1.0, te, te + 1.4, "easeOutCubic")]
            for b in (te + 2.6, te + 4.9):   # two slow blinks
                if b + 0.3 < dur:
                    l["keyframes"] += [kf("opacity", 0.95, 0.05, b, b + 0.09, "easeInQuad"), kf("opacity", 0.05, 0.95, b + 0.12, b + 0.3, "easeOutQuad")]
        iris["motions"] = [_osc("eye_look", "x", 0.022, 3.7, ramp=0.6, start=te + 0.8), _osc("eye_look_v", "y", 0.006, 5.3, phase=0.3, ramp=0.6, start=te + 0.8)]
        eye = [glow, white, iris]
        for t in T:
            if t["id"] == "lbl_area":
                t["position"] = [t["position"][0], ey + 0.075]
                for k in t["keyframes"]:
                    if k["property"] == "position":
                        k["from"], k["to"] = [k["from"][0], ey + 0.083], [k["to"][0], ey + 0.075]
        backs = [_with_pill(t) for t in T if t["id"] == "lbl_area"]
        stamp["position"] = [stamp["position"][0], ey + 0.17]
        sc["sound_effects"] = [{"sound_id": "low_drone_sub", "start": round(te, 2), "volume": 0.3, "role": "secondary"},
                               {"sound_id": "impact_low_hit", "start": round(ts, 2), "volume": 0.45, "role": "primary"}]
    sc["layers"] = L + [haze, fill] + edges + eye + [stamp] + backs + T
    sc["background"] = {"dict_id": None, "kit": None, "description": "Peta laut dari data OpenStreetMap (ODbL)"}
    tgt = [0.5 + 0.35 * (cx / W - 0.5), 0.5 + 0.35 * (cy / H - 0.5)]
    sc["camera"] = {"preset": None, "style": "manual_myth_area", "intensity": 1.0, "motions": [],
                    "keyframes": [kf("zoom", 1.0, 1.12, 0.2, dur - 0.1, "easeInOutCubic"), kf("center", [0.5, 0.5], tgt, 0.2, dur - 0.1, "easeInOutCubic")]}
    sc["staging"].update({"focal_point": "area_fill", "visual_question": pr.get("question") or "Benarkah laut ini berbahaya?"})


NUM_PEOPLE = re.compile(r"(\d[\d.]*)\s+(?:orang|awak|penumpang|pelaut|jiwa|kru|anak buah)", re.I)


def people_count(text):
    m = NUM_PEOPLE.search(text or "")
    if not m:
        return None
    try:
        return int(m.group(1).replace(".", ""))
    except ValueError:
        return None


def r_crowd_count(sc, pr, ch):
    """'306 orang di kapal': symbolic silhouettes fill the deck row by row while a counter climbs to the number."""
    n_total = int(pr.get("count") or people_count(sc.get("narration", "")) or 10)
    sc["layers"] = []
    _ending_set(sc)
    dur = float(sc["duration"])
    c = cue(ch, pr.get("cue") or str(n_total), 0)
    t0 = c["start"] + 0.1
    if sc.get('motion_version') == 2:
        from .motion_v2 import word_time
        t0 = min(dur*.75,word_time(ch,pr.get('cue') or str(n_total),dur*.15))
    t1 = min(dur - 0.8, t0 + 2.6)
    rows = [(DECK - 0.05, 0.70, 0.55, 11), (DECK - 0.025, 0.85, 0.75, 10), (DECK + 0.004, 1.0, 1.0, 9)]  # back -> front
    if n_total <= 12:
        rows = [(DECK + 0.004, 1.0, 1.0, n_total)]
    people = []
    k = 0
    for r, (y, s, op, cnt) in enumerate(rows):
        ta = t0 + (t1 - t0) * r / len(rows)
        tb = t0 + (t1 - t0) * (r + 1) / len(rows)
        for j in range(cnt):
            x = 0.07 + 0.86 * (j + 0.5 + (0.35 if r % 2 else 0.0)) / (cnt + 0.35)
            l = img("person_%d" % k, "character", "scenes/mc_docs/people_%d.png" % ((k * 7) % 10), (x, y), 220 / W * 1.25 * s,
                    anchor=(0.5, 334 / 340), depth=0.5, name="Siluet orang (simbolis)")
            tj = ta + (tb - ta) * ((j * 5) % cnt) / max(1, cnt)
            if sc.get('motion_version') == 2:
                tj = ta + (tb-ta)*j/cnt
            l["opacity"] = 0.0
            l["keyframes"] = [kf("opacity", 0.0, op, tj, tj + 0.3), kf("position", [x, y + 0.012], [x, y], tj, tj + 0.4, "easeOutCubic")]
            l["motions"] = [{"type": "oscillate", "preset": "breathing", "start": 0.0, "intensity": 0.4,
                             "channels": [{"prop": "y", "amp": 0.0012, "period": 3.1 + 0.19 * (k % 9), "phase": 0.11 * k, "lag": 0.0},
                                          {"prop": "x", "amp": 0.0014, "period": 5.3 + 0.23 * (k % 7), "phase": 0.3 * k, "lag": 0.15 + 0.05 * (k % 4)}], "ramp": 0.0}]
            people.append(l)
            k += 1
    rail = next((i for i, l in enumerate(sc["layers"]) if l["id"] == "k_rail"), len(sc["layers"]))
    fog = img("crowd_fog", "atmosphere", "placeholder/fog_back.png", (0.5, 0.6), 2.2, depth=0.3, tile=True, opacity=0.22, name="Kabut tipis")
    fog["motions"] = [{"type": "drift", "preset": "atmospheric_drift", "start": 0.0, "intensity": 1.0,
                       "channels": [{"prop": "offset_x", "velocity": 0.01}], "ramp": 0}]
    sc["layers"][rail:rail] = people + [fog]
    steps = sorted({max(1, round(n_total * f)) for f in (0.1, 0.27, 0.48, 0.7, 0.88, 1.0)})
    T = []
    for i, v in enumerate(steps):
        ta = t0 + (t1 - t0) * i / len(steps)
        tb = t0 + (t1 - t0) * (i + 1) / len(steps)
        t = text("count_%d" % i, "{:,}".format(v).replace(",", "."), 0.5, 0.17, 0.11, color="#ffd9a0", font="sans", name="Hitungan %d" % v)
        t["weight"] = 800
        t["opacity"] = 0.0
        t["keyframes"] = [kf("opacity", 0.0, 1.0, ta, ta + 0.06)]
        if i < len(steps) - 1:
            t["keyframes"].append(kf("opacity", 1.0, 0.0, tb, tb + 0.06))
        else:
            t["keyframes"].append(kf("scale", 1.15, 1.0, ta, ta + 0.35, "easeOutBack"))
        T.append(t)
    T.append(fade_in(text("count_label", pr.get("label") or "orang di kapal", 0.5, 0.235, 0.04, font="serif", name="Keterangan jumlah"), t0 + 0.2))
    if pr.get("note"):
        T.append(fade_in(text("count_note", pr["note"], 0.5, 0.275, 0.026, color="#c9d3dc", name="Catatan jumlah"),
                         cue(ch, pr.get("cue_note"), len(ch) - 1)["start"] + 0.2))
    sc["layers"] += T
    manual_camera(sc, [kf("zoom", 1.0, 1.06, 0.3, dur - 0.1, "easeInOutSine"), kf("center", [0.5, 0.5], [0.5, 0.53], 0.3, dur - 0.1, "easeInOutSine")],
                  breathing=False)
    sc["camera"]["style"] = "manual_crowd_count"
    sc["transition_in"] = {"type": "cut", "duration": 0.0}
    sc["staging"].update({"focal_point": "count_label", "visual_question": "Berapa orang di kapal?",
                          "note": "simbolis; satu siluet bukan satu orang tertentu"})


def _osc(preset, prop, amp, period, phase=0.0, ramp=0.5, start=0.0):
    return {"type": "oscillate", "preset": preset, "start": start, "intensity": 1.0, "ramp": ramp,
            "channels": [{"prop": prop, "amp": amp, "period": period, "phase": phase, "lag": 0.0}]}


def r_cargo_hold(sc, pr, ch):
    """Steel hold of a steamer: light from the open hatch, a hanging lamp swinging with the ship, its light sliding over
    the cargo (heap of ore / coal, or crates); the label comes up when the cargo is named. Casks -> the wooden hold."""
    from . import props
    kind = pr.get("kind") or "ore"
    if kind == "casks":
        return r_hold_lantern(sc, pr, ch)
    dur = float(sc["duration"])
    s = props.steel_hold()
    back = img("hold_back", "background", s["back"], (0.5, 0.5), 1.0, depth=0.1, name="Palka baja (ilustrasi)")
    beam = img("hatch_beam", "light", "placeholder/moon_glow.png", (0.5, 0.07), 1.1, depth=0.3, blend="screen", opacity=0.45,
               name="Cahaya dingin dari lubang palka")
    beam["motions"] = [_osc("shaft_breathing", "opacity", 0.1, 6.0)]
    dust = img("hold_dust", "atmosphere", "placeholder/dust_particles.png", (0.5, 0.4), 1.6, depth=0.4, opacity=0.45, tile=True,
               name="Debu di cahaya")
    dust["motions"] = [{"type": "drift", "preset": "atmospheric_drift", "start": 0.0, "intensity": 0.6,
                        "channels": [{"prop": "offset_x", "velocity": 0.005}], "ramp": 0}]
    heap = img("cargo", "evidence", props.cargo(kind), (0.5, 0.9), 1.2, anchor=(0.5, 1.0), depth=0.5,
               name="Muatan: tumpukan bijih" if kind == "ore" else "Muatan: peti")
    lamp = img("lamp", "midground", props.hanging_lamp(), (0.6, -0.01), 168 / W, anchor=(0.5, 0.0), depth=0.45,
               name="Lampu gantung (berayun ikut kapal)")
    lamp["motions"] = [_osc("ship_roll_swing", "rotation", 5.0, 3.6, ramp=0.4)]
    pool = img("lamp_pool", "light", "scenes/ship_hold/light_pool.png", (0.6, 0.66), 0.85, depth=0.5, blend="screen", opacity=0.0,
               name="Cahaya lampu di atas muatan")
    pool["keyframes"] = [kf("opacity", 0.0, 0.85, 0.2, 1.4, "easeOutCubic")]
    pool["motions"] = [_osc("ship_roll_swing", "x", 0.03, 3.6, phase=0.25, ramp=0.4)] + flicker(0.05, 0.9)
    glow = img("lamp_glow", "light", "placeholder/warm_glow.png", (0.6, 0.29), 0.5, depth=0.45, blend="screen", opacity=0.6,
               name="Cahaya lampu")
    glow["motions"] = [_osc("ship_roll_swing", "x", 0.018, 3.6, phase=0.25, ramp=0.4)] + flicker(0.07, 0.7)
    fore = img("girder", "foreground", s["girder"], (0.5, 0.5), 1.0, depth=1.1, name="Balok dan tiang palka")
    T = []
    if pr.get("label"):
        c1 = cue(ch, pr.get("cue"), 0)
        T.append(fade_in(text("lbl_cargo", pr["label"], 0.5, 0.115, 0.046, color="#ffd9a0", name="Label muatan"), c1["start"] + 0.3, dy=0.008))
    if pr.get("label_2"):
        c2 = cue(ch, pr.get("cue_2"), len(ch) - 1)
        T.append(fade_in(text("lbl_cargo2", pr["label_2"], 0.5, 0.165, 0.032, color="#e8dcc0", name="Label kedua"), c2["start"] + 0.3, dy=0.006))
    backs = [_with_pill(t) for t in T]
    vig = img("k_vignette", "overlay", "placeholder/vignette.png", (0.5, 0.5), 1.0, depth=0.0, blend="multiply", opacity=0.8)
    sc["layers"] = [back, beam, dust, heap, pool, lamp, glow, fore, vig] + backs + T
    manual_camera(sc, [kf("zoom", 1.0, 1.08, 0.2, dur - 0.1, "easeInOutCubic"),
                       kf("center", [0.5, 0.44], [0.52, 0.53], 0.2, dur - 0.1, "easeInOutCubic")], breathing=False)
    sc["camera"]["style"] = "manual_cargo_hold"
    sc["background"] = {"dict_id": None, "kit": None, "description": "Palka baja kapal uap (ilustrasi)"}
    sc["staging"].update({"focal_point": "cargo", "visual_question": "Apa yang dibawa kapal ini?"})


STEAM_WORDS = ("uss ", "angkatan laut", "kapal uap", "batu bara", "kapal baja", "kapal perang", "tanker", "collier", "kapal kargo", "navy")


SAIL_WORDS = ("kapal layar", "sekunar", "schooner", "bertiang", "brigantine", "barque", "layarnya", "tiang layar", "fregat")


def ship_kind(text):
    t = " " + (text or "").lower() + " "
    if any(w in t for w in SAIL_WORDS):   # the words win over the year (a 1921 schooner is still a sailing ship)
        return "sail"
    years = [int(y) for y in re.findall(r"\b(1[6-9]\d\d|20\d\d)\b", t)]
    return "steam" if any(w in t for w in STEAM_WORDS) or (years and min(years) >= 1880) else "sail"


def r_vanish_horizon(sc, pr, ch):
    """Closing shot: at night the ship sails away toward the horizon, grows small and is swallowed by the fog;
    the closing text and a large '?' stay. Symbolic: it does not show what happened."""
    from . import props
    dur = float(sc["duration"])
    scene_ops.apply_kit(sc, "sea_night_ship", keep_user_layers=False)
    steam = (pr.get("kind") or "steam") == "steam"
    drop = ("k_rope", "k_rail") + (("k_ship_rigging", "k_ship_hull") if steam else ())
    sc["layers"] = [l for l in sc["layers"] if l["id"] not in drop]
    t_go, t_fade, t_end = 0.3, dur * 0.5, max(dur * 0.5 + 1.2, dur * 0.82)
    if steam:
        ship = img("ship_far", "subject", props.steamer(), (0.38, 0.6), 0.8, anchor=(0.5, 0.96), depth=0.4, name="Kapal (siluet simbolis)")
        i = next(k for k, l in enumerate(sc["layers"]) if l["id"] == "k_waves_front")
        sc["layers"].insert(i, ship)
        ships = [ship]
    else:
        ships = [l for l in sc["layers"] if l["id"] in ("k_ship_hull", "k_ship_rigging")]
    for l in ships:
        x, y = l["position"]
        l["keyframes"] = [kf("position", [x, y], [x + 0.22, 0.515], t_go, t_end, "easeInOutSine"),
                          kf("scale", 1.0, 0.38, t_go, t_end, "easeInOutSine"),
                          kf("opacity", 1.0, 0.0, t_fade, t_end, "easeInQuad")]
        l["opacity"] = 1.0
        l["motions"] = [_osc("ship_bob", "y", 0.0025, 3.3, ramp=0.4), _osc("ship_roll", "rotation", 0.8, 4.1, phase=0.3, ramp=0.4)]
    fog = next((l for l in sc["layers"] if l["id"] == "k_fog_front"), None)
    if fog:
        fog["keyframes"] = [kf("opacity", fog.get("opacity", 0.55), 0.95, t_fade - 0.5, t_end, "easeInOutSine")]
    T = []
    if pr.get("text"):
        c = cue(ch, pr.get("cue"), 0)
        T.append(fade_in(text("lbl_close", pr["text"], 0.5, 0.115, 0.046, font="serif", name="Teks penutup"), max(0.3, c["start"] + 0.2), 0.6, dy=0.008))
    q = text("lbl_q", "?", 0.5, 0.32, 0.14, color="#ffd9a0", font="sans", name="Tanda tanya")
    q["weight"] = 800
    fade_in(q, min(dur - 0.8, t_end - 0.2), 0.8)
    T.append(q)
    backs = [_with_pill(t) for t in T if t["id"] == "lbl_close"]
    sc["layers"] += backs + T
    manual_camera(sc, [kf("zoom", 1.08, 1.0, 0.2, dur - 0.1, "easeInOutSine"), kf("center", [0.46, 0.53], [0.54, 0.5], 0.2, dur - 0.1, "easeInOutSine")],
                  breathing=False)
    sc["camera"]["style"] = "manual_vanish_horizon"
    sc["background"] = {"dict_id": None, "kit": "sea_night_ship", "description": "Laut malam, kapal menjauh ke kabut (simbolis)"}
    sc["staging"].update({"focal_point": ships[0]["id"] if ships else "k_sea", "visual_question": "Ke mana kapal itu pergi?",
                          "primary_motion": "kapal menjauh ke cakrawala dan hilang di kabut",
                          "note": "simbolis; tidak menggambarkan tenggelam atau penyebab hilangnya"})


def r_war_theory(sc, pr, ch):
    """Theory of an attack in wartime: night sea, a submarine silhouette surfaces, a searchlight sweeps, guns flash on the
    horizon (war SFX). When the narration says the records do not support it, a TIDAK TERBUKTI stamp lands and the
    submarine sinks back out of sight. Drawn as a hypothesis (TEORI label, silhouettes only)."""
    from . import props
    dur = float(sc["duration"])
    scene_ops.apply_kit(sc, "sea_night_ship", keep_user_layers=False)
    sc["layers"] = [l for l in sc["layers"] if l["id"] not in ("k_ship_rigging", "k_ship_hull", "k_rope", "k_rail")]
    c_war = cue(ch, pr.get("cue") or "perang", 0)
    c_no = cue(ch, pr.get("cue_no") or "tidak mendukung", len(ch) - 1)
    tw = max(0.2, c_war["start"])
    t_no = max(tw + 2.5, c_no["start"] + 0.2)
    sub = img("submarine", "subject", props.submarine(), (0.42, 0.64), 1.05, anchor=(0.5, 0.93), depth=0.4,
              name="Kapal selam (siluet, dugaan)")
    sub["opacity"] = 0.0
    sub["keyframes"] = [kf("opacity", 0.0, 0.95, tw + 0.3, tw + 1.6, "easeOutCubic"),
                        kf("position", [0.42, 0.67], [0.5, 0.64], tw + 0.3, t_no, "easeOutSine"),
                        kf("opacity", 0.95, 0.0, t_no + 0.3, min(dur - 0.1, t_no + 1.6), "easeInQuad"),
                        kf("position", [0.5, 0.64], [0.53, 0.675], t_no + 0.3, min(dur - 0.1, t_no + 1.6), "easeInQuad")]
    sub["motions"] = [_osc("sub_bob", "y", 0.002, 3.6, ramp=0.4), _osc("sub_roll", "rotation", 0.5, 4.4, phase=0.2, ramp=0.4)]
    i = next(k for k, l in enumerate(sc["layers"]) if l["id"] == "k_waves_front")
    sc["layers"].insert(i, sub)
    beam = img("searchlight", "light", "placeholder/light_beam.png", (0.46, 0.585), 1.4, anchor=(0.0, 0.5), depth=0.3, blend="screen",
               opacity=0.0, rotation=-12.0, name="Lampu sorot dari kapal selam menyapu laut")
    beam["keyframes"] = [kf("opacity", 0.0, 0.8, tw + 0.8, tw + 1.6), kf("opacity", 0.8, 0.0, t_no + 0.2, t_no + 0.8)]
    beam["motions"] = [_osc("searchlight_sweep", "rotation", 14.0, 6.5, ramp=0.5)]
    flashes = []
    for k, (t, x) in enumerate(((0.2, 0.78), (1.4, 0.2), (2.1, 0.66), (3.6, 0.34), (4.4, 0.86))):   # in time with the war SFX booms
        tt = tw + t
        if tt + 0.5 > t_no:
            break
        fl = img("flash_%d" % k, "light", "placeholder/warm_glow.png", (x, 0.5), 0.55, depth=0.2, blend="screen", opacity=0.0,
                 name="Kilatan meriam di cakrawala")
        fl["keyframes"] = [kf("opacity", 0.0, 0.9, tt, tt + 0.06, "easeOutQuad"), kf("opacity", 0.9, 0.0, tt + 0.08, tt + 0.9, "easeOutCubic")]
        flashes.append(fl)
    sea = next((k for k, l in enumerate(sc["layers"]) if l["id"] == "k_sea"), 1)
    sc["layers"][sea:sea] = flashes
    stp = img("stamp_no", "overlay", props.stamp("TIDAK TERBUKTI"), (0.5, 0.36), 0.78, depth=0.05, rotation=-5.0, name="Cap TIDAK TERBUKTI")
    stp["opacity"] = 0.0
    stp["keyframes"] = [kf("opacity", 0.0, 1.0, t_no, t_no + 0.1), kf("scale", 1.5, 1.0, t_no, t_no + 0.22, "easeOutQuad")]
    T = []
    if pr.get("label"):
        T.append(fade_in(text("lbl_theory", pr["label"], 0.5, 0.115, 0.046, font="serif", name="Judul teori"), max(0.3, tw), 0.6, dy=0.008))
    sc["layers"] += [beam, stp] + [_with_pill(t) for t in T] + T
    sc["grade"] = {"saturation": 0.55, "tint": "#2a3b4c", "tint_opacity": 0.12}
    manual_camera(sc, [kf("zoom", 1.0, 1.08, 0.2, dur - 0.1, "easeInOutSine"), kf("center", [0.5, 0.5], [0.52, 0.55], 0.2, dur - 0.1, "easeInOutSine")],
                  breathing=False)
    sc["camera"]["style"] = "manual_war_theory"
    sc["sound_effects"] = [{"sound_id": "war_distant", "start": round(tw, 2), "volume": 0.5, "role": "primary"},
                           {"sound_id": "impact_low_hit", "start": round(t_no, 2), "volume": 0.45, "role": "primary"}]
    sc["background"] = {"dict_id": None, "kit": "sea_night_ship", "description": "Laut malam masa perang (dugaan, ilustrasi)"}
    sc["staging"].update({"focal_point": "submarine", "visual_question": "Diserang kapal selam?",
                          "primary_motion": "kapal selam muncul lalu tenggelam lagi saat dugaan dibantah",
                          "note": "dugaan yang tidak didukung catatan; bukan rekonstruksi kejadian"})


# ------------------------------------------------------------------ silent pre-shots
def pre_deck_steps(pre, pr):
    """Side shot at dusk: the mate's last steps toward the empty chocks; a crewman holds the line behind."""
    pre["layers"] = []
    scene_ops.apply_entry(pre, "BACKGROUND_SHIP_DECK_EMPTY_003")
    boat = scene_ops.add_object(pre, "discovery_boat", position=[0.30, 0.552], depth=0.3)[0]
    boat["id"] = "discovery_boat"
    boat["role"] = "midground"   # scenery of the boarding, not a piece of evidence
    move_after(pre, "discovery_boat", "k_waves_mid")
    mate = scene_ops.add_character(pre, "sailor", "mate", position=[0.36, DECK], layer_id="char_mate")
    mate["scale"] = SCALE
    mate["name"] = "Pelaut (langkah terakhir)"
    mate["start_pose"] = {"feet": {"L": [0.28, DECK], "R": [0.33, DECK]}}
    move_before(pre, "char_mate", "k_rail")
    scene_ops.add_action(pre, "char_mate", "walk_steps", 0.0, 1.75, {"footfalls": [[0.38, DECK], [0.44, DECK], [0.50, DECK]],
                                                                      "step_times": [0.9, 1.0, 1.45], "arm_swing": 14.0, "lean": 3.0})
    cradle = next((l for l in pre["layers"] if l["id"] == "k_davits"), None)
    if cradle:
        cradle.update({"name": "Dua penyangga sekoci kosong", "library_id": "lifeboat_cradle_empty"})
    anchor, tail = [0.03, CAP + 0.004], [0.21, 0.815]
    on = lambda u: [anchor[0] + (tail[0] - anchor[0]) * u, anchor[1] + (tail[1] - anchor[1]) * u]  # noqa: E731
    crew = scene_ops.add_extra(pre, "sailor", "crew", position=[0.13, DECK], scale=1.2, facing=-1, layer_id="extra_crew",
                               name="Awak (figuran) menahan tali")
    crew["start_pose"] = {"feet": {"L": [0.10, DECK], "R": [0.16, DECK]}}
    scene_ops.add_line(pre, anchor, tail, layer_id="crew_line", before="char_mate", name="Tali perahu")
    scene_ops.add_action(pre, "extra_crew", "hold_line", 0.0, SHOT1, {"grip": [on(0.40), on(0.30)], "lean": 14.0,
                                                                     "tug": {"period": 1.3, "amp": 3.5}})
    for lid in ("crew_line", "extra_crew"):
        move_before(pre, lid, "char_mate")
    dusk_side(pre)
    # side shot: a barely-there drift toward the chocks (a locked-off frame would feel like a still)
    pre["camera"] = {"preset": None, "style": "manual_side_drift", "intensity": 1.0, "motions": [],
                     "keyframes": [kf("center", [0.5, 0.5], [0.508, 0.5], 0.0, SHOT1, "easeInOutSine"),
                                   kf("zoom", 1.0, 1.02, 0.0, SHOT1, "easeInOutSine")]}
    pre["transition_out"] = {"type": "match_cut", "duration": 0.0}
    pre["ambience"] = [{"sound_id": "ocean_hull_lap", "volume": 0.2}]
    pre["sound_effects"] = [{"sound_id": "footsteps_wood", "start": 0.0, "volume": 0.35, "role": "primary"}]
    pre["staging"].update({"focal_point": "char_mate", "visual_question": "Ke mana dia berjalan?"})


def pre_silhouettes(pre, pr):
    pre["layers"] = []
    _ending_set(pre)
    n = max(1, min(10, int(pr.get("count") or 10)))
    xs = PEOPLE_X if n == 10 else [0.1 + 0.8 * (i + 0.5) / n for i in range(n)]
    people = []
    for i in range(n):
        l = img("person_%d" % i, "character", "scenes/mc_docs/people_%d.png" % i, (xs[i], DECK + 0.004), 220 / W * 1.25,
                anchor=(0.5, 334 / 340), depth=0.5, name="Siluet orang ke-%d (simbolis)" % (i + 1))
        l["motions"] = [{"type": "oscillate", "preset": "breathing", "start": 0.0, "intensity": 0.4,
                         "channels": [{"prop": "y", "amp": 0.0012, "period": 3.2 + 0.23 * i, "phase": 0.13 * i, "lag": 0.0}], "ramp": 0.0}]
        people.append(l)
    rail = next((i for i, l in enumerate(pre["layers"]) if l["id"] == "k_rail"), len(pre["layers"]))
    pre["layers"][rail:rail] = people
    pre["transition_out"] = {"type": "match_cut", "duration": 0.0}
    pre["ambience"] = [{"sound_id": "ocean_calm_night", "volume": 0.2}]
    pre["sound_effects"] = []
    pre["staging"].update({"focal_point": "k_davits", "visual_question": "Siapa saja yang ada di kapal?",
                           "note": "simbolis; tidak menggambarkan mereka lenyap, tenggelam, atau naik perahu"})


def r_ship_beat(sc, pr, ch):
    """One kamus beat (seen / danger / aftermath) as a scene of its own, built by mha.vanish (no vanish, no closing text)."""
    from . import vanish
    beat = pr.get("beat") if pr.get("beat") in vanish.PARTS else "seen"
    spec = vanish.load_spec("auto")
    spec["id"] = "ship_beat"
    if pr.get("variant"):
        spec["beats"][beat]["variant"] = pr["variant"]
    vanish.build(sc, spec, dict(pr, part=beat), ch)


def r_vanish_json(sc, pr, ch):
    """Ship vanish built from data/vanish JSON (see mha/vanish.py); the spec param is a pilot id or a JSON object/string."""
    from . import vanish
    vanish.build(sc, vanish.load_spec(pr.get("spec") or "auto"), pr, ch)


BUILD = {"title_fog": r_title_fog, "route_map": r_route_map_any, "hold_lantern": r_hold_lantern, "deck_discovery": r_deck_discovery,
         "myth_newspaper": r_myth_newspaper, "log_page": r_log_page, "silhouettes_to_empty": r_silhouettes_to_empty,
         "myth_map": r_myth_map, "crowd_count": r_crowd_count, "cargo_hold": r_cargo_hold, "vanish_horizon": r_vanish_horizon,
         "vanish_json": r_vanish_json, "ship_beat": r_ship_beat,
         "lost_map": r_lost_map, "war_theory": r_war_theory, "theory_map": r_theory_map, "place_map": r_place_map,
         "ai_scene": r_ai_scene}
PRE = {"deck_discovery": pre_deck_steps, "silhouettes_to_empty": pre_silhouettes}


# ------------------------------------------------------------------ apply
def _kept(sc):
    return [l for l in sc.get("layers", []) if l["id"].startswith(KEEP_PREFIX)]


def picture_window(sc):
    """(t_in, t_out) for a footage/AI picture on a hand-built shot that allows one, else None."""
    rid = (sc.get("recipe") or {}).get("id")
    if not RECIPES.get(rid, {}).get("picture"):
        return None
    if "picture_slot" in sc:   # the shot said when its own animation leaves room for a picture
        return tuple(sc["picture_slot"]) if sc["picture_slot"] else None
    d = float(sc.get("duration", 4.0))
    at = RECIPES[rid].get("picture_at")
    if at:
        t_in = at[0] * d
        t_out = min(d - 0.5, t_in + at[1])
        return (t_in, t_out) if t_out - t_in >= 2.5 else None
    t_in = min(5.0, 0.3 * d)
    t_out = min(d - 1.0, t_in + 10.0)
    return (t_in, t_out) if t_out - t_in >= 2.5 else None


def apply_scene(sc):
    r = sc.get("recipe") or {}
    if r.get("id") not in BUILD:
        return False
    kept = _kept(sc)
    sc.pop('coast_projection',None)
    BUILD[r["id"]](sc, r.get("params") or {}, chunks_of(sc))
    ids = {l["id"] for l in sc["layers"]}
    sc["layers"] += [l for l in kept if l["id"] not in ids]
    sc["image"] = sc.get("image") if (sc.get("image") or {}).get("source") in ("footage", "ai") else {"source": "recipe"}
    if r.get("id") == "ai_scene" and _ai_full(sc):   # the picture is the whole shot: no card of it on top
        sc["layers"] = [l for l in sc["layers"] if not l["id"].startswith(("ai_", "ai_dim_", "lbl_ai_"))]
    win = picture_window(sc)
    card = next((l for l in sc["layers"] if l["id"].startswith("ai_") and not l["id"].startswith(("ai_dim_", "ai_bg_"))), None)
    if card and not win and RECIPES.get(r.get("id"), {}).get("picture"):   # no room left for it in this shot
        n = card["id"][3:]
        sc["layers"] = [l for l in sc["layers"] if l["id"] not in scene_ops.picture_layer_ids(n)]
        card = None
    if card and win:   # the picture follows the shot's own window (it was timed for the shot it was made on)
        scene_ops.add_ai_card(sc, card["id"][3:], t_in=win[0], t_out=win[1],
                              label="Foto arsip" if sc["image"].get("source") == "footage" else None)
    cards = [l for l in sc["layers"] if l["id"].startswith(("ai_dim_", "ai_", "lbl_ai_"))]
    thumbs = [l for l in sc["layers"] if l["id"].startswith("thumb")]
    sc["layers"] = [l for l in sc["layers"] if l not in cards and l not in thumbs] + cards + thumbs   # the picture covers the labels
    fit_texts(sc)
    compile_scene(sc)
    return True


_FIT = {}


def text_width(l, W=1080):
    """Width in px of a text layer as the renderer draws it (same font, size and letter spacing)."""
    from PIL import Image, ImageDraw
    from .engine.raster import Assets
    a = _FIT.get("assets") or _FIT.setdefault("assets", Assets())
    font = a.font(l.get("font", "sans"), max(6, l.get("size", 0.03) * W), l.get("weight"))
    t = l.get("text", "")
    if l.get("tracking"):
        t = (" " if l["tracking"] > 0.08 else " ").join(t)
    return ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(t, font=font)


def fit_texts(sc, margin=0.035):
    """A text layer that would run off the frame (a long title, a label near the edge) gets a smaller size so it
    fits, with a small margin. Text that already fits is left exactly as it is."""
    for l in sc["layers"]:
        if l.get("type") != "text" or not l.get("text"):
            continue
        x = float((l.get("position") or [0.5, 0.5])[0])
        align = l.get("align", "center")
        room = {"left": 1 - x, "right": x}.get(align, 2 * min(x, 1 - x) if align == "center" else 1) - margin
        w = text_width(l) / 1080
        if room > 0.05 and w > room:
            l["size"] = round(l.get("size", 0.03) * room / w * 0.98, 4)


def _new_pre(sc, rid, synced=False):
    # in a project already synced to its WAV the pre-shot starts empty and takes its time from its owner
    # (_restore_pre), so nothing after it moves against the voice
    pre = models.new_scene(1, narration="", validity=sc.get("validity", "fact"), duration=0.0 if synced else RECIPES[rid]["pre_shot"],
                           beat=sc.get("beat"))
    pre["id"] = sc["id"] + "_pre"
    pre["recipe_of"] = sc["id"]
    pre["subtitles"].update({"auto": False, "chunks": []})
    pre["source_ids"] = list(sc.get("source_ids") or [])
    pre["image_prompt"] = sc.get("image_prompt") or ""
    pre["animation_prompt"] = sc.get("animation_prompt") or RECIPES[rid]["label"]
    return pre


def _move_cut(a, b, new_a):
    """Move the cut between consecutive scenes a|b so that a lasts new_a seconds; b gains or loses the difference.
    The voice does not move: subtitle chunks follow the cut (a chunk crossing it is shown on both sides)."""
    old_a = float(a["duration"])
    total = old_a + float(b["duration"])
    line = [dict(c) for c in (a.get("subtitles") or {}).get("chunks", [])] + \
        [dict(c, start=c["start"] + old_a, end=c["end"] + old_a) for c in (b.get("subtitles") or {}).get("chunks", [])]
    a["duration"], b["duration"] = round(new_a, 3), round(total - new_a, 3)
    a.setdefault("subtitles", {}).update({"auto": False, "chunks": [
        dict(c, start=round(c["start"], 3), end=round(min(c["end"], new_a), 3)) for c in line if c["start"] < new_a - 0.05]})
    b.setdefault("subtitles", {}).update({"auto": False, "chunks": [
        dict(c, start=round(max(0.0, c["start"] - new_a), 3), end=round(c["end"] - new_a, 3)) for c in line if c["end"] > new_a + 0.05]})


def _restore_pre(pre, owner, want):
    """A silent pre-shot squeezed by the Whisper sync (no pause in the recording) takes its length back from the start
    of its owner scene: the cut moves later, the voice simply keeps talking over the pre-shot (subtitles move along)."""
    have = float(pre["duration"])
    new = min(want, have + float(owner["duration"]) - max(SHOT2, 2.0))
    if abs(new - have) > 0.01:
        _move_cut(pre, owner, new)


# a hand-built sequence starts on the word that names its subject, even when the LLM put that sentence at the end
# of the previous scene ("... Sekocinya hilang." while we are still in the hold)
STARTS_ON = {"deck_discovery": ["sekoci", "lifeboat"], "silhouettes_to_empty": ["kesepuluh", "sepuluh orang", "10 orang"],
             "log_page": ["buku log", "catatan terakhir", "log kapal"]}


def _pull_cut(prev, first, rid):
    if prev.get("recipe_of") or not prev.get("narration"):
        return False
    ch = (prev.get("subtitles") or {}).get("chunks") or []
    for k, c in enumerate(ch):
        if k and any(w in c["text"].lower() for w in STARTS_ON.get(rid, [])):
            cut = c["start"] - 0.12
            if cut >= 2.0 and float(prev["duration"]) - cut > 0.3:
                _move_cut(prev, first, cut)
                return True
            break
    return False


def _drift(layer, k):
    """Tiny independent drift so a still layer breathes (different period per layer; starts a beat late)."""
    if any(m.get("preset") == "secondary_drift" for m in layer.get("motions", [])):
        return
    layer.setdefault("motions", []).append(
        {"type": "oscillate", "preset": "secondary_drift", "start": 0.0, "intensity": 1.0, "ramp": 0.6,
         "channels": [{"prop": "x", "amp": 0.0018 + 0.0006 * k, "period": 6.3 + 1.7 * k, "phase": 0.21 * k, "lag": 0.15 + 0.1 * (k % 3)},
                      {"prop": "y", "amp": 0.0012, "period": 7.9 + 1.3 * k, "phase": 0.37 * k, "lag": 0.15 + 0.1 * (k % 3)}]})


def polish(sc, style):
    """Motion-quality pass on a hand-built shot: every character breathes, at least three layers move at different
    speeds, the hand-made camera carries a name, and there is real depth (background + atmosphere)."""
    from .validator import layer_activity
    compile_scene(sc)
    if style and not sc["camera"].get("preset") and not sc["camera"].get("style"):
        sc["camera"]["style"] = style
    d = float(sc.get("duration", 4.0))
    act = lambda l: layer_activity(l, d)  # noqa: E731
    k = 0
    for l in sc["layers"]:
        if l["role"] == "character" and l.get("visible", True) and act(l) < 0.0008:
            _drift(l, k)
            k += 1
    imgs = [l for l in sc["layers"] if l.get("type") != "text" and l.get("asset") and l["role"] not in ("overlay",)
            and not l["id"].startswith(KEEP_PREFIX)]
    moving = [l for l in imgs if act(l) > 0.0008 or any(m.get("preset") == "secondary_drift" for m in l.get("motions", []))]
    for l in sorted((l for l in imgs if l not in moving), key=lambda l: ("background", "midground", "atmosphere", "light",
                                                                       "subject", "evidence", "foreground").index(l["role"])
                    if l["role"] in ("background", "midground", "atmosphere", "light", "subject", "evidence", "foreground") else 9):
        if len(moving) >= 3:
            break
        _drift(l, k)
        k += 1
        moving.append(l)
    roles = {l["role"] for l in sc["layers"]}
    if "background" not in roles or not ({"midground", "atmosphere"} & roles) or not ({"foreground", "atmosphere"} & roles):
        scene_ops.apply_atmosphere(sc, "film_grain" if "background" in roles else "dust_motes_beam")
        for l in sc["layers"]:
            if l.get("atmosphere_preset") == "film_grain":
                l["role"] = "atmosphere"
    compile_scene(sc)


def finish_validity(sc):
    """Recipe shots follow the same honesty rules as generated scenes: people only as silhouettes outside 'fact',
    and the validity label (TEORI / MITOS ...) when the style requires one."""
    from . import library, storyboard
    v = sc.get("validity", "fact")
    if v in ("interpretation", "myth", "theory"):
        for l in sc["layers"]:
            if l["role"] == "character":
                l["visibility"] = "silhouette"
    vs = library.validity_styles().get(v, {})
    has_label = any(l["id"] == "validity_label" for l in sc["layers"])
    if vs.get("label_required") and vs.get("label") and not has_label:
        storyboard.add_label(sc, vs["label"])


def apply_project(p):
    """(Re)build all recipe scenes and their silent pre-shots. Returns the number of recipe scenes.
    Pass 1 sets every cut (pre-shots back to full length, sequences starting on their cue word); pass 2 builds."""
    scenes = p["scenes"]
    rsc = next((s for s in scenes if (s.get("recipe") or {}).get("id") == "route_map"), None)
    route = dict(rsc["recipe"].get("params") or {}) if rsc else None
    if route is not None and not route.get("places"):
        route["places"] = _places(route, rsc)   # places named in the route scene's narration
    for s in scenes:
        r = s.get("recipe") or {}
        if r.get("id") == "place_map" and route and not (r.get("params") or {}).get("route_places"):
            r.setdefault("params", {})["route_places"] = route.get("places") or []
            r["params"]["route_reached"] = route.get("reached")
        if r.get("id") in ("lost_map", "theory_map") and route:
            r.setdefault("params", {})
            for k in ("places", "reached", "stranded"):
                if not r["params"].get(k) and (route.get(k) or (p.get('motion_version')==2 and k=='reached' and route.get(k)==0)):
                    r["params"][k] = route[k]
    owners = {sc["id"]: sc for sc in scenes if (sc.get("recipe") or {}).get("id") in BUILD}
    # pre-shots whose owner lost its recipe go away; their time (and the words spoken over them) go back to the owner,
    # so the voice stays in sync
    keep = []
    for k, s in enumerate(scenes):
        if s.get("recipe_of") and ((owners.get(s["recipe_of"]) or {}).get("recipe") or {}).get("id") not in PRE:
            nxt = scenes[k + 1] if k + 1 < len(scenes) and scenes[k + 1]["id"] == s["recipe_of"] else None
            if nxt is not None:
                _move_cut(s, nxt, 0.0)
                merged = []   # a chunk that crossed the old cut was shown on both sides: one copy again
                for c in nxt["subtitles"]["chunks"]:
                    if merged and merged[-1]["text"] == c["text"]:
                        merged[-1]["end"] = max(merged[-1]["end"], c["end"])
                    else:
                        merged.append(c)
                nxt["subtitles"]["chunks"] = merged
            continue
        keep.append(s)
    p["scenes"] = scenes = keep
    i = 0
    while i < len(scenes):
        sc = scenes[i]
        rid = (sc.get("recipe") or {}).get("id")
        if rid in PRE:
            pre = scenes[i - 1] if i and scenes[i - 1].get("recipe_of") == sc["id"] else None
            if pre is None:
                pre = _new_pre(sc, rid, synced=bool(((p.get("audio") or {}).get("narration") or {}).get("sync")))
                scenes.insert(i, pre)
                i += 1
        i += 1
    for i, sc in enumerate(scenes):
        rid = (sc.get("recipe") or {}).get("id")
        if rid not in BUILD:
            continue
        pre = scenes[i - 1] if rid in PRE and scenes[i - 1].get("recipe_of") == sc["id"] else None
        first = pre or sc
        j = scenes.index(first)
        if j and _pull_cut(scenes[j - 1], first, rid) and pre is not None:
            _move_cut(pre, sc, RECIPES[rid]["pre_shot"])   # the extra time goes to the main shot, the pre-shot keeps its length
        if pre is not None:
            _restore_pre(pre, sc, RECIPES[rid]["pre_shot"])
    models.retime(p)
    n = 0
    story = None
    for i, sc in enumerate(scenes):
        rid = (sc.get("recipe") or {}).get("id")
        if rid not in BUILD:
            continue
        if p.get('motion_version') == 2:
            sc['motion_version'] = 2
        if rid in ("vanish_json", "ship_beat") or (sc.get('motion_version') == 2 and rid in ('route_map','lost_map','place_map','theory_map')):
            from . import vanish
            story = story or vanish.story_facts(p)
            sc["story"] = story
        apply_scene(sc)
        finish_validity(sc)
        polish(sc, "manual_" + rid)
        n += 1
        pre = scenes[i - 1] if rid in PRE and scenes[i - 1].get("recipe_of") == sc["id"] else None
        if pre is not None:
            # a silent lead-in asks nothing itself: before a question it is a symbolic image (interpretation)
            pre["validity"] = "interpretation" if sc.get("validity") == "question" else sc.get("validity", "fact")
            kept = _kept(pre)
            PRE[rid](pre, sc["recipe"].get("params") or {})
            pre["layers"] += kept
            finish_validity(pre)
            polish(pre, "manual_%s_pre" % rid)
    for sc in scenes:  # a non-recipe scene whose end moved (pulled cut) gets its timings recompiled
        if not (sc.get("recipe") or {}).get("id") and not sc.get("recipe_of"):
            compile_scene(sc)
    models.retime(p)
    if p.get('motion_version') == 2:
        from .motion_v2 import prepare
        prepare(p)
    return n


# ------------------------------------------------------------------ shots the story needs, even when the LLM did not ask
NEVER_ARRIVED = ("tidak pernah tiba", "tak pernah tiba", "tidak pernah sampai", "tak pernah sampai", "tak sampai", "tidak sampai",
                 "tidak pernah tiba", "never arrived", "tak pernah mencapai", "tidak pernah mencapai")
HEADING = ("menuju", "tujuan", "hendak ke", "dalam perjalanan ke")
VANISH_WORDS = ("hilang", "lenyap", "tak pernah tiba", "tidak pernah tiba", "tak sampai", "tidak sampai", "tidak ditemukan", "tak ditemukan")
CARGO_WORDS = ("muatan", "kargo", "palka", "mengangkut")
ORE_WORDS = ("bijih", "mangan", "batu bara", "batubara", "besi")
CASK_WORDS = ("tong", "alkohol", "barel", "anggur")
CRATE_WORDS = ("peti", "kotak", "karung")
AGROUND_WORDS = ("kandas", "terdampar", "karam", "menabrak karang")
APPROACH_WORDS = ("tim penyelamat", "penyelamat", "naik ke", "menaiki", "mendekati kapal", "bisa naik")
REMOVED_WORDS = ("disingkirkan", "diledakkan", "dihancurkan", "ditenggelamkan", "dibongkar")
DATE_RE = re.compile(r"\b\d{1,2} (?:Januari|Februari|Maret|April|Mei|Juni|Juli|Agustus|September|Oktober|November|Desember)(?: \d{4})?\b")


def place_event(low):
    if any(w in low for w in REMOVED_WORDS):
        return "removed"
    if any(w in low for w in APPROACH_WORDS):
        return "approach"
    if any(w in low for w in AGROUND_WORDS):
        return "aground"
    return None


VOYAGE_THEORY = ("meninggalkan kapal", "diarahkan", "sengaja", "ditinggalkan", "terbawa arus", "hanyut")
UNSURE = ("tidak memastikan", "tidak pasti", "belum pasti", "tak dipastikan")
WAR_WORDS = ("perang", "serangan", "torpedo", "kapal selam", "u-boat", "musuh", "ranjau")
DISPROVED = ("tidak mendukung", "tidak terbukti", "dibantah", "tidak ada bukti", "tak terbukti")
SEA_WORDS = ("kapal", "laut", "pelayaran", "berlayar", "samudra", "pelabuhan", "ship")


def _drop_card(sc):
    """A shot that is its own picture (map, counter) does not get an AI / footage card over it."""
    n = (sc.get("image") or {}).get("name", "")
    sc["layers"] = [l for l in sc["layers"] if not (l["id"].startswith(("ai_", "ai_dim_", "lbl_ai_")) and n and l["id"].endswith(n))]
    if (sc.get("image") or {}).get("source") in ("ai", "footage"):
        sc["image"] = {"source": "recipe"}


def _reached(text, whole, places):
    if not any(w in whole for w in NEVER_ARRIVED):
        return None
    low = text.lower()
    for k, p in enumerate(places):
        i = low.find(p["cue"])
        if k and i > 0 and any(h in low[max(0, i - 25):i] for h in HEADING):
            return k
    return None


MARY_ONLY = ("log_page",)   # their pictures (logbook rows, newspaper article) are about Mary Celeste


def is_mary_celeste(p):
    return "mary celeste" in ((p.get("title") or "") + " " + (p.get("topic") or "")).lower()


def auto_recipes(p, title=""):
    """Give a scene the hand-built shot its words call for when the LLM left it as a plain kit:
    first scene of a sea story -> title_fog; a voyage between named places -> route_map (real map, moving ship);
    'N orang' -> crowd_count; a myth about a sea area -> myth_map; another myth -> myth_newspaper. Each shot once."""
    from . import geomap
    scenes = [s for s in p["scenes"] if not s.get("recipe_of")]
    used = {(s.get("recipe") or {}).get("id") for s in scenes}
    whole = (title + " " + " ".join(s.get("narration", "") for s in scenes)).lower()
    sea = any(w in whole for w in SEA_WORDS)
    log = []
    n_place = sum(1 for s2 in scenes if (s2.get("recipe") or {}).get("id") == "place_map")

    def give(i, sc, rid, pr):   # (place_map / ai_scene may repeat; the others once)
        set_recipe(sc, rid, pr)
        if not RECIPES[rid].get("picture"):
            _drop_card(sc)
        used.add(rid)
        log.append("scene %d: shot otomatis %s" % (i + 1, rid))

    def map_ending():
        """The route marks where the voyage ended (lost on a leg / ran aground): the closing shot can stay on that map."""
        for s2 in scenes:
            r2 = s2.get("recipe") or {}
            if r2.get("id") == "route_map":
                pr2 = r2.get("params") or {}
                n = len(_places(pr2, s2))
                return n >= 2 and (bool(pr2.get("stranded")) or 0 < int(pr2.get("reached") or n) < n)
        return False

    if "route_map" in used and map_ending():   # the closing shot on the same map reads better than an anonymous horizon
        for i, sc in enumerate(scenes):
            r = sc.get("recipe") or {}
            if r.get("id") in ("vanish_horizon", "silhouettes_to_empty") and i == len(scenes) - 1:
                rp = r.get("params") or {}
                people = rp.get("count") if r["id"] == "silhouettes_to_empty" else (people_count(whole) or 0)
                set_recipe(sc, "lost_map", {"text": rp.get("text", ""), "cue": rp.get("cue", ""), "people": min(12, int(people or 0))})
                _drop_card(sc)
                used.add("lost_map")
                log.append("scene %d: penutup di peta (lost_map)" % (i + 1))
    for i, sc in enumerate(scenes):
        if (sc.get("recipe") or {}).get("id"):
            continue
        text = sc.get("narration", "")
        low = text.lower()
        v = sc.get("validity", "fact")
        ost = [l["text"] for l in sc["layers"] if l.get("type") == "text" and l["id"].startswith("llm_text_")]
        if i == len(scenes) - 1 and i and sea and v in ("question", "interpretation") and "vanish_horizon" not in used \
                and any(w in whole for w in VANISH_WORDS):
            if "route_map" in used and map_ending():   # the voyage is already on a map: end on that map
                give(i, sc, "lost_map", {"text": ost[0] if ost else "", "people": min(12, people_count(whole) or 0)})
            else:
                give(i, sc, "vanish_horizon", {"text": ost[0] if ost else "", "kind": ship_kind(whole)})
            continue
        if v == "theory" and "route_map" in used and "theory_map" not in used and any(w in low for w in VOYAGE_THEORY):
            give(i, sc, "theory_map", {"label": ost[0] if ost else "Dugaan", "cue_no": next((w for w in DISPROVED + UNSURE if w in low), "")})
            continue
        if v == "theory" and "war_theory" not in used and any(w in low for w in WAR_WORDS):
            no = next((w for w in DISPROVED if w in low), None)
            give(i, sc, "war_theory", {"label": ost[0] if ost else "Dugaan serangan", "cue": next(w for w in WAR_WORDS if w in low),
                                       "cue_no": no or ""})
            continue
        cargo_word = next((w for w in CARGO_WORDS if w in low), None)
        if cargo_word and i and v == "fact" and "cargo_hold" not in used and "hold_lantern" not in used:
            what = next((w for w in ORE_WORDS + CASK_WORDS + CRATE_WORDS if w in low), cargo_word)
            kind = "ore" if what in ORE_WORDS else "casks" if what in CASK_WORDS else "crates"
            pr = {"kind": kind, "label": ost[0] if ost else "Muatan", "cue": what}
            if kind == "casks":
                give(i, sc, "hold_lantern", {"label_1": pr["label"], "cue_1": what})
            else:
                give(i, sc, "cargo_hold", pr)
            continue
        here = geomap.places_in(text)
        if i == 0 and sea and (sc.get("image_prompt") or "").strip() and "title_fog" not in used and "ai_scene" not in used:
            # open on the scene's own picture, brought to life (the fog opening stands in until the picture is made)
            storm = any(w in whole for w in ("gelombang", "ombak", "badai", "angin kencang"))
            give(i, sc, "ai_scene", {"title": ost[0] if ost else title.split("—")[0].strip().upper(),
                                     "subtitle": ost[1] if len(ost) > 1 else (here[0]["name"] if here else ""), "fx": "storm" if storm else "calm"})
            continue
        if i == 0 and sea and "title_fog" not in used:
            give(i, sc, "title_fog", {"title": ost[0] if ost else title.split("—")[0].strip(), "subtitle": ost[1] if len(ost) > 1 else ""})
            continue
        if v == "myth":
            if "bermuda" in low and "myth_map" not in used:
                give(i, sc, "myth_map", {"name": "Segitiga Bermuda"})
            elif "myth_newspaper" not in used:
                claim = re.split(r"(?i)\b(?:konon|menurut cerita|menurut legenda|kabarnya)\b[,\s]*", text.split(".")[0])[-1]
                give(i, sc, "myth_newspaper", {"headline": " ".join(claim.split()[:12]), "cue_source": "dikonfirmasi"})
            continue
        places = geomap.places_in(text)
        if len(places) >= 2 and v in ("fact", "interpretation") and "route_map" not in used:
            pr = {"places": places, "title": ("Rute " + title.split("—")[0].strip()) if title else ""}
            r = _reached(text, whole, places)
            if r:
                pr["reached"] = r
            give(i, sc, "route_map", pr)
            continue
        ev = place_event(low)
        if v == "fact" and i and ev == "removed" and (sc.get("image_prompt") or "").strip():   # the wreck: its picture, not a map
            give(i, sc, "ai_scene", {"event": "removed", "label": "Bangkai disingkirkan",
                                     "cue": next((w for w in REMOVED_WORDS if w in low), ""), "fx": "calm"})
            continue
        if v == "fact" and i and sea and n_place < 2 and ev in ("approach", "aground") and (len(here) == 1 or ("route_map" in used and not here)):
            pr = {"event": ev}
            if here:
                pr["place"] = here[0]
            d = DATE_RE.search(text)
            if d:
                pr["date"] = d.group(0)
            if ev == "approach":
                w2 = next((w for w in ("naik", "sampai", "tiba") if w in low), "")
                pr.update({"label_1": "Gelombang tinggi" if any(w in low for w in ("gelombang", "ombak", "badai")) else "",
                           "cue_1": "gelombang", "label_2": "Tim naik ke kapal" if w2 else "", "cue_2": w2})
            elif ev == "removed":
                w2 = next((w for w in REMOVED_WORDS if w in low), "")
                pr.update({"label_2": "Bangkai disingkirkan", "cue_2": w2})
            elif ev == "aground":
                pr.update({"label_2": "Kandas", "cue_2": next((w for w in AGROUND_WORDS if w in low), "")})
            give(i, sc, "place_map", pr)
            n_place += 1
            continue
        n = people_count(text)
        if n and i and "crowd_count" not in used:
            pr = {"count": n, "cue": str(n), "label": "orang di kapal" if "kapal" in low else "orang"}
            if any(w in low for w in ("berbeda", "sumber lain", "tidak pasti", "perkiraan")):
                pr.update({"note": "Jumlah pasti berbeda antar sumber", "cue_note": next(w for w in ("berbeda", "sumber lain", "tidak pasti", "perkiraan") if w in low)})
            give(i, sc, "crowd_count", pr)
    return log
