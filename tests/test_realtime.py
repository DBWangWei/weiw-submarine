import unittest

from submarine import game
from submarine.sea import Chart


class ClockTests(unittest.TestCase):
    def setUp(self):
        self.g = game.Game(Chart(21), [(4, 10), (12, 10)])

    def test_cruise_changes_course_during_reload(self):
        g = self.g
        g.step({0: game.Order("move", 90)})
        g.step({0: game.Order("ping", 90)})
        g.step({0: game.Order("move", 0)})
        self.assertGreater(g.view(0).sonar, 0)
        g.advance(game.MOVE * 2 - 3)
        self.assertEqual(g.view(0).pos, (4, 8))
        g.step({0: game.Order("stop")})
        g.advance(game.MOVE * 2)
        self.assertEqual(g.view(0).pos, (4, 8))

    def test_passive_escalation_includes_silent_boats(self):
        g = game.Game(Chart(21), [(0, 0), (20, 20)], rules=game.Rules(mode="listen"))
        g.advance(240 * game.HZ)
        self.assertTrue(g.stats[0].first_clue)
        self.assertFalse(g.stats[0].contacts)
        self.assertEqual(g.inset, 0)

    def test_depot_is_more_valuable_than_remote_surface(self):
        g = game.Game(Chart(21), [(0, 0), (10, 10)], rules=game.Rules(mode="depot"))
        g.advance(140 * game.HZ)
        for b in g.boats:
            b.power = 1
        g.step({0: game.Order("surface"), 1: game.Order("surface")})
        g.advance(game.REFILL)
        self.assertLess(g.view(0).power, g.view(1).power)
        self.assertEqual(g.view(1).power, g.rules.capacity)

    def test_ghost_present_on_rescan_from_second_origin(self):
        g = game.Game(
            Chart(21, frozenset({(10, 10)})), [(4, 10), (15, 10)], rules=game.Rules(clutter=1)
        )
        g.step({0: game.Order("ping", 90)})
        self.assertEqual(len(g.view(0).sweeps[-1].echoes), 1)
        g.step({0: game.Order("move", 0)})
        g.advance(game.MOVE - 1)
        g.step({0: game.Order("stop")})
        g.advance(game.SONAR)
        g.step({0: game.Order("ping", 90)})
        self.assertNotEqual(g.view(0).sweeps[0].origin, g.view(0).sweeps[1].origin)
        self.assertIn(105, [e.angle for e in g.view(0).echoes])

    def test_match_times_out_without_score_tiebreaker(self):
        g = game.Game(Chart(21), [(0, 0), (20, 20)], rules=game.Rules(mode="none"))
        g.advance(game.LIMIT)
        self.assertTrue(g.done)
        self.assertEqual(len(g.live), 2)

    def test_coasting_into_an_armed_torpedo_triggers_homing_between_steps(self):
        g = game.Game(Chart(21), [(4, 10), (5, 8)])
        g.step({0: game.Order("fire", 90), 1: game.Order("move", 180)})
        g.advance(game.MOVE - 1)
        self.assertEqual(g.view(1).pos, (5, 9))
        self.assertEqual(g.view(1).hp, 1)

    def test_depot_never_reduces_charge_when_surfacing_early(self):
        g = game.Game(Chart(21), [(0, 0), (10, 10)], rules=game.Rules(mode="depot"))
        g.advance(game.ENDGAME)
        g.boats[0].power = 16
        g.step({0: game.Order("surface")})
        g.advance(game.REFILL)
        self.assertGreaterEqual(g.view(0).power, 16)
