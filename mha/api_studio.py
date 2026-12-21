"""Routes for the Studio flow: deep-search prompt + LLM import, narration WAV + local Whisper sync, AI image cards,
storyboard sheets, and settings (API keys, masked)."""
import base64
import os

from . import ai_images, autofix, footage, library, recipes, relay, scene_images, llm_io, models, narration, scene_ops, settings, store
from .compile import compile_scene
from .server import ApiError, route


def _load(pid, body=None):
    if body and isinstance(body.get("project"), dict):
        return models.normalize_project(body["project"])
    try:
        return store.load(pid)
    except (OSError, ValueError, KeyError):
        raise ApiError(404, "project tidak ditemukan: " + pid)


# ------------------------------------------------------------------ settings
@route("GET", r"/api/settings")
def settings_get(req, body):
    return settings.public()


@route("POST", r"/api/settings")
def settings_post(req, body):
    settings.update(body or {})
    return settings.public()


# ------------------------------------------------------------------ LLM prompt / import
@route("POST", r"/api/llm/prompt")
def llm_prompt(req, body):
    topic = (body.get("topic") or "").strip()
    if not topic:
        raise ApiError(400, "topik wajib diisi")
    w = body.get("words") or [130, 150]
    return llm_io.research_prompt(topic, body.get("language") or "id", (int(w[0]), int(w[1])), int(body.get("seconds") or 60),
                                  body.get("template_id") or None, body.get("notes") or "")


@route("POST", r"/api/llm/generate")
def llm_generate(req, body):
    """Ask Opus 5.5 (9ai.imeijistudio.org) the research prompt for `topic`; returns the raw answer text for import."""
    p = llm_prompt(req, body)
    try:
        relay.key("imeiji_api_key")
    except relay.KeyMissing as e:   # no point asking 3 times without a key
        raise ApiError(400, "Gagal memanggil LLM: %s" % e)
    err, cap = None, relay.LLM_MAX_TOKENS
    for _ in range(3):   # the gateway sometimes cuts an answer short yet reports "stop": keep only answers that parse
        try:
            text = relay.llm(p["prompt"]) if cap == relay.LLM_MAX_TOKENS else relay.llm(p["prompt"], max_tokens=cap)
            llm_io.extract_json(text)
            return {"text": text}
        except relay.LLMTruncated as e:   # same cap would cut again: one try at double the cap, then stop paying
            err = e
            if cap >= 2 * relay.LLM_MAX_TOKENS:
                break
            cap *= 2
        except Exception as e:
            err = e
    raise ApiError(502, "Gagal memanggil LLM: %s" % err)


@route("GET", r"/api/llm/dictionary")
def llm_dictionary(req, body):
    return {"format": llm_io.FORMAT, "dictionary": llm_io.dictionary_digest(), "answer_shape": llm_io.example()}


@route("POST", r"/api/llm/check")
def llm_check(req, body):
    try:
        data = llm_io.extract_json(body.get("text") if body.get("text") is not None else body.get("data"))
    except ValueError as e:
        return {"errors": [str(e)], "warnings": []}
    rep = llm_io.check(data)
    rep["summary"] = {"title": data.get("title"), "sources": len(data.get("sources") or []),
                      "notes": len(data.get("research_notes") or []), "lines": len(data.get("script") or []),
                      "scenes": len({l.get("scene") for l in data.get("script") or []})}
    return rep


@route("POST", r"/api/llm/import")
def llm_import(req, body):
    try:
        data = llm_io.extract_json(body.get("text") if body.get("text") is not None else body.get("data"))
    except ValueError as e:
        raise ApiError(400, str(e))
    pid = body.get("project_id")
    if pid:
        p = _load(pid, body)
    else:
        p = models.new_project(data.get("title") or "Proyek LLM", data.get("topic", ""), data.get("template_id")
                               if data.get("template_id") in library.story_templates() else None)
    try:
        p, rep = llm_io.import_into(p, data)
    except ValueError as e:
        raise ApiError(400, str(e))
    return {"project": store.save(p), "report": rep}


# ------------------------------------------------------------------ narration + whisper
@route("GET", r"/api/whisper/status")
def whisper_status(req, body):
    return narration.whisper_status()


