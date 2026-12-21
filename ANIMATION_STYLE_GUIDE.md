# Animation Style Guide — Mystery History Animator

## Gerak versi 2

Foto AI minimal tiga detik tanpa aksi lain selain label dapat memakai `scene.motif`: `auto` (default), `off`, `archive`, `lantern`, `propeller`, atau `ice`. Dalam mode otomatis, urutan entri `data/motion_motifs.json` menentukan prioritas. Sebut benda hanya jika didukung naskah. Pemilih melewati negasi sederhana dan motif yang sudah muncul. Hasil ada di `motion_v2.selected`; tiap bagian menjadi layer dengan `motif` dan keyframe waktu lokal. Untuk variasi kata atau durasi, edit kamus dan bangun ulang scene. Untuk jenis baru, tambahkan komposisi di `mha/motifs.py` dan aset transparan di `assets/motifs`.

Peta kapal menggunakan `coast_projection` untuk memeriksa ulang jalur terhadap siluet daratan. Marker kota tidak boleh menarik ikon keluar dari laut. Pada selat sempit, kecilkan ikon; jika jalur tetap buntu jangan menggambar garis lurus.

Saat membuat proyek baru, `motion_version: 2` mengaktifkan kompilasi `motion_v2`. Variasi dari `seed` proyek (default ID proyek) dan ID scene disimpan bersama scene: `lag` dalam detik, `overshoot`, `period`, `drift`, `stagger`, `direction` dan keyframe `picture` bila ada foto penuh. Gunakan `staging.focal_point` berupa ID layer atau koordinat relatif `[x,y]` untuk pan foto. Jaga skala di atas 1,02 dan batasi perubahan zoom kamera 0,035/detik. Arah mask mengikuti pan, tanpa menambah pergantian adegan.

Easing keyframe v2: `easeInQuad`, `easeInOutQuart`, `easeOutBack`, `{"type":"easeOutBack","overshoot":1.4}`, `{"type":"spring","stiffness":81,"damping":6}` atau `{"type":"cubic-bezier","points":[0.22,0.6,0.65,1]}`. Gunakan kurva monoton untuk rute. Simpan hentakan balik untuk masuknya objek. Proyek lama mempertahankan fallback sinus.

`layer.route` berisi `points` dalam piksel 1080×1920, `lengths` kumulatif, `start`, `end`, `easing`. Ikon tampak atas berjangkar `[0.5,0.5]`. Arah berasal dari dua sampel berjarak hingga 16 px di depan dan belakang. Waktu tujuan memakai kata Whisper, lalu chunk, lalu rasio durasi. Jejak solid berhenti bersama kapal; rencana lanjutan tetap berupa garis putus-putus. `hypothesis: true` memberi warna merah pada jejak dugaan.

Target: dokumenter motion design 2D berlapis, vertikal 9:16, 60 detik. **Bukan slideshow, bukan animasi Flash.**
Semua aturan di sini dipakai oleh generator storyboard dan dicek oleh validator (`mha/validator.py`).
Data aturan: `data/animation_presets.json`, `data/camera_presets.json`, `data/staging_rules.json`, `data/motion_quality_checklist.json`, `data/validity_styles.json`.

## 1. Prinsip

1. **Satu frame = satu pertanyaan visual.** Setiap scene punya `staging.focal_point` dan `staging.visual_question` (mis. "Detail apa yang tidak cocok?").
2. **Kedalaman, bukan geser gambar.** Minimal 3 layer bergerak dengan kecepatan berbeda (MQ01). Kamera menggerakkan layer sesuai `depth` (parallax), layer sendiri punya secondary motion.
3. **Gerakan utama dulu, gerakan sekunder menyusul 0,1–0,4 detik** (ST03, ST04): lambung kapal miring, lalu layar dan tali menyusul.
4. **Atmosfer paling lambat, foreground paling sedikit bergerak** (ST05, ST06).
5. **Satu gerakan kamera per scene** (ST10). Kamera menuju focal point (ST02).
6. **Ruang subtitle bersih**: objek penting di atas y = 0,72 (ST07, ST08).
7. **Jangan menyelesaikan "terasa datar" dengan menambah zoom, glitch, shake, atau transisi.** Perbaiki staging, kedalaman, dan ritme.

## 2. Tumpukan layer per scene

Urutan gambar (belakang → depan), semua koordinat relatif 0–1:

| Role | Fungsi | depth (parallax) | Gerak khas |
|---|---|---|---|
| background | langit, laut jauh, dinding | 0,0–0,2 | hampir diam |
| atmosphere (jauh) | kabut belakang, debu jauh | 0,1–0,3 | drift paling lambat |
| midground | ombak, rak, meja | 0,3–0,5 | wave/drift pelan |
| subject / evidence / character | kapal, buku log, siluet | 0,5–0,65 | gerak utama + follow-through |
| foreground | tali, pagar, kusen | 1,1–1,25 | paling sedikit (parallax kamera saja) |
| atmosphere (dekat) | kabut depan, debu dekat | 0,75–0,9 | 1,5–2× lebih cepat dari kabut jauh |
| light | cahaya bulan, sinar, vignette | 0 / bebas | flicker, sweep |
| camera | preset + keyframe | — | satu gerakan |
| subtitle | teks narasi | — | fade 0,15 dtk |

