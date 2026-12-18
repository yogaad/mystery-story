"""Dec 18 fixes for the published Patriot Short: full-bleed pictures, a transition and a sound on every scene, no
"Ilustrasi" wording on screen, and no silent placeholder for a picture that was never made."""
import os
import unittest

from mha import autofix, compile as comp, models, render, scene_images, validator
from tests.helpers import temp_projects_dir


def project(n=5, dur=5.0):
    p = models.new_project("alir")
    p["scenes"] = [models.new_scene(i + 1, narration="Kapal itu hilang di laut.", duration=dur) for i in range(n)]
    for sc in p["scenes"]:
        sc["sound_effects"] = []
        sc["transition_in"] = {"type": "cut", "duration": 0.0}
    models.retime(p)
    return p


class FlowTest(unittest.TestCase):
    def test_every_change_soft_and_every_scene_heard(self):
        p = project()
        autofix.ensure_flow(p)
        tr = [s["transition_in"] for s in p["scenes"]]
        self.assertEqual(tr[0]["type"], "cut")
        types = [t["type"] for t in tr[1:]]
        self.assertTrue(all(t in autofix.SOFT_POOL or t == "page_turn" for t in types), types)
        self.assertTrue(all(a != b for a, b in zip(types, types[1:])), types)
        self.assertTrue(all(0.35 <= t["duration"] <= 0.6 for t in tr[1:]))
        for i, sc in enumerate(p["scenes"]):
            self.assertTrue(sc["sound_effects"], sc["id"])
            if i + 1 < len(p["scenes"]):   # the swell peaks on the next change
                sw = [x for x in sc["sound_effects"] if x["sound_id"] == "reverse_swell"]
                self.assertEqual(len(sw), 1)
                self.assertAlmostEqual(sw[0]["start"] + autofix.SWELL_PEAK, 5.0 + p["scenes"][i + 1]["transition_in"]["duration"] / 2, 2)
        codes = [i["code"] for i in validator.validate(p)["issues"]]
        self.assertFalse({"TR01", "TR02", "AUD07"} & set(codes), codes)

    def test_idempotent(self):
        p = project()
        autofix.ensure_flow(p)
        first = [(s["transition_in"], list(s["sound_effects"])) for s in p["scenes"]]
        autofix.ensure_flow(p)
        self.assertEqual(first, [(s["transition_in"], s["sound_effects"]) for s in p["scenes"]])

    def test_short_scenes_keep_short_transitions(self):
        p = project(3, 1.0)
        autofix.ensure_flow(p)
        self.assertTrue(all(s["transition_in"]["duration"] <= 0.25 for s in p["scenes"][1:]))

    def test_frozen_camera_breathes(self):
        p = project(2)
        p["scenes"][1]["camera"] = {"preset": None, "style": "manual_x", "keyframes": [], "motions": []}
        autofix.ensure_flow(p)
        self.assertTrue(p["scenes"][1]["camera"]["motions"])


class LabelTest(unittest.TestCase):
    def test_illustration_wording_removed(self):
        sc = models.new_scene(1, duration=4.0)
        def t(i, txt):
            l = models.new_layer(i, "overlay", None, type="text")
            l["text"] = txt
            return l
        sc["layers"] = [t("lbl_illus", "ILUSTRASI · bukan arsip asli"), models.new_layer("bg_lbl_illus", "overlay", "x.png"),
                        t("lbl_ai_x", "Ilustrasi AI"), t("lbl_osm", "Peta: © kontributor OpenStreetMap (ODbL) · ilustrasi dugaan"),
                        t("validity_label", "MITOS / FIKSI"), t("th", "TEORI · BELUM TERBUKTI"), t("other", "Rute ilustrasi")]
        comp.compile_scene(sc)
        left = {l["id"]: l.get("text") for l in sc["layers"]}
        self.assertEqual(set(left), {"lbl_osm", "validity_label", "th"})
        self.assertEqual(left["lbl_osm"], "Peta: © kontributor OpenStreetMap (ODbL)")


class MissingPictureTest(unittest.TestCase):
    def test_failed_picture_blocks_render(self):
        temp_projects_dir()
        p = project(2)
        sc = p["scenes"][1]
        sc["image_prompt"] = "a schooner in fog, 1812"
        sc["image"] = {"source": "failed", "error": "gateway 502"}
        self.assertEqual(scene_images.missing_pictures(p), [(1, "gateway 502")])
        self.assertIn("IMG01", [i["code"] for i in validator.validate(p)["issues"] if i["severity"] == "error"])
        with self.assertRaises(RuntimeError):
            render.render(p, os.path.join(os.environ.get("TMPDIR", "/tmp"), "never.mp4"), with_audio=False)

    def test_missing_layer_file_listed(self):
        p = project(1)
        p["scenes"][0]["layers"].append(models.new_layer("ai_gone", "overlay", "scenes/collage/does_not_exist_full.png"))
        self.assertTrue(any("does_not_exist" in why for _, why in render.missing_assets(p)))



class FrameFitTest(unittest.TestCase):
    def test_short_full_picture_is_cover_fitted(self):
        import tempfile
        from PIL import Image
        from mha import ai_images
        f = os.path.join(tempfile.mkdtemp(), "x_full.png")
        Image.new("RGB", (1080, 1620), (200, 10, 10)).save(f)
        self.assertTrue(ai_images.fit_frame(f))
        with Image.open(f) as im:
            self.assertEqual(im.size, (1080, 1920))
            self.assertEqual(im.getpixel((540, 5))[:3], (200, 10, 10))   # picture to the very edge, no band
        self.assertFalse(ai_images.fit_frame(f))


if __name__ == "__main__":
    unittest.main()


class SceneFallbackTest(unittest.TestCase):
    """Scene pictures: GPT once, Muse when it fails, scene marked failed (render refuses) only when both fail."""

    def _project(self):
        return {"id": "uji_fb", "title": "x", "scenes": [{"id": "s1", "layers": [], "image_prompt": "a ship", "picture": True,
                                                         "duration": 4}]}

    def test_one_round_only(self):
        from unittest import mock
        from mha import ai_images, scene_images
        calls = []

        def post(b):
            calls.append(b["model"])
            raise ai_images.ImageError("down")
        p = self._project()
        with mock.patch.object(ai_images, "_post_sse", post), mock.patch.object(scene_images, "_prev_ref", lambda *a: None):
            with self.assertRaises(ai_images.ImageError):
                scene_images._generate(p, p["scenes"][0], 0, None)
        self.assertEqual(calls, [ai_images.IMG_MODEL, ai_images.FALLBACK_MODEL])

    def test_scene_records_muse(self):
        from mha import scene_images
        img = scene_images._ai_image({"name": "n", "provider": "muse-web/muse-image (muse)", "mode": "muse", "fallback_reason": "quota"})
        self.assertEqual((img["by"], img["fallback_reason"]), ("muse", "quota"))
