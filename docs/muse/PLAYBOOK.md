# Playbook Muse: video kapal harian

Untuk agen Muse (Exort) yang hanya punya SSH ke server. Kualitas ada di engine (`mha/daily.py`), bukan di kamu.
Tugasmu: jalankan, baca laporan, putuskan hal kecil, lapor ke user. Jangan improvisasi di luar daftar ini.

## 1. Satu perintah sehari

Scheduler (cron) sudah menjalankannya tiap hari. Kamu cukup baca hasilnya. Kalau perlu jalan manual:

```sh
docker exec mystery-story python -m mha.daily run
```

Ganti `mystery-story` dengan nama container app (`docker ps`). Yang terjadi di dalamnya, urut:

1. Pilih topik bebas berikutnya dari antrean (`data/daily/topics.json` + tambahanmu).
2. Pilih rencana hari ini dari ledger: hook, pembuka, penutup, gaya thumbnail, varian kamus kapal hilang.
   Kombinasi yang sama tidak boleh dipakai dalam 30 video terakhir, dan tiap bagian beda dari video kemarin.
3. LLM menulis naskah JSON (format MHA_IMPORT_V1) dengan rencana itu.
4. Storyboard 60/40 (lihat bagian 11): kalau gambar kebanyakan, engine sendiri mengubah scene gambar jadi animasi kamus
   (`ship_beat`). Lalu gerbang naskah: sumber, kerangka, rencana, koordinat peta, porsi storyboard. Gagal = tidak diproduksi.
5. Produksi: TTS, Whisper sync, recipe, gambar AI untuk SETIAP scene gambar (scene tanpa recipe + `ai_scene`). Scene animasi
   (peta, kamus kapal, dokumen) TIDAK diberi gambar di atasnya. Thumbnail, validator. Gambar: GPT Image 2.6 Sunburst (`cx/gpt-image-2.6-sunburst`) dulu, gagal = Muse Image
   (`muse-web/muse-image`) sekali.
6. Export HyperFrames + cek statis (scene kosong, label menimpa caption, peta).
7. Render HyperFrames lewat `mha/render_gpu.py`: saklar Render cloud di dashboard render-gpu nyala = render di RunPod,
   mati atau dashboard tidak bisa dihubungi = render lokal (peringatan `[render-gpu]` di log). Tempat render tercatat di
   `report.json` (`render_at`: cloud, docker atau host). Perintah dan kode keluar tidak berubah.
8. QC video (layar hitam, audio, ukuran, durasi) lalu skor 0-100.
9. Lolos (tanpa gagal wajib, skor >= 80) = DRAFT. Gagal = ulang 1x dengan alasan gagal dikirim ke LLM. Gagal lagi = DITAHAN.

Tidak ada upload. Hasil selalu draft di folder harian.

## 2. Kode keluar

| Kode | Arti | Yang kamu lakukan |
|---|---|---|
| 0 | Draft siap | Lapor ke user: judul, skor, path video. Tunggu persetujuan. |
| 2 | Ditahan | Lapor ke user: topik + 1-3 masalah teratas dari `report.md`. Jangan ulang lebih dari 1x hari itu. |
| 3 | Antrean habis | Usulkan 3-5 topik baru ke user (lihat bagian 5). |
| 4 | Run lain masih jalan | Tunggu, cek lagi 30 menit kemudian. Jangan hapus `.lock` kecuali sudah lewat 4 jam. |
| 1 | Crash | Kirim 20 baris terakhir log ke user. Jangan ubah kode. |

## 3. Baca laporan

```sh
docker exec mystery-story python -m mha.daily status          # ringkas: status terakhir + 10 video terakhir
docker exec mystery-story cat daily/latest.json                # laporan lengkap terakhir (JSON)
docker exec mystery-story sh -c 'cat daily/$(date +%F)/*/report.md'
docker exec mystery-story python -m mha.daily topics           # antrean: bebas / sudah / ditahan / lama
```

Folder hasil: `daily/<tanggal>/<slug>/` berisi `video.mp4`, `thumbnail.jpg`, `sheet.jpg` (16 frame untuk dicek cepat),
`story.json`, `report.json`, `report.md`, `story_attemptN.json` (jawaban LLM tiap percobaan).
Folder ini ikut `MHA_DAILY_DIR` (default `<repo>/daily`). Di Docker, arahkan ke volume yang di-mount supaya tidak hilang.

Format pesan ke user (pendek):

```
Video harian 18 Des: Patriot 1812 (DRAFT, skor 92)
Rencana: hook momen_terakhir, pembuka ai_scene, penutup lost_map
Video: daily/2026-12-18/patriot-1812/video.mp4
Butuh: cek dan setujui sebelum upload.
```