## 3. Keyframe dan easing

Model keyframe (sama di browser dan renderer):

```json
{"property": "position", "from": [0.45, 0.60], "to": [0.48, 0.58], "start": 0, "end": 5, "easing": "easeInOutSine"}
```

Properti: `position`, `scale`, `rotation`, `opacity`, `blur`, `reveal`, `offset`. Kamera: `center`, `zoom`, `rotation`, `focus_depth`, `dof`.

| Easing | Pakai untuk |
|---|---|
| easeInOutCubic | gerak kamera utama (push/pull) |
| easeOutQuint | objek masuk/reveal, berhenti lembut |
| easeInOutSine | ayunan, napas, gerak halus |
| gentleSpring | objek yang "mendarat" dengan sedikit overshoot |
| smoothDamped | settle tanpa pantulan |
| linear | **hanya** kabut, ombak, partikel (drift kontinu). Kamera tidak boleh linear (MQ08). |

## 4. Secondary motion (wajib)

- Kabut belakang dan depan bergerak dengan kecepatan berbeda.
- Kapal bergoyang pelan (`gentle_ship_roll`, rotasi ±1°, periode ~7 dtk).
- Tali dan kain terlambat dari benda induknya (`cloth_sway`, `rope_sway`, lag 0,3–0,4 dtk).
- Cahaya lampu/lentera berkedip halus (`light_flicker`, `lantern_flicker`).
- Debu melayang (`dust_motion`, `floating_dust`).
- Bayangan bergeser pelan (`moving_shadow`).
- Foreground hanya parallax.
- Kemudi kapal **tidak boleh** berputar sendiri tanpa sebab.

## 5. Kamera

30 preset di `data/camera_presets.json` (durasi, intensitas, easing, fokus, arah, emosi, validitas, contoh).
- Kecepatan zoom rata-rata ≤ 0,04/dtk (MQ10); compiler otomatis membatasi 0,035/dtk kecuali `sudden_zoom`.
- Preset kamera tidak sama di dua scene berurutan (MQ02); variasi ≥ 50% jumlah scene (MQ03).
- Maksimal 2 scene zoom berturut-turut (ST09). `sudden_zoom` maksimal sekali per video.
- Klimaks: kurangi gerak (`locked_off` + silence drop).

## 6. Bahasa visual per validitas

| Validitas | Tampilan | Label di layar | Kamera |
|---|---|---|---|
| Fakta | jelas, stabil, warna natural, objek dari sumber | — | stabil, overhead bukti |
| Mitos | sepia, tekstur kertas, ilustrasi cetak | MITOS / FIKSI | tanpa sudden zoom |
| Teori | biru gelap, kabut, objek sebagian tertutup | TEORI · BELUM TERBUKTI | bukan locked_off |
| Interpretasi | desaturasi, manusia hanya siluet | — | lembut |
| Pertanyaan | frame ditahan ≥ 4 dtk, ruang kosong | — | napas kamera |

Validator memberi error bila teori ditulis pasti, mitos tanpa penanda, manusia tampil jelas di scene non-fakta, atau ending menjawab tanpa bukti.

## 7. Transisi berdasarkan makna

| Relasi | Transisi |
|---|---|
| peta → laut | match cut |
| radio → kabut | sound bridge + fog wipe |
| halaman buku → sejarah | page turn |
| kabin gelap → arsip | light fade |
| close-up → wide | pull out |
| fakta → mitos | paper texture |
| teori → pertanyaan | fog reveal |
| tanpa relasi khusus | cut |

Minimal 60% transisi adalah cut, match cut, sound bridge, atau transisi gerak. Dissolve maksimal 2 kali (MQ04, TR01, TR02).

## 8. Ritme dan kurva emosi

Kurva acuan 10 scene: `[7, 4, 5, 6, 8, 7, 5, 8, 9, 8]`.
- Hook 3–5 dtk, satu gambar paling janggal dulu.
- Konteks stabil dan mudah dibaca.
- Bukti pelan, beri ruang mengamati (tahan 1,5 dtk terakhir).
- Teori ambigu dan berkabut.
- Klimaks: kurangi gerak, musik turun (silence drop).
- Ending: tahan frame, jangan buru-buru cut.

## 9. Audio

Narasi prioritas. Musik 25–35%, ambience 15–25%, maksimal 3 SFX utama per scene, musik dan ambience diturunkan −8 dB saat narasi, silence drop sebelum fakta kunci.

## 10. Checklist kualitas gerak (otomatis di tab Validasi & Export)

MQ01–MQ12 dan ST01–ST10. Detail di `data/motion_quality_checklist.json` dan `data/staging_rules.json`.
