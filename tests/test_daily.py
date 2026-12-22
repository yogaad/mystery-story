"""Daily pipeline (mha.daily): topic queue, plan rotation (no repeated combination), vanish-kamus variants, the gate on the
LLM answer, QC scoring, retry-once-then-hold, lock, HyperFrames render via a fake CLI, and one offline end-to-end run."""
import json
import os
import shutil
import stat
import tempfile
import unittest
from unittest import mock

from mha import ai_images, daily, daily_mock, picture_mix, store
from tests.helpers import temp_projects_dir

TOPICS = [{"slug": "a", "topic": "Kapal A", "kind": "hilang"}, {"slug": "b", "topic": "Kapal B", "kind": "hilang"},
          {"slug": "old", "topic": "Kapal lama", "kind": "hilang", "produced_before": "x"},
          {"slug": "c", "topic": "Kapal C", "kind": "ditemukan"}]
PLAN = {"hook": "orang", "opening": "ai_scene", "ending": "vanish_json", "thumb": "nama_tahun"}
TOPIC = {"slug": "patriot-1812", "topic": "Patriot", "kind": "hilang", "story": "stories/patriot-1812.json"}


def story(plan=PLAN):
    return daily_mock.story_for(plan)


class TopicTest(unittest.TestCase):
    def test_pick_skips_done_old_and_twice_held(self):
        self.assertEqual(daily.pick_topic(TOPICS, [])["slug"], "a")
        led = [{"slug": "a", "status": "draft"}]
        self.assertEqual(daily.pick_topic(TOPICS, led)["slug"], "b")
        led += [{"slug": "b", "status": "held"}]
        self.assertEqual(daily.pick_topic(TOPICS, led)["slug"], "b")   # held once: tried again
        led += [{"slug": "b", "status": "held"}]
        self.assertEqual(daily.pick_topic(TOPICS, led)["slug"], "c")   # held twice: skipped, never the old one
        led += [{"slug": "b", "status": "retry"}]
        self.assertEqual(daily.pick_topic(TOPICS, led)["slug"], "b")   # Muse/the user asked for it again
        led += [{"slug": "b", "status": "skip"}, {"slug": "c", "status": "uploaded"}]
        self.assertIsNone(daily.pick_topic(TOPICS, led))
        self.assertEqual(daily.pick_topic(TOPICS, led, "old")["slug"], "old")   # asked by name: always
        with self.assertRaises(KeyError):
            daily.pick_topic(TOPICS, led, "nope")

    def test_repo_topics_are_valid(self):
        topics = daily.load_topics(tempfile.mkdtemp())
        self.assertGreaterEqual(len([t for t in topics if not t.get("produced_before")]), 10)
        for t in topics:
            self.assertIn(t["kind"], ("hilang", "ditemukan"))
            if t.get("story"):
                self.assertTrue(os.path.isfile(os.path.join(daily.ROOT, t["story"])), t)


class PlanTest(unittest.TestCase):
    def test_thirty_days_never_repeat_a_combination_or_the_day_before(self):
        led = []
        for day in range(30):
            kind = "ditemukan" if day % 3 == 2 else "hilang"
            p = daily.choose_plan(kind, led, "d%d" % day)
            self.assertIn(p["ending"], [e for e, (_, k) in daily.ENDINGS.items() if kind in k])
            sigs = {daily.signature(e["plan"]) for e in led}
            self.assertNotIn(daily.signature(p), sigs)
            if led:
                prev = led[-1]["plan"]
                self.assertNotEqual(p["hook"], prev["hook"])
                self.assertNotEqual(p["opening"], prev["opening"])
            led.append({"slug": "s%d" % day, "status": "draft", "plan": p})
        hooks = {e["plan"]["hook"] for e in led[-5:]}
        self.assertEqual(len(hooks), 5)   # five days, five different hooks

    def test_held_videos_do_not_count_as_used(self):
        led = [{"slug": "x", "status": "held", "plan": dict(PLAN)}]
        self.assertEqual(daily.recent_plans(led), [])

    def test_vanish_combos_fit_weather_and_rotate(self):
        lib = daily.vanish.library_data()["beats"]
        for weather in ("storm", "fog", "calm"):
            combos = daily.vanish_combos(weather)
            self.assertTrue(combos, weather)
            for c in combos:
                for b, vid in c.items():
                    self.assertTrue(daily.vanish._when_ok(lib[b][vid].get("when"), {"weather": weather}), (weather, c))
                self.assertIn(c["danger"], lib["vanish"][c["vanish"]].get("after", [c["danger"]]))
        storm = daily.vanish_combos("storm")
        self.assertFalse(any(c["vanish"] == "fog_swallow" for c in storm))
        led, seen = [], []
        for i in range(4):
            c = daily.choose_vanish("storm", led, "v%d" % i)
            self.assertNotIn(c, seen)
            seen.append(c)
            led.append({"status": "draft", "plan": {"vanish": c}})
        self.assertGreater(len({c["vanish"] for c in seen}), 1)

    def test_inject_writes_spec_seed_and_weather(self):
        d = story()
        v = daily.inject_plan(d, PLAN, [], "2026-12-18-patriot")
        last = sorted(d["scenes"], key=lambda s: s["scene"])[-1]["recipe_params"]
        self.assertEqual(v["weather"], "storm")
        self.assertEqual(last["seed"], "2026-12-18-patriot")
        self.assertEqual(daily.vanish.validate_spec(last["spec"]), [])
        self.assertEqual({b: last["spec"]["beats"][b]["variant"] for b in daily.vanish.BEATS}, {k: v[k] for k in daily.vanish.BEATS})
        self.assertIsNone(daily.inject_plan(story(dict(PLAN, ending="lost_map")), dict(PLAN, ending="lost_map"), [], "s"))


