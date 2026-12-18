"""Phase 5: validator catches each problem class; export writes the 9 JSON files."""
import copy
import json
import os
import unittest
import zipfile

from mha import export, library, models, scene_ops, scriptgen, storyboard, store, validator
from mha.compile import compile_project

from .helpers import temp_projects_dir
from .test_phase4_generators import seed_project


def built():
    p = seed_project()
    p["script"]["lines"] = scriptgen.generate(p)["lines"]
    return storyboard.generate(p)


def codes(p, severity=None):
    r = validator.validate(compile_project(p))
    return {i["code"] for i in r["issues"] if severity is None or i["severity"] == severity}


class ValidatorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library.clear_cache()
        cls.base = built()

    def p(self):
        return copy.deepcopy(self.base)

    def test_generated_project_is_clean(self):
        r = validator.validate(self.p())
        self.assertTrue(r["summary"]["ok"], [i for i in r["issues"] if i["severity"] == "error"])
        self.assertEqual(r["summary"]["warnings"], 0, [i for i in r["issues"] if i["severity"] == "warning"])
        ids = {c["id"] for c in r["checklist"]}
        self.assertTrue({"MQ01", "MQ12", "ST01", "ST10"} <= ids)

    def test_duration(self):
        p = self.p()
        p["scenes"][0]["duration"] += 9
        self.assertIn("DUR01", codes(p, "error"))
        p = self.p()
        p["scenes"][1]["duration"] = 2.0
        self.assertIn("DUR03", codes(p, "error"))

    def test_word_count(self):
        p = self.p()
        p["scenes"][1]["narration"] += " " + "kata " * 40
        self.assertIn("WC01", codes(p))

    def test_scene_without_visual(self):
        p = self.p()
        p["scenes"][2]["layers"] = []
        p["scenes"][2]["background"]["kit"] = None
        self.assertIn("VIS01", codes(p, "error"))

    def test_theory_as_fact(self):
        p = self.p()
        th = next(s for s in p["scenes"] if s["validity"] == "theory")
        th["narration"] = "Uap alkohol membuat kapten panik dan semua turun ke sekoci. Itu sudah terbukti."
        self.assertIn("VAL01", codes(p, "error"))
        p = self.p()
        fact = p["scenes"][1]
        fact["narration"] = "Diduga kapal itu dikutuk sejak awal."
        self.assertIn("VAL01", codes(p, "warning"))

    def test_myth_unmarked(self):
        p = self.p()
        my = next(s for s in p["scenes"] if s["validity"] == "myth")
        my["narration"] = "Sarapan masih hangat di meja ketika kapal ditemukan."
        my["layers"] = [l for l in my["layers"] if l["id"] != "validity_label"]
        c = codes(p, "error")
        self.assertIn("VAL02", c)

    def test_fact_object_not_in_sources(self):
        p = self.p()
        sc = p["scenes"][1]
        scene_ops.add_object(sc, "tent_torn")
        self.assertIn("VAL03", codes(p, "warning"))

    def test_interpretation_clear_human(self):
        p = self.p()
        sc = p["scenes"][-2]
        sc["validity"] = "interpretation"
        sc["narration"] = "Barangkali mereka mengira hanya sebentar."
        new = scene_ops.add_object(sc, "silhouette_captain")
        for l in new:
            l["visibility"] = "clear"
        self.assertIn("VAL05", codes(p, "error"))

    def test_ending_answers_without_evidence(self):
        p = self.p()
        last = p["scenes"][-1]
        last["narration"] = "Misteri selesai: jawabannya adalah ledakan uap alkohol."
        last["source_ids"] = []
        self.assertIn("VAL07", codes(p, "error"))

    def test_too_many_transitions(self):
        p = self.p()
        for s in p["scenes"][1:]:
            s["transition_in"] = {"type": "dissolve", "duration": 0.8}
        c = codes(p)
        self.assertNotIn("TR01", c)   # soft everywhere is wanted now (Dec 18)
        self.assertIn("TR02", c)      # ...but not the same one twice in a row
        for s in p["scenes"][1:]:
            s["transition_in"] = {"type": "cut", "duration": 0.0}
        self.assertIn("TR01", codes(p))

    def test_audio_covers_narration(self):
        p = self.p()
        sc = p["scenes"][0]
        sc["music"]["volume"] = 0.7
        sc["ambience"][0]["volume"] = 0.5
        sc["sound_effects"] = [{"sound_id": "impact_low_hit", "start": 1.5, "volume": 0.9, "role": "primary"}] * 4
        c = codes(p)
        self.assertTrue({"AUD01", "AUD02", "AUD03", "AUD04"} <= c, c)

    def test_prompt_style(self):
        p = self.p()
        th = next(s for s in p["scenes"] if s["validity"] == "theory")
        th["image_prompt"] = "photorealistic 3d render of the confirmed actual event, proven"
        c = codes(p, "error")
        self.assertIn("PR02", c)
        self.assertIn("PR03", c)

    def test_motion_quality(self):
        p = self.p()
        sc = p["scenes"][2]
        for l in sc["layers"]:
            l["presets"], l["motions"], l["keyframes"] = [], [], []
            l.pop("enter", None)
        sc["camera"]["preset"] = p["scenes"][1]["camera"]["preset"]
        c = codes(p)
        self.assertIn("MQ01", c)
        self.assertIn("MQ02", c)
        p = self.p()
        for s in p["scenes"]:
            s["camera"]["preset"] = "slow_push_in"
        c = codes(p)
        self.assertIn("ST09", c)
        self.assertIn("MQ03", c)


class ExportTest(unittest.TestCase):
    def test_write_all(self):
        temp_projects_dir()
        p = store.save(built())
        m = export.write_all(p)
        names = [f["name"] for f in m["files"]]
        self.assertEqual(names, export.FILES)
        d = m["dir"]
        for n in names:
            with open(os.path.join(d, n), encoding="utf-8") as f:
                json.load(f)
        with zipfile.ZipFile(os.path.join(d, "%s-export.zip" % p["id"])) as z:
            self.assertEqual(sorted(z.namelist()), sorted(export.FILES))
        files = export.build_all(p)
        sc = files["script.json"]
        self.assertTrue(sc["separated"]["myths"] and sc["separated"]["theories"] and sc["separated"]["questions"])
        self.assertTrue(all("sarapan" not in t.lower() for t in sc["separated"]["facts"]))
        tl = files["timeline.json"]
        self.assertAlmostEqual(tl["duration"], 60.0, places=1)
        self.assertEqual(tl["frames"], 1800)
        ap = files["audio_plan.json"]
        self.assertTrue(ap["music"] and ap["silence_drops"] and ap["sfx"])
        self.assertLessEqual(max(m["volume"] for m in ap["music"]), 0.35)
        self.assertTrue(files["assets.json"]["images"])
        self.assertFalse(files["assets.json"]["summary"]["missing"])
        self.assertGreater(files["visual_dictionary.json"]["count"], 5)
        rc = files["render_config.json"]
        self.assertEqual((rc["width"], rc["height"], rc["fps"]), (1080, 1920, 30))
        self.assertTrue(files["validation_report.json"]["summary"]["ok"])


if __name__ == "__main__":
    unittest.main()
