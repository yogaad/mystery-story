"""Daily storyboard mix (19 Dec 2026): 60 % picture scenes / 40 % animation, no 3 of a kind in a row, kamus beats as
animation scenes (ship_beat), no optional picture over a map."""
import sys
import unittest

from mha import daily, daily_mock, models, picture_mix, recipes, vanish
from mha.engine.evaluate import eval_layer

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from test_vanish_json import scene  # noqa: E402

PLAN = {"hook": "angka", "opening": "ai_scene", "ending": "vanish_json", "thumb": "angka_tanya"}


class RuleTest(unittest.TestCase):
    def test_target(self):
        self.assertEqual([picture_mix.target(n) for n in (7, 8, 9, 10)], [4, 5, 5, 6])

    def test_issues(self):
        ok = list("PAPPAPAPPA")
        self.assertEqual(picture_mix.issues(ok), [])
        self.assertTrue(picture_mix.issues(list("PPPPPPPAPA")))                       # 8 of 10 pictures
        self.assertTrue(any("bergambar berturut" in e for e in picture_mix.issues(list("PAAPPPAPAP"))))
        self.assertTrue(any("animasi berturut" in e for e in picture_mix.issues(list("PAAAPPPPAP"))))
        self.assertTrue(any("hanya" in e for e in picture_mix.issues(list("PAPAAPAAPA"))))  # 4 of 10
        self.assertEqual(picture_mix.issues(list("PAPAPPAPAA")), [])                  # 5 of 10: one under target is allowed

    def test_built_scene_kind(self):
        self.assertEqual(picture_mix.kind_of({"recipe": {"id": "route_map"}, "image": {"source": "recipe"}}), "A")
        self.assertEqual(picture_mix.kind_of({"recipe": {"id": "route_map"}, "image": {"source": "ai"}}), "P")  # picture over the map
        self.assertEqual(picture_mix.kind_of({"recipe": {"id": "ai_scene"}, "image": {}}), "P")
        self.assertEqual(picture_mix.kind_of({"recipe": None, "image": {"source": "ai"}}), "P")


class RepairTest(unittest.TestCase):
    def data(self, kinds):
        sc = [{"scene": i + 1, "recipe": None if k == "P" else "route_map", "image_prompt": "x"} for i, k in enumerate(kinds)]
        sc[0]["recipe"] = "ai_scene"
        sc[-1]["recipe"] = "vanish_json"
        script = [{"scene": i + 1, "text": "Kapal itu berlayar di laut." if i < 5 else "Pencarian tak pernah menemukan kapal itu."}
                  for i in range(len(kinds))]
        return {"scenes": sc, "script": script}

    def test_excess_pictures_become_kamus_animation(self):
        d = self.data("PPPPPPPPPA")
        fixed = picture_mix.repair(d, lambda no: daily._lines_of(d, no))
        ks = picture_mix.kinds(d["scenes"])
        self.assertEqual(picture_mix.issues(ks), [], ks)
        self.assertEqual(ks.count("P"), 6)
        self.assertEqual(ks[0], "P")    # opening kept (plan)
        for no, beat in fixed:
            s = d["scenes"][no - 1]
            self.assertEqual(s["recipe"], "ship_beat")
            self.assertEqual(s["recipe_params"]["beat"], beat)
        self.assertIn("aftermath", [b for _, b in fixed])   # late scene about the search = empty sea

    def test_right_count_but_long_run(self):
        d = self.data("PAPAPPPAPA")
        picture_mix.repair(d, lambda no: daily._lines_of(d, no))
        self.assertEqual(picture_mix.issues(picture_mix.kinds(d["scenes"])), [])

    def test_never_under_minimum(self):
        d = self.data("PAPAAPPPAA")   # 5 of 10 with a run of 3: converting would go to 4
        self.assertEqual(picture_mix.repair(d, lambda no: daily._lines_of(d, no)), [])


