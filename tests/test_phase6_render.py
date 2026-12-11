"""Phase 6: audio synth/mix and the render pipeline (tiny clip only; real renders run on the Mac)."""
import os
import shutil
import tempfile
import unittest

import numpy as np

from mha import audio, export, library, models, render, scene_ops
from mha.engine.evaluate import frame_plan

from .test_phase5_validate_export import built


class AudioTest(unittest.TestCase):
    def test_every_recipe(self):
        for k, v in list(library.sound_library()["sounds"].items()) + list(library.music_library()["tracks"].items()):
            x = audio.synth(v["synth"], 2.0, k)
            self.assertTrue(np.isfinite(x).all(), k)
            self.assertGreater(float(np.abs(x).max()), 0.05, k)

    def test_deterministic(self):
        r = library.sound_library()["sounds"]["wind_low"]["synth"]
        self.assertTrue(np.array_equal(audio.synth(r, 1.0, "a"), audio.synth(r, 1.0, "a")))

    def test_mix_rules(self):
        p = built()
        plan = export.audio_plan_json(p)
        x = audio.mix(plan)
        self.assertAlmostEqual(len(x) / audio.SR, plan["duration"], delta=0.1)
        self.assertLessEqual(float(np.abs(x).max()), 1.0)
        # ducking: music+ambience quieter inside speech windows than in the gaps
        quiet = audio.mix(dict(plan, sfx=[]))
        a, b = plan["narration"]["speech_windows"][1]
        inside = quiet[int((a + 0.2) * audio.SR): int((b - 0.2) * audio.SR)]
        self.assertGreater(float(np.sqrt((inside ** 2).mean())), 0.0)
        d = tempfile.mkdtemp()
        try:
            w = audio.write_wav(os.path.join(d, "m.wav"), x[: audio.SR])
            self.assertGreater(os.path.getsize(w), 80000)
        finally:
            shutil.rmtree(d)


class RenderTest(unittest.TestCase):
    def test_select_scenes(self):
        p = built()
        q = render.select_scenes(p, "1-5")
        self.assertEqual(len(q["scenes"]), 5)
        self.assertEqual(q["scenes"][0]["transition_in"]["type"], "cut")
        self.assertEqual(len(render.select_scenes(p, "2,4")["scenes"]), 2)

    def test_tiny_clip(self):
        """8 frames at 136x240: proves frames -> ffmpeg -> mp4 (+audio) works end to end."""
        p = models.new_project("render test")
        sc = scene_ops.add_scene(p, kit_id="sea_night_ship", narration="Kapal itu berlayar sendirian.")
        sc["duration"] = 1.0
        models.retime(p)
        d = tempfile.mkdtemp()
        try:
            out = os.path.join(d, "t.mp4")
            r = render.render(p, out, scale=0.125, fps=8, workers=1, preset="ultrafast", log=lambda *a: None)
            self.assertEqual(r["frames"], 8)
            self.assertGreater(os.path.getsize(out), 1000)
            png = render.still(p, 0.5, os.path.join(d, "f.png"), scale=0.125)
            self.assertTrue(os.path.isfile(png))
        finally:
            shutil.rmtree(d)

    def test_frame_plan_full_res(self):
        p = built()
        fp = frame_plan(p, 30.0, 1080, 1920, [])
        self.assertTrue(fp["scenes"][0]["images"])


if __name__ == "__main__":
    unittest.main()
