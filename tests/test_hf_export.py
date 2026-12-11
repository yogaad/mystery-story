"""HyperFrames export: beats are pinned to the narration (cue word -> seconds a -> b) and radio/phone scenes get a call effect."""
import tempfile
import unittest

from mha import hf_export, models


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


if __name__ == "__main__":
    unittest.main()
