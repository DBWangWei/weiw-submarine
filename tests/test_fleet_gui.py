"""Fleet setup, seeded variation, point-to-lay orders and the private film timeline."""

import json
import tempfile
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from submarine import arena_ai, movie
from submarine.arena import Arena, Shot
from submarine.fleet_recording import complete
from submarine.gui_server import GameServer, RequestError


class FleetGuiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch.object(
            ThreadingHTTPServer, "__init__", lambda self, *a: setattr(self, "server_port", 0)
        ):
            self.server = GameServer(logs=Path(tmp.name), bot="camp")
        self.addCleanup(self.server.speech.close)
        self.key = self.server.dispatch("/api/new", {})["id"]
        self.match = self.server.sessions[self.key]
        self.setup = {
            "id": self.key,
            "seed": 40,
            "mode": "ctf",
            "teams": 2,
            "human": False,
            "styles": ["runner", "runner", "escort", "escort", "minelayer", "minelayer"],
        }

    def start(self, **options):
        return self.server.dispatch("/api/arena/new", {**self.setup, **options})

    def step(self, action=None, **extra):
        return self.server.dispatch(
            "/api/arena/step",
            {"id": self.key, "tick": self.match.arena.tick, "action": action, **extra},
        )

    def test_lock_is_checked_for_every_team_and_unlocked_lineups_stay_independent(self):
        self.start(mirror=True)
        triple = {"teams": 3, "mode": "tdm", "styles": ["defender"] * 3 + ["scout"] * 3}
        self.start(mirror=True, **triple)
        asymmetric = dict(triple, styles=["defender"] * 3 + ["scout", "scout", "escort"])
        for bad in [
            asymmetric,
            dict(triple, styles=["scout"] * 5),
            {"human": True},
            {"mirror": 1},
            {"mode": "ffa"},
            {"styles": [[], "escort"]},
        ]:
            with self.subTest(bad=bad), self.assertRaises(RequestError):
                self.start(**{"mirror": True, **bad})
        self.assertEqual(
            [b["style"] for b in self.start(**asymmetric)["boats"]], asymmetric["styles"]
        )

    def test_random_by_default_fixed_on_request_and_terrain_stays_identical(self):
        with patch("submarine.gui_server.secrets.randbelow", side_effect=[1, 9]):
            first = self.start()
            second = self.start()
        self.assertEqual((first["battleSeed"], second["battleSeed"]), (1, 9))
        self.assertEqual(first["mines"], second["mines"])
        self.assertEqual(first["rocks"], second["rocks"])
        self.assertNotEqual(first["boats"], second["boats"])
        self.assertEqual(first, self.start(battleSeed=1))
        for bad in [-1, True, "40", [], 100_000_000, 0.5]:
            with self.assertRaises(RequestError):
                self.start(battleSeed=bad)
        self.assertEqual(self.start(battleSeed=0)["battleSeed"], 0)

    def test_nonzero_captain_can_move_and_assign_an_escort_on_the_same_tick(self):
        state = self.start(human=True, humanSeat=3)
        game = self.match.arena
        self.assertEqual(state["humanSeat"], 3)
        self.assertEqual([b.style for b in game.boats].count("human"), 1)
        self.assertEqual(state["boats"][3]["style"], "human")
        self.assertEqual(state["home"], game.bases[1])
        self.assertIsNone(state["boats"][0]["pos"])
        game.mines.clear()
        game.boats[3].pos = (14, 10)
        game.boats[1].pos, game.boats[5].pos = (15, 10), (19, 10)
        decisions = {}

        def pilot(arena, i):
            decisions[i] = arena.view(i)["boats"][i]["order"]

        with patch.object(arena_ai, "decide", side_effect=pilot):
            frame = self.step(
                {"kind": "move", "to": [12, 10]},
                teamOrder={"target": "all", "order": "split"},
            )
            self.assertEqual(decisions, {0: None, 1: "escort", 2: None, 4: None, 5: "recover"})
            self.assertEqual(frame["boats"][3]["progress"], 1)
            event = frame["events"][-1]
            self.assertEqual((event["actor"], event["kind"], event["escort"]), (3, "command", 1))
            self.assertFalse(game.view(0)["events"])
            frame = self.step(teamOrder={"target": 1, "order": "defend"})
            self.assertEqual(frame["boats"][1]["order"], "defend")
            self.assertEqual(frame["boats"][5]["order"], "recover")
            frame = self.step(teamOrder={"target": "all", "order": "attack"})
            self.assertEqual([frame["boats"][i]["order"] for i in (1, 5)], ["attack", "attack"])
            frame = self.step(teamOrder={"target": "all", "order": "auto"})
            self.assertEqual(frame["boats"][3]["pos"], (13, 10))
            self.assertEqual([frame["boats"][i]["order"] for i in (1, 5)], ["auto", "auto"])

    def test_vision_options_apply_to_all_seats_and_bad_requests_preserve_the_game(self):
        frame = self.start(human=True, humanSeat=3, sharedMap=False, allyDelayTicks=8)
        self.assertFalse(frame["sharedMap"])
        self.assertEqual(frame["allyDelayTicks"], 8)
        game = self.match.arena
        for i, j in ((3, 1), (1, 3), (2, 4)):
            other = game.view(i)["boats"][j]
            self.assertIsNone(other["pos"])
            self.assertIsNone(other["hp"])
        for invalid in [
            {"sharedMap": 0},
            {"sharedMap": "false"},
            {"allyDelayTicks": 9},
            {"allyDelayTicks": -1},
            {"allyDelayTicks": 1.5},
            {"allyDelayTicks": True},
        ]:
            with self.assertRaises(RequestError):
                self.start(human=True, **invalid)
            self.assertIs(self.match.arena, game)
        start = game.boats[1].pos
        for _ in range(8):
            frame = self.step()
        self.assertEqual(frame["boats"][1]["pos"], start)
        self.assertIsNone(frame["boats"][1]["hp"])
        self.assertTrue(self.start(human=True)["sharedMap"])

    def test_invalid_seats_and_team_orders_never_advance_the_round(self):
        for seat in (-1, 6, True, 1.0, "3", None):
            with self.subTest(seat=seat), self.assertRaises(RequestError):
                self.start(human=True, humanSeat=seat)
        with self.assertRaises(RequestError):
            self.start(humanSeat=1)
        command = {"target": "all", "order": "attack"}
        self.start()
        with self.assertRaises(RequestError):
            self.step(teamOrder=command)
        before = self.start(mode="tdm", teams=3, human=True, humanSeat=5)
        for bad in (
            {},
            "attack",
            dict(command, target=5),
            dict(command, target=0),
            dict(command, target=True),
            dict(command, target=2.0),
            dict(command, strategy="runner"),
            dict(command, order="split"),
            dict(command, order="recover"),
            dict(command, order="resupply"),
        ):
            with self.subTest(bad=bad), self.assertRaises(RequestError):
                self.step({"kind": "stop"}, teamOrder=bad)
        self.assertEqual(before, self.match.arena.state())
        self.assertEqual(len(self.match.recording.frames), 1)
        state = self.step(teamOrder=command)
        self.assertEqual(state["boats"][2]["order"], "attack")
        self.match.arena._damage(5)
        self.match.arena._damage(5)
        with self.assertRaises(RequestError):
            self.step(teamOrder=command)
        self.assertEqual(self.match.arena.tick, 1)

    def test_export_at_midgame_matches_every_tick_of_the_live_round(self):
        self.start(battleSeed=1)
        for _ in range(84):
            self.step()
        before = self.match.arena.state()

        def encoder(data, target, **options):
            self.assertFalse(self.server.lock.locked())
            self.assertEqual(options, {"effects": False, "music": "pearl", "lang": "zh-HK"})
            self.video = data
            target.write_bytes(b"film")

        with patch.object(movie, "render_fleet", side_effect=encoder):
            result = self.server.export(
                "fleet",
                {
                    "id": self.key,
                    "lang": "zh-HK",
                    "music": True,
                    "theme": "pearl",
                    "effects": False,
                },
            )
        self.assertEqual(result, b"film")
        self.assertEqual(before, self.match.arena.state())
        self.assertEqual(self.video["battleSeed"], 1)
        self.assertTrue(self.video["frames"][-1]["done"])
        self.assertEqual(len(self.video["frames"]), self.video["duration"] + 1)
        while not self.match.arena.done:
            self.step()
        self.step()
        replay = complete(self.match.recording.snapshot(self.match.arena))
        self.assertEqual(replay, self.video)
        self.assertTrue(
            any(e["kind"] == "recover" for frame in replay["frames"] for e in frame["events"])
        )
        self.assertTrue(all(e["tick"] == f["tick"] for f in replay["frames"] for e in f["events"]))
        self.assertNotIn(self.key, json.dumps(replay))

    def test_no_private_film_until_human_finished_and_no_caller_supplied_timeline(self):
        with patch.object(movie, "render_fleet") as encode:
            with self.assertRaises(RequestError):
                self.server.export("fleet", {"id": self.key})
            state = self.start(human=True)
            self.assertIsNone(state["boats"][1]["pos"])
            for body in [
                {"id": self.key},
                {"id": "other"},
                {"id": self.key, "name": "replay"},
                {"id": self.key, "playback": state},
            ]:
                with self.assertRaises(RequestError):
                    self.server.export("fleet", body)
            encode.assert_not_called()
            self.match.arena.limit = 1
            self.step()
            encode.side_effect = lambda data, file, **kw: file.write_bytes(b"ok")
            self.assertEqual(self.server.export("fleet", {"id": self.key}), b"ok")
            self.assertIsNotNone(encode.call_args.args[0]["frames"][0]["boats"][1]["pos"])

    @patch.object(arena_ai, "decide", return_value=None)
    def test_point_to_lay_orders_follow_normal_motion_and_can_be_cancelled(self, _pilot):
        self.start(human=True)
        game = self.match.arena
        game.mines.clear()
        boat = game.boats[0]
        self.assertIsNone(self.step({"kind": "lay", "to": [7, 10]})["boats"][0]["deploy"])
        self.step({"kind": "move", "to": game.depots[0]})
        for _ in range(4 * game.move_ticks - 1):
            self.step()
        self.assertEqual((boat.loading, boat.stock), (4 * game.hz, 0))
        for _ in range(game.load_ticks):
            self.step()
        self.assertEqual((boat.pos, boat.stock), ((6, 10), 3))
        self.step({"kind": "lay", "to": [7, 10]})
        self.assertEqual(boat.deploy, (7, 10))
        self.assertIsNone(game.view(1)["boats"][0]["deploy"])
        self.step({"kind": "stop"})
        self.assertIsNone(boat.deploy)
        self.step({"kind": "lay", "to": [7, 10]})
        for _ in range(game.move_ticks - 1):
            self.step()
        self.assertEqual((boat.pos, boat.lay, boat.stock), ((7, 10), 2, 3))
        self.step()
        self.assertFalse(game.mines)
        self.step()
        self.assertEqual((game.mines, boat.active, boat.stock), ({(7, 10): 0}, 1, 2))
        for bad in [{"kind": "lay", "to": [-1, 0]}, {"kind": "lay", "to": [0, 0], "timer": 0}]:
            with self.assertRaises(RequestError):
                self.step(bad)


