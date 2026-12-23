import io
import json
import unittest
from unittest import mock

from mha import relay


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _sse(chunks, finish):
    lines = ["data: " + json.dumps({"choices": [{"delta": {"content": c}}]}) for c in chunks]
    lines.append("data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": finish}]}))
    lines.append("data: [DONE]")
    return _Resp("\n".join(lines).encode())


class LLMTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(relay, "key", return_value="k")
        p.start()
        self.addCleanup(p.stop)

    def test_default_cap_is_32000(self):
        sent = {}
        def fake(url, k, body, timeout):
            sent.update(body)
            return _sse(["{}"], "stop")
        with mock.patch.object(relay, "_post", fake):
            self.assertEqual(relay.llm("x"), "{}")
        self.assertEqual(sent["max_tokens"], relay.LLM_MAX_TOKENS)
        self.assertGreaterEqual(relay.LLM_MAX_TOKENS, 32000)

    def test_sends_low_effort_unless_off(self):
        sent = []
        def fake(url, k, body, timeout):
            sent.append(body)
            return _sse(["{}"], "stop")
        with mock.patch.object(relay, "_post", fake):
            with mock.patch.object(relay, "LLM_EFFORT", "low"):
                relay.llm("x")
            with mock.patch.object(relay, "LLM_EFFORT", "off"):
                relay.llm("x")
        self.assertEqual(sent[0]["reasoning_effort"], "low")
        self.assertNotIn("reasoning_effort", sent[1])

    def test_truncated_stream_raises(self):
        with mock.patch.object(relay, "_post", lambda *a: _sse(['{"a": ', '"b'], "length")):
            with self.assertRaises(relay.LLMTruncated):
                relay.llm("x")

    def test_truncated_plain_raises(self):
        body = {"choices": [{"message": {"content": "{"}, "finish_reason": "max_tokens"}]}
        with mock.patch.object(relay, "_post", lambda *a: _Resp(json.dumps(body).encode())):
            with self.assertRaises(relay.LLMTruncated):
                relay.llm("x")

    def test_no_finish_still_errors(self):
        raw = "data: " + json.dumps({"choices": [{"delta": {"content": "{"}}]})
        with mock.patch.object(relay, "_post", lambda *a: _Resp(raw.encode())):
            with self.assertRaises(RuntimeError):
                relay.llm("x")


class StudioRetryTest(unittest.TestCase):
    def test_truncated_retries_once_at_double_cap_then_stops(self):
        from mha import api_studio
        caps = []
        def fake(prompt, max_tokens=None):
            caps.append(max_tokens or relay.LLM_MAX_TOKENS)
            raise relay.LLMTruncated("cut")
        with mock.patch.object(relay, "key", return_value="k"), mock.patch.object(relay, "llm", fake), \
                mock.patch.object(api_studio, "llm_prompt", return_value={"prompt": "p"}):
            with self.assertRaises(api_studio.ApiError):
                api_studio.llm_generate(None, {})
        self.assertEqual(caps, [relay.LLM_MAX_TOKENS, 2 * relay.LLM_MAX_TOKENS])


if __name__ == "__main__":
    unittest.main()
