"""Static mines and their sonar returns."""

import random
from collections import deque
from itertools import product

from .sea import COMPASS, Chart, Point, add, clear, in_fan

# Fixed iteration order keeps sonar rolls reproducible even after mines disappear.
_FANS = {
    i * 45: tuple(v for v in product(range(-9, 10), repeat=2) if in_fan(v, direction, 9))
    for i, direction in enumerate(COMPASS)
}


class Minefield:
    def __init__(self, chart: Chart, starts, seed, density: float):
        if not 0 <= density <= 0.15:
            raise ValueError("水雷密度应在 0 至 0.15 之间")
        self.chart = chart
        self.density = density
        self._rng = random.Random(f"mines:{seed}")
        self.active: set[Point] = set()
        if not density:
            return

        starts = set(starts)
        mid = chart.side // 2
        center = (mid, mid)
        safe = set(product(range(mid - 1, mid + 2), repeat=2))
        if not chart.water(center):  # Hand-built maps can put a reef at the midpoint.
            center = min(p for p in safe if chart.water(p))
        for p in starts:
            for dx, dy in product(range(-2, 3), repeat=2):
                if dx * dx + dy * dy <= 4:
                    safe.add(add(p, (dx, dy)))
        cells = [
            p for p in product(range(chart.side), repeat=2) if p not in safe and chart.water(p)
        ]
        self.active.update(self._rng.sample(cells, round(len(cells) * density)))
        self._open_routes(starts, center)

    def _open_routes(self, starts, center):
        """One 0–1 BFS finds a path crossing the fewest mines for each start."""
        remaining = set(starts)
        frontier = deque([center])
        parent = {center: None}
        while remaining and frontier:
            p = frontier.popleft()
            remaining.discard(p)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                q = (p[0] + dx, p[1] + dy)
                if q in parent or not self.chart.water(q):
                    continue
                # Entry cost depends only on q, so the first arrival is cheapest.
                parent[q] = p
                if q in self.active:
                    frontier.append(q)
                else:
                    frontier.appendleft(q)
        if remaining:
            raise ValueError("礁石阻断了出生点到地图中心的所有航路")
        for p in starts:
            while p in parent:
                self.active.discard(p)
                p = parent.pop(p)  # Shared stretches only need clearing once.

    def scan(self, origin: Point, angle: int, detection: float = 0.9) -> tuple[Point, ...]:
        detected = []
        for v in _FANS[angle]:
            p = add(origin, v)
            if (
                p in self.active
                and clear(origin, p, self.chart.rocks)
                and self._rng.random() < detection
            ):
                detected.append(p)
        return tuple(detected)

    def trigger(self, pos: Point) -> bool:
        if pos not in self.active:
            return False
        self.active.remove(pos)
        return True
