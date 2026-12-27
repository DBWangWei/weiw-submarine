"""Map sharing and delayed ally reports belong to the referee, including for bots."""

import unittest
from unittest.mock import patch

from submarine.arena import HZ, Arena
from submarine.sea import Chart


class TeamVisionTests(unittest.TestCase):
    def setUp(self):
        pilots = patch("submarine.arena_ai.decide", return_value=None)
        pilots.start()
        self.addCleanup(pilots.stop)

    def match(self, **options):
        game = Arena(40, "ctf", ["runner"] * 6, 2, True, **options)
        game.chart = Chart(21)
        game.mines.clear()
        for b, point in zip(game.boats, [(1, 6), (17, 5), (9, 5), (19, 8), (2, 11), (19, 15)]):
            b.pos = point
        return game

    def test_default_map_joins_sonar_mines_contacts_and_helm(self):
        g = self.match()
        g.mines[(12, 5)] = 1
        g._ping(2, 90)
        g._act(2, {"kind": "fire", "angle": 90})
        g.boats[2].route = [(10, 5)]
        for i in [0, 2, 4]:
            v = g.view(i)
            self.assertTrue(v["sharedMap"])
            self.assertEqual(v["boats"][1]["pos"], (17, 5))
            self.assertEqual(v["boats"][2]["route"], [(10, 5)])
            self.assertEqual(v["mines"], [(12, 5)])
            self.assertEqual(v["pings"][0]["echoes"], ((17, 5),))
            self.assertIn("path", v["shots"][0])
        self.assertNotIn("intent", g.view(1)["boats"][2])

    def test_private_maps_isolate_every_seat_even_with_zero_lag(self):
        g = self.match(shared_map=False, ally_delay_ticks=0)
        g.mines[(12, 5)] = 1
        g._ping(2, 90)
        g._act(2, {"kind": "fire", "angle": 90})
        g.boats[2].hp = 1
        g.boats[2].loading = 8
        g.boats[2].route = [(10, 5)]
        g.boats[2].deploy = (10, 5)
        for i in [0, 4]:
            v = g.view(i)
            friend = v["boats"][2]
            self.assertEqual(friend["pos"], (9, 5))
            for field in (
                "hp",
                "style",
                "energy",
                "stock",
                "lay",
                "loading",
                "active",
                "heading",
                "grab",
                "respawn",
                "order",
                "kills",
                "deploy",
                "ammo",
                "cooldown",
                "sonar",
                "refill",
                "carry",
            ):
                self.assertIsNone(friend[field], field)
            self.assertNotIn("intent", friend)
            self.assertEqual(friend["route"], [])
            self.assertIsNone(v["boats"][1]["pos"])
            for field in ("events", "shots", "pings", "mines", "deployed"):
                self.assertEqual(v[field], [], field)
            self.assertTrue(g.path(i, (12, 5)))
        self.assertFalse(g.path(2, (12, 5)))
        self.assertEqual(g.view(2)["boats"][1]["pos"], (17, 5))
        self.assertEqual(g.view(None)["boats"][2]["hp"], 1)
        # A bot on the opposing side has an independent sonar channel too.
        g._ping(1, 270)
        self.assertEqual(g.view(1)["boats"][2]["pos"], (9, 5))
        self.assertIsNone(g.view(3)["boats"][2]["pos"])
        self.assertFalse(g.view(3)["pings"])

    def test_delay_is_exact_for_moving_and_sunken_boats(self):
        for lag in range(2 * HZ + 1):
            g = self.match(shared_map=False, ally_delay_ticks=lag)
            snapshots = []
            for tick in range(17):
                if tick == 9:
                    g._damage(2)
                    g._damage(2)
                g.boats[2].pos = (2 + tick, 3)
                snapshots.append(g.boats[2].pos if tick < 9 else None)
                expected = snapshots[tick - lag] if tick >= lag else None
                for i in (0, 4):
                    view = g.view(i)
                    self.assertEqual(view["boats"][2]["pos"], expected, (lag, tick))
                    self.assertFalse([e for e in view["events"] if e["actor"] == 2])
                g.step()
            self.assertEqual(len(g._reports), lag)

    def test_local_incoming_shots_surface_and_flag_detection_do_not_relay(self):
        g = self.match(shared_map=False, ally_delay_ticks=HZ)
        g.boats[1].pos = (14, 5)
        g._act(1, {"kind": "fire", "angle": 270})
        self.assertTrue(g.view(2)["shots"])
        self.assertFalse(g.state()["shots"])
        self.assertIsNone(g.view(2)["boats"][1]["pos"])
        for field, value in (("refill", 8), ("carry", 0)):
            setattr(g.boats[1], field, value)
            self.assertIsNone(g.state()["boats"][1]["pos"])
            self.assertEqual(g.view(2)["boats"][1]["pos"], (14, 5))
            setattr(g.boats[1], field, 0 if field == "refill" else None)
        # A locally visible attacker must not relay a teammate's damage or coordinates.
        g.boats[1].pos = (3, 6)
        g._event(1, "hit", g.boats[4].pos, 4)
        self.assertFalse(g.state()["events"])
        self.assertEqual(g.view(4)["events"][-1]["kind"], "hit")

    def test_split_and_route_planning_cannot_query_live_ally_positions(self):
        g = self.match(shared_map=False, ally_delay_ticks=2)
        cmd = {"target": "all", "order": "split"}
        self.assertFalse(g.valid_team_order(cmd))
        g.boats[2].pos = (2, 6)
        g.step()
        g.step()
        g.boats[2].pos, g.boats[4].pos = g.boats[4].pos, g.boats[2].pos
        g.boats[2].refill = 3
        g.boats[4].pos = (3, 6)
        before = g.path(0, (5, 6))
        g.boats[4].pos = (6, 11)
        self.assertEqual(before, g.path(0, (5, 6)))
        frame = g.step(team_order=cmd)
        self.assertEqual(frame["assignments"], {2: "escort", 4: "recover"})
        self.assertEqual(g.view(2)["boats"][2]["order"], "escort")
        self.assertIsNone(g.view(4)["boats"][2]["order"])
        self.assertFalse(g.view(2)["events"])
        self.assertFalse(g.view(4)["assignments"])

    def test_invalid_settings_cannot_disable_the_delay_accidentally(self):
        for field, values in [
            ("ally_delay_ticks", [-1, 2 * HZ + 1, True, 1.2]),
            ("shared_map", [None, 0, "no"]),
        ]:
            for value in values:
                with self.assertRaises(ValueError):
                    self.match(**{field: value})


