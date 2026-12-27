import unittest

from submarine import game
from submarine.sea import Chart


class SettingsTest(unittest.TestCase):
    def test_local_rules_change_timing_without_leaking_to_next_match(self):
        rules = game.Rules(
            move_ticks=2,
            reload_ticks=4,
            torpedo_ticks=1,
            limit_ticks=20,
            endgame_ticks=10,
            refill_ticks=2,
            sonar_ticks=3,
        )
        g = game.Game(Chart(21), [(2, 3), (9, 3)], rules=rules)
        g.step({0: game.Order("fire", 90), 1: game.Order("ping", 270)})
        self.assertEqual((g.view(0).reload, g.view(1).sonar), (4, 3))
        g.step({0: game.Order("move", 0)})
        g.step({})
        self.assertEqual(g.view(0).pos, (2, 2))
        g.advance(5)
        self.assertEqual(g.view(1).hp, 1)
        g.advance(12)
        self.assertTrue(g.done)
        self.assertEqual(g.tick, 20)
        self.assertEqual(game.match(21, 2, 12).view(0).rules.move_ticks, 10)

    def test_manual_mine_and_idle_settings(self):
        rules = game.Rules(mine_detection=1, mine_loss=3, idle_after_ticks=5, idle_repeat_ticks=4)
        g = game.Game(Chart(21), [(2, 3), (9, 3)], rules=rules)
        g.field.active = {(3, 3)}
        g.step({0: game.Order("ping", 90)})
        self.assertEqual(g.view(0).mines, frozenset({(3, 3)}))
        g.advance(8)
        self.assertEqual(g.view(1).power, 26)
        g.step({0: game.Order("move", 90)})
        g.advance(9)
        self.assertEqual(g.stats[0].mine_hits, 1)
        self.assertEqual(g.view(0).power, 32 - 2 - 1 - 3 - 2 - 4 - 6 - 8)

    def test_reject_settings_that_would_not_be_used(self):
        for bad in (
            {"move_ticks": 0},
            {"mine_detection": -1},
            {"mode": "typo"},
            {"idle_cost": "false"},
            {"reload_ticks": 1.5},
            {"capacity": True},
            {"density": 0.9},
        ):
            with self.assertRaises(ValueError):
                game.Rules(**bad)

    def test_warning_clock_follows_custom_torpedo_speed(self):
        from submarine.review import lines

        g = game.Game(Chart(21), [(2, 3), (9, 3)], rules=game.Rules(torpedo_ticks=4))
        g.advance(100)
        g.boats[1].hp = 1
        g.step({0: game.Order("fire", 90)})
        g.advance(30)
        self.assertIn("27.25秒 来雷首次可见", " ".join(lines(g, 1)))
