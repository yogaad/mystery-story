"""Routes added by later phases (scene ops, script/storyboard generation, validation, export, render)."""
from . import library, models, scene_ops, store
from . import compile as mcompile
from .server import ApiError, route


def _project(body):
    p = body.get("project")
    if not isinstance(p, dict):
        raise ApiError(400, "project wajib dikirim")
    return models.normalize_project(p)


@route("POST", r"/api/ops/apply_kit")
def op_apply_kit(req, body):
    p = _project(body)
    scene_ops.apply_kit(scene_ops.find_scene(p, body["scene_id"]), body["kit_id"])
    return store.save(p)


@route("POST", r"/api/ops/add_object")
def op_add_object(req, body):
    p = _project(body)
    scene_ops.add_object(scene_ops.find_scene(p, body["scene_id"]), body["object_id"], body.get("position"))
    return store.save(p)


@route("POST", r"/api/ops/add_character")
def op_add_character(req, body):
    p = _project(body)
    sc = scene_ops.find_scene(p, body["scene_id"])
    scene_ops.add_character(sc, body.get("rig_id", "sailor"), body.get("skin", ""), body.get("position"), int(body.get("facing", 1)))
    return store.save(p)


@route("POST", r"/api/ops/add_action")
def op_add_action(req, body):
    p = _project(body)
    sc = scene_ops.find_scene(p, body["scene_id"])
    scene_ops.add_action(sc, body["layer_id"], body["action"], body.get("start"), body.get("end"), body.get("params"))
    return store.save(p)


@route("POST", r"/api/ops/add_scene")
def op_add_scene(req, body):
    p = _project(body)
    scene_ops.add_scene(p, body.get("after_index"), body.get("kit_id") or "open_sea_empty")
    return store.save(p)


@route("POST", r"/api/ops/duplicate_scene")
def op_dup_scene(req, body):
    p = _project(body)
    models.duplicate_scene(p, body["scene_id"])
    return store.save(p)


@route("POST", r"/api/ops/delete_scene")
def op_del_scene(req, body):
    p = _project(body)
    models.delete_scene(p, body["scene_id"])
    return store.save(p)


@route("POST", r"/api/ops/move_scene")
def op_move_scene(req, body):
    p = _project(body)
    models.move_scene(p, body["scene_id"], int(body["index"]))
    return store.save(p)


@route("POST", r"/api/prompt")
def op_prompt(req, body):
    from . import prompts
    p = _project(body)
    return prompts.build(p, scene_ops.find_scene(p, body["scene_id"]))


@route("POST", r"/api/ops/apply_entry")
def op_apply_entry(req, body):
    p = _project(body)
    scene_ops.apply_entry(scene_ops.find_scene(p, body["scene_id"]), body["entry_id"], body.get("layer_id"))
    return store.save(p)


@route("POST", r"/api/ops/apply_atmosphere")
def op_apply_atmo(req, body):
    p = _project(body)
    scene_ops.apply_atmosphere(scene_ops.find_scene(p, body["scene_id"]), body["atmosphere_id"])
    return store.save(p)


# ------------------------------------------------------------------ phase 4: research, script, storyboard
import os
import json
STORIES = os.path.join(library.ROOT, "stories")


def _set_script(p, lines, warnings=None):
    from .models import word_count
    p["script"]["lines"] = lines
    p["script"]["word_count"] = sum(word_count(l["text"]) for l in lines)
    p["script"]["warnings"] = warnings or []
    return p


@route("POST", r"/api/script/generate")
def script_generate(req, body):
    from . import scriptgen
    p = _project(body)
    r = scriptgen.generate(p)
    _set_script(p, r["lines"], r["warnings"])
    return store.save(p)


@route("POST", r"/api/script/parse")
def script_parse(req, body):
    from . import scriptgen
    p = _project(body)
    lines = scriptgen.parse_script(body.get("text", ""))
    if not lines:
        raise ApiError(400, "naskah kosong")
    scriptgen.assign_beats(lines, library.story_templates().get(p.get("template_id") or ""))
    for l in lines:
        if l["validity"] != "fact":
            l["text"] = scriptgen.hedge(l["text"], l["validity"])
    _set_script(p, lines)
    return store.save(p)


