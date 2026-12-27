"""Regression checks for paired CTF balance measurements."""

import unittest
from itertools import product
from unittest.mock import patch

from submarine.arena import Arena
from tools.supply_trials import SETTINGS, cases, mine_events, trial


class SupplyTrialTests(unittest.TestCase):
    def test_both_defensive_roles_play_both_sides_for_each_seed_pair(self):
        self.assertCountEqual(SETTINGS, product((4, 9), (0, 4)))
        matches = list(cases())
        self.assertEqual(len(matches), 16)
        for a, b in zip(matches[::2], matches[1::2]):
            self.assertEqual(a[:2], b[:2])
            self.assertEqual((a[2], b[2]), (0, 1))
            self.assertEqual(a[3][::2], b[3][1::2])
            self.assertEqual(a[3][1::2], b[3][::2])
            self.assertEqual(a[3][4:], ["minelayer", "defender"])

    def test_a_multi_hull_blast_is_one_mine_and_torpedo_clearance_is_not_a_trigger(self):
        events = [
            {"kind": "mine_lost"},
            {"kind": "mine", "mineType": "proximity"},
            {"kind": "mine", "mineType": "proximity"},
            {"kind": "mine_clear", "mineType": "proximity"},
            {"kind": "mine_lost"},
            {"kind": "mine", "mineType": "contact"},
            {"kind": "mine_clear", "mineType": "contact"},
            {"kind": "load", "actor": 3},
            {"kind": "load_cancel", "actor": 4},
        ]
        counts = mine_events(events, 4)
        self.assertEqual((counts["blasts"], counts["damage"], counts["cleared"]), (1, 2, 1))
        self.assertEqual((counts["load"], counts["load_cancel"]), (0, 1))

    def test_timed_loading_does_not_count_as_unguarded_when_a_teammate_is_home(self):
        class SupplyArena(Arena):
            limit = 20

            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.boats[4].pos = self.depots[0]
                self.boats[0].pos = self.bases[0]

        def scripted(game, i):
            return {"kind": "load"} if i == 4 and not game.tick else None

        with (
            patch("tools.supply_trials.Arena", SupplyArena),
            patch("submarine.arena_ai.decide", scripted),
        ):
            row = trial(*next(cases()), 4, 4)
            self.assertEqual(row["load"], 1)
            self.assertEqual(row["loading_seconds"], 4)
            self.assertEqual(row["uncovered_seconds"], 0)
