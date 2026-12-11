"""Local web server (stdlib only). Run: python3 -m mha.server  ->  http://localhost:7681"""
import argparse
import json
import mimetypes
import os
import re
import threading
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import compile as mcompile
from . import library, models, store
from .library import ROOT, ASSETS

WEB = os.path.join(ROOT, "web")
LIB_FILES = {"camera_presets", "animation_presets", "transitions", "sound_library", "music_library",
             "story_templates", "scene_kits", "object_library", "atmosphere_presets", "validity_styles", "staging_rules",
             "motion_quality_checklist", "rigs", "character_actions", "figuran"}
ROUTES = []  # (method, regex, fn)


def route(method, pattern):
    def deco(fn):
        ROUTES.append((method, re.compile("^" + pattern + "$"), fn))
        return fn
    return deco


class ApiError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status = status


# ------------------------------------------------------------------ API: projects
@route("GET", r"/api/health")
def health(req, body):
    return {"ok": True, "version": __import__("mha").__version__}


@route("GET", r"/api/projects")
def list_projects(req, body):
    return {"projects": store.list_projects()}


@route("POST", r"/api/projects")
def create_project(req, body):
    title = (body.get("title") or "").strip()
    if not title:
        raise ApiError(400, "Judul project wajib diisi")
    p = models.new_project(title, body.get("topic", ""), body.get("template_id"))
    p["id"] = store.unique_id(models.slugify(title))
    p["mystery_type"] = body.get("mystery_type", "")
    store.save(p)
    return p


@route("GET", r"/api/projects/(?P<pid>[\w\-]+)")
def get_project(req, body, pid):
    try:
        return store.load(pid)
    except FileNotFoundError:
        raise ApiError(404, "Project tidak ditemukan: " + pid)


@route("PUT", r"/api/projects/(?P<pid>[\w\-]+)")
def put_project(req, body, pid):
    if body.get("id") != pid:
        raise ApiError(400, "id project tidak cocok")
    mcompile.compile_project(body)
    return store.save(body)


@route("DELETE", r"/api/projects/(?P<pid>[\w\-]+)")
def delete_project(req, body, pid):
    store.delete(pid)
    return {"deleted": pid}


@route("POST", r"/api/projects/(?P<pid>[\w\-]+)/compile")
def compile_project(req, body, pid):
    p = body if body.get("scenes") is not None else store.load(pid)
    mcompile.compile_project(p)
    models.normalize_project(p)
    return p


@route("POST", r"/api/import")
def import_project(req, body):
    p = body.get("project") if isinstance(body.get("project"), dict) else body
    if not isinstance(p, dict) or "scenes" not in p:
        raise ApiError(400, "File bukan project.json yang valid (tidak ada 'scenes')")
    p = models.normalize_project(p)
    p["id"] = store.unique_id(models.slugify(p.get("id") or p.get("title")))
    mcompile.compile_project(p)
    return store.save(p)


@route("POST", r"/api/demo")
def make_demo(req, body):
    from .demo import demo_project
    p = demo_project()
    store.save(p)
    return p


# ------------------------------------------------------------------ API: library
@route("GET", r"/api/library/(?P<name>\w+)")
def get_library(req, body, name):
    if name not in LIB_FILES:
        raise ApiError(404, "unknown library " + name)
    return getattr(library, {"motion_quality_checklist": "motion_checklist"}.get(name, name))()


