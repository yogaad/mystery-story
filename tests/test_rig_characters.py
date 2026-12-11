"""Character rig scenes: the sailor (ship) and the keeper (lighthouse) play through the same engine.

Acceptance (mas, 2026-11-30): feet stay planted without sliding, the weight moves over the
stance foot when stepping, the action order is stored in the scene JSON, both scenes reuse the
walk / stop / turn dictionary IDs, and the engine has no story-specific code.
"""
import copy
import json
import math
import os
import re
import subprocess
import tempfile
import unittest

from mha import library, scene_ops, validator
from mha.compile import compile_scene
from mha.engine.evaluate import eval_keyframes, eval_layer, eval_motions, frame_plan
from mha.engine.rig import eval_rig

from .helpers import ROOT, node_available

W, H = 1080, 1920
SHIP = "mary-celeste-pelaut-sekoci"
LIGHT = "flannan-penjaga-jas-hujan"
_HAVE = all(os.path.isfile(os.path.join(ROOT, "projects", x, "project.json")) for x in (SHIP, LIGHT))
EFFECTOR = {"leg_L": "shin_L", "leg_R": "shin_R", "arm_L": "forearm_L", "arm_R": "forearm_R"}


def load(pid):
    with open(os.path.join(ROOT, "projects", pid, "project.json"), encoding="utf-8") as f:
        return json.load(f)


def rig_layers(p):
    return [l for l in p["scenes"][0]["layers"] if l.get("type") == "rig"]


def layer(p, lid):
    return next(l for l in p["scenes"][0]["layers"] if l["id"] == lid)


def pose(l, t):
    return eval_rig(l, eval_layer(l, t), t, W, H, eval_keyframes, eval_motions)


