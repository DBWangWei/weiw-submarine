"""Grid-only weapon geometry shared by previews, opponents and the referee.

Only reefs and the chart boundary affect planning. A launched torpedo follows
the same immutable path even after its waypoint has been reached.
"""

from __future__ import annotations

import math
from collections import deque
from functools import lru_cache

from .sea import DIRS, Chart, Point, add, bearing, delta
from .tracks import candidates

RANGE = 9


@lru_cache(maxsize=24)
def course(angle):
    """Nine straight grid steps rasterized along the chosen bearing."""
    dx, dy = math.sin(math.radians(angle)), -math.cos(math.radians(angle))
    scale = max(abs(dx), abs(dy))
    return tuple((round(i * dx / scale), round(i * dy / scale)) for i in range(1, RANGE + 1))


def echo_target(chart, sweep, echo):
    """Pick a plausible water cell using only the received bearing and range."""
    x, y = sweep.origin
    a = math.radians(echo.angle)
    r = (echo.low + echo.high) / 2
    middle = (x + math.sin(a) * r, y - math.cos(a) * r)
    possible = candidates(chart, sweep, echo) - chart.rocks
    return min(possible, key=lambda p: (math.dist(p, middle), p), default=None)


def _steps(p, q):
    return max(abs(p[0] - q[0]), abs(p[1] - q[1]))


def _detour(chart, start, target):
    """Find a shortest eight-way path, preferring gentle bends on ties."""
    parents = {start: None}
    queue = deque([(start, 0)])
    while queue:
        p, used = queue.popleft()
        if p == target:
            route = []
            while p != start:
                route.append(p)
                p = parents[p]
            return tuple(reversed(route))
        heading = bearing(delta(parents[p], p) if p != start else delta(p, target))

        def rank(offset, p=p, heading=heading):
            q = add(p, offset)
            turn = abs(bearing(offset) - heading)
            return _steps(q, target), min(turn, 360 - turn), math.dist(q, target)

        for offset in sorted(DIRS.values(), key=rank):
            q = add(p, offset)
            if q in parents or used + 1 + _steps(q, target) > RANGE:
                continue
            if chart.can_move(p, q):
                parents[q] = p
                queue.append((q, used + 1))
    return ()


def _straight(start, target, length):
    """Match an existing 15° ray when possible, else rasterize the exact vector."""
    vector = delta(start, target)
    path = course(bearing(vector))
    if path[length - 1] != vector:
        dx, dy = vector
        path = tuple((round(i * dx / length), round(i * dy / length)) for i in range(1, RANGE + 1))
    return tuple(add(start, v) for v in path)


def _navigable(chart, start, path):
    last = start
    for i, p in enumerate(path):
        if not chart.can_move(last, p):
            return path[:i], p
        last = p
    return path, None


@lru_cache(maxsize=4096)
def _plan(chart, start, target):
    distance = _steps(start, target)
    if not (0 < distance <= RANGE and chart.water(start) and chart.water(target)):
        return (), None
    path, block = _navigable(chart, start, _straight(start, target, distance))
    if len(path) >= distance:
        return path, block

    route = _detour(chart, start, target)
    if not route:
        return (), None
    # A bend changes the outgoing bearing. Once the waypoint is reached
    # follow its final step, without seeking another target or detouring again.
    last = delta(route[-2], target)
    tail = tuple(
        (target[0] + i * last[0], target[1] + i * last[1]) for i in range(1, RANGE - len(route) + 1)
    )
    extension, block = _navigable(chart, target, tail)
    return route + extension, block


def plan(chart: Chart, start: Point, target: Point) -> tuple[tuple[Point, ...], Point | None]:
    """Return traversable absolute cells and first blocked cell, if any."""
    for p in (start, target):
        if not isinstance(p, (tuple, list)) or len(p) != 2 or any(type(x) is not int for x in p):
            return (), None
    return _plan(chart, tuple(start), tuple(target))


def guided(chart: Chart, start: Point, target: Point) -> tuple[Point, ...]:
    """Return a fixed path including the waypoint, or () for an invalid shot."""
    return plan(chart, start, target)[0]
