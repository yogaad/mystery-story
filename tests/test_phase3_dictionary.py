import os
import unittest

from mha import library, models, scene_ops
from mha.engine.evaluate import frame_plan

REQUIRED = ["id", "category", "name", "dramatic_function", "suitable_for", "evidence_compatibility", "visual_description",
            "object_behavior", "camera_behavior", "motion_behavior", "transition_in", "transition_out", "lighting",
            "color_palette", "atmosphere", "sound_design", "music_design", "recommended_duration", "intensity",
            "image_prompt", "animation_prompt", "avoid_when", "example_scene_usage"]


class DictionaryTest(unittest.TestCase):
    def setUp(self):
        library.clear_cache()
        self.d = library.dictionary()

    def test_minimum_counts(self):
        by = {}
        for e in self.d.values():
            by[e["category"]] = by.get(e["category"], 0) + 1
        self.assertGreaterEqual(by["background"], 30)
        self.assertGreaterEqual(by["camera"], 30)
        self.assertGreaterEqual(by["motion"], 50)
        self.assertGreaterEqual(by["transition"], 30)
        self.assertGreaterEqual(by["atmosphere"], 30)
        self.assertGreaterEqual(by["sound"], 30)
        self.assertEqual(len(library.story_templates()), 15)

    def test_entry_schema(self):
        for e in self.d.values():
            for f in REQUIRED:
                self.assertIn(f, e, e["id"])
            self.assertTrue(e["name"] and e["dramatic_function"], e["id"])
            self.assertTrue(set(e["evidence_compatibility"]) <= set(models.VALIDITY), e["id"])
            self.assertIn("engine_ref", e)

    def test_every_entry_applies(self):
        for eid, e in self.d.items():
            sc = models.new_scene(1, duration=5)
            scene_ops.apply_kit(sc, "open_sea_empty")
            sc["staging"]["focal_point"] = "k_sea"
            scene_ops.apply_entry(sc, eid)
            self.assertIn(eid, sc["dictionary_refs"])
            fp = frame_plan({"scenes": [sc]}, 2.0, 54, 96)
            self.assertTrue(fp["scenes"], eid)


class LibraryTest(unittest.TestCase):
    def test_assets_exist(self):
        root = library.ASSETS
        refs = set()
        for kit in library.scene_kits().values():
            refs |= {l["asset"] for l in kit["layers"] if l.get("asset")}
        for a in library.atmosphere_presets().values():
            refs |= {l["asset"] for l in a["layers"]}
        for o in library.object_library().values():
            refs.add(o["asset"])
            refs |= {p["asset"] for p in o.get("parts", [])}
        for t in library.transitions().values():
            if t["engine"].get("mask"):
                refs.add(t["engine"]["mask"])
        missing = [r for r in refs if not os.path.exists(os.path.join(root, r))]
        self.assertEqual(missing, [])

    def test_sound_schema(self):
        snd = library.sound_library()
        cats = {s["category"] for s in snd["sounds"].values()}
        for c in ["ocean", "wind", "ship", "wood", "metal", "radio", "paper", "footsteps", "breathing", "clock", "bell", "water",
                  "thunder", "impact", "tension", "silence", "reverse", "low_drone", "archive_noise"]:
            self.assertIn(c, cats)
        for k, s in snd["sounds"].items():
            for f in ["filename", "category", "duration", "volume_default", "fade_in", "fade_out", "loopable", "suitable_scene", "emotional_intensity"]:
                self.assertIn(f, s, k)
        self.assertLessEqual(snd["rules"]["music_max_ratio"], 0.35)

    def test_templates_reference_real_data(self):
        kits, cams, trs = library.scene_kits(), library.camera_presets(), library.transitions()
        atm, snd = library.atmosphere_presets(), library.sound_library()["sounds"]
        for tid, t in library.story_templates().items():
            for k in ["hook", "escalation", "evidence", "contradiction", "theory", "climax", "open_ending"]:
                self.assertTrue(t["structure"][k], tid)
            self.assertTrue(t["recommended_scene_count"] >= 8)
            self.assertEqual(len(t["beats"]), t["recommended_scene_count"], tid)
            for b in t["beats"]:
                self.assertTrue(all(k in kits for k in b["kits"]), (tid, b["kits"]))
                self.assertTrue(all(c in cams for c in b["camera"]), (tid, b["camera"]))
                self.assertIn(b["transition_in"], trs)
                self.assertIn(b["atmosphere"], atm)
                self.assertTrue(all(s in snd for s in b["sfx"]), (tid, b["sfx"]))

    def test_validity_styles_cover_all(self):
        vs = library.validity_styles()
        self.assertEqual(set(vs), set(models.VALIDITY))
        self.assertTrue(vs["myth"]["label_required"] and vs["theory"]["label_required"])


if __name__ == "__main__":
    unittest.main()
