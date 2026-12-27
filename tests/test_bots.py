import unittest
from dataclasses import fields

from submarine import bots, game
from submarine.sea import Chart


class Trials(unittest.TestCase):
    def test_unlucky_spawn_seed(self):
        for seed in [1252, 1623, 0, 1, 2, 3]:
            g = game.match(21, 2, seed)
            self.assertEqual(len(g.live), 2)
            self.assertNotIn("boats", (f.name for f in fields(g.view(1))))

    def test_input_changes_are_recorded(self):
        g = game.match(21, 2, 0)
        g.step({0: game.Order("move", 0)})
        g.step({0: game.Order("stop")})
        self.assertEqual([e["angle"] for e in g.events if e["kind"] == "steer"], [0, None])

    def test_ai_does_not_see_hidden_targets(self):
        for style in bots.STYLES:
            choices = []
            for other in [(1, 1), (8, 15)]:
                g = game.Game(Chart(21), [(10, 10), other])
                choices.append(bots.Pilot(style, 3).order(g.view(0)))
            self.assertEqual(choices[0], choices[1])

    def test_silent_does_not_scan(self):
        g = bots.run(7, "ring", ["silent", "hunter"])
        self.assertEqual(g.stats[0].pings, 0)
        self.assertGreater(g.stats[1].pings, 0)

    def test_deterministic(self):
        g = bots.run(14, "ring", ["hunter", "hunter"])
        self.assertTrue(g.done)
        self.assertEqual(g.events, bots.run(14, "ring", ["hunter", "hunter"]).events)

    def test_reaction_to_threat_overrides_search(self):
        from dataclasses import replace

        pilot = bots.Pilot("hunter", 7)
        g = game.Game(Chart(21), [(10, 10), (20, 20)])
        v = replace(g.view(0), threats=(((5, 10), 90),), tick=26)
        self.assertIn(pilot.order(v), (game.Order("move", 0), game.Order("move", 180)))

    def test_tracker_saves_active_ping_during_long_reload(self):
        from dataclasses import replace

        g = game.Game(Chart(21), [(10, 10), (20, 20)])
        v = replace(g.view(0), tick=26, reload=30 * game.HZ)
        self.assertNotEqual(bots.Pilot("tracker", 7).order(v).kind, "ping")
        self.assertEqual(bots.Pilot("tracker", 7).order(replace(v, reload=0)).kind, "ping")

    def test_reader_baits_an_opponent_that_replies_to_pings(self):
        from dataclasses import replace

        from submarine.tracks import Sweep

        pilot = bots.Pilot("reader", 7)
        g = game.Game(Chart(21), [(10, 10), (18, 10)])
        v = g.view(0)
        for tick in range(1, 25):
            s = Sweep(1, v.pos, 90, ())
            sounds = (game.Sound("fire", 90),) if tick == 8 else ()
            pilot.listen(replace(v, tick=tick, sounds=sounds, sweeps=(s,)))
        self.assertEqual(pilot.notes.replies["fire"], 1)
        move = pilot.order(replace(v, tick=210, sweeps=(Sweep(209, v.pos, 90, ()),)))
        self.assertIn(move, (game.Order("move", 0), game.Order("move", 180)))

    def test_drift_stress_bot_does_not_wait_until_penalty(self):
        g = game.Game(Chart(21), [(8, 10), (20, 20)])
        pilot = bots.make_pilot("drift", 17)
        for _ in range(20 * game.HZ):
            order = pilot.order(g.view(0))
            g.step({0: order} if order else {})
        self.assertEqual(g.stats[0].pump_events, 0)
        self.assertEqual(sum(e["kind"] == "move" for e in g.events), 1)
        self.assertIsNone(g.view(0).heading)
