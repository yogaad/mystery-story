"""Image / animation prompt builder from the scene JSON (no external AI)."""
from . import library

VALIDITY_PROMPT = {
    "fact": "documentary clarity, natural muted teal and grey, stable framing, real location and objects only",
    "myth": "sepia printed illustration, paper texture, engraved book-page look, labelled as myth or fiction",
    "theory": "dark blue haze, fog, partially hidden objects, ambiguous, possible / suggested / unconfirmed scenario",
    "interpretation": "desaturated symbolic image, silhouettes, negative space, ambiguous non-literal framing",
    "question": "static composition, reduced information, single unresolved object, long held frame",
}


def build(project, scene):
    style = project.get("settings", {}).get("style", {})
    kits = library.scene_kits()
    kit = kits.get((scene.get("background") or {}).get("kit") or "", {})
    subjects = [l.get("name") or l["id"] for l in scene.get("layers", [])
                if l.get("role") in ("subject", "evidence", "character") and l.get("visible", True) is not False]
    chars = [l for l in scene.get("layers", []) if l.get("role") == "character"]
    st = scene.get("staging") or {}
    parts = [", ".join(style.get("keywords", [])),
             (kit.get("label") or scene.get("background", {}).get("description") or "").lower(),
             ("focus on " + ", ".join(subjects[:4])) if subjects else "",
             "characters only as faceless silhouettes" if chars and style.get("no_faces", True) else "",
             "no people visible" if not chars else "",
             VALIDITY_PROMPT.get(scene.get("validity"), ""),
             "lighting: " + (scene.get("lighting", {}).get("key") or kit.get("lighting") or "overcast"),
             "mood: " + (scene.get("atmosphere", {}).get("mood") or kit.get("mood") or "quiet unease"),
             "separate layers: background, midground, subject, foreground obstruction, fog, light",
             "empty lower third for subtitles", "vertical 9:16"]
    image = ", ".join(p for p in parts if p)
    cam = library.camera_presets().get((scene.get("camera") or {}).get("preset") or "", {})
    motions = []
    for l in scene.get("layers", []):
        names = [p.get("name") for p in l.get("presets", [])]
        if names:
            motions.append("%s: %s" % (l.get("name") or l["id"], ", ".join(names)))
    anim = "; ".join(filter(None, [
        "camera " + (cam.get("label", "locked off").lower()) + (" toward " + st["focal_point"] if st.get("focal_point") else ""),
        "primary motion first, secondary motion delayed 0.1-0.4s, atmosphere slowest, foreground moves least",
        "; ".join(motions[:6]),
        "no fast zoom, no linear camera, hold the last beat" if scene.get("validity") in ("question", "fact") else "",
    ]))
    return {"image_prompt": image, "animation_prompt": anim}
