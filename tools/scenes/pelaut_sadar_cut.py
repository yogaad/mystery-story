"""Two-shot preview (5 s, no narration, no subtitles): the mate's last step in the side-view rig, then a cut
to the illustrated 3/4 key frame at the moment his front foot lands.

  sc_01  side view, rig (1.55 s): three steps that slow down, walking screen-left -> screen-right toward the
         chocks; the shot ends on the frame the last (front) foot plants.
  sc_02  3/4 key frame (3.45 s): same screen direction (he faces right). Landing settle, a small upward jolt
         of surprise, a held beat, then the camera eases in toward the two empty chocks.

Only scene JSON + existing engine features (rig actions, image layers, layer/camera keyframes).
Run: python3 tools/scenes/pelaut_sadar_cut.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mha import library, models, scene_ops, store  # noqa: E402
from mha.compile import compile_scene  # noqa: E402
from character_tests import CAP, CHOCKS, DECK, SCALE, base_project, move_after, move_before  # noqa: E402

PID = "mary-celeste-pelaut-sadar"
SHOT1 = 1.55  # cut on the landing of the last step (footfall at ~1.54 s); validator minimum is 1.5 s
SHOT2 = 3.45
FRONT_SOLE = [362 / 1080, 1472 / 1920]   # anchor of the 3/4 sailor: his planted front foot stays put when he moves
CHOCK_FOCUS = [0.545, 0.55]              # toward the two empty chocks; at zoom 1.12 the frame edge stays inside the art (<= 1 - 0.5/1.12)


def kf(prop, a, b, s, e, easing="easeInOutSine"):
    return {"property": prop, "from": a, "to": b, "start": s, "end": e, "easing": easing}


def shot_side(p):
    sc = models.new_scene(1, narration="", validity="fact", duration=SHOT1, beat="evidence")
    sc["id"] = "sc_01"
    sc["subtitles"].update({"auto": False, "chunks": []})
    sc["source_ids"] = ["src_gib", "src_begg"]
    sc["image_prompt"] = ("2D animated series style documentary scene, side view of a 19th century brigantine deck on a bright "
                          "afternoon, a sailor in a navy peacoat and red scarf walking toward two empty wooden lifeboat chocks, "
                          "a wooden rowboat on the sea beyond the rail, bold outlines, cel shading, vertical 9:16")
    sc["animation_prompt"] = "locked camera; the sailor takes his last steps, slowing down, and plants his front foot"
    scene_ops.apply_entry(sc, "BACKGROUND_SHIP_DECK_EMPTY_003")
    sc["grade"] = {"saturation": 1.0, "tint": "#ffe2b0", "tint_opacity": 0.05}
    boat = scene_ops.add_object(sc, "discovery_boat", position=[0.30, 0.552], depth=0.3)[0]
    boat["id"] = "discovery_boat"
    move_after(sc, "discovery_boat", "k_waves_mid")
    mate = scene_ops.add_character(sc, "sailor", "mate", position=[0.36, DECK], layer_id="char_mate")
    mate["scale"] = SCALE
    mate["name"] = "Mualim Dei Gratia (langkah terakhir)"
    mate["start_pose"] = {"feet": {"L": [0.28, DECK], "R": [0.33, DECK]}}
    move_before(sc, "char_mate", "k_rail")
    scene_ops.add_action(sc, "char_mate", "walk_steps", 0.0, 1.75, {"footfalls": [[0.38, DECK], [0.44, DECK], [0.50, DECK]],
                                                                     "step_times": [0.9, 1.0, 1.45], "arm_swing": 14.0, "lean": 3.0})
    cradle = next(l for l in sc["layers"] if l["id"] == "k_davits")
    cradle.update({"name": "Dua penyangga sekoci kosong", "library_id": "lifeboat_cradle_empty", "source_ref": "src_gib"})
    sc["camera"] = {"preset": "locked_off", "intensity": 1.0, "keyframes": [], "motions": []}
    sc["transition_out"] = {"type": "match_cut", "duration": 0.0}
    sc["staging"].update({"focal_point": "char_mate", "visual_question": "Ke mana dia berjalan?",
                          "primary_motion": "dua langkah terakhir melambat, kiri ke kanan layar",
                          "framing": {"scale": SCALE, "walking_line": DECK, "rail_cap": round(CAP, 4), "chocks_bottom_centre": CHOCKS}})
    sc["dictionary_refs"] = ["BACKGROUND_SHIP_DECK_EMPTY_003", "CHARACTER_SAILOR_MATE_001", "MOTION_WALK_STEPS_061",
                             "PROP_LIFEBOAT_CRADLE_EMPTY_001", "PROP_DISCOVERY_BOAT_002", "CAMERA_LOCKED_OFF_013"]
    compile_scene(sc)
    return sc


def shot_3q(p):
    sc = models.new_scene(2, narration="", validity="fact", duration=SHOT2, beat="evidence")
    sc["id"] = "sc_02"
    sc["subtitles"].update({"auto": False, "chunks": []})
    sc["source_ids"] = ["src_gib", "src_begg"]
    sc["background"] = {"dict_id": None, "kit": None, "description": "Dek Mary Celeste, tiga perempat (ilustrasi key frame)"}
    sc["image_prompt"] = ("2D animated series style documentary scene, three-quarter view of a 19th century brigantine deck, a sailor "
                          "in a navy peacoat and red scarf stops and leans toward two empty wooden lifeboat chocks, a rowboat far "
                          "out beyond the rail, bold outlines, cel shading, vertical 9:16")
    sc["animation_prompt"] = ("cut in as his front foot lands; small settle, a jolt of surprise, a held beat, then the camera eases in "
                              "toward the two empty chocks")
    d = "scenes/mary_celeste_3q/"
    full = dict(width=1.0, anchor=[0.5, 0.5], position=[0.5, 0.5], depth=1.0)
    L = [models.new_layer("q_bg", "background", d + "background.png", name="Langit, laut, layar, pagar dan dek (3/4)", **full),
         models.new_layer("q_boat", "subject", d + "boat.png", name="Perahu tim penemu di balik pagar", **full),
         models.new_layer("q_shadows", "midground", d + "shadows.png", name="Bayangan kontak dan bayangan jatuh",
                          blend="multiply", **full),
         models.new_layer("q_chocks", "evidence", d + "chocks.png", name="Dua penyangga sekoci kosong", source_ref="src_gib",
                          **full),
         models.new_layer("q_sailor", "character", d + "sailor_3q.png", name="Mualim, pose ilustrasi 3/4", width=1.0,
                          anchor=FRONT_SOLE, position=FRONT_SOLE, depth=1.0, visibility="clear"),
         models.new_layer("q_fore", "foreground", d + "foreground.png", name="Gulungan tali dan tong", **full)]
    # the shadow layer already has the shadow colour baked in: plain alpha over, not multiply
    L[2]["blend"] = "normal"
    s = L[4]
    s["keyframes"] = [kf("scale", 1.006, 0.995, 0.0, 0.12, "easeOutQuad"),     # weight lands on the front foot
                      kf("scale", 0.995, 1.012, 0.12, 0.34, "easeOutBack"),     # jolt of surprise
                      kf("scale", 1.012, 1.0, 0.34, 0.95, "easeInOutSine")]     # held, breath out
    sc["layers"] = L
    sc["camera"] = {"preset": "locked_off", "intensity": 1.0, "motions": [],
                    "keyframes": [kf("center", [0.5, 0.5], CHOCK_FOCUS, 1.2, 3.45, "easeInOutCubic"),
                                  kf("zoom", 1.0, 1.12, 1.2, 3.45, "easeInOutCubic")]}
    sc["grade"] = {"saturation": 1.0, "tint": "#ffe2b0", "tint_opacity": 0.04}
    sc["transition_in"] = {"type": "match_cut", "duration": 0.0}
    sc["staging"].update({
        "focal_point": "q_chocks", "visual_question": "Sekocinya ke mana?",
        "eye_path": "potong saat kaki depan menapak → wajah kaget (kiri atas) → tangan terbuka → dua penyangga kosong (kanan)",
        "primary_motion": "menapak, tersentak kecil, diam, kamera mendekat ke penyangga",
        "emotional_pause": "diam ~1 dtk setelah tersentak sebelum kamera bergerak",
        "continuity": "arah gerak kiri→kanan layar sama dengan shot 1; pelaut tetap di kiri, penyangga di kanan"})
    sc["dictionary_refs"] = ["CHARACTER_SAILOR_MATE_001", "PROP_LIFEBOAT_CRADLE_EMPTY_001", "PROP_DISCOVERY_BOAT_002"]
    compile_scene(sc)
    return sc


def build():
    library.clear_cache()
    p, _ = base_project(PID, "Mary Celeste: pelaut sadar (potong ke 3/4)",
                        "Preview 5 detik: langkah terakhir (rig samping), potong ke key frame 3/4 saat kaki depan menapak, "
                        "jeda reaksi, perhatian ke dua penyangga kosong", "mary_celeste", SHOT1 + SHOT2)
    p["scenes"] = [shot_side(p), shot_3q(p)]
    models.retime(p)
    return p


if __name__ == "__main__":
    pr = build()
    store.save(pr)
    rep = pr["scenes"][0]["layers"]
    for l in rep:
        if l.get("action_report"):
            print(l["id"], l["action_report"]["footfalls"], l["action_report"]["warnings"])
