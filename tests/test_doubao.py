"""Offline provider protocol tests. Never depend on a developer's credentials."""

import io
import json
import os
import unittest
import uuid
import wave
from unittest.mock import patch

from submarine import doubao


class Response(io.BytesIO):
    status = 200

    def getheader(self, key, default=None):
        return {"x-tt-logid": "mock123"}.get(key.lower(), default)


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        for change in (
            patch.dict(os.environ, DOUBAO_SPEECH_API_KEY="fakeCredential"),
            patch("submarine.doubao.HTTPSConnection"),
        ):
            stop = change.start()
            self.addCleanup(change.stop)
        self.connect = stop
        self.conn = self.connect.return_value

    def respond(self, *chunks):
        rep = Response(b"".join(json.dumps(chunk).encode() + b"\n" for chunk in chunks))
        self.conn.getresponse.return_value = rep
        return rep

    def test_no_key_no_call(self):
        os.environ.pop("DOUBAO_SPEECH_API_KEY")
        with self.assertRaises(doubao.SpeechError):
            doubao.synthesize("准备就绪")
        self.connect.assert_not_called()

    def test_vivi_dialect_rate_complete_stream_and_new_request_ids(self):
        ids = set()
        for _ in range(2):
            self.respond(
                {"code": 0, "data": "AQI="},
                {"code": 0, "data": "AwQ="},
                {"code": 0, "data": None, "sentence": {}},
                {"code": 20000000},
            )
            data = doubao.synthesize("已停船")
            with wave.open(io.BytesIO(data)) as audio:
                self.assertEqual(
                    (audio.getframerate(), audio.getnchannels(), audio.getsampwidth()),
                    (24000, 1, 2),
                )
                self.assertEqual(audio.readframes(4), bytes([1, 2, 3, 4]))
            method, url, raw, headers = self.conn.request.call_args.args
            self.assertEqual((method, url), ("POST", "/api/v3/tts/unidirectional"))
            self.assertEqual(headers["X-Api-Key"], "fakeCredential")
            self.assertEqual(headers["X-Api-Resource-Id"], "seed-tts-2.0")
            ids.add(uuid.UUID(headers["X-Api-Request-Id"]))
            req = json.loads(raw)["req_params"]
            self.assertEqual(req["speaker"], "zh_female_vv_uranus_bigtts")
            self.assertEqual(json.loads(req["additions"])["explicit_dialect"], "dongbei")
            self.assertEqual(req["audio_params"]["speech_rate"], 55)
        self.assertEqual(len(ids), 2)

    def test_v3_regional_speakers_and_protocol(self):
        for voice, speaker, code in (
            ("stokie", "multi_female_stokie_v3_uranus_bigtts", "en-GB"),
            ("tobias", "multi_male_benukaudiobook_v3_uranus_bigtts", "en-GB"),
            ("american", "multi_male_jamie_v3_uranus_bigtts", "en"),
            ("english", "multi_female_sarah_v3_uranus_bigtts", "en"),
            ("cantonese", "multi_female_cantonesefemalevoicedb_4_v3_uranus_bigtts", "yue"),
        ):
            self.respond(
                {"event": "ready"},
                {"event": "audio", "audio": "AAA="},
                {"event": "final", "is_final": True},
            )
            self.assertTrue(doubao.synthesize("Sonar ready.", voice, 2.2).startswith(b"RIFF"))
            _, url, raw, headers = self.conn.request.call_args.args
            self.assertEqual(url, f"/api/v3/text-to-speech/{speaker}/streaming")
            self.assertNotIn("X-Api-Resource-Id", headers)
            self.assertEqual(headers["X-Request-Id"], headers["X-Api-Request-Id"])
            body = json.loads(raw)
            self.assertEqual(body["language_code"], code)
            self.assertEqual(body["voice_settings"]["speed"], 2.0)
            self.assertEqual(body["output_format"], {"format": "pcm", "sample_rate": 24000})

    def test_reject_partial_and_corrupt_audio(self):
        for voice, frames in (
            ("vivi", [{"code": 0, "data": "AAA="}]),
            ("vivi", [{"code": 0, "data": "@@@"}, {"code": 20000000}]),
            ("vivi", [{"code": 20000000}]),
            ("vivi", [{"code": 0, "data": "AA=="}, {"code": 20000000}]),
            ("vivi", [{"code": 0, "data": "AAA="}, {"code": 45000000}]),
            (
                "stokie",
                [{"event": "audio", "audio": "AAA="}, {"event": "final", "is_final": False}],
            ),
            (
                "tobias",
                [
                    {"event": "audio", "audio": "AAA="},
                    {"event": "error", "error": {"message": "fakeCredential"}},
                ],
            ),
        ):
            self.respond(*frames)
            with self.assertRaises(doubao.SpeechError) as caught:
                doubao.synthesize("test", voice)
            self.assertNotIn("fakeCredential", str(caught.exception))
            self.assertEqual(caught.exception.logid, "mock123")

    def test_errors_are_redacted_and_no_redirect(self):
        self.respond({"error": {"message": "fakeCredential"}}).status = 302
        with self.assertRaises(doubao.SpeechError) as caught:
            doubao.synthesize("test", "stokie")
        self.assertIn("302", caught.exception.status)
        self.assertNotIn("fakeCredential", str(caught.exception))
        self.conn.request.assert_called_once()
        self.conn.request.side_effect = OSError("fakeCredential")
        with self.assertRaises(doubao.SpeechError) as caught:
            doubao.synthesize("已停船")
        self.assertNotIn("fakeCredential", str(caught.exception))

    def test_only_loud_clips_are_attenuated(self):
        import struct

        quiet = struct.pack("<4h", 1600, -1800, 1000, -1000)
        self.assertEqual(doubao.level_pcm(quiet), quiet)
        hot = struct.pack("<4h", 16000, -16000, 0, 0)
        a, b, c, d = struct.unpack("<4h", doubao.level_pcm(hot))
        self.assertEqual(a, -b)
        self.assertTrue(3100 < a < 4100)
        self.assertEqual((c, d), (0, 0))

    def test_unknown_and_local_only_profiles_do_not_reach_network(self):
        for voice in ("unknown", "indian"):
            with self.assertRaises(ValueError):
                doubao.synthesize("test", voice)
        self.connect.assert_not_called()
