"""Ship vanish from JSON (data/vanish + mha/vanish.py): schema, interpreter, cue timing, layered motion, determinism."""
import copy
import json
import unittest

from mha import compile as mcompile
from mha import models, recipes, vanish
from mha.engine.evaluate import eval_layer

NARR = "Kapal itu terakhir terlihat di kabut. Lalu kapal itu lenyap tanpa jejak. Ke mana mereka pergi?"


def scene(narr=NARR, dur=8.0, words=True):
    """A question scene with subtitle chunks; with words=True the chunks carry Whisper word times (as narration.apply writes)."""
    sc = models.new_scene(1, narr, "question", dur, "open_ending")
    chunks, t = [], 0.3
    for ph in ("Kapal itu terakhir terlihat di kabut.", "Lalu kapal itu lenyap tanpa jejak.", "Ke mana mereka pergi?"):
        ws = ph.split()
        c = {"text": ph, "start": round(t, 3), "end": round(t + 0.42 * len(ws), 3)}
        if words:
            # uneven speed on purpose: the word time must come from the words, not from the share of the text
            ats = [0.0, 0.3, 0.5, 1.4, 1.9, 2.2, 2.4][:len(ws)]
            c["words"] = [{"w": w, "at": a, "end": a + 0.25} for w, a in zip(ws, ats)]
        chunks.append(c)
        t = c["end"] + 0.25
    sc["subtitles"].update({"auto": False, "chunks": chunks})
    return sc


def built(spec="fog_swallow", pr=None, sc=None):
    sc = sc or scene()
    vanish.build(sc, vanish.load_spec(spec), pr or {"kind": "sail"})
    return sc


def errors(sc):
    return [i for i in vanish.check(sc) if i["severity"] == "error"]


class SchemaTest(unittest.TestCase):
    def test_library_and_pilots_valid(self):
        self.assertEqual(vanish.validate_library(), [])
        self.assertGreaterEqual(len(vanish.pilots()), 4)
        for name in vanish.pilots():
            self.assertEqual(vanish.validate_spec(vanish.load_spec(name)), [], name)

    def test_every_beat_has_variety(self):
        lib = vanish.library_data()
        self.assertEqual(sorted(lib["beats"]), sorted(vanish.BEATS))
        for beat in vanish.BEATS:
            self.assertGreaterEqual(len(lib["beats"][beat]), 2, beat)

    def test_bad_specs_rejected(self):
        base = vanish.load_spec("fog_swallow")
        cases = [("format", "MHA_IMPORT_V1"), ("hold", 4.0), ("unknown_key", 1)]
        for k, v in cases:
            s = copy.deepcopy(base)
            s[k] = v
            self.assertTrue(vanish.validate_spec(s), k)
        s = copy.deepcopy(base)
        s["beats"]["vanish"]["variant"] = "explode"
        self.assertIn("explode", " ".join(vanish.validate_spec(s)))
        s = copy.deepcopy(base)
        del s["beats"]["danger"]
        self.assertIn("danger", " ".join(vanish.validate_spec(s)))
        with self.assertRaises(ValueError):
            vanish.build(scene(), s, {})

    def test_bad_library_rejected(self):
        lib = copy.deepcopy(vanish.library_data())
        lib["beats"]["vanish"]["fog_swallow"]["tracks"][0]["keys"][0]["at"] = "later.start"
        self.assertIn("later.start", " ".join(vanish.validate_library(lib)))
        lib = copy.deepcopy(vanish.library_data())
        v = lib["beats"]["vanish"]["fog_swallow"]
        v["sfx"].append({"sound": "no_such_sound", "at": "vanish.start"})
        v["tracks"].append({"target": "kraken", "keys": [{"prop": "opacity", "to": 0, "at": "vanish.start", "until": "vanish.end"}]})
        msg = " ".join(vanish.validate_library(lib))
        self.assertIn("no_such_sound", msg)
        self.assertIn("kraken", msg)

    def test_spec_is_json_round_trip(self):
        spec = vanish.load_spec("storm_wave")
        self.assertEqual(vanish.load_spec(json.dumps(spec)), spec)


