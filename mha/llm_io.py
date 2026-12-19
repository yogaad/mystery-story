"""Exchange with any outside LLM (ChatGPT, Claude, Gemini, ...) through copy-paste JSON.

  research_prompt(topic, ...)  -> {"prompt": str, "request": dict}
        A self-contained prompt for a deep-search / deep-research run: the task, the fact/myth/theory rules, the
        visual dictionary (only ids the engine knows) and the exact JSON shape to answer with (MHA_IMPORT_V1).
  extract_json(text)           -> dict   (tolerates ```json fences and prose around the object)
  check(data)                  -> {"errors": [...], "warnings": [...]}
  import_into(project, data)   -> project: sources, research notes, script, then scenes built by the storyboard
        generator from the script; per-scene hints (kit, camera, transition, atmosphere, image prompt, on-screen
        text) are applied only when they name ids from the dictionary, otherwise reported as warnings.
"""
import json
import re

from .scriptgen import MARKERS
from .validator import ANSWER_WORDS, CERTAIN_WORDS
from . import autofix, footage, library, models, recipes, scene_ops, scene_images
from .compile import compile_scene

FORMAT = "MHA_IMPORT_V1"
BEAT_TYPES = ("title", "label", "marker", "sail", "sink", "call", "wave", "stamp", "count", "people", "paper", "flash", "sideship", "explode", "fall", "radar", "whiteout", "snow", "vanish", "shake", "tent", "fly", "drive", "climb", "camp", "sidevehicle")   # beats the HyperFrames renderer (mha/hf_export.py) plays
STAGE_KINDS = ("sky", "mountain", "night", "sea", "road", "image")

VALIDITY = ["fact", "myth", "theory", "interpretation", "question"]
BEATS = ["hook", "context", "escalation", "evidence", "contradiction", "myth", "theory", "climax", "open_ending"]
RELIABILITY = ["primer", "sekunder", "tersier", "fiksi", "tidak jelas"]


def dictionary_digest():
    """The ids an outside LLM may use, with one short label each (kept small enough to paste)."""
    kits = library.scene_kits()
    cams = library.camera_presets()
    trs = library.transitions()
    atm = library.atmosphere_presets()
    objs = library.object_library()
    tpl = library.story_templates()
    snd = library.sound_library()["sounds"]
    return {
        "story_templates": {k: v.get("label", k) for k, v in tpl.items()},
        "scene_kits": {k: "%s (%s)" % (v.get("label", k), v.get("mood", "")) for k, v in kits.items()},
        "camera_presets": {k: "%s: %s" % (v.get("label", k), v.get("reason", "")) for k, v in cams.items()},
        "transitions": {k: "%s: %s" % (v.get("label", k), v.get("use_when", "")) for k, v in trs.items()},
        "atmospheres": {k: v.get("label", k) for k, v in atm.items()},
        "objects": {k: v.get("label", k) for k, v in objs.items()},
        "sounds": {k: v.get("label", v.get("name", k)) for k, v in snd.items() if not v.get("disabled")},
        "footage_tags": footage.tag_digest(),
        "shot_recipes": recipes.digest(),
    }