@route("POST", r"/api/projects/(?P<pid>[\w-]+)/narration")
def narration_upload(req, body, pid):
    p = _load(pid, body)
    b64 = body.get("data") or ""
    if "," in b64[:100]:
        b64 = b64.split(",", 1)[1]
    try:
        data = base64.b64decode(b64)
    except ValueError:
        raise ApiError(400, "data audio tidak valid")
    if len(data) < 1000:
        raise ApiError(400, "file audio kosong")
    try:
        rel = narration.save_narration(p, data, os.path.basename(body.get("filename") or "narasi.wav"))
    except (ValueError, OSError) as e:
        raise ApiError(400, str(e))
    return {"project": store.save(p), "file": rel, "duration": p["audio"]["narration"]["duration"]}


@route("POST", r"/api/projects/(?P<pid>[\w-]+)/whisper_sync")
def whisper_sync(req, body, pid):
    p = _load(pid, body)
    f = (p["audio"].get("narration") or {}).get("file")
    if not f or not os.path.isfile(os.path.join(library.ROOT, f)):
        raise ApiError(400, "Belum ada WAV narasi. Impor WAV dulu.")
    try:
        words = narration.transcribe(os.path.join(library.ROOT, f), body.get("language"), body.get("backend"))
    except RuntimeError as e:
        raise ApiError(400, str(e))
    if not words:
        raise ApiError(400, "Whisper tidak mendengar kata apa pun di WAV ini")
    al = narration.align(p, words)
    res = narration.apply(p, al)
    narration.learn_speed(al)
    recipes.apply_project(p)
    autofix.run(p)
    narration.write_srt(p)
    sync = narration.sync_check(p)
    p["audio"]["narration"]["sync"]["max_error_s"] = sync["max_error_s"]
    return {"project": store.save(p), "align": {k: al[k] for k in ("match_ratio", "not_heard", "not_in_script") if k in al},
            "apply": res, "sync": sync}


JOBS = {}  # pid -> {"state": running|done|error, "pct": 0..100, "msg": str, "result": dict}


def _sync_job(pid, language, backend):
    job = JOBS[pid]
    try:
        p = store.load(pid)
        f = (p["audio"].get("narration") or {}).get("file")
        words = narration.transcribe(os.path.join(library.ROOT, f), language, backend,
                                     progress=lambda x: job.update(pct=round(x * 95), msg="Whisper mendengarkan suara…"))
        if not words:
            raise RuntimeError("Whisper tidak mendengar kata apa pun di WAV ini")
        job.update(pct=96, msg="Mencocokkan dengan naskah…")
        al = narration.align(p, words)
        res = narration.apply(p, al)
        narration.learn_speed(al)
        recipes.apply_project(p)   # rebuild hand-built shots on the real word times
        autofix.run(p)
        narration.write_srt(p)
        sync = narration.sync_check(p)
        p["audio"]["narration"]["sync"]["max_error_s"] = sync["max_error_s"]
        job["result"] = {"project": store.save(p), "align": {k: al[k] for k in ("match_ratio", "not_heard", "not_in_script") if k in al},
                         "apply": res, "sync": sync}
        job.update(state="done", pct=100, msg="Selesai")
    except Exception as e:
        job.update(state="error", msg=str(e))


@route("POST", r"/api/projects/(?P<pid>[\w-]+)/whisper_job")
def whisper_job_start(req, body, pid):
    """Start the Whisper sync in the background; poll GET /api/projects/<pid>/whisper_job for progress."""
    import threading
    p = _load(pid, body)
    f = (p["audio"].get("narration") or {}).get("file")
    if not f or not os.path.isfile(os.path.join(library.ROOT, f)):
        raise ApiError(400, "Belum ada WAV narasi. Impor WAV dulu.")
    if (JOBS.get(pid) or {}).get("state") != "running":
        JOBS[pid] = {"state": "running", "pct": 0, "msg": "Memuat model Whisper…"}
        threading.Thread(target=_sync_job, args=(pid, body.get("language"), body.get("backend")), daemon=True).start()
    return {k: v for k, v in JOBS[pid].items() if k != "result"}


@route("GET", r"/api/projects/(?P<pid>[\w-]+)/whisper_job")
def whisper_job_poll(req, body, pid):
    return JOBS.get(pid) or {"state": "none", "pct": 0}