class TimingTest(unittest.TestCase):
    def test_word_time_uses_whisper_words(self):
        ch = scene()["subtitles"]["chunks"]
        self.assertAlmostEqual(vanish.word_time(ch, "lenyap"), ch[1]["start"] + 1.4, 3)
        self.assertAlmostEqual(vanish.word_time(ch, "tanpa jejak"), ch[1]["start"] + 1.9, 3)
        self.assertIsNone(vanish.word_time(ch, "badai"))

    def test_word_time_without_words_uses_text_share(self):
        ch = scene(words=False)["subtitles"]["chunks"]
        t = vanish.word_time(ch, "lenyap")
        self.assertTrue(ch[1]["start"] < t < ch[1]["end"])

    def test_vanish_starts_on_cue_word(self):
        sc = built()
        T = sc["vanish"]["timing"]
        self.assertAlmostEqual(T["vanish"][0], vanish.word_time(sc["subtitles"]["chunks"], "lenyap"), 2)
        self.assertEqual(sc["vanish"]["cues"]["vanish_word"], "lenyap")
        # the beats are back to back and fill the scene
        self.assertEqual(T["seen"][0], 0.0)
        for a, b in (("seen", "danger"), ("danger", "vanish"), ("vanish", "aftermath")):
            self.assertAlmostEqual(T[a][1], T[b][0], 3)
        self.assertAlmostEqual(T["aftermath"][1], 8.0, 3)

    def test_param_cue_word_wins(self):
        sc = built(pr={"kind": "sail", "cue_vanish": "lalu"})
        self.assertAlmostEqual(sc["vanish"]["timing"]["vanish"][0], vanish.word_time(sc["subtitles"]["chunks"], "lalu"), 2)
        # a word too late to fit is moved earlier, and the report says by how much
        late = built(pr={"kind": "sail", "cue_vanish": "pergi"})
        self.assertLess(late["vanish"]["cues"]["vanish_shifted"], -1.0)
        self.assertIn("V04", [i["code"] for i in vanish.check(late)])

    def test_no_cue_word_falls_back_to_ratio(self):
        sc = scene("Ke mana mereka? Tidak ada yang tahu.", 8.0, words=False)
        sc["subtitles"]["chunks"] = [{"text": "Ke mana mereka?", "start": 0.3, "end": 2.0}, {"text": "Tidak ada yang tahu.", "start": 2.2, "end": 4.0}]
        built(sc=sc)
        self.assertIsNone(sc["vanish"]["cues"]["vanish_word"])
        self.assertAlmostEqual(sc["vanish"]["timing"]["vanish"][0], 8.0 * 0.45, 2)

    def test_short_scene_keeps_all_beats(self):
        sc = scene(dur=4.0)
        for c in sc["subtitles"]["chunks"]:
            c["start"], c["end"] = c["start"] * 0.5, c["end"] * 0.5
            for w in c["words"]:
                w["at"] *= 0.5
        built(sc=sc)
        T = sc["vanish"]["timing"]
        for beat in vanish.BEATS:
            self.assertGreater(T[beat][1] - T[beat][0], 0.3, beat)
        self.assertEqual(errors(sc), [])


