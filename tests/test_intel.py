import unittest
from dataclasses import replace

from submarine.game import Echo, Game, Sound
from submarine.intel import Estimate
from submarine.sea import Chart
from submarine.tracks import Sweep


class IntelTests(unittest.TestCase):
    def setUp(self):
        self.view = Game(Chart(21, frozenset([(9, 8)])), [(6, 8), (18, 8)]).view(0)
        self.model = Estimate(self.view.chart)

    def test_bearings_are_not_ground_truth(self):
        self.model.observe(replace(self.view, tick=4, sounds=(Sound("ping", 90),)))
        area = self.model.snapshot(replace(self.view, tick=4))
        self.assertIn([7, 9], area["cells"])
        self.assertNotIn([10, 8], area["cells"])  # reef shadow
        self.assertNotIn([3, 8], area["cells"])
        self.assertNotIn([6, 8], area["cells"])
        self.assertEqual(area["fixes"], [])
        self.assertGreater(len(area["cells"]), 4)
        self.assertGreater(
            len(self.model.snapshot(replace(self.view, tick=45))["cells"]), len(area["cells"])
        )

    def test_unique_sightings_and_shot_detonations(self):
        for t in range(1, 4):
            self.model.observe(replace(self.view, tick=t, surfaced=((8, 10),)))
        self.assertEqual(self.model.snapshot(replace(self.view, tick=3))["cells"], [[8, 10]])
        self.model.observe(replace(self.view, tick=4, sounds=(Sound("mine", 270),)))
        area = self.model.snapshot(replace(self.view, tick=4))
        self.assertIn([8, 10], area["cells"])
        self.assertEqual(len(area["fixes"]), 1)
        self.assertEqual(area["fixes"][0]["tick"], 3)
        self.assertNotIn([9, 8], area["cells"])
        self.assertNotIn([8, 12], area["cells"])

    def test_scan_with_reef_ambiguity_does_not_assert_enemy(self):
        scan = Sweep(1, self.view.pos, 90, (Echo(90, 2, 4),))
        at = replace(self.view, tick=1, sweeps=(scan,))
        self.model.observe(at)
        area = self.model.snapshot(at)
        self.assertIn([3, 8], area["cells"])
        self.assertIn([8, 8], area["cells"])
        self.assertNotIn([7, 8], area["cells"])
        self.assertFalse(area["fixes"])

    def test_evidence_intersects_and_tracks_only_visible_water(self):
        scan = Sweep(4, self.view.pos, 180, (Echo(180, 3, 5),))
        at = replace(self.view, tick=4, sweeps=(scan,), sounds=(Sound("move", 180),))
        self.model.observe(at)
        self.assertEqual(self.model.snapshot(at)["cells"], [[6, 11], [6, 12]])
        self.assertFalse(self.model.snapshot(at)["fixes"])

    def test_candidates_contain_real_boat_even_with_noisy_input(self):
        from submarine import bots
        from submarine.game import match

        for seed in (40, 42):
            g = match(21, 2, seed)
            pilots = [bots.make_pilot("hunter", seed + i) for i in range(2)]
            model = Estimate(g.chart)
            while not g.done:
                decisions = [bots.decide(g, i, p) for i, p in enumerate(pilots)]
                g.step({i: a for i, a in enumerate(decisions) if a})
                v = g.view(0)
                model.observe(v)
                data = model.snapshot(v)
                if data["at"] is not None:
                    self.assertIn(list(g.boats[1].pos), data["cells"], (seed, g.tick))
