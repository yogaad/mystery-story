"""Studio flow: deep-search prompt, LLM JSON import, settings (masked keys), narration WAV + Whisper alignment,
AI image cards, storyboard sheet route."""
import base64
import io
import json
import math
import os
import struct
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import wave

from tests.helpers import temp_projects_dir

SAMPLE = {
    "format": "MHA_IMPORT_V1", "title": "Uji Kapal", "topic": "Kapal kosong", "template_id": "ship_vanished",
    "sources": [{"id": "src_1", "title": "Catatan sidang", "year": 1873, "reliability": "primer", "url": "https://example.org"}],
    "research_notes": [{"text": "Kapal ditemukan kosong.", "validity": "fact", "source_ids": ["src_1"], "beat": "hook"}],
    "script": [
        {"scene": 1, "text": "Desember 1872, sebuah kapal ditemukan kosong di tengah laut.", "validity": "fact", "source_ids": ["src_1"]},
        {"scene": 1, "text": "Layarnya masih terpasang sebagian.", "validity": "fact", "source_ids": ["src_1"]},
        {"scene": 2, "text": "Muatan alkohol hampir utuh di palka.", "validity": "fact", "source_ids": ["src_1"]},
        {"scene": 3, "text": "Ada yang bilang makanan masih hangat di meja.", "validity": "myth"},
        {"scene": 3, "text": "Itu rekaan dari cerpen fiksi tahun 1884.", "validity": "fact", "source_ids": ["src_1"]},
        {"scene": 4, "text": "Sampai hari ini tidak ada yang tahu ke mana awaknya pergi.", "validity": "question"},
    ],
    "scenes": [{"scene": 1, "kit": "no_such_kit", "camera": "cinematic_push", "on_screen_text": ["UJI"]},
               {"scene": 3, "visual_note": "koran tua"}],
    "open_questions": ["nasib awak"],
}


def synth_wav(path, spans, total, sr=16000):
    """Tone bursts at the given (start, end) spans, silence elsewhere."""
    n = int(total * sr)
    buf = bytearray()
    on = [(int(a * sr), int(b * sr)) for a, b in spans]
    k = 0
    for i in range(n):
        while k < len(on) and i >= on[k][1]:
            k += 1
        v = 0.3 * math.sin(2 * math.pi * 220 * i / sr) if k < len(on) and on[k][0] <= i < on[k][1] else 0.0
        buf += struct.pack("<h", int(v * 32767))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(buf))


def fake_words(p, gap=0.35, rate=0.36):
    """Word timings as Whisper would give them for a reading of the script, plus the chunk speech spans."""
    from mha import narration
    words, t, prev = [], 0.4, None
    for si, ci, w in narration.script_words(p):
        if prev is not None and (si, ci) != prev:
            t += gap
        prev = (si, ci)
        words.append({"word": w, "start": t, "end": t + rate - 0.04, "p": 0.9})
        t += rate
    return words, t + 0.5


class LlmIoTest(unittest.TestCase):
    def test_prompt_contains_dictionary_and_rules(self):
        from mha import llm_io
        r = llm_io.research_prompt("Mary Celeste", seconds=60)
        self.assertIn("MHA_IMPORT_V1", r["prompt"])
        self.assertIn("scene_kits", r["request"]["dictionary"])
        self.assertIn("fact", r["request"]["validity"])
        self.assertLess(len(r["prompt"]), 40000)

    def test_extract_tolerates_fences_and_slips(self):
        from mha import llm_io
        txt = "Berikut hasilnya:\n```json\n" + json.dumps(SAMPLE)[:-1] + ",}\n```\nSemoga membantu."
        self.assertEqual(llm_io.extract_json(txt)["title"], "Uji Kapal")
        with self.assertRaises(ValueError):
            llm_io.extract_json("tidak ada json")

    def test_check_and_import(self):
        temp_projects_dir()
        from mha import llm_io, models
        rep = llm_io.check(SAMPLE)
        self.assertFalse(rep["errors"])
        self.assertTrue(any("no_such_kit" in w for w in rep["warnings"]))
        p, rep = llm_io.import_into(models.new_project("x"), json.loads(json.dumps(SAMPLE)))
        self.assertEqual(len(p["scenes"]), 4)
        self.assertEqual(p["scenes"][2]["validity"], "myth")
        self.assertEqual(p["scenes"][0]["camera"]["preset"], "cinematic_push")
        self.assertTrue(any(l.get("text") == "UJI" for l in p["scenes"][0]["layers"]))
        self.assertEqual(p["scenes"][2]["staging"]["visual_note"], "koran tua")
        self.assertEqual(p["llm_import"]["open_questions"], ["nasib awak"])
        self.assertIn("Muatan alkohol", p["scenes"][1]["narration"])

    def test_check_rejects_empty_script(self):
        from mha import llm_io
        self.assertTrue(llm_io.check({"format": "MHA_IMPORT_V1", "script": []})["errors"])


