"""One-click production: JSON + audio -> sync, recipes, max 4 pictures, thumbnail, validation, without a human step."""
import base64
import io
import os
import tempfile
import unittest
import wave
from unittest import mock

from PIL import Image

from mha import ai_images, api_studio, narration, store
from tests.helpers import temp_projects_dir
from tests.test_recipes import DATA


def wav(seconds):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(b"\0\0" * int(16000 * seconds))
    return "data:audio/wav;base64," + base64.b64encode(b.getvalue()).decode()


def words_of(script):
    out, t = [], 0.3
    for line in script:
        for w in line["text"].split():
            out.append({"word": w, "start": t, "end": t + 0.3, "p": 1.0})
            t += 0.38
        t += 0.4
    return out


class ProduceTest(unittest.TestCase):
    def setUp(self):
        temp_projects_dir()
        self._out = ai_images.OUT
        ai_images.OUT = tempfile.mkdtemp(prefix="mha_col_")

    def tearDown(self):
        ai_images.OUT = self._out

    def test_one_click_makes_a_ready_project(self):
        data = dict(DATA)
        # scenes 2,3,6 without recipe: they compete for pictures; plus 2 more plain scenes
        data["scenes"] = [dict(s) for s in DATA["scenes"]]
        for s in data["scenes"][1:6]:
            s.pop("recipe", None)
            s["image_prompt"] = "a cartoon ship in fog"
        data["visual_bible"] = "a lone brigantine with a white stripe, grey Atlantic, dusk, sepia and slate palette, documentary 1872"
        data["thumbnail"] = {"image_prompt": "lonely ship", "cta": "KAPAL UTUH. | 10 ORANG HILANG | KE MANA?"}
        made = []

        def fake(name, prompt, provider=None, seed=1872, style=True, ref=None):
            made.append((name, prompt, ref))
            for suf in (".png", "_card.png", "_full.png"):
                Image.new("RGB", (540, 960)).save(os.path.join(ai_images.OUT, name + suf))
            return {"name": name, "provider": "fake"}

        words = words_of(data["script"])
        total = words[-1]["end"] + 1.0
        with mock.patch.object(narration, "whisper_status", lambda: {"available": True, "backend": "faster"}), \
                mock.patch.object(narration, "transcribe", lambda *a, **k: words), \
                mock.patch.object(ai_images, "generate", fake), \
                mock.patch("threading.Thread", lambda target, args, daemon: type("T", (), {"start": lambda s: target(*args)})()):
            r = api_studio.produce(None, {"text": __import__("json").dumps(data), "audio": wav(total), "filename": "n.wav"})
        job = api_studio.JOBS["produce:" + r["project_id"]]
        self.assertEqual(job["state"], "done", job.get("msg"))
        res = job["result"]
        p = store.load(r["project_id"])
        cards = [s for s in p["scenes"] if (s.get("image") or {}).get("source") in ("ai", "footage")]
        self.assertLessEqual(len(cards), 4)
        self.assertGreaterEqual(len(cards), 1)
        self.assertTrue(all("cartoon" not in prompt.lower() for _, prompt, _r in made))
        self.assertTrue(made[0][2] is None and all(r for _, _p, r in made[1:]), made)   # each picture is drawn from the one before
        self.assertTrue(any(l["id"].startswith("thumb_") for l in p["scenes"][0]["layers"]), res["thumbnail"])
        self.assertTrue(res["thumbnail"].startswith("dipasang"))
        self.assertTrue(all(s["subtitles"]["auto"] is False for s in p["scenes"] if s.get("narration")))
        from mha import validator
        errs = [i["code"] for i in validator.validate(p)["issues"] if i["severity"] == "error"]
        self.assertEqual([c for c in errs if c not in ("DUR01", "WC01")], [], errs)  # short test script: length rules only
        self.assertEqual(job["done"], ["import", "audio", "sync", "images", "thumbnail", "validate"])


if __name__ == "__main__":
    unittest.main()
