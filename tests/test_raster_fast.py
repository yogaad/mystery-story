import unittest

import numpy as np
from PIL import Image

from mha.engine import raster as R


def _op(**k):
    op = {"asset": "/tmp/_mha_fast_test.png", "w": 731.3, "x": 512.4, "y": 300.7, "rot": 0.0, "offset_x": 0.0, "offset_y": 0.0,
          "anchor": (0.5, 0.5), "reveal": 1.0, "blur": 0.0, "opacity": 1.0, "blend": "normal"}
    op.update(k)
    return op


class FastPathTest(unittest.TestCase):
    """The opaque fast path and the patch cache must draw the same pixels as the plain RGBA path."""

    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(1)
        Image.fromarray(np.dstack([rng.integers(0, 255, (400, 600, 3), dtype=np.uint8), np.full((400, 600), 255, np.uint8)]), "RGBA").save("/tmp/_mha_fast_test.png")

    def draw(self, op, fast, times=1):
        a = R.Assets()
        if not fast:
            a.opaque = lambda name: False
        for _ in range(times):
            fr = Image.new("RGBA", (1080, 1920), (20, 30, 40, 255))
            R._draw_op(fr, op, a)
        return np.asarray(fr).astype(int)

    def test_same_pixels(self):
        for op in (_op(), _op(reveal=0.6), _op(w=180.2), _op(opacity=0.5), _op(blend="multiply"), _op(rot=12.0)):
            ref = self.draw(op, False)
            self.assertEqual(np.abs(ref - self.draw(op, True)).max(), 0, op)
            self.assertEqual(np.abs(ref - self.draw(op, True, times=3)).max(), 0, op)   # second and third draws come from the cache


if __name__ == "__main__":
    unittest.main()
