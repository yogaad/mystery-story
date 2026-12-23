"""Satu perintah render untuk mystery-story, lewat render-gpu (github.com/yogaad/render-gpu) atau lokal.

  python -m mha.render_gpu <project-id>            export HyperFrames lalu render ke projects/<id>/hf/renders/<id>.mp4
  python -m mha.render_gpu <project-id> -o x.mp4   simpan juga ke x.mp4
  python -m mha.render_gpu <folder-hf> --no-export render folder hf yang sudah ada

Sebelum render, dashboard render-gpu ditanya apakah "render cloud" aktif untuk project ini
(GET <RENDER_GPU_URL>/projects/mystery-story/cloud):
  aktif                        folder hf dibungkus, dikirim ke POST /jobs/bundle, ditunggu, hasil diunduh
  mati / tidak bisa dihubungi  render lokal di image Docker worker yang sama (`docker run`)
  Docker tidak bisa dipakai    render langsung di mesin (cadangan, dengan peringatan: bukan image yang sama)

Di cloud dan lokal yang jalan perintah yang sama, tools/rg_render.sh, dengan dependensi dari render-gpu.json, jadi hasilnya sama.
Job cloud yang gagal atau berstatus fallback (batas biaya harian) dirender ulang lokal, supaya pipeline harian tetap jalan.

Env:
  RENDER_GPU_URL     alamat dashboard render-gpu (bawaan https://rungpu.imeijistudio.org; di server bisa http://127.0.0.1:47210)
  RENDER_GPU_KEY     kunci API render-gpu (atau RG_API_KEY, nama di README render-gpu)
  MHA_RENDER_MODE    auto (bawaan, ikut saklar) | cloud | local (docker lalu mesin) | host (langsung di mesin, perilaku lama)
  MHA_RG_DOCKER      auto (bawaan: dipakai kalau daemon Docker hidup) | 1 (wajib) | 0 (jangan)
  MHA_RG_IMAGE       ganti tag image worker dari render-gpu.json
  MHA_RG_DOCKER_ARGS argumen tambahan untuk `docker run` lokal (mis. "--network host")
  MHA_HF_PACKAGE     ganti paket hyperframes dari render-gpu.json
"""
import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "render-gpu.json")
JOB_SCRIPT = os.path.join(ROOT, "tools", "rg_render.sh")
DEFAULT_SERVER = "https://rungpu.imeijistudio.org"
SWITCH_TIMEOUT = 5


def warn(msg):
    print("[render-gpu] " + msg, file=sys.stderr, flush=True)


def manifest(env=True):
    """render-gpu.json, with the env overrides applied (MHA_RG_IMAGE, MHA_HF_PACKAGE) unless env=False."""
    with open(MANIFEST, encoding="utf-8") as f:
        m = json.load(f)
    m = {k: v for k, v in m.items() if not k.startswith("_")}
    if not env:
        return m
    if os.environ.get("MHA_RG_IMAGE"):
        m["image"] = os.environ["MHA_RG_IMAGE"]
    pkg = os.environ.get("MHA_HF_PACKAGE")
    if pkg:
        m["npm"] = [p for p in m.get("npm") or [] if not p.split("@")[0] == "hyperframes"] + [pkg]
    return m


def hf_package(env=True):
    """The hyperframes npm package the render uses (render-gpu.json, or MHA_HF_PACKAGE)."""
    return next((p for p in manifest(env).get("npm") or [] if p.split("@")[0] == "hyperframes"), "hyperframes")


def _server():
    return (os.environ.get("RENDER_GPU_URL") or os.environ.get("RG_BASE_URL") or DEFAULT_SERVER).rstrip("/")


def _req(path, data=None, headers=None, method=None, timeout=60):
    req = urllib.request.Request(_server() + path, data=data, method=method)
    key = os.environ.get("RENDER_GPU_KEY") or os.environ.get("RG_API_KEY")
    if key:
        req.add_header("Authorization", "Bearer " + key)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    return urllib.request.urlopen(req, timeout=timeout)


def cloud_switch(app):
    """True/False from the dashboard switch, None when render-gpu cannot be reached or answers wrongly."""
    try:
        with _req("/projects/%s/cloud" % urllib.parse.quote(app), timeout=SWITCH_TIMEOUT) as r:
            d = json.loads(r.read())
        if not isinstance(d.get("cloud"), bool):
            raise ValueError("jawaban tanpa field cloud: %r" % d)
        return d["cloud"]
    except (OSError, ValueError, urllib.error.URLError) as e:
        warn("dashboard render-gpu tidak bisa dihubungi di %s (%s), render lokal" % (_server(), e))
        return None


