import base64
import io
import json
import unittest
import uuid
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from tools import speech_check


class SpeechCheckTests(unittest.TestCase):
    def setUp(self):
        def mock(name):
            target = patch.object(speech_check, name)
            self.addCleanup(target.stop)
            return target.start()

        self.getenv = mock("getenv")
        self.getenv.return_value = "fake-test-key"
        self.synthesize = mock("synthesize")
        self.synthesize.return_value = b"RIFF\x00\xffWAVE"
        self.https = mock("HTTPSConnection")
        self.conn = self.https.return_value
        self.response = self.conn.getresponse.return_value.__enter__.return_value
        self.response.status = 200
        self.headers = {
            "X-Api-Status-Code": "20000000",
            "X-Tt-Logid": "trace-123",
            "X-Api-Message": "private error",
        }
        self.response.getheader.side_effect = self.headers.get
        self.response.read.return_value = json.dumps({"result": {"text": "准备就绪。向东 扫描！"}})

    def check(self, expected_code, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = speech_check.main(list(args))
        self.assertEqual(code, expected_code)
        self.assertFalse(out.getvalue() if code else err.getvalue())
        message = out.getvalue() + err.getvalue()
        self.assertNotIn("fake-test-key", message)
        self.assertNotIn("private error", message)
        return message

    def test_sends_only_fixed_synthetic_audio_inline(self):
        self.assertIn("准备就绪，向东扫描", self.check(0))
        self.getenv.assert_called_once_with("DOUBAO_SPEECH_API_KEY", "")
        self.synthesize.assert_called_once_with("准备就绪，向东扫描", voice="vivi", rate=1.0)
        self.https.assert_called_once_with("openspeech.bytedance.com", timeout=20)
        self.conn.request.assert_called_once()
        method, path, body, headers = self.conn.request.call_args.args
        self.assertEqual((method, path), ("POST", "/api/v3/auc/bigmodel/recognize/flash"))
        self.assertEqual(headers["X-Api-Key"], "fake-test-key")
        self.assertEqual(headers["X-Api-Sequence"], "-1")
        self.assertEqual(headers["X-Api-Resource-Id"], "volc.bigasr.auc_turbo")
        self.assertEqual(uuid.UUID(headers["X-Api-Request-Id"]).version, 4)
        self.assertNotIn("fake-test-key", body)
        data = json.loads(body)
        self.assertEqual(data["request"], {"model_name": "bigmodel"})
        self.assertEqual(set(data["audio"]), {"data"})
        self.assertEqual(base64.b64decode(data["audio"]["data"]), self.synthesize.return_value)
        self.conn.close.assert_called_once()

    def test_missing_key_stops_before_synthesis(self):
        self.getenv.return_value = "  "
        self.assertIn("DOUBAO_SPEECH_API_KEY", self.check(1))
        self.synthesize.assert_not_called()
        self.https.assert_not_called()

    def test_invalid_voice_stops_before_recognition(self):
        self.synthesize.side_effect = ValueError("private error")
        self.assertIn("音色", self.check(1, "--voice", "unknown"))
        self.synthesize.assert_called_once_with(speech_check.PHRASE, voice="unknown", rate=1.0)
        self.https.assert_not_called()

    def test_synthesis_error_prints_only_safe_diagnostics(self):
        class FailedSynthesis(Exception):
            status = "403"
            logid = "test-trace"

        self.synthesize.side_effect = FailedSynthesis("private error fake-test-key")
        with patch.object(speech_check, "SpeechError", FailedSynthesis):
            self.assertIn("status=403 logid=test-trace", self.check(1))
        self.https.assert_not_called()

    def test_requires_both_http_and_recognition_success(self):
        for http, status in [(403, "20000000"), (200, "20000003"), (200, None)]:
            with self.subTest(http=http, status=status):
                self.response.status = http
                self.headers["X-Api-Status-Code"] = status
                message = self.check(1)
                self.assertIn(f"HTTP={http}", message)
                self.assertIn(f"status={status or '-'}", message)
                self.assertIn("logid=trace-123", message)
                self.response.read.assert_not_called()

    def test_rejects_wrong_direction_and_malformed_replies_without_echo(self):
        for body in (
            b"private error",
            b"{}",
            b"null",
            b'{"result":{"text":null}}',
            json.dumps({"result": {"text": "准备就绪，向西扫描"}}),
            json.dumps({"result": {"text": "fake-test-key"}}),
        ):
            with self.subTest(body=body):
                self.response.read.return_value = body
                self.assertIn("logid=trace-123", self.check(1))

    def test_does_not_print_arbitrary_headers_or_network_errors(self):
        self.headers["X-Tt-Logid"] = "trace-fake-test-key"
        self.headers["X-Api-Status-Code"] = "arbitrary-error-text"
        self.assertIn("status=- logid=-", self.check(1))
        self.conn.request.side_effect = TimeoutError("private error")
        self.assertIn("网络", self.check(1))
