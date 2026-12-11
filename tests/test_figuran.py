"""Figuran (extras): rig, skin, action and prop are separate dictionary entries combined only in scene JSON;
the two examples share one rig, stay behind the lead, and both engines agree on the attached prop."""
import json
import math
import os
import subprocess
import tempfile
import unittest

from mha import library, scene_ops, models, validator
from mha.engine.evaluate import eval_keyframes, eval_layer, eval_motions, frame_plan
from mha.engine.rig import eval_rig

from .helpers import ROOT, node_available

W, H = 1080, 1920
MC = "figuran-mary-celeste-tali"
FL = "figuran-flannan-lentera"
_HAVE = all(os.path.isfile(os.path.join(ROOT, "projects", x, "project.json")) for x in (MC, FL))


def load(pid):
    with open(os.path.join(ROOT, "projects", pid, "project.json"), encoding="utf-8") as f:
        return json.load(f)


def layer(p, lid):
    return next(l for l in p["scenes"][0]["layers"] if l["id"] == lid)


def pose(l, t):
    return eval_rig(l, eval_layer(l, t), t, W, H, eval_keyframes, eval_motions)


@unittest.skipUnless(_HAVE, "contoh figuran sudah dihapus (bangun ulang: tools/scenes/figuran_examples.py)")
class Figuran(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library.clear_cache()
        cls.p = {MC: load(MC), FL: load(FL)}

    def test_dictionary_keeps_rig_skin_action_prop_apart(self):
        d = library.dictionary()
        fig = [e for e in d.values() if e.get("group") == "figuran"]
        cats = {e["category"] for e in fig}
        self.assertEqual(cats, {"figuran_rig", "figuran_skin", "figuran_action", "figuran_prop"})
        chars = [e for e in d.values() if e["category"] == "character"]
        self.assertFalse({"crew", "keeper_aide"} & {e["engine_ref"]["skin"] for e in chars}, "figuran skins are not lead characters")
        for e in fig:
            if e["category"] == "figuran_skin":
                self.assertIn(e["engine_ref"]["key"], library.rigs()[e["engine_ref"]["rig"]]["skins"])
            if e["category"] == "figuran_action":
                self.assertIn(e["engine_ref"]["key"], library.character_actions())

    def test_one_rig_two_extras_set_only_by_scene_json(self):
        a, b = layer(self.p[MC], "extra_crew"), layer(self.p[FL], "extra_aide")
        self.assertEqual(a["rig_id"], b["rig_id"])
        self.assertEqual(a["rig"]["bones"], b["rig"]["bones"])
        self.assertEqual((a["cast"], b["cast"]), ("extra", "extra"))
        self.assertNotEqual(a["skin"], b["skin"])
        for l in (a, b):
            for k in ("position", "scale", "facing", "actions"):
                self.assertIn(k, l)
        self.assertEqual(b["enter_time"], 2.4)

    def test_extras_stay_behind_the_lead(self):
        for pid, p in self.p.items():
            sc = p["scenes"][0]
            ids = [l["id"] for l in sc["layers"]]
            ex = next(l for l in sc["layers"] if l.get("cast") == "extra")
            lead = next(l for l in sc["layers"] if l.get("type") == "rig" and l.get("cast") != "extra")
            self.assertLess(ids.index(ex["id"]), ids.index(lead["id"]), pid)  # drawn behind
            self.assertLessEqual(ex["scale"], 0.85 * lead["scale"] + 1e-9, pid)
            self.assertNotEqual(sc["staging"]["focal_point"], ex["id"], pid)
            r = validator.validate(p)
            self.assertEqual([i for i in r["issues"] if i["code"].startswith("EXT")], [], pid)
            self.assertEqual(ex["action_report"]["warnings"], [], pid)

    def test_validator_flags_an_extra_that_takes_over(self):
        p = json.loads(json.dumps(self.p[FL]))
        sc = p["scenes"][0]
        ex = layer(p, "extra_aide")
        ex["scale"] = 1.0
        sc["staging"]["focal_point"] = "extra_aide"
        ex["dialogue"] = "Halo"
        codes = {i["code"] for i in validator.validate(p)["issues"]}
        self.assertTrue({"EXT01", "EXT02", "EXT03"} <= codes, codes)

    def test_hold_line_hands_stay_on_the_rope_and_feet_planted(self):
        l = layer(self.p[MC], "extra_crew")
        line = layer(self.p[MC], "crew_line")
        ax, ay = line["position"][0] * W, line["position"][1] * H
        ang = math.radians(line["rotation"])
        feet0 = {k: pose(l, 0.5)["bones"]["foot_" + k] for k in "LR"}
        for t in (0.5, 1.0, 1.6, 2.4, 3.5):
            ps = pose(l, t)
            for lim in ("arm_L", "arm_R"):
                self.assertLess(ps["limbs"][lim]["reach_error"], 0.25, (t, lim))
                hx, hy = ps["limbs"][lim]["target"]
                dist = abs(-(hx - ax) * math.sin(ang) + (hy - ay) * math.cos(ang))  # distance from the rope line
                self.assertLess(dist, 2.0, (t, lim))
            for k in "LR":
                f = ps["bones"]["foot_" + k]
                self.assertAlmostEqual(f["x"], feet0[k]["x"], delta=0.5)
                self.assertAlmostEqual(f["y"], feet0[k]["y"], delta=0.5)
        # leans back (away from the line it faces) and tugs
        heads = [pose(l, t)["bones"]["head"]["x"] for t in (0.0, 0.8)]
        self.assertGreater(heads[1], heads[0] + 5)  # faces left: back = to the right

    def test_carried_lantern_swings_and_the_arm_does_not(self):
        l = layer(self.p[FL], "extra_aide")
        sw = [k for k in l["keyframes"] if k["property"] == "rot.lantern"]
        self.assertTrue(sw)
        vals = [eval_keyframes(l["keyframes"], "rot.lantern", 0.0, t) for t in [2.4 + i * 0.05 for i in range(60)]]
        self.assertGreater(max(vals) - min(vals), 4.0)  # it swings with the steps
        arm = [eval_keyframes(l["keyframes"], "rot.upper_arm_R", 0.0, t) for t in (2.8, 3.0, 3.2, 3.4)]
        self.assertLess(max(arm) - min(arm), 0.01)  # carrying pose, no walk swing on that arm

    def test_enter_time_hides_the_extra_until_it_enters(self):
        l = layer(self.p[FL], "extra_aide")
        self.assertEqual(eval_layer(l, 2.3)["opacity"], 0.0)
        self.assertAlmostEqual(eval_layer(l, 2.7)["opacity"], 1.0)
        plan = frame_plan(self.p[FL], 2.0, W, H)
        self.assertFalse(any(o["id"].startswith("extra_aide.") for o in plan["scenes"][0]["images"]))

    def test_lantern_is_drawn_at_the_hand_and_hangs(self):
        l = layer(self.p[FL], "extra_aide")
        plan = frame_plan(self.p[FL], 4.5, W, H)
        op = next(o for o in plan["scenes"][0]["images"] if o["id"] == "extra_aide.lantern")
        hand = pose(l, 4.5)["bones"]["hand_R"]
        self.assertAlmostEqual(op["x"], hand["end"][0], delta=0.5)
        self.assertAlmostEqual(op["y"], hand["end"][1], delta=0.5)
        self.assertLess(abs(op["rot"]), 25.0)  # hangs (world orient) whatever the hand angle

    def test_editor_ops_combine_any_skin_with_any_action(self):
        sc = models.new_scene(1, duration=3.0)
        scene_ops.apply_kit(sc, "ship_deck_empty")
        ex = scene_ops.add_extra(sc, "sailor", "keeper_aide", position=[0.5, 0.8], scale=0.9, facing=-1, enter_time=0.5)
        scene_ops.attach_prop(sc, ex["id"], "lantern")
        scene_ops.add_action(sc, ex["id"], "walk_steps", 0.5, 1.6, {"footfalls": [[0.46, 0.8], [0.42, 0.8]]})
        scene_ops.add_action(sc, ex["id"], "carry_prop", 0.5, 3.0, {"prop": "lantern"})
        self.assertEqual(ex["action_report"]["warnings"], [])
        self.assertTrue(any(k["property"] == "rot.lantern" for k in ex["keyframes"]))

    def test_rendering_finds_every_asset(self):
        from mha.engine import raster
        A = raster.Assets()
        for p in self.p.values():
            for t in (0.5, 2.6, 3.8):
                raster.draw_frame(frame_plan(p, t, 270, 480), 270, 480, A)
        self.assertEqual(A.missing, set())

    @unittest.skipUnless(node_available(), "node not installed")
    def test_parity_with_browser_engine(self):
        times = [0.3, 1.0, 2.45, 2.9, 3.4, 4.2, 5.2]
        for pid, p in self.p.items():
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
                json.dump(p, fh)
                path = fh.name
            try:
                out = subprocess.run(["node", os.path.join(ROOT, "tests", "node_plan.js"), path, ",".join(map(str, times)), "540", "960"],
                                     capture_output=True, text=True, check=True).stdout
            finally:
                os.unlink(path)
            for T, jp in zip(times, json.loads(out)["plans"]):
                a, b = frame_plan(p, T, 540, 960)["scenes"][0]["images"], jp["scenes"][0]["images"]
                self.assertEqual([o["id"] for o in a], [o["id"] for o in b], (pid, T))
                for oa, ob in zip(a, b):
                    for k in ("x", "y", "w", "rot", "opacity"):
                        self.assertAlmostEqual(oa[k], ob[k], places=6, msg=(pid, T, oa["id"], k))
                    self.assertEqual(oa["asset"], ob["asset"])


if __name__ == "__main__":
    unittest.main()
