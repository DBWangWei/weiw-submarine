"""One GUI duel. The caller supplies one clock tick at a time.

Navigation, sonar footprints and weapon previews use the public chart and the
player's observations. Only the final report includes referee-only events.
"""

from __future__ import annotations

import json
import random
from collections import deque
from datetime import datetime
from functools import lru_cache
from itertools import product
from pathlib import Path

from . import bots, review
from .game import HZ, VARIANTS, Order, Rules, course, match
from .intel import Estimate
from .notebook import Notebook
from .sea import COMPASS, DIRS, add, bearing, clear, delta, in_fan
from .tracks import RADIUS, candidates, overlay

_NAMES = {
    "tracker": "择机探测",
    "hunter": "频繁探测",
    "silent": "静默游走",
    "camp": "静默伏击",
    "reader": "试探反制",
    "blind": "盲射",
    "drift": "挪格伏击",
}


def _points(coords):
    return [list(point) for point in coords]


def _visible(chart, origin, radius, direction=None):
    offsets = range(-radius, radius + 1)
    for v in product(offsets, repeat=2):
        if direction is None:
            if v[0] ** 2 + v[1] ** 2 > radius**2:
                continue
        elif not in_fan(v, direction, radius):
            continue
        cell = add(origin, v)
        if (chart.water(cell) or cell in chart.rocks) and clear(origin, cell, chart.rocks):
            yield cell