@route("POST", r"/api/projects/(?P<pid>[\w-]+)/sync_check")
def sync_check(req, body, pid):
    p = _load(pid, body)
    if not (p["audio"].get("narration") or {}).get("file"):
        raise ApiError(400, "Belum ada WAV narasi")
    return narration.sync_check(p)


@route("POST", r"/api/projects/(?P<pid>[\w-]+)/srt")
def srt_write(req, body, pid):
    p = _load(pid, body)
    return {"srt": os.path.relpath(narration.write_srt(p), library.ROOT)}


# ------------------------------------------------------------------ AI image cards
@route("GET", r"/api/ai/images")
def ai_list(req, body):
    d = ai_images.OUT
    names = sorted(f[:-9] for f in os.listdir(d) if f.endswith("_card.png")) if os.path.isdir(d) else []
    man = _manifest()
    return {"images": [{"name": n, "card": "/assets/scenes/collage/%s_card.png" % n, "full": "/assets/scenes/collage/%s.png" % n,
                        "provider": (man.get(n) or {}).get("provider", ""), "blocked": (man.get(n) or {}).get("blocked", ""),
                        "placeholder": bool((man.get(n) or {}).get("placeholder"))} for n in names]}


def _manifest():
    import json
    try:
        with open(os.path.join(ai_images.OUT, "manifest.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _usable(name, suffix):
    if not os.path.isfile(os.path.join(ai_images.OUT, name + suffix)):
        raise ApiError(400, "gambar '%s' belum ada; buat dulu" % name)
    blocked = (_manifest().get(name) or {}).get("blocked")
    if blocked:
        raise ApiError(400, "gambar '%s' %s" % (name, blocked))


@route("POST", r"/api/ai/image")
def ai_image(req, body):
    name = "".join(c for c in (body.get("name") or "") if c.isalnum() or c in "_-")[:40]
    prompt = (body.get("prompt") or "").strip()
    if not name or not prompt:
        raise ApiError(400, "nama dan prompt wajib diisi")
    if "cartoon" in prompt.lower():
        raise ApiError(400, "prompt tidak boleh memakai kata 'cartoon'")
    try:
        return ai_images.generate(name, prompt, None, int(body.get("seed") or 1872))
    except Exception as e:  # network / key problems are reported to the UI
        raise ApiError(502, "Gagal membuat gambar: %s" % e)


@route("POST", r"/api/ai/card")
def ai_card(req, body):
    p = _load(body.get("project_id") or (body.get("project") or {}).get("id", ""), body)
    sc = scene_ops.find_scene(p, body["scene_id"])
    name = body.get("name") or ""
    _usable(name, "_card.png")
    scene_ops.add_ai_card(sc, name, body.get("t_in"), body.get("t_out"), body.get("move") or "zoom_in",
                          width=float(body.get("width") or 0.9), y=float(body.get("y") or 0.43))
    compile_scene(sc)
    return store.save(p)


@route("POST", r"/api/ai/thumbnail")
def ai_thumbnail(req, body):
    """Full-screen AI image + 5-7 word CTA for the first `hold` seconds of the first scene."""
    p = _load(body.get("project_id") or (body.get("project") or {}).get("id", ""), body)
    if not p["scenes"]:
        raise ApiError(400, "project belum punya scene")
    name = body.get("name") or "thumbnail"
    _usable(name, "_card.png" if name != "thumbnail" else ".png")
    cta = [x.strip() for x in (body.get("cta") or "").split("|") if x.strip()]
    words = sum(len(x.split()) for x in cta)
    if not 5 <= words <= 7:
        raise ApiError(400, "teks CTA harus 5-7 kata (sekarang %d)" % words)
    sc = p["scenes"][0]
    hold = float(body.get("hold") or 0.3)
    first = min((c["start"] for c in sc["subtitles"].get("chunks", [])), default=hold + 1)
    scene_ops.add_thumbnail(sc, name, cta, hold)
    compile_scene(sc)
    out = store.save(p)
    return {"project": out, "warning": "narasi mulai %.2f dtk, sebelum thumbnail selesai" % first if first < hold else ""}


# ------------------------------------------------------------------ storyboard sheets
@route("POST", r"/api/projects/(?P<pid>[\w-]+)/storyboard_sheet")
def storyboard_sheet(req, body, pid):
    from . import sheet
    p = _load(pid)
    out = os.path.join(store.project_dir(p["id"]), "storyboard")
    pages, missing = sheet.build(p["id"], out)
    rel = lambda f: "/projects/%s/storyboard/%s" % (p["id"], os.path.basename(f))  # noqa: E731
    return {"pages": [rel(f) for f in pages], "md": rel("%s-storyboard.md" % p["id"]),
            "json": rel("%s-storyboard.json" % p["id"]), "missing": sorted(missing or [])}


# ------------------------------------------------------------------ automatic scene pictures
@route("POST", r"/api/projects/(?P<pid>[\w-]+)/auto_images")
def auto_images(req, body, pid):
    """Footage first, AI image only where no footage matches. Scenes that already have a picture are left alone."""
    p = _load(pid, body)
    rep = scene_images.prepare(p, generate=True)
    return {"project": store.save(p), "report": rep}


# ------------------------------------------------------------------ one-click production
def _thumbnail(p, made):
    """Automatic thumbnail: a picture already placed on a scene + the LLM's 5-7 word CTA, else skipped with a reason."""
    plan = p.get("thumbnail_plan") or {}
    cta = [x.strip() for x in (plan.get("cta") or "").split("|") if x.strip()]
    if not 5 <= sum(len(x.split()) for x in cta) <= 7:
        return "dilewati: JSON LLM tidak punya thumbnail.cta 5-7 kata"
    name = None
    if (plan.get("image_prompt") or "").strip():
        n = scene_images.image_name(p, "thumb")
        try:
            name = ai_images.generate(n, scene_images._prompt(p, plan, kind="thumb"), ref=made[0] if made else None)["name"]
        except Exception as e:  # fall back to a picture already made for a scene
            name = made[0] if made else None
            if not name:
                return "gagal membuat gambar thumbnail: %s" % e
    elif made:
        name = made[0]
    else:
        return "dilewati: tidak ada image_prompt thumbnail"
    scene_ops.add_thumbnail(p["scenes"][0], name, cta, 0.3)
    compile_scene(p["scenes"][0])
    return "dipasang (%s)" % " / ".join(cta)


def _produce_job(pid):
    from . import validator
    job = JOBS["produce:" + pid]
    step = lambda pct, msg, k=None: job.update(pct=pct, msg=msg, **({"done": job["done"] + [k]} if k else {}))  # noqa: E731
    try:
        p = store.load(pid)
        f = (p["audio"].get("narration") or {}).get("file")
        words = narration.transcribe(os.path.join(library.ROOT, f), None, None,
                                     progress=lambda x: step(5 + round(x * 55), "Whisper mendengarkan suara…"))
        if not words:
            raise RuntimeError("Whisper tidak mendengar kata apa pun di WAV ini")
        step(61, "Mencocokkan suara dengan naskah…")
        al = narration.align(p, words)
        res = narration.apply(p, al)
        narration.learn_speed(al)
        recipes.apply_project(p)
        autofix.run(p)
        narration.write_srt(p)
        sync = narration.sync_check(p)
        p["audio"]["narration"]["sync"]["max_error_s"] = sync["max_error_s"]
        store.save(p)
        step(65, "Membuat gambar (maks %d per video)…" % scene_images.MAX_PICTURES, "sync")
        rep = scene_images.prepare(p, generate=True, progress=lambda a, b: step(65 + round(25 * a / max(1, b)),
                                                                            "Membuat gambar %d dari %d…" % (a + 1, b)))
        store.save(p)
        step(91, "Memasang thumbnail…", "images")
        made = [(sc.get("image") or {}).get("name") for sc in p["scenes"] if (sc.get("image") or {}).get("source") in ("footage", "ai") and (sc.get("image") or {}).get("name")]
        thumb = _thumbnail(p, made)
        store.save(p)
        step(96, "Validasi…", "thumbnail")
        from .motion_v2 import prepare
        prepare(p)
        v = validator.validate(p)["summary"]
        job["result"] = {"project": store.save(p), "align": {k: al[k] for k in ("match_ratio", "not_heard", "not_in_script") if k in al},
                         "apply": res, "images": rep, "thumbnail": thumb, "validation": v}
        job.update(state="done", pct=100, msg="Selesai", done=job["done"] + ["validate"])
    except Exception as e:
        job.update(state="error", msg=str(e))


@route("POST", r"/api/produce")
def produce(req, body):
    """One click: LLM JSON (new project, or replace the given one) + narration audio -> background job doing
    Whisper sync, recipes, pictures (max 4), thumbnail and validation. Poll GET /api/projects/<pid>/produce."""
    import threading
    if not narration.whisper_status().get("available"):
        raise ApiError(400, "Whisper lokal belum siap (lihat Pengaturan).")
    pid = body.get("project_id")
    text = (body.get("text") or "").strip()
    if text:
        try:
            data = llm_io.extract_json(text)
        except ValueError as e:
            raise ApiError(400, str(e))
        p = _load(pid) if pid else models.new_project(data.get("title") or "Proyek LLM", data.get("topic", ""),
                                                       data.get("template_id") if data.get("template_id") in library.story_templates() else None)
        try:
            p, rep = llm_io.import_into(p, data)
        except ValueError as e:
            raise ApiError(400, str(e))
    elif pid:
        p, rep = _load(pid), {"warnings": []}
    else:
        raise ApiError(400, "Tempel JSON dari LLM dulu.")
    if not p["scenes"]:
        raise ApiError(400, "Naskah kosong: tempel JSON dari LLM.")
    if body.get("audio"):
        b64 = body["audio"].split(",", 1)[1] if "," in body["audio"][:100] else body["audio"]
        try:
            narration.save_narration(p, base64.b64decode(b64), os.path.basename(body.get("filename") or "narasi.wav"))
        except (ValueError, OSError) as e:
            raise ApiError(400, str(e))
    f = (p["audio"].get("narration") or {}).get("file")
    if not body.get("audio") and (text or not f or not os.path.isfile(os.path.join(library.ROOT, f))):
        try:   # no recording given: the script is voiced by TTS (then given the strong wave variation)
            narration.save_narration(p, relay.tts(" ".join(sc["narration"] for sc in p["scenes"] if sc.get("narration"))), "tts.mp3")
        except Exception as e:
            raise ApiError(502, "Gagal membuat suara TTS: %s" % e)
    p = store.save(p)
    key = "produce:" + p["id"]
    if (JOBS.get(key) or {}).get("state") != "running":
        JOBS[key] = {"state": "running", "pct": 2, "msg": "Naskah dan suara masuk…", "done": ["import", "audio"]}
        threading.Thread(target=_produce_job, args=(p["id"],), daemon=True).start()
    return {"project_id": p["id"], "warnings": rep.get("warnings", [])}


@route("GET", r"/api/projects/(?P<pid>[\w-]+)/produce")
def produce_poll(req, body, pid):
    return JOBS.get("produce:" + pid) or {"state": "none", "pct": 0}


# ------------------------------------------------------------------ footage library (menu Footage)
@route("GET", r"/api/footage")
def footage_list(req, body):
    return {"items": footage.list_items(), "categories": footage.CATEGORIES, "tags": footage.tag_digest()}


@route("POST", r"/api/footage")
def footage_add(req, body):
    b64 = body.get("data") or ""
    if "," in b64[:100]:
        b64 = b64.split(",", 1)[1]
    try:
        return footage.add(base64.b64decode(b64), os.path.basename(body.get("filename") or "foto"), body.get("title") or "",
                           body.get("category") or "lainnya", body.get("tags") or [])
    except ValueError as e:
        raise ApiError(400, str(e))


@route("POST", r"/api/footage/(?P<fid>fp\d+)")
def footage_update(req, body, fid):
    try:
        return footage.update(fid, body.get("title"), body.get("category"), body.get("tags"))
    except KeyError:
        raise ApiError(404, "footage tidak ditemukan")


@route("POST", r"/api/footage/(?P<fid>fp\d+)/delete")
def footage_delete(req, body, fid):
    try:
        footage.delete(fid)
    except KeyError:
        raise ApiError(404, "footage tidak ditemukan")
    return {"ok": True}
