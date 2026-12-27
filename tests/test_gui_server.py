"""Exercise the browser transport on loopback, with no desktop or personal logs."""

import json
import tempfile
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path

from submarine.gui_server import IDLE, MAX_SESSIONS, GameServer, parse_args
from submarine.policy import load_policy


class FakeGame:
    def __init__(self, *, seed, bot, mode, variant, logs):
        self.bot = "reader" if bot == "unknown" else bot
        self.tick = 0
        self.seed = seed
        self.mode = mode
        self.variant = variant
        self.logs = logs

    def state(self):
        return {"tick": self.tick, "done": self.tick >= 2, "seed": self.seed, "side": 21}

    def step(self, action):
        if self.tick >= 2:
            raise AssertionError("must not advance a finished game")
        self.tick += 1
        return dict(self.state(), action=action)


class ServerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.games = []

        def game(**kwargs):
            instance = FakeGame(**kwargs)
            self.games.append(instance)
            return instance

        self.server = GameServer(assets=self.root, logs=self.root, factory=game)
        self.addCleanup(self.server.server_close)
        thread = threading.Thread(target=self.server.serve_forever, args=(0.01,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def request(self, path, body=None, headers=None):
        with closing(HTTPConnection(*self.server.server_address, timeout=3)) as conn:
            conn.request("GET" if body is None else "POST", path, body, headers or {})
            reply = conn.getresponse()
            return reply.status, reply.headers, reply.read()

    def post(self, path, body, status=200, **headers):
        code, response, raw = self.request(
            "/api/" + path,
            json.dumps(body),
            {"Origin": self.server.origin, "Content-Type": "application/json", **headers},
        )
        self.assertEqual(code, status, raw[:200])
        self.assertEqual(response.get_content_type(), "application/json")
        result = json.loads(raw)
        if code >= 400:
            self.assertTrue(result["error"])
        return result

    def test_cloud_route_requires_session_and_sends_only_valid_cues(self):
        from unittest.mock import patch

        with (
            patch.dict("os.environ", DOUBAO_SPEECH_API_KEY="fakeKeyOnly"),
            patch("submarine.doubao.synthesize", return_value=b"RIFF audio") as make,
        ):
            match = self.post("new", {})
            self.assertTrue(match["cloudVoice"])
            self.assertNotIn("fakeKeyOnly", json.dumps(match))
            params = {
                "voice": "stokie",
                "text": "两条回波",
                "rate": 1.55,
                "sample": False,
                "id": match["id"],
            }
            self.post("announce", dict(params, id="bad"), 403)
            self.post("announce", dict(params, text="自由输入"), 400)
            self.post("announce", params, 403, Origin="https://example.org")
            status, _, _ = self.request(
                "/api/announce", json.dumps(params), {"Content-Type": "application/json"}
            )
            self.assertEqual(status, 403)
            make.assert_not_called()
            status, response, data = self.request(
                "/api/announce",
                json.dumps(params),
                {"Content-Type": "application/json", "Origin": self.server.origin},
            )
            self.assertEqual(
                (status, response.get_content_type(), data), (200, "audio/wav", b"RIFF audio")
            )
            make.assert_called_once_with("Two echoes.", "stokie", 1.55)
            with patch.dict("os.environ", DOUBAO_SPEECH_API_KEY=""):
                fallback = self.post("announce", params)
                self.assertEqual(
                    fallback, {"text": "Two echoes.", "reason": "unconfigured", "language": "en-GB"}
                )
            make.assert_called_once()

    def test_local_speech_returns_wav_and_requires_game_origin(self):
        from unittest.mock import patch

        headers = {"Origin": self.server.origin, "Content-Type": "application/json"}
        self.post("cue", {"text": "--help", "rate": 1.55}, 400)
        self.post("cue", {"text": "已停船", "rate": 1.55}, 403, Origin="https://example.org")
        with patch("submarine.voice_local._render", return_value=b"RIFF sample") as render:
            status, received, data = self.request(
                "/api/cue", json.dumps({"text": "已停船", "rate": 1.55}), headers
            )
            self.assertEqual(
                (status, received.get_content_type(), data), (200, "audio/wav", b"RIFF sample")
            )
            render.assert_called_once_with("已停船", 279)

    def test_explicit_assets_no_file_browser(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        for name in ["index.html", "style.css", "app.js", "map.js", "audio.js", "private.py"]:
            (self.root / name).write_text("海图" + name)
        for path in ["/", "/index.html", "/style.css", "/app.js?v=1", "/map.js", "/audio.js"]:
            code, headers, raw = self.request(path)
            self.assertEqual(code, 200)
            name = path.split("?")[0][1:] or "index.html"
            self.assertEqual(raw.decode(), "海图" + name)
            self.assertIn("no-store", headers["Cache-Control"])
        (self.root / "submarine.svg").write_text("<svg/>")
        code, headers, raw = self.request("/submarine.svg")
        self.assertEqual((code, headers.get_content_type(), raw), (200, "image/svg+xml", b"<svg/>"))
        for hidden in ["/private.py", "/../private.py", "/api/new", "/replays/"]:
            self.assertEqual(self.request(hidden)[0], 404)

    def test_independent_tabs_same_tick_retry_and_postgame(self):
        a = self.post("new", {})
        b = self.post("new", {"seed": 123})
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual(a["state"]["seed"], 40)
        self.assertEqual(b["state"]["seed"], 123)
        self.assertEqual(self.games[0].logs, self.root)
        msg = {"id": a["id"], "tick": 0, "action": {"kind": "ping", "angle": 90}}
        first = self.post("step", msg)
        self.assertEqual(first["tick"], 1)
        self.assertEqual(self.post("step", msg), first)
        self.post("step", dict(msg, action=None), 409)
        self.post("step", dict(msg, tick=2), 409)
        self.assertEqual([g.tick for g in self.games], [1, 0])
        end = self.post("step", dict(msg, tick=1, action=None))
        self.assertTrue(end["done"])
        self.assertEqual(self.post("step", dict(msg, tick=2, action=None)), end)
        self.post("step", dict(msg, id="unknown"), 404)

    def test_rematch_keeps_hidden_bot_and_new_map_respects_default(self):
        a = self.post("new", {})
        self.games[0].bot = "hunter"
        b = self.post("new", {"seed": 40, "previous": a["id"]})
        self.assertEqual(self.games[1].bot, "hunter")
        self.assertNotIn("hunter", json.dumps(b))
        self.post("step", {"id": a["id"], "tick": 0, "action": None}, 404)
        c = self.post("new", {"random": True, "previous": b["id"]})
        self.assertNotEqual(c["state"]["seed"], 40)
        self.assertEqual(self.games[-1].bot, "reader")

    def test_seed_40_against_handwritten_policy_through_replay(self):
        from submarine.gui_session import Session

        self.server.factory = Session
        self.server.bot = load_policy(
            Path(__file__).resolve().parents[1] / "strategies/ambush.json"
        )
        opening = self.post("new", {})
        snapshot = opening["state"]
        game_id = opening["id"]
        self.assertNotIn("result", snapshot)
        orders = [
            {"kind": "ping", "angle": 90},
            {"kind": "move", "to": [6, 10]},
            *([None] * 10),
            {"kind": "fire", "angle": 75},
        ]
        for action in orders:
            snapshot = self.post(
                "step", {"tick": snapshot["tick"], "action": action, "id": game_id}
            )
        self.assertEqual(snapshot["pos"], [6, 10])
        self.assertEqual(len(snapshot["sweeps"][-1]["echoes"]), 2)
        self.assertEqual(snapshot["outgoing"][0]["angle"], 75)
        # Bypass socket overhead on idle ticks, then verify the final replay over HTTP.
        for _ in range(snapshot["limit"]):
            if snapshot["done"]:
                break
            snapshot = self.server.dispatch(
                "/api/step", {"tick": snapshot["tick"], "action": None, "id": game_id}
            )
        result = self.post("step", {"tick": snapshot["tick"], "action": None, "id": game_id})[
            "result"
        ]
        self.assertEqual(result["bot"], self.server.bot.name)
        self.assertEqual(
            (self.root / result["filename"]).read_text(encoding="utf8"), result["report"]
        )
        rematch = self.post("new", {"seed": 40, "previous": game_id})
        self.assertEqual(rematch["state"], opening["state"])

    def test_invalid_requests_cannot_affect_clock(self):
        self.post("new", {}, 403, Origin="https://unrelated.invalid")
        self.post("new", {}, 403, Host="not-local.invalid")
        self.post("new", {}, 415, **{"Content-Type": "text/plain"})
        self.assertEqual(
            self.request("/api/new", b"{", {"Content-Type": "application/json"})[0], 400
        )
        for body in [[], {"seed": True}, {"random": True, "seed": 50}, {"bot": "hunter"}]:
            self.post("new", body, 400)
        self.assertFalse(self.games)
        game_id = self.post("new", {})["id"]
        for action in [
            False,
            {"kind": "fire", "angle": 13},
            {"kind": "ping", "angle": 15},
            {"kind": "move", "to": [1, 21]},
            {"kind": "move", "to": [True, 0]},
            {"kind": "move", "to": [5, 8], "queue": 1},
            {"kind": "reveal"},
        ]:
            self.post("step", {"id": game_id, "tick": 0, "action": action}, 400)
        self.assertEqual(self.games[0].tick, 0)

    def test_closed_or_abandoned_tabs_expire(self):
        a = self.post("new", {})["id"]
        b = self.post("new", {})["id"]
        self.post("close", {"id": a})
        self.assertFalse(self.server.expired(self.server.last_activity + 100))
        self.post("close", {"id": b})
        self.assertTrue(self.server.expired(self.server.last_activity + 100))
        for _ in range(MAX_SESSIONS + 2):
            self.post("new", {})
        self.assertEqual(len(self.server.sessions), MAX_SESSIONS)
        self.assertTrue(self.server.expired(self.server.last_activity + IDLE + 1))

    def test_cli_reads_policy_and_modes(self):
        path = self.root / "script.json"
        path.write_text(json.dumps({"名称": "静息", "规则": [{"名称": "听", "动作": "等待"}]}))
        args = parse_args(
            [
                "--no-open",
                "--policy",
                str(path),
                "--mode",
                "listen",
                "--variant",
                "wake",
                "--port",
                "9999",
            ]
        )
        self.assertEqual(
            (args.bot.name, args.mode, args.variant, args.port, args.no_open),
            ("静息", "listen", "wake", 9999, True),
        )
