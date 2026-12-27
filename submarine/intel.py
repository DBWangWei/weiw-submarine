"""Conservative one-on-one tracking from the captain's public View alone."""

from __future__ import annotations

from math import atan2, ceil, degrees, dist

from .game import HZ
from .sea import COMPASS, DIRS, add, clear, delta, in_fan
from .tracks import RADIUS, candidates

# An explosion may have been caused by a torpedo far from its owner.
_HEARING = {"ping": 12, "move": 4, "fire": 8, "restart": 9, "pump": 12, "listen": None}


class Estimate:
    def __init__(self, chart):
        self.water = frozenset(
            (x, y) for x in range(chart.side) for y in range(chart.side) if chart.water((x, y))
        )
        self.neighbors = {
            p: frozenset(add(p, v) for v in DIRS.values() if chart.can_move(p, add(p, v)))
            for p in self.water
        }
        self.fixes = []
        self.last = None
        self.label = ""
        self.possible = self.water
        self.layers = [self.water]

    def _reachable(self, view):
        if self.last is None:
            return self.water
        # Opponent may be one tick from moving when the signal arrives.
        steps = ceil((view.tick - self.last) / view.rules.move_ticks)
        while len(self.layers) <= steps:
            cells = self.layers[-1]
            if cells == self.water:
                return cells
            cells = cells.union(*(self.neighbors[p] for p in cells))
            if cells == self.layers[-1]:
                return cells
            self.layers.append(cells)
        return self.layers[steps]

    def observe(self, view):
        sounds = [s for s in view.sounds if s.kind in _HEARING]
        scan = view.sweeps[-1] if view.sweeps and view.sweeps[-1].tick == view.tick else None
        if not view.surfaced and not sounds and not scan:
            return
        if view.surfaced:
            cells = frozenset(view.surfaced)
            label = "上浮目视"
        else:
            label = "主动扫描" if scan else "被动听音"
            cells = self._reachable(view).difference((view.pos,))
            if scan:
                sources = [candidates(view.chart, scan, e) for e in scan.echoes]
                required = [points for points in sources if not points & view.chart.rocks]
                if required:
                    # In a duel one echo that no charted reef can explain must be the boat.
                    cells = cells.intersection(*required)
                else:
                    matching = frozenset().union(*sources)
                    cells = frozenset(
                        p
                        for p in cells
                        if p in matching
                        or not in_fan(delta(scan.origin, p), COMPASS[scan.angle // 45], RADIUS)
                        or not clear(scan.origin, p, view.chart.rocks)
                    )
            for sound in sounds:
                if sound.kind == "listen":
                    radius = 6 + view.chart.side * 2 * (view.tick - view.rules.endgame_ticks) // (
                        120 * HZ
                    )
                else:
                    radius = _HEARING[sound.kind]

                def compatible(p, sound=sound, radius=radius):
                    x, y = delta(view.pos, p)
                    angle = degrees(atan2(x, -y))
                    return (
                        dist(view.pos, p) <= radius
                        and abs((angle - sound.angle + 180) % 360 - 180) <= 45 + 1e-9
                        and (sound.kind == "listen" or clear(view.pos, p, view.chart.rocks))
                    )

                cells = frozenset(p for p in cells if compatible(p))
        # If evidence is incompatible, never "resolve" it by inspecting the referee.
        self.possible = cells or self.water
        self.layers = [self.possible]
        self.last = view.tick
        self.label = label
        if len(cells) == 1:
            pos = list(next(iter(cells)))
            if self.fixes and self.fixes[-1]["pos"] == pos:
                self.fixes.pop()
            self.fixes.append({"tick": view.tick, "pos": pos, "source": label})
            self.fixes = self.fixes[-10:]

    def snapshot(self, view):
        points = self._reachable(view).difference((view.pos,)) if self.last is not None else ()
        return {
            "at": self.last,
            "label": self.label,
            "cells": [list(p) for p in sorted(points)],
            "fixes": list(self.fixes),
        }