def prepare(hf, m):
    """Put the job script and the filled-in manifest into <hf>/.rg/ (the same files run in the cloud and locally)."""
    d = os.path.join(hf, ".rg")
    os.makedirs(d, exist_ok=True)
    shutil.copyfile(JOB_SCRIPT, os.path.join(d, "rg_render.sh"))
    with open(os.path.join(d, "render-gpu.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, indent=2)
    return d


def job_command(out_rel, fps, crf):
    return "bash .rg/rg_render.sh %s %d %d" % (out_rel, int(fps), int(crf))


# ------------------------------------------------------------------ cloud
def bundle(hf, m, dest):
    skip = set(m.get("exclude") or [])

    def keep(ti):
        parts = ti.name.split("/")[1:]   # arcname "." + relative path
        return None if parts and parts[0] in skip else ti
    with tarfile.open(dest, "w:gz") as tar:
        tar.add(hf, arcname=".", filter=keep)
    return dest


def _multipart(fields, file_field, file_path):
    boundary = "----mha%d" % int(time.time() * 1000)
    out = []
    for k, v in fields.items():
        out.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, k, v)).encode())
    with open(file_path, "rb") as f:
        data = f.read()
    out.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\nContent-Type: application/gzip\r\n\r\n"
                % (boundary, file_field, os.path.basename(file_path))).encode() + data + b"\r\n")
    out.append(("--%s--\r\n" % boundary).encode())
    return b"".join(out), "multipart/form-data; boundary=" + boundary


def render_cloud(hf, out_rel, fps, crf, m, label=None, poll=3.0, wait_s=None, lost_s=3600):
    """Send the hf folder to render-gpu and download the result into <hf>/<out_rel>. Raises RuntimeError on failure."""
    app = m["app"]
    with tempfile.TemporaryDirectory() as tmp:
        tgz = bundle(hf, m, os.path.join(tmp, "hf.tar.gz"))
        fields = {"command": job_command(out_rel, fps, crf), "outputs": out_rel, "label": label or os.path.basename(os.path.dirname(hf))}
        if m.get("timeout_s"):
            fields["timeout_s"] = str(m["timeout_s"])
        body, ctype = _multipart(fields, "file", tgz)
        warn("render cloud: kirim bundel %.1f MB ke %s" % (len(body) / 1e6, _server()))
        try:
            with _req("/jobs/bundle", data=body, headers={"Content-Type": ctype, "x-app": app}, method="POST", timeout=600) as r:
                jid = json.loads(r.read())["id"]
        except (OSError, ValueError, KeyError, urllib.error.URLError) as e:
            raise RuntimeError("kirim job gagal: %s" % e)
    t0, last, lost = time.time(), None, None
    while True:
        try:
            with _req("/jobs/%s" % jid) as r:
                job = json.loads(r.read())
            lost = None
        except (OSError, ValueError, urllib.error.URLError) as e:
            # job sudah diterima cloud: render lokal sekarang berarti render dua kali, jadi coba lagi.
            # IOError (bukan RuntimeError) supaya render_hf tidak jatuh ke render lokal.
            lost = lost or time.time()
            if time.time() - lost >= lost_s:
                raise IOError("status job %s tidak terbaca, render lokal ditahan: %s" % (jid, e))
            warn("status job %s belum terbaca (%s), coba lagi" % (jid, e))
            time.sleep(poll)
            continue
        line = "%s %d%%" % (job.get("status"), round((job.get("progress") or 0) * 100))
        if line != last:
            warn("job %s %s" % (jid, line))
            last = line
        if job.get("status") not in ("queued", "running"):
            break
        if wait_s and time.time() - t0 > wait_s:
            raise RuntimeError("job %s lebih dari %d dtk" % (jid, wait_s))
        time.sleep(poll)
    if job.get("status") != "done":
        raise RuntimeError("job %s %s: %s" % (jid, job.get("status"), job.get("error")))
    name = out_rel.replace("/", "__")
    files = {o['file']: o for o in (job.get('result') or {}).get('outputs') or []}
    if name not in files:
        raise IOError(f'job {jid} selesai tanpa {name}')
    dest = os.path.join(hf, out_rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with _req("/jobs/%s/files/%s" % (jid, urllib.parse.quote(name)), timeout=600) as r:
        _save_video(r, dest, files[name])
    return {"mode": "cloud", "job_id": jid, "gpu": job.get("gpu"), "cost_usd": job.get("cost_usd")}


def _save_video(response, dest, meta):
    expected = meta.get('bytes')
    if type(expected) is not int or expected <= 0:
        raise IOError('Ukuran MP4 tidak valid')
    length = response.headers.get('Content-Length')
    if length is not None and length.strip() != str(expected):
        raise IOError('Content-Length MP4 tidak cocok')
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=os.path.dirname(dest)) as tmp:
        part = os.path.join(tmp, 'video.mp4')
        with open(part, 'wb') as f:
            while chunk := response.read(1024 * 1024):
                if f.tell() + len(chunk) > expected:
                    raise IOError('MP4 melebihi ukuran hasil')
                digest.update(chunk)
                f.write(chunk)
            if f.tell() != expected:
                raise IOError('Unduhan MP4 terpotong')
        if 'sha256' in meta:
            if digest.hexdigest() != meta['sha256']:
                raise IOError('SHA-256 MP4 tidak cocok')
        else:
            # Worker lama hanya menyertakan ukuran. Pastikan ada frame yang bisa dibaca.
            probe = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_frames',
                                    '-show_entries', 'stream=nb_read_frames', '-of', 'csv=p=0', part],
                                   capture_output=True, text=True, timeout=300)
            frames = probe.stdout.strip()
            if probe.returncode or probe.stderr or not frames.isdigit() or int(frames) < 1:
                raise IOError('Video MP4 tidak terbaca')
        os.replace(part, dest)


