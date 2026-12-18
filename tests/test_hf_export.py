"""HyperFrames export: beats are pinned to the narration (cue word -> seconds a -> b) and radio/phone scenes get a call effect."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from mha import audio, hf_export, models, recipes
from tests.test_vanish_json import scene as vanish_scene


def scene(text, chunks, dur=8.0, **kw):
    sc = models.new_scene(1, narration=text, validity="fact", duration=dur)
    sc["subtitles"]["chunks"] = [{"text": t, "start": a, "end": b} for t, a, b in chunks]
    sc.update(kw)
    return sc


class HfExportTest(unittest.TestCase):
    def test_cue_time_and_pinned_beats(self):
        sc = scene("Kapal berangkat. Lalu pesan radio datang.", [("Kapal berangkat.", 0.3, 2.0), ("Lalu pesan radio datang.", 2.4, 5.0)],
                   beats=[{"type": "flash", "cue": "radio"}, {"type": "label", "cue": "berangkat", "for": 3, "text": "x"}])
        spec, _sfx, _amb = hf_export.scene_spec({}, sc, 0, tempfile.mkdtemp())
        pinned = [b for b in spec["beats"] if b["type"] in ("flash", "label")]
        self.assertEqual((pinned[0]["t0"], pinned[1]["t0"], pinned[1]["t1"]), (2.45, 0.35, 3.35))

    def test_call_detected(self):
        sc = scene("Datang pesan radio terakhir.", [("Datang pesan radio terakhir.", 0.3, 3.0)])
        self.assertEqual(hf_export._find_call(sc), ("radio", "radio"))
        self.assertEqual(hf_export._find_call(scene("Kapal berlayar.", [("Kapal berlayar.", 0.3, 2.0)])), (None, None))



class CaptionBandTest(unittest.TestCase):
    """Labels and people never sit on the captions; stacked labels never land in the caption band."""

    def spec(self, beats):
        sc = scene("Kapal itu ternyata kapal lain.", [("Kapal itu ternyata kapal lain.", 0.3, 4.0)], beats=beats)
        return hf_export.scene_spec({}, sc, 0, tempfile.mkdtemp())[0]["beats"]

    def test_label_in_caption_band_moves_up(self):
        lab = [b for b in self.spec([{"type": "label", "t0": 0.5, "text": "Ternyata: Nailsea Meadow", "y": 0.82}]) if b["type"] == "label"]
        self.assertFalse(hf_export._in_band(lab[0]["y"]))
        self.assertGreater(lab[0]["y"], 1200)   # still low in the frame, just above the captions

    def test_label_elsewhere_untouched(self):
        lab = [b for b in self.spec([{"type": "label", "t0": 0.5, "text": "x", "y": 780}]) if b["type"] == "label"]
        self.assertEqual(lab[0]["y"], 780)

    def test_stacked_labels_go_up_not_into_captions(self):
        beats = [{"type": "label", "t0": 0.5, "text": "a", "y": 1320}, {"type": "label", "t0": 0.6, "text": "b", "y": 1320}]
        lab = sorted((b["y"] for b in self.spec(beats) if b["type"] == "label"))
        self.assertGreaterEqual(lab[1] - lab[0], 78)
        self.assertFalse(any(hf_export._in_band(y) for y in lab))

    def test_people_feet_above_captions(self):
        ppl = [b for b in self.spec([{"type": "people", "t0": 0.5, "n": 6, "y": 1360, "scale": 1}]) if b["type"] == "people"][0]
        self.assertLessEqual(ppl["y"] + 66 * ppl["scale"], hf_export.CAP_BAND[0])


class FitTextTest(unittest.TestCase):
    def test_long_title_shrinks_short_one_stays(self):
        sc = models.new_scene(1, narration="x", validity="fact", duration=4.0)
        long_t = recipes.text("title", "AMELIA EARHART: SINYAL TERAKHIR DI ATAS PASIFIK", 0.5, 0.105, 0.074, font="serif", tracking=0.06)
        short_t = recipes.text("sub", "Pasifik, 1937", 0.5, 0.16, 0.03)
        sc["layers"] = [long_t, short_t]
        recipes.fit_texts(sc)
        self.assertLess(long_t["size"], 0.074)
        self.assertLessEqual(recipes.text_width(long_t) / 1080, 1 - 0.07 + 1e-3)
        self.assertEqual(short_t["size"], 0.03)


def vanish_project(rid="vanish_json", n=2):
    """n scenes, the last one a ship-vanish recipe scene, built as apply_project builds it."""
    p = models.new_project("Uji klip")
    p["scenes"] = [scene("Kapal uap itu berangkat tahun 1909.", [("Kapal uap itu berangkat tahun 1909.", 0.3, 3.0)], dur=4.0)
                   for _ in range(n - 1)] + [vanish_scene()]
    for k, s in enumerate(p["scenes"]):
        s["id"] = "sc_%02d" % (k + 1)
    recipes.set_recipe(p["scenes"][-1], rid, {"spec": "storm_wave", "text": "Tak pernah tiba"} if rid == "vanish_json" else {"text": "Tak pernah tiba"})
    models.retime(p)
    recipes.apply_project(p)
    return p


def fake_render(q, out, hold):
    with open(out, "w") as f:
        json.dump({"scenes": [s["id"] for s in q["scenes"]], "hold": hold}, f)


class VanishClipTest(unittest.TestCase):
    """The ship-vanish shot is drawn only by the Python engine: HyperFrames plays it as a clip, not an empty night."""

    def test_vanish_scenes_become_a_clip(self):
        for rid in hf_export.CLIP_RECIPES:
            p = vanish_project(rid)
            hf = tempfile.mkdtemp()
            sc = p["scenes"][-1]
            with mock.patch.object(hf_export, "_render_clip", side_effect=fake_render) as r:
                spec, sfx, _ = hf_export.scene_spec(p, sc, len(p["scenes"]) - 1, hf)
                hf_export.scene_spec(p, sc, len(p["scenes"]) - 1, hf)   # same scene again: cached, not re-rendered
            self.assertEqual(r.call_count, 1, rid)
            self.assertEqual(spec["bg"]["t"], "video", rid)
            self.assertTrue(spec["bg"]["src"].startswith("assets/clips/%s_" % sc["id"]), rid)
            with open(os.path.join(hf, spec["bg"]["src"])) as f:
                self.assertEqual(json.load(f), {"scenes": [sc["id"]], "hold": 0.0})   # the last scene: nothing wipes over it
            self.assertEqual(spec["bg"]["dur"], round(sc["duration"], 2))
            self.assertEqual(sorted(x[0] for x in sfx if x[0] != "reverse_swell"),
                             sorted(x["sound_id"] for x in sc.get("sound_effects") or []), rid)
            html = hf_export._composition(spec, "s02", "")
            self.assertIn('<video id="clip_s02" src="%s" data-start="0"' % spec["bg"]["src"], html)
            self.assertIn("muted", html)

    def test_clip_holds_for_the_next_scene_and_changes_with_the_scene(self):
        p = vanish_project()
        p["scenes"] = p["scenes"][::-1]   # the vanish scene first: the next scene wipes over it
        hf = tempfile.mkdtemp()
        with mock.patch.object(hf_export, "_render_clip", side_effect=fake_render) as r:
            spec, _, _ = hf_export.scene_spec(p, p["scenes"][0], 0, hf)
            self.assertEqual(spec["bg"]["dur"], round(p["scenes"][0]["duration"] + hf_export.OVERLAP, 2))
            p["scenes"][0]["layers"][0]["opacity"] = 0.5
            spec2, _, _ = hf_export.scene_spec(p, p["scenes"][0], 0, hf)
        self.assertEqual(r.call_count, 2)
        self.assertNotEqual(spec["bg"]["src"], spec2["bg"]["src"])

    def test_other_scenes_untouched(self):
        p = vanish_project()
        with mock.patch.object(hf_export, "_render_clip", side_effect=fake_render) as r:
            spec, _, _ = hf_export.scene_spec(p, p["scenes"][0], 0, tempfile.mkdtemp())
        self.assertEqual(r.call_count, 0)
        self.assertNotEqual(spec["bg"]["t"], "video")
        self.assertNotIn("<video", hf_export._composition(spec, "s01", ""))

    @unittest.skipUnless(shutil.which(audio._ffmpeg()) or os.path.exists(audio._ffmpeg()), "ffmpeg not installed")
    def test_real_clip_render(self):
        p = vanish_project()
        p["settings"].update(width=216, height=384)   # small: the test checks length and captions, not looks
        hf = tempfile.mkdtemp()
        p["scenes"] = p["scenes"][::-1]
        spec, _, _ = hf_export.scene_spec(p, p["scenes"][0], 0, hf)
        out = os.path.join(hf, spec["bg"]["src"])
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height", "-of", "json", out],
                               capture_output=True, text=True, check=True)
        info = json.loads(probe.stdout)
        self.assertEqual([s["codec_type"] for s in info["streams"]], ["video"])   # silent: the mix carries the sound
        self.assertAlmostEqual(float(info["format"]["duration"]), spec["bg"]["dur"], delta=0.1)


if __name__ == "__main__":
    unittest.main()


class ImagePromptTest(unittest.TestCase):
    def project(self):
        p = models.new_project("SS Waratah: kapal uap yang lenyap")
        p["visual_bible"] = "The steamship SS Waratah, black hull, single tall funnel; 2D layered documentary illustration, 1909."
        sc = models.new_scene(1, narration="Kapal uap Waratah berangkat dari Durban tahun 1909.", validity="fact")
        p["scenes"] = [sc]
        return p, sc

    def test_order_period_frame_and_no_style_clash(self):
        from mha import scene_images
        p, sc = self.project()
        sc["image_prompt"] = "Medium shot of the SS Waratah ship in a storm, documentary, 1909, 2D layered illustration, documentary"
        out = scene_images._prompt(p, sc)
        self.assertTrue(out.startswith("Medium shot of the SS Waratah"))
        self.assertEqual(out.lower().count("documentary"), 1)
        self.assertNotIn("layered", out.lower())
        self.assertIn("Period-accurate for 1909", out)
        self.assertIn("coal-fired steamship", out)
        self.assertIn("bottom fifth", out)

    def test_scene_year_wins_and_thumb_framing(self):
        from mha import scene_images
        p, sc = self.project()
        sc["image_prompt"] = "A diver in 1990s gear along a rusted hull on the seabed"
        out = scene_images._prompt(p, sc)
        self.assertNotIn("Period-accurate", out)   # a 1999 dive is not drawn as 1909
        self.assertIn("top third plain", scene_images._prompt(p, {"image_prompt": "The ship in a storm wave"}, kind="thumb"))

    def test_text_in_image_warned(self):
        from mha import llm_io
        self.assertTrue(llm_io.TEXT_IN_IMAGE.search("logbook open, last handwritten entry dated 25 November"))
        self.assertFalse(llm_io.TEXT_IN_IMAGE.search("an empty deck at last light"))
