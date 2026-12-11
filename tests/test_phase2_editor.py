import json
import threading
import unittest
import urllib.request

from mha import library, models, scene_ops
from mha.engine.evaluate import frame_plan
from mha.subtitles import auto_chunks, split_phrases
from tests.helpers import temp_projects_dir


class SceneOpsTest(unittest.TestCase):
    def setUp(self):
        self.p = models.new_project("Uji")
        for k in ("sea_day_ship", "cabin_lantern", "map_table_overhead"):
            scene_ops.add_scene(self.p, kit_id=k)

    def test_all_kits_apply_and_render_plan(self):
        for k in library.scene_kits():
            sc = models.new_scene(1, duration=5)
            scene_ops.apply_kit(sc, k)
            roles = {l["role"] for l in sc["layers"]}
            self.assertIn("background", roles, k)
            self.assertTrue(roles & {"atmosphere", "light"}, k)
            p = {"scenes": [sc]}
            self.assertTrue(frame_plan(p, 2.5, 108, 192)["scenes"][0]["images"], k)

    def test_apply_kit_keeps_user_layers_in_front_of_background(self):
        sc = self.p["scenes"][0]
        new = scene_ops.add_object(sc, "slate_log")
        scene_ops.apply_kit(sc, "storm_sea")
        ids = [l["id"] for l in sc["layers"]]
        self.assertIn(new[0]["id"], ids)
        i_obj = ids.index(new[0]["id"])
        i_sky = ids.index("k_sky")
        self.assertGreater(i_obj, i_sky)
        self.assertLess(i_obj, ids.index("k_vignette"))
        self.assertEqual(sc["background"]["kit"], "storm_sea")

    def test_object_parts(self):
        sc = self.p["scenes"][2]
        new = scene_ops.add_object(sc, "compass")
        self.assertEqual(len(new), 2)
        needle = new[1]
        self.assertTrue(any(m["preset"] == "compass_spin" for m in needle["motions"]))

    def test_duplicate_delete_move_retime(self):
        a, b, c = (s["id"] for s in self.p["scenes"])
        cp = models.duplicate_scene(self.p, a)
        self.assertEqual([s["id"] for s in self.p["scenes"]], [a, cp["id"], b, c])
        models.move_scene(self.p, c, 0)
        self.assertEqual(self.p["scenes"][0]["id"], c)
        self.assertEqual(self.p["scenes"][0]["start_time"], 0)
        models.delete_scene(self.p, cp["id"])
        self.assertEqual(len(self.p["scenes"]), 3)
        ends = [s["end_time"] for s in self.p["scenes"]]
        self.assertEqual(ends, sorted(ends))
        self.assertAlmostEqual(self.p["scenes"][-1]["end_time"], sum(s["duration"] for s in self.p["scenes"]))

    def test_transition_compiles_mask_and_renders(self):
        sc = self.p["scenes"][1]
        sc["transition_in"] = {"type": "fog_wipe", "duration": 0.8}
        from mha.compile import compile_scene
        compile_scene(sc)
        self.assertTrue(sc["transition_in"]["mask"])
        models.retime(self.p)
        fp = frame_plan(self.p, sc["start_time"] + 0.3, 108, 192)
        self.assertEqual(fp["transition"]["type"], "fog_wipe")
        self.assertEqual(len(fp["scenes"]), 2)
        sc["transition_in"] = {"type": "match_cut", "duration": 0.5}
        compile_scene(sc)
        self.assertIsNone(frame_plan(self.p, sc["start_time"] + 0.2, 108, 192)["transition"])


class SubtitleTest(unittest.TestCase):
    def test_phrases_short_and_cover_text(self):
        text = "Catatan terakhir di papan log ditulis sembilan hari sebelumnya, dekat Pulau Santa Maria di Azores."
        ph = split_phrases(text)
        self.assertEqual(" ".join(ph), text)
        self.assertTrue(all(len(p.split()) <= 9 for p in ph))

    def test_chunks_within_scene(self):
        ch = auto_chunks("Satu dua tiga empat. Lima enam tujuh delapan sembilan sepuluh.", 5.0)
        self.assertGreater(ch[0]["start"], 0)
        self.assertLessEqual(ch[-1]["end"], 5.0)
        for a, b in zip(ch, ch[1:]):
            self.assertLessEqual(a["end"], b["start"])


class OpsApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp_projects_dir()
        from mha.server import make_server
        cls.srv = make_server(0)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def post(self, path, body):
        r = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=json.dumps(body).encode(), method="POST",
                                   headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(r) as resp:
            return json.loads(resp.read())

    def test_ops_roundtrip(self):
        p = self.post("/api/projects", {"title": "Ops"})
        p = self.post("/api/ops/add_scene", {"project": p, "kit_id": "radio_room"})
        p = self.post("/api/ops/add_scene", {"project": p, "kit_id": "archive_room"})
        sid = p["scenes"][0]["id"]
        p = self.post("/api/ops/add_object", {"project": p, "scene_id": sid, "object_id": "radio_set"})
        p = self.post("/api/ops/apply_kit", {"project": p, "scene_id": sid, "kit_id": "basement_cellar"})
        p = self.post("/api/ops/duplicate_scene", {"project": p, "scene_id": sid})
        self.assertEqual(len(p["scenes"]), 3)
        p = self.post("/api/ops/move_scene", {"project": p, "scene_id": sid, "index": 2})
        self.assertEqual(p["scenes"][2]["id"], sid)
        p = self.post("/api/ops/delete_scene", {"project": p, "scene_id": sid})
        self.assertEqual(len(p["scenes"]), 2)
        pr = self.post("/api/prompt", {"project": p, "scene_id": p["scenes"][0]["id"]})
        self.assertIn("9:16", pr["image_prompt"])
        self.assertTrue(any(l.get("library_id") == "radio_set" for l in p["scenes"][0]["layers"]))


if __name__ == "__main__":
    unittest.main()