class GateTest(unittest.TestCase):
    def errors(self, d, plan=PLAN, entries=()):
        return daily.check_story(d, TOPIC, plan, 75, entries)[0]

    def test_mock_answer_passes_for_every_plan(self):
        for p in [daily.choose_plan("hilang", [], "x%d" % i) for i in range(6)] + [dict(PLAN, ending="crowd_count"), dict(PLAN, opening="place_map", ending="ai_scene")]:
            d = story(p)
            picture_mix.repair(d, lambda no: daily._lines_of(d, no))   # attempt() runs this before the gate
            self.assertEqual(self.errors(d, p), [], p)

    def test_rejects(self):
        d = story()
        d["script"][2]["source_ids"] = []
        self.assertTrue(any("tanpa source_ids" in e for e in self.errors(d)))
        d = story()
        d["sources"] = d["sources"][:1]
        self.assertTrue(any("URL asli" in e for e in self.errors(d)))
        d = story()
        d["scenes"][6]["recipe"], d["scenes"][6]["recipe_params"] = "theory_map", {"places": d["scenes"][1]["recipe_params"]["places"]}
        self.assertTrue(any("gunung es" in e for e in self.errors(d)), "storm theory drawn as iceberg")
        d = story()
        d["scenes"][6]["image_prompt"] += ", a huge iceberg"
        self.assertTrue(any("gunung es" in e or "es," in e or " es" in e for e in self.errors(d)))
        d = story()
        for s in d["scenes"][1:5]:
            s.pop("recipe", None)
        self.assertTrue(any("storyboard:" in e and "maks 5" in e for e in self.errors(d)), "7 of 9 pictures breaks 60/40")
        d = story()
        d["scenes"][4]["recipe"], d["scenes"][4]["recipe_params"] = "ship_beat", {"beat": "danger"}
        self.assertTrue(any("animasi berturut-turut" in e for e in self.errors(d)), "3 animations in a row")
        d = story()
        d["scenes"][2]["image_prompt"] = ""
        self.assertTrue(any("image_prompt kosong" in e for e in self.errors(d)))
        d = story()
        d["scenes"][3]["recipe"] = "hold_lantern"
        self.assertTrue(any("di luar kerangka" in e for e in self.errors(d)), "Python-only recipe is blank in HyperFrames")
        self.assertTrue(any("scene 1 harus" in e for e in self.errors(story(), dict(PLAN, opening="place_map"))))
        self.assertTrue(any("scene terakhir harus" in e for e in self.errors(story(), dict(PLAN, ending="lost_map"))))
        self.assertTrue(any("hook 'pertanyaan'" in e for e in self.errors(story(), dict(PLAN, hook="pertanyaan"))))
        self.assertTrue(any("gaya 'kontras'" in e for e in self.errors(story(), dict(PLAN, thumb="kontras"))))
        d = story()
        d["script"][-1]["validity"] = "fact"
        self.assertTrue(any("bukan pertanyaan" in e for e in self.errors(d)))
        d = story()
        d["scenes"][1]["recipe_params"]["places"][1]["lat"] = 123
        self.assertTrue(any("koordinat" in e for e in self.errors(d)))
        same = [{"slug": "other", "status": "draft", "title": story()["title"], "date": "x"}]
        self.assertTrue(any("terlalu mirip" in e for e in self.errors(story(), entries=same)))

    def test_score(self):
        rows = [{"id": cid, "name": n, "ok": True, "points": pts, "max": pts, "hard": hard, "detail": ""} for cid, pts, hard, n in daily.RUBRIC]
        self.assertEqual(sum(r[1] for r in daily.RUBRIC), 100)
        self.assertEqual(daily.score(rows), (100.0, []))
        rows[0].update(ok=False, points=0)
        rows[-1].update(ok=None, points=0)   # skipped: left out of the total
        sc, hard = daily.score(rows)
        self.assertEqual(hard, ["F1"])
        self.assertAlmostEqual(sc, round(100 * 90 / 98.0, 1))

    def test_blank_scene_and_label_band(self):
        p = {"scenes": [{"id": "a"}, {"id": "b"}, {"id": "c"}, {"id": "d"}]}
        specs = [{"bg": {"t": "night"}, "beats": [{"type": "label", "y": 520}]},          # words on a dark screen = empty
                 {"bg": {"t": "image", "src": "x.png"}, "beats": []},
                 {"bg": {"t": "night"}, "beats": [{"type": "people"}]},
                 {"bg": {"t": "video", "src": ""}}]
        self.assertEqual(daily.blank_scenes(p, specs), ["a", "d"])
        lab = [{"beats": [{"type": "label", "y": 1450, "text": "x"}, {"type": "label", "y": 520, "text": "a", "t0": 0, "t1": 3},
                          {"type": "label", "y": 540, "text": "b", "t0": 1, "t1": 4}], "dur": 5}]
        out = daily.label_overlaps(lab)
        self.assertEqual(len(out), 2, out)


class RunTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="mha_daily_")
        self.topics = mock.patch.object(daily, "load_topics", lambda root=None: [dict(TOPIC)])
        self.topics.start()

    def tearDown(self):
        self.topics.stop()
        shutil.rmtree(self.root, ignore_errors=True)

    def test_retry_once_then_hold(self):
        calls = []

        def fail(topic, plan, date, seconds, entries, renderer, render_video, out_dir, feedback="", n=1):
            calls.append(feedback)
            return {"attempt": n, "ok": False, "problems": ["V1 scene kosong: sc_03"], "score": 70, "hard_fail": ["V1"], "title": "T"}
        with mock.patch.object(daily, "attempt", fail):
            code, rep = daily.run(date="2026-12-18", root=self.root)
        self.assertEqual(code, daily.EXIT_HELD)
        self.assertEqual(len(calls), 2)
        self.assertIn("sc_03", calls[1])   # the reasons go back to the LLM
        self.assertEqual(rep["status"], "held")
        self.assertTrue(os.path.isfile(os.path.join(self.root, "2026-12-18", "patriot-1812", "report.md")))
        self.assertEqual(daily.load_ledger(self.root)[-1]["status"], "held")
        with open(os.path.join(self.root, "latest.json")) as f:
            self.assertEqual(json.load(f)["status"], "held")

    def test_second_try_passes(self):
        def flaky(topic, plan, date, seconds, entries, renderer, render_video, out_dir, feedback="", n=1):
            return {"attempt": n, "ok": n == 2, "problems": [] if n == 2 else ["x"], "score": 90, "title": "T", "checks": []}
        with mock.patch.object(daily, "attempt", flaky):
            code, rep = daily.run(date="2026-12-18", root=self.root)
        self.assertEqual((code, rep["status"], len(rep["attempts"])), (daily.EXIT_OK, "draft", 2))
        self.assertIn("JANGAN upload", rep["upload"])
        # tomorrow: the same topic is done, the queue is empty
        code, rep = daily.run(date="2026-12-19", root=self.root)
        self.assertEqual(code, daily.EXIT_EMPTY)

    def test_lock_and_cli(self):
        with daily.lock(self.root):
            with self.assertRaises(daily.BusyError):
                with daily.lock(self.root):
                    pass
            self.assertEqual(daily.main(["--root", self.root, "run", "--no-render"]), daily.EXIT_BUSY)
        self.assertEqual(daily.main(["--root", self.root, "add-topic", "kapal-x", "Kapal X hilang 1900", "--kind", "hilang"]), 0)
        self.topics.stop()
        try:
            self.assertEqual(daily.load_topics(self.root)[0]["slug"], "kapal-x")
        finally:
            self.topics.start()
        self.assertEqual(daily.main(["--root", self.root, "mark", "kapal-x", "--status", "uploaded"]), 0)
        self.assertEqual(daily.load_ledger(self.root)[-1]["status"], "uploaded")
        self.assertEqual(daily.main(["--root", self.root, "status"]), 0)
        self.assertEqual(daily.main(["topics", "--root", self.root]), 0)   # --root after the subcommand works too