@unittest.skipUnless(_HAVE, "contoh project rig sudah dihapus (bangun ulang: tools/scenes/character_tests.py)")
class RigScenes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library.clear_cache()
        cls.p = {SHIP: load(SHIP), LIGHT: load(LIGHT)}

    # ---------------------------------------------------------------- dictionary + order
    def test_dictionary_ids_exist(self):
        d = library.dictionary()
        for p in self.p.values():
            sc = p["scenes"][0]
            for ref in sc["dictionary_refs"]:
                self.assertIn(ref, d, ref)
            for l in rig_layers(p):
                for a in l["actions"]:
                    self.assertIn(a["dict_id"], d)
                    self.assertEqual(d[a["dict_id"]]["engine_ref"], {**d[a["dict_id"]]["engine_ref"], "type": "rig_action", "key": a["action"]})

    def test_same_action_ids_in_both_scenes(self):
        ids = {pid: {a["dict_id"] for l in rig_layers(p) for a in l["actions"]} for pid, p in self.p.items()}
        common = {"MOTION_WALK_STEPS_061", "MOTION_STOP_SETTLE_062", "MOTION_HEAD_TURN_063"}
        self.assertTrue(common <= ids[SHIP] and common <= ids[LIGHT])
        self.assertIn("MOTION_CLIMB_ABOARD_060", ids[SHIP])
        self.assertNotIn("MOTION_CLIMB_ABOARD_060", ids[LIGHT])
        # different character, background and props
        self.assertNotEqual(layer(self.p[SHIP], "char_mate")["skin"], layer(self.p[LIGHT], "char_keeper")["skin"])
        self.assertNotEqual(self.p[SHIP]["scenes"][0]["background"]["dict_id"], self.p[LIGHT]["scenes"][0]["background"]["dict_id"])

    def test_sailor_action_order_in_scene_json(self):
        acts = layer(self.p[SHIP], "char_mate")["actions"]
        self.assertEqual([a["action"] for a in acts], ["climb_aboard", "walk_steps", "stop_settle", "head_turn"])
        self.assertTrue(all(a["end"] <= b["start"] + 1e-9 for a, b in zip(acts, acts[1:])))
        rep = layer(self.p[SHIP], "char_mate")["action_report"]
        walk = next(a for a in acts if a["action"] == "walk_steps")
        steps = [f for f in rep["footfalls"] if walk["start"] <= f["t"] <= walk["end"]]
        self.assertEqual(len(steps), 2, "dua langkah setelah naik")
        self.assertEqual(rep["warnings"], [])

    # ---------------------------------------------------------------- feet do not slide
    def test_planted_feet_and_hands_do_not_move(self):
        for pid, p in self.p.items():
            dur = p["scenes"][0]["duration"]
            for l in rig_layers(p):
                for limb, track in l["contacts"].items():
                    for pl in track["plants"]:
                        t0, t1 = pl["t0"], min(pl["t1"], dur)
                        if t1 - t0 < 0.02:
                            continue
                        tgt = (pl["pos"][0] * W, pl["pos"][1] * H)
                        first = None
                        for k in range(31):
                            t = t0 + (t1 - t0) * k / 30
                            po = pose(l, t)
                            e = po["bones"][EFFECTOR[limb]]["end"]
                            self.assertLess(math.hypot(e[0] - tgt[0], e[1] - tgt[1]), 0.5, (pid, l["id"], limb, t))
                            if limb.startswith("leg"):
                                foot = po["bones"]["foot_" + limb[-1]]
                                if first is None:
                                    first = foot["angle"]
                                da = (foot["angle"] - first + 180.0) % 360.0 - 180.0
                                self.assertAlmostEqual(da, 0.0, places=6)

    def test_foot_draw_ops_hold_still_while_planted(self):
        p = self.p[LIGHT]
        l = layer(p, "char_keeper")
        pl = max(l["contacts"]["leg_R"]["plants"], key=lambda q: min(q["t1"], 5.5) - q["t0"])
        ops = []
        for k in range(10):
            t = pl["t0"] + (min(pl["t1"], 5.5) - pl["t0"]) * k / 9
            fp = frame_plan(p, t, W, H)
            ops.append(next(o for o in fp["scenes"][0]["images"] if o["id"] == "char_keeper.foot_R"))
        for o in ops[1:]:
            self.assertAlmostEqual(o["x"], ops[0]["x"], places=4)
            self.assertAlmostEqual(o["y"], ops[0]["y"], places=4)
            self.assertAlmostEqual(o["rot"], ops[0]["rot"], places=6)

    # ---------------------------------------------------------------- weight shift
    def test_weight_moves_over_the_stance_foot(self):
        for pid, lid in ((SHIP, "char_mate"), (LIGHT, "char_keeper")):
            l = layer(self.p[pid], lid)
            f = -1 if l.get("facing", 1) < 0 else 1
            walk = next(a for a in l["actions"] if a["action"] == "walk_steps")
            plants = {s: l["contacts"]["leg_" + s]["plants"] for s in "LR"}
            swings = []
            for s, other in (("L", "R"), ("R", "L")):
                for a, b in zip(plants[s], plants[s][1:]):
                    if walk["start"] - 1e-6 <= a["t1"] and b["t0"] <= walk["end"] + 1e-6:
                        stance = next(q for q in plants[other] if q["t0"] <= a["t1"] and q["t1"] >= b["t0"])
                        swings.append((a["t1"], b["t0"], stance["pos"][0]))
            self.assertGreaterEqual(len(swings), 2, pid)
            ys = []
            for lift, land, sx in swings:
                x0 = pose(l, lift)["bones"]["pelvis"]["x"] / W
                xm = pose(l, (lift + land) / 2)["bones"]["pelvis"]["x"] / W
                x1 = pose(l, land)["bones"]["pelvis"]["x"] / W
                self.assertLess((x0 - sx) * f, 0, (pid, "pinggul di belakang kaki tumpu saat kaki diangkat"))
                self.assertLess(abs(xm - sx), 0.03, (pid, "pinggul di atas kaki tumpu di tengah ayunan"))
                self.assertGreater((x1 - sx) * f, 0, (pid, "pinggul sudah melewati kaki tumpu saat mendarat"))
                ys += [pose(l, t)["bones"]["pelvis"]["y"] for t in (lift, (lift + land) / 2, land)]
            self.assertGreater(max(ys) - min(ys), 4.0, (pid, "pinggul naik-turun"))

    # ---------------------------------------------------------------- what is found reads without subtitles
    def test_found_object_and_look(self):
        p = self.p[SHIP]
        sc = p["scenes"][0]
        self.assertEqual(sc["subtitles"]["chunks"], [])
        mate = layer(p, "char_mate")
        rep = mate["action_report"]["markers"]
        cradle = layer(p, "k_davits")
        self.assertEqual(cradle["asset"], "scenes/objects/lifeboat_cradle_empty.png")
        self.assertLess(abs(rep["notice"][0] - cradle["position"][0]), 0.06)
        self.assertLess(abs(rep["gesture"]["toward"][0] - cradle["position"][0]), 0.06)
        self.assertTrue(rep["gaze"]["behind"])
        comp = layer(p, "char_companion")
        self.assertLess(abs(rep["gaze"]["target"][0] - comp["actions"][0]["params"]["rail"][0]), 0.05)
        end = pose(mate, 4.9)
        self.assertGreater(end["channels"]["head_turn"], 0.75, "menoleh ke belakang (ke rekan)")
        self.assertLess(pose(mate, 3.0)["channels"]["head_turn"], 0.25)
        # the discovery boat and the empty cradle are different things in different places
        boat = layer(p, "discovery_boat")
        self.assertNotEqual(boat["asset"], cradle["asset"])
        cap_y = mate["actions"][0]["params"]["rail"][1]
        self.assertLess(boat["position"][1], cap_y, "perahu tim penemu di laut, di balik pagar")
        self.assertGreater(cradle["position"][1], 0.6, "dudukan sekoci di dek")
        self.assertEqual(library.object_library()["lifeboat_cradle_empty"]["missing_object"], "lifeboat")

    def test_rail_occluder_hides_climber_until_clear(self):
        p = self.p[SHIP]
        t = layer(p, "char_mate")["action_report"]["markers"]["clear_of_rail"]
        occ = layer(p, "rail_front")
        self.assertAlmostEqual(eval_layer(occ, t - 0.05)["opacity"], 1.0)
        self.assertAlmostEqual(eval_layer(occ, t + 0.1)["opacity"], 0.0)
        # once the occluder is gone no part of the sailor is below the rail cap and behind the bulwark
        po = pose(layer(p, "char_mate"), t + 0.05)
        cap = layer(p, "char_mate")["actions"][0]["params"]["rail"][1] * H
        for side in "LR":
            self.assertLess(po["bones"]["foot_" + side]["y"], cap + 1)

    def test_keeper_turns_back_to_the_door(self):
        p = self.p[LIGHT]
        k = layer(p, "char_keeper")
        self.assertEqual(k["facing"], -1)
        self.assertGreater(pose(k, 5.4)["channels"]["head_turn"], 0.75)
        self.assertEqual(len([f for f in k["action_report"]["footfalls"]]), 4)
        falls = k["actions"][0]["params"]["footfalls"]
        got = [f["pos"] for f in k["action_report"]["footfalls"]]
        for a, b in zip(falls, got):
            self.assertAlmostEqual(a[0], b[0], places=4)
            self.assertAlmostEqual(a[1], b[1], places=4)

    # ---------------------------------------------------------------- editable through scene JSON / editor ops
    def test_editing_params_recompiles(self):
        p = copy.deepcopy(self.p[LIGHT])
        sc = p["scenes"][0]
        k = layer(p, "char_keeper")
        k["actions"][0]["params"]["footfalls"] = [[0.74, 0.7], [0.62, 0.7], [0.52, 0.7]]
        k["actions"][0]["end"] = 2.2
        k["actions"][1].update(start=2.2, end=2.8)
        k["actions"][2]["params"]["target"] = "camera"
        compile_scene(sc)
        self.assertEqual([f["pos"][0] for f in k["action_report"]["footfalls"]], [0.74, 0.62, 0.52])
        self.assertAlmostEqual(pose(k, 5.0)["channels"]["head_turn"], 0.5, places=3)
        self.assertEqual(k["action_report"]["warnings"], [])

    def test_editor_ops_build_a_new_character_scene(self):
        from mha import models
        sc = models.new_scene(1, duration=4.0)
        scene_ops.apply_entry(sc, "BACKGROUND_LIGHTHOUSE_STAIRS_016")
        scene_ops.apply_entry(sc, "CHARACTER_SAILOR_COMPANION_002")
        rig = next(l for l in sc["layers"] if l.get("type") == "rig")
        scene_ops.apply_entry(sc, "MOTION_WALK_STEPS_061", rig["id"])
        scene_ops.apply_entry(sc, "MOTION_STOP_SETTLE_062", rig["id"])
        scene_ops.apply_entry(sc, "MOTION_HEAD_TURN_063", rig["id"])
        self.assertEqual([a["dict_id"] for a in rig["actions"]], ["MOTION_WALK_STEPS_061", "MOTION_STOP_SETTLE_062", "MOTION_HEAD_TURN_063"])
        self.assertTrue(frame_plan({"scenes": [sc]}, 1.0, 270, 480)["scenes"][0]["images"])

    # ---------------------------------------------------------------- one engine, no story code
    def test_engine_has_no_story_specific_code(self):
        files = ["mha/engine/rig.py", "mha/engine/evaluate.py", "mha/engine/raster.py", "web/engine.js", "mha/rig_actions.py", "mha/compile.py"]
        pat = re.compile(r"celeste|flannan|dei gratia|sekoci|mercusuar|lighthouse|oilskin|lifeboat|keeper|davits|char_mate|char_keeper", re.I)
        for f in files:
            with open(os.path.join(ROOT, f), encoding="utf-8") as fh:
                self.assertIsNone(pat.search(fh.read()), f)

    def test_both_validate_and_render(self):
        from mha.engine import raster
        A = raster.Assets()
        for pid, p in self.p.items():
            r = validator.validate(p)
            self.assertEqual([i for i in r["issues"] if i["severity"] != "info"], [], pid)
            for t in (0.5, 2.5, 4.5):
                img = raster.draw_frame(frame_plan(p, t, 270, 480), 270, 480, A)
                self.assertEqual(img.size, (270, 480))
        self.assertEqual(A.missing, set())

    @unittest.skipUnless(node_available(), "node not installed")
    def test_parity_with_browser_engine(self):
        times = [0.2, 0.7, 1.2, 2.0, 2.6, 3.3, 3.5, 4.1, 4.4, 4.9]
        for pid, p in self.p.items():
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
                json.dump(p, fh)
                path = fh.name
            try:
                out = subprocess.run(["node", os.path.join(ROOT, "tests", "node_plan.js"), path, ",".join(map(str, times)), "540", "960"],
                                     capture_output=True, text=True, check=True).stdout
            finally:
                os.unlink(path)
            js = json.loads(out)["plans"]
            for T, jp in zip(times, js):
                pp = frame_plan(p, T, 540, 960)
                a, b = pp["scenes"][0]["images"], jp["scenes"][0]["images"]
                self.assertEqual([o["id"] for o in a], [o["id"] for o in b], (pid, T))
                for oa, ob in zip(a, b):
                    for k in ("x", "y", "w", "rot", "opacity"):
                        self.assertAlmostEqual(oa[k], ob[k], places=6, msg=(pid, T, oa["id"], k))
                    self.assertEqual(oa["asset"], ob["asset"])
                    self.assertEqual(bool(oa.get("flip")), bool(ob.get("flip")), (pid, T, oa["id"]))


