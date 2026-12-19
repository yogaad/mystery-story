# Brief untuk Muse: pasang dan jalankan video kapal harian

Tempel seluruh isi di bawah garis ini ke Muse (Exort).

---

Halo Exort. Tugas baru: pasang dan jalankan pipeline video kapal harian mystery-story di server (lydianhome, app
mystery.imeijistudio.org di Docker). Kualitas ada di engine; kamu operator. Aturan kerjamu ada di
`docs/muse/PLAYBOOK.md` di repo (branch develop). Baca itu dulu, lalu kerjakan langkah ini berurutan.
Kalau satu langkah gagal dan tidak jelas cara benarnya, berhenti dan lapor ke user. Jangan menebak.

## Aturan keras

- Jangan pernah menampilkan isi API key. Cek key hanya dengan cetak `ada` / `kosong`.
- Jangan ubah kode engine. Jangan push ke GitHub. Jangan ubah branch master.
- Jangan upload video ke YouTube atau platform lain. 2 minggu pertama semua upload lewat user.
- Jangan pakai `--mock` atau `--min-score` untuk run asli. Maksimal 2 run asli per hari (ada biaya LLM, TTS, gambar).
- Jangan hapus folder harian, ledger, atau `.lock` (kecuali `.lock` lebih dari 4 jam, lihat PLAYBOOK).

## Pembaruan 19 Des 2026: storyboard 60% gambar / 40% animasi

Engine kini menegakkan porsi storyboard sendiri (PLAYBOOK bagian 11): 60% scene bergambar AI, 40% animasi (peta, kamus
kapal `ship_beat`, kapal hilang, dokumen), tidak 3 scene sejenis berturut-turut, dan scene animasi tidak ditutup gambar.
Cek wajib baru V5 menahan video yang melanggar. Kamus kapal hilang dipakai di semua tahap, bukan cuma scene penutup.

- Tahan run asli berikutnya sampai user bilang kode ini sudah masuk develop, lalu tarik ulang develop (langkah 2).
- Jangan menulis aturan storyboard di prompt atau menambal storyboard sendiri: itu kerja engine.
- Uji tanpa biaya setelah tarik: `mha-daily run --mock --no-render --date 2000-01-01 --root /tmp/mha-uji` harus DRAFT dan
  `report.md` punya baris **Storyboard**.

## 1. Kenali deploy

1. `docker ps` : catat nama container app (contoh `mystery-story`).
2. `docker inspect <container>` : catat folder kode di host (mount ke `/app` atau sejenisnya) dan volume yang
   menyimpan `projects/`. Kalau kode ikut di dalam image (tidak di-mount), catat cara image dibangun (compose file,
   Dockerfile, script deploy).
3. Lapor ke user dalam 3 baris: nama container, sumber kode (folder git di host / image), volume data.

## 2. Ambil kode develop

Pipeline harian ada di branch `develop` (commit `3400e59` atau lebih baru), belum di master.

- Kode di-mount dari folder git di host: di folder itu jalankan
  `git fetch origin && git checkout develop && git pull --ff-only origin develop`, lalu restart container.
- Kode di dalam image: bangun ulang image dari branch develop dengan cara deploy yang sudah ada, lalu jalankan ulang.
- Kalau deploy diatur supaya selalu ikut master: berhenti dan tanya user dulu, karena ini mengganti kode app live.

Cek: `docker exec <container> python -m mha.daily --help` harus menampilkan perintah `run`, `status`, `topics`.

## 3. Cek env dan alat (cetak ada/kosong saja)

```sh
C=<container>
for v in IMEIJI_API_KEY RELAY_API_KEY MHA_HF_CLI MHA_DAILY_DIR; do
  docker exec $C sh -c "[ -n \"\${$v:-}\" ] && echo $v=ada || echo $v=kosong"
done
command -v aikeys >/dev/null && echo aikeys=ada || echo aikeys=kosong
aikeys get imeiji_api_key >/dev/null 2>&1 && echo aikeys_imeiji=ada || echo aikeys_imeiji=kosong
aikeys get relay_api_key >/dev/null 2>&1 && echo aikeys_relay=ada || echo aikeys_relay=kosong
docker exec $C python -c "from mha import narration; print('whisper', narration.whisper_status().get('available'))"
docker exec $C sh -c "ffmpeg -version >/dev/null 2>&1 && echo ffmpeg=ada || echo ffmpeg=kosong"
docker exec $C sh -c "npx --no-install hyperframes --version >/dev/null 2>&1 && echo hyperframes=ada || echo hyperframes=kosong"
```