def example():
    """The answer shape, filled with the standard of 'Mary Celeste (rough cut v2, tujuh catatan)': every key piece of
    evidence gets its own scene, every recipe that fits is used, scenes with people acting ask for a picture."""
    S = ["src_gib", "src_begg"]
    script = [
        (1, "Desember 1872, awak kapal Dei Gratia melihat sebuah kapal berlayar sendirian di Atlantik, antara Azores dan Portugal.", "fact", "hook", S),
        (2, "Mereka mendayung mendekat dan naik ke geladaknya. Tak seorang pun ada di sana.", "fact", "escalation", S),
        (3, "Namanya Mary Celeste. Kapal itu berangkat dari New York menuju Genoa dengan sepuluh orang di dalamnya.", "fact", "context", S),
        (4, "Muatannya, 1.701 tong alkohol, hampir utuh. Persediaan makanan dan air cukup untuk enam bulan.", "fact", "evidence", S),
        (5, "Satu-satunya sekoci hilang. Di palka ada air setinggi kira-kira satu meter.", "fact", "evidence", S),
        (6, "Makanan yang masih hangat di meja? Itu rekaan, bukan catatan sidang. Cerpen fiksi Conan Doyle membuat kisah ini terkenal.", "myth", "contradiction", ["src_doyle"]),
        (7, "Ada yang menduga uap alkohol dari tong yang bocor membuat kapten takut kapal meledak, lalu semua turun ke sekoci.", "theory", "theory", ["src_begg"]),
        (8, "Catatan terakhir di buku log ditulis 25 November, dekat pulau Santa Maria di Azores.", "fact", "climax", S),
        (9, "Sepuluh orang itu tidak pernah ditemukan. Apa yang membuat mereka meninggalkan kapal yang masih bisa berlayar?", "question", "ending", []),
    ]
    scenes = [
        {"scene": 1, "recipe": "title_fog", "recipe_params": {"title": "MARY CELESTE", "subtitle": "Atlantik Utara · 1872"},
         "image_prompt": "Wide-medium shot from the sea surface of the brigantine Mary Celeste drifting alone, hull filling the lower two thirds of the frame, torn half-set sails, rigging hanging loose, flat grey Atlantic swell, low overcast dawn light, documentary, 1872",
         "footage_tags": [], "picture": True, "visual_note": "kapal sendirian, lalu foto/gambar kapal setelah judul"},
        {"scene": 2, "kit": "ship_deck_empty", "camera": "slow_push_in", "transition_in": "cut", "picture": True,
         "image_prompt": "Medium shot from the rowing boat: two sailors in wool caps and oilskins, seen from behind, hands on the rail of the same brigantine, boarding the empty deck, wet planks and coiled rope in the foreground, same cold overcast dusk light, documentary, 1872",
         "visual_note": "orang beraksi (mendayung, naik kapal): WAJIB picture true + image_prompt aksi itu"},
        {"scene": 3, "recipe": "route_map", "recipe_params": {"label_a": "A — New York", "label_b": "B — Genoa (tujuan)",
         "label_found": "Area penemuan · Desember 1872", "title": "Rute Mary Celeste", "cue_a": "New York", "cue_b": "Genoa"},
         "image_prompt": "Close-up of a yellowed 1870s nautical chart of the North Atlantic on a captain's table, brass dividers and a pencilled route line from New York toward Genoa, same warm lantern light, documentary"},
        {"scene": 4, "recipe": "hold_lantern", "recipe_params": {"label_1": "1.701 tong alkohol", "label_2": "Makanan & air 6 bulan",
         "cue_1": "tong", "cue_2": "makanan"}, "image_prompt": "Close-up inside the dark hold of the same brigantine: rows of lashed oak casks, rope lashings and a hanging lantern throwing amber light on damp wood, documentary, 1872"},
        {"scene": 5, "recipe": "deck_discovery", "recipe_params": {},
         "image_prompt": "Medium close shot of the empty wooden cradle where the lifeboat stood on the same deck, cut davit ropes dangling, cold dusk light, documentary, 1872"},
        {"scene": 6, "recipe": "myth_newspaper", "recipe_params": {"question": "Sarapan masih hangat?", "source_1": "Fiksi: Conan Doyle, 1884",
         "cue_source": "Doyle"}, "image_prompt": "Close-up of a Victorian magazine page lying on a dark desk, an engraved illustration of a pale ghost ship under full sail, sepia paper texture and torn edges, soft lamp light, illustration, myth"},
        {"scene": 7, "kit": "ship_hold_barrels", "camera": "parallax_drift", "transition_in": "cut", "atmosphere": "fog_light", "picture": True,
         "image_prompt": "Close shot of the same casks in the dark hold, faint pale vapour curling up from one leaking cask, blue haze, silhouettes only, possible, unconfirmed",
         "visual_note": "teori: siluet saja, label TEORI otomatis",
         "beats": [{"type": "label", "cue": "uap", "for": 3, "text": "Uap alkohol?", "y": 500}, {"type": "flash", "cue": "meledak"}]},
        {"scene": 8, "recipe": "log_page", "recipe_params": {"label": "Catatan terakhir · 25 November 1872", "cue": "25 November"},
         "image_prompt": "Extreme close-up of the ship's logbook open on the captain's table, last handwritten entry dated 25 November, ink smudged, same lantern light, documentary"},
        {"scene": 9, "recipe": "silhouettes_to_empty", "recipe_params": {"count": 10, "text": "10 orang tak pernah ditemukan"},
         "image_prompt": "Medium shot of the same empty deck at last light, ten pegs on the empty rail, the sea grey and still behind, symbolic, documentary, 1872"},
    ]
    return {
        "format": FORMAT,
        "_catatan": "CONTOH KUALITAS (Mary Celeste). Untuk topik lain: tiru BENTUK dan KELENGKAPANNYA, jangan salin isinya.",
        "title": "Mary Celeste — kapal yang berlayar sendirian",
        "target_seconds": 90, "word_range": [95, 165],
        "visual_bible": "The brigantine Mary Celeste, two-masted, dark hull with a white stripe, patched grey sails; crew in 1870s wool caps and oilskins, always seen from behind or as silhouettes; cold overcast Atlantic, dawn-to-dusk grey light with warm lantern light below deck; palette grey, slate blue, sepia, amber; documentary 1872",
        "topic": "Kapal Mary Celeste ditemukan kosong di Atlantik, Desember 1872",
        "mystery_type": "kapal hilang",
        "template_id": "ship_vanished",
        "sources": [
            {"id": "src_gib", "title": "Berkas sidang Vice-Admiralty Court Gibraltar (salvage hearing)", "author": "", "year": 1873,
             "reliability": "primer", "url": "https://...", "note": "kondisi kapal, muatan, sekoci, air di palka, buku log"},
            {"id": "src_begg", "title": "Mary Celeste: The Greatest Mystery of the Sea", "author": "Paul Begg", "year": 2005,
             "reliability": "sekunder", "url": "https://...", "note": "kronologi, teori uap alkohol"},
            {"id": "src_doyle", "title": "J. Habakuk Jephson's Statement", "author": "Arthur Conan Doyle", "year": 1884,
             "reliability": "fiksi", "url": "https://...", "note": "asal mitos 'sarapan masih hangat'"}],
        "research_notes": [{"text": "Buku log: entri terakhir 25 November 1872 dekat Santa Maria, Azores.", "validity": "fact",
                            "source_ids": ["src_gib"], "beat": "climax", "priority": 1}],
        "script": [{"scene": n, "text": t, "validity": v, "beat": b, "source_ids": src} for n, t, v, b, src in script],
        "scenes": scenes,
        "thumbnail": {"image_prompt": "Wide-medium shot of the same brigantine adrift on a grey Atlantic at dawn, torn sails, hull filling the frame, documentary, 1872",
                      "cta": "KAPAL UTUH. | 10 ORANG HILANG | KE MANA?"},
        "open_questions": ["hal yang belum terverifikasi"],
    }


