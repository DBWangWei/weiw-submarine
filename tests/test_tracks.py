import unittest
from typing import NamedTuple

from submarine import tracks
from submarine.sea import Chart


class Echo(NamedTuple):
    angle: int
    low: int
    high: int


class TrackTests(unittest.TestCase):
    def test_edge_of_scan_uses_real_angle_before_rounding(self):
        echo = Echo(45, 8, 8)
        sweep = tracks.Sweep(1, (10, 10), 90, (echo,))
        result = tracks.candidates(Chart(21), sweep, echo)
        self.assertIsInstance(result, frozenset)
        # (15, 4) also rounds to 45°, but lies outside the east fan.
        self.assertEqual(result, {(15, 5), (16, 5)})

    def test_north_bin_includes_only_cells_within_nine(self):
        echo = Echo(0, 9, 11)
        sweep = tracks.Sweep(1, (10, 10), 315, (echo,))
        self.assertEqual(tracks.candidates(Chart(21), sweep, echo), {(10, 1), (9, 2)})

    def test_map_edge_and_origin_excluded(self):
        echo = Echo(270, 0, 3)
        sweep = tracks.Sweep(1, (1, 0), 270, (echo,))
        self.assertEqual(tracks.candidates(Chart(8), sweep, echo), {(0, 0)})

    def test_same_origin_does_not_confirm_a_reflection(self):
        chart = Chart(12, frozenset({(7, 6)}))
        sweeps = [tracks.Sweep(t, (3, 6), 90, (Echo(90, 3, 5),)) for t in (1, 3)]
        # The reef is possible, the cell behind it is not.
        self.assertEqual(tracks.overlay(chart, sweeps), {(6, 6): "?", (7, 6): "r"})

    def test_different_origins_and_stale_contacts(self):
        chart = Chart(12, frozenset({(7, 6)}))
        sweeps = [
            tracks.Sweep(1, (2, 6), 90, (Echo(90, 3, 5),)),
            tracks.Sweep(3, (3, 6), 90, (Echo(90, 3, 5),)),
        ]
        self.assertEqual(tracks.overlay(chart, sweeps), {(5, 6): ",", (6, 6): "+", (7, 6): "R"})
        sweeps.append(tracks.Sweep(5, (2, 6), 90, ()))
        self.assertEqual(tracks.overlay(chart, sweeps), {(5, 6): ",", (6, 6): ",", (7, 6): "r"})

    def test_empty_history_and_multiple_echoes(self):
        chart = Chart(10)
        self.assertEqual(tracks.overlay(chart, []), {})
        sweep = tracks.Sweep(1, (3, 3), 45, (Echo(90, 2, 2), Echo(0, 2, 2)))
        self.assertEqual(tracks.overlay(chart, [sweep]), {(5, 3): "?", (3, 1): "?"})