Wajib ada: key gambar+LLM (`IMEIJI_API_KEY` di container ATAU `aikeys_imeiji=ada`), key TTS (`RELAY_API_KEY` di
container ATAU `aikeys_relay=ada`), whisper `True`, ffmpeg. HyperFrames boleh kosong (engine pakai renderer Python).
Kalau yang wajib kosong: berhenti, lapor ke user mana yang kosong. Jangan minta user mengirim key lewat chat.

## 4. Pasang script harian di host

```sh
sudo install -m 755 <folder-kode>/tools/mha_daily_host.sh /usr/local/bin/mha-daily
```

Buat `/etc/default/mha-daily` (tanpa key di dalamnya):

```sh
MHA_CONTAINER=<container>
MHA_DAILY_DIR=<folder di dalam container yang ada di volume, mis. /app/projects/daily>
MHA_HF_CLI=            # isi "npx hyperframes" kalau hyperframes=ada
AIKEYS=<hasil `command -v aikeys`>
```

`MHA_DAILY_DIR` harus di volume, supaya ledger anti repetitif tidak hilang saat redeploy. Script mengambil key dari
env container dulu, kalau kosong dari `aikeys get imeiji_api_key` / `aikeys get relay_api_key`, dan meneruskannya
hanya ke `docker exec` itu (tidak dicetak, tidak disimpan).

## 5. Uji tanpa biaya

```sh
set -a; . /etc/default/mha-daily; set +a
mha-daily run --mock --no-render --date 2000-01-01 --root /tmp/mha-uji
```

Harus keluar kode 0 dan laporan berkata DRAFT. Kalau tidak: lapor ke user dengan isi laporannya.

## 6. Pasang cron (03:00 WIB)

`crontab -e` di host (user yang boleh menjalankan docker), tambahkan:

```cron
CRON_TZ=Asia/Jakarta
0 3 * * * set -a; . /etc/default/mha-daily; set +a; /usr/local/bin/mha-daily run >> /var/log/mha-daily.log 2>&1
```

Pastikan `/var/log/mha-daily.log` bisa ditulis user itu (atau pakai file di home-nya).

## 7. Run asli pertama sekarang

```sh
set -a; . /etc/default/mha-daily; set +a
mha-daily run; echo "kode keluar: $?"
mha-daily status
```

Lama: beberapa menit sampai puluhan menit (LLM, TTS, gambar AI tiap scene yang butuh, render).
Gambar: GPT Image 2.6 Sunburst dulu, kalau gagal Muse Image sekali. Itu otomatis di engine.

## 8. Baca laporan dan lapor ke user

Buka `report.md` di folder hasil (`mha-daily status` menunjukkan path-nya). Lapor ke user singkat:

- Status (DRAFT / DITAHAN) + skor.
- Judul, topik, durasi, path `video.mp4`, `thumbnail.jpg`, `sheet.jpg`.
- Kalau DITAHAN: cek yang gagal (kode cek + alasan dari laporan), apa saja yang sudah dicoba.
- Baris **Storyboard** dari `report.md` (jumlah gambar / animasi).
- Hal yang belum pernah diuji di server: render HyperFrames asli, gambar AI asli. Sebut kalau ada yang aneh di
  `sheet.jpg` (scene kosong, teks bertumpuk, peta salah, gambar terlalu dominan).

Setelah itu ikuti PLAYBOOK untuk hari-hari berikutnya: baca laporan tiap pagi, lapor ke user, tandai video yang
user upload dengan `mha-daily mark <slug> --status uploaded`.
