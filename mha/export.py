"""Export the project as the 9 JSON deliverables (+ a zip).

project.json, script.json, storyboard.json, assets.json, visual_dictionary.json,
audio_plan.json, timeline.json, validation_report.json, render_config.json
All are derived from the one project/scene JSON (single source of truth).
"""
import io
import json
import os
import zipfile

from . import library, store, validator
from .compile import compile_project
from .engine.evaluate import timeline_scenes
from .models import VALIDITY_LABEL, now_iso, word_count

FILES = ["project.json", "script.json", "storyboard.json", "assets.json", "visual_dictionary.json", "audio_plan.json",
         "timeline.json", "validation_report.json", "render_config.json"]


def _times(p):
    spans, total = timeline_scenes(p)
    return spans, total


def script_json(p):
    lines = p.get("script", {}).get("lines") or [{"text": s["narration"], "validity": s["validity"], "beat": s["beat"],
                                                  "source_ids": s.get("source_ids", [])} for s in p["scenes"]]
    wps = float(p["settings"].get("words_per_second", 2.5))
    wc = sum(word_count(l["text"]) for l in lines)
    by = {v: [l["text"] for l in lines if l["validity"] == v] for v in VALIDITY_LABEL}
    src = {s["id"]: s for s in p.get("sources", [])}
    return {
        "title": p["title"], "topic": p.get("topic"), "template_id": p.get("template_id"),
        "word_count": wc, "estimated_seconds": round(wc / wps, 1), "words_per_second": wps,
        "target_words": [p["settings"].get("word_min", 130), p["settings"].get("word_max", 150)],
        "narration_text": " ".join(l["text"] for l in lines),
        "lines": [{"n": i + 1, "text": l["text"], "validity": l["validity"], "validity_label": VALIDITY_LABEL.get(l["validity"]),
                   "beat": l.get("beat"), "words": word_count(l["text"]),
                   "sources": [src[s]["title"] if s in src else s for s in l.get("source_ids", [])]} for i, l in enumerate(lines)],
        "separated": {"facts": by["fact"], "myths": by["myth"], "theories": by["theory"],
                      "interpretations": by["interpretation"], "questions": by["question"]},
        "sources": p.get("sources", []),
    }


def storyboard_json(p):
    out = []
    styles = library.validity_styles()
    for i, s in enumerate(p["scenes"]):
        st = s.get("staging", {})
        out.append({
            "n": i + 1, "id": s["id"], "start": s.get("start_time"), "end": s.get("end_time"), "duration": s["duration"],
            "beat": s["beat"], "validity": s["validity"], "on_screen_label": styles.get(s["validity"], {}).get("label") or "",
            "evidence_level": s.get("evidence_level"), "sources": s.get("source_ids", []),
            "narration": s["narration"], "subtitle": [c["text"] for c in (s.get("subtitles") or {}).get("chunks", [])],
            "background": s["background"], "focal_point": st.get("focal_point"), "visual_question": st.get("visual_question"),
            "staging": st, "camera": s["camera"].get("preset"), "camera_intensity": s["camera"].get("intensity"),
            "transition_in": s["transition_in"].get("type"), "transition_out": (s.get("transition_out") or {}).get("type"),
            "atmosphere": (s.get("atmosphere") or {}).get("presets", []), "grade": s.get("grade"), "palette": s.get("color_palette"),
            "intensity": s.get("intensity"),
            "layers": [{"id": l["id"], "role": l["role"], "asset": l.get("asset"), "depth": l.get("depth"),
                        "motion": [m.get("preset") for m in l.get("motions", [])],
                        "keyframes": len(l.get("keyframes", [])), "visibility": l.get("visibility")} for l in s["layers"]],
            "sound_effects": [x["sound_id"] for x in s.get("sound_effects", [])], "ambience": [a["sound_id"] for a in s.get("ambience", [])],
            "image_prompt": s.get("image_prompt"), "animation_prompt": s.get("animation_prompt"),
        })
    return {"title": p["title"], "aspect": "9:16", "scenes": out}