class SettingsTest(unittest.TestCase):
    def setUp(self):
        from mha import settings
        self.s = settings
        self.old = (settings.DIR, settings.PATH)
        d = tempfile.mkdtemp()
        settings.DIR, settings.PATH = d, os.path.join(d, "settings.json")
        self.env = {k: os.environ.pop(k, None) for k in settings.KEYS.values()}

    def tearDown(self):
        self.s.DIR, self.s.PATH = self.old
        for k, v in self.env.items():
            if v is not None:
                os.environ[k] = v

    def test_only_known_options_are_stored(self):
        pub = self.s.update({"whisper_backend": "mlx", "bogus": 1})
        self.assertEqual(pub["whisper_backend"], "mlx")
        self.assertNotIn("bogus", pub)
        self.assertEqual(os.stat(self.s.PATH).st_mode & 0o777, 0o600)



class NarrationTest(unittest.TestCase):
    def test_whisper_status_shape(self):
        from mha import narration
        st = narration.whisper_status()
        for k in ("available", "backend", "found", "install_hint", "ffmpeg"):
            self.assertIn(k, st)
        self.assertEqual(set(st["found"]), {"mlx", "openai", "faster", "cpp"})

    def test_every_narration_gets_wave_variation(self):
        """TTS and imported recordings both pass through save_narration, which must always vary the WAV."""
        from unittest import mock
        temp_projects_dir()
        from mha import llm_io, models, narration, relay, store
        p, _ = llm_io.import_into(models.new_project("Uji Variasi"), json.loads(json.dumps(SAMPLE)))
        store.save(p)
        wav = os.path.join(tempfile.mkdtemp(), "n.wav")
        synth_wav(wav, [(0.1, 0.5)], 1.0)
        with mock.patch.object(relay, "vary_wav") as vary:
            with open(wav, "rb") as fh:
                narration.save_narration(p, fh.read(), "tts.mp3")
        vary.assert_called_once()
        self.assertTrue(vary.call_args[0][0].endswith("narasi.wav"))

    def test_align_apply_and_sync(self):
        temp_projects_dir()
        from mha import llm_io, models, narration, store
        p, _ = llm_io.import_into(models.new_project("Uji Narasi"), json.loads(json.dumps(SAMPLE)))
        store.save(p)
        words, total = fake_words(p)
        wav = os.path.join(tempfile.mkdtemp(), "n.wav")
        synth_wav(wav, [(w["start"], w["end"] + 0.04) for w in words], total)
        with open(wav, "rb") as fh:
            narration.save_narration(p, fh.read(), "n.wav")
        al = narration.align(p, words)
        self.assertGreater(al["match_ratio"], 0.95)
        res = narration.apply(p, al)
        self.assertTrue(os.path.isfile(os.path.join(store.project_dir(p["id"]), "subtitle.srt")))
        self.assertAlmostEqual(p["scenes"][-1]["end_time"], res["duration"], 2)
        sync = narration.sync_check(p)
        self.assertLessEqual(sync["max_error_s"], 0.3, sync["bad"])


class AiCardTest(unittest.TestCase):
    def test_card_layers_move(self):
        from PIL import Image
        from mha import ai_images, models, scene_ops
        card_png = os.path.join(ai_images.OUT, "uji_card.png")
        Image.new("RGB", (900, 700), (120, 90, 60)).save(card_png)
        try:
            p = models.new_project("kartu")
            scene_ops.add_scene(p, None, "open_sea_empty")
            sc = p["scenes"][0]
            scene_ops.add_ai_card(sc, "uji", 0.3, None, "pan_right")
            ids = {l["id"] for l in sc["layers"]}
            self.assertIn("ai_uji", ids)
            self.assertFalse(ids & {"lbl_ai_uji", "ai_dim_uji"}, ids)   # full screen, no "Ilustrasi AI" label (Dec 18)
            card = next(l for l in sc["layers"] if l["id"] == "ai_uji")
            self.assertEqual(card["width"], 1.0)
            self.assertTrue(card["asset"].endswith("uji_full.png"))
            scales = [k for k in card["keyframes"] if k["property"] == "scale"]
            self.assertTrue(scales and min(min(k["from"], k["to"]) for k in scales) >= 1.02)   # no edge comes into view
            scene_ops.add_ai_card(sc, "uji", 0.3, None, "zoom_in")
            self.assertEqual(sum(l["id"] == "ai_uji" for l in sc["layers"]), 1)
            sc["picture_style"] = "card"   # the tilted card only when the scene asks for it, over the same picture full-bleed
            scene_ops.add_ai_card(sc, "uji", 0.3, None, "zoom_in")
            self.assertTrue({"ai_bg_uji", "ai_dim_uji", "ai_uji"} <= {l["id"] for l in sc["layers"]})
            with self.assertRaises(FileNotFoundError):   # never a placeholder for a picture that was not made
                scene_ops.add_ai_card(sc, "belum_dibuat_xyz")
        finally:
            for suf in ("_card.png", "_full.png"):
                q = os.path.join(ai_images.OUT, "uji" + suf)
                if os.path.exists(q):
                    os.remove(q)


class StudioRoutesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp_projects_dir()
        from mha import settings
        cls.old = (settings.DIR, settings.PATH)
        d = tempfile.mkdtemp()
        settings.DIR, settings.PATH = d, os.path.join(d, "settings.json")
        from mha.server import make_server
        cls.srv = make_server(0)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        from mha import settings
        settings.DIR, settings.PATH = cls.old
        cls.srv.shutdown()

    def req(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        r = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=data, method=method,
                                   headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_flow(self):
        st, r = self.req("POST", "/api/llm/prompt", {"topic": "Mary Celeste"})
        self.assertEqual(st, 200)
        self.assertIn("MHA_IMPORT_V1", r["prompt"])
        st, r = self.req("POST", "/api/llm/check", {"text": "```json\n" + json.dumps(SAMPLE) + "\n```"})
        self.assertEqual(r["summary"]["scenes"], 4)
        st, r = self.req("POST", "/api/llm/import", {"text": json.dumps(SAMPLE)})
        self.assertEqual(st, 200, r)
        pid = r["project"]["id"]
        self.assertEqual(len(r["project"]["scenes"]), 4)
        # narration upload (base64 data URL)
        wav = os.path.join(tempfile.mkdtemp(), "n.wav")
        synth_wav(wav, [(0.5, 3.0), (3.5, 6.0)], 7.0)
        with open(wav, "rb") as fh:
            b64 = "data:audio/wav;base64," + base64.b64encode(fh.read()).decode()
        st, r = self.req("POST", "/api/projects/%s/narration" % pid, {"data": b64, "filename": "suara.wav"})
        self.assertEqual(st, 200, r)
        self.assertAlmostEqual(r["duration"], 7.0, 1)
        self.assertTrue(r["project"]["audio"]["narration"]["locked"])
        st, r = self.req("POST", "/api/projects/%s/sync_check" % pid, {})
        self.assertEqual(st, 200)
        self.assertIn("rows", r)
        st, r = self.req("GET", "/api/whisper/status")
        self.assertIn("install_hint", r)
        st, r = self.req("POST", "/api/ai/image", {"name": "x", "prompt": "a cartoon ship"})
        self.assertEqual(st, 400)
        st, r = self.req("POST", "/api/llm/import", {"text": "bukan json"})
        self.assertEqual(st, 400)


if __name__ == "__main__":
    unittest.main()


class ThumbnailTest(unittest.TestCase):
    def test_thumbnail_layers_cut_at_hold(self):
        from mha import models, scene_ops
        p = models.new_project("thumb")
        scene_ops.add_scene(p, None, "open_sea_empty")
        sc = p["scenes"][0]
        scene_ops.add_thumbnail(sc, "nope_missing", ["KAPAL UTUH,", "10 ORANG LENYAP.", "KENAPA?"], 0.3)
        th = [l for l in sc["layers"] if l["id"].startswith("thumb_")]
        self.assertEqual(len([l for l in th if l.get("type") == "text"]), 3)  # 3 CTA lines, no "Ilustrasi AI" label
        for l in th:
            off = [k for k in l["keyframes"] if k["property"] == "opacity"]
            self.assertAlmostEqual(off[0]["end"], 0.3)
        img = next(l for l in th if l["id"] == "thumb_nope_missing")
        self.assertTrue(any(k["property"] == "scale" for k in img["keyframes"]))
        scene_ops.add_thumbnail(sc, "nope_missing", ["SATU DUA TIGA EMPAT LIMA"], 0.3)
        self.assertEqual(sum(l["id"].startswith("thumb_txt") for l in sc["layers"]), 1)