class RenderTest(unittest.TestCase):
    def test_hyperframes_cli_is_called_and_copied(self):
        d = tempfile.mkdtemp()
        cli = os.path.join(d, "fakehf")
        with open(cli, "w") as f:
            f.write("#!/bin/sh\necho \"$@\" > args.txt\nmkdir -p renders && echo video > renders/daily.mp4\n")
        os.chmod(cli, os.stat(cli).st_mode | stat.S_IEXEC)
        hf = os.path.join(d, "hf")
        os.makedirs(hf)
        out = os.path.join(d, "v.mp4")
        with mock.patch.dict(os.environ, {"MHA_HF_CLI": cli, "MHA_RENDER_MODE": "host"}):
            self.assertEqual(daily.render("pid", hf, "auto", out, fps=30), "hf")
        self.assertEqual(open(out).read().strip(), "video")
        self.assertIn("render -o renders/daily.mp4 --fps 30", open(os.path.join(hf, "args.txt")).read())
        with mock.patch.dict(os.environ, {"MHA_HF_CLI": os.path.join(d, "missing"), "MHA_RENDER_MODE": "host"}):
            with self.assertRaises(RuntimeError):
                daily.render("pid", hf, "hf", out)

    def test_missing_cli_is_installed_and_never_falls_back_to_python(self):
        d = tempfile.mkdtemp()
        hf = os.path.join(d, "hf")
        os.makedirs(hf)
        out = os.path.join(d, "v.mp4")
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            if cmd[:2] == ["npm", "install"]:
                return mock.Mock(returncode=1, stdout="", stderr="EACCES")
            os.makedirs(os.path.join(kw["cwd"], "renders"), exist_ok=True)
            open(os.path.join(kw["cwd"], "renders", "daily.mp4"), "w").write("video")
            return mock.Mock(returncode=0, stdout="", stderr="")

        which = lambda c: None if c == "hyperframes" else "/usr/bin/" + c
        env = {k: v for k, v in os.environ.items() if k not in ("MHA_HF_CLI", "MHA_HF_AUTO_INSTALL", "MHA_HF_PACKAGE")}
        env["MHA_RENDER_MODE"] = "host"   # this test is about the CLI on this machine (mha.render_gpu's last resort)
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(daily.shutil, "which", which), \
                mock.patch.object(daily.subprocess, "run", fake_run):
            self.assertEqual(daily.render("pid", hf, "auto", out), "hf")
        self.assertEqual(calls[0], ["npm", "install", "-g", daily.HF_PACKAGE])
        self.assertEqual(calls[1][:3], ["npx", "--yes", daily.HF_PACKAGE])   # npm -g refused: run through npx
        nothing = lambda c: None
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(daily.shutil, "which", nothing):
            with self.assertRaises(RuntimeError):   # no Node at all: stop, no silent Python render
                daily.render("pid", hf, "auto", out)
        with mock.patch.dict(os.environ, dict(env, MHA_HF_AUTO_INSTALL="0"), clear=True), \
                mock.patch.object(daily.shutil, "which", which):
            with self.assertRaises(RuntimeError):
                daily.render("pid", hf, "auto", out)


