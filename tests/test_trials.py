import unittest

from submarine import game, trials
from submarine.sea import Chart


class MetricsTests(unittest.TestCase):
    def test_timeout_without_contact_is_counted(self):
        g = game.Game(Chart(21), [(1, 1), (20, 20)], rules=game.Rules(mode="none"))
        g.advance(game.LIMIT)
        row = trials.metrics(g)
        self.assertEqual(row["ending"], "timeout")
        self.assertEqual(row["early"], 0)
        self.assertEqual(row["elapsed"], 300)
        self.assertIsNone(row["winner"])

    def test_storm_is_not_a_torpedo_win(self):
        g = game.Game(Chart(21), [(0, 0), (10, 10)])
        g.advance(game.LIMIT)
        row = trials.metrics(g)
        self.assertEqual(row["ending"], "storm")
        self.assertEqual(row["winner"], 1)

    def test_fleet_control_is_paired(self):
        tasks = list(trials.schedule(3000, 0, 1))
        self.assertEqual({t[1] for t in tasks}, {"none", "ring"})
        g = game.Game(Chart(21), [(0, 0), (10, 10)])
        self.assertEqual(trials.metrics(g)["survivors"], 2)

    def test_matrix_swaps_both_seats_and_changes_one_rule_at_a_time(self):
        tasks = list(trials.matrix(1, 1))
        for tag in ("classic", "mines", "idle", "both"):
            self.assertIn((1, "ring", 21, ["tracker", "camp"], tag), tasks)
            self.assertIn((1, "ring", 21, ["camp", "tracker"], tag), tasks)
