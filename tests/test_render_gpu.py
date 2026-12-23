"""mha.render_gpu: dashboard switch -> cloud job or local render (Docker image, then this machine), same job script."""
import io
import hashlib
import json
import os
import re
import shutil
import stat
import tarfile
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from mha import daily, render_gpu


def make_hf(root):
    hf = os.path.join(root, "proj", "hf")
    os.makedirs(os.path.join(hf, "compositions"))
    os.makedirs(os.path.join(hf, "renders"))
    os.makedirs(os.path.join(hf, ".hyperframes"))
    open(os.path.join(hf, "index.html"), "w").write("<html></html>")
    open(os.path.join(hf, "compositions", "s01.html"), "w").write("<div></div>")
    open(os.path.join(hf, "renders", "old.mp4"), "w").write("old")
    open(os.path.join(hf, ".hyperframes", "x.json"), "w").write("{}")
    return hf


class FakeRenderGpu:
    """Tiny render-gpu: switch, POST /jobs/bundle, GET /jobs/{id}, GET /jobs/{id}/files/{name}."""

    def __init__(self, cloud=True, status="done"):
        self.cloud, self.status = cloud, status
        self.jobs, self.switch_calls, self.headers = {}, [], []
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                fake.headers.append(dict(self.headers))
                m = re.match(r"^/projects/([^/]+)/cloud$", self.path)
                if m:
                    fake.switch_calls.append(m.group(1))
                    return self._json(200, {"app": m.group(1), "cloud": fake.cloud, "updated_at": 1.0, "registered_now": False})
                m = re.match(r"^/jobs/([^/]+)/files/(.+)$", self.path)
                if m:
                    b = b"MP4-DARI-CLOUD"
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(b)))
                    self.end_headers()
                    return self.wfile.write(b)
                m = re.match(r"^/jobs/([^/]+)$", self.path)
                if m:
                    j = fake.jobs[m.group(1)]
                    j["polls"] += 1
                    if j["polls"] < 2:
                        return self._json(200, {"id": m.group(1), "status": "running", "progress": 0.5})
                    out = j["fields"]["outputs"].replace("/", "__")
                    return self._json(200, {"id": m.group(1), "status": fake.status, "progress": 1, "error": "x" if fake.status != "done" else None,
                                            "gpu": "RTX A4500", "cost_usd": 0.01, "result": {"outputs": [{"file": out, "bytes": 14,
                                            "sha256": hashlib.sha256(b'MP4-DARI-CLOUD').hexdigest()}]}})
                self._json(404, {})

            def do_POST(self):
                fake.headers.append(dict(self.headers))
                if self.path != "/jobs/bundle":
                    return self._json(404, {})
                body = self.rfile.read(int(self.headers["Content-Length"]))
                boundary = self.headers["Content-Type"].split("boundary=")[1].encode()
                fields, tgz = {}, None
                for part in body.split(b"--" + boundary):
                    if b"\r\n\r\n" not in part:
                        continue
                    head, data = part.split(b"\r\n\r\n", 1)
                    data = data[:-2]
                    name = re.search(rb'name="([^"]+)"', head).group(1).decode()
                    if name == "file":
                        tgz = data
                    else:
                        fields[name] = data.decode()
                jid = "job%d" % (len(fake.jobs) + 1)
                with tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz") as t:
                    names = [n[2:] if n.startswith("./") else n for n in t.getnames()]
                fake.jobs[jid] = {"fields": fields, "files": names, "app": self.headers.get("x-app"), "polls": 0}
                self._json(200, {"id": jid, "status": "queued"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]

    def close(self):
        self.server.shutdown()


class RenderGpuTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.hf = make_hf(self.tmp)
        self.env = mock.patch.dict(os.environ, {k: v for k, v in os.environ.items()
                                                 if not k.startswith(("MHA_RG_", "RENDER_GPU_", "RG_API_KEY", "MHA_RENDER_MODE", "MHA_HF_PACKAGE"))}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.host_calls = []

    def host(self, hf, out_rel, fps, crf):
        self.host_calls.append((hf, out_rel, fps, crf))
        open(os.path.join(hf, out_rel), "w").write("host")
        return {"mode": "host"}

    def serve(self, **kw):
        fake = FakeRenderGpu(**kw)
        self.addCleanup(fake.close)
        os.environ["RENDER_GPU_URL"] = fake.url
        return fake

    def test_switch_on_sends_the_hf_folder_and_downloads_the_result(self):
        fake = self.serve(cloud=True)
        os.environ["RENDER_GPU_KEY"] = "rahasia"
        with mock.patch.object(render_gpu.time, "sleep"):
            res = render_gpu.render_hf(self.hf, "renders/daily.mp4", fps=30, crf=21, label="proj", host=self.host)
        self.assertEqual(res["mode"], "cloud")
        self.assertEqual(open(os.path.join(self.hf, "renders", "daily.mp4"), "rb").read(), b"MP4-DARI-CLOUD")
        self.assertEqual(fake.switch_calls, ["mystery-story"])
        job = fake.jobs["job1"]
        self.assertEqual(job["app"], "mystery-story")
        self.assertEqual(job["fields"]["command"], "bash .rg/rg_render.sh renders/daily.mp4 30 21")
        self.assertEqual(job["fields"]["outputs"], "renders/daily.mp4")
        self.assertEqual(job["fields"]["label"], "proj")
        self.assertIn("index.html", job["files"])
        self.assertIn("compositions/s01.html", job["files"])
        self.assertIn(".rg/rg_render.sh", job["files"])
        self.assertIn(".rg/render-gpu.json", job["files"])
        self.assertFalse([n for n in job["files"] if n.startswith(("renders", ".hyperframes"))])   # old results stay home
        self.assertTrue(all(h.get("Authorization") == "Bearer rahasia" for h in fake.headers))
        self.assertEqual(self.host_calls, [])
        del os.environ["RENDER_GPU_KEY"]   # README render-gpu calls it RG_API_KEY
        os.environ["RG_API_KEY"] = "kunci-lain"
        self.assertTrue(render_gpu.cloud_switch("mystery-story"))
        self.assertEqual(fake.headers[-1].get("Authorization"), "Bearer kunci-lain")

    def test_switch_off_renders_locally_in_the_same_image(self):
        fake = self.serve(cloud=False)
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            open(os.path.join(self.hf, "renders", "daily.mp4"), "w").write("docker")
            return mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.object(render_gpu, "docker_ok", return_value=True), mock.patch.object(render_gpu.subprocess, "run", fake_run):
            res = render_gpu.render_hf(self.hf, "renders/daily.mp4", host=self.host)
        self.assertEqual(res["mode"], "docker")
        self.assertEqual(fake.jobs, {})
        cmd = calls[0]
        image = render_gpu.manifest()["image"]
        self.assertEqual(cmd[:3], ["docker", "run", "--rm"])
        self.assertIn("%s:/work" % self.hf, cmd)
        self.assertEqual(cmd[cmd.index(image):], [image, "bash", ".rg/rg_render.sh", "renders/daily.mp4", "30", "21"])
        self.assertTrue(image.startswith("ghcr.io/yogaad/render-gpu-serverless:"))

    def test_dashboard_down_or_no_docker_falls_back_to_this_machine(self):
        os.environ["RENDER_GPU_URL"] = "http://127.0.0.1:9"   # nothing listens there
        with mock.patch.object(render_gpu, "docker_ok", return_value=False):
            res = render_gpu.render_hf(self.hf, "renders/daily.mp4", fps=24, crf=18, host=self.host)
        self.assertEqual(res["mode"], "host")
        self.assertEqual(self.host_calls, [(self.hf, "renders/daily.mp4", 24, 18)])

    def test_failed_or_fallback_cloud_job_renders_locally(self):
        for status in ("failed", "fallback"):
            self.host_calls = []
            self.serve(cloud=True, status=status)
            with mock.patch.object(render_gpu.time, "sleep"), mock.patch.object(render_gpu, "docker_ok", return_value=False):
                res = render_gpu.render_hf(self.hf, "renders/daily.mp4", host=self.host)
            self.assertEqual(res["mode"], "host", status)
            self.assertEqual(len(self.host_calls), 1)

    def test_modes(self):
        fake = self.serve(cloud=True)
        os.environ["MHA_RENDER_MODE"] = "host"
        self.assertEqual(render_gpu.render_hf(self.hf, "renders/a.mp4", host=self.host)["mode"], "host")
        self.assertEqual(fake.switch_calls, [])   # host = old behaviour, nobody is asked
        os.environ["MHA_RENDER_MODE"] = "local"
        with mock.patch.object(render_gpu, "docker_ok", return_value=False):
            self.assertEqual(render_gpu.render_hf(self.hf, "renders/a.mp4", host=self.host)["mode"], "host")
        self.assertEqual(fake.switch_calls, [])
        os.environ["MHA_RENDER_MODE"] = "cloud"
        fake.cloud = False   # forced cloud does not ask the switch
        with mock.patch.object(render_gpu.time, "sleep"):
            self.assertEqual(render_gpu.render_hf(self.hf, "renders/a.mp4", host=self.host)["mode"], "cloud")
        self.assertEqual(fake.switch_calls, [])
        os.environ["MHA_RENDER_MODE"] = "salah"
        with self.assertRaises(RuntimeError):
            render_gpu.render_hf(self.hf, "renders/a.mp4", host=self.host)

    def test_docker_required_but_missing_raises(self):
        os.environ.update(MHA_RENDER_MODE="local", MHA_RG_DOCKER="1")
        with mock.patch.object(render_gpu.shutil, "which", return_value=None):
            with self.assertRaises(RuntimeError):
                render_gpu.render_hf(self.hf, "renders/a.mp4", host=self.host)
        self.assertEqual(self.host_calls, [])

    def test_manifest_overrides_and_daily_package(self):
        m = render_gpu.manifest()
        self.assertEqual(m["app"], "mystery-story")
        self.assertIn("hyperframes@0.10.41", m["npm"])
        self.assertEqual(daily.HF_PACKAGE, "hyperframes@0.10.41")
        os.environ.update(MHA_RG_IMAGE="img:lokal", MHA_HF_PACKAGE="hyperframes@0.11.0")
        m = render_gpu.manifest()
        self.assertEqual(m["image"], "img:lokal")
        self.assertEqual([p for p in m["npm"] if p.startswith("hyperframes")], ["hyperframes@0.11.0"])
        self.assertNotEqual(render_gpu.manifest(env=False)["image"], "img:lokal")
        self.assertNotIn("_tentang", m)

    def test_job_script_installs_manifest_deps_and_renders(self):
        """tools/rg_render.sh for real, with a fake npm that installs a fake hyperframes."""
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir)
        npm = os.path.join(bin_dir, "npm")
        with open(npm, "w") as f:   # npm install --prefix DIR ... pkgs -> DIR/node_modules/.bin/hyperframes
            f.write('#!/bin/sh\necho "$@" >> "%s/npm.log"\nwhile [ "$1" != "--prefix" ]; do shift; done\nP="$2"\n'
                    'mkdir -p "$P/node_modules/.bin"\nprintf \'#!/bin/sh\\necho "$@" > hf_args.txt\\nwhile [ "$1" != "-o" ]; do shift; done\\n'
                    'mkdir -p "$(dirname "$2")"; echo video > "$2"\\n\' > "$P/node_modules/.bin/hyperframes"\n'
                    'chmod +x "$P/node_modules/.bin/hyperframes"\n' % self.tmp)
        os.chmod(npm, os.stat(npm).st_mode | stat.S_IEXEC)
        os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")
        os.environ["RG_DEPS_DIR"] = os.path.join(self.tmp, "deps")
        render_gpu.prepare(self.hf, render_gpu.manifest())
        res = render_gpu.render_host_script(self.hf, "renders/daily.mp4", 30, 21)
        self.assertEqual(res, {"mode": "host"})
        self.assertEqual(open(os.path.join(self.hf, "renders", "daily.mp4")).read().strip(), "video")
        args = open(os.path.join(self.hf, "hf_args.txt")).read().split()
        self.assertEqual(args, ["render", "-o", "renders/daily.mp4", "--fps", "30", "--crf", "21", "--no-browser-gpu"])
        self.assertIn("hyperframes@0.10.41", open(os.path.join(self.tmp, "npm.log")).read())
        render_gpu.render_host_script(self.hf, "renders/daily.mp4", 30, 21)   # second run: deps cached, npm not called again
        self.assertEqual(len(open(os.path.join(self.tmp, "npm.log")).read().splitlines()), 1)


    def test_job_script_uses_deps_baked_in_the_image_when_versions_match(self):
        baked = os.path.join(self.tmp, "baked")
        bin_dir = os.path.join(baked, "node_modules", ".bin")
        os.makedirs(bin_dir)
        os.makedirs(os.path.join(baked, "node_modules", "hyperframes"))
        hf_bin = os.path.join(bin_dir, "hyperframes")
        with open(hf_bin, "w") as f:
            f.write('#!/bin/sh\necho baked > baked.txt\nwhile [ "$1" != "-o" ]; do shift; done\nmkdir -p "$(dirname "$2")"; echo video > "$2"\n')
        os.chmod(hf_bin, 0o755)
        pkg = os.path.join(baked, "node_modules", "hyperframes", "package.json")
        no_npm = os.path.join(self.tmp, "nonpm")
        os.makedirs(no_npm)
        with open(os.path.join(no_npm, "npm"), "w") as f:   # npm must not be called when the image already has the deps
            f.write("#!/bin/sh\necho npm-dipanggil >&2\nexit 9\n")
        os.chmod(os.path.join(no_npm, "npm"), 0o755)
        os.environ.update(PATH=no_npm + os.pathsep + os.environ.get("PATH", ""), RG_DEPS_DIR=os.path.join(self.tmp, "deps"), RG_BAKED_DEPS=baked)
        render_gpu.prepare(self.hf, render_gpu.manifest())
        json.dump({"version": "0.10.41"}, open(pkg, "w"))
        self.assertEqual(render_gpu.render_host_script(self.hf, "renders/daily.mp4", 30, 21), {"mode": "host"})
        self.assertEqual(open(os.path.join(self.hf, "baked.txt")).read().strip(), "baked")
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "deps")) and any(
            f == "npm.ok" for _, _, fs in os.walk(os.path.join(self.tmp, "deps")) for f in fs))   # cache untouched
        json.dump({"version": "0.10.40"}, open(pkg, "w"))   # other version in the image: install from the manifest
        with self.assertRaises(RuntimeError):
            render_gpu.render_host_script(self.hf, "renders/daily.mp4", 30, 21)


class DailyUsesRenderGpuTest(unittest.TestCase):
    def test_daily_render_goes_through_render_gpu(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        hf = make_hf(d)
        out = os.path.join(d, "video.mp4")
        seen = {}

        def fake_render_hf(hf_, out_rel, fps=30, crf=21, label=None, host=None):
            seen.update(out_rel=out_rel, fps=fps, crf=crf, label=label, host=host)
            open(os.path.join(hf_, out_rel), "w").write("v")
            return {"mode": "cloud", "job_id": "j1"}
        with mock.patch.object(daily.render_gpu, "render_hf", fake_render_hf):
            self.assertEqual(daily.render("pid-x", hf, "auto", out, fps=30), "hf")
        self.assertEqual(open(out).read(), "v")
        self.assertEqual((seen["out_rel"], seen["fps"], seen["crf"], seen["label"]), ("renders/daily.mp4", 30, 21, "pid-x"))
        self.assertIs(seen["host"], daily._render_host)
        self.assertEqual(daily.LAST_RENDER["mode"], "cloud")


if __name__ == "__main__":
    unittest.main()
