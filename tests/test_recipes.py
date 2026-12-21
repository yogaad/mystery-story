"""Shot recipes (the v2 hand-built scenes) applied to an LLM import, rebuilt after a retime."""
import unittest

from mha import llm_io, models, recipes, validator
from tests.helpers import temp_projects_dir

S = [(1, "Desember 1872, sebuah kapal ditemukan berlayar sendirian di Atlantik.", "fact", "hook"),
     (2, "Namanya Mary Celeste. Kapal itu berangkat dari New York menuju Genoa dengan sepuluh orang di dalamnya.", "fact", "context"),
     (3, "Di palka, 1.701 tong alkohol masih utuh. Makanan dan air cukup untuk enam bulan.", "fact", "evidence"),
     (4, "Tim penemu naik ke dek. Sekocinya tidak ada.", "fact", "escalation"),
     (5, "Makanan yang masih hangat di meja? Itu rekaan, bukan catatan sidang. Cerpen Conan Doyle membuatnya terkenal.", "myth", "myth"),
     (6, "Catatan terakhir di buku log ditulis 25 November.", "fact", "evidence"),
     (7, "Sepuluh orang itu tidak pernah ditemukan. Apa yang membuat mereka pergi?", "question", "open_ending")]
DATA = {"format": "MHA_IMPORT_V1", "title": "Uji resep", "topic": "Mary Celeste", "template_id": "ship_vanished",
        "sources": [{"id": "src_1", "title": "Sidang Gibraltar", "reliability": "primer"}],
        "script": [{"scene": n, "text": t, "validity": v, "beat": b, "source_ids": ["src_1"]} for n, t, v, b in S],
        "scenes": [{"scene": 1, "recipe": "title_fog", "on_screen_text": ["MARY CELESTE", "Atlantik Utara · 1872"], "image_prompt": "ship"},
                   {"scene": 2, "recipe": "route_map", "recipe_params": {"cue_a": "New York", "cue_b": "Genoa"}, "image_prompt": "map"},
                   {"scene": 3, "recipe": "hold_lantern", "recipe_params": {"label_1": "1.701 tong alkohol", "label_2": "Makanan & air",
                                                                             "cue_1": "tong", "cue_2": "Makanan"}, "image_prompt": "hold"},
                   {"scene": 4, "recipe": "deck_discovery", "image_prompt": "deck"},
                   {"scene": 5, "recipe": "myth_newspaper", "recipe_params": {"question": "Sarapan masih hangat?", "source_1": "Fiksi: Conan Doyle",
                                                                               "cue_source": "Doyle"}, "image_prompt": "paper"},
                   {"scene": 6, "recipe": "log_page", "recipe_params": {"label": "Catatan terakhir · 25 November 1872", "cue": "25 November"},
                    "image_prompt": "log"},
                   {"scene": 7, "recipe": "silhouettes_to_empty", "recipe_params": {"count": 10, "text": "Tak satu pun ditemukan."},
                    "image_prompt": "deck"}]}


class RecipeTest(unittest.TestCase):
    def setUp(self):
        temp_projects_dir()

    def test_import_builds_v2_shots(self):
        p, rep = llm_io.import_into(models.new_project("t", "t", None), DATA)
        ids = [s["id"] for s in p["scenes"]]
        self.assertEqual(len(ids), 9, ids)   # 7 scenes + 2 silent pre-shots (route marks no lost / aground point: deck ending)
        by = {s["id"]: s for s in p["scenes"]}
        lay = lambda sc: {l["id"] for l in sc["layers"]}  # noqa: E731
        rec = [s for s in p["scenes"] if s.get("recipe")]
        self.assertIn("title", lay(rec[0]))
        self.assertTrue({"map_base", "ship_0", "place_0", "place_1"} <= lay(rec[1]), lay(rec[1]))   # real map, ship sails
        self.assertIn("lantern_pool", lay(rec[2]))
        self.assertIn("q_chocks", lay(rec[3]))
        self.assertIn("stamp", lay(rec[4]))
        self.assertIn("log_highlight", lay(rec[5]))
        self.assertIn("lbl_none", lay(rec[6]))
        pres = [s for s in p["scenes"] if s.get("recipe_of")]
        self.assertTrue(any("person_9" in lay(s) for s in pres))
        self.assertTrue(any("char_mate" in lay(s) for s in pres))
        # the marker for B lands after "Genoa" is spoken
        ch = rec[1]["subtitles"]["chunks"]
        g = next(c for c in ch if "Genoa" in c["text"])
        mb = next(l for l in rec[1]["layers"] if l["id"] == "place_1")
        self.assertGreaterEqual(mb["keyframes"][0]["start"], g["start"])
        # rebuild after the chunks move (what a Whisper sync does) follows the new time
        for c in ch:
            c["start"] += 1.0
            c["end"] += 1.0
        rec[1]["duration"] += 1.0
        recipes.apply_project(p)
        mb2 = next(l for l in rec[1]["layers"] if l["id"] == "place_1")
        self.assertAlmostEqual(mb2["keyframes"][0]["start"], mb["keyframes"][0]["start"] + 1.0, places=2)
        self.assertEqual(len(p["scenes"]), 9)   # pre-shots are not duplicated
        self.assertTrue(all((s.get("image") or {}).get("source") == "recipe" for s in rec))
        r = validator.validate(p) if hasattr(validator, "validate") else None
        if r:
            errs = [x for x in (r.get("errors") or r.get("issues") or []) if (x.get("level") if isinstance(x, dict) else "") == "error"]
            self.assertFalse(errs, errs[:5])

    def test_digest_in_dictionary(self):
        self.assertIn("route_map", llm_io.dictionary_digest()["shot_recipes"])


