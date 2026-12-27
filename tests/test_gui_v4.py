"""Exercise the GUI dispatch layer directly. No listening socket, cloud or user files."""

import io
import json
import logging
import tempfile
import unittest
from dataclasses import replace
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from submarine import doubao, gui_storage
from submarine.gui_server import GameServer, RequestError
from submarine.gui_session import _path
from submarine.sea import DIRS, Chart, add, delta

PRETEND_KEY = "offline-gui-v4-credential-sentinel"


class GuiV4Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.logs = Path(tmp.name)
        self.output = io.StringIO()
        logger = logging.getLogger("submarine")
        handler = logging.StreamHandler(self.output)
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        for stub in (
            patch.object(doubao, "os"),
            patch.object(doubao, "HTTPSConnection", side_effect=AssertionError("network call")),
            patch("submarine.gui_server.voice_local.available", return_value=False),
        ):
            stub.start()
            self.addCleanup(stub.stop)
        doubao.os.getenv.return_value = PRETEND_KEY
        self.server = self.offline_server()

    def offline_server(self):
        def skip_socket(server, *args):
            server.server_port = 0

        with patch.object(ThreadingHTTPServer, "__init__", skip_socket):
            server = GameServer(logs=self.logs, bot="camp")
        self.addCleanup(server.speech.close)
        return server

    def tearDown(self):
        self.assertNotIn(PRETEND_KEY, self.output.getvalue())
        for path in self.logs.iterdir():
            if path.is_file():
                self.assertNotIn(PRETEND_KEY.encode(), path.read_bytes())
        doubao.HTTPSConnection.assert_not_called()

    def post(self, endpoint, **params):
        result = self.server.dispatch("/api/" + endpoint, params)
        self.assertNotIn(PRETEND_KEY, json.dumps(result))
        return result

    def rejected(self, status, endpoint, **params):
        with self.assertRaises(RequestError) as error:
            self.post(endpoint, **params)
        self.assertEqual(error.exception.status, status)

    def test_settings_persist_across_instances_and_reject_unknown_values(self):
        defaults = self.post("settings")
        edited = dict(
            defaults,
            language="cantonese",
            followVoice=False,
            voice="indian",
            autoIntel=False,
            music=True,
            theme="pearl",
            effects=False,
        )
        self.assertEqual(self.post("settings", settings=edited), edited)
        fresh = self.offline_server()
        self.assertEqual(fresh.dispatch("/api/settings", {}), edited)
        for bad in (
            {"language": "en-GB"},
            {"language": []},
            {"theme": "../music"},
            {"autoIntel": 0},
            {"music": 1},
            {"effects": "no"},
            {"followVoice": None},
        ):
            self.rejected(400, "settings", settings={**edited, **bad})
        self.assertEqual(self.post("settings"), edited)

    def test_upgrade_keeps_existing_independent_voice_and_controls(self):
        old = {
            "guided": False,
            "history": True,
            "fixes": 7,
            "speech": False,
            "rate": 1.25,
            "threshold": 5,
            "voice": "tobias",
        }
        (self.logs / gui_storage.PREFS).write_text(json.dumps(old), encoding="utf8")
        self.assertEqual(
            self.post("settings"), {**gui_storage.DEFAULTS, **old, "followVoice": False}
        )

    def test_arena_human_tick_fog_and_independent_duel(self):
        match = self.post("new")
        key = match["id"]
        args = {
            "id": key,
            "mode": "ctf",
            "styles": ["runner", "scout", "escort", "minelayer"],
            "teams": 2,
            "human": True,
            "seed": 40,
        }
        self.rejected(409, "arena/step", id=key, tick=0, action=None)
        initial = self.post("arena/new", **args)
        self.assertEqual(
            (initial["mode"], initial["tick"], initial["flags"]), ("ctf", 0, [None, None])
        )
        self.assertIsNone(initial["boats"][1]["pos"])
        self.assertIsNotNone(initial["boats"][2]["pos"])
        self.rejected(400, "arena/step", id=key, tick=0, action={"kind": "ping", "angle": 5})
        current = self.post("arena/step", id=key, tick=0, action={"kind": "ping", "angle": 90})
        self.assertEqual(current["tick"], 1)
        self.assertTrue(any(p["actor"] == 0 for p in current["pings"]))
        self.rejected(409, "arena/step", id=key, tick=0, action=None)
        self.assertEqual(self.post("view", id=key), match["state"])
        self.post("close", id=key)
        self.rejected(404, "arena/new", **args)
        self.rejected(404, "arena/step", id=key, tick=1, action=None)
        self.rejected(404, "view", id=key)

    def test_spectators_can_advance_but_cannot_issue_commands(self):
        key = self.post("new")["id"]
        args = {
            "id": key,
            "mode": "tdm",
            "teams": 2,
            "seed": 3,
            "human": False,
            "styles": ["aggressive", "defender", "scout", "intercept"],
        }
        for invalid in (
            {"mode": "unknown"},
            {"mode": "duel"},
            {"mode": "ctf", "teams": 3},
            {"styles": ["unknown", "aggressive"]},
            {"styles": ["runner"] * 11},
            {"human": 1},
            {"teams": 1},
            {"seed": True},
        ):
            self.rejected(400, "arena/new", **{**args, **invalid})
        state = self.post("arena/new", **args)
        self.assertTrue(all(b["pos"] is not None for b in state["boats"]))
        self.rejected(400, "arena/step", id=key, tick=0, action={"kind": "stop"})
        self.assertEqual(self.post("arena/step", id=key, tick=0, action=None)["tick"], 1)

    def test_localized_views_are_read_only_and_preserve_original_cue_keys(self):
        match = self.post("new", _lang="en")
        key = match["id"]
        self.assertTrue(match["cloudVoice"])
        self.assertEqual(match["state"]["displayMessages"], [])
        action = {"kind": "surface"}
        self.rejected(400, "step", id=key, tick=0, action=action, _lang="xx")
        english = self.post("step", id=key, tick=0, action=action, _lang="en-US")
        self.assertIn(
            "Surfacing to resupply. Nearby enemies can see you.", english["displayMessages"]
        )
        hk = self.post("view", id=key, _lang="zh-HK")
        self.assertIn("上浮補給，附近敵艇可見我方位置", hk["displayMessages"])
        original = self.post("view", id=key, _lang="zh-CN")
        self.assertNotIn("displayMessages", original)
        self.assertIn("上浮补给，附近敌艇可见我方位置", original["messages"])
        for snapshot in (english, hk, self.post("view", id=key, _lang="en-IN")):
            self.assertEqual(snapshot["messages"], original["messages"])
            self.assertEqual(snapshot["tick"], 1)
            self.assertEqual(snapshot["pos"], original["pos"])
        self.rejected(400, "view", id=key, _lang="fr")

    def test_single_file_export_only_uses_finished_recordings(self):
        key = self.post("new")["id"]
        body = {"id": key, "lang": "en-GB", "theme": "monsoon", "music": True, "effects": False}
        # A paused game has no result. A caller cannot submit its own playback.
        for params in (body, dict(body, playback={"events": []}), dict(body, name="../other.md")):
            with self.assertRaises(RequestError) as error:
                self.server.export("html", params)
            self.assertEqual(error.exception.status, 400)
        game = self.server.sessions[key].game.game
        game.rules = replace(game.rules, limit_ticks=1)
        end = self.post("step", id=key, tick=0, action={"kind": "surface"}, _lang="en-GB")
        self.assertTrue(end["done"])
        self.assertEqual(end["displayResult"]["title"], "Draw")
        name = end["result"]["filename"]
        original = self.post("replay", name=name)
        translated = self.post("replay", name=name, _lang="en-GB")
        self.assertEqual(original["styles"][0], "玩家")
        self.assertEqual(translated["styles"][0], "Player")
        self.assertEqual(end["result"]["playback"], translated)
        self.assertEqual(self.post("view", id=key)["result"]["playback"], original)
        for params in (body, dict(body, name=name)):
            html = self.server.export("html", params).decode("utf8")
            self.assertTrue('<html lang="en-GB">' in html)
            self.assertTrue("data:audio/mpeg;base64," in html)
            self.assertFalse("script src=" in html or PRETEND_KEY in html or key in html)
            args = html.rsplit("ReplayFilm.open(", 1)[1]
            data, offset = json.JSONDecoder().raw_decode(args)
            options, _ = json.JSONDecoder().raw_decode(args[offset + 1 :].lstrip())
            self.assertEqual(data, translated)
            self.assertEqual(options["theme"], "monsoon")
            self.assertTrue(options["music"])
            self.assertFalse(options["effects"])
        for invalid in ({"theme": "../file"}, {"lang": "xxx"}, {"effects": 1}, {"music": "yes"}):
            with self.assertRaises(RequestError):
                self.server.export("html", {**body, **invalid})
        self.assertEqual(self.post("replay", name=name), original)


