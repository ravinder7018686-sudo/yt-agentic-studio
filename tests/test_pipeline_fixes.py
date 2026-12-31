import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import audio_assets
import package_run
import render_videos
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


if __name__ == "__main__":
    unittest.main()
