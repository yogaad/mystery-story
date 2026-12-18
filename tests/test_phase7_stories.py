"""Phase 7: the six test stories run end to end (notes -> script -> storyboard -> validation -> export)
and keep fact, myth, theory and interpretation apart."""
import os
import unittest

from mha import api_extra, export, library, validator
from mha.engine.evaluate import frame_plan
from mha.storyboard import CUT_FAMILY

from .helpers import ROOT, temp_projects_dir

STORIES = ["mary_celeste", "ourang_medan", "dyatlov_pass", "flannan_isles", "franklin_expedition", "nyi_roro_kidul"]


class StoriesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp_projects_dir()
        library.clear_cache()
        cls.p = {s: api_extra.load_story(s) for s in STORIES}

    def lines(self, s, v=None):
        return [l for l in self.p[s]["script"]["lines"] if v is None or l["validity"] == v]

    def test_all_seeds_present(self):
        have = {f[:-5] for f in os.listdir(os.path.join(ROOT, "stories")) if f.endswith(".json")}
        self.assertTrue(set(STORIES) <= have)

    def test_clean_validation(self):
        for s, p in self.p.items():
            r = validator.validate(p)
            bad = [i for i in r["issues"] if i["severity"] != "info"]
            self.assertEqual(bad, [], s)
            self.assertTrue(130 <= r["summary"]["word_count"] <= 150, (s, r["summary"]["word_count"]))
            self.assertAlmostEqual(r["summary"]["duration"], 60.0, places=1)

    def test_structure(self):
        for s, p in self.p.items():
            self.assertEqual(p["script"]["lines"][-1]["validity"], "question", s)
            tr = [x["transition_in"]["type"] for x in p["scenes"][1:]]
            self.assertFalse([t for t in tr if t in CUT_FAMILY], s)   # every scene change is soft (Dec 18)
            self.assertTrue(all(a != b for a, b in zip(tr, tr[1:])), s)
            cams = [x["camera"]["preset"] or x["camera"].get("style") for x in p["scenes"]]
            self.assertTrue(all(a != b for a, b in zip(cams, cams[1:])), s)
            for sc in p["scenes"]:
                if sc["validity"] in ("myth", "theory"):
                    self.assertTrue(any(l["id"] == "validity_label" for l in sc["layers"]), (s, sc["id"]))
                fp = frame_plan(p, sc["start_time"] + sc["duration"] / 2, 270, 480, [])
                self.assertTrue(fp["scenes"][0]["images"], (s, sc["id"]))

    def test_not_everything_is_fact(self):
        for s in STORIES:
            self.assertTrue(self.lines(s, "myth") or self.lines(s, "theory"), s)
            for l in self.lines(s, "fact"):
                self.assertTrue(l["source_ids"], (s, l["text"]))

    def test_mary_celeste_breakfast_is_fiction(self):
        bf = [l for l in self.lines("mary_celeste") if "sarapan" in l["text"].lower()]
        self.assertTrue(bf and all(l["validity"] == "myth" for l in bf))

    def test_ourang_medan_is_unverified(self):
        hook = self.lines("ourang_medan")[0]
        self.assertEqual(hook["validity"], "myth")
        facts = " ".join(l["text"] for l in self.lines("ourang_medan", "fact")).lower()
        self.assertIn("tidak ada kapal", facts)
        self.assertNotIn("wajah ketakutan", facts)

    def test_dyatlov_popular_theories_are_myth(self):
        al = [l for l in self.lines("dyatlov_pass") if "alien" in l["text"].lower()]
        self.assertTrue(al and al[0]["validity"] == "myth")
        self.assertTrue(any("longsoran" in l["text"] for l in self.lines("dyatlov_pass", "theory")))

    def test_flannan_fake_log_is_myth(self):
        lg = [l for l in self.lines("flannan_isles") if "kutipan buku log" in l["text"].lower()]
        self.assertTrue(lg and lg[0]["validity"] == "myth")

    def test_nyi_roro_kidul_is_legend(self):
        self.assertEqual(self.lines("nyi_roro_kidul")[0]["validity"], "myth")
        for l in self.lines("nyi_roro_kidul", "fact"):
            self.assertNotIn("dikuasai", l["text"])
        self.assertTrue(self.lines("nyi_roro_kidul", "interpretation") or self.lines("nyi_roro_kidul", "question"))
        for sc in self.p["nyi_roro_kidul"]["scenes"]:
            for l in sc["layers"]:
                if l["role"] == "character":
                    self.assertEqual(l.get("visibility"), "silhouette")

    def test_export_each(self):
        for s, p in self.p.items():
            files = export.build_all(p)
            self.assertEqual(set(files), set(export.FILES))
            self.assertTrue(files["validation_report.json"]["summary"]["ok"], s)


if __name__ == "__main__":
    unittest.main()
