"""Build the two character test scenes with the same scene operations the editor uses.

  mary-celeste-pelaut-sekoci     ship (cartoon close shot, characters at scale 1.55): climb aboard ->
                                 two slowing steps -> stop at the two empty chocks -> realise (pause,
                                 alert face) -> turn head and shoulders back to the companion
  flannan-penjaga-jas-hujan      lighthouse: walk in from the door -> stop under the pegs with one
                                 oilskin -> turn back to the open door

Nothing here is engine code: kits, props, characters and actions come from the dictionary,
and every number below (path, timing, footfalls, gaze target) is plain scene JSON that the
editor can change. Run: python3 tools/scenes/character_tests.py
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from mha import library, models, scene_ops, store  # noqa: E402
from mha.compile import compile_scene  # noqa: E402


def story(name):
    with open(os.path.join(ROOT, "stories", name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def move_before(scene, layer_id, before_id):
    ls = scene["layers"]
    lay = next(l for l in ls if l["id"] == layer_id)
    ls.remove(lay)
    ls.insert(next(i for i, l in enumerate(ls) if l["id"] == before_id), lay)


def move_after(scene, layer_id, after_id):
    ls = scene["layers"]
    lay = next(l for l in ls if l["id"] == layer_id)
    ls.remove(lay)
    ls.insert(next(i for i, l in enumerate(ls) if l["id"] == after_id) + 1, lay)


def base_project(pid, title, topic, story_name, duration):
    st = story(story_name)
    p = models.new_project(title, topic, None)
    p["id"] = pid
    p["sources"] = st["sources"]
    p["research_notes"] = st["research_notes"]
    # a character test shot: no narration on purpose (it must read without subtitles)
    p["settings"].update({"target_duration": duration, "duration_tolerance": 0.5, "word_min": 0, "word_max": 0})
    sc = models.new_scene(1, narration="", validity="fact", duration=duration, beat="evidence")
    sc["id"] = "sc_01"
    sc["subtitles"]["auto"] = False
    sc["subtitles"]["chunks"] = []
    return p, sc


def finish(p, sc, refs):
    sc["camera"] = {"preset": "locked_off", "intensity": 1.0, "keyframes": [], "motions": []}
    sc["dictionary_refs"] = refs
    compile_scene(sc)
    p["scenes"] = [sc]
    models.retime(p)
    return p


CAP = 1088 / 1920      # rail cap top in the cartoon ship set (tools/art/ship_side_cartoon.py)
DECK = 0.83            # walking line (soles)
SCALE = 1.55           # close shot: characters large enough to read on a phone
CHOCKS = [0.765, 0.80]  # bottom centre of the pair of empty chocks


def ship():
    p, sc = base_project("mary-celeste-pelaut-sekoci", "Mary Celeste: pelaut menyadari sekoci kapal hilang",
                         "Uji karakter 5 detik: naik ke dek, dua langkah melambat, berhenti di dua penyangga sekoci kosong, "
                         "jeda menyadari, menoleh ke rekan", "mary_celeste", 5.0)
    sc["source_ids"] = ["src_gib", "src_begg"]
    sc["image_prompt"] = ("2D animated series style documentary scene, side view of a 19th century brigantine deck on a bright afternoon, "
                          "a sailor in a navy peacoat and red scarf beside two empty wooden lifeboat chocks with a cut lashing, "
                          "a second sailor climbing over the rail, a wooden rowboat with oars on the sea beyond the rail, "
                          "bold outlines, cel shading, warm light from the right, vertical 9:16")
    sc["animation_prompt"] = ("locked camera; the sailor climbs over the rail, takes two planted steps that slow down, stops in "
                              "front of the two empty chocks, freezes as he realises the lifeboat is gone, then turns his head "
                              "and shoulders back to his companion while his hand points at the chocks")
    scene_ops.apply_entry(sc, "BACKGROUND_SHIP_DECK_EMPTY_003")
    sc["grade"] = {"saturation": 1.0, "tint": "#ffe2b0", "tint_opacity": 0.05}
    boat = scene_ops.add_object(sc, "discovery_boat", position=[0.30, 0.552], depth=0.3)[0]
    boat["id"] = "discovery_boat"
    boat["name"] = "Perahu tim penemu (Dei Gratia), di luar kapal"
    move_after(sc, "discovery_boat", "k_waves_mid")
    comp = scene_ops.add_character(sc, "sailor", "companion", position=[0.11, DECK], layer_id="char_companion")
    move_before(sc, "char_companion", "k_deck")
    mate = scene_ops.add_character(sc, "sailor", "mate", position=[0.29, DECK], layer_id="char_mate")
    for ch in (comp, mate):
        ch["scale"] = SCALE
    # copy of the bulwark (and the deck below it) in front of the climber until he is over the rail
    x0, y0 = 100, 1082
    occ = models.new_layer("rail_front", "foreground", "scenes/ship_side/rail_occluder.png",
                           name="Salinan pagar (menutupi tubuh saat di balik pagar)", width=360 / 1080, anchor=[0.0, 0.0],
                           position=[x0 / 1080, y0 / 1920], depth=0.5, visibility="clear")
    sc["layers"].insert(sc["layers"].index(mate) + 1, occ)
    A = scene_ops.add_action
    A(sc, "char_companion", "climb_aboard", 1.5, 3.3, {"rail": [0.11, CAP], "until": "hands_on_rail", "rise_from": 0.09,
                                                       "occluder": None})
    A(sc, "char_mate", "climb_aboard", 0.0, 1.5, {"rail": [0.27, CAP], "deck_y": DECK, "land_x": 0.29, "occluder": "rail_front"})
    A(sc, "char_mate", "walk_steps", 1.55, 2.85, {"footfalls": [[0.44, DECK], [0.50, DECK]], "step_times": [1.0, 1.45],
                                                  "arm_swing": 14.0, "lean": 3.0})
    A(sc, "char_mate", "stop_settle", 2.85, 3.75, {"weight": 0.55, "notice": [CHOCKS[0], 0.70],
                                                   "react": {"at": 0.4, "lean": -5.0, "expression": "alert", "head_up": 0.35}})
    A(sc, "char_mate", "head_turn", 3.8, 4.55, {"target": [0.11, 0.50], "shoulders": 0.8,
                                                "gesture": {"arm": "R", "toward": [CHOCKS[0], 0.72]}})
    mate["name"] = "Mualim Dei Gratia (naik ke kapal)"
    comp["name"] = "Rekan di pagar"
    cradle = next(l for l in sc["layers"] if l["id"] == "k_davits")
    cradle["name"] = "Dua penyangga sekoci kosong (sekoci Mary Celeste hilang)"
    cradle["library_id"] = "lifeboat_cradle_empty"
    cradle["source_ref"] = "src_gib"
    sc["staging"].update({
        "focal_point": "k_davits", "visual_question": "Sekocinya ke mana?",
        "eye_path": "pelaut naik di pagar kiri (perahunya di laut di belakang) → dua langkah melambat → dua penyangga kosong "
                    "(kanan, kayu terang) → jeda kaget → tatapan dan bahu kembali ke rekan di pagar",
        "foreground_shape": "gulungan tali kiri bawah dan tong kanan bawah membingkai dek",
        "background_depth": "perahu dayung tim penemu di laut biru di balik pagar, layar dan tali temali di atas",
        "primary_motion": "pelaut naik, menapak dua kali dan melambat, berhenti di depan penyangga kosong, kaget, menoleh ke rekan",
        "secondary_motion": "ekor mantel menyusul gerak pinggul; napas; perahu dan ombak bergerak pelan",
        "emotional_pause": "diam 0,5 dtk saat menyadari sekoci hilang; kamera diam",
        "framing": {"scale": SCALE, "walking_line": DECK, "rail_cap": round(CAP, 4), "chocks_bottom_centre": CHOCKS,
                    "keep_in_frame": ["k_davits", "char_mate.head"]},
    })
    refs = ["BACKGROUND_SHIP_DECK_EMPTY_003", "CHARACTER_SAILOR_MATE_001", "CHARACTER_SAILOR_COMPANION_002",
            "MOTION_CLIMB_ABOARD_060", "MOTION_WALK_STEPS_061", "MOTION_STOP_SETTLE_062", "MOTION_HEAD_TURN_063",
            "PROP_LIFEBOAT_CRADLE_EMPTY_001", "PROP_DISCOVERY_BOAT_002", "MOTION_BOAT_DRIFT_055", "CAMERA_LOCKED_OFF_013"]
    return finish(p, sc, refs)


def lighthouse():
    p, sc = base_project("flannan-penjaga-jas-hujan", "Flannan Isles: penjaga pengganti dan jas hujan yang tertinggal",
                         "Uji karakter 5,5 detik: masuk dari pintu, berhenti di bawah gantungan, menoleh ke pintu", "flannan_isles", 5.5)
    sc["source_ids"] = ["src_muir", "src_moore"]
    sc["image_prompt"] = ("2D layered documentary illustration, whitewashed lighthouse room, open door with grey sea light, "
                          "a peg rail with one yellow oilskin and two empty pegs, vertical 9:16")
    sc["animation_prompt"] = ("static camera; the relief keeper walks in from the door with four planted steps, stops under the pegs, "
                              "glances up at them, then turns his head back to the open door")
    scene_ops.apply_entry(sc, "BACKGROUND_LIGHTHOUSE_STAIRS_016")
    keeper = scene_ops.add_character(sc, "sailor", "keeper", position=[0.84, 0.7], facing=-1, layer_id="char_keeper")
    keeper["name"] = "Penjaga pengganti"
    A = scene_ops.add_action
    A(sc, "char_keeper", "walk_steps", 0.4, 2.5, {"footfalls": [[0.75, 0.7], [0.655, 0.703], [0.565, 0.7], [0.49, 0.702]],
                                                  "arm_swing": 12.0, "lift": 0.018})
    A(sc, "char_keeper", "stop_settle", 2.5, 3.1, {"weight": 0.5, "notice": [0.33, 0.37]})
    A(sc, "char_keeper", "head_turn", 3.6, 4.4, {"target": [0.86, 0.46], "turn": 0.6})
    for lid, nm in (("k_coat", "Satu jas hujan masih tergantung"), ("k_pegs", "Dua pasak kosong: dua jas hujan hilang")):
        lay = next(l for l in sc["layers"] if l["id"] == lid)
        lay["name"] = nm
        lay["source_ref"] = "src_muir"
    sc["staging"].update({
        "focal_point": "k_pegs", "visual_question": "Dua jas hujan ke mana?",
        "eye_path": "pintu terang (kanan) → penjaga berjalan ke kiri → gantungan: satu jas, dua pasak kosong → tatapan balik ke pintu",
        "foreground_shape": "kaki tangga melingkar di kiri",
        "background_depth": "laut abu-abu di ambang pintu dan jendela tinggi",
        "primary_motion": "penjaga melangkah empat kali, berhenti, melirik gantungan, menoleh ke pintu",
        "secondary_motion": "jas hujan berayun pelan; debu; bayangan bergeser",
        "emotional_pause": "tahan setelah menoleh; kamera diam",
    })
    refs = ["BACKGROUND_LIGHTHOUSE_STAIRS_016", "CHARACTER_LIGHTHOUSE_KEEPER_003", "MOTION_WALK_STEPS_061",
            "MOTION_STOP_SETTLE_062", "MOTION_HEAD_TURN_063", "PROP_PEG_RAIL_003", "PROP_OILSKIN_ONE_004", "CAMERA_LOCKED_OFF_013"]
    return finish(p, sc, refs)


def main():
    library.clear_cache()
    for p in (ship(), lighthouse()):
        store.save(p)
        for l in p["scenes"][0]["layers"]:
            rep = l.get("action_report")
            if rep:
                print(p["id"], l["id"], [a["dict_id"] for a in rep["actions"]], rep["warnings"])


if __name__ == "__main__":
    main()
