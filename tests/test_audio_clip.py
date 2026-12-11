import os
import unittest

from mha import audio


class ClipLengthTest(unittest.TestCase):
    def test_close_durations_get_exact_lengths(self):
        """Two lengths that round to the same cache key must still get their own exact sample count (mix() crashed)."""
        for d in (13.0255, 13.0265, 13.03, 2.004, 2.0049):
            x = audio.clip("low_drone_sea", d)
            self.assertEqual(len(x), int(d * audio.SR), d)


class VaryTest(unittest.TestCase):
    def test_strong_variation_changes_samples_not_sound(self):
        import tempfile
        import numpy as np
        from mha import audio, relay
        x = (0.3 * np.sin(2 * np.pi * 220 * np.arange(audio.SR) / audio.SR)).astype(np.float32)
        path = audio.write_wav(os.path.join(tempfile.mkdtemp(), "a.wav"), x)
        relay.vary_wav(path, seed=1)
        y = audio.load_file(path)
        d = np.sqrt(np.mean((y[:len(x)] - x) ** 2))
        self.assertGreater(d, 0)
        self.assertLess(d, 0.01)   # well under 1 % of full scale
