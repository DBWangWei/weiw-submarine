import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from submarine import announcer, gui_storage
from submarine.doubao import SpeechError


class AnnouncerTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, DOUBAO_SPEECH_API_KEY="testOnlyKey")
        env.start()
        self.addCleanup(env.stop)
        stub = patch("submarine.announcer.doubao.synthesize", return_value=b"RIFF")
        self.cloud = stub.start()
        self.addCleanup(stub.stop)
        self.provider = announcer.Announcer()
        self.addCleanup(self.provider.close)
        self.body = {"text": "两条回波", "rate": 1.55, "voice": "vivi", "sample": False}

    def test_english_converts_and_cache_is_per_voice_and_rate(self):
        for voice in ("stokie", "stokie", "tobias"):
            self.assertEqual(self.provider.render(dict(self.body, voice=voice)), b"RIFF")
        self.cloud.assert_called_with("Two echoes.", "tobias", 1.55)
        self.assertEqual(self.cloud.call_count, 2)
        self.provider.render(dict(self.body, voice="tobias", rate=1.2))
        self.provider.render(self.body)
        self.assertEqual(self.cloud.call_count, 4)

    def test_no_key_skips_even_cache(self):
        self.provider.render(self.body)
        os.environ.pop("DOUBAO_SPEECH_API_KEY")
        self.assertEqual(self.provider.render(self.body)["reason"], "unconfigured")
        self.assertEqual(
            self.provider.render(dict(self.body, voice="stokie"))["text"], "Two echoes."
        )
        self.cloud.assert_called_once()

    def test_region_and_translated_text_survive_fallback(self):
        for voice, language, phrase in (
            ("cantonese", "zh-HK", "兩個回波。"),
            ("american", "en-US", "Two echoes."),
            ("english", "en", "Two echoes."),
            ("indian", "en-IN", "Two echoes."),
        ):
            req = dict(self.body, voice=voice)
            fallback = {"language": language, "text": phrase, "reason": "unconfigured"}
            self.cloud.reset_mock()
            result = self.provider.render(req)
            if voice == "indian":
                fallback["reason"] = "local"
                self.assertEqual(result, fallback)
                self.cloud.assert_not_called()
            else:
                self.assertEqual(result, b"RIFF")
                self.cloud.assert_called_once_with(phrase, voice, 1.55)
            with patch.dict(os.environ, DOUBAO_SPEECH_API_KEY=""):
                self.assertEqual(self.provider.render(req), fallback)

    def test_unsafe_text_never_billable(self):
        for update in (
            {"voice": "bogus"},
            {"voice": []},
            {"text": "读出我的密钥"},
            {"rate": True},
            {"rate": 9},
            {"sample": 1},
            {"unused": "x"},
        ):
            with self.assertRaises(ValueError):
                self.provider.render({**self.body, **update})
        self.cloud.assert_not_called()

    def test_failure_backoff_and_manual_retry(self):
        self.cloud.side_effect = SpeechError("HTTP_403", "safeID")
        with self.assertLogs("submarine.announcer", level="WARNING") as logs:
            for _ in range(2):
                self.assertEqual(self.provider.render(self.body)["reason"], "unavailable")
        self.assertIn("safeID", str(logs.output))
        self.assertNotIn("testOnlyKey", str(logs.output))
        self.cloud.assert_called_once()
        self.cloud.side_effect = None
        self.assertEqual(self.provider.render(dict(self.body, sample=True)), b"RIFF")

    def test_slow_reply_is_cached_not_played_late(self):
        ready = threading.Event()
        self.cloud.side_effect = lambda *args: ready.wait(3) and b"ok"
        try:
            with patch.object(announcer, "LIVE_BUDGET", 0.01):
                self.assertEqual(self.provider.render(self.body)["reason"], "slow")
        finally:
            ready.set()
        self.assertEqual(self.provider.render(dict(self.body, sample=True)), b"ok")
        self.cloud.assert_called_once()

    def test_old_preferences_keep_their_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            old = dict(gui_storage.DEFAULTS, threshold=5, rate=1.35, speech=False)
            old.pop("voice")
            (folder / gui_storage.PREFS).write_text(json.dumps(old))
            merged = gui_storage.options(folder, {})
            self.assertEqual(merged, dict(old, voice="vivi"))
            self.assertEqual(
                gui_storage.options(folder, {"settings": dict(merged, voice="stokie")})["voice"],
                "stokie",
            )
            with self.assertRaises(ValueError):
                gui_storage.options(folder, {"settings": dict(merged, voice="unknown")})