# ------------------------------------------------------------------ local
def docker_ok():
    want = os.environ.get("MHA_RG_DOCKER", "auto")
    if want == "0" or not shutil.which("docker"):
        if want == "1":
            raise RuntimeError("MHA_RG_DOCKER=1 tapi perintah docker tidak ada")
        return False
    r = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        if want == "1":
            raise RuntimeError("MHA_RG_DOCKER=1 tapi daemon Docker tidak jalan")
        return False
    return True


def render_docker(hf, out_rel, fps, crf, m, timeout=7200):
    """Same command as the cloud, in the same worker image. The deps cache lives in ~/.cache/mha-rg on the host."""
    cache = os.path.join(os.path.expanduser("~"), ".cache", "mha-rg-docker")
    os.makedirs(cache, exist_ok=True)
    uid = "%d:%d" % (os.getuid(), os.getgid()) if hasattr(os, "getuid") else ""
    cmd = ["docker", "run", "--rm", "-v", "%s:/work" % os.path.abspath(hf), "-w", "/work",
           "-v", "%s:/rg-deps" % cache, "-e", "RG_DEPS_DIR=/rg-deps", "-e", "RG_CHOWN=" + uid]
    cmd += shlex.split(os.environ.get("MHA_RG_DOCKER_ARGS", ""))
    cmd += [m["image"], "bash", ".rg/rg_render.sh", out_rel, str(int(fps)), str(int(crf))]
    warn("render lokal di image %s" % m["image"])
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0 or not os.path.exists(os.path.join(hf, out_rel)):
        raise RuntimeError("render docker gagal (kode %s): %s" % (r.returncode, (r.stderr or r.stdout)[-400:]))
    return {"mode": "docker", "image": m["image"]}


def render_host_script(hf, out_rel, fps, crf, timeout=7200):
    """The job script straight on this machine (needs bash, python3, node/npm, ffmpeg)."""
    r = subprocess.run(["bash", ".rg/rg_render.sh", out_rel, str(int(fps)), str(int(crf))], cwd=hf, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0 or not os.path.exists(os.path.join(hf, out_rel)):
        raise RuntimeError("render HyperFrames gagal: %s" % (r.stderr or r.stdout)[-400:])
    return {"mode": "host"}


def render_hf(hf, out_rel="renders/render.mp4", fps=30, crf=21, label=None, host=None):
    """Render the HyperFrames folder `hf` into <hf>/<out_rel>, following the dashboard switch. Returns where it ran.

    host: optional callable(hf, out_rel, fps, crf) -> dict, the render used when neither cloud nor Docker can run
    (mha.daily passes its own HyperFrames CLI so MHA_HF_CLI and the auto install keep working). Without it the job
    script runs on this machine."""
    hf = os.path.abspath(hf)
    m = manifest()
    mode = os.environ.get("MHA_RENDER_MODE", "auto")
    if mode not in ("auto", "cloud", "local", "host"):
        raise RuntimeError("MHA_RENDER_MODE harus auto, cloud, local atau host (sekarang %r)" % mode)
    host = host or render_host_script
    if mode == "host":
        return host(hf, out_rel, fps, crf)
    prepare(hf, m)
    if mode == "cloud" or (mode == "auto" and cloud_switch(m["app"])):
        try:
            return render_cloud(hf, out_rel, fps, crf, m, label=label)
        except RuntimeError as e:
            warn("render cloud gagal (%s), render lokal" % e)
    try:
        if docker_ok():
            return render_docker(hf, out_rel, fps, crf, m)
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        if os.environ.get("MHA_RG_DOCKER") == "1":
            raise RuntimeError(str(e))
        warn("render docker tidak jalan (%s)" % str(e)[-200:])
    warn("render langsung di mesin ini: bukan image render-gpu, hasil bisa beda tipis dari cloud")
    return host(hf, out_rel, fps, crf)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="project id, atau folder hf dengan --no-export")
    ap.add_argument("-o", "--out", help="salin hasil ke file ini")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--crf", type=int, default=21)
    ap.add_argument("--no-export", action="store_true", help="jangan export ulang, target = folder hf")
    ap.add_argument("--mode", choices=("auto", "cloud", "local", "host"), help="sama dengan env MHA_RENDER_MODE")
    a = ap.parse_args(argv)
    if a.mode:
        os.environ["MHA_RENDER_MODE"] = a.mode
    if a.no_export:
        hf, name = os.path.abspath(a.target), os.path.basename(os.path.dirname(os.path.abspath(a.target))) or "render"
    else:
        from . import hf_export
        hf, name = hf_export.export_project(a.target), a.target
    out_rel = "renders/%s.mp4" % name
    t0 = time.time()
    res = render_hf(hf, out_rel, a.fps, a.crf, label=name)
    path = os.path.join(hf, out_rel)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        shutil.copyfile(path, a.out)
        path = a.out
    res.update(file=path, seconds=round(time.time() - t0, 1))
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
