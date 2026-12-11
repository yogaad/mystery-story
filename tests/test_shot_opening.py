"""Mary Celeste opening shot (mas's painting split into layers): scene JSON drives both engines identically,
the horizon rolls, the sail follows late, the hull and door hold still."""
import json
import os
import unittest

from mha.engine.evaluate import eval_layer, frame_plan
from tests.helpers import ROOT, node_available
from tests.test_phase1_parity import compare, js_plans

PROJ = os.path.join(ROOT, "projects", "mary-celeste-shot-pembuka", "project.json")


@unittest.skipUnless(os.path.isfile(PROJ), "shot pembuka belum dibangun (tools/art/mary_celeste_doorway.py)")
class OpeningShotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(PROJ, encoding="utf-8") as f:
            cls.p = json.load(f)
        cls.L = {l["id"]: l for l in cls.p["scenes"][0]["layers"]}

    def test_assets_exist(self):
        for l in self.L.values():
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "assets", l["asset"])), l["asset"])

    def test_roll_and_late_sail(self):
        sky, sail = self.L["sky_sea"], self.L["sail"]
        rots = [eval_layer(sky, t / 10)["rotation"] for t in range(50)]
        self.assertGreater(max(rots) - min(rots), 0.4)
        # the sail reaches the horizon's rotation phase 0.4 s later
        for t in (1.0, 2.0, 3.0):
            a = eval_layer(sky, t)["rotation"] / 0.55
            b = eval_layer(sail, t + 0.4)["rotation"] / 0.32
            self.assertAlmostEqual(a, b, places=3)

    def test_hull_and_door_hold(self):
        for lid in ("ship", "door"):
            s0, s1 = eval_layer(self.L[lid], 0.0), eval_layer(self.L[lid], 3.3)
            self.assertEqual((s0["x"], s0["y"], s0["rotation"]), (s1["x"], s1["y"], s1["rotation"]))
        self.assertEqual(self.p["scenes"][0]["camera"]["preset"], "locked_off")
        self.assertFalse(self.p["scenes"][0]["camera"]["keyframes"])

    def test_light_sweeps_far_to_near(self):
        peaks = []
        for n in ("sheen_far", "sheen_mid", "sheen_near"):
            vals = [(eval_layer(self.L[n], t / 20)["opacity"], t / 20) for t in range(100)]
            peaks.append(max(vals)[1])
        self.assertEqual(peaks, sorted(peaks))

    @unittest.skipUnless(node_available(), "node tidak ada")
    def test_parity_with_browser(self):
        times = [0.0, 0.7, 1.9, 3.3, 4.95]
        js = js_plans(self.p, times, 1080, 1920)
        for t, j in zip(times, js["plans"]):
            compare(frame_plan(self.p, t, 1080, 1920), j, "T=%s" % t)
