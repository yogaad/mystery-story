"""Two figuran (extras) examples built from the same rig, combined only through scene JSON:

  figuran-mary-celeste-tali    the Dei Gratia mate's last steps (as in the approved side shot); behind him a Dei
                               Gratia hand (skin "crew") holds the line of their boat, belayed on the rail: hands
                               locked on the rope, leaning back, small tugs. Smaller, further left, never the focus.
  figuran-flannan-lentera      the relief keeper walks to the pegs (as in the approved test); a second keeper (skin
                               "keeper_aide") comes in at the door later carrying a storm lantern that swings with
                               his steps, and stops there. Smaller and further back; the focus stays on the pegs.

Rig: data/rigs/sailor.json (one rig). Skins / actions / props: data/figuran.json + data/character_actions.json.
Run: python3 tools/scenes/figuran_examples.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mha import library, models, scene_ops, store  # noqa: E402
from mha.compile import compile_scene  # noqa: E402
import character_tests as ct  # noqa: E402
import pelaut_sadar_cut as cut  # noqa: E402

CREW_SCALE = 1.2        # lead mate is 1.55 -> 0.77 of the lead
LINE_ANCHOR = [0.03, ct.CAP + 0.004]   # belaying point on the rail cap (left)
LINE_TAIL = [0.21, 0.815]               # slack end lying on the deck behind him


def on_line(u):
    return [LINE_ANCHOR[0] + (LINE_TAIL[0] - LINE_ANCHOR[0]) * u, LINE_ANCHOR[1] + (LINE_TAIL[1] - LINE_ANCHOR[1]) * u]


def mary_celeste():
    library.clear_cache()
    p, _ = ct.base_project("figuran-mary-celeste-tali", "Figuran: awak Dei Gratia menahan tali",
                           "Contoh figuran: awak Dei Gratia (skin crew) menahan tali di belakang mualim yang berjalan ke penyangga kosong",
                           "mary_celeste", 4.0)
    sc = cut.shot_side(p)
    sc["duration"] = 4.0
    sc["transition_out"] = {"type": "cut", "duration": 0.0}
    mate = next(l for l in sc["layers"] if l["id"] == "char_mate")
    scene_ops.add_action(sc, "char_mate", "stop_settle", 1.75, 2.7, {"weight": 0.55, "notice": [ct.CHOCKS[0], 0.70],
                                                                     "react": {"at": 0.4, "lean": -5.0, "expression": "alert",
                                                                               "head_up": 0.35}})
    # the extra: same rig, skin "crew", smaller, at the rail on the left, facing the rail line (left)
    crew = scene_ops.add_extra(sc, "sailor", "crew", position=[0.13, ct.DECK], scale=CREW_SCALE, facing=-1,
                               layer_id="extra_crew", name="Awak Dei Gratia (figuran) menahan tali")
    crew["start_pose"] = {"feet": {"L": [0.10, ct.DECK], "R": [0.16, ct.DECK]}}
    scene_ops.add_line(sc, LINE_ANCHOR, LINE_TAIL, layer_id="crew_line", before="char_mate", name="Tali perahu Dei Gratia, diikat di pagar")
    scene_ops.add_action(sc, "extra_crew", "hold_line", 0.0, 4.0, {"grip": [on_line(0.40), on_line(0.30)], "lean": 14.0,
                                                                  "tug": {"period": 1.3, "amp": 3.5}})
    # draw order: line, then the extra, both behind the lead
    ls = sc["layers"]
    for lid in ("crew_line", "extra_crew"):
        lay = next(l for l in ls if l["id"] == lid)
        ls.remove(lay)
        ls.insert(ls.index(mate), lay)
    sc["staging"].update({"focal_point": "k_davits", "visual_question": "Sekocinya ke mana?",
                          "secondary_motion": "figuran awak Dei Gratia menahan tali perahu di pagar kiri, menyentak pelan"})
    sc["dictionary_refs"] += ["FIGURAN_RIG_SAILOR_001", "FIGURAN_SKIN_CREW_002", "FIGURAN_ACTION_HOLD_LINE_004",
                              "FIGURAN_PROP_LINE_TAUT_010"]
    compile_scene(sc)
    p["scenes"] = [sc]
    models.retime(p)
    return p


def flannan():
    library.clear_cache()
    p = ct.lighthouse()
    p["id"] = "figuran-flannan-lentera"
    p["title"] = "Figuran: penjaga membawa lentera"
    sc = p["scenes"][0]
    aide = scene_ops.add_extra(sc, "sailor", "keeper_aide", position=[0.9, 0.672], scale=0.8, facing=-1, enter_time=2.4,
                               layer_id="extra_aide", name="Penjaga kedua (figuran) membawa lentera")
    aide["start_pose"] = {"feet": {"L": [0.93, 0.672], "R": [0.955, 0.672]}}
    scene_ops.attach_prop(sc, "extra_aide", "lantern")
    A = scene_ops.add_action
    A(sc, "extra_aide", "walk_steps", 2.45, 3.5, {"footfalls": [[0.885, 0.674], [0.84, 0.672]], "arm_swing": 10.0, "lift": 0.014,
                                                  "step_times": [1.0, 1.3]})
    A(sc, "extra_aide", "stop_settle", 3.5, 4.1, {"weight": 0.5})
    A(sc, "extra_aide", "carry_prop", 2.4, 5.5, {"arm": "R", "prop": "lantern", "hold": [-14.0, -42.0], "swing": 1.0})
    # behind the lead in draw order
    ls = sc["layers"]
    lay = next(l for l in ls if l["id"] == "extra_aide")
    ls.remove(lay)
    ls.insert(ls.index(next(l for l in ls if l["id"] == "char_keeper")), lay)
    sc["staging"]["secondary_motion"] += "; figuran penjaga kedua masuk di pintu membawa lentera yang berayun"
    sc["dictionary_refs"] += ["FIGURAN_RIG_SAILOR_001", "FIGURAN_SKIN_KEEPER_AIDE_003", "FIGURAN_ACTION_CARRY_PROP_005",
                              "FIGURAN_ACTION_WALK_STEPS_006", "FIGURAN_PROP_LANTERN_009"]
    compile_scene(sc)
    return p


def main():
    for pr in (mary_celeste(), flannan()):
        store.save(pr)
        for l in pr["scenes"][0]["layers"]:
            if l.get("cast") == "extra":
                print(pr["id"], l["id"], l["action_report"]["warnings"], l["action_report"]["markers"])


if __name__ == "__main__":
    main()