def research_prompt(topic, language="id", words=(130, 150), seconds=60, template_id=None, notes=""):
    d = dictionary_digest()
    req = {"format": FORMAT, "topic": topic, "language": language, "target_seconds": seconds,
           "word_range": list(words), "template_hint": template_id, "validity": VALIDITY, "beats": BEATS,
           "source_reliability": RELIABILITY, "dictionary": d,
           "answer_shape": dict(example(), target_seconds=seconds, word_range=list(words))}
    rules = [
        "Lakukan riset mendalam (deep search) dari sumber primer dan sekunder yang bisa dicek; cantumkan URL.",
        "Pisahkan setiap klaim: fact (didukung sumber), myth (cerita populer/fiksi, sebut asal-usulnya), theory (dugaan, "
        "sebut siapa yang mengusulkan), interpretation, question (yang belum terjawab).",
        "Jangan mengarang kutipan, angka, tanggal, atau nama. Jika sumber berbeda pendapat, tulis keduanya di research_notes "
        "dan pakai yang paling aman di naskah (atau jangan sebut detail itu).",
        "Naskah narasi bahasa %s, %d–%d kata total (video MAKSIMAL %d detik; cerita lengkap dan valid lebih penting daripada "
        "durasi pas), kalimat pendek yang enak diucapkan TTS; angka ditulis angka."
        % ("Indonesia" if language == "id" else language, words[0], words[1], seconds),
        "Kelompokkan kalimat ke scene dengan field 'scene' (7–12 scene). Kalimat myth/theory diberi validity yang benar.",
        "KELENGKAPAN CERITA (lihat answer_shape, standar kualitas kami): urutan hook → penemuan/orang beraksi → konteks → "
        "SETIAP bukti kunci di sumber dapat SCENE SENDIRI (mis. muatan, sekoci, buku log / catatan terakhir, dokumen sidang, foto) → "
        "mitos yang dibantah → teori (dengan nama pengusulnya) → bukti paling akhir → pertanyaan terbuka. Jangan menggabungkan "
        "dua bukti dalam satu scene; jangan melewatkan buku log / catatan / dokumen bila sumber menyebutnya.",
        "ALUR HARUS RINGKAS DAN KRONOLOGIS (satu benang cerita, tidak loncat-loncat): scene 1 boleh membuka di momen paling "
        "misterius; scene 2 kembali ke awal dan setelah itu cerita MAJU URUT waktu sampai akhir. Setiap scene dibuka dengan "
        "penghubung waktu/sebab yang jelas ('Dua hari sebelumnya', 'Empat hari kemudian', 'Saat tim naik ke geladak', 'Karena itu'). "
        "Satu scene = satu langkah cerita; jangan kembali ke kejadian yang sudah lewat. Semua FAKTA dulu (urut waktu), baru "
        "teori resmi, lalu mitos/cerita populer yang dibantah, lalu bukti terakhir dan pertanyaan penutup.",
        "PETA DI TEMPAT YANG COCOK (perbanyak, tapi TIDAK semua scene): pakai peta untuk perjalanan (route_map + 'reached' + "
        "'stranded' bila kandas), satu lokasi peristiwa seperti penyelamatan/kandas (place_map, maks 2x, isi 'date'), teori urutan "
        "kejadian (theory_map), mitos wilayah laut (myth_map), dan PENUTUP (lost_map dengan 'people' = jumlah orang hilang). Isi "
        "koordinat lat/lon setiap tempat. Kira-kira separuh scene di peta; scene lain gambar.",
        "PEMBUKA dan benda nyata (kapal di badai, kapal kandas, bangkai) memakai ai_scene: gambar AI scene itu dianimasikan layar "
        "penuh (air bergerak, hujan, kilat, asap). Jadi image_prompt scene itu harus menggambarkan PERSIS momennya, komposisi vertikal "
        "dengan air/laut di sepertiga bawah.",
        "GAMBAR: scene yang menceritakan orang beraksi (mendayung, naik kapal, memeriksa, mencari) atau benda khusus yang tidak "
        "ada di recipe/kit WAJIB 'picture': true dengan image_prompt yang menggambarkan PERSIS aksi/benda itu "
        "(mis. 'two sailors climbing aboard an empty brigantine'). Maksimal 5 scene picture per video; aplikasi memprioritaskannya.",
        "ATURAN VALIDASI NASKAH (aplikasi menolak naskah yang melanggar): "
        "(a) kalimat theory WAJIB memuat salah satu: %s; "
        "(b) kalimat myth WAJIB memuat salah satu: %s; "
        "(c) theory/myth DILARANG memakai: %s; "
        "(d) kalimat fact tidak boleh memakai kata dugaan/mitos di atas dan WAJIB punya source_ids; "
        "(e) setiap scene minimal 6 kata narasi; scene question minimal 9 kata; "
        "(f) scene terakhir berupa pertanyaan terbuka (validity question), jangan memberi jawaban pasti (%s); "
        "(g) total kata HARUS di dalam word_range — hitung ulang sebelum menjawab."
        % (", ".join(MARKERS["theory"][:7]), ", ".join(MARKERS["myth"][:7]), ", ".join(CERTAIN_WORDS[:7]), ", ".join(ANSWER_WORDS[:4])),
        "Untuk scenes[], HANYA pakai id dari 'dictionary' (scene_kits, camera_presets, transitions, atmospheres). "
        "Kalau tidak ada yang cocok, kosongkan field itu dan jelaskan di visual_note.",
        "WAJIB: 'visual_bible' (satu paragraf bahasa Inggris, 40-70 kata) = pegangan visual SELURUH cerita: kapal/benda utama (bentuk, warna, "
        "ciri khas), kostum dan era orang (selalu dari belakang/siluet), lokasi, cuaca, waktu hari, palet warna, gaya. Ia dipasang "
        "di depan setiap gambar supaya semua gambar terlihat dari dunia yang sama.",
        "WAJIB: setiap scene punya 'image_prompt' (bahasa Inggris, 2-3 kalimat DETAIL, 30-60 kata, tanpa teks di gambar): urutannya "
        "(1) jenis bidikan + jarak: medium shot / close-up / extreme close-up / over-the-shoulder, subjek mengisi minimal 60% frame, "
        "JANGAN wide/jauh/panorama kecuali scene pembuka; (2) subjek + aksi PERSIS seperti narasi scene itu; (3) latar, benda, "
        "foreground dan tekstur; (4) cahaya dan waktu hari; (5) penanda kontinuitas: sebut 'the same <benda/kapal/lokasi> as before' "
        "dan pakai nama/ciri dari visual_bible. Gambar scene berikutnya harus terasa kelanjutan scene sebelumnya (benda, "
        "orang, lokasi, cahaya sama) kecuali ceritanya memang pindah tempat atau waktu: tulis perpindahan itu di prompt. "
        "Jangan minta tulisan yang terbaca (isi surat, tanggal di buku log, judul koran, papan nama): model menggambar huruf acak; "
        "gambarkan bendanya saja, isinya biar jadi teks/label scene. Jangan sebut gaya/medium (aplikasi menambahkannya sendiri); "
        "sepertiga bawah frame tenang karena dipakai caption. "
        "JANGAN pakai kata cartoon/anime/photorealistic/3d render/face close-up; "
        "fact pakai kata 'documentary', theory pakai 'possible, unconfirmed', myth pakai 'illustration, myth'. "
        "Tambahkan 'footage_tags' (maks 4) HANYA dari dictionary.footage_tags "
        "bila ada footage foto kami yang cocok dengan isi scene; kalau tidak ada yang cocok, kosongkan []. Aplikasi memakai footage "
        "lebih dulu dan baru membuat gambar dari image_prompt jika tidak ada footage yang cocok.",
        "ANIMASI PER DETIK (storyboard): tiap scene boleh punya 'stage' (panggung) dan 'beats' = aksi animasi yang dipatenkan ke momen narasi: "
        "{\"type\", \"cue\": kata di narasi scene itu tempat aksi MULAI (a), \"for\": durasi detik (a -> b), ...parameter}. "
        "Koordinat x,y boleh berupa pecahan frame (0-1): x 0.5 = tengah, y 0.5 = tengah vertikal. "
        "'stage': {\"kind\": sky (langit+awan) | mountain (gunung+salju) | road (jalan raya malam, tampak samping) | night | sea | image (gambar AI), "
        "\"tone\": day|dusk|storm|night}. Tanpa stage dan tanpa recipe, scene memakai gambar AI. "
        "type beat: title (text, sub); label (text, y); marker (x, y, text); stamp (text); count (to, label); people (n); paper (headline); flash; "
        "call (kind radio|phone, text: telepon/radio berdering lalu sinyal hilang); radar (bx, by posisi titik di layar radar 0-1, lost_at detik: titik lenyap, teks KONTAK HILANG); "
        "fly (pesawat melintas langit, stage sky); drive (mobil melintas di jalan, stage road); fall (vehicle plane|car|ship jatuh dari x0,y0 ke x1,y1, spin); "
        "explode (x, y, scale: bola api, gelombang kejut, puing, asap, layar bergetar); shake (amp, rumble true = longsor); "
        "climb (pendaki naik zigzag di stage mountain, to 0-1); camp (tenda menyala, at 0-1); whiteout (badai salju memutih); snow (salju); "
        "vanish (vehicle plane|car dan x, y: kendaraan lenyap dengan riak debu); sail/sink (rute di peta); sideship (kapal samping, hit, berg). "
        "Suara (SFX: ledakan, mesin, siulan jatuh, ping radar, angin badai, gemuruh, ban berdecit) dipasang OTOMATIS dari beat: jangan menulis suara. "
        "Peta untuk pesawat/mobil: recipe route_map dengan params.vehicle = plane atau car (koordinat lat/lon tiap tempat), hanya bila rutenya panjang (lebih dari 150 km); "
        "rute lokal pendek (kota ke ngarai, jalan desa) JANGAN pakai peta: pakai stage road dengan beat drive lalu vanish. "
        "Pakai beat untuk momen kunci saja: berangkat/berjalan ke tujuan, pesan/telepon terakhir, jatuh/meledak/tenggelam/lenyap, bukti yang muncul. "
        "Maksimal 3 beat per scene; satu efek besar (explode/fall/whiteout) per cerita pendek. Beat call, radar, paper, count tidak boleh tumpang tindih waktunya: pilih satu per momen.",
        "Pakai SETIAP recipe dari dictionary.shot_recipes yang isinya cocok dengan cerita (shot buatan tangan: peta rute geografis "
        "untuk rute MANA PUN dengan koordinat lat/lon tiap tempat, jumlah orang (crowd_count), mitos wilayah laut (myth_map), palka, "
        "koran mitos, buku log, dek penemuan, siluet penutup) dan isi SEMUA 'recipe_params'; cue = kata yang "
        "benar-benar ada di narasi scene itu. Satu recipe paling banyak dipakai sekali per video (kecuali place_map: sampai 3x). Scene dengan recipe tidak "
        "perlu kit/on_screen_text (recipe sudah membawa teks layarnya). Scene lain tetap pakai kit.",
"WAJIB: 'thumbnail' berisi 'image_prompt' (gambar paling memancing rasa penasaran, bahasa Inggris, tanpa teks) dan "
        "'cta' 5–7 kata total, 2–3 baris dipisah '|', huruf kapital, baris terakhir berupa pertanyaan pendek.",
        "Tidak ada adegan sadis, darah, atau jenazah kecuali fakta sejarah mengharuskannya; jangan menggambarkan nasib "
        "orang hilang sebagai kepastian.",
        "Balas HANYA dengan satu objek JSON sesuai 'answer_shape' (format %s), tanpa teks lain." % FORMAT,
    ]
    prompt = ("Kamu adalah peneliti sejarah dan penulis naskah video misteri dokumenter 9:16.\n"
              "Topik: %s\n%s\nAturan:\n%s\n\nData (JSON):\n%s\n"
              % (topic, ("Catatan dari pengguna: " + notes + "\n") if notes else "",
                 "\n".join("%d. %s" % (i + 1, r) for i, r in enumerate(rules)), json.dumps(req, ensure_ascii=False, indent=1)))
    return {"prompt": prompt, "request": req}


