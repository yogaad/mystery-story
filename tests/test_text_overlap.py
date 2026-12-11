"""TXT01: two visible texts on top of each other are flagged; stacked clear of each other, or one after the other, are not."""
import unittest

from mha import models, validator


def _scene(*texts):
    sc = models.new_scene(1, narration="x", validity="fact", duration=10.0)
    sc["layers"] = [models.new_layer("t%d" % i, "overlay", None, type="text", text=t, position=[0.5, y], size=0.044, opacity=1.0,
                                     keyframes=([{"property": "opacity", "from": 0.0, "to": 1.0, "start": s, "end": s + 0.3, "easing": "linear"}]
                                                + ([{"property": "opacity", "from": 1.0, "to": 0.0, "start": e, "end": e + 0.1, "easing": "linear"}] if e else [])))
                    for i, (t, y, s, e) in enumerate(texts)]
    return sc


def _codes(sc):
    r = validator.Report()
    validator.check_text_overlap({"scenes": [sc]}, r)
    return [i["code"] for i in r.issues]


class TextOverlap(unittest.TestCase):
    def test_overlap_flagged(self):
        self.assertEqual(_codes(_scene(("KØBENHAVN", 0.12, 1, 0), ("Pesan radio", 0.125, 2, 0))), ["TXT01"])

    def test_clear_or_sequential_not_flagged(self):
        self.assertEqual(_codes(_scene(("KØBENHAVN", 0.12, 1, 0), ("Pesan radio", 0.24, 2, 0))), [])
        self.assertEqual(_codes(_scene(("8", 0.17, 1, 2), ("20", 0.17, 2.1, 0))), [])


if __name__ == "__main__":
    unittest.main()
