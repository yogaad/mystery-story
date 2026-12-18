"""Phase 4: script generator (fact/myth/theory separation, 130-150 words) and storyboard generator."""
import json
import os
import unittest

from mha import library, models, scriptgen, storyboard
from mha.engine.evaluate import frame_plan
from mha.models import word_count
from mha.storyboard import CUT_FAMILY, ZOOM_PRESETS

from .helpers import ROOT


def seed_project(name="mary_celeste"):
    with open(os.path.join(ROOT, "stories", name + ".json"), encoding="utf-8") as f:
        seed = json.load(f)
    p = models.new_project(seed["title"], seed["topic"], seed.get("template_id"))
    for k in ("sources", "research_notes", "mystery_type"):
        p[k] = seed[k]
    return p


class ScriptTest(unittest.TestCase):
    def test_infer_and_hedge(self):
        self.assertEqual(scriptgen.infer_validity("Konon kapal itu dikutuk."), "myth")
        self.assertEqual(scriptgen.infer_validity("Diduga awak panik."), "theory")
        self.assertEqual(scriptgen.infer_validity("Ke mana mereka pergi?"), "question")
        self.assertEqual(scriptgen.infer_validity("Kapal ditemukan 4 Desember 1872."), "fact")
        self.assertTrue(scriptgen.hedge("Awak diculik bajak laut.", "theory").startswith("Salah satu dugaan"))
        self.assertTrue(scriptgen.hedge("Sarapan masih hangat.", "myth").startswith("Menurut cerita populer"))
        self.assertTrue(scriptgen.hedge("Ke mana mereka", "question").endswith("?"))
        # already marked: unchanged
        self.assertEqual(scriptgen.hedge("Ada yang menduga ada ledakan.", "theory"), "Ada yang menduga ada ledakan.")

    def test_parse_tags(self):
        lines = scriptgen.parse_script("[fakta] Kapal ditemukan. Tidak ada awak.\n[mitos] Sarapan masih hangat.\nKe mana mereka?")
        self.assertEqual([l["validity"] for l in lines], ["fact", "fact", "myth", "question"])
        scriptgen.assign_beats(lines, None)
        self.assertEqual(lines[0]["beat"], "hook")
        self.assertEqual(lines[-1]["beat"], "open_ending")

    def test_mary_celeste_script(self):
        p = seed_project()
        r = scriptgen.generate(p)
        lines = r["lines"]
        self.assertTrue(130 <= r["word_count"] <= 150, r["word_count"])
        self.assertEqual(lines[0]["beat"], "hook")
        self.assertEqual(lines[-1]["validity"], "question")
        # every line comes from a research note (nothing invented)
        note_ids = {n["id"] for n in p["research_notes"]}
        self.assertTrue(all(l["note_id"] in note_ids for l in lines))
        # the warm breakfast is presented as fiction, never as a fact line
        bf = [l for l in lines if "sarapan" in l["text"].lower()]
        self.assertTrue(bf and all(l["validity"] == "myth" for l in bf))
        self.assertTrue(any("fiksi" in l["text"].lower() for l in bf))
        for l in lines:
            if l["validity"] == "theory":
                self.assertTrue(any(m in l["text"].lower() for m in scriptgen.MARKERS["theory"]), l["text"])
            if l["validity"] == "fact":
                self.assertTrue(l["source_ids"], l["text"])
        self.assertTrue(any(l["validity"] == "theory" for l in lines))
        self.assertTrue(any("sekoci" in l["text"] for l in lines if l["validity"] == "fact"))

    def test_trims_long_and_warns_short(self):
        p = seed_project()
        r = scriptgen.generate(p, word_min=60, word_max=80)
        self.assertLessEqual(r["word_count"], 80 + 40)  # hook/climax/ending are kept even when long
        self.assertEqual(r["lines"][0]["beat"], "hook")
        p2 = models.new_project("x")
        self.assertTrue(scriptgen.generate(p2)["warnings"])

    def test_no_notes(self):
        r = scriptgen.generate(models.new_project("kosong"))
        self.assertEqual(r["lines"], [])


class StoryboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library.clear_cache()
        p = seed_project()
        p["script"]["lines"] = scriptgen.generate(p)["lines"]
        cls.p = storyboard.generate(p)

    def test_duration_and_scenes(self):
        sc = self.p["scenes"]
        self.assertGreaterEqual(len(sc), 6)
        self.assertAlmostEqual(sum(s["duration"] for s in sc), 60.0, places=1)
        self.assertTrue(all(s["duration"] >= 2.0 for s in sc))
        self.assertGreaterEqual(sc[-1]["duration"], 4.0)  # question ending holds

    def test_every_sentence_has_visual(self):
        for s in self.p["scenes"]:
            self.assertTrue(s["background"]["kit"], s["id"])
            self.assertTrue(s["staging"]["focal_point"], s["id"])
            self.assertTrue(any(l["role"] in ("background",) for l in s["layers"]))
            self.assertTrue(s["image_prompt"] and s["animation_prompt"])

    def test_validity_look(self):
        styles = library.validity_styles()
        for s in self.p["scenes"]:
            v = s["validity"]
            labels = [l for l in s["layers"] if l["id"] == "validity_label"]
            if styles[v].get("label_required"):
                self.assertTrue(labels, s["id"])
            if v == "fact":
                self.assertFalse(labels, s["id"])
            self.assertNotIn(s["camera"]["preset"], styles[v].get("camera_forbidden", []), s["id"])
            for l in s["layers"]:
                if l["role"] == "character" and v != "fact":
                    self.assertEqual(l.get("visibility"), "silhouette")

    def test_camera_rules(self):
        cams = [s["camera"]["preset"] for s in self.p["scenes"]]
        for a, b in zip(cams, cams[1:]):
            self.assertNotEqual(a, b)
        streak = 0
        for c in cams:
            streak = streak + 1 if c in ZOOM_PRESETS else 0
            self.assertLessEqual(streak, 2)
        self.assertLessEqual(cams.count("sudden_zoom"), 1)

    def test_transition_mix(self):
        tr = [s["transition_in"]["type"] for s in self.p["scenes"][1:]]
        self.assertFalse([t for t in tr if t in CUT_FAMILY], tr)   # every scene change soft (user, Dec 18)
        self.assertTrue(all(a != b for a, b in zip(tr, tr[1:])), tr)
        self.assertTrue(all(s["sound_effects"] for s in self.p["scenes"]))   # and every scene has a sound
        self.assertTrue(all(t in library.transitions() for t in tr))

    def test_audio_rules(self):
        for s in self.p["scenes"]:
            self.assertLessEqual(len([x for x in s["sound_effects"] if x.get("role") == "primary"]), 3)
            for a in s["ambience"]:
                self.assertLessEqual(a["volume"], 0.25)
        self.assertTrue(any(s["music"]["silence_drop"] for s in self.p["scenes"]))

    def test_no_wrong_objects(self):
        # whole-word matching: 'tentang' must not add a tent, 'Benjamin' must not add a watch
        ids = [l.get("object_id") or l["id"] for s in self.p["scenes"] for l in s["layers"]]
        self.assertFalse(any("tent_torn" in i for i in ids))
        self.assertFalse(any("pocket_watch" in i for i in ids))

    def test_renders_frame_plan(self):
        T = 0.0
        for s in self.p["scenes"]:
            fp = frame_plan(self.p, T + s["duration"] / 2, 540, 960, [])
            self.assertTrue(fp["scenes"][0]["images"], s["id"])
            T += s["duration"]

    def test_kit_variety(self):
        kits = [s["background"]["kit"] for s in self.p["scenes"]]
        for a, b in zip(kits, kits[1:]):
            self.assertNotEqual(a, b)
        self.assertTrue(all(kits.count(k) <= 2 for k in kits), kits)


class ApiTest(unittest.TestCase):
    def test_story_load(self):
        from .helpers import temp_projects_dir
        temp_projects_dir()
        from mha import api_extra
        p = api_extra.load_story("mary_celeste")
        self.assertEqual(p["template_id"], "ship_vanished")
        self.assertTrue(p["scenes"])
        self.assertTrue(130 <= p["script"]["word_count"] <= 150)


if __name__ == "__main__":
    unittest.main()