def assets_json(p):
    used = {}
    for s in p["scenes"]:
        pairs = []
        for l in s["layers"]:
            if l.get("type") == "rig" and l.get("rig"):
                pairs += [(part["asset"].replace("{skin}", l.get("skin", "")), l) for part in l["rig"].get("parts", [])]
            elif l.get("asset"):
                pairs.append((l["asset"], l))
        for a, l in pairs:
            e = used.setdefault(a, {"path": "assets/" + a, "roles": set(), "scenes": [], "placeholder": a.startswith("placeholder/"),
                                    "exists": os.path.isfile(os.path.join(library.ASSETS, a)), "prompts": []})
            e["roles"].add(l["role"])
            if s["id"] not in e["scenes"]:
                e["scenes"].append(s["id"])
                if s.get("image_prompt"):
                    e["prompts"].append({"scene": s["id"], "image_prompt": s["image_prompt"]})
    images = []
    for a, e in sorted(used.items()):
        e["roles"] = sorted(e["roles"])
        e["final_art_needed"] = e["placeholder"]
        e["prompts"] = e["prompts"][:2]
        images.append(dict(e, id=a))
    snd = library.sound_library()["sounds"]
    sounds = sorted({x["sound_id"] for s in p["scenes"] for x in s.get("sound_effects", []) + s.get("ambience", [])} |
                    {s["music"]["track_id"] for s in p["scenes"] if (s.get("music") or {}).get("track_id")})
    music = library.music_library()["tracks"]
    return {
        "images": images,
        "audio": [{"id": sid, "kind": "music" if sid in music else ("ambience" if snd.get(sid, {}).get("loopable") else "sfx"),
                   "placeholder": True, "synth_recipe": (snd.get(sid) or music.get(sid) or {}).get("synth"),
                   "final_file_needed": True} for sid in sounds],
        "fonts": [{"id": "subtitle", "placeholder": True, "fallback": "system sans (Helvetica/Arial/DejaVu)",
                   "note": "Ganti dengan font final di render_config.json > font"}],
        "narration": {"file": p["audio"]["narration"].get("file"), "placeholder": not p["audio"]["narration"].get("file")},
        "summary": {"images": len(images), "placeholder_images": sum(1 for i in images if i["placeholder"]),
                    "missing": [i["id"] for i in images if not i["exists"]], "audio": len(sounds)},
    }


def visual_dictionary_json(p):
    d = library.dictionary()
    by_ref = {}
    for eid, e in d.items():
        ref = e.get("engine_ref") or {}
        by_ref[(ref.get("type"), ref.get("key"))] = eid
    ids = []

    def add(eid):
        if eid and eid in d and eid not in ids:
            ids.append(eid)
    for s in p["scenes"]:
        for eid in s.get("dictionary_refs", []):
            add(eid)
        add(by_ref.get(("kit", s["background"].get("kit"))))
        add(by_ref.get(("camera", s["camera"].get("preset"))))
        add(by_ref.get(("transition", s["transition_in"].get("type"))))
        for a in (s.get("atmosphere") or {}).get("presets", []):
            add(by_ref.get(("atmosphere", a)))
        for l in s["layers"]:
            for m in l.get("motions", []):
                add(by_ref.get(("motion", m.get("preset"))))
        for x in s.get("sound_effects", []) + s.get("ambience", []):
            add(by_ref.get(("sound", x["sound_id"])))
    return {"count": len(ids), "entries": [d[i] for i in ids]}


def audio_plan_json(p):
    spans, total = _times(p)
    snd = library.sound_library()
    rules = snd.get("rules", {})
    music_lib = library.music_library()["tracks"]
    a = p["audio"]
    events, amb, music, drops = [], [], [], []
    track = None
    for t0, t1, sc in spans:
        for x in sc.get("sound_effects", []):
            events.append({"sound_id": x["sound_id"], "time": round(t0 + float(x.get("start", 0)), 3), "volume": x.get("volume"),
                           "role": x.get("role", "primary"), "scene": sc["id"]})
        for x in sc.get("ambience", []):
            amb.append({"sound_id": x["sound_id"], "start": round(t0, 3), "end": round(t1, 3), "volume": x.get("volume"), "scene": sc["id"]})
        m = sc.get("music") or {}
        if m.get("track_id") and m["track_id"] != track:
            if music:
                music[-1]["end"] = round(t0, 3)
            track = m["track_id"]
            music.append({"track_id": track, "start": round(t0, 3), "end": round(total, 3), "volume": m.get("volume", a.get("music_volume", 0.3)),
                          "label": (music_lib.get(track) or {}).get("name")})
        if m.get("silence_drop"):
            sd = rules.get("silence_drop_before_key_fact", {"duration": 0.6, "music_to": 0.0})
            drops.append({"time": round(t0, 3), "duration": sd.get("duration", 0.6), "music_to": sd.get("music_to", 0.0), "scene": sc["id"]})
    speech = []
    for t0, t1, sc in spans:
        for c in (sc.get("subtitles") or {}).get("chunks", []):
            speech.append([round(t0 + c["start"], 3), round(t0 + c["end"], 3)])
    return {
        "duration": round(total, 3),
        "narration": {"file": a["narration"].get("file"), "volume": a["narration"].get("volume", 1.0), "role": "primary",
                      "words_per_second": p["settings"].get("words_per_second"), "speech_windows": speech,
                      "note": "Tanpa file narasi: render memakai subtitle saja; rekam VO lalu isi audio.narration.file."},
        "music": music, "silence_drops": drops, "ambience": amb, "sfx": events,
        "mix_rules": {"music_ratio": [rules.get("music_min_ratio", 0.25), rules.get("music_max_ratio", 0.35)],
                      "ambience_ratio": [rules.get("ambience_min_ratio", 0.15), rules.get("ambience_max_ratio", 0.25)],
                      "max_primary_sfx_per_scene": rules.get("max_primary_sfx_per_scene", 3),
                      "duck_db_under_narration": rules.get("duck_db_under_narration", -8), "sfx_peak_max": rules.get("sfx_peak_max", 0.8)},
    }