@route("GET", r"/api/dictionary")
def get_dictionary(req, body):
    q = urllib.parse.parse_qs(urllib.parse.urlparse(req.path).query)
    text = (q.get("q", [""])[0]).lower()
    cat = q.get("category", [""])[0]
    group = q.get("group", [""])[0]
    validity = q.get("validity", [""])[0]
    limit = int(q.get("limit", ["200"])[0])
    entries = list(library.dictionary().values())
    cats = {}
    for e in entries:
        cats.setdefault(e["category"], {"category": e["category"], "label": e.get("category_label", e["category"]),
                                        "group": e.get("group", ""), "count": 0})["count"] += 1
    res = []
    for e in entries:
        if cat and e["category"] != cat:
            continue
        if group and e.get("group") != group:
            continue
        if validity and validity not in e.get("evidence_compatibility", []):
            continue
        if text and text not in (e["id"] + " " + e["name"] + " " + e.get("visual_description", "")).lower():
            continue
        res.append(e)
    return {"total": len(entries), "matched": len(res), "entries": res[:limit], "categories": list(cats.values())}


# ------------------------------------------------------------------ HTTP plumbing
class Handler(BaseHTTPRequestHandler):
    server_version = "MHA/0.1"

    def log_message(self, fmt, *args):
        if os.environ.get("MHA_VERBOSE"):
            super().log_message(fmt, *args)

    def _send(self, status, payload, ctype="application/json; charset=utf-8"):
        data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _static(self, path):
        if path in ("/", "/index.html"):
            fp = os.path.join(WEB, "index.html")
        elif path.startswith("/web/"):
            fp = os.path.join(WEB, path[5:])
        elif path.startswith("/assets/"):
            fp = os.path.join(ASSETS, urllib.parse.unquote(path[8:]))
        elif path.startswith("/projects/"):
            fp = os.path.join(store.PROJECTS, urllib.parse.unquote(path[10:]))
        else:
            return self._send(404, {"error": "not found"})
        fp = os.path.realpath(fp)
        if not (fp.startswith(os.path.realpath(ROOT)) or fp.startswith(os.path.realpath(store.PROJECTS))) or not os.path.isfile(fp):
            return self._send(404, {"error": "not found"})
        ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
        with open(fp, "rb") as f:
            self._send(200, f.read(), ctype)

    def _dispatch(self, method):
        path = urllib.parse.urlparse(self.path).path
        if not path.startswith("/api/"):
            if method == "GET":
                return self._static(path)
            return self._send(404, {"error": "not found"})
        body = {}
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            try:
                body = json.loads(self.rfile.read(n).decode("utf-8"))
            except ValueError:
                return self._send(400, {"error": "JSON tidak valid"})
        for m, rx, fn in ROUTES:
            if m != method:
                continue
            mt = rx.match(path)
            if mt:
                try:
                    return self._send(200, fn(self, body, **mt.groupdict()))
                except ApiError as e:
                    return self._send(e.status, {"error": str(e)})
                except Exception as e:  # keep the server alive, report the error
                    traceback.print_exc()
                    return self._send(500, {"error": "%s: %s" % (type(e).__name__, e)})
        return self._send(404, {"error": "endpoint tidak ada: " + path})

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_DELETE(self):
        self._dispatch("DELETE")


def make_server(port=7681, host="127.0.0.1"):
    # import late-registered routes (pipeline, export, render)
    from . import api_extra, api_studio  # noqa: F401
    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Mystery History Animator")
    ap.add_argument("--port", type=int, default=int(os.environ.get("MHA_PORT", 7681)))
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    srv = make_server(a.port)
    url = "http://localhost:%d" % a.port
    print("Mystery History Animator berjalan di", url, "(Ctrl+C untuk berhenti)")
    try:
        from . import narration
        st = narration.first_run_check()
        if st["available"]:
            print("Whisper lokal: %s (%s)" % (st["backend"], st["model"]))
        else:
            print("Whisper lokal belum terpasang. Untuk sinkron SRT dari WAV: " + st["install_hint"])
        if not st["ffmpeg"]:
            print("ffmpeg tidak ditemukan (dibutuhkan untuk audio non-WAV dan render MP4)")
    except Exception as e:  # never block the server on this check
        print("Cek Whisper gagal:", e)
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    # run via the package module so late-registered routes share one ROUTES table
    from mha import server as _server
    _server.main()
