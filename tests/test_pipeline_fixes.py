import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import common
import audio_assets
import package_run
import render_videos
import stick_audio
import trend_research
from common import has_term, similarity


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)], check=True)


def mean_volume(path, start, length):
    log = subprocess.run(
        ["ffmpeg", "-hide_banner", "-ss", str(start), "-t", str(length), "-i", str(path),
         "-vn", "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True).stderr
    return float(log.split("mean_volume:")[1].split("dB")[0])


class Classification(unittest.TestCase):
    def test_no_substring_matches(self):
        for topic in ("mumbai rain alert", "chennai weather", "project hail mary",
                      "award ceremony", "apple harvest"):
            self.assertNotIn(trend_research.classify_trend(topic),
                             ("Technology", "History and Documentary"), topic)

    def test_whole_words_still_match(self):
        self.assertEqual(trend_research.classify_trend("new AI apps"), "Technology")
        self.assertTrue(has_term("wild animals", ["animal"]))


class Originality(unittest.TestCase):
    copied = "लोमड़ी से अपने बच्चों को कैसे बचाती है माँ ख़रगोश! 🐰🦊 #shorts"
    original = "माँ ख़रगोश लोमड़ी से अपने बच्चों को ऐसे बचाती है! 🐰🦊😱 #shorts #facts"

    def video(self, **kw):
        return dict({"title": "t", "topic": "topic", "script": "script"}, **kw)

    def test_copied_competitor_title_rejected(self):
        with self.assertRaises(ValueError):
            agent.validate_originality(
                {"videos": [self.video(title=self.copied)]}, [], [self.original])

    def test_repeated_topic_rejected(self):
        old = self.video(topic="Zeigarnik effect memory", script="a1 b1 c1")
        new = self.video(topic="Zeigarnik effect memory", script="d1 e1 f1")
        with self.assertRaises(ValueError):
            agent.validate_originality({"videos": [new]}, [old], [])

    def test_different_topic_accepted(self):
        self.assertLess(similarity("fatty liver causes", "black hole photo"), 0.2)


class Licensing(unittest.TestCase):
    def test_allowed_and_rejected(self):
        for name in ("CC0", "Public domain", "CC BY 4.0", "cc-by-3.0", "PD-US"):
            self.assertTrue(audio_assets.license_allowed(name), name)
        for name in ("CC BY-SA 4.0", "CC BY-NC 3.0", "CC BY-ND 2.0", "GFDL", ""):
            self.assertFalse(audio_assets.license_allowed(name), name)


class TextToSpeech(unittest.TestCase):
    def test_uses_current_model_and_verbatim_text(self):
        self.assertEqual(render_videos.GEMINI_TTS_MODELS[0], "gemini-3.8-flash-tts")
        part = render_videos.tts_payload("नमस्ते")["contents"][0]["parts"][0]
        self.assertEqual(part["text"], "नमस्ते")
        self.assertIn("style", part["speech_metadata"])


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
class Mixing(unittest.TestCase):
    def test_voice_level_survives_many_effects(self):
        with tempfile.TemporaryDirectory() as folder:
            d = Path(folder)
            ffmpeg("-f", "lavfi", "-i", "sine=f=300:d=10", d / "voice.wav")
            ffmpeg("-f", "lavfi", "-i", "color=c=blue:s=320x240:d=10:r=30",
                   "-c:v", "libx264", d / "visual.mp4")
            sfx, _ = audio_assets.make_original_audio("effect", d, 0)
            music, _ = audio_assets.make_original_audio("music", d, 1)
            levels = []
            with mock.patch.object(render_videos, "verify_file"):
                for count in (0, 10):
                    out = d / f"{count}.mp4"
                    render_videos.mix_final(d / "visual.mp4", d / "voice.wav", music,
                                            [(sfx, 8.0)] * count, out, 10.0)
                    levels.append(mean_volume(out, 1, 4))
            self.assertAlmostEqual(levels[0], levels[1], delta=1.0)
            rate = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                 "stream=sample_rate", "-of", "csv=p=0", str(out)],
                capture_output=True, text=True).stdout.strip()
            self.assertEqual(rate, "48000")


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
class Packaging(unittest.TestCase):
    def test_report_and_approval_state(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            date = "2030-01-01"
            media = root / "videos" / date
            media.mkdir(parents=True)
            (root / "output" / date).mkdir(parents=True)
            videos = [{"type": t, "title": t, "hashtags": ["x"], "claims_to_verify": []}
                      for t in ("short", "short", "long")]
            videos[2].update(chapter_titles=["a", "b", "c"], scene_seconds=[12, 12, 12])
            (root / "output" / f"content_{date}.json").write_text(
                json.dumps({"videos": videos}))
            (root / "output" / date / "audio_credits.json").write_text(json.dumps([
                {"video": "long_1", "license": "CC BY 4.0", "creator": "Asha",
                 "license_url": "https://example.org/l", "title": "Song",
                 "source": "https://example.org/s"}]))
            with mock.patch.object(package_run, "ROOT", root):
                report = package_run.build(date)
            meta = json.loads((media / "metadata.json").read_text())
            self.assertFalse(report["passed"])  # no media rendered
            self.assertEqual(meta["status"], "PENDING_APPROVAL")
            self.assertIn("Song by Asha", meta["videos"]["long_1"]["description"])
            self.assertEqual(meta["videos"]["long_1"]["chapters"][0], "00:00 a")


def short_video(actions=("phone", "sad", "think", "plant", "relax")):
    scenes = [{"narration": f"scene number {i} bolta hai ek nayi chhoti si baat jo kaam aati hai tumhare",
               "action": a, "place": "park", "mood": "happy"} for i, a in enumerate(actions, 1)]
    return {"type": "short", "topic": "t", "category": "psychology", "title": "t", "hook": "h",
            "script": " ".join(s["narration"] for s in scenes), "scene_plan": scenes,
            "description": "d", "hashtags": ["a"]}


class StickAudio(unittest.TestCase):
    def test_every_action_has_audible_effects(self):
        self.assertEqual(sorted(stick_audio.EFFECTS), sorted(common.STICK_ACTIONS))
        for action, effect in stick_audio.EFFECTS.items():
            track = stick_audio.Track(5)
            effect(track, 0.0, 5.0)
            self.assertGreater(max(map(abs, track.data)), 0.05, action)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
    def test_effects_stay_audible_after_the_first_seconds(self):
        with tempfile.TemporaryDirectory() as folder:
            d = Path(folder)
            ffmpeg("-f", "lavfi", "-i", "anullsrc=r=48000:d=12", "-t", "12", d / "voice.wav")
            ffmpeg("-f", "lavfi", "-i", "color=c=blue:s=320x240:d=12:r=30",
                   "-c:v", "libx264", d / "visual.mp4")
            sfx = stick_audio.render_effects(
                d / "sfx.wav", 12, [(0, 6, "walk"), (6, 6, "phone")])
            with mock.patch.object(render_videos, "verify_file"):
                render_videos.mix_final(d / "visual.mp4", d / "voice.wav", None,
                                        [(sfx, 0.0, 12.0, 0.45)], d / "out.mp4", 12.0)
            self.assertGreater(mean_volume(d / "out.mp4", 7, 4), -45)


class Schedule(unittest.TestCase):
    def test_long_only_on_mon_wed_fri(self):
        self.assertEqual(common.video_plan("2027-01-01"), ["short", "long"])  # Friday
        self.assertEqual(common.video_plan("2027-01-02"), ["short"])          # Saturday
        week = [common.video_plan(f"2027-01-{d:02d}") for d in range(4, 11)]
        self.assertEqual(sum("long" in plan for plan in week), 3)
        self.assertEqual(sum(plan.count("short") for plan in week), 7)


class Stickman(unittest.TestCase):
    def test_python_and_animation_names_match(self):
        code = (Path(__file__).resolve().parents[1] / "src" / "Stickman.jsx").read_text()
        block = code[code.index("const ACTION_DRAW"):code.index("export const ACTIONS")]
        drawn = re.findall(r"^  (\w+)\(\{", block, re.M)
        self.assertEqual(sorted(drawn), sorted(common.STICK_ACTIONS))
        places = re.search(r"export const PLACES = (\[.*?\]);", code).group(1)
        self.assertEqual(json.loads(places), common.STICK_PLACES)

    def test_valid_short_accepted(self):
        data = {"videos": [short_video()]}
        agent.validate_content(data, ["short"])
        self.assertEqual(data["videos"][0]["animation"], "stickman")

    def test_bad_actions_rejected(self):
        for actions in (("phone", "fly", "think", "plant", "relax"),
                        ("phone", "phone", "think", "plant", "relax")):
            with self.assertRaises(ValueError):
                agent.validate_content({"videos": [short_video(actions)]}, ["short"])

    def test_prompt_follows_the_day(self):
        with mock.patch.dict(os.environ, {"LONG_DAYS": "4"}):
            self.assertIn("LONG (one video)", agent.build_prompt("2027-01-01"))
            self.assertNotIn("LONG (one video)", agent.build_prompt("2027-01-02"))


def reply(kind, words, **extra):
    """A Gemini-like answer: no script field, loose field names and values."""
    count = 6 if kind == "short" else 10
    tag = "kahani" if kind == "short" else "tarika"
    scenes = [{"narration": " ".join(f"{tag}{i}x{n}" for n in range(words)),
               "action": "fly" if kind == "short" else "move",
               "place": "moon", "mood": "excited",
               "visual": "student desk", "stock_query": "student desk"}
              for i in range(count)]
    return dict({"type": kind, "title": f"{tag} wala title", "topic": f"{tag} topic",
                 "scene_plan": scenes}, **extra)


class ScriptWriting(unittest.TestCase):
    def run_agent(self, answers):
        calls = []

        def fake(prompt, temperature=0.5, models=None):
            calls.append((prompt, models or agent.MODELS))
            return json.dumps(answers[len(calls) - 1])

        with tempfile.TemporaryDirectory() as folder:
            before = os.getcwd()
            os.chdir(folder)
            try:
                with mock.patch.object(agent, "call_gemini", fake), \
                        mock.patch.object(agent, "get_today", lambda: "2027-01-01"):
                    return agent.generate_content(), calls
            finally:
                os.chdir(before)

    def test_loose_answers_are_accepted(self):
        data, calls = self.run_agent([
            {"videos": {"short": reply("short", 13)}},   # dict instead of list
            reply("long", 48),                           # bare video object
        ])
        short, long = data["videos"]
        self.assertEqual(len(calls), 2)
        self.assertEqual([short["type"], long["type"]], ["short", "long"])
        self.assertEqual(short["script"].split()[:1], ["kahani0x0"])
        actions = [s["action"] for s in short["scene_plan"]]
        self.assertTrue(all(a != b for a, b in zip(actions, actions[1:])))
        self.assertEqual(len(long["chapter_titles"]), 10)

    def test_short_long_script_is_asked_again_with_stronger_model(self):
        data, calls = self.run_agent([
            {"videos": [reply("short", 13)]},
            {"videos": [reply("long", 20)]},
            {"videos": [reply("long", 20)]},
            {"videos": [reply("long", 48)]},
        ])
        self.assertEqual(len(calls), 4)
        self.assertIn("got 200", calls[2][0])
        self.assertIn("LONG (one video)", calls[2][0])
        self.assertEqual(calls[1][1], agent.MODELS[::-1])
        self.assertEqual(len(data["videos"][1]["script"].split()), 480)


if __name__ == "__main__":
    unittest.main()