class MixedFleetTests(unittest.TestCase):
    def test_ten_boat_matches_with_real_pilots_and_changing_commands(self):
        from submarine.arena_ai import STYLES

        for mode, teams, seat, delay in (
            ("ctf", 2, 9, 8),
            ("ctf", 2, 4, 0),
            ("tdm", 5, 7, 4),
            ("tdm", 3, 8, 3),
        ):
            with self.subTest(mode=mode, teams=teams, seat=seat, delay=delay):
                game = Arena(
                    12,
                    mode,
                    (list(STYLES) * 2)[:10],
                    teams,
                    True,
                    human_seat=seat,
                    shared_map=False,
                    ally_delay_ticks=delay,
                )
                while not game.done:
                    tick = game.tick
                    role = ("attack", "defend", "split", "auto")[(tick // 40) % 4]
                    command = {"target": "all", "order": role}
                    if tick % 40 or not game.valid_team_order(command):
                        command = None
                    action = (
                        {"kind": "ping", "angle": 90}
                        if tick % 100 == 0 and game.boats[seat].hp
                        else None
                    )
                    view = game.step(action, team_order=command)
                    if not view["spectating"]:
                        for i in game.team_orders:
                            self.assertIsNone(view["boats"][i]["hp"])
                            self.assertNotIn("intent", view["boats"][i])
                    live = [b.pos for b in game.boats if b.hp]
                    self.assertEqual(len(live), len(set(live)))
                    self.assertLessEqual(game.tick, game.limit)