def extract_json(text):
    if isinstance(text, dict):
        return text
    t = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", t, re.S)
    if m:
        t = m.group(1)
    else:
        a, b = t.find("{"), t.rfind("}")
        if a < 0 or b <= a:
            raise ValueError("Tidak ada objek JSON di teks yang ditempel")
        t = t[a:b + 1]
    try:
        return json.loads(t)
    except ValueError as e:
        # common LLM slips: trailing commas, smart quotes
        t2 = re.sub(r",\s*([}\]])", r"\1", t.replace("“", '"').replace("”", '"'))
        try:
            return json.loads(t2)
        except ValueError:
            raise ValueError("JSON tidak valid: %s" % e) from None


def check(data):
    errors, warnings = [], []
    if not isinstance(data, dict):
        return {"errors": ["Bukan objek JSON"], "warnings": []}
    if data.get("format") not in (None, FORMAT):
        warnings.append("format '%s' tidak dikenal; dibaca sebagai %s" % (data.get("format"), FORMAT))
    script = data.get("script") or []
    if not script:
        errors.append("script kosong: butuh daftar kalimat narasi")
    src_ids = {s.get("id") for s in data.get("sources") or []}
    for i, l in enumerate(script):
        if not (l.get("text") or "").strip():
            errors.append("script[%d] tanpa text" % i)
        if l.get("validity") not in VALIDITY:
            warnings.append("script[%d] validity '%s' tidak dikenal, dianggap 'fact'" % (i, l.get("validity")))
        if l.get("validity", "fact") == "fact" and not l.get("source_ids"):
            warnings.append("script[%d] fakta tanpa sumber: %s" % (i, (l.get("text") or "")[:50]))
        for s in l.get("source_ids") or []:
            if s not in src_ids:
                warnings.append("script[%d] menyebut sumber '%s' yang tidak ada di sources" % (i, s))
    if len((data.get("visual_bible") or "").split()) < 20:
        warnings.append("visual_bible kosong/terlalu pendek: gambar antar scene bisa tidak nyambung")
    th = data.get("thumbnail") or {}
    n = len((th.get("cta") or "").replace("|", " ").split())
    if not th:
        warnings.append("thumbnail tidak ada: video dibuat tanpa thumbnail di awal")
    elif not 5 <= n <= 7:
        warnings.append("thumbnail.cta %d kata (harus 5-7): thumbnail dilewati" % n)
    d = dictionary_digest()
    for sc in data.get("scenes") or []:
        for f, cat in (("kit", "scene_kits"), ("camera", "camera_presets"), ("transition_in", "transitions"), ("atmosphere", "atmospheres")):
            v = sc.get(f)
            if v and v not in d[cat]:
                warnings.append("scene %s: %s '%s' tidak ada di kamus, diabaikan" % (sc.get("scene"), f, v))
        if sc.get("recipe") and sc["recipe"] not in d["shot_recipes"]:
            warnings.append("scene %s: recipe '%s' tidak dikenal, diabaikan" % (sc.get("scene"), sc["recipe"]))
        ip = (sc.get("image_prompt") or "").strip()
        if not ip:
            warnings.append("scene %s: image_prompt kosong, gambar tidak bisa dibuat otomatis" % sc.get("scene"))
        elif len(ip.split()) < 20:
            warnings.append("scene %s: image_prompt hanya %d kata (minta 30-60: bidikan, subjek+aksi, latar, cahaya, kontinuitas)" % (sc.get("scene"), len(ip.split())))
        if ip and TEXT_IN_IMAGE.search(ip):
            warnings.append("scene %s: image_prompt minta tulisan di gambar (%s): model menggambar huruf acak, tulis isinya lewat label/teks scene"
                            % (sc.get("scene"), TEXT_IN_IMAGE.search(ip).group(0)))
        for t in sc.get("footage_tags") or []:
            if footage.norm_tag(t) not in d["footage_tags"]:
                warnings.append("scene %s: footage_tags '%s' tidak ada di footage, diabaikan" % (sc.get("scene"), t))
    # text rules the validator enforces later: catch them now, before the voice is recorded
    from .validator import has_word
    hit = lambda t, ws: [w for w in ws if has_word(t.lower(), w)]  # noqa: E731
    by_scene = {}
    for i, l in enumerate(script):
        t, v = l.get("text") or "", l.get("validity", "fact")
        by_scene.setdefault(l.get("scene"), []).append(l)
        if v == "theory" and not hit(t, MARKERS["theory"]):
            warnings.append("GAGAL VALIDASI · script[%d] teori tanpa 'mungkin/diduga/salah satu teori': %s" % (i, t[:50]))
        if v == "myth" and not hit(t, MARKERS["myth"]):
            warnings.append("GAGAL VALIDASI · script[%d] mitos tanpa 'menurut cerita/legenda/fiksi': %s" % (i, t[:50]))
        if v in ("theory", "myth") and hit(t, CERTAIN_WORDS):
            warnings.append("GAGAL VALIDASI · script[%d] %s memakai kata pasti: %s" % (i, v, ", ".join(hit(t, CERTAIN_WORDS))))
    for n, ls in by_scene.items():
        wc = sum(len((l.get("text") or "").split()) for l in ls)
        need = 9 if ls[0].get("validity") == "question" else 6
        if wc < need:
            warnings.append("scene %s hanya %d kata narasi (minimal %d): scene jadi terlalu pendek" % (n, wc, need))
    words = sum(len((l.get("text") or "").split()) for l in script)
    rng = data.get("word_range") or [0, 0]
    if script and rng[1] and not rng[0] <= words <= rng[1]:
        warnings.append("naskah %d kata, di luar word_range %d–%d yang diminta" % (words, rng[0], rng[1]))
    elif script and not rng[1] and not 100 <= words <= 190:
        warnings.append("naskah %d kata (target ±130–150 untuk 60 dtk)" % words)
    return {"errors": errors, "warnings": warnings, "words": words}


