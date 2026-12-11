"""Browser engine (web/engine.js via node) vs Python evaluator: same frame plan."""
import json
import os
import subprocess
import tempfile
import unittest

from mha.demo import demo_project
from mha.engine import easing, noise
from mha.engine.evaluate import frame_plan
from tests.helpers import ROOT, node_available


def compare(a, b, path="", tol=1e-6):
    if isinstance(a, dict):
        assert isinstance(b, dict), path
        for k in set(a) | set(b):
            if k == "text" and isinstance(a.get(k), str):
                assert a.get(k) == b.get(k), path + "/" + k
                continue
            assert k in a and k in b, "missing key %s at %s" % (k, path)
            compare(a[k], b[k], path + "/" + k, tol)
    elif isinstance(a, list):
        assert isinstance(b, list) and len(a) == len(b), "list len at " + path
        for i, (x, y) in enumerate(zip(a, b)):
            compare(x, y, "%s[%d]" % (path, i), tol)
    elif isinstance(a, (int, float)) and not isinstance(a, bool):
        assert isinstance(b, (int, float)), path
        assert abs(a - b) <= tol * max(1.0, abs(a)), "%s: %r vs %r" % (path, a, b)
    else:
        assert a == b, "%s: %r vs %r" % (path, a, b)


def js_plans(project, times, W, H):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(project, f)
        path = f.name
    try:
        out = subprocess.check_output(["node", os.path.join(ROOT, "tests", "node_plan.js"), path,
                                       ",".join(map(str, times)), str(W), str(H)], cwd=ROOT)
    finally:
        os.unlink(path)
    return json.loads(out)


@unittest.skipUnless(node_available(), "node not installed (parity test is for development)")
class ParityTest(unittest.TestCase):
    def test_demo_plans_identical(self):
        p = demo_project()
        times = [0, 0.37, 1.0, 2.5, 4.01, 6.66, 8.99]
        js = js_plans(p, times, 1080, 1920)
        for T, jp in zip(times, js["plans"]):
            compare(frame_plan(p, T, 1080, 1920), jp, "T=%s" % T)

    def test_easing_and_noise_identical(self):
        js = js_plans(demo_project(), [0], 10, 10)
        for name, vals in js["easing"].items():
            for t, v in zip([0, 0.1, 0.25, 0.5, 0.75, 0.9, 1], vals):
                self.assertAlmostEqual(easing.ease(name, t), v, places=9, msg=name)
        for x, (n1, f) in zip([0, 0.3, 1.7, 12.25, 99.9], js["noise"]):
            self.assertAlmostEqual(noise.noise1(x, 3), n1, places=9)
            self.assertAlmostEqual(noise.fbm(x, 11), f, places=9)


if __name__ == "__main__":
    unittest.main()