class BuildTest(unittest.TestCase):
    def test_pilots_build_clean(self):
        for spec in vanish.pilots():
            for kind in ("steam", "sail"):
                sc = built(spec, {"kind": kind, "text": "Tak pernah tiba"})
                self.assertEqual(errors(sc), [], (spec, kind, vanish.check(sc)))
                warn = [i["code"] for i in vanish.check(sc) if i["code"].startswith("V")]
                self.assertEqual(warn, [], (spec, kind, vanish.check(sc)))

    def test_pilot_picks_its_variants(self):
        for spec, want in (("fog_swallow", "fog_swallow"), ("lights_out", "lights_out"), ("storm_wave", "storm_wave")):
            self.assertEqual(built(spec)["vanish"]["variants"]["vanish"], want)

    def test_layered_vanish(self):
        sc = built("lights_out", {"kind": "steam"})
        ids = [l["id"] for l in sc["layers"]]
        for part in ("ship_hull", "ship_rigging", "ship_smoke", "ship_wake", "ship_light_1", "ship_light_4"):
            self.assertIn(part, ids)
        T = sc["vanish"]["timing"]
        gone = {l["id"]: vanish._opacity_zero_at(l) for l in sc["layers"] if l["id"].startswith("ship_light_")}
        self.assertEqual(len(set(gone.values())), 4, gone)   # the lights go out one by one
        hull = next(l for l in sc["layers"] if l["id"] == "ship_hull")
        self.assertGreater(vanish._opacity_zero_at(hull), max(gone.values()))   # the dark hull last
        self.assertLessEqual(vanish._opacity_zero_at(hull), T["vanish"][1] + 0.01)
        # ship parts stay behind the front waves and fog
        self.assertLess(ids.index("ship_hull"), ids.index("k_waves_front"))
        self.assertLess(ids.index("ship_hull"), ids.index("k_fog_front"))

    def test_hold_is_still(self):
        sc = built("storm_wave")
        h0, h1 = sc["vanish"]["timing"]["hold"]
        hull = next(l for l in sc["layers"] if l["id"] == "ship_hull")
        a, b = eval_layer(hull, h0 + 0.02), eval_layer(hull, h1 - 0.02)
        self.assertLess(abs(a["x"] - b["x"]), 0.004)
        self.assertGreater(h1 - h0, 0.25)

    def test_heading_mirrors_steam(self):
        sail, steam = built("fog_swallow", {"kind": "sail"}), built("fog_swallow", {"kind": "steam"})

        def dx(sc):
            l = next(l for l in sc["layers"] if l["id"] == "ship_hull")
            T = sc["vanish"]["timing"]
            return eval_layer(l, T["hold"][0])["x"] - eval_layer(l, 0.0)["x"]
        self.assertGreater(dx(sail), 0)
        self.assertLess(dx(steam), 0)

    def test_seed_is_deterministic_and_varies(self):
        a, b = built("auto", {"seed": "x1"}), built("auto", {"seed": "x1"})
        self.assertEqual(a["vanish"], b["vanish"])
        self.assertEqual(json.dumps(a["layers"], sort_keys=True), json.dumps(b["layers"], sort_keys=True))
        seen = {json.dumps(built("auto", {"seed": "s%d" % i})["vanish"]["variants"], sort_keys=True) for i in range(12)}
        self.assertGreater(len(seen), 1)

    def test_facts_steer_auto(self):
        sc = scene("Badai besar menghantam. Kapal itu lenyap tanpa jejak. Ke mana mereka pergi?")
        picks = []
        for i in range(12):
            rep = built("auto", {"seed": i}, copy.deepcopy(sc))["vanish"]
            self.assertEqual(rep["facts"]["weather"], "storm")
            self.assertNotIn(rep["variants"]["danger"], ("fog_rolls_in",))   # fog is only for fog or calm stories
            self.assertNotIn(rep["variants"]["aftermath"], ("empty_sea_still",))
            picks.append(rep["variants"]["danger"])
        self.assertGreaterEqual(picks.count("storm_builds"), 6, picks)   # the storm variant is the usual pick
        calm = built("auto", {"seed": 3, "weather": "calm"})["vanish"]
        self.assertNotIn(calm["variants"]["vanish"], ("storm_wave",))

    def test_sounds_and_texts(self):
        sc = built("lights_out", {"kind": "steam", "radio": "true", "text": "Pesan terakhir"})
        sounds = [s["sound_id"] for s in sc["sound_effects"]]
        self.assertIn("radio_static", sounds)
        self.assertTrue(all(0 <= s["start"] <= 8.0 - 0.2 for s in sc["sound_effects"]))
        ids = [l["id"] for l in sc["layers"]]
        for t in ("lbl_close", "bg_lbl_close", "lbl_q"):
            self.assertIn(t, ids)
        self.assertFalse(any("ilustrasi" in (l.get("text") or "").lower() for l in sc["layers"]))   # no such label (Dec 18)
        q = next(l for l in sc["layers"] if l["id"] == "lbl_q")
        self.assertGreaterEqual(q["keyframes"][0]["start"], sc["vanish"]["timing"]["aftermath"][0])

    def test_camera_push_is_gentle(self):
        sc = built("fog_swallow")
        z = [k for k in sc["camera"]["keyframes"] if k["property"] == "zoom"][0]
        self.assertLessEqual((z["to"] - z["from"]) / (z["end"] - z["start"]), 0.04)
        self.assertLessEqual(z["end"], sc["vanish"]["timing"]["hold"][0] + 1e-6)


class RecipeTest(unittest.TestCase):
    def test_recipe_listed_and_builds(self):
        self.assertIn("vanish_json", recipes.RECIPES)
        self.assertIn("vanish_json", recipes.digest())
        sc = scene()
        recipes.set_recipe(sc, "vanish_json", {"spec": "storm_wave", "kind": "sail", "text": "Tak pernah tiba", "bogus": 1})
        self.assertNotIn("bogus", sc["recipe"]["params"])
        self.assertTrue(recipes.apply_scene(sc))
        self.assertEqual(sc["vanish"]["variants"]["vanish"], "storm_wave")
        p = models.new_project("vanish")
        p["scenes"] = [sc]
        models.retime(p)
        mcompile.compile_project(p)   # the renderers' input still compiles

    def test_old_vanish_recipe_untouched(self):
        sc = scene()
        recipes.set_recipe(sc, "vanish_horizon", {"text": "Tak pernah tiba", "kind": "steam"})
        recipes.apply_scene(sc)
        self.assertEqual(sc["camera"]["style"], "manual_vanish_horizon")
        self.assertNotIn("vanish", sc)
        ids = {l["id"] for l in sc["layers"]}
        self.assertFalse(ids & {"ship_hull", "ship_light_1", "ship_wake"} or any(i.startswith("vx_") for i in ids))


