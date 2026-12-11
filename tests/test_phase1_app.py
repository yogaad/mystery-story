import json
import threading
import unittest
import urllib.request

from tests.helpers import temp_projects_dir


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp_projects_dir()
        from mha.server import make_server
        cls.srv = make_server(0)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def req(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        r = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=data, method=method,
                                   headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(r) as resp:
            raw = resp.read()
            return json.loads(raw) if resp.headers.get("Content-Type", "").startswith("application/json") else raw

    def test_health_and_static(self):
        self.assertTrue(self.req("GET", "/api/health")["ok"])
        self.assertIn(b"Mystery History Animator", self.req("GET", "/"))
        self.assertIn(b"framePlan", self.req("GET", "/web/engine.js"))
        self.assertTrue(self.req("GET", "/assets/placeholder/ship_hull.png").startswith(b"\x89PNG"))

    def test_project_crud_and_demo(self):
        p = self.req("POST", "/api/projects", {"title": "Uji Satu", "topic": "tes"})
        self.assertEqual(p["id"], "uji-satu")
        p["topic"] = "diubah"
        saved = self.req("PUT", "/api/projects/uji-satu", p)
        self.assertEqual(saved["topic"], "diubah")
        ids = [x["id"] for x in self.req("GET", "/api/projects")["projects"]]
        self.assertIn("uji-satu", ids)
        demo = self.req("POST", "/api/demo")
        self.assertEqual(len(demo["scenes"]), 1)
        self.assertGreaterEqual(len(demo["scenes"][0]["layers"]), 14)
        self.req("DELETE", "/api/projects/uji-satu")
        ids = [x["id"] for x in self.req("GET", "/api/projects")["projects"]]
        self.assertNotIn("uji-satu", ids)

    def test_library(self):
        cams = self.req("GET", "/api/library/camera_presets")
        self.assertGreaterEqual(len(cams), 30)
        self.assertGreaterEqual(len(self.req("GET", "/api/library/animation_presets")), 50)


class RasterTest(unittest.TestCase):
    def test_demo_frames_render_and_move(self):
        import numpy as np
        from mha.demo import demo_project
        from mha.engine.evaluate import frame_plan
        from mha.engine.raster import Assets, draw_frame
        p = demo_project()
        A = Assets()
        f1 = np.asarray(draw_frame(frame_plan(p, 1.0, 180, 320), 180, 320, A), np.float32)
        f2 = np.asarray(draw_frame(frame_plan(p, 5.0, 180, 320), 180, 320, A), np.float32)
        self.assertGreater(f1.mean(), 5)
        self.assertGreater(np.abs(f1 - f2).mean(), 0.5)
        self.assertFalse(A.missing)


if __name__ == "__main__":
    unittest.main()