@unittest.skipUnless(shutil.which("ffmpeg"), "butuh ffmpeg")
class EndToEndTest(unittest.TestCase):
    """The whole day offline: fake LLM/TTS/Whisper/pictures, real gate, production, HyperFrames export and QC (no render)."""

    def setUp(self):
        temp_projects_dir()
        # The HyperFrames export reads pictures from the real assets folder, so the fake pictures go there too and are
        # removed again afterwards (with their manifest entries).
        self._files = {os.path.join(d, f) for d, _, fs in os.walk(ai_images.OUT) for f in fs}
        mp = os.path.join(ai_images.OUT, "manifest.json")
        self._manifest = open(mp, "rb").read() if os.path.exists(mp) else None
        self.root = tempfile.mkdtemp(prefix="mha_daily_")

    def tearDown(self):
        for d, _, fs in os.walk(ai_images.OUT):
            for f in fs:
                p = os.path.join(d, f)
                if p not in self._files:
                    os.remove(p)
        mp = os.path.join(ai_images.OUT, "manifest.json")
        if self._manifest is None:
            if os.path.exists(mp):
                os.remove(mp)
        else:
            with open(mp, "wb") as f:
                f.write(self._manifest)
        shutil.rmtree(self.root, ignore_errors=True)

    def test_every_scene_that_needs_a_picture_gets_one(self):
        base = json.load(open(daily_mock.MOCK_FILE, encoding="utf-8"))
        base["story"]["scenes"][3].pop("recipe")   # place_map -> plain: 5 scenes need a picture (4 plain + ai_scene)
        base["story"]["scenes"][3].pop("recipe_params")
        base["story"]["scenes"][3]["image_prompt"] = "Close-up of small cannons hidden under canvas below deck, lantern light, 1812"
        with daily_mock.mocked(), mock.patch.object(daily_mock, "fake_llm", lambda prompt: json.dumps(daily_mock.story_for(PLAN, base))), \
                mock.patch.object(daily_mock.relay, "llm", lambda prompt: json.dumps(daily_mock.story_for(dict(PLAN, ending="lost_map"), base))), \
                mock.patch.object(daily, "load_topics", lambda root=None: [dict(TOPIC)]), \
                mock.patch.object(daily, "choose_plan", lambda kind, entries, seed: dict(PLAN, ending="lost_map", penalty=0)):
            code, rep = daily.run(date="2026-12-18", render_video=False, root=self.root)
        self.assertEqual(code, daily.EXIT_OK, rep["problems"])
        p = store.load(rep["project_id"])
        ai = [s["id"] for s in p["scenes"] if (s.get("image") or {}).get("source") == "ai"]
        self.assertEqual(len(ai), 5, ai)

    def test_cli_mock_run_leaves_nothing_in_the_app(self):
        projects = store.PROJECTS
        with mock.patch.object(daily, "load_topics", lambda root=None: [dict(TOPIC)]), \
                mock.patch.object(daily, "choose_plan", lambda kind, entries, seed: dict(PLAN, ending="lost_map", penalty=0)):
            code = daily.main(["run", "--mock", "--no-render", "--date", "2000-01-01", "--root", self.root])
        self.assertEqual(code, daily.EXIT_OK)
        self.assertEqual(store.PROJECTS, projects)
        self.assertEqual(os.listdir(projects), [])   # the mock project went to <root>/mock-projects
        self.assertTrue(os.listdir(os.path.join(self.root, "mock-projects")))
        now = {os.path.join(d, f) for d, _, fs in os.walk(ai_images.OUT) for f in fs}
        self.assertEqual(now - self._files, set())   # fake pictures removed again

    def test_offline_day_lands_as_checked_draft(self):
        with daily_mock.mocked(), mock.patch.object(daily, "load_topics", lambda root=None: [dict(TOPIC)]), \
                mock.patch.object(daily, "choose_plan", lambda kind, entries, seed: dict(PLAN, ending="lost_map", penalty=0)):
            code, rep = daily.run(date="2026-12-18", render_video=False, root=self.root)
        self.assertEqual(code, daily.EXIT_OK, rep["problems"])
        self.assertEqual(rep["status"], "checked")
        self.assertGreaterEqual(rep["score"], daily.MIN_SCORE)
        ids = {c["id"]: c for c in rep["checks"]}
        self.assertTrue(ids["V1"]["ok"] and ids["V2"]["ok"] and ids["F1"]["ok"], rep["checks"])
        self.assertIsNone(ids["A1"]["ok"])   # render checks skipped without a video
        p = store.load(rep["project_id"])
        self.assertEqual(p["scenes"][0]["recipe"]["id"], "ai_scene")
        self.assertEqual(p["scenes"][-1]["recipe"]["id"], "lost_map")
        self.assertTrue(os.path.isfile(rep["files"]["report_md"]))


if __name__ == "__main__":
    unittest.main()
