# Mystery History Animator

Aplikasi lokal untuk membuat video animasi misteri sejarah 2D berlapis, vertikal 9:16, durasi maksimal 90 detik.
Alurnya: riset bertanda validitas, naskah, storyboard berlapis, editor timeline, validasi, export JSON, lalu render MP4 1080x1920.

Ada dua jalur render:
- **HyperFrames** (utama, sejak Desember 2026): `mha/hf_export.py` mengubah storyboard menjadi proyek HyperFrames (HTML ke video). Dipakai untuk video produksi.
- **Renderer Python** (`mha/engine/` + `mha/render.py`, Pillow + ffmpeg): jalur awal, masih dipakai untuk cerita uji, preview, dan test paritas.

Fakta, mitos, teori, interpretasi, dan pertanyaan terbuka dipisahkan dari catatan riset sampai ke tampilan di layar.

## Menjalankan di Mac

Kebutuhan: macOS dengan Python 3.9 atau lebih baru (`python3 --version`). Node.js hanya dibutuhkan untuk test paritas, dan boleh tidak ada.

```bash
cd ~/Downloads/mystery-history-animator    # folder hasil unzip
chmod +x run.sh render.sh                 # sekali saja
./dev.sh                                  # membuka http://localhost:7681 (port lain otomatis kalau terpakai)
```

Saat pertama kali dijalankan, `run.sh` membuat `.venv` lalu memasang Pillow, numpy, dan imageio-ffmpeg. ffmpeg sudah ikut terpasang, tidak perlu Homebrew. Tekan Ctrl+C untuk berhenti.

Opsi tambahan:
- `./run.sh --port 9000` untuk memakai port lain.
- `./run.sh --no-browser` agar browser tidak dibuka otomatis.

## Alur Studio (LLM, suara, gambar AI)

Tab Studio (`web/studio.js`, route di `mha/api_studio.py`) menjalankan alur dari topik sampai video:
1. Prompt riset untuk LLM luar, lalu impor hasilnya (`MHA_IMPORT_V1`, `mha/llm_io.py`). Tiap scene memilih satu **recipe** shot (`mha/recipes.py`: peta rute, peta tempat, tembus horizon, daftar korban, dll.).
2. Narasi dari rekaman sendiri atau TTS, lalu sinkron dengan Whisper lokal (`mha/narration.py`). Subtitle, potongan, dan teks layar mengikuti suara.
3. Gambar AI per scene (`mha/ai_images.py`, `mha/scene_images.py`, maksimal beberapa gambar per video) atau foto sendiri dari `assets/footage/` (`mha/footage.py`).
4. `mha/autofix.py` memperbaiki kamera, transisi, dan label validitas supaya lolos validator tanpa kerja tangan.
5. Peta geografis dari data OpenStreetMap/Natural Earth (`mha/geomap.py`, `data/geo/`).

Layanan luar (`mha/relay.py`): TTS, LLM, dan gambar lewat gateway. Kunci dibaca dari environment (`RELAY_API_KEY`, `IMEIJI_API_KEY`) atau keychain macOS (`aikeys set ...`). Kunci tidak disimpan di repo.

## Video harian otomatis (Muse)
`python -m mha.daily run` membuat satu video kapal per hari: topik dari antrean, rencana anti repetitif dari ledger, naskah LLM, gerbang fakta + kerangka, produksi, render, QC, skor. Lolos = draft di `daily/<tanggal>/<slug>/` (tidak pernah upload); gagal = ulang 1x lalu ditahan. Uji tanpa biaya: `--mock --no-render`. Panduan operator dan contoh cron: `docs/muse/PLAYBOOK.md`.

Brief pasang untuk Muse: `docs/muse/BRIEF.md`. Script host untuk cron: `tools/mha_daily_host.sh`.

## Render lewat render-gpu (satu perintah, cloud atau lokal)

```bash
python -m mha.render_gpu <project-id>                 # export HyperFrames + render -> projects/<id>/hf/renders/<id>.mp4
python -m mha.render_gpu <project-id> -o hasil.mp4    # simpan juga ke hasil.mp4
python -m mha.render_gpu projects/<id>/hf --no-export # render folder hf yang sudah ada
```