@lru_cache(maxsize=64)
def _fan(chart, origin, angle):
    return tuple(_visible(chart, origin, RADIUS, COMPASS[angle // 45]))


def _course(chart, start, angle):
    """Trace the exact raster and include only cells within the circular seeker."""
    path = []
    seeker = set()
    last = start
    blocked = None
    for offset in course(angle):
        p = add(start, offset)
        if not chart.can_move(last, p):
            blocked = list(p)
            break
        path.append(p)
        seeker.update(q for q in _visible(chart, p, 1) if chart.water(q))
        last = p
    return {"path": _points(path), "seeker": _points(sorted(seeker)), "blocked": blocked}


@lru_cache(maxsize=16)
def _preview(chart, origin):
    return {
        "fans": {str(a): _points(_fan(chart, origin, a)) for a in range(0, 360, 45)},
        "courses": {str(a): _course(chart, origin, a) for a in range(0, 360, 15)},
    }


@lru_cache(maxsize=16)
def _scans(chart, sweeps):
    history = []
    for sweep in sweeps:
        history.append(
            {
                "tick": sweep.tick,
                "origin": list(sweep.origin),
                "angle": sweep.angle,
                "cells": _points(_fan(chart, sweep.origin, sweep.angle)),
                "echoes": [
                    {
                        "angle": echo.angle,
                        "low": echo.low,
                        "high": echo.high,
                        "cells": _points(sorted(candidates(chart, sweep, echo))),
                    }
                    for echo in sweep.echoes
                ],
            }
        )
    marked = overlay(chart, sweeps)
    overlap = _points(sorted(p for p, mark in marked.items() if mark in ("+", "R")))
    return history, overlap


def _path(chart, mines, start, target):
    """All eight moves cost one cell. Prefer straight courses among shortest routes."""
    if target in mines or not chart.water(target):
        return None
    if start == target:
        return []
    if max(map(abs, delta(start, target))) == 1 and chart.can_move(start, target):
        return [target]

    # Search by power spent. Within a layer, keep the best arrival per heading:
    # arrivals from different directions may have different future turn costs.
    current = {(start, None): (0, 0, 0, [])}
    seen = {start}
    dx, dy = delta(start, target)
    while current:
        following = {}
        for (p, last), (diagonals, turns, deviation, path) in current.items():
            for direction in DIRS.values():
                q = add(p, direction)
                if q in seen or q in mines or not chart.can_move(p, q):
                    continue
                x, y = delta(start, q)
                score = (
                    diagonals + int(all(direction)),
                    turns + int(last is not None and last != direction),
                    deviation + abs(dx * y - dy * x),
                )
                key = q, direction
                if key not in following or score < following[key][:3]:
                    following[key] = (*score, [*path, q])
        goals = [v for (q, _), v in following.items() if q == target]
        if goals:
            return min(goals)[3]
        seen.update(q for q, _ in following)
        current = following
    return None


class Session:
    """Own a real referee, one opponent and the controller for the human seat."""

    def __init__(
        self, seed=40, bot="unknown", mode="ring", variant="both", logs: Path | None = None
    ):
        if type(seed) is not int:
            raise ValueError("海图种子必须为整数")
        if not isinstance(variant, str) or variant not in VARIANTS:
            raise ValueError("无效的规则设置")
        if bot not in ("unknown", "drift", *bots.STYLES) and not callable(
            getattr(bot, "pilot", None)
        ):
            raise ValueError("无效的对手")
        self.seed = seed
        self.variant = variant
        self.logs = logs
        self.bot = random.choice(bots.STYLES[:-1]) if bot == "unknown" else bot
        self.pilot = bots.make_pilot(self.bot, seed * 1000 + 1)
        self.game = match(
            21,
            2,
            seed,
            Rules(
                mode=mode,
                ammo_capacity=4,
                detonate_mines=True,
                bot_guidance=True,
                **VARIANTS[variant],
            ),
        )
        view = self.game.view(0)
        center = (view.chart.side // 2,) * 2
        self.aim = bearing(delta(view.pos, center), 45) if view.pos != center else 0
        self.explored = set(_visible(view.chart, view.pos, 2))
        self.route = deque()
        self.launch = {}
        self.waypoints = deque()
        self.pending = deque()
        self.messages = []
        self.book = Notebook()
        self.intel = Estimate(view.chart)
        self.result = None

    def course(self, target):
        from .ordnance import plan

        v = self.game.view(0)
        path, blocked = plan(v.chart, v.pos, target)
        seeker = {q for p in path for q in _visible(v.chart, p, 1) if v.chart.water(q)}
        return {
            "origin": list(v.pos),
            "target": list(target),
            "path": _points(path),
            "seeker": _points(sorted(seeker)),
            "blocked": list(blocked) if blocked else None,
        }

    def _cancel_route(self):
        self.route.clear()
        self.waypoints.clear()

    def _move(self, view, cmd):
        coords = cmd.get("to")
        queue = cmd.get("queue", False)
        if (
            not isinstance(coords, (list, tuple))
            or len(coords) != 2
            or any(type(x) is not int for x in coords)
            or type(queue) is not bool
        ):
            self.messages.append("无效的航点")
            return
        target = tuple(coords)
        if target in view.chart.rocks:
            self.messages.append("这里是礁石，请选择水域")
            return
        if target in view.mines:
            self.messages.append("目标格有已知水雷，请另选航点")
            return
        if queue and len(self.waypoints) >= 32:
            self.messages.append("航点已满，请等待或重新规划")
            return
        start = self.waypoints[-1] if queue and self.waypoints else view.pos
        path = _path(view.chart, view.mines, start, target)
        if path is None:
            self.messages.append("找不到可通行的航线")
            return
        if not queue:
            self._cancel_route()
        if path:
            self.waypoints.append(target)
            self.route.extend(path)
            self.messages.append(f"航线已设置，共 {len(self.route)} 格")
        else:
            self.messages.append("已在目标位置" if not self.route else "已选中该航点")

    def _order(self, view, action):
        if view.refill or not view.power:
            if action is not None:
                self.messages.append("上浮补给中，暂时无法操作")
            return None
        if action is not None:
            kind = action.get("kind") if isinstance(action, dict) else None
            if kind == "move":
                self._move(view, action)
            elif kind in ("stop", "surface"):
                self._cancel_route()
                self.pending.clear()
                if kind == "stop":
                    self.messages.append("已停船")
                return Order(kind)
            elif kind in ("ping", "fire"):
                angle = action.get("angle")
                step = 45 if kind == "ping" else 15
                if type(angle) is not int or not 0 <= angle < 360 or angle % step:
                    self.messages.append(f"方位需为 {step}° 的整数倍")
                elif len(self.pending) >= 2:
                    self.messages.append("指令队列已满")
                else:
                    if kind == "fire" and "to" in action:
                        point = action["to"]
                        if (
                            not isinstance(point, (list, tuple))
                            or len(point) != 2
                            or any(type(x) is not int for x in point)
                            or not view.chart.water(tuple(point))
                        ):
                            self.messages.append("请指定可航行的水格")
                            return None
                        self.pending.append(Order(kind, angle, target=tuple(point)))
                    else:
                        self.pending.append(Order(kind, angle))
            else:
                self.messages.append("无效的指令")

        # The referee takes one order per tick but continues an existing heading
        # when pinging or firing. At a bend or stop, steer first, then drain FIFO.
        heading = bearing(delta(view.pos, self.route[0]), 45) if self.route else None
        if view.heading != heading:
            return Order("move", heading) if heading is not None else Order("stop")
        return self.pending.popleft() if self.pending else None

    def _observe(self, before, view):
        self.book.observe(view)
        self.intel.observe(view)
        if view.pos != before.pos:
            self.explored.update(_visible(view.chart, view.pos, 2))
            if self.route and self.route[0] == view.pos:
                self.route.popleft()
            if self.waypoints and self.waypoints[0] == view.pos:
                self.waypoints.popleft()
                if not self.waypoints:
                    self.messages.append("已到达目的地")
        if view.sweeps and view.sweeps[-1].tick == view.tick:
            scan = view.sweeps[-1]
            self.explored.update(_fan(view.chart, scan.origin, scan.angle))
            new_mines = view.mines - before.mines
            self.messages.append(
                f"扫描完成，{len(scan.echoes)} 条回波，新识别 {len(new_mines)} 枚水雷"
            )
            if not new_mines.isdisjoint(self.route):
                self._replan(view)

        if view.refill or not view.power:
            self._cancel_route()
            self.pending.clear()
            if not before.refill and view.refill:
                self.messages.append("上浮补给，附近敌艇可见我方位置")
        elif self.route and view.heading is None:
            # A collision must not turn into automatic probing of the other boat.
            self._cancel_route()

    def _replan(self, view):
        self.route.clear()
        pos = view.pos
        for target in self.waypoints:
            path = _path(view.chart, view.mines, pos, target)
            if path is None:
                self._cancel_route()
                self.messages.append("新发现的水雷阻断航路，已取消航线")
                return
            self.route.extend(path)
            pos = target
        self.messages.append("已绕开新发现的水雷")

    def _finish(self):
        game = self.game
        bot = _NAMES[self.bot] if isinstance(self.bot, str) else self.bot.name
        title = "平局" if len(game.live) != 1 else "胜利" if game.live == [0] else "失利"
        report = review.report(game, self.seed, ["玩家", bot])
        from . import playback

        recording = playback.build(game, self.seed, ["玩家", bot])
        filename = ""
        if self.logs is not None:
            try:
                self.logs.mkdir(parents=True, exist_ok=True)
                path = self.logs / f"{datetime.now():%Y%m%d-%H%M%S-%f}-gui-{self.seed}.md"
                with path.open("x", encoding="utf8") as out:
                    out.write(report)
                with path.with_suffix(".json").open("x", encoding="utf8") as out:
                    json.dump(recording, out, ensure_ascii=False, separators=(",", ":"))
                filename = path.name
            except OSError:
                self.messages.append("本地复盘保存失败，仍可查看战报")
        self.result = {
            "title": title,
            "bot": bot,
            "lines": review.lines(game),
            "report": report,
            "filename": filename,
            "playback": recording,
        }

    def step(self, action=None):
        if not self.game.done:
            self.messages = []
            before = self.game.view(0)
            actions = [self._order(before, action), bots.decide(self.game, 1, self.pilot)]
            self.game.step({i: action for i, action in enumerate(actions) if action is not None})
            if actions[0] and actions[0].kind == "fire":
                self.launch[self.game.tick] = (actions[0].angle, actions[0].target)
            self._observe(before, self.game.view(0))
            if self.game.done:
                self._finish()
        return self.state()

    def state(self):
        view = self.game.view(0)
        rules = view.rules
        sweeps, overlap = _scans(view.chart, view.sweeps)
        return {
            "tick": view.tick,
            "limit": rules.limit_ticks,
            "hz": HZ,
            "seed": self.seed,
            "side": view.chart.side,
            "mode": view.mode,
            "variant": self.variant,
            "pos": list(view.pos),
            "rocks": _points(sorted(view.chart.rocks)),
            "heading": view.heading,
            "intel": self.intel.snapshot(view),
            "ammo": view.ammo,
            "ammoCapacity": rules.ammo_capacity,
            "detonateMines": rules.detonate_mines,
            "aim": self.aim,
            "progress": view.progress,
            "moveTicks": rules.move_ticks,
            "torpedoTicks": rules.torpedo_ticks,
            "sonarTicks": rules.sonar_ticks,
            "reloadTicks": rules.reload_ticks,
            "refillTicks": rules.refill_ticks,
            "endgameTicks": rules.endgame_ticks,
            "hp": view.hp,
            "power": view.power,
            "capacity": rules.capacity,
            "reload": view.reload,
            "sonar": view.sonar,
            "refill": view.refill,
            "outside": view.outside,
            "inset": view.inset,
            "idle": view.idle,
            "mines": _points(sorted(view.mines)),
            "explored": _points(sorted(self.explored)),
            "route": _points(self.route),
            "waypoints": _points(self.waypoints),
            "threats": [[list(p), a] for p, a in view.threats],
            "outgoing": [
                {
                    "pos": list(t.pos),
                    "angle": t.angle,
                    "origin": list(t.origin),
                    "launchAngle": self.launch.get(t.fired, (t.angle, None))[0],
                    "target": list(self.launch[t.fired][1])
                    if self.launch.get(t.fired, (None, None))[1]
                    else None,
                    "fired": t.fired,
                    "path": _points(t.path)
                    if t.path
                    else _preview(view.chart, t.origin)["courses"][str(t.angle)]["path"],
                }
                for t in self.game.torpedoes
                if t.owner == 0
            ],
            "surfaced": _points(view.surfaced),
            "messages": [*self.messages, *view.messages],
            "sounds": [{"kind": s.kind, "angle": s.angle} for s in view.sounds],
            "sweeps": sweeps,
            "overlap": overlap,
            "preview": _preview(view.chart, view.pos),
            "notebook": {
                "scans": self.book.scans,
                "fire": self.book.replies["fire"],
                "ping": self.book.replies["ping"],
                "shifts": self.book.shifts,
                "pairs": self.book.pairs,
                "shotTick": self.book.shot_tick,
                "log": list(self.book.log),
            },
            "done": self.game.done,
            **({"result": self.result} if self.result is not None else {}),
        }