TEXT_IN_IMAGE = re.compile(r"(?i)\"[^\"]{3,}\"|\b(?:headline|caption|sign that (?:says|reads)|written|handwritten entry|entry dated|the words?)\b")


def fix_prompt(prompt, validity, style):
    """Make an LLM image prompt obey the project's style: drop forbidden words (e.g. 'cartoon'), add the words the
    validity needs (fact -> documentary, theory -> possible, unconfirmed ...) and the style keywords."""
    p = prompt.strip()
    for w in style.get("forbidden", []):
        p = re.sub(r"(?i)\b%s\w*[ -]*" % re.escape(w), "", p)   # \w*: "ghostly" goes with "ghost" (the validator matches substrings)
    vs = library.validity_styles().get(validity, {})
    for w in vs.get("forbidden_prompt_words", []):
        p = re.sub(r"(?i)\b%s\b" % re.escape(w), "", p)
    p = re.sub(r"\s{2,}", " ", re.sub(r"\s+([,.])", r"\1", p)).strip(" ,.")
    low = p.lower()
    add = []
    for w in style.get("keywords", [])[:3] + vs.get("required_prompt_words", []):
        if w.lower() not in low:
            add.append(w)
            low += " " + w.lower()
    if style.get("no_faces") and "no face" not in low:
        add.append("no faces")
    return (p[:1].upper() + p[1:] + (", " + ", ".join(add) if add else "")) if p else p


