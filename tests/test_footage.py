"""Footage library + automatic scene pictures: footage first, AI image only when no footage matches."""
import io
import os
import tempfile
import unittest
from unittest import mock

from PIL import Image

from mha import ai_images, footage, llm_io, models, scene_images
from tests.helpers import temp_projects_dir
from tests.test_studio import SAMPLE


def png():
    b = io.BytesIO()
    Image.new("RGB", (300, 200), (90, 80, 70)).save(b, "PNG")
    return b.getvalue()


class FootageTest(unittest.TestCase):
    def setUp(self):
        temp_projects_dir()
        d = tempfile.mkdtemp(prefix="mha_ft_")
        self._old = (footage.DIR, footage.INDEX, ai_images.OUT)
        footage.DIR, footage.INDEX = os.path.join(d, "footage"), os.path.join(d, "footage", "index.json")
        ai_images.OUT = os.path.join(d, "collage")
        self._assets = mock.patch.object(footage, "ASSETS", d)
        self._assets.start()

    def tearDown(self):
        self._assets.stop()
        footage.DIR, footage.INDEX, ai_images.OUT = self._old

    def test_add_find_and_dictionary(self):
        it = footage.add(png(), "kapal.png", "Kapal tua", "kapal & kendaraan", "Kapal, laut")
        self.assertEqual(it["tags"], ["kapal", "laut"])
        self.assertIs(footage.find(["laut"])["id"] == it["id"], True)
        self.assertIsNone(footage.find(["gurun"]))
        self.assertIn("kapal", llm_io.dictionary_digest()["footage_tags"])
        with self.assertRaises(ValueError):
            footage.add(b"not an image at all", "x.png")

    def test_import_uses_footage_else_pending_then_generates(self):
        footage.add(png(), "kapal.png", "Kapal tua", "kapal & kendaraan", "kapal")
        data = dict(SAMPLE)
        data["scenes"] = [{"scene": 1, "footage_tags": ["kapal"], "image_prompt": "a ship"},
                          {"scene": 2, "footage_tags": ["gurun"], "image_prompt": "a desert"}]
        from mha import recipes
        with mock.patch.object(recipes, "auto_recipes", lambda p, title="": []):   # plain kit scenes: this test is about pictures
            p, rep = llm_io.import_into(models.new_project("t", "t", None), data)
        self.assertEqual(p["scenes"][0]["image"]["source"], "footage")
        self.assertTrue(any(l["id"].startswith("ai_ft_") for l in p["scenes"][0]["layers"]))
        self.assertTrue(any("gurun" in w for w in rep["warnings"]))
        self.assertEqual(p["scenes"][1]["image"]["source"], "pending")

        def fake(name, prompt, provider=None, seed=1872, style=True, ref=None):
            Image.new("RGB", (1080, 900)).save(os.path.join(ai_images.OUT, name + "_card.png"))
            return {"name": name, "provider": "fake"}
        os.makedirs(ai_images.OUT, exist_ok=True)
        with mock.patch.object(ai_images, "generate", fake):
            r = scene_images.prepare(p, generate=True)
        self.assertTrue(1 <= r["generated"] <= scene_images.MAX_PICTURES - 1, r)
        srcs = [s["image"]["source"] for s in p["scenes"] if (s.get("image_prompt") or "").strip()]
        self.assertLessEqual(sum(x in ("footage", "ai") for x in srcs), scene_images.MAX_PICTURES)
        self.assertTrue(all(x in ("footage", "ai", "kit", "recipe") for x in srcs))

    def test_long_project_id_gives_each_scene_its_own_image(self):
        p = {"id": "mary-celeste-kapalnya-ditemukan-orangnya-tidak"}
        names = {scene_images.image_name(p, x) for x in ("sc_01", "sc_02", "sc_06", "sc_08", "thumb")}
        self.assertEqual(len(names), 5)  # before: all were cut to the same 40 characters and overwrote each other


if __name__ == "__main__":
    unittest.main()