@route("POST", r"/api/storyboard/generate")
def storyboard_generate(req, body):
    from . import storyboard
    p = _project(body)
    try:
        storyboard.generate(p)
    except ValueError as e:
        raise ApiError(400, str(e))
    from . import autofix
    autofix.run(p)
    _set_script(p, p["script"]["lines"], p["script"].get("warnings"))
    return store.save(p)


@route("GET", r"/api/stories")
def stories_list(req, body):
    out = []
    for fn in sorted(os.listdir(STORIES)) if os.path.isdir(STORIES) else []:
        if not fn.endswith(".json"):
            continue
        with open(os.path.join(STORIES, fn), encoding="utf-8") as fh:
            d = json.load(fh)
        out.append({"id": fn[:-5], "title": d.get("title"), "topic": d.get("topic"), "template_id": d.get("template_id"),
                    "notes": len(d.get("research_notes", [])), "sources": len(d.get("sources", []))})
    return {"stories": out}


def load_story(story_id, build=True):
    """Create a project from a seed in stories/: sources + notes -> script -> storyboard."""
    from . import scriptgen, storyboard
    f = os.path.join(STORIES, story_id + ".json")
    if "/" in story_id or not os.path.isfile(f):
        raise ApiError(404, "cerita tidak ada: " + story_id)
    with open(f, encoding="utf-8") as fh:
        seed = json.load(fh)
    p = models.new_project(seed["title"], seed.get("topic", ""), seed.get("template_id"))
    p["id"] = store.unique_id(p["id"])
    for k in ("sources", "research_notes", "mystery_type", "settings_override"):
        if k in seed:
            p[k] = seed[k]
    p["settings"].update(seed.get("settings_override", {}))
    if build:
        r = scriptgen.generate(p)
        _set_script(p, r["lines"], r["warnings"])
        storyboard.generate(p)
        from . import autofix
        autofix.run(p)
    return p


@route("POST", r"/api/stories/(?P<sid>[\w-]+)/load")
def stories_load(req, body, sid):
    return store.save(load_story(sid, build=(body or {}).get("build", True)))


# ------------------------------------------------------------------ phase 5: validation + export
@route("POST", r"/api/validate")
def api_validate(req, body):
    from . import validator
    from .compile import compile_project
    return validator.validate(compile_project(_project(body)))


@route("POST", r"/api/export")
def api_export(req, body):
    from . import export
    p = store.save(_project(body))
    return export.write_all(p)


# ------------------------------------------------------------------ phase 6: local render jobs
import subprocess as _sp
import sys as _sys

_JOBS = {}


def _render_dir(pid):
    d = os.path.join(store.project_dir(pid), "render")
    os.makedirs(d, exist_ok=True)
    return d


@route("POST", r"/api/render/(?P<pid>[\w-]+)")
def render_start(req, body, pid):
    """Start `python -m mha.render` in the background on this machine (the Mac)."""
    job = _JOBS.get(pid)
    if job and job.poll() is None:
        raise ApiError(409, "render masih berjalan")
    store.load(pid)
    args = [_sys.executable, "-m", "mha.render", pid]
    if (body or {}).get("preview"):
        args.append("--preview")
    if (body or {}).get("scenes"):
        args += ["--scenes", str(body["scenes"])]
    log = open(os.path.join(_render_dir(pid), "render.log"), "w")
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    _JOBS[pid] = _sp.Popen(args, cwd=library.ROOT, stdout=log, stderr=_sp.STDOUT, env=env)
    return {"started": True, "args": args[2:]}


@route("GET", r"/api/render/(?P<pid>[\w-]+)")
def render_status(req, body, pid):
    d = _render_dir(pid)
    job = _JOBS.get(pid)
    log = ""
    lp = os.path.join(d, "render.log")
    if os.path.isfile(lp):
        with open(lp, encoding="utf-8", errors="replace") as f:
            log = "".join(f.readlines()[-12:])
    files = [{"name": n, "url": "/projects/%s/render/%s" % (pid, n), "bytes": os.path.getsize(os.path.join(d, n))}
             for n in sorted(os.listdir(d)) if n.endswith((".mp4", ".png"))]
    return {"running": bool(job and job.poll() is None), "returncode": job.poll() if job else None, "log": log, "files": files}
