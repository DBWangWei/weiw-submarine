import unittest

from submarine import bots, game, review
from submarine.sea import Chart


def scenario(**kw):
    return game.Game(Chart(21), [(3, 10), (11, 10)], 5, game.Rules(**kw))


class Counterplay(unittest.TestCase):
    def test_water_mines_not_public_until_scanned(self):
        g = scenario()
        g.field.active = {(7, 10)}
        self.assertFalse(g.view(0).mines)
        for _ in range(3):
            g.step({0: game.Order("ping", 90)})
            g.advance(game.SONAR)
        self.assertIn((7, 10), g.view(0).mines)
        self.assertNotIn((7, 10), g.view(1).mines)
        self.assertEqual(g.stats[0].contacts, 3)

    def test_mine_blast_costs_power_not_hull_and_only_once(self):
        g = scenario()
        g.field.active = {(4, 10)}
        g.step({0: game.Order("move", 90)})
        g.advance(game.MOVE - 1)
        self.assertEqual(g.view(0).power, 32 - 1 - 8)
        self.assertEqual(g.view(0).hp, 2)
        self.assertNotIn((4, 10), g.field.active)
        self.assertIn("mine", [s.kind for s in g.view(1).sounds])
        self.assertIn("触雷", review.report(g, 5, ["human", "camp"]))

    def test_permanent_silence_is_costly_but_short_ambush_is_free(self):
        g = scenario()
        g.advance(20 * game.HZ - 1)
        self.assertEqual(g.view(0).power, 32)
        g.step({})
        self.assertEqual(g.view(0).power, 30)
        self.assertEqual(g.view(1).sounds[0].kind, "pump")
        g.advance(10 * game.HZ)
        self.assertEqual(g.view(0).power, 26)
        self.assertIn("辅助", review.report(g, 5, ["human", "camp"]))
        g.advance(50 * game.HZ)
        self.assertEqual(g.stats[0].surfaces, 1)

    def test_only_successful_scan_or_actual_displacement_resets(self):
        g = scenario()
        g.advance(19 * game.HZ)
        g.step({0: game.Order("ping", 90), 1: game.Order("move", 90)})
        self.assertEqual(g.view(0).idle, 0)
        self.assertGreater(g.view(1).idle, 19 * game.HZ)
        g.advance(game.MOVE - 1)
        self.assertEqual(g.view(1).idle, 0)

    def test_control_variant_has_no_hazards(self):
        g = scenario(density=0, idle_cost=False)
        g.advance(100 * game.HZ)
        self.assertEqual(g.view(1).power, 32)
        self.assertFalse(g.field.active)
        self.assertEqual(g.stats[0].first_clue, None)

    def test_pilot_avoids_detected_mine_only(self):
        g = scenario()
        g.field.active = {(4, 10)}
        pilot = bots.Pilot("tracker", 7)
        self.assertEqual(pilot.move(g.view(0), 90).angle, 90)
        g.boats[0].mines.add((4, 10))
        self.assertNotEqual(pilot.move(g.view(0), 90).angle, 90)

    def test_wake_experiment_only_exposes_restarts_after_a_long_stop(self):
        for enabled, delay in ((False, 14), (True, 0), (True, 14)):
            g = scenario(restart_noise=enabled)
            g.advance(delay * game.HZ)
            g.step({0: game.Order("move", 90)})
            g.advance(game.MOVE - 1)
            self.assertEqual(bool(g.view(1).sounds), enabled and delay > 0)
            if g.view(1).sounds:
                self.assertEqual(g.view(1).sounds[0].kind, "restart")
