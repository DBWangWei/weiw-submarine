"""Integer grid. East is +x, south is +y. Bearings run clockwise from north."""

import math
import random
from dataclasses import dataclass
from functools import lru_cache

Point = tuple[int, int]
DIRS = {
    "n": (0, -1),
    "ne": (1, -1),
    "e": (1, 0),
    "se": (1, 1),
    "s": (0, 1),
    "sw": (-1, 1),
    "w": (-1, 0),
    "nw": (-1, -1),
}
COMPASS = tuple(DIRS)


def add(a, b):
    return a[0] + b[0], a[1] + b[1]


def delta(a, b):
    return b[0] - a[0], b[1] - a[1]


def bearing(v, step=15):
    angle = math.degrees(math.atan2(v[0], -v[1]))
    return round(angle / step) * step % 360


def in_fan(v, direction, radius):
    dx, dy = v
    x, y = DIRS[direction]
    return 0 < dx * dx + dy * dy <= radius * radius and x * dx + y * dy >= abs(x * dy - y * dx)


@lru_cache(maxsize=2048)
def crossings(dx, dy):
    """Each entry holds the cells that must ALL be rock to block a ray.

    Walk grid boundary intersections in order. At an exact corner only
    two touching rocks block passage. Exclude both endpoint cells.
    """
    x = y = 0
    sx = 1 if dx > 0 else -1
    sy = 1 if dy > 0 else -1
    path = []
    while (x, y) != (dx, dy):
        t = (2 * abs(x) + 1) * abs(dy) - (2 * abs(y) + 1) * abs(dx)
        if t == 0:
            path.append(((x + sx, y), (x, y + sy)))
        if t <= 0:
            x += sx
        if t >= 0:
            y += sy
        if (x, y) != (dx, dy):
            path.append(((x, y),))
    return tuple(path)


def clear(a, b, rocks):
    for cells in crossings(*delta(a, b)):
        if add(a, cells[0]) in rocks and (len(cells) == 1 or add(a, cells[1]) in rocks):
            return False
    return True


@dataclass(frozen=True)
class Chart:
    side: int
    rocks: frozenset[Point] = frozenset()

    def water(self, p):
        return 0 <= p[0] < self.side and 0 <= p[1] < self.side and p not in self.rocks

    def can_move(self, a, b):
        return self.water(b) and clear(a, b, self.rocks)


def make_chart(side, seed):
    """Separated outcrops leave navigable channels and an open central basin."""
    rng = random.Random(seed)
    mid = side // 2
    rocks = set()
    for x in range(1, side - 3, 5):
        for y in range(1, side - 3, 5):
            if rng.random() < 0.25:
                continue
            p = (x + rng.randrange(2), y + rng.randrange(2))
            shape = rng.choice(
                [
                    [(0, 0), (0, 1)],
                    [(0, 0), (1, 0)],
                    [(0, 0), (1, 0), (1, 1)],
                    [(0, 1), (1, 1), (1, 0)],
                ]
            )
            rocks.update(add(p, v) for v in shape)
    return Chart(side, frozenset((x, y) for x, y in rocks if max(abs(x - mid), abs(y - mid)) > 2))