class RouteTests(unittest.TestCase):
    def test_adjacent_cells_and_unobstructed_rays_are_direct(self):
        chart, start = Chart(11), (5, 5)
        for direction, step in DIRS.items():
            with self.subTest(direction=direction):
                ray = [(start[0] + n * step[0], start[1] + n * step[1]) for n in range(1, 5)]
                self.assertEqual(_path(chart, set(), start, add(start, step)), ray[:1])
                self.assertEqual(_path(chart, set(), start, ray[-1]), ray)

    def test_routes_avoid_mines_and_minimize_diagonals_among_shortest_paths(self):
        chart, start = Chart(9), (1, 4)
        for target, mines, expected_diagonals in (
            ((7, 4), set(), 0),
            ((7, 6), set(), 2),
            ((7, 4), {(4, 4)}, 2),
            ((7, 5), {(3, 4), (5, 5)}, 3),
        ):
            with self.subTest(target=target, mines=mines):
                path = _path(chart, mines, start, target)
                self.assertEqual(len(path), 6)
                self.assertEqual(path[-1], target)
                self.assertTrue(mines.isdisjoint(path))
                steps = [delta(p, q) for p, q in zip([start, *path], path)]
                self.assertTrue(all(step in DIRS.values() for step in steps))
                self.assertEqual(sum(all(step) for step in steps), expected_diagonals)
        self.assertIsNone(_path(chart, {(7, 4)}, start, (7, 4)))
