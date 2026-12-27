"""Reconstruct compatible echo locations using only public chart and scan data."""

import math
from collections import defaultdict
from dataclasses import dataclass
from itertools import product

from .sea import COMPASS, Chart, Point, add, bearing, clear, in_fan

RADIUS = 9


@dataclass(frozen=True)
class Sweep:
    tick: int
    origin: Point
    angle: int
    echoes: tuple


def candidates(chart: Chart, sweep: Sweep, echo) -> frozenset[Point]:
    """A reef can be the reflecting cell, but not an intervening obstruction."""
    direction = COMPASS[sweep.angle // 45]
    cells = set()
    for v in product(range(-RADIUS, RADIUS + 1), repeat=2):
        if not in_fan(v, direction, RADIUS) or bearing(v, 15) != echo.angle:
            continue
        if not echo.low <= math.ceil(math.hypot(*v)) <= echo.high:
            continue
        p = add(sweep.origin, v)
        if (chart.water(p) or p in chart.rocks) and clear(sweep.origin, p, chart.rocks):
            cells.add(p)
    return frozenset(cells)


def overlay(chart: Chart, sweeps) -> dict[Point, str]:
    """Highlight cross-origin overlap with the latest sweep, never a confirmed target."""
    origins = defaultdict(set)
    marks = {}
    for i, sweep in enumerate(sweeps):
        latest = i == len(sweeps) - 1
        for echo in sweep.echoes:
            for p in candidates(chart, sweep, echo):
                origins[p].add(sweep.origin)
                overlap = latest and len(origins[p]) > 1
                if p in chart.rocks:
                    marks[p] = "R" if overlap else "r"
                elif latest:
                    marks[p] = "+" if overlap else "?"
                else:
                    marks[p] = ","
    return marks
