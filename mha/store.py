"""Local project storage: projects/<id>/project.json (+ export/, render/)."""
import json
import os
import shutil

from . import models
from .library import ROOT

PROJECTS = os.environ.get("MHA_PROJECTS", os.path.join(ROOT, "projects"))


def project_dir(pid):
    if not pid or "/" in pid or ".." in pid:
        raise ValueError("bad project id")
    return os.path.join(PROJECTS, pid)


def list_projects():
    out = []
    if not os.path.isdir(PROJECTS):
        return out
    for pid in sorted(os.listdir(PROJECTS)):
        path = os.path.join(PROJECTS, pid, "project.json")
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    p = json.load(f)
                out.append({"id": p["id"], "title": p.get("title"), "topic": p.get("topic"),
                            "scenes": len(p.get("scenes", [])), "updated_at": p.get("updated_at"),
                            "template_id": p.get("template_id")})
            except (OSError, ValueError, KeyError):
                continue
    out.sort(key=lambda x: x.get("updated_at") or "", reverse=True)
    return out


def load(pid):
    with open(os.path.join(project_dir(pid), "project.json"), encoding="utf-8") as f:
        return models.normalize_project(json.load(f))


def save(project):
    models.normalize_project(project)
    project["updated_at"] = models.now_iso()
    d = project_dir(project["id"])
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, "project.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(project, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(d, "project.json"))
    return project


def unique_id(base):
    pid, n = base, 2
    while os.path.exists(project_dir(pid)):
        pid = "%s-%d" % (base, n)
        n += 1
    return pid


def delete(pid):
    shutil.rmtree(project_dir(pid), ignore_errors=True)