class NarrationWordsTest(unittest.TestCase):
    def test_apply_keeps_word_times_and_recipe_locks_to_them(self):
        from tests.helpers import temp_projects_dir
        from tests.test_autofix import synced
        from tests.test_recipes import DATA
        temp_projects_dir()
        p, _ = synced(DATA)
        sc = p["scenes"][-1]
        ch = sc["subtitles"]["chunks"]
        self.assertTrue(all(c.get("words") for c in ch))
        self.assertEqual(sum(len(c["words"]) for c in ch), len(sc["narration"].split()))
        self.assertEqual(ch[0]["words"][0]["at"], 0.0)
        recipes.set_recipe(sc, "vanish_json", {"spec": "fog_swallow"})
        recipes.apply_scene(sc)
        want = vanish.word_time(ch, "tidak pernah")
        self.assertIsNotNone(want)
        self.assertEqual(sc["vanish"]["cues"]["vanish_word"], "tidak pernah")
        # on the word, or held until VANISH_FLOOR of the scene when the word comes early (never before the word)
        vs = sc["vanish"]["timing"]["vanish"][0]
        self.assertLess(abs(vs - max(want, vanish.VANISH_FLOOR * sc["duration"])), 0.05)


WARATAH = [("Juli 1909. Kapal uap baru Waratah berlayar di lepas pantai Afrika Selatan, lalu lenyap tanpa jejak.", "fact"),
           ("Kapal ini tidak punya radio. Esok paginya, kapal lain bertukar sinyal lampu dengannya.", "fact"),
           ("Sidang menduga kapal itu terbalik dihantam badai besar.", "theory"),
           ("Tak satu pun dari 211 orang itu ditemukan. Di mana Waratah kini beristirahat?", "question")]


def story(lines=WARATAH, pid="ss-waratah"):
    p = models.new_project("SS Waratah")
    p["id"] = pid
    p["scenes"] = [models.new_scene(i + 1, t, v, 8.0) for i, (t, v) in enumerate(lines)]
    return p


class StoryFactsTest(unittest.TestCase):
    def test_whole_story_decides_ship_weather_radio(self):
        p = story()
        f = vanish.story_facts(p)
        self.assertEqual((f["kind"], f["weather"], f["radio"], f["key"]), ("steam", "storm", False, "ss-waratah"))
        last = p["scenes"][-1]   # says nothing about the ship: alone it was drawn as a calm sailing ship
        self.assertEqual(vanish.facts_of({}, last, {}), {"kind": "sail", "weather": "calm", "radio": False})
        last["story"] = f
        self.assertEqual(vanish.facts_of({}, last, {}), {"kind": "steam", "weather": "storm", "radio": False})

    def test_scene_words_and_params_win_over_story(self):
        sc = models.new_scene(1, "Kapal layar itu masuk kabut, lalu pesan radio terakhir terputus.", "question", 8.0)
        sc["story"] = {"kind": "steam", "weather": "storm", "radio": False, "key": "x"}
        self.assertEqual(vanish.facts_of({}, sc, {}), {"kind": "sail", "weather": "fog", "radio": True})
        self.assertEqual(vanish.facts_of({}, sc, {"kind": "steam", "weather": "calm", "radio": "false"}),
                         {"kind": "steam", "weather": "calm", "radio": False})

    def test_a_later_year_in_the_scene_does_not_make_a_steamer(self):
        p = story([("Desember 1872, kapal layar itu berangkat.", "fact"), ("Tahun 1999, sebuah tim menyelam mencarinya.", "question")])
        sc = p["scenes"][-1]
        sc["story"] = vanish.story_facts(p)
        self.assertEqual(vanish.facts_of({}, sc, {})["kind"], "sail")

    def test_negated_words_do_not_count(self):
        f = vanish.story_facts(story([("Malam itu tanpa badai dan tidak ada kabut. Kapal itu lenyap.", "fact")]))
        self.assertIsNone(f["weather"])
        self.assertIsNone(f["radio"])

    def test_seed_differs_per_video_not_per_scene_id(self):
        a, b = scene(), scene()
        a["story"], b["story"] = {"key": "ss-waratah"}, {"key": "baychimo"}
        ra, rb = built("auto", {"kind": "steam"}, a)["vanish"], built("auto", {"kind": "steam"}, b)["vanish"]
        self.assertEqual((ra["seed"], rb["seed"]), ("ss-waratah", "baychimo"))
        picks = {tuple(built("auto", {"kind": "steam"}, dict(scene(), story={"key": "v%d" % k}))["vanish"]["variants"].values())
                 for k in range(12)}
        self.assertGreater(len(picks), 3)
        self.assertEqual(built("auto", {"kind": "steam", "seed": 7}, a)["vanish"]["seed"], "7")   # an explicit seed still wins

    def test_apply_project_stores_story_on_vanish_scene(self):
        p = story()
        sc = p["scenes"][-1]
        recipes.set_recipe(sc, "vanish_json", {"spec": "auto"})
        models.retime(p)
        recipes.apply_project(p)
        sc = next(s for s in p["scenes"] if (s.get("recipe") or {}).get("id") == "vanish_json")
        self.assertEqual(sc["vanish"]["facts"], {"kind": "steam", "weather": "storm", "radio": False})
        self.assertEqual(sc["vanish"]["seed"], "ss-waratah")


