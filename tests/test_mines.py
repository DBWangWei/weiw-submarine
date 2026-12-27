import math
import random
import unittest

from submarine.mines import Minefield
from submarine.sea import Chart, add, make_chart


class MineTests(unittest.TestCase):
    def test_density_range_and_zero(self):
        self.assertEqual(Minefield(Chart(21), [], 7, 0).active, set())
        for density in (-0.01, 0.151, float("nan")):
            with self.assertRaises(ValueError):
                Minefield(Chart(21), [], 7, density)

    def test_seed_density_and_safe_cells(self):
        chart = Chart(21, frozenset({(1, 1), (5, 5)}))
        starts = [(4, 10), (16, 10)]
        previous = random.getstate()
        field = Minefield(chart, starts, 17, 0.06)
        self.assertEqual(field.density, 0.06)
        self.assertEqual(field.active, Minefield(chart, starts, 17, 0.06).active)
        self.assertNotEqual(field.active, Minefield(chart, starts, 18, 0.06).active)
        self.assertEqual(len(field.active), round((441 - 2 - 9 - 2 * 13) * 0.06))
        for p in field.active:
            self.assertTrue(chart.water(p))
            self.assertGreater(max(abs(p[0] - 10), abs(p[1] - 10)), 1)
            self.assertTrue(all(math.dist(p, start) > 2 for start in starts))
        field.scan(starts[0], 90)
        self.assertEqual(random.getstate(), previous)

    def test_single_channel_must_remain_clear(self):
        rocks = frozenset((x, y) for x in range(21) for y in range(21) if y != 10)
        field = Minefield(Chart(21, rocks), [(0, 10), (20, 10)], 3, 0.15)
        self.assertEqual(field.active, set())

    def test_fleet_can_reach_center_without_crossing_mines(self):
        chart = make_chart(100, 5)
        starts = [(x, y) for x in range(0, 100, 10) for y in range(0, 100, 10)]
        field = Minefield(chart, starts, 9, 0.15)
        self.assertGreater(len(field.active), 1000)
        stack = [(50, 50)]
        reached = set(stack)
        while stack:
            p = stack.pop()
            for v in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                q = add(p, v)
                if q not in reached and q not in field.active and chart.water(q):
                    reached.add(q)
                    stack.append(q)
        self.assertTrue(set(starts) <= reached)

    def test_scan_includes_edges_and_excludes_shadows(self):
        field = Minefield(Chart(21, frozenset({(13, 10)})), [], 11, 0)
        field.active.update({(10, 1), (10, 0), (15, 10), (13, 7), (9, 7), (15, 11)})
        seen = set()
        for _ in range(12):
            detection = field.scan((10, 10), 45)
            self.assertIsInstance(detection, tuple)
            seen.update(detection)
        self.assertEqual(seen, {(10, 1), (13, 7)})
        self.assertEqual(len(field.active), 6)

    def test_each_scan_rolls_separately_for_each_mine(self):
        field = Minefield(Chart(21), [], 8, 0)
        a, b = (8, 10), (5, 10)
        field.active.update({a, b})
        scans = [field.scan((10, 10), 270) for _ in range(1000)]
        self.assertIn((a,), scans)
        self.assertIn((b,), scans)
        for p in (a, b):
            self.assertAlmostEqual(sum(p in s for s in scans) / len(scans), 0.9, delta=0.04)

    def test_trigger_only_once_and_only_on_contact(self):
        field = Minefield(Chart(21), [], 9, 0)
        field.active.add((13, 10))
        self.assertFalse(field.trigger((12, 10)))
        self.assertTrue(field.trigger((13, 10)))
        self.assertFalse(field.trigger((13, 10)))
        self.assertEqual(field.scan((10, 10), 90), ())
