import sys
import unittest
from unittest.mock import patch

from submarine import voice_local


class VoiceTests(unittest.TestCase):
    def test_cue_requires_short_mandarin_and_valid_speed(self):
        with patch.object(voice_local, "_render", return_value=b"WAVE") as make:
            for text, rate in (
                ("--help", 1),
                ("好" * 25, 1),
                ("", 1),
                ("中文", True),
                ("中文", 3),
                (1, 1),
            ):
                with self.assertRaises(ValueError):
                    voice_local.cue({"text": text, "rate": rate})
            make.assert_not_called()
            self.assertEqual(voice_local.cue({"text": "西北方声呐", "rate": 1.55}), b"WAVE")
            make.assert_called_once_with("西北方声呐", 279)

    def test_regional_cues_use_original_game_keys_only(self):
        with patch.object(voice_local, "_render", return_value=b"WAVE") as make:
            for lang in ("zh-HK", "en-IN", "en-US", "en-GB", "en"):
                voice_local.cue({"text": "两条回波", "rate": 1.55, "language": lang})
                phrase = "兩個回波。" if lang == "zh-HK" else "Two echoes."
                make.assert_called_with(phrase, 279, lang)
            make.reset_mock()
            for lang, text in (
                ("zh", "任意中文"),
                ("zh-HK", "冇回波"),
                ("en-IN", "Two echoes."),
                ("en-XX", "两条回波"),
                ([], "两条回波"),
            ):
                with self.assertRaises(ValueError):
                    voice_local.cue({"text": text, "rate": 1, "language": lang})
            make.assert_not_called()

    def test_installed_voices_respect_regional_choices(self):
        installed = {("Sinji", "zh_HK"), ("Tara", "en_IN"), ("Daniel", "en_GB")}
        with patch.object(voice_local, "_installed", return_value=installed):
            self.assertEqual(voice_local._voice("zh-HK"), "Sinji")
            self.assertEqual(voice_local._voice("en-IN"), "Tara")
            self.assertEqual(voice_local._voice("en"), "Daniel")
            self.assertFalse(voice_local.available("en-US"))
            self.assertFalse(voice_local.available())
            installed.add(("Samantha", "en_US"))
            self.assertEqual(voice_local._voice("en-US"), "Samantha")
            self.assertEqual(voice_local._voice("en"), "Samantha")
            installed.remove(("Tara", "en_IN"))
            self.assertFalse(voice_local.available("en-IN"))

    @unittest.skipUnless(sys.platform == "darwin", "macOS system speech only")
    def test_local_voice_outputs_audio_without_speaker(self):
        if not voice_local.available():
            self.skipTest("Tingting voice is not installed")
        data = voice_local.cue({"text": "声呐就绪，向东扫描", "rate": 1.55})
        self.assertEqual(data[:4], b"RIFF")
        self.assertIn(b"WAVE", data[:15])
        self.assertGreater(len(data), 8000)
