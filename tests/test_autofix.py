"""A careless LLM answer (same camera everywhere, all dissolves, no recipes) still ends with 0 errors and 0 warnings
after import + Whisper sync; text rules are caught by the import check before anything is recorded."""
import copy
import unittest

from mha import autofix, llm_io, models, narration, recipes, store, validator
from tests.helpers import temp_projects_dir
from tests.test_recipes import DATA


def synced(data, wps=1.9):
    p, rep = llm_io.import_into(models.new_project("t", "t", None), copy.deepcopy(data))
    p = store.save(p)
    words, t = [], 0.4
    for sc in p["scenes"]:
        for w in (sc.get("narration") or "").split():
            words.append({"word": w, "start": t, "end": t + 0.8 / wps, "p": 1.0})
            t += 1.0 / wps
        t += 0.35
    p["audio"]["narration"] = {"file": "x.wav", "duration": t + 0.8}
    narration.apply(p, narration.align(p, words))
    recipes.apply_project(p)
    autofix.run(p)
    return p, rep


def warnings_of(p):
    return [(i["code"], i.get("scene_index"), i["message"]) for i in validator.validate(p)["issues"] if i["severity"] != "info"]


class AutofixTest(unittest.TestCase):
    def setUp(self):
        temp_projects_dir()

    def test_recipe_answer_passes(self):
        p, _ = synced(DATA)
        self.assertEqual(warnings_of(p), [])

    def test_careless_answer_passes(self):
        d = copy.deepcopy(DATA)
        d["script"].insert(5, {"scene": 5, "text": "Salah satu teori: uap alkohol membuat kapten panik dan mungkin memerintahkan semua orang pergi.",
                               "validity": "theory", "beat": "theory", "source_ids": ["src_1"]})
        d["scenes"] = [{"scene": i, "kit": k, "camera": "slow_push_in", "transition_in": "dissolve", "image_prompt": "a cartoon ship"}
                       for i, k in [(1, "sea_night_ship"), (2, "map_table_overhead"), (3, "evidence_table_overhead"), (4, "sea_night_ship"),
                                    (5, "newspaper_desk"), (6, "evidence_table_overhead"), (7, "sea_night_ship")]]
        p, rep = synced(d)
        self.assertTrue(rep["autofix"])  # cameras and transitions were changed
        self.assertEqual(warnings_of(p), [])

    def test_import_check_flags_text_rules_before_recording(self):
        d = copy.deepcopy(DATA)
        d["script"][4] = dict(d["script"][4], text="Sarapan masih hangat di meja kapten.", validity="myth")
        d["script"].append({"scene": 8, "text": "Kapten pasti panik.", "validity": "theory", "beat": "theory"})
        w = " ".join(llm_io.check(d)["warnings"])
        self.assertIn("mitos tanpa", w)
        self.assertIn("teori tanpa", w)
        self.assertIn("kata pasti", w)
        self.assertIn("scene 8 hanya 3 kata", w)


if __name__ == "__main__":
    unittest.main()