class VariationTests(unittest.TestCase):
    def test_constant_external_orders_still_have_fair_traffic_variation(self):
        def pilot(arena, i):
            return {"kind": "move", "to": [10, 10]} if not arena.tick else None

        winners = set()
        with patch.object(arena_ai, "decide", side_effect=pilot):
            for seed in range(12):
                game = Arena(40, "duel", ["scout"] * 2, 2, False, battle_seed=seed)
                game.boats[0].pos, game.boats[1].pos = (9, 10), (11, 10)
                for _ in range(game.move_ticks):
                    game.step()
                self.assertEqual(sorted(b.energy for b in game.boats), [47, 48])
                winners.update(i for i, b in enumerate(game.boats) if b.pos == (10, 10))
        self.assertEqual(winners, {0, 1})

    def test_seeker_chooses_only_equally_close_targets_without_any_miss_roll(self):
        outcomes = set()
        for seed in range(12):
            game = Arena(40, "ffa", ["scout"] * 4, 2, False, battle_seed=seed)
            for b, p in zip(game.boats, [(8, 10), (10, 9), (10, 11), (11, 11)]):
                b.pos = p
            shot = Shot(0, (8, 10), ((9, 10), (10, 10)), None, 90, 0, index=1, progress=2)
            self.assertFalse(game._fly(shot))
            victims = [i for i, b in enumerate(game.boats) if b.hp == 1]
            self.assertEqual(len(victims), 1)
            outcomes.add(victims[0])
        self.assertEqual(outcomes, {1, 2})

    def test_formation_does_not_change_chart_mines_or_put_boats_into_danger(self):
        for mode, n, teams in [("duel", 2, 2), ("ctf", 10, 2), ("tdm", 10, 5), ("ffa", 10, 2)]:
            base = Arena(40, mode, ["scout"] * n, teams, False)
            for seed in range(12):
                game = Arena(40, mode, ["scout"] * n, teams, False, battle_seed=seed)
                self.assertEqual(game.mines, base.mines)
                self.assertEqual(game.chart, base.chart)
                self.assertEqual(len(set(game.starts)), n)
                for p, q in zip(base.starts, game.starts):
                    self.assertLessEqual(max(abs(x - y) for x, y in zip(p, q)), 1)
                    self.assertTrue(game.chart.can_move(p, q))
                    self.assertNotIn(q, game.mines)