def import_into(project, data):
    """Fill project from an MHA_IMPORT_V1 object. Returns (project, report)."""
    from . import storyboard
    rep = check(data)
    if rep["errors"]:
        raise ValueError("; ".join(rep["errors"]))
    p = project
    if data.get("target_seconds"):
        p["settings"]["target_duration"] = float(data["target_seconds"])
        p["settings"]["duration_mode"] = "max"   # a maximum: a complete, valid story matters more than an exact length
    if isinstance(data.get("word_range"), list) and len(data["word_range"]) == 2:
        p["settings"]["word_min"], p["settings"]["word_max"] = int(data["word_range"][0]), int(data["word_range"][1])
    for k in ("title", "topic", "mystery_type"):
        if data.get(k):
            p[k] = data[k]
    if data.get("template_id") in library.story_templates():
        p["template_id"] = data["template_id"]
    p["visual_bible"] = (data.get("visual_bible") or "").strip()
    p["sources"] = [{"id": s.get("id") or "src_%d" % (i + 1), "title": s.get("title", ""), "year": s.get("year", ""),
                     "type": s.get("type", ""), "reliability": s.get("reliability") if s.get("reliability") in RELIABILITY else "sekunder",
                     "url": s.get("url", ""), "author": s.get("author", ""), "note": s.get("note", "")}
                    for i, s in enumerate(data.get("sources") or [])]
    p["research_notes"] = [{"id": "n%d" % (i + 1), "text": n.get("text", ""), "validity": n.get("validity") if n.get("validity") in VALIDITY else "fact",
                            "beat": n.get("beat") if n.get("beat") in BEATS else None, "source_ids": n.get("source_ids") or [],
                            "priority": int(n.get("priority") or 2)} for i, n in enumerate(data.get("research_notes") or [])]
    lines = []
    for i, l in enumerate(data["script"]):
        lines.append({"id": "l%d" % (i + 1), "text": l["text"].strip(), "validity": l.get("validity") if l.get("validity") in VALIDITY else "fact",
                      "beat": l.get("beat") if l.get("beat") in BEATS else None, "source_ids": l.get("source_ids") or [],
                      "scene": l.get("scene")})
    p.setdefault("script", {})
    groups = None
    if all(l.get("scene") is not None for l in lines):
        order, by = [], {}
        for l in lines:
            if l["scene"] not in by:
                order.append(l["scene"])
                by[l["scene"]] = []
            by[l["scene"]].append(l)
        groups = [by[k] for k in order]
    storyboard.generate(p, lines, groups=groups)
    hints = {sc.get("scene"): sc for sc in data.get("scenes") or []}
    keys = [g[0]["scene"] for g in groups] if groups else list(range(1, len(p["scenes"]) + 1))
    d = dictionary_digest()
    for sc, key in zip(p["scenes"], keys):
        h = hints.get(key)
        if not h:
            continue
        rid = h.get("recipe") if h.get("recipe") in d["shot_recipes"] else None
        if rid in recipes.MARY_ONLY and not recipes.is_mary_celeste(p):
            rid = None   # these two shots are drawn with Mary Celeste artwork: wrong for any other story
        if rid:
            pr = dict(h.get("recipe_params") or {})
            ost = h.get("on_screen_text") or []
            ost = [ost] if isinstance(ost, str) else ost
            if rid == "title_fog" and ost:   # on-screen text becomes the recipe's title / subtitle
                pr.setdefault("title", ost[0])
                if len(ost) > 1:
                    pr.setdefault("subtitle", ost[1])
            recipes.set_recipe(sc, rid, pr)
        if h.get("kit") in d["scene_kits"] and not rid:
            scene_ops.apply_kit(sc, h["kit"])
        if h.get("atmosphere") in d["atmospheres"]:
            scene_ops.apply_atmosphere(sc, h["atmosphere"])
        if h.get("camera") in d["camera_presets"]:
            sc["camera"]["preset"] = h["camera"]
        if h.get("transition_in") in d["transitions"]:
            sc["transition_in"] = {"type": h["transition_in"], "duration": library.transitions()[h["transition_in"]].get("duration", 0.0)}
        if h.get("image_prompt"):
            sc["image_prompt"] = fix_prompt(h["image_prompt"], sc.get("validity", "fact"), project["settings"].get("style", {}))
        if h.get("picture"):
            sc["picture"] = True
        if h.get("beats"):
            sc["beats"] = [dict(b) for b in h["beats"] if isinstance(b, dict) and b.get("type") in BEAT_TYPES]
        if isinstance(h.get("stage"), dict) and h["stage"].get("kind") in STAGE_KINDS:
            sc["stage"] = dict(h["stage"])
        if h.get("footage_tags"):
            sc["footage_tags"] = [t for t in footage.norm_tags(h["footage_tags"]) if t in d["footage_tags"]]
        if h.get("visual_note"):
            sc["staging"]["visual_note"] = h["visual_note"]
        ost = h.get("on_screen_text") or []
        ost = [ost] if isinstance(ost, str) else [str(x) for x in ost]   # a bare string used to be split into one layer per letter
        ost = [part.strip() for t in ost for part in (t.split(" · ") if len(t) > 26 else [t]) if part.strip()]   # long line: one line per part
        for j, txt in enumerate([] if rid else ost):
            t = models.new_layer("llm_text_%d" % j, "overlay", None, type="text", name=txt, position=[0.5, 0.1 + 0.05 * j], depth=0.0)
            t.update({"text": txt, "size": min(0.05 if j == 0 else 0.032, 0.88 / (len(txt) * 0.62)), "color": "#efe6d2", "align": "center", "font": "serif", "tracking": 0.0})
            sc["layers"].append(t)
        compile_scene(sc)
    th = data.get("thumbnail") or {}
    p["thumbnail_plan"] = {"image_prompt": fix_prompt(th.get("image_prompt") or "", "fact", project["settings"].get("style", {})),
                           "cta": (th.get("cta") or "").strip()} if th else None
    models.retime(p)
    # shots the story needs, even if the LLM did not ask; off for the daily run, whose gate already fixed every scene's
    # shot and the 60/40 storyboard (City of Glasgow: a picture scene naming Campbeltown became a place_map here)
    rep["auto_recipes"] = recipes.auto_recipes(p, data.get("title") or "") if p["settings"].get("auto_recipes", True) else []
    recipes.apply_project(p)
    rep["autofix"] = autofix.run(p)   # camera variety, transitions, motion, labels: no hand work needed
    # hand-built shots (v2) on the scenes that asked for a recipe, plus their silent pre-shots
    # footage first (no network); scenes that need an AI image are marked pending for "Buat gambar otomatis" in Produksi
    p["image_report"] = scene_images.prepare(p, generate=False)
    p["llm_import"] = {"format": FORMAT, "open_questions": data.get("open_questions") or [], "warnings": rep["warnings"]}
    models.retime(p)
    return p, rep