Sebelum render, perintah ini bertanya ke dashboard [render-gpu](https://github.com/yogaad/render-gpu)
apakah saklar **Render cloud** project `mystery-story` nyala (`GET /projects/mystery-story/cloud`).

- Nyala: folder hf dibungkus dan dikirim ke `POST /jobs/bundle` (header `x-app: mystery-story`), ditunggu, hasil diunduh.
- Mati, dashboard tidak bisa dihubungi, atau job cloud gagal/`fallback`: render lokal dengan `docker run` image worker yang sama, peringatan ditulis di log.
- Docker tidak ada (misalnya di dalam container app): render langsung di mesin, dengan peringatan bahwa hasilnya bisa beda tipis dari cloud.

Di semua jalur yang jalan perintah yang sama, `tools/rg_render.sh`, dengan dependensi dari manifest `render-gpu.json`
(image worker, `hyperframes@0.10.41`, argumen render `--no-browser-gpu` supaya Chrome tidak memakai GPU di cloud).
HyperFrames meng-encode sendiri dengan libx264, jadi `RG_VCODEC`/NVENC dari worker tidak dipakai dan render tetap jalan di GPU mana pun.
Image tidak dibangun sendiri. Pipeline harian (`python -m mha.daily run`) memakai jalur yang sama.

| Env | Isi |
|---|---|
| `RENDER_GPU_URL` | alamat dashboard (bawaan `https://rungpu.imeijistudio.org`, di server bisa `http://127.0.0.1:47210`) |
| `RENDER_GPU_KEY` atau `RG_API_KEY` | kunci API render-gpu (dikirim sebagai `Authorization: Bearer`) |
| `MHA_RENDER_MODE` | `auto` (bawaan, ikut saklar), `cloud`, `local`, `host` (CLI HyperFrames di mesin, perilaku lama) |
| `MHA_RG_DOCKER` | `auto` (bawaan), `1` wajib Docker, `0` tanpa Docker |
| `MHA_RG_IMAGE`, `MHA_HF_PACKAGE` | ganti tag image / paket hyperframes dari manifest |

## Render HyperFrames

```bash
python -m mha.hf_export <project-id>      # menulis projects/<id>/hf/ (index.html, compositions/, assets/)
# lalu render dengan CLI plugin HyperFrames di folder hf/ itu
python tools/batch_kapal.py --only waratah,baychimo --fps 30 --seconds 90   # batch cerita kapal, dengan gerbang QA per video
```

Efek suara -9 dB (maks 3 detik), suara narasi +4 dB. Baseline yang disetujui: `hf-v4.mp4` milik proyek K-benhavn; perubahan exporter atau `mha/hf/runtime.js` harus menghasilkan gambar yang identik.

Proyek baru memakai `motion_version: 2`. Proyek tanpa field ini tetap memakai gerak lama. Produksi menyimpan variasi gerak di `scene.motion_v2` dan jalur pelayaran di `layer.route`. HyperFrames memakai `web/engine.js` untuk menghitung posisi peta pada waktu timeline GSAP. `MAP01` memeriksa jarak pusat ikon ke ujung garis (maksimum 4 px). Detail: [panduan gerak](ANIMATION_STYLE_GUIDE.md).

Uji lokal tanpa biaya: `MHA_HF_CLI='npx -y hyperframes' python -m mha.daily run --mock --renderer hf --date 2000-01-01 --root /tmp/mha-demo`. Hasil sukses dengan video berstatus `draft`, tanpa render `checked`.

Kamus sisipan otomatis: `data/motion_motifs.json` (arsip, lentera, baling-baling, es). Panduan pemilihan dan override: `ANIMATION_STYLE_GUIDE.md`. Cek `MAP02` menolak pelayaran v2 yang memotong daratan. [Audit, keputusan, hasil uji dan batasan](docs/changelog/2026-12-21.md).
Hanya cerita kapal yang distabilkan lebih dulu; stage pesawat, gunung, dan mobil masih ditunda.

## Render MP4 (lokal, renderer Python)

```bash
./render.sh mary-celeste-1872 --preview     # 5 scene pertama, 540x960, 15 fps (cek cepat)
./render.sh mary-celeste-1872               # 1080x1920, 30 fps, 60 detik
./render.sh mary-celeste-1872 --scenes 3-4  # sebagian scene
./render.sh mary-celeste-1872 --frame 12.5  # satu frame PNG di detik 12,5
./render.sh mary-celeste-shot-pembuka       # shot pembuka 5 detik (dek dari ambang pintu kabin)
./render.sh mary-celeste-pelaut-sekoci      # uji karakter 5 detik: naik, dua langkah, berhenti, menoleh
./render.sh flannan-penjaga-jas-hujan       # uji karakter 5,5 detik di ruang mercusuar
```

Hasil render disimpan di `projects/<id>/render/` (HyperFrames: `projects/<id>/hf/renders/`). Folder itu tidak ikut git. Tombol render juga ada di tab **Validasi & Export**.

Render berjalan paralel di semua core CPU dan memakai VideoToolbox di macOS. Video 90 detik penuh sekitar 4-5 menit di Mac M-series.

## Memakai aplikasi

1. **Dashboard**
   - Buat project baru, atau buka salah satu **Cerita uji**: Mary Celeste, Ourang Medan, Dyatlov, Flannan Isles, Franklin, Nyi Roro Kidul.
2. **Riset & Naskah**
   - Isi sumber, lalu tulis satu klaim per catatan.
   - Tandai setiap catatan sebagai fakta, mitos, teori, interpretasi, atau pertanyaan.
   - Klik **Buat naskah 60 detik** (130–150 kata). Generator hanya memakai kalimat dari catatan. Teori dan mitos otomatis diberi penanda, misalnya "Salah satu dugaan:".
   - Klik **Buat storyboard** untuk mengubah tiap kalimat menjadi scene berlapis. Kit background, objek bukti, atmosfer, kamera, transisi, audio, dan prompt dipilih otomatis.
3. **Editor**
   - Preview canvas per scene, dengan layer yang bisa dimatikan.
   - Timeline: seret untuk mengubah urutan, tarik tepi kanan untuk mengubah durasi.
   - Inspector berisi tab narasi, visual & layer (kit, objek, atmosfer, keyframe), kamera, transisi, audio, prompt, dan staging.
   - Peringatan validasi muncul di daftar scene.
4. **Kamus visual**
   - 224 entri dalam 8 kategori (termasuk karakter dan properti). Pilih **Pakai di scene** untuk menerapkan entri.
5. **Validasi & Export**
   - Validator memeriksa:
     - durasi dan jumlah kata
     - scene tanpa visual
     - teori yang tampil sebagai fakta, dan mitos tanpa tanda
     - objek fakta yang tidak ada di sumber
     - manusia tampil jelas di scene interpretasi
     - ending yang menjawab tanpa bukti
     - prompt yang tidak sesuai gaya
     - jumlah transisi
     - audio yang menutupi narasi
     - checklist gerak MQ01–MQ12 dan staging ST01–ST10
   - Export menghasilkan 9 file: `project.json`, `script.json`, `storyboard.json`, `assets.json`, `visual_dictionary.json`, `audio_plan.json`, `timeline.json`, `validation_report.json`, `render_config.json`, plus zip.

## Karakter (rig) dan aksi

Karakter adalah layer `type: "rig"`: satu rig tulang (`data/rigs/sailor.json`, 17 tulang, 19 bagian gambar) dengan beberapa skin (mate, companion, keeper). Kaki dan tangan memakai IK dua tulang dan titik pijak (`contacts`), jadi telapak yang menapak tidak bergeser.

Urutan gerak ditulis sebagai data di scene JSON, bukan kode:

```json
"actions": [
  {"action": "climb_aboard", "dict_id": "MOTION_CLIMB_ABOARD_060", "start": 0.0, "end": 1.7, "params": {"rail": [0.33, 0.535], "deck_y": 0.705}},
  {"action": "walk_steps", "dict_id": "MOTION_WALK_STEPS_061", "start": 1.75, "end": 2.95, "params": {"steps": 2, "to": [0.56, 0.705]}},
  {"action": "stop_settle", "dict_id": "MOTION_STOP_SETTLE_062", "start": 2.95, "end": 3.55, "params": {"notice": [0.84, 0.665]}},
  {"action": "head_turn", "dict_id": "MOTION_HEAD_TURN_063", "start": 3.75, "end": 4.45, "params": {"target": [0.15, 0.49]}}
]
```

Parameter umum yang bisa dipakai cerita lain:
- `scale` pada layer karakter: memperbesar karakter untuk shot dekat (adegan kapal memakai 1,55). Panjang di params (lift, stride, bob) ikut skala.
- `walk_steps.step_times`: panjang relatif tiap langkah, misalnya `[1, 1.45]` agar langkah kedua melambat. `lean`: badan condong saat berjalan.
- `stop_settle.react`: momen menyadari (`at`, `lean`, `expression: "alert"`, `head_up`). Pose lalu ditahan diam sampai aksi berikutnya.
- `head_turn.shoulders`: 0..1, bahu ikut berputar (gambar badan menghadap kamera saat ≥ 0,5).
- Rig: kanal `alert` (wajah kaget) dan `torso_turn` (badan menoleh); `show` pada bagian rig bisa berupa daftar syarat.

`mha/rig_actions.py` meng-compile aksi itu menjadi keyframe, titik pijak, napas, dan ayunan mantel, lalu menulis `action_report` (waktu dan posisi tiap pijakan, peringatan). `walk_steps` menerima `steps` + `to` atau daftar `footfalls` [[x, y], ...]. `head_turn` menerima `target` [x, y] atau `"camera"`. Aksi naik (`climb_aboard`) khusus adegan kapal; jalan, berhenti, dan menoleh dipakai di mana saja.

Memutar dan mengubahnya di editor:
1. `./run.sh`, buka proyek dari Dashboard (`mary-celeste-pelaut-sekoci` atau `flannan-penjaga-jas-hujan`).
2. Buka **Editor**, tekan Spasi untuk memutar.
3. Tab **Visual & layer**, klik layer karakter.
4. Di **Urutan aksi**, ubah aksi, waktu mulai/selesai, atau params (jalur, titik pijak, target pandang). Tombol **+ Aksi** menambah aksi dari kamus.
5. Klik **Terapkan & compile**. Hasil pijakan muncul di **Hasil compile**.

Engine tidak memuat kode per cerita; test `test_engine_has_no_story_specific_code` memeriksanya.

### Figuran

Figuran memakai rig yang sama dengan karakter utama, tapi rig, skin, aksi, dan properti adalah entri kamus terpisah (kategori **Figuran** di Kamus, `data/figuran.json`) yang digabung di scene JSON:

```json
{"id": "extra_aide", "type": "rig", "rig_id": "sailor", "skin": "keeper_aide", "cast": "extra",
 "position": [0.9, 0.672], "scale": 0.8, "facing": -1, "enter_time": 2.4,
 "attach": [{"id": "lantern", "bone": "hand_R", "asset": "props/lantern_hand.png", "orient": "world", "angle": 90, ...}],
 "actions": [{"action": "walk_steps", ...}, {"action": "stop_settle", ...},
             {"action": "carry_prop", "params": {"arm": "R", "prop": "lantern"}}]}
```

- `cast: "extra"` menandai figuran. `enter_time` menyembunyikannya sampai detik itu.
- `attach`: properti yang dipegang tulang. `orient: "world"` membuatnya menggantung lurus; keyframe `rot.<id>` menambah ayunan.
- Aksi baru:
  - `hold_line`: tangan terkunci di tali (`grip`), badan condong ke belakang, sentakan berirama.
  - `carry_prop`: berjalan paralel dengan aksi lain; lengan menahan pose membawa dan properti berayun mengikuti gerak.
- `scene_ops.add_extra`, `attach_prop`, dan `add_line` (tali tegang di antara dua titik) dipakai editor dan script.
- Validator `EXT01`–`EXT04` menjaga figuran tetap figuran: bukan focal point, tanpa dialog, skala maks 85% karakter utama, aksi tidak mulai sebelum masuk.
- Contoh: `tools/scenes/figuran_examples.py` membuat `figuran-mary-celeste-tali` (awak Dei Gratia menahan tali, skin `crew`) dan `figuran-flannan-lentera` (penjaga kedua membawa lentera, skin `keeper_aide`).

## Arsitektur

- **Scene JSON adalah satu-satunya sumber kebenaran.** Preview browser (`web/engine.js`) dan renderer Python (`mha/engine/evaluate.py` + `raster.py`) membaca JSON yang sama.
  - Posisi, skala, waktu, easing, opacity, keyframe, dan urutan layer identik di keduanya, dan dibuktikan oleh test paritas.
  - Pixel tidak dijamin identik (Canvas 2D dan Pillow).
- Engine bekerja per layer dengan keyframe `{property, from, to, start, end, easing}`, ditambah secondary motion: oscillate dengan lag, noise, drift, flicker, dan envelope.
- `mha/compile.py` mengubah preset menjadi keyframe/motion eksplisit yang ditandai `auto`, sehingga compile ulang selalu menghasilkan hal yang sama.
- Server memakai stdlib Python (`http.server`), UI memakai JavaScript tanpa framework. Tidak ada build step.

```
mha/            server, model, compile, generator naskah & storyboard, validator, export, render, audio
mha/engine/     evaluate.py (matematika frame), raster.py (gambar frame), easing, noise
web/            UI: app.js, research.js, export.js, player.js, engine.js
data/           rigs/, character_actions.json, preset kamera/gerak, transisi, atmosfer, suara, musik, template, kit scene, objek, kamus
stories/        6 cerita uji (sumber + catatan riset bertanda validitas)
assets/         placeholder/ (art uji), scenes/ (art berlapis per scene), rigs/ (bagian karakter per skin)
projects/       project tersimpan (project.json, narasi.wav, export/, render/, hf/). Output render besar tidak ikut git
docs/           worklog/ dan changelog/
tools/          generator data & placeholder
tests/          test per fase
ANIMATION_STYLE_GUIDE.md   arah animasi motion-design dokumenter
```

## Aset final

Gambar karakter dan latar dua adegan uji masih gaya datar sederhana. Gambar lain, audio, dan font saat ini adalah **placeholder** untuk menguji engine dan layout.

- **Gambar:** ganti file di `assets/` dengan nama yang sama, atau ubah `asset` pada layer. `assets.json` berisi daftar file yang perlu art final beserta prompt gambarnya.
- **Suara:** taruh WAV/MP3 di path `filename` milik suara tersebut (lihat `data/sound_library.json`). Renderer memakai file itu menggantikan synth.
- **Narasi (VO):** isi `audio.narration.file` di project. Musik dan ambience otomatis diturunkan saat narasi berbicara.

## Test

```bash
./.venv/bin/python -m unittest discover -s tests -t .
```

147 test (35 di antaranya dilewati bila dependensi opsional tidak ada) mencakup:
- engine
- paritas Python/JS
- editor
- kamus
- generator naskah dan storyboard
- validator dan export
- audio dan render (klip kecil)
- 6 cerita uji
- shot pembuka Mary Celeste (gerak lambung, layar terlambat, paritas)
- karakter rig: kaki tidak meluncur, berat badan pindah, arah pandang, editor, paritas
- shot kapal: dua penyangga dan wajah utuh di frame, langkah melambat, jeda sadar, bahu ikut menoleh
- Studio: impor LLM, recipe, autofix, footage, gambar AI, relay
- ekspor HyperFrames (`tests/test_hf_export.py`)
- figuran: kamus terpisah, satu rig dua skin, tangan tetap di tali, lentera berayun, waktu masuk, aturan validator, paritas

## Data

```bash
python3 tools/build_presets.py      # data/camera_presets.json, animation_presets.json
python3 tools/build_kits.py         # data/scene_kits.json, object_library.json
python3 tools/build_library.py      # transisi, atmosfer, suara, musik, aturan staging, checklist, template
python3 tools/build_dictionary.py   # data/dictionary/*.json
python3 tools/make_placeholders.py  # assets/placeholder/*.png
python3 tools/art/sailor_rig.py     # assets/rigs/sailor/<skin>/*.png + pivot di data/rigs/sailor.json
python3 tools/art/scene_sets.py     # ruang mercusuar dan properti
python3 tools/art/ship_side_cartoon.py  # dek kapal kartun, perahu tim penemu, dua penyangga sekoci
python3 tools/scenes/character_tests.py  # bangun ulang dua proyek uji karakter
```

Kamus dimulai dari 30 background, 30 kamera, 59 motion, 30 transisi, 30 atmosfer, 34 suara, dan 15 template. Kamus diperluas ke 1.000+ entri setelah engine dan UI dinyatakan stabil.
