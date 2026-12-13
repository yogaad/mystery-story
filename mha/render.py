"""Local MP4 renderer (run on the Mac, not in the cloud).

    python -m mha.render projects/<id>/project.json              # 1080x1920, full length
    python -m mha.render <id> --preview                           # first 5 scenes, 540x960 @ 15 fps
    python -m mha.render <id> --scenes 2-4 --scale 0.5
    python -m mha.render <id> --frame 12.5 --out frame.png        # one still

Reads the same scene JSON as the browser preview (engine/evaluate.py == web/engine.js),
draws frames with Pillow in parallel worker processes, pipes them to ffmpeg (bundled by
imageio-ffmpeg) and muxes the placeholder audio mix from audio_plan.
"""
import argparse
import copy
import json
import multiprocessing as mp
import os
import subprocess
import sys
import tempfile
import time

from . import audio, export, models, store
from .compile import compile_project
from .engine.evaluate import frame_plan, timeline_scenes
from .engine.raster import Assets, draw_frame

_W = {}


def _init(project, W, H, fps, hidden=()):
    _W.update(project=project, W=W, H=H, fps=fps, assets=Assets(), hidden=list(hidden))


def _frame(i):
    fp = frame_plan(_W["project"], i / _W["fps"], _W["W"], _W["H"], _W["hidden"])
    return draw_frame(fp, _W["W"], _W["H"], _W["assets"]).tobytes()


def load_project(arg):
    if os.path.isfile(arg):
        with open(arg, encoding="utf-8") as f:
            return models.normalize_project(json.load(f))
    return store.load(arg)


def select_scenes(p, spec):
    """'1-5' or '2,4,6' (1-based) -> project copy with only those scenes."""
    if not spec:
        return p
    idx = set()
    for part in str(spec).split(","):
        if "-" in part:
            a, b = part.split("-")
            idx.update(range(int(a), int(b) + 1))
        else:
            idx.add(int(part))
    q = copy.deepcopy(p)
    q["scenes"] = [s for i, s in enumerate(p["scenes"], 1) if i in idx]
    if q["scenes"]:
        q["scenes"][0]["transition_in"] = {"type": "cut", "duration": 0.0}
    models.retime(q)
    return q


def _even(x):
    return int(round(x / 2.0)) * 2


def render(p, out, *, scale=1.0, fps=None, workers=None, with_audio=True, crf=18, preset="medium", hw=True, log=print,
           hidden_roles=()):
    """hidden_roles: e.g. ('subtitle',) for a clip another renderer captions itself (HyperFrames)."""
    p = compile_project(p)
    s = p["settings"]
    W, H = _even(s.get("width", 1080) * scale), _even(s.get("height", 1920) * scale)
    fps = int(fps or s.get("fps", 30))
    _, total = timeline_scenes(p)
    n = int(round(total * fps))
    if n <= 0:
        raise ValueError("project tidak punya scene")
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    ff = audio._ffmpeg()
    wav = None
    if with_audio:
        wav = os.path.join(tempfile.mkdtemp(prefix="mha_audio_"), "mix.wav")
        audio.write_wav(wav, audio.mix(export.audio_plan_json(p), p["audio"]["narration"].get("file"), duration=total))
    cmd = [ff, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(fps), "-i", "-"]
    if wav:
        cmd += ["-i", wav]
    if hw and sys.platform == "darwin":   # Apple hardware encoder: the CPU cores stay free for drawing frames (x264 took ~half of them)
        cmd += ["-c:v", "h264_videotoolbox", "-b:v", "%dk" % (9000 * W * H // (1080 * 1920)), "-pix_fmt", "yuv420p", "-r", str(fps)]
    else:
        cmd += ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p", "-r", str(fps)]
    if wav:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += ["-movflags", "+faststart", out]
    workers = workers or max(1, os.cpu_count() or 2)
    log("Render %dx%d @ %d fps, %d frame (%.1f dtk), %d proses → %s" % (W, H, fps, n, total, workers, out))
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        if workers == 1:
            _init(p, W, H, fps, hidden_roles)
            frames = map(_frame, range(n))
            pool = None
        else:
            pool = mp.get_context("spawn").Pool(workers, initializer=_init, initargs=(p, W, H, fps, hidden_roles))
            frames = pool.imap(_frame, range(n), chunksize=4)
        for i, buf in enumerate(frames, 1):
            proc.stdin.write(buf)
            if i % max(1, fps) == 0 or i == n:
                el = time.time() - t0
                log("  %d/%d frame · %.1f fps · sisa ~%ds" % (i, n, i / el, (n - i) / max(1e-6, i / el)))
        if pool:
            pool.close()
            pool.join()
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        raise RuntimeError("ffmpeg gagal (kode %d)" % rc)
    log("Selesai dalam %.0f dtk: %s" % (time.time() - t0, out))
    return {"out": out, "frames": n, "width": W, "height": H, "fps": fps, "duration": total, "seconds": time.time() - t0}


def still(p, T, out, scale=1.0):
    p = compile_project(p)
    s = p["settings"]
    W, H = _even(s.get("width", 1080) * scale), _even(s.get("height", 1920) * scale)
    draw_frame(frame_plan(p, T, W, H, []), W, H, Assets()).save(out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m mha.render", description="Render project ke MP4 9:16 (lokal).")
    ap.add_argument("project", help="id project atau path project.json")
    ap.add_argument("--preview", action="store_true", help="5 scene pertama, setengah resolusi, 15 fps")
    ap.add_argument("--scenes", help="mis. 1-5 atau 2,4")
    ap.add_argument("--scale", type=float, default=None)
    ap.add_argument("--fps", type=int, default=None)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--x264", action="store_true", help="encoder software (lebih lambat) bukan VideoToolbox")
    ap.add_argument("--frame", type=float, help="render satu frame PNG pada detik ini")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    p = load_project(a.project)
    scenes = a.scenes or ("1-5" if a.preview else None)
    scale = a.scale if a.scale is not None else (0.5 if a.preview else 1.0)
    fps = a.fps or (15 if a.preview else None)
    p = select_scenes(p, scenes)
    rdir = os.path.join(store.project_dir(p["id"]), "render")
    if a.frame is not None:
        out = a.out or os.path.join(rdir, "%s-%.2fs.png" % (p["id"], a.frame))
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        print(still(p, a.frame, out, scale))
        return 0
    tag = "preview" if a.preview else ("scenes-" + scenes.replace(",", "_") if scenes else "full")
    out = a.out or os.path.join(rdir, "%s-%s-%dx%d.mp4" % (p["id"], tag, _even(1080 * scale), _even(1920 * scale)))
    # keep the export files next to the render so the video can be traced back to its JSON
    try:
        export.write_all(load_project(a.project))
    except Exception as e:  # export is a convenience here; never block the render
        print("(export dilewati: %s)" % e, file=sys.stderr)
    render(p, out, scale=scale, fps=fps, workers=a.workers, with_audio=not a.no_audio, crf=a.crf, hw=not a.x264)
    return 0


if __name__ == "__main__":
    sys.exit(main())