@unittest.skipUnless(_HAVE, "contoh project rig sudah dihapus (bangun ulang: tools/scenes/character_tests.py)")
class ShipShotReads(unittest.TestCase):
    """Revision (mas, 2026-11-30): cartoon close shot. Both empty chocks and the sailor's face stay whole
    in frame, the steps slow down, a readable pause when he realises, then head and shoulders turn back."""

    @classmethod
    def setUpClass(cls):
        library.clear_cache()
        cls.p = load(SHIP)

    def _bbox(self, op):
        from PIL import Image
        im = Image.open(os.path.join(ROOT, "assets", op["asset"]))
        k = op["w"] / im.width
        x0, y0, x1, y1 = im.getbbox()  # opaque content, not the transparent margin
        left, top = op["x"] - op["anchor"][0] * op["w"], op["y"] - op["anchor"][1] * im.height * k
        return left + x0 * k, top + y0 * k, left + x1 * k, top + y1 * k

    def test_both_chocks_and_the_face_stay_in_frame(self):
        for T in (0.0, 1.5, 2.5, 3.4, 4.0, 4.99):
            ops = {o["id"]: o for o in frame_plan(self.p, T, W, H)["scenes"][0]["images"]}
            x0, y0, x1, y1 = self._bbox(ops["k_davits"])
            self.assertTrue(x0 > 8 and x1 < W - 8 and y0 > 8 and y1 < H - 8, ("penyangga terpotong", T, (x0, y0, x1, y1)))
            if T >= 1.5:
                head = [o for i, o in ops.items() if i.startswith("char_mate.head")]
                self.assertEqual(len(head), 1, T)
                hx = head[0]["x"]
                self.assertTrue(60 < hx < W - 60 and 60 < head[0]["y"] < H - 60, ("wajah terpotong", T))
        # the chocks are not covered by the sailor's body at the moment he realises
        mate = layer(self.p, "char_mate")
        pel = pose(mate, 3.4)["bones"]["pelvis"]
        self.assertLess(pel["x"] + 0.08 * W, self._bbox(ops["k_davits"])[0] + 0.1 * W)

    def test_character_is_large_on_a_phone(self):
        mate = layer(self.p, "char_mate")
        po = pose(mate, 3.5)
        top = po["bones"]["head"]["end"][1]
        sole = max(po["bones"]["foot_L"]["y"], po["bones"]["foot_R"]["y"])
        self.assertGreater((sole - top) / H, 0.33, "tinggi pelaut minimal sepertiga layar")

    def test_boat_is_outside_and_lower_in_focus(self):
        boat, chocks = layer(self.p, "discovery_boat"), layer(self.p, "k_davits")
        cap = layer(self.p, "char_mate")["actions"][0]["params"]["rail"][1]
        self.assertLess(boat["position"][1], cap)  # beyond the rail, on the sea
        self.assertLess(boat["width"], chocks["width"])
        self.assertLess(boat["depth"], chocks["depth"])
        self.assertEqual(self.p["scenes"][0]["staging"]["focal_point"], "k_davits")

    def test_steps_slow_down_then_a_still_pause(self):
        mate = layer(self.p, "char_mate")
        rep = mate["action_report"]
        walk = next(a for a in mate["actions"] if a["action"] == "walk_steps")
        falls = [f for f in rep["footfalls"] if walk["start"] <= f["t"] <= walk["end"] + 1e-6]
        self.assertEqual(len(falls), 2)
        self.assertGreater(falls[1]["t"] - falls[0]["t"], falls[0]["t"] - walk["start"], "langkah kedua lebih lambat")
        turn = next(a for a in mate["actions"] if a["action"] == "head_turn")
        react = rep["markers"]["react"]
        self.assertGreater(turn["start"] - react, 0.45, "jeda menyadari cukup panjang untuk dibaca")
        self.assertLess(pose(mate, react - 0.05)["channels"]["alert"], 0.5)
        a = pose(mate, react + 0.3)
        b = pose(mate, turn["start"])
        self.assertGreater(b["channels"]["alert"], 0.99)
        for bone in ("pelvis", "foot_L", "foot_R"):
            self.assertLess(math.hypot(a["bones"][bone]["x"] - b["bones"][bone]["x"], a["bones"][bone]["y"] - b["bones"][bone]["y"]), 3.0,
                            ("tubuh diam saat jeda", bone))

    def test_gaze_and_shoulders_point_at_what_he_sees(self):
        mate = layer(self.p, "char_mate")
        rep = mate["action_report"]["markers"]
        chocks = layer(self.p, "k_davits")
        self.assertLess(abs(rep["notice"][0] - chocks["position"][0]), 0.03)
        at_notice = pose(mate, rep["react"])
        self.assertLess(at_notice["channels"]["head_turn"], 0.25)       # profile toward the chocks (facing right)
        self.assertGreater(at_notice["bones"]["neck"]["angle"] - 0.0, -90)
        end = pose(mate, 4.9)
        self.assertGreater(end["channels"]["head_turn"], 0.75)         # head back to the companion
        self.assertGreater(end["channels"]["torso_turn"], 0.99)        # shoulders follow
        hand = end["bones"]["hand_R"]["end"]
        self.assertGreater(hand[0], end["bones"]["pelvis"]["x"] + 0.06 * W, "tangan menunjuk ke arah penyangga")


if __name__ == "__main__":
    unittest.main()
