"""Image gateway: GPT Image 2.6 Sunburst (with the earlier picture as `image`) once, Muse Image straight away when it fails."""
import unittest
from unittest import mock

from mha import ai_images


def png(color=(90, 80, 70), size=(64, 96)):
    import io
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "PNG")
    return b.getvalue()


class FetchTest(unittest.TestCase):
    def test_sunburst_first_with_reference(self):
        calls = []
        img = png()
        with mock.patch.object(ai_images, "_post_sse", lambda b: calls.append(b) or img):
            self.assertEqual(ai_images.fetch("p", "data:image/jpeg;base64,xx"), (img, "sunburst"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["image"], "data:image/jpeg;base64,xx")
        self.assertEqual(calls[0]["model"], "cx/gpt-image-2.6-sunburst")
        for k, v in {"n": 1, "size": "auto", "quality": "auto", "background": "auto", "image_detail": "high", "output_format": "png",
                     "watermark": True, "prompt_extend": True}.items():
            self.assertEqual(calls[0][k], v, k)

    def _run(self, gpt):
        """GPT answers with `gpt` (bytes, or an exception to raise); Muse answers with a good picture."""
        calls, img = [], png((10, 20, 30))

        def post(b):
            calls.append(b)
            if b["model"] == ai_images.IMG_MODEL:
                if isinstance(gpt, Exception):
                    raise gpt
                return gpt
            return img
        with mock.patch.object(ai_images, "_post_sse", post):
            out = ai_images.fetch("p", "data:x")
        return out, calls, img

    def test_falls_back_to_muse_image_straight_away(self):
        out, calls, img = self._run(ai_images.ImageError("quota"))
        self.assertEqual(out, (img, "muse"))
        self.assertEqual(len(calls), 2)   # one GPT call, then Muse: no second GPT try
        self.assertEqual(calls[1], {"model": "muse-web/muse-image", "prompt": "p", "n": 1, "size": "auto"})
        self.assertIn("quota", ai_images.LAST["fallback_reason"])

    def test_broken_gpt_picture_falls_back(self):
        out, calls, _ = self._run(b"not a picture")
        self.assertEqual(out[1], "muse")
        self.assertEqual(len(calls), 2)

    def test_any_gpt_error_falls_back(self):
        out, calls, _ = self._run(KeyError("imeiji_api_key"))
        self.assertEqual(out[1], "muse")

    def test_both_fail_raises_with_both_reasons(self):
        def post(b):
            raise ai_images.ImageError("gpt down" if b["model"] == ai_images.IMG_MODEL else "muse down")
        with mock.patch.object(ai_images, "_post_sse", post):
            with self.assertRaises(ai_images.ImageError) as cm:
                ai_images.fetch("p")
        self.assertIn("gpt down", str(cm.exception))
        self.assertIn("muse down", str(cm.exception))

    def test_generate_logs_provider_and_reason(self):
        import json
        import os
        import tempfile
        d = tempfile.mkdtemp()

        def post(b):
            if b["model"] == ai_images.IMG_MODEL:
                raise ai_images.ImageError("timeout")
            return png()
        with mock.patch.object(ai_images, "OUT", d), mock.patch.object(ai_images, "_post_sse", post), mock.patch('builtins.print') as log:
            r = ai_images.generate("uji_scene", "a ship at night")
        log.assert_called_once_with('gambar uji_scene: Muse Image (GPT gagal: timeout)', flush=True)
        self.assertEqual(r["mode"], "muse")
        self.assertIn("timeout", r["fallback_reason"])
        man = json.load(open(os.path.join(d, "manifest.json")))
        self.assertIn("muse-web/muse-image", man["uji_scene"]["provider"])
        self.assertIn("timeout", man["uji_scene"]["fallback_reason"])

    def test_bad_sse_line_is_an_image_error(self):
        with self.assertRaises(ai_images.ImageError):
            ai_images._b64_image('data: {"data": [{"b64_json": "x"}]  broken')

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
