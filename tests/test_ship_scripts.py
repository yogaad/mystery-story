"""Five ship-vanishing scripts (stories/*.json): clean 60-second scripts, short hooks, right ship facts for vanish_json,
and no shared sentence openings between them (repetitive-content risk)."""
import collections
import unittest

from mha import api_extra, library, validator, vanish

from .helpers import temp_projects_dir

SHIPS = {   # story id -> (ship kind, weather, radio) that story_facts must read from the script
    "patriot_1812": ("sail", "storm", None),
    "city_of_glasgow": ("steam", None, None),
    "cotopaxi": ("steam", "storm", True),
    "derbyshire": ("steam", "storm", None),
    "high_aim_6": ("steam", None, None),
}


class ShipScriptsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp_projects_dir()
        library.clear_cache()
        cls.p = {s: api_extra.load_story(s) for s in SHIPS}

    def lines(self, s):
        return self.p[s]["script"]["lines"]

    def test_clean_60s(self):
        for s, p in self.p.items():
            r = validator.validate(p)
            self.assertEqual([i for i in r["issues"] if i["severity"] != "info"], [], s)
            self.assertTrue(130 <= r["summary"]["word_count"] <= 150, (s, r["summary"]["word_count"]))
            self.assertAlmostEqual(r["summary"]["duration"], 60.0, places=1)

    def test_hook_and_ending(self):
        for s in SHIPS:
            ls = self.lines(s)
            self.assertEqual(ls[0]["beat"], "hook", s)
            self.assertLessEqual(len(ls[0]["text"].split()), 9, s)   # about 3 s at 2.4 words/s
            self.assertEqual(ls[-1]["validity"], "question", s)
            self.assertTrue(any(l["validity"] in ("myth", "theory") for l in ls), s)
            for l in ls:
                if l["validity"] == "fact":
                    self.assertTrue(l["source_ids"], (s, l["text"]))

    def test_ship_facts(self):
        for s, (kind, weather, radio) in SHIPS.items():
            f = vanish.story_facts(self.p[s])
            self.assertEqual((f["kind"], f["weather"], f["radio"]), (kind, weather, radio), s)

    def test_no_shared_openings(self):
        hooks = [self.lines(s)[0]["text"] for s in SHIPS]
        self.assertEqual(len(set(hooks)), len(hooks))
        c = collections.Counter(" ".join(l["text"].lower().split()[:2]) for s in SHIPS for l in self.lines(s))
        self.assertEqual([k for k, n in c.items() if n > 1], [])


if __name__ == "__main__":
    unittest.main()
