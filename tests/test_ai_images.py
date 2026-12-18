"""Image gateway: GPT Image 2.6 Sunburst (with the earlier picture as `image`) first, Muse Image when it fails."""
import unittest
from unittest import mock

from mha import ai_images


class FetchTest(unittest.TestCase):
    def test_sunburst_first_with_reference(self):
        calls = []
        with mock.patch.object(ai_images, "_post_sse", lambda b: calls.append(b) or b"png"):
            self.assertEqual(ai_images.fetch("p", "data:image/jpeg;base64,xx"), (b"png", "sunburst"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["image"], "data:image/jpeg;base64,xx")
        self.assertEqual(calls[0]["model"], "cx/gpt-image-2.6-sunburst")
        for k, v in {"n": 1, "size": "auto", "quality": "auto", "background": "auto", "image_detail": "high", "output_format": "png",
                     "watermark": True, "prompt_extend": True}.items():
            self.assertEqual(calls[0][k], v, k)

    def test_falls_back_to_muse_image(self):
        calls = []

        def post(b):
            calls.append(b)
            if len(calls) == 1:
                raise ai_images.ImageError("boom")
            return b"png"
        with mock.patch.object(ai_images, "_post_sse", post):
            self.assertEqual(ai_images.fetch("p", "data:x"), (b"png", "muse"))
        self.assertEqual(calls[1], {"model": "muse-web/muse-image", "prompt": "p", "n": 1, "size": "auto"})

    def test_both_fail_raises(self):
        def post(b):
            raise ai_images.ImageError("boom")
        with mock.patch.object(ai_images, "_post_sse", post):
            with self.assertRaises(ai_images.ImageError):
                ai_images.fetch("p")

    def test_reads_json_and_sse_answers(self):
        import base64
        import json
        b = base64.b64encode(b"\x89PNGx").decode()
        self.assertEqual(ai_images._b64_image(json.dumps({"data": [{"b64_json": b}]})), b"\x89PNGx")
        self.assertEqual(ai_images._b64_image('event: done\ndata: {"data": [{"b64_json": "%s"}]}\n' % b), b"\x89PNGx")
        with self.assertRaises(ai_images.ImageError):
            ai_images._b64_image('{"error": "quota"}')


class KeyTest(unittest.TestCase):
    def test_env_then_aikeys_cli(self):
        import os
        import stat
        import tempfile
        from mha import relay
        d = tempfile.mkdtemp()
        exe = os.path.join(d, "aikeys")
        with open(exe, "w") as f:
            f.write('#!/bin/sh\n[ "$1" = get ] && [ "$2" = imeiji_api_key ] && echo sk-from-cli\n')
        os.chmod(exe, os.stat(exe).st_mode | stat.S_IEXEC)
        env = {k: v for k, v in os.environ.items() if k != "IMEIJI_API_KEY"}
        env["PATH"] = d + os.pathsep + env.get("PATH", "")
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(relay.key("imeiji_api_key"), "sk-from-cli")
            os.environ["IMEIJI_API_KEY"] = "sk-env"
            self.assertEqual(relay.key("imeiji_api_key"), "sk-env")


if __name__ == "__main__":
    unittest.main()