## 4. Yang boleh kamu putuskan

- Pilih topik hari ini: `run --topic <slug>` (harus ada di antrean).
- Jalankan ulang 1x hari itu kalau ditahan karena hal sementara (LLM putus, render timeout). Pakai `--date` yang sama.
- Coba lagi topik yang ditahan 2x di hari lain: `python -m mha.daily mark <slug> --status retry`.
- Lewati topik yang sumbernya memang tipis: `mark <slug> --status skip --note "alasan"`.
- Tambah topik ke antrean: `add-topic <slug> "<kalimat topik + tahun + tempat>" --kind hilang|ditemukan`.
- Setelah user upload: `mark <slug> --status uploaded`.

## 5. Yang TIDAK boleh

- Ubah kode engine, kamus (`data/vanish/`), rubrik, batas skor, atau file di repo.
- Upload ke YouTube/TikTok tanpa persetujuan user. **2 minggu pertama semua upload lewat user**; setelah itu hanya kalau user bilang otomatis.
- Turunkan `--min-score` atau pakai `--mock` di server untuk "meloloskan" video.
- Jalankan lebih dari 2 run per hari (biaya LLM, TTS, gambar).
- Isi fakta sendiri ke naskah. Fakta hanya dari LLM yang menyebut sumber, dan gerbang yang memutuskan.
- Pilih topik yang sudah pernah diproduksi (`produced_before`) tanpa perintah user.

## 6. Aturan riset dan fakta (dicek otomatis, untuk paham laporan)

- Minimal 3 sumber dengan URL asli, dari minimal 2 situs berbeda, ada sumber primer/sekunder.
- Setiap kalimat fakta, teori, dan mitos punya `source_ids` yang ada di daftar sumber.
- Teori ditandai menduga/diduga + nama pengusul. Legenda ditandai "menurut cerita".
- Kalimat terakhir selalu pertanyaan terbuka.
- Gambar hanya boleh menampilkan bahaya yang disebut cerita: tidak ada gunung es di teori badai.
- `theory_map` hanya untuk teori tabrakan / gunung es (shot ini selalu menggambar kapal menabrak es).
- Topik baru yang kamu usulkan: kasus kapal nyata, ada catatan resmi/berita lama, belum ada di antrean.

## 7. Kamus kapal hilang (4 tahap)

Penutup `vanish_json` memakai 4 tahap, varian dipilih engine sesuai cuaca cerita dan yang paling jarang dipakai:

| Tahap | Varian |
|---|---|
| seen (kapal terlihat) | sail_on, drift_still |
| danger (tanda bahaya) | fog_rolls_in (kabut/tenang), lights_flicker, storm_builds (badai), swell_rises |
| vanish (hilang) | fog_swallow (kabut/tenang, setelah fog_rolls_in), lights_out, storm_wave (badai, setelah storm_builds/swell_rises), shrink_horizon |
| aftermath (sisa) | wake_lingers, empty_sea_still (kabut/tenang), storm_passes (badai, setelah storm_wave) |

Kombinasi yang dipakai tercatat di ledger (`daily/ledger.json`, field `plan.vanish`).

## 8. Rotasi anti repetitif (YPP)

| Bagian | Pilihan |
|---|---|
| Hook | pertanyaan, angka, kontras, momen_terakhir, orang |
| Pembuka | ai_scene, place_map |
| Penutup hilang | vanish_json, lost_map, crowd_count |
| Penutup ditemukan | crowd_count, ai_scene |
| Thumbnail | angka_tanya, kontras, nama_tahun |

Pembuka dan penutup hanya shot yang digambar HyperFrames. `title_fog`, `silhouettes_to_empty`, `hold_lantern`,
`cargo_hold`, `log_page` dll. hanya ada di engine Python, jadi di HyperFrames tampil layar gelap kosong: dilarang.

## 9. Rubrik skor (100)

Wajib = gagal satu saja video ditahan, berapa pun skornya. Batas lolos 80.

