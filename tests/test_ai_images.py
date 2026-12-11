"""Image gateway: sunburst call (with the earlier picture as `image`) first, the plain call when it fails."""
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
        self.assertIs(calls[0]["watermark"], False)

    def test_falls_back_to_plain_call(self):
        calls = []

        def post(b):
            calls.append(b)
            if len(calls) == 1:
                raise ai_images.ImageError("boom")
            return b"png"
        with mock.patch.object(ai_images, "_post_sse", post):
            self.assertEqual(ai_images.fetch("p", "data:x"), (b"png", "plain"))
        self.assertNotIn("image", calls[1])
        self.assertEqual(calls[1]["size"], "1024x1536")


if __name__ == "__main__":
    unittest.main()
