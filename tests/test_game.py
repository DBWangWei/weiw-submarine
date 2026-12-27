import unittest
from dataclasses import fields

from submarine import game
from submarine.sea import Chart


def duel(b=(10, 8), rocks=(), **rules):
    return game.Game(Chart(17, frozenset(rocks)), [(4, 8), b], seed=9, rules=game.Rules(**rules))


class RulesTests(unittest.TestCase):
    def test_scan_and_intercept_have_different_information(self):
        g = duel()
        g.step({0: game.Order("ping", 90)})
        scan, heard = g.view(0), g.view(1)
        self.assertEqual(len(scan.echoes), 1)
        self.assertEqual(scan.echoes[0].angle, 90)
        self.assertIn(6, range(scan.echoes[0].low, scan.echoes[0].high + 1))
        self.assertEqual(len(heard.sounds), 1)
        self.assertEqual({f.name for f in fields(heard.sounds[0])}, {"kind", "angle"})
        self.assertLessEqual(abs(heard.sounds[0].angle - 270), 45)
        self.assertEqual(heard.echoes, ())
        self.assertEqual(g.view(0).power, g.rules.capacity - 2)
        g.step({})
        self.assertFalse(g.view(0).echoes or g.view(1).sounds)

    def test_true_range_not_always_in_the_middle(self):
        lows = set()
        for seed in range(20):
            g = game.Game(Chart(17), [(4, 8), (9, 8)], seed=seed)
            g.step({0: game.Order("ping", 90)})
            e = g.view(0).echoes[0]
            self.assertEqual(e.high - e.low, 2)
            self.assertTrue(e.low <= 5 <= e.high)
            lows.add(e.low)
        self.assertEqual(lows, {3, 4, 5})

    def test_rock_blocks_only_its_own_direction(self):
        g = game.Game(
            Chart(17, frozenset({(7, 8)})), [(4, 8), (10, 8), (9, 4)], rules=game.Rules(clutter=0)
        )
        g.step({0: game.Order("ping", 90)})
        self.assertEqual(len(g.view(0).echoes), 1)
        self.assertEqual(g.view(0).rock, (7, 8))
        self.assertFalse(g.view(1).sounds)
        self.assertTrue(g.view(2).sounds)

    def test_reef_ghost_has_no_truth_label(self):
        g = duel(rocks={(7, 8)}, clutter=1)
        g.step({0: game.Order("ping", 90)})
        self.assertEqual(g.stats[0].contacts, 0)
        self.assertEqual(len(g.view(0).echoes), 1)
        self.assertEqual({f.name for f in fields(g.view(0).echoes[0])}, {"angle", "low", "high"})

    def test_missed_scan_can_be_overheard(self):
        g = duel(b=(15, 8))
        g.step({0: game.Order("ping", 90)})
        self.assertFalse(g.view(0).echoes)
        self.assertEqual(g.view(1).sounds[0].kind, "ping")

    def test_double_ko_and_reload(self):
        g = duel((7, 8))
        orders = {0: game.Order("fire", 90), 1: game.Order("fire", 270)}
        g.step(orders)
        g.advance(2 * game.SPEED)
        self.assertEqual([b.hp for b in g.boats], [1, 1])
        g.step(orders)
        self.assertEqual(g.stats[0].shots, 1)
        g.advance(game.RELOAD)
        g.step(orders)
        g.advance(2 * game.SPEED)
        self.assertTrue(g.done)
        self.assertEqual(g.live, [])

    def test_homing_and_warning_allow_evasion(self):
        g = duel(b=(10, 7))
        g.step({0: game.Order("fire", 90)})
        g.advance(3 * game.SPEED)
        self.assertTrue(g.view(1).threats)
        g.advance(3 * game.SPEED)
        self.assertEqual(g.view(1).hp, 1)
        g = duel(b=(10, 7))
        g.step({0: game.Order("fire", 90)})
        g.step({1: game.Order("move", 0)})
        g.advance(6 * game.SPEED)
        self.assertEqual(g.view(1).hp, 2)

    def test_shot_cannot_home_through_rock(self):
        g = duel(rocks={(9, 8)})
        g.step({0: game.Order("fire", 90)})
        g.advance(8 * game.SPEED)
        self.assertFalse(g.torpedoes)
        self.assertEqual(g.view(1).hp, 2)

    def test_surface_early_or_when_empty(self):
        for action in ("surface", "wait"):
            g = duel()
            if action == "wait":
                g.boats[0].power = 0
            g.step({0: game.Order(action)})
            self.assertEqual(g.view(1).surfaced, ((4, 8),))
            g.step({0: game.Order("fire", 90)})
            self.assertEqual(g.stats[0].shots, 0)
            g.advance(game.REFILL)
            self.assertEqual(g.view(0).power, g.rules.capacity)
            self.assertEqual(g.view(0).refill, 0)

    def test_move_conflict_and_stillness(self):
        g = duel((6, 8))
        g.step({0: game.Order("move", 90), 1: game.Order("move", 270)})
        g.advance(game.MOVE)
        self.assertEqual([b.pos for b in g.boats], [(4, 8), (6, 8)])

    def test_storm_and_control(self):
        for enabled in [True, False]:
            g = duel((0, 0), mode="ring" if enabled else "none")
            for _ in range(170 * game.HZ):
                if not g.done:
                    g.step({})
            self.assertEqual(g.done, enabled)
            if enabled:
                self.assertEqual(g.live, [0])

    def test_spawn_100_has_no_overlap(self):
        g = game.match(100, 100, 7)
        self.assertEqual(len({b.pos for b in g.boats}), 100)
        self.assertTrue(all(g.chart.water(b.pos) for b in g.boats))
        self.assertEqual(g.boats, game.match(100, 100, 7).boats)

    def test_one_grid_homing_does_not_hit_diagonal_early(self):
        g = duel((7, 7))
        g.step({0: game.Order("fire", 90)})
        g.advance(2 * game.SPEED)
        self.assertEqual(g.view(1).hp, 2)
        g.advance(game.SPEED)
        self.assertEqual(g.view(1).hp, 1)