| Cek | Poin | Wajib | Isi |
|---|---|---|---|
| F1 | 8 | ya | Minimal 3 sumber URL asli, 2 situs |
| F2 | 8 | ya | Semua fakta/teori/mitos bersumber |
| F3 | 4 | ya | Validator aplikasi 0 error |
| S1 | 8 | ya | Kerangka + rencana (pembuka, penutup, route_map, tiap scene bergambar punya image_prompt, porsi storyboard) |
| S2 | 4 |  | Jumlah kata dalam rentang |
| S3 | 3 | ya | Penutup pertanyaan |
| V1 | 8 | ya | Tidak ada scene kosong di HyperFrames |
| V2 | 5 | ya | Gambar AI ada, bukan placeholder |
| V3 | 5 |  | MAP01 mengukur pusat ikon terhadap ujung garis setiap 0,1 detik dan di akhir segmen pada 1080×1920. Batas 4 px. MAP02 memeriksa sapuan lambung terhadap daratan pada proyeksi akhir. Jika jalur buntu, periksa urutan port, koordinat dan `reached`; jangan paksa garis lurus. Angka di laporan berasal dari geometri scene, bukan piksel MP4. |
| V4 | 5 | ya | Tidak ada layar hitam > 1,5 dtk |
| V5 | 6 | ya | Storyboard: 60% scene gambar / 40% animasi, tidak 3 scene sejenis berturut-turut (dihitung dari video jadi) |
| T1 | 8 |  | Teks tidak bertumpuk (validator, label vs caption, hyperframes check) |
| A1 | 8 | ya | Ada audio, rata-rata > -40 dB |
| A2 | 5 |  | Sinkron Whisper, selisih maks <= 0,35 dtk |
| D1 | 5 | ya | Durasi 40 dtk sampai target + 15 |
| D2 | 5 |  | 1080x1920 |
| R1 | 3 |  | Kombinasi beda dari video sebelumnya |
| R2 | 2 |  | Hook sesuai rencana |

Cek yang dilewati (mis. `--no-render`) tidak dihitung; skor dihitung dari cek yang jalan.

## 10. Scheduler (di server, dipasang user)

Contoh crontab host (`crontab -e`), jalan 03:00 WIB, log ke file:

```cron
CRON_TZ=Asia/Jakarta
0 3 * * * docker exec mystery-story python -m mha.daily run >> /var/log/mha-daily.log 2>&1
```

Env yang dibutuhkan di container: `IMEIJI_API_KEY` (LLM + gambar; kalau env kosong engine coba `aikeys get imeiji_api_key`),
`RELAY_API_KEY` (TTS), Whisper terpasang,
`MHA_DAILY_DIR` ke volume, dan `MHA_HF_CLI` (mis. `npx hyperframes`) kalau render pakai HyperFrames.
Cara pasang dari nol: lihat `docs/muse/BRIEF.md`.
Uji tanpa biaya dulu: `docker exec mystery-story python -m mha.daily run --mock --no-render --date 2000-01-01 --root /tmp/uji`.

## 11. Storyboard 60% gambar / 40% animasi (user, 19 Des 2026)

Aturan ini ada di engine (`mha/picture_mix.py`), bukan tugasmu. Kamu tidak boleh mengubah kode; cukup baca laporannya.

- Scene gambar = scene tanpa recipe atau `ai_scene`. Scene animasi = `route_map`, `place_map`, `theory_map`,
  `myth_newspaper`, `crowd_count`, `lost_map`, `vanish_json`, `ship_beat`.
- Jumlah scene gambar: 7 scene = 4, 8 = 5, 9 = 5, 10 = 6 (60%, dibulatkan). Satu kurang masih boleh, lebih tidak pernah.
- Tidak boleh 3 scene sejenis berturut-turut (maks 2 gambar, lalu animasi; maks 2 animasi, lalu gambar). Run 2 gambar
  memang perlu: 60/40 berarti rata-rata 1,5 gambar per animasi.
- Scene animasi tidak diberi gambar opsional di atasnya (dulu peta City of Glasgow tertutup gambar).
- Gambar kebanyakan atau 3 gambar berturut: engine mengubah scene gambar yang paling lemah jadi `ship_beat` (animasi kapal
  dari kamus): `seen` (berlayar), `danger` (kabut/badai/ombak mulai), `aftermath` (laut kosong, pencarian). Laporan
  menulisnya di peringatan: "storyboard: scene N diubah dari gambar jadi animasi kamus ...".
- Kamus dipakai di semua tahap: tiap `ship_beat` dapat varian kamus yang beda dari varian penutup kalau ada yang cocok
  cuaca, dan yang paling jarang dipakai video terakhir (ledger, kolom `plan.kamus`).
- `report.md` menulis baris **Storyboard** (mis. `6 gambar / 4 animasi (60% / 40%): P A P P A P A P P A`) dan
  **Kamus di scene lain**. V5 gagal = video ditahan.

Yang kamu lakukan: kalau V5 gagal di 2 percobaan, lapor ke user (topik + baris storyboard). Jangan tambal storyboard
sendiri dan jangan menaruh aturan ini di prompt: engine yang menegakkannya.
