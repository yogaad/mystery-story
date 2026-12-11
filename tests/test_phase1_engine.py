import math
import unittest

from mha import compile as mcompile
from mha import library, models
from mha.demo import demo_project
from mha.engine import easing
from mha.engine.evaluate import eval_camera, eval_keyframes, eval_layer, frame_plan


class EasingTest(unittest.TestCase):
    def test_endpoints(self):
        for name in easing.EASINGS:
            self.assertAlmostEqual(easing.ease(name, 0), 0, places=6, msg=name)
            self.assertAlmostEqual(easing.ease(name, 1), 1, places=6, msg=name)

    def test_spring_overshoots_damped_does_not(self):
        self.assertGreater(max(easing.gentleSpring(i / 100) for i in range(101)), 1.02)
        self.assertLessEqual(max(easing.smoothDamped(i / 100) for i in range(101)), 1.0 + 1e-9)


class KeyframeTest(unittest.TestCase):
    KF = [{"property": "position", "from": [0.45, 0.60], "to": [0.48, 0.58], "start": 0, "end": 5, "easing": "easeInOutSine"}]

    def test_user_keyframe_model(self):
        self.assertEqual(eval_keyframes(self.KF, "position", [0.5, 0.5], 0), [0.45, 0.60])
        mid = eval_keyframes(self.KF, "position", [0.5, 0.5], 2.5)
        self.assertAlmostEqual(mid[0], 0.465, places=6)
        self.assertEqual(eval_keyframes(self.KF, "position", [0.5, 0.5], 9), [0.48, 0.58])
        self.assertEqual(eval_keyframes(self.KF, "scale", 1.0, 2), 1.0)

    def test_sequence_holds_between(self):
        kf = [{"property": "opacity", "from": 0, "to": 1, "start": 1, "end": 2},
              {"property": "opacity", "from": 1, "to": 0.2, "start": 4, "end": 5}]
        self.assertEqual(eval_keyframes(kf, "opacity", 1, 0.5), 0)
        self.assertEqual(eval_keyframes(kf, "opacity", 1, 3), 1)
        self.assertEqual(eval_keyframes(kf, "opacity", 1, 6), 0.2)


class MotionTest(unittest.TestCase):
    def test_secondary_motion_lags_primary(self):
        p = demo_project()
        layers = {l["id"]: l for l in p["scenes"][0]["layers"]}
        hull, rig = layers["ship_hull"], layers["ship_rigging"]
        # rigging carries the same roll plus a delayed cloth sway -> rotations differ over time
        diffs = [abs(eval_layer(hull, t)["rotation"] - eval_layer(rig, t)["rotation"]) for t in (1, 2, 3, 4, 5)]
        self.assertGreater(max(diffs), 0.05)

    def test_layers_move_at_different_speeds(self):
        p = demo_project()
        layers = {l["id"]: l for l in p["scenes"][0]["layers"]}
        back = eval_layer(layers["fog_back"], 5)["offset_x"] - eval_layer(layers["fog_back"], 0)["offset_x"]
        front = eval_layer(layers["fog_front"], 5)["offset_x"] - eval_layer(layers["fog_front"], 0)["offset_x"]
        self.assertGreater(front, back * 2)

    def test_flicker_stays_in_range(self):
        p = demo_project()
        glow = next(l for l in p["scenes"][0]["layers"] if l["id"] == "moon_glow")
        vals = [eval_layer(glow, t / 10)["opacity"] for t in range(90)]
        self.assertTrue(all(0 <= v <= 1 for v in vals))
        self.assertGreater(max(vals) - min(vals), 0.02)


class CameraTest(unittest.TestCase):
    def test_push_moves_toward_focal_point_and_is_not_linear(self):
        p = demo_project()
        sc = p["scenes"][0]
        cam = sc["camera"]
        z = [eval_camera(cam, t)["zoom"] for t in (0, 1, 4.5, 8.9)]
        self.assertLess(z[0], z[-1])
        kz = next(k for k in cam["keyframes"] if k["property"] == "zoom")
        self.assertNotEqual(kz["easing"], "linear")

    def test_all_camera_presets_compile(self):
        for name in library.camera_presets():
            sc = models.new_scene(1, duration=6)
            sc["camera"] = {"preset": name}
            mcompile.compile_scene(sc)
            st = eval_camera(sc["camera"], 3)
            self.assertTrue(all(math.isfinite(v) for v in st.values()), name)

    def test_all_animation_presets_compile(self):
        for name in library.animation_presets():
            layer = models.new_layer("x", "subject", "placeholder/moon.png", presets=[{"name": name}])
            mcompile.compile_layer(layer, 6.0)
            st = eval_layer(layer, 2.0)
            self.assertTrue(all(math.isfinite(v) for v in st.values()), name)

    def test_recompile_is_idempotent(self):
        p = demo_project()
        sc = p["scenes"][0]
        n1 = sum(len(l["motions"]) for l in sc["layers"])
        mcompile.compile_scene(sc)
        mcompile.compile_scene(sc)
        self.assertEqual(n1, sum(len(l["motions"]) for l in sc["layers"]))


class DemoSceneTest(unittest.TestCase):
    def test_demo_has_required_layers(self):
        sc = demo_project()["scenes"][0]
        roles = {l["role"] for l in sc["layers"]}
        for r in ("background", "midground", "subject", "foreground", "atmosphere", "light", "overlay"):
            self.assertIn(r, roles)
        ids = {l["id"] for l in sc["layers"]}
        for need in ("sky", "sea_far", "ship_hull", "fog_back", "fog_front", "rail", "moon_glow"):
            self.assertIn(need, ids)
        self.assertTrue(sc["subtitles"]["chunks"])
        self.assertEqual(sc["camera"]["preset"], "cinematic_push")

    def test_frame_plan_order_matches_json(self):
        p = demo_project()
        fp = frame_plan(p, 3.0, 1080, 1920)
        ids = [o["id"] for o in fp["scenes"][0]["images"]]
        json_ids = [l["id"] for l in p["scenes"][0]["layers"] if l.get("type", "image") == "image"]
        self.assertEqual(ids, [i for i in json_ids if i in ids])


if __name__ == "__main__":
    unittest.main()
