"""LLM generate route: a missing key fails fast with a clear message (also on Linux, where the macOS `security`
tool does not exist), and a good answer goes straight through check and import. No real LLM is called."""
import json
import os
import unittest
from unittest import mock

from mha import api_extra, api_studio, library, relay
from mha.server import ApiError

from .helpers import temp_projects_dir


def answer(story):
    p = api_extra.load_story(story)
    seed = json.load(open(os.path.join(library.ROOT, "stories", story + ".json"), encoding="utf-8"))
    data = {"format": "MHA_IMPORT_V1", "title": seed["title"], "topic": seed["topic"], "template_id": seed["template_id"],
            "sources": seed["sources"], "research_notes": seed["research_notes"],
            "script": [{"scene": i + 1, "text": l["text"], "validity": l["validity"], "beat": l["beat"], "source_ids": l["source_ids"]}
                       for i, l in enumerate(p["script"]["lines"])]}
    return "Berikut jawabannya:\n```json\n" + json.dumps(data, ensure_ascii=False) + "\n```"


class LlmGenerateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp_projects_dir()
        library.clear_cache()

    def test_missing_key_without_security_tool(self):
        with mock.patch.dict(os.environ, {"IMEIJI_API_KEY": ""}), \
                mock.patch("mha.relay.subprocess.run", side_effect=FileNotFoundError("security")), \
                mock.patch("mha.relay.llm") as llm:
            with self.assertRaises(ApiError) as cm:
                api_studio.llm_generate(None, {"topic": "Kapal Cotopaxi 1925"})
        self.assertEqual(cm.exception.status, 400)
        self.assertIn("IMEIJI_API_KEY", str(cm.exception))
        self.assertNotIn("No such file", str(cm.exception))
        llm.assert_not_called()

    def test_key_from_env(self):
        with mock.patch.dict(os.environ, {"IMEIJI_API_KEY": "k"}):
            self.assertEqual(relay.key("imeiji_api_key"), "k")

    def test_generate_check_import(self):
        text = answer("cotopaxi")
        with mock.patch.dict(os.environ, {"IMEIJI_API_KEY": "k"}), mock.patch("mha.relay.llm", return_value=text) as llm:
            out = api_studio.llm_generate(None, {"topic": "Kapal Cotopaxi 1925"})
        self.assertEqual(out["text"], text)
        self.assertIn("Kapal Cotopaxi 1925", llm.call_args[0][0])
        rep = api_studio.llm_check(None, {"text": out["text"]})
        self.assertEqual(rep["errors"], [])
        self.assertEqual(rep["summary"]["scenes"], 10)
        p = api_studio.llm_import(None, {"text": out["text"]})["project"]
        self.assertEqual(len(p["scenes"]), 10)

    def test_cut_answer_is_retried_then_reported(self):
        with mock.patch.dict(os.environ, {"IMEIJI_API_KEY": "k"}), mock.patch("mha.relay.llm", return_value='{"format": "MHA') as llm:
            with self.assertRaises(ApiError) as cm:
                api_studio.llm_generate(None, {"topic": "x"})
        self.assertEqual(cm.exception.status, 502)
        self.assertEqual(llm.call_count, 3)


if __name__ == "__main__":
    unittest.main()