def timeline_json(p):
    spans, total = _times(p)
    rows = []
    for t0, t1, sc in spans:
        tr = sc.get("transition_in") or {}
        rows.append({
            "id": sc["id"], "start": round(t0, 3), "end": round(t1, 3), "duration": sc["duration"], "beat": sc["beat"],
            "validity": sc["validity"], "camera": sc["camera"].get("preset"),
            "transition_in": {"type": tr.get("type"), "render_as": tr.get("render_as"), "start": round(t0, 3),
                              "end": round(t0 + float(tr.get("duration") or 0), 3)},
            "subtitles": [{"text": c["text"], "start": round(t0 + c["start"], 3), "end": round(t0 + c["end"], 3)}
                          for c in (sc.get("subtitles") or {}).get("chunks", [])],
            "keyframes": sum(len(l.get("keyframes", [])) for l in sc["layers"]) + len(sc["camera"].get("keyframes", [])),
            "layers": len(sc["layers"]),
        })
    fps = int(p["settings"].get("fps", 30))
    return {"duration": round(total, 3), "fps": fps, "frames": int(round(total * fps)), "scenes": rows}


def render_config_json(p):
    s = p["settings"]
    fps = int(s.get("fps", 30))
    _, total = _times(p)
    return {
        "project_id": p["id"], "project_file": "projects/%s/project.json" % p["id"],
        "width": s.get("width", 1080), "height": s.get("height", 1920), "fps": fps, "duration": round(total, 3),
        "frames": int(round(total * fps)),
        "video": {"codec": "libx264", "crf": 18, "preset": "medium", "pix_fmt": "yuv420p"},
        "audio": {"codec": "aac", "bitrate": "192k", "sample_rate": 48000, "mix": "audio_plan.json"},
        "output": "projects/%s/render/%s-1080x1920.mp4" % (p["id"], p["id"]),
        "preview": {"scale": 0.5, "fps": 15, "scenes": "1-5"},
        "font": None, "workers": "auto",
        "commands": {
            "full": "./render.sh %s" % p["id"],
            "preview_5_scenes": "./render.sh %s --preview" % p["id"],
            "python": "python -m mha.render projects/%s/project.json" % p["id"],
        },
        "note": "Render dijalankan lokal di Mac. Engine render membaca scene JSON yang sama dengan preview browser.",
    }


def build_all(project):
    p = compile_project(project)
    report = validator.validate(p)
    out = {
        "project.json": p, "script.json": script_json(p), "storyboard.json": storyboard_json(p), "assets.json": assets_json(p),
        "visual_dictionary.json": visual_dictionary_json(p), "audio_plan.json": audio_plan_json(p), "timeline.json": timeline_json(p),
        "validation_report.json": dict(report, generated_at=now_iso()), "render_config.json": render_config_json(p),
    }
    return out


def write_all(project):
    """Write the 9 files to projects/<id>/export/ and a zip next to them. Returns a manifest."""
    files = build_all(project)
    d = os.path.join(store.project_dir(project["id"]), "export")
    os.makedirs(d, exist_ok=True)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in FILES:
            data = json.dumps(files[name], ensure_ascii=False, indent=1)
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(data)
            z.writestr(name, data)
    zname = "%s-export.zip" % project["id"]
    with open(os.path.join(d, zname), "wb") as f:
        f.write(buf.getvalue())
    base = "/projects/%s/export/" % project["id"]
    return {"dir": d, "files": [{"name": n, "url": base + n, "bytes": os.path.getsize(os.path.join(d, n))} for n in FILES],
            "zip": base + zname, "validation": files["validation_report.json"]["summary"]}