if __name__ == "__main__":
    unittest.main()


class GenericShotsTest(unittest.TestCase):
    """Stories other than Mary Celeste get moving shots too (route on a real map, crowd counter, myth area)."""

    def test_auto_recipes_for_another_story(self):
        from mha import recipes
        p = models.new_project("t", "t", None)
        texts = [("Pada 1918, USS Cyclops meninggalkan Barbados.", "fact"),
                 ("Perjalanannya dimulai di Brasil, singgah di Barbados, lalu menuju Baltimore.", "fact"),
                 ("Angkatan Laut mencatat 306 orang di kapal.", "fact"),
                 ("Belakangan, mitos Segitiga Bermuda memasukkan Cyclops ke daftarnya.", "myth")]
        p["scenes"] = []
        for i, (t, v) in enumerate(texts):
            sc = models.new_scene(i + 1, narration=t, validity=v, duration=6.0)
            p["scenes"].append(sc)
        log = recipes.auto_recipes(p, "USS Cyclops — Kapal yang Tak Sampai ke Baltimore")
        got = [(s.get("recipe") or {}).get("id") for s in p["scenes"]]
        self.assertEqual(got, ["title_fog", "route_map", "crowd_count", "myth_map"], log)   # no image prompt: the fog opening
        self.assertEqual(p["scenes"][1]["recipe"]["params"]["reached"], 2)   # Baltimore never reached
        recipes.apply_project(p)
        ids = lambda sc: {l["id"] for l in sc["layers"]}  # noqa: E731
        self.assertIn("lost_mark", ids(p["scenes"][1]))
        self.assertTrue(any(l["id"].startswith("person_") for l in p["scenes"][2]["layers"]))
        self.assertIn("area_fill", ids(p["scenes"][3]))
        ship = next(l for l in p["scenes"][1]["layers"] if l["id"] == "ship_0")
        self.assertGreater(ship['route']['lengths'][-1], 0)
        self.assertLess(ship['route']['start'], ship['route']['end'])
        p['motion_version'] = 1
        for sc in p['scenes']:
            sc.pop('motion_version', None)
        recipes.apply_project(p)
        legacy = next(l for l in p['scenes'][1]['layers'] if l['id']=='ship_0')
        self.assertTrue(any(k['property']=='position' for k in legacy['keyframes']))

    def test_cargo_and_vanishing_ending(self):
        from mha import recipes
        p = models.new_project("t", "t", None)
        texts = [("USS Cyclops berangkat pada 1918.", "fact", "hook"), ("Di palkanya ada bijih mangan.", "fact", "context"),
                 ("Apa yang terjadi setelah kapal itu hilang?", "question", "ending")]
        p["scenes"] = [models.new_scene(i + 1, narration=t, validity=v, duration=6.0, beat=b) for i, (t, v, b) in enumerate(texts)]
        recipes.auto_recipes(p, "USS Cyclops")
        self.assertEqual([(s.get("recipe") or {}).get("id") for s in p["scenes"]], ["title_fog", "cargo_hold", "vanish_horizon"])   # no route: sea ending
        self.assertEqual(p["scenes"][1]["recipe"]["params"]["kind"], "ore")
        self.assertEqual(p["scenes"][2]["recipe"]["params"]["kind"], "steam")
        recipes.apply_project(p)
        lamp = next(l for l in p["scenes"][1]["layers"] if l["id"] == "lamp")
        self.assertTrue(any(c["prop"] == "rotation" for m in lamp["motions"] for c in m["channels"]))
        ship = next(l for l in p["scenes"][2]["layers"] if l["id"] == "ship_far")
        self.assertTrue({"position", "scale", "opacity"} <= {k["property"] for k in ship["keyframes"]})

    def test_route_with_lost_leg_ends_on_the_map_with_the_crew(self):
        from mha import recipes
        p = models.new_project("t", "t", None)
        texts = [("Pada 1918 USS Cyclops berlayar.", "fact", "hook"),
                 ("Dari Salvador kapal singgah di Barbados, lalu menuju Baltimore.", "fact", "context"),
                 ("Kapal itu tidak pernah tiba. Ke mana 306 orang di dalamnya?", "question", "ending")]
        p["scenes"] = [models.new_scene(i + 1, narration=t, validity=v, duration=7.0, beat=b) for i, (t, v, b) in enumerate(texts)]
        recipes.auto_recipes(p, "USS Cyclops — Tak Sampai ke Baltimore")
        self.assertEqual(p["scenes"][2]["recipe"]["id"], "lost_map")
        total = sum(s["duration"] for s in p["scenes"])
        recipes.apply_project(p)
        ids = {l["id"] for l in p["scenes"][2]["layers"]}
        self.assertTrue({"stamp_lost", "lost_mark", "crew_0"} <= ids, ids)
        self.assertAlmostEqual(sum(s["duration"] for s in p["scenes"]), total, places=2)

    def test_pre_shot_added_after_sync_keeps_the_voice_in_place(self):
        from mha import recipes
        p = models.new_project("t", "t", None)
        p["scenes"] = [models.new_scene(i + 1, narration=t, duration=7.0) for i, t in
                       enumerate(["Kapal ditemukan kandas.", "Di geladak, sekoci kapal tidak ada.", "Ke mana awaknya?"])]
        p["audio"] = {"narration": {"file": "x.wav", "sync": {"source": "whisper"}}}
        starts = [0.0, 7.0, 14.0]
        recipes.set_recipe(p["scenes"][1], "deck_discovery", {})
        recipes.apply_project(p)
        by = {s["id"]: s for s in p["scenes"]}
        self.assertAlmostEqual(sum(s["duration"] for s in p["scenes"]), 21.0, places=2)
        self.assertAlmostEqual(by["sc_02_pre"]["start_time"], starts[1], places=2)   # the pre-shot starts where the scene started
        self.assertAlmostEqual(by["sc_03"]["start_time"], starts[2], places=2)       # nothing after it moves

    def test_place_scenes_go_on_the_map(self):
        from mha import recipes
        p = models.new_project("t", "t", None)
        texts = [("Januari 1921. Sebuah kapal layar kandas di Diamond Shoals.", "fact", "hook"),
                 ("Dua hari sebelumnya, kapal itu melewati Cape Lookout menuju Hampton Roads.", "fact", "context"),
                 ("Gelombang menghalangi tim penyelamat. Mereka baru bisa naik pada 4 Februari.", "fact", "evidence"),
                 ("Bangkainya akhirnya disingkirkan.", "fact", "evidence")]
        p["scenes"] = [models.new_scene(i + 1, narration=t, validity=v, duration=8.0, beat=b) for i, (t, v, b) in enumerate(texts)]
        for sc in p["scenes"]:
            sc["image_prompt"] = "a documentary illustration"
        recipes.auto_recipes(p, "Carroll A. Deering")
        got = [(s.get("recipe") or {}).get("id") for s in p["scenes"]]
        # maps where they fit (voyage, rescue); the opening and the wreck are their own animated pictures
        self.assertEqual(got, ["ai_scene", "route_map", "place_map", "ai_scene"])
        self.assertEqual(p["scenes"][2]["recipe"]["params"]["event"], "approach")
        self.assertEqual(p["scenes"][2]["recipe"]["params"]["date"], "4 Februari")
        self.assertEqual(p["scenes"][3]["recipe"]["params"]["event"], "removed")
        recipes.apply_project(p)
        ids = lambda sc: {l["id"] for l in sc["layers"]}  # noqa: E731
        self.assertIn("title", ids(p["scenes"][0]))          # no picture yet: the fog opening stands in
        self.assertTrue({"map_base", "ship", "rescue_boat"} <= ids(p["scenes"][2]))
        self.assertNotIn("map_lv1", ids(p["scenes"][2]))     # no multi-level dive

    def test_ai_scene_animates_the_picture_and_drops_its_card(self):
        import os
        from PIL import Image
        from mha import recipes, scene_ops
        from mha.library import ASSETS
        name = "test_ai_scene_pic"
        path = os.path.join(ASSETS, "scenes", "collage", name + ".png")
        Image.new("RGB", (1080, 1920), (90, 90, 90)).save(path)
        Image.new("RGB", (1080, 900), (90, 90, 90)).save(path.replace(".png", "_card.png"))
        try:
            p = models.new_project("t", "t", None)
            sc = models.new_scene(1, narration="Bangkainya akhirnya disingkirkan.", duration=8.0)
            p["scenes"] = [sc]
            sc["image"] = {"source": "ai", "name": name}
            scene_ops.add_ai_card(sc, name, t_in=1.0, t_out=5.0)
            recipes.set_recipe(sc, "ai_scene", {"event": "removed", "label": "Bangkai disingkirkan", "cue": "disingkirkan"})
            recipes.apply_project(p)
            ids = {l["id"] for l in sc["layers"]}
            self.assertTrue({"as_full", "as_water", "as_fog", "as_smoke", "as_flash"} <= ids, ids)
            self.assertFalse(any(i.startswith("ai_") for i in ids), ids)   # no card of the same picture on top
            self.assertNotIn("as_label_ai", ids)   # no "Ilustrasi AI" label (Dec 18)
        finally:
            for suf in (".png", "_card.png", "_water.png"):
                q = path.replace(".png", suf)
                if os.path.exists(q):
                    os.remove(q)