class BeatsFitTest(unittest.TestCase):
    def test_vanish_and_aftermath_follow_their_danger(self):
        lib = vanish.library_data()
        for weather in ("calm", "fog", "storm"):
            for k in range(40):
                v = built("auto", {"kind": "steam", "weather": weather, "seed": k})["vanish"]["variants"]
                for beat, prev in (("vanish", "danger"), ("aftermath", "vanish")):
                    after = lib["beats"][beat][v[beat]].get("after")
                    if after:
                        self.assertIn(v[prev], after, (weather, k, v))

    def test_explicit_variant_ignores_after(self):
        sc = built("auto", {"kind": "steam", "weather": "calm", "seed": 1})
        spec = vanish.load_spec("auto")
        spec["beats"]["danger"]["variant"] = "lights_flicker"
        spec["beats"]["vanish"]["variant"] = "fog_swallow"
        vanish.build(sc, spec, {"kind": "steam"})
        self.assertEqual(sc["vanish"]["variants"]["vanish"], "fog_swallow")

    def test_library_rejects_unknown_after(self):
        lib = copy.deepcopy(vanish.library_data())
        lib["beats"]["vanish"]["fog_swallow"]["after"] = ["no_such_danger"]
        self.assertIn("no_such_danger", " ".join(vanish.validate_library(lib)))


class PacingTest(unittest.TestCase):
    def long_scene(self, first):
        """10.85 s question scene whose first words are `first` (the vanish word early, as in the audit)."""
        sc = models.new_scene(1, "", "question", 10.85, "open_ending")
        ph = [first, "Tak satu pun dari mereka ditemukan.", "Ke mana kapal itu pergi?"]
        sc["narration"] = " ".join(ph)
        t, ch = 0.3, []
        for x in ph:
            ch.append({"text": x, "start": round(t, 3), "end": round(t + 0.38 * len(x.split()), 3)})
            t = ch[-1]["end"] + 0.3
        sc["subtitles"].update({"auto": False, "chunks": ch})
        return sc

    def test_early_word_does_not_leave_a_long_still_tail(self):
        for spec in ("fog_swallow", "lights_out", "storm_wave", "auto"):
            sc = built(spec, {"kind": "steam"}, self.long_scene("Lenyap begitu saja di laut malam."))
            T, D = sc["vanish"]["timing"], 10.85
            self.assertGreaterEqual(T["vanish"][0], vanish.VANISH_FLOOR * D - 1e-6, spec)
            self.assertLessEqual(T["aftermath"][1] - T["aftermath"][0], max(vanish.TAIL_MIN, vanish.TAIL_RATIO * D) + 0.01, spec)
            self.assertGreaterEqual(T["aftermath"][1] - T["aftermath"][0], 1.2, spec)
            self.assertLessEqual(T["vanish"][1] - T["vanish"][0], 4.0 + 1e-6, spec)
            self.assertEqual(errors(sc), [], spec)
            self.assertNotIn("V04", {i["code"] for i in vanish.check(sc)}, spec)   # held later on purpose: no warning

    def test_late_word_still_on_the_word(self):
        sc = built("fog_swallow", {"kind": "steam"}, self.long_scene("Kapal itu berlayar pelan di laut malam."))
        ch = sc["subtitles"]["chunks"]
        want = vanish.word_time(ch, "ditemukan")
        self.assertIsNotNone(want)
        sc = built("fog_swallow", {"kind": "steam", "cue_vanish": "ditemukan"}, self.long_scene("Kapal itu berlayar pelan di laut malam."))
        self.assertLess(abs(sc["vanish"]["timing"]["vanish"][0] - want), 0.05)


if __name__ == "__main__":
    unittest.main()