class ShipBeatTest(unittest.TestCase):
    def build(self, beat, weather="storm", variant=None):
        sc = scene()
        recipes.set_recipe(sc, "ship_beat", {"beat": beat, "kind": "steam", "weather": weather, "seed": "t", "variant": variant})
        recipes.apply_scene(sc)
        return sc

    def test_seen_and_danger_keep_the_ship(self):
        for beat in ("seen", "danger"):
            sc = self.build(beat)
            hull = next(l for l in sc["layers"] if l["id"] == "ship_hull")
            self.assertGreater(eval_layer(hull, float(sc["duration"]) - 0.1)["opacity"], 0.5, beat)
            self.assertFalse([l for l in sc["layers"] if l["id"] in ("lbl_q", "lbl_close")], "no '?' or closing text mid-story")
            self.assertEqual(sc["vanish"]["part"], beat)
            self.assertEqual([i for i in vanish.check(sc) if i["severity"] == "error"], [])

    def test_aftermath_is_empty_sea(self):
        sc = self.build("aftermath", "calm")
        self.assertEqual([l["id"] for l in sc["layers"] if l["id"].startswith("ship_")], ["ship_wake"])
        self.assertLess(eval_layer(sc["layers"][[l["id"] for l in sc["layers"]].index("ship_wake")], 7.9)["opacity"], 0.05)

    def test_variant_param_is_used(self):
        self.assertEqual(self.build("danger", "storm", "swell_rises")["vanish"]["variants"]["danger"], "swell_rises")

    def test_bad_part(self):
        sc = scene()
        with self.assertRaises(ValueError):
            vanish.build(sc, vanish.load_spec("auto"), {"part": "vanish"})


class KamusTest(unittest.TestCase):
    def story(self):
        d = daily_mock.story_for(PLAN)
        picture_mix.repair(d, lambda no: daily._lines_of(d, no))
        scenes = daily._scenes_by_no(d)
        scenes[5]["recipe"], scenes[5]["recipe_params"] = "ship_beat", {"beat": "danger"}   # myth -> sea animation, for the test
        return d

    def test_beat_scenes_get_variants_other_than_the_vanish_combo(self):
        d = self.story()
        combo = daily.inject_plan(d, PLAN, [], "seed1")
        kamus = d.pop("_kamus")
        self.assertTrue(kamus)
        for row in kamus:
            beat, vid = row.split(" ")[1].split("=")
            self.assertIn(vid, vanish.library_data()["beats"][beat])
            if beat in combo and len([k for k, v in vanish.library_data()["beats"][beat].items()
                                      if vanish._when_ok(v.get("when"), {"weather": combo["weather"]})]) > 1:
                self.assertNotEqual(vid, combo[beat], "a second variant of the kamus shows")

    def test_ledger_rotates(self):
        d = self.story()
        daily.inject_plan(d, PLAN, [], "s")
        first = d.pop("_kamus")
        entries = [{"status": "draft", "plan": dict(PLAN, kamus=first, vanish={})}]
        d = self.story()
        daily.inject_plan(d, PLAN, entries, "s")
        self.assertNotEqual(d.pop("_kamus"), first, "the recent video's kamus variants are avoided")

    def test_daily_import_keeps_picture_scenes(self):
        """auto_recipes turned the Campbeltown picture scene into a place_map after the gate (City of Glasgow mock, 19 Dec)."""
        import json
        import os
        from mha import library, llm_io
        src = json.load(open(os.path.join(library.DATA, "daily", "mock_city_of_glasgow.json"), encoding="utf-8"))
        rid = {}
        for auto in (True, False):
            p = models.new_project("t")
            p["settings"]["auto_recipes"] = auto
            p, rep = llm_io.import_into(p, json.loads(json.dumps(src["story"])))
            rid[auto] = (p["scenes"][5].get("recipe") or {}).get("id")
        self.assertEqual(rid[True], "place_map")
        self.assertIsNone(rid[False])

    def test_produce_sets_no_optional_pictures(self):
        import inspect
        self.assertIn('ai_images_max"] = 0', inspect.getsource(daily.produce))
        self.assertIn('auto_recipes"] = False', inspect.getsource(daily.produce))


if __name__ == "__main__":
    unittest.main()
