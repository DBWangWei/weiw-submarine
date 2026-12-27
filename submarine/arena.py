"""Deterministic 4 Hz referee for spectators and single-seat multiplayer battles.

Arena(seed, mode, styles, teams, human, battle_seed=...).step(action) advances once.
All IDs are zero-based. Boat i belongs to team i % teams. Positions are (x,y) cells,
bearings clockwise from north. All durations in the UI protocol are ticks.

The human controls humanSeat (default 0). Commands have kind move/fire + to, ping/fire + angle,
or kind stop, surface, grab, load, lay (optional to for placement on arrival).
Omitting an action preserves the current route, timed flag grab or stationary
mine deployment. Arrive and stop at a depot to start loading. Interrupt with
any other order. Knowing a hostile mine requires scanning inside mineScanRange.
The separate team_order channel assigns allied pilots before the next decision.
Both humans and bots use the same view(i) fog. In CTF, boat.lay counts down from layTicks (2 ticks).
Known enemy deployments deny the full 3×3 square to route planning.
Spectators and final results have a full chart.

Each cell admits one boat. Follow-through, swaps and closed cycles are simultaneous.
A seeded draw settles competing claims to open water. A boat with yielding > 0
remains in its previous cell, keeping its progress for the next attempt. If a
blockage persists, it replans or gives up after two movement intervals.

State keys include boats in ID order (pos=None if hidden), rocks, known mines,
deployed [{actor,pos}], shots [{actor,pos,angle,next,progress}], recent pings
[{actor,pos,angle,tick,cells,echoes}], events [{kind,tick,actor,target,pos,text}],
and scores. Friendly or spectator shots add origin, path, launchAngle, fired
and target (None for an unguided launch). With shared_map disabled, each seat has independent observations and receives
only delayed allied positions. The scoreboard and flag objectives stay public.
Only living bots on the same information channel and
spectated bots expose intent {kind,to?}, initially {"kind":"hold"}.
In CTF, bases, depots, flags and drops are indexed by flag owner's team.
flags[t] holds the carrier ID or None, drops[t] holds {pos,ticks} or None.
The flag is home if both are None. dropTicks is 40. New event kinds include
laying, drop, recover (continue a run) and return. winner is a team ID,
or None while in progress or tied. Only CTF has respawns.
"""

from __future__ import annotations

import heapq
import math
import random
from collections import defaultdict, deque
from copy import deepcopy
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import product

from .game import HZ, LIMIT
from .mines import Minefield
from .ordnance import course, plan
from .sea import COMPASS, DIRS, Point, add, bearing, clear, delta, in_fan, make_chart

MODES = ("duel", "ffa", "tdm", "ctf")
MOVE, SPEED = 6, 3
LAY, DROP = HZ // 2, 10 * HZ
LOAD, MINE_SCAN_RANGE = 4 * HZ, 4
TEAM_ORDERS = ("auto", "attack", "defend", "escort", "recover", "split")
RELOAD, SONAR, REFILL, GRAB, RESPAWN = (seconds * HZ for seconds in (12, 6, 5, 3, 20))
ENERGY, AMMO, CAPACITY = 48, 4, 3
TEXT = {
    "ping": "声呐扫描",
    "fire": "发射鱼雷",
    "hit": "鱼雷命中",
    "sink": "沉没",
    "blocked": "鱼雷受阻",
    "mine": "触雷",
    "mine_clear": "鱼雷排雷",
    "mine_lost": "布设的水雷已引爆，可再布一枚",
    "storm": "圈外受损",
    "surface": "上浮补给",
    "refill": "完成补给",
    "respawn": "重新下潜",
    "loading": "开始装载感应雷",
    "load_cancel": "已中断装雷",
    "load": "已装载水雷",
    "command": "舰队指令",
    "lay": "已布雷",
    "laying": "正在原地布雷",
    "grab": "正在夺旗",
    "steal": "夺得敌旗，艇体和补给已恢复",
    "drop": "旗帜落水，十秒内可接旗或归还",
    "recover": "接过落水敌旗，继续返航",
    "return": "旗帜已归位",
    "score": "送回敌旗，得一分",
    "yield": "航路拥挤，暂时让行",
    "stop": "航路受阻，已停船",
    "invalid": "当前无法执行此指令",
}


@dataclass
class Boat:
    pos: Point
    team: int
    style: str
    heading: int
    hp: int = 2
    energy: int = ENERGY
    ammo: int = AMMO
    cooldown: int = 0
    sonar: int = 0
    refill: int = 0
    route: list[Point] = field(default_factory=list)
    progress: int = 0
    outside: int = 0
    respawn: int = 0
    grab: int = 0
    carry: int | None = None
    stock: int = 0
    active: int = 0
    kills: int = 0
    loading: int = 0
    lay: int = 0
    deploy: Point | None = None
    yielding: int = 0
    intent: dict = field(default_factory=lambda: {"kind": "hold"})

    def stop(self):
        self.route.clear()
        self.deploy = None
        self.progress = self.grab = self.loading = self.lay = self.yielding = 0


@dataclass
class Shot:
    actor: int
    origin: Point
    path: tuple[Point, ...]
    blocked: Point | None
    launch_angle: int
    fired: int
    index: int = 0
    progress: int = 0
    target: Point | None = None

    @property
    def pos(self):
        return self.path[self.index - 1] if self.index else self.origin

    def public(self, friendly):
        q = self.path[self.index] if self.index < len(self.path) else self.blocked
        row = {
            "actor": self.actor,
            "pos": self.pos,
            "angle": bearing(delta(self.pos, q)),
            "next": q,
            "progress": self.progress,
        }
        if friendly:
            row.update(
                origin=self.origin,
                path=self.path,
                launchAngle=self.launch_angle,
                fired=self.fired,
                target=self.target,
            )
        return row


def _cell(value):
    return (
        isinstance(value, (list, tuple))
        and len(value) == 2
        and all(type(n) is int and 0 <= n < 21 for n in value)
    )


def valid_action(action):
    if action is None:
        return True
    if not isinstance(action, dict):
        return False
    kind = action.get("kind")
    if kind == "lay" and "to" in action:
        return len(action) == 2 and _cell(action["to"])
    if kind in ("stop", "surface", "grab", "load", "lay"):
        return len(action) == 1
    if kind in ("move", "fire") and "to" in action:
        return _cell(action["to"]) and (
            len(action) == 2
            or (
                kind == "fire"
                and len(action) == 3
                and "angle" in action
                and type(action["angle"]) is int
                and 0 <= action["angle"] < 360
                and action["angle"] % 15 == 0
            )
        )
    angle = action.get("angle")
    return (
        kind in ("ping", "fire")
        and len(action) == 2
        and type(angle) is int
        and (0 <= angle < 360 and angle % (45 if kind == "ping" else 15) == 0)
    )


@lru_cache(maxsize=1024)
def _fan(chart, origin, angle):
    return tuple(
        add(origin, v)
        for v in product(range(-9, 10), repeat=2)
        if in_fan(v, COMPASS[angle // 45], 9)
        and (chart.water(add(origin, v)) or add(origin, v) in chart.rocks)
        and clear(origin, add(origin, v), chart.rocks)
    )


class Arena:
    hz = HZ
    limit = LIMIT

    def __init__(
        self,
        seed,
        mode,
        styles,
        teams,
        human,
        *,
        battle_seed=None,
        human_seat=0,
        shared_map=True,
        ally_delay_ticks=HZ,
        mine_scan_range=MINE_SCAN_RANGE,
        load_ticks=LOAD,
    ):
        from .arena_ai import STYLES

        if (
            type(seed) is not int
            or abs(seed) >= 2**53
            or (
                battle_seed is not None
                and (type(battle_seed) is not int or not 0 <= battle_seed < 100_000_000)
            )
            or mode not in MODES
            or not isinstance(styles, (list, tuple))
            or not 2 <= len(styles) <= 10
            or type(human) is not bool
            or type(human_seat) is not int
            or not 0 <= human_seat < len(styles)
            or (human_seat != 0 and not human)
            or type(shared_map) is not bool
            or type(ally_delay_ticks) is not int
            or not 0 <= ally_delay_ticks <= 2 * HZ
            or type(mine_scan_range) is not int
            or not 1 <= mine_scan_range <= 9
            or type(load_ticks) is not int
            or not 0 <= load_ticks <= 30 * HZ
            or type(teams) is not int
            or (mode == "duel" and len(styles) != 2)
            or (mode == "tdm" and not 2 <= teams <= min(len(styles), 5))
            or (mode == "ctf" and teams != 2)
            or any(
                s not in STYLES and not (i == human_seat and human and s == "human")
                for i, s in enumerate(styles)
            )
        ):
            raise ValueError("无效的竞技场配置")
        self.seed, self.mode, self.human = seed, mode, human
        self.human_seat = human_seat if human else None
        self.mine_scan_range, self.load_ticks = mine_scan_range, load_ticks
        self.styles = list(styles)
        if human:
            self.styles[human_seat] = "human"
        self.teams = len(styles) if mode in ("ffa", "duel") else teams
        self.human_team = human_seat % self.teams if human else None
        self.team_orders = {
            i: "auto"
            for i in range(len(styles))
            if i != self.human_seat and i % self.teams == self.human_team
        }
        self.battle_seed = battle_seed
        # Independent streams keep a route query from advancing the traffic lottery.
        self.traffic_rng = random.Random(f"traffic:{seed}:{battle_seed}")
        self.seeker_rng = random.Random(f"seeker:{seed}:{battle_seed}")
        routing = random.Random(f"route:{battle_seed}")
        self._route_order = [
            (routing.choice((-1, 1)), routing.choice((-1, 1)))
            if battle_seed is not None and i != self.human_seat
            else (1, 1)
            for i in range(len(styles))
        ]
        self.chart = make_chart(21, seed)
        self.tick = self.inset = 0
        self.done, self.winner = False, None
        self.scores = [0] * self.teams
        self.target = 3 if mode == "ctf" else 0
        self.move_ticks = HZ if self.target else MOVE
        # Row 10 is open in the seeded chart. Supply is five cells from home.
        self.bases = [(1, 10), (19, 10)] if self.target else []
        self.depots = [(6, 10), (14, 10)] if self.target else []
        self.flags = [None] * len(self.bases)
        self.drops = [None] * len(self.bases)
        self._dropped_by = list(range(len(self.bases)))
        self.water = [p for p in product(range(21), repeat=2) if self.chart.water(p)]
        self.starts = []
        self.boats = []
        for i, style in enumerate(self.styles):
            team = i % self.teams
            angle = 2 * math.pi * team / self.teams
            lateral = (0, -2, 2, -4, 4)[i // self.teams]
            preferred = (
                10 - 8 * math.cos(angle) + lateral * math.sin(angle),
                10 + 8 * math.sin(angle) + lateral * math.cos(angle),
            )
            p = self._nearest(preferred, self.starts)
            self.starts.append(p)
            self.boats.append(Boat(p, team, style, bearing(delta(p, (10, 10)), 45)))
        field = Minefield(self.chart, self.starts + self.bases + self.depots, seed, 0.05)
        # Neutral mines have no owner. A deployed mine keeps its owner's ID across respawns.
        self.mines = dict.fromkeys(field.active)
        if battle_seed is not None and not human:
            self._vary_formation(battle_seed)
        # One information channel per team, or per seat in independent-sonar games.
        self.shared_map = shared_map or mode not in ("ctf", "tdm")
        self.ally_delay_ticks = 0 if self.shared_map else ally_delay_ticks
        self._reports = deque(maxlen=self.ally_delay_ticks)
        channels = self.teams if self.shared_map else len(self.boats)
        self.known = [set() for _ in range(channels)]
        self.marked = [{} for _ in range(channels)]
        self.shots = []
        self.events = deque()
        self.pings = []

    def _vary_formation(self, battle_seed):
        """Slide whole ranks sideways together. Never reroll terrain or mines."""
        rng = random.Random(f"formation:{battle_seed}")
        occupied = set(self.starts + self.bases + self.depots)
        for start in range(0, len(self.starts), self.teams):
            rank = self.starts[start : start + self.teams]
            side = rng.choice((-1, 0, 1))
            if not side:
                continue
            positions = []
            for team, p in enumerate(rank):
                angle = math.tau * team / self.teams
                offset = (round(math.sin(angle)) * side, round(math.cos(angle)) * side)
                q = add(p, offset)
                if (
                    q in occupied
                    or q in positions
                    or not self.chart.can_move(p, q)
                    or any(add(q, d) in self.mines for d in ((0, 0), *DIRS.values()))
                ):
                    break
                positions.append(q)
            else:
                occupied.update(positions)
                for j, q in enumerate(positions, start):
                    self.starts[j] = self.boats[j].pos = q
                    self.boats[j].heading = bearing(delta(q, (10, 10)), 45)

    def _nearest(self, point, occupied):
        return min(
            (p for p in self.water if p not in occupied and p not in self.bases + self.depots),
            key=lambda p: (math.dist(point, p), p),
        )

    def _channel(self, i):
        return self.boats[i].team if self.shared_map else i

    def _report(self, j):
        if self.ally_delay_ticks:
            if len(self._reports) < self.ally_delay_ticks:
                return None
            return self._reports[0][j]
        b = self.boats[j]
        return b.pos if b.hp else None

    def _sight(self, channel, pos, radius, *, through_reefs=False):
        return any(
            self._channel(i) == channel
            and b.hp
            and math.dist(b.pos, pos) <= radius
            and (through_reefs or clear(b.pos, pos, self.chart.rocks))
            for i, b in enumerate(self.boats)
        )

    def _seen(self, channel, i):
        b = self.boats[i]
        if channel is None or self._channel(i) == channel:
            return True
        if not b.hp:
            return False
        if b.carry is not None and self._sight(channel, b.pos, 7, through_reefs=True):
            return True
        return self.marked[channel].get(i, -1) > self.tick or self._sight(
            channel, b.pos, 12 if b.refill else 4
        )

    def _contact(self, i, j):
        if i is None:
            return self.boats[j].pos
        if i != j and not self.shared_map and self.boats[i].team == self.boats[j].team:
            return self._report(j)
        return self.boats[j].pos if self.boats[j].hp and self._seen(self._channel(i), j) else None

    def _event(self, actor, kind, pos=None, target=None, *, mine_type=None, command=None):
        b = self.boats[actor]
        # Decide visibility now; later sightings cannot disclose a hidden launch location.
        public = kind in ("score", "steal", "drop", "recover", "return", "sink", "respawn")
        recipients = {self._channel(actor)}
        if target is not None:
            recipients.add(self._channel(target))
        if kind not in (
            "invalid",
            "mine_lost",
            "lay",
            "laying",
            "loading",
            "load_cancel",
            "load",
            "command",
            "yield",
            "stop",
        ):
            recipients.update(
                t
                for t in range(len(self.known))
                if self._seen(t, actor) and (self.shared_map or self.boats[t].team != b.team)
            )
        self.events.append(
            (
                recipients,
                public,
                {
                    "actor": actor,
                    "kind": kind,
                    "tick": self.tick,
                    "pos": pos or b.pos,
                    "target": target,
                    "text": TEXT[kind],
                    **({"mineType": mine_type} if mine_type else {}),
                    **(command or {}),
                },
            )
        )

    def view(self, i):
        """Snapshot from a seat, or the full chart for an observer (i=None)."""
        team = None if i is None else self.boats[i].team
        channel = None if i is None else self._channel(i)
        boats = []
        for j, b in enumerate(self.boats):
            own = channel is None or channel == self._channel(j)
            report = not own and team == b.team
            visible = not report and self._seen(channel, j)
            hidden = not self.shared_map and not visible
            row = {
                "id": j,
                "team": b.team,
                "style": None if report else b.style,
                "hp": None if hidden else b.hp,
                "kills": None if hidden else b.kills,
                "carry": None if report else b.carry,
                "respawn": None if hidden else b.respawn,
                "pos": self._report(j) if report else b.pos if visible else None,
                "heading": b.heading if visible else None,
                "refill": b.refill if visible else None,
                "grab": b.grab if visible else None,
                "lay": b.lay if own else None,
                "loading": b.loading if own else None,
                "order": self.team_orders.get(j) if own else None,
                "route": list(b.route) if own else [],
                "progress": b.progress if own else 0,
                "yielding": b.yielding if own else 0,
                "deploy": b.deploy if own else None,
            }
            for key in ("energy", "ammo", "cooldown", "sonar", "stock", "active"):
                row[key] = getattr(b, key) if own else None
            if own and b.hp and j != self.human_seat:
                row["intent"] = deepcopy(b.intent)
            boats.append(row)
        mines = sorted(self.mines if team is None else self.known[channel])
        events = []
        for recipients, public, e in reversed(self.events):
            # Preserve the complete current tick for replays even in a mass detonation.
            if self.tick - e["tick"] > 12 * HZ or (len(events) >= 24 and e["tick"] < self.tick):
                break
            if (
                channel is not None
                and not self.shared_map
                and e["kind"] == "hit"
                and e["target"] != i
                and self.boats[e["target"]].team == team
            ):
                continue
            if channel is None or channel in recipients:
                events.append(e.copy())
            elif public and (
                self.shared_map
                or self.boats[e["actor"]].team != team
                or e["kind"] not in ("sink", "respawn")
            ):
                events.append({**e, "pos": None})
        return {
            "seed": self.seed,
            "battleSeed": self.battle_seed,
            "mode": self.mode,
            "human": self.human,
            "humanSeat": self.human_seat,
            "sharedMap": self.shared_map,
            "allyDelayTicks": self.ally_delay_ticks,
            "alive": [
                sum(1 for b in self.boats if b.team == t and b.hp) for t in range(self.teams)
            ],
            # The commander remembers their own instructions, not whether an ally complied.
            "assignments": self.team_orders.copy()
            if i is not None and i == self.human_seat
            else {},
            "home": (self.bases if self.target else self.starts)[team]
            if team is not None
            else None,
            "teams": self.teams,
            "side": 21,
            "hz": HZ,
            "tick": self.tick,
            "limit": self.limit,
            "inset": self.inset,
            "moveTicks": self.move_ticks,
            "respawnTicks": RESPAWN,
            "torpedoTicks": SPEED,
            "reloadTicks": RELOAD,
            "sonarTicks": SONAR,
            "refillTicks": REFILL,
            "grabTicks": GRAB,
            "layTicks": LAY,
            "loadTicks": self.load_ticks,
            "mineScanRange": self.mine_scan_range,
            "dropTicks": DROP,
            "rocks": sorted(self.chart.rocks),
            "boats": boats,
            "mines": mines,
            "deployed": [
                {"actor": self.mines[p], "pos": p} for p in mines if self.mines.get(p) is not None
            ],
            "shots": [
                s.public(channel is None or self._channel(s.actor) == channel)
                for s in self.shots
                if channel is None
                or self._channel(s.actor) == channel
                or (self.boats[s.actor].team != team and self._sight(channel, s.pos, 5))
            ],
            "pings": [
                p.copy()
                for p in self.pings
                if channel is None or self._channel(p["actor"]) == channel
            ],
            "events": list(reversed(events)),
            "bases": self.bases.copy(),
            "depots": self.depots.copy(),
            "flags": self.flags.copy(),
            "drops": [d.copy() if d else None for d in self.drops],
            "scores": self.scores.copy(),
            "target": self.target,
            "winner": self.winner,
            "done": self.done,
        }

    def state(self):
        # A permanently eliminated side cannot issue orders or respawn. Let its
        # human watch the remaining battle without opening fog for living allies.
        eliminated = not self.target and not any(
            b.hp and b.team == self.human_team for b in self.boats
        )
        spectating = not self.human or self.done or eliminated
        return {**self.view(None if spectating else self.human_seat), "spectating": spectating}

    def _hazards(self, i):
        team = self.boats[i].team
        blocked = set()
        for pos in self.known[self._channel(i)]:
            owner = self.mines.get(pos)
            if owner is None:
                blocked.add(pos)
            elif self.boats[owner].team != team:
                blocked.add(pos)
                blocked.update(add(pos, offset) for offset in DIRS.values())
        return blocked

    def path(self, i, target):
        """Eight-way A* using only public terrain, identified mines and visible traffic."""
        if not _cell(target):
            return []
        b = self.boats[i]
        start, end = b.pos, tuple(target)
        if start == end or not self.chart.water(end):
            return []
        blocked = self._hazards(i) | {
            point
            for j in range(len(self.boats))
            if j != i and (point := self._contact(i, j)) is not None and point != end
        }
        if end in blocked:
            return []
        parents = {start: None}
        distance = {start: 0}
        # Vary only the last tie-break. Path length and direct-line preference stay fixed.
        sx, sy = self._route_order[i]
        queue = [(0, 0, (0, 0), start)]
        while queue:
            _, _, _, p = heapq.heappop(queue)
            if p == end:
                route = []
                while p != start:
                    route.append(p)
                    p = parents[p]
                return route[::-1]
            steps = distance[p] + 1
            for offset in DIRS.values():
                q = add(p, offset)
                if steps >= distance.get(q, 1000) or q in blocked or not self.chart.can_move(p, q):
                    continue
                parents[q], distance[q] = p, steps
                heuristic = max(map(abs, delta(q, end)))
                heapq.heappush(
                    queue, (steps + heuristic, math.dist(q, end), (sx * q[0], sy * q[1]), q)
                )
        return []

    def _damage(self, victim, attacker=None):
        b = self.boats[victim]
        b.hp -= 1
        if b.hp:
            return
        b.stop()
        b.refill = 0
        if attacker is not None:
            killer = self.boats[attacker]
            killer.kills += 1
            if not self.target:
                self.scores[killer.team] += 1
        self._event(victim, "sink", target=attacker)
        if self.target:
            b.respawn = RESPAWN
            if b.carry is not None:
                self.flags[b.carry] = None
                self.drops[b.carry] = {"pos": b.pos, "ticks": DROP}
                self._dropped_by[b.carry] = victim
                b.carry = None
                self._event(victim, "drop")

    def _home(self, team):
        return self.flags[team] is None and self.drops[team] is None

    def _resolve_drops(self):
        # Any defender, including a carrier, may return their own flag on touch.
        # Landing on the last tick still counts. A fresh drop has all 40 ticks.
        occupants = {b.pos: i for i, b in enumerate(self.boats) if b.hp}
        for team, drop in enumerate(self.drops):
            if drop is None:
                continue
            pos = drop["pos"]
            i = occupants.get(pos)
            if i is not None and self.boats[i].team == team:
                self._event(i, "return", pos)
            elif i is not None and self.boats[i].carry is None:
                self.flags[team] = i
                self.boats[i].carry = team
                self._event(i, "recover", pos)
            elif drop["ticks"] <= 0:
                self._event(self._dropped_by[team], "return", pos)
            else:
                continue
            self.drops[team] = None

    def _remove_mine(self, pos):
        owner = self.mines.pop(pos)
        for marks in self.known:
            marks.discard(pos)
        if owner is not None:
            self.boats[owner].active -= 1
            self._event(owner, "mine_lost", pos)

    def _proximity(self):
        # Determine every trigger and victim after *all* moves. Neither a boat's
        # seat nor its death from the first blast should suppress a second trigger.
        triggered = []
        for pos, owner in self.mines.items():
            if owner is None:
                continue
            team = self.boats[owner].team
            victims = [
                i
                for i, b in enumerate(self.boats)
                if b.hp and b.team != team and max(map(abs, delta(pos, b.pos))) <= 1
            ]
            if victims:
                triggered.append((pos, owner, victims))
        for pos, owner, victims in sorted(triggered):
            self._remove_mine(pos)
            for i in victims:
                b = self.boats[i]
                if b.hp:
                    b.energy = max(0, b.energy - 8)
                    self._event(i, "mine", pos, mine_type="proximity")
                    self._damage(i, owner)

    def _load(self, i):
        b = self.boats[i]
        if not self.target or b.pos != self.depots[b.team] or b.stock >= CAPACITY:
            return False
        if self.load_ticks:
            b.stop()
            b.loading = self.load_ticks
            self._event(i, "loading")
        else:
            self._finish_loading(i)
        return True

    def _finish_loading(self, i):
        self.boats[i].stock = CAPACITY
        self._event(i, "load")

    def _equipment(self, i, kind):
        b = self.boats[i]
        b.stop()
        if self.target:
            enemy = 1 - b.team
            if kind == "load" and self._load(i):
                return
            if kind == "grab" and b.pos == self.bases[enemy] and self._home(enemy):
                b.grab = GRAB
                self._event(i, kind)
                return
            if (
                kind == "lay"
                and b.stock
                and b.active < CAPACITY
                and b.pos not in self.mines
                and b.pos not in self.bases + self.depots
            ):
                b.lay = LAY
                self._event(i, "laying")
                return
        self._event(i, "invalid")

    def _respawn(self, i):
        b = self.boats[i]
        if not b.respawn:
            return
        b.respawn -= 1
        if not b.respawn:
            occupied = {v.pos for v in self.boats if v.hp} | self.mines.keys()
            # Reinforcements enter from a flank, outside the flag pickup lane.
            flank = 3 if (i // 2 + self.tick // RESPAWN) % 2 else 17
            p = self._nearest((self.starts[i][0], flank), occupied)
            self.boats[i] = Boat(
                p, b.team, b.style, 90 if not b.team else 270, active=b.active, kills=b.kills
            )
            for marks in self.marked:
                marks.pop(i, None)
            self._event(i, "respawn")

    def _prepare(self, i, action):
        b = self.boats[i]
        if not b.hp:
            self._respawn(i)
            return False
        b.sonar = max(0, b.sonar - 1)
        b.cooldown = max(0, b.cooldown - 1)
        if b.refill:
            b.refill -= 1
            if not b.refill:
                b.energy, b.ammo = ENERGY, AMMO
                self._event(i, "refill")
            return False
        kind = action.get("kind")
        if b.loading:
            if b.energy and kind in (None, "load") and b.pos == self.depots[b.team]:
                b.loading -= 1
                if not b.loading:
                    self._finish_loading(i)
                return False
            b.loading = 0
            self._event(i, "load_cancel")
        if kind == "surface" or not b.energy:
            b.stop()
            b.refill = REFILL
            self._event(i, "surface")
            return False
        destination = tuple(action["to"]) if kind == "lay" and "to" in action else None
        if b.lay and kind in (None, "lay") and destination in (None, b.pos):
            b.lay -= 1
            if not b.lay:
                b.stock -= 1
                b.active += 1
                self.mines[b.pos] = i
                self.known[self._channel(i)].add(b.pos)
                self._event(i, "lay")
            return False
        b.lay = 0
        if b.grab and kind in (None, "grab"):
            b.grab -= 1
            if not b.grab:
                b.hp, b.energy, b.ammo = 2, ENERGY, AMMO
                b.carry = 1 - b.team
                self.flags[b.carry] = i
                self._event(i, "steal")
            return False
        b.grab = 0
        if destination and destination != b.pos:
            # Only consult identified hazards here. A remote order must not probe fog.
            if (
                not self.target
                or not b.stock
                or b.active >= CAPACITY
                or destination in self.bases + self.depots
                or destination in self.known[self._channel(i)]
            ):
                self._event(i, "invalid")
                return False
            kind = "move"
        if kind in ("load", "grab", "lay"):
            self._equipment(i, kind)
        elif kind == "stop":
            b.stop()
        elif kind == "move":
            dest = tuple(action["to"])
            if b.route and dest != b.route[-1]:
                b.yielding = 0
            b.deploy = destination
            b.route = self.path(i, dest)
            if not b.route:
                b.stop()
                if dest != b.pos:
                    self._event(i, "invalid")
        return True

    def _traffic(self, requested):
        """Resolve arrivals using only the pre-move positions of living boats."""
        occupants = {b.pos: i for i, b in enumerate(self.boats) if b.hp}
        claims = defaultdict(list)
        for i, cell in requested.items():
            claims[cell].append(i)

        # Each free destination accepts one claimant. Each successful departure
        # frees a new destination behind it, including in mixed-team convoys.
        vacancies = deque(sorted(claims.keys() - occupants.keys()))
        moved = set()
        while vacancies:
            contenders = claims[vacancies.popleft()]
            i = contenders[0] if len(contenders) == 1 else self.traffic_rng.choice(contenders)
            moved.add(i)
            origin = self.boats[i].pos
            if origin in claims:
                vacancies.append(origin)

        # A closed cycle needs no initial vacancy. A tail feeding into a cycle
        # cannot displace a member: that would leave the cycle unable to move.
        for i in requested:
            chain = set()
            j = i
            while j in requested and j not in chain and j not in moved:
                chain.add(j)
                j = occupants.get(requested[j])
            if j == i and chain:
                moved.update(chain)
        return moved

    def _yield(self, i, hazard):
        """Allow a slower head-on boat one full move to reach its swap."""
        b = self.boats[i]
        b.yielding += 1
        b.progress = self.move_ticks - 1
        if hazard or (b.yielding == self.move_ticks + 1 and len(b.route) > 1):
            # Replan from the newly committed positions, using only the team's
            # observations. A hidden route or an unobserved mine is never queried.
            route = self.path(i, b.route[-1])
            if route or hazard:
                b.route = route
        if not b.route or b.yielding >= 2 * self.move_ticks:
            b.stop()
            self._event(i, "stop")
        elif b.yielding == 1:
            self._event(i, "yield")

    def _move(self, ready):
        requested = {}
        hazards = set()
        for i in ready:
            b = self.boats[i]
            if b.route:
                b.heading = bearing(delta(b.pos, b.route[0]), 45)
                b.progress += 1
                if b.progress == self.move_ticks:
                    if b.route[0] in self._hazards(i):
                        hazards.add(i)
                    else:
                        requested[i] = b.route[0]
        moved = self._traffic(requested) if requested else set()
        for i in moved:
            b = self.boats[i]
            b.pos = b.route.pop(0)
            b.progress = b.yielding = 0
            b.energy -= 1
        for i in sorted((requested.keys() - moved) | hazards):
            self._yield(i, i in hazards)
        # Only once all winners have moved can mine hits and observations use
        # the new positions consistently, irrespective of a boat's seat number.
        for i in sorted(moved):
            b = self.boats[i]
            pos = b.pos
            if pos in self.mines and self.mines[pos] is None:
                self._remove_mine(pos)
                self._event(i, "mine", pos, mine_type="contact")
                b.energy = max(0, b.energy - 8)
        if self.target:
            self._proximity()
            for i in sorted(moved):
                b = self.boats[i]
                if not b.hp or not b.energy:
                    continue
                if b.deploy == b.pos:
                    self._equipment(i, "lay")
                elif not self.load_ticks or (
                    not b.route
                    and b.carry is None
                    and not any(drop and drop["pos"] == b.pos for drop in self.drops)
                ):
                    # Transit through the depot must not interrupt another mission.
                    self._load(i)

    def _ping(self, i, angle):
        b = self.boats[i]
        cells = _fan(self.chart, b.pos, angle)
        # The full pulse still contacts subs and neutral mines at nine cells.
        # Only the shorter, unobstructed inner sector identifies a hostile sensor.
        for p in self.mines.keys() & set(cells):
            owner = self.mines[p]
            if (
                owner is None
                or self.boats[owner].team == b.team
                or math.dist(b.pos, p) <= self.mine_scan_range
            ):
                self.known[self._channel(i)].add(p)
        echoes = []
        for j, other in enumerate(self.boats):
            if other.hp and other.team != b.team and other.pos in cells:
                self.marked[self._channel(i)][j] = self.tick + 3 * HZ
                echoes.append(other.pos)
        self.pings.append(
            {
                "actor": i,
                "pos": b.pos,
                "angle": angle,
                "tick": self.tick,
                "cells": cells,
                "echoes": tuple(echoes),
            }
        )
        b.energy -= 2
        b.sonar = SONAR
        self._event(i, "ping")

    def _act(self, i, action):
        b = self.boats[i]
        kind = action.get("kind")
        if not b.hp or kind not in ("ping", "fire"):
            return
        if kind == "ping" and b.energy >= 2 and not b.sonar:
            self._ping(i, action["angle"])
            return
        if kind == "fire" and b.energy >= 4 and b.ammo and not b.cooldown:
            if "to" in action:
                path, blocked = plan(self.chart, b.pos, action["to"])
                angle = action.get("angle", bearing(delta(b.pos, action["to"])))
            else:
                angle = action["angle"]
                path, blocked = (), None
                for step in course(angle):
                    p = add(b.pos, step)
                    if not self.chart.can_move(path[-1] if path else b.pos, p):
                        blocked = p
                        break
                    path += (p,)
            if path or blocked is not None:
                target = tuple(action["to"]) if "to" in action else None
                self.shots.append(Shot(i, b.pos, path, blocked, angle, self.tick, target=target))
                b.ammo -= 1
                b.energy -= 4
                b.cooldown = RELOAD
                self._event(i, "fire")
                return
        self._event(i, "invalid")

    def _fly(self, shot):
        shot.progress += 1
        i = shot.actor
        if shot.progress == SPEED:
            if shot.index == len(shot.path):
                self._event(i, "blocked", shot.pos)
                return False
            shot.index += 1
            shot.progress = 0
            if shot.pos in self.mines:
                mine_type = "contact" if self.mines[shot.pos] is None else "proximity"
                self._event(i, "mine_clear", shot.pos, mine_type=mine_type)
                self._remove_mine(shot.pos)
                return False
        # Armed only after the first step. A boat may enter the one-cell seeker
        # between subsequent torpedo steps, even when the launcher has sunk.
        if shot.index:
            team = self.boats[i].team
            near = [
                (math.dist(shot.pos, b.pos), j)
                for j, b in enumerate(self.boats)
                if b.hp and b.team != team and math.dist(shot.pos, b.pos) <= 1
            ]
            if near:
                nearest = min(distance for distance, _ in near)
                targets = [j for distance, j in near if distance == nearest]
                victim = targets[0] if len(targets) == 1 else self.seeker_rng.choice(targets)
                self._event(i, "hit", self.boats[victim].pos, victim)
                self._damage(victim, i)
                return False
        return shot.index < len(shot.path) or shot.blocked is not None

    def _finish(self):
        if self.target:
            self._resolve_drops()
            for i, b in enumerate(self.boats):
                if (
                    b.hp
                    and b.carry is not None
                    and b.pos == self.bases[b.team]
                    and self._home(b.team)
                ):
                    self.scores[b.team] += 1
                    self.flags[b.carry] = None
                    b.carry = None
                    self._event(i, "score")
            if max(self.scores) < self.target and self.tick < self.limit:
                return
            rank = {team: score for team, score in enumerate(self.scores)}
        else:
            if self.tick >= 90 * HZ:
                self.inset = min(9, 1 + (self.tick - 90 * HZ) // (15 * HZ))
                for i, b in enumerate(self.boats):
                    if not b.hp:
                        continue
                    x, y = b.pos
                    outside = min(x, 20 - x, y, 20 - y) < self.inset
                    b.outside = b.outside + 1 if outside else 0
                    if b.outside and b.outside % (10 * HZ) == 0:
                        self._event(i, "storm")
                        self._damage(i)
            live = {b.team for b in self.boats if b.hp}
            if len(live) > 1 and self.tick < self.limit:
                return
            # Only surviving teams may win. At timeout compare survivors, then hull,
            # then enemy kills. Exact ties and simultaneous elimination are draws.
            rank = {}
            for team in live:
                hull = [b.hp for b in self.boats if b.team == team and b.hp]
                rank[team] = (len(hull), sum(hull), self.scores[team])
        best = max(rank.values(), default=None)
        leaders = [t for t, score in rank.items() if score == best]
        self.winner = leaders[0] if len(leaders) == 1 else None
        self.done = True

    def _escorts(self):
        return [i for i in self.team_orders if self._report(i) is not None and i not in self.flags]

    def valid_team_order(self, command):
        if (
            not self.team_orders
            or self.done
            or not self.boats[self.human_seat].hp
            or not isinstance(command, dict)
            or command.keys() != {"target", "order"}
        ):
            return False
        target, order = command["target"], command["order"]
        if order not in TEAM_ORDERS or (order == "recover" and not self.target):
            return False
        if order == "split":
            return (
                self.target
                and target == "all"
                and len(self.team_orders) > 1
                and bool(self._escorts())
            )
        return target == "all" or (type(target) is int and target in self.team_orders)

    def _command(self, command):
        """Assign duties before all pilots read this tick's shared observations."""
        target, order = command["target"], command["order"]
        escort = None
        if order == "split":
            pos = self.boats[self.human_seat].pos
            choices = self._escorts()
            escort = min(
                choices,
                key=lambda i: (
                    self.shared_map and bool(self.boats[i].refill),
                    math.dist(pos, self._report(i)),
                    i,
                ),
            )
            for i in self.team_orders:
                self.team_orders[i] = "escort" if i == escort else "recover"
        else:
            for i in self.team_orders:
                if target in ("all", i):
                    self.team_orders[i] = order
        return {"recipient": target, "order": order, "escort": escort}

    def step(self, action=None, *, team_order=None):
        from . import arena_ai

        if self.done:
            return self.state()
        if not valid_action(action) or (action and not self.human):
            raise ValueError("无效的竞技场指令")
        if team_order is not None and not self.valid_team_order(team_order):
            raise ValueError("无效的舰队指令")
        issued = self._command(team_order) if team_order is not None else None
        # All pilots decide from the same previous frame, before any helm order takes effect.
        orders, intents = [], []
        for i, b in enumerate(self.boats):
            previous = b.intent
            command = action if i == self.human_seat else arena_ai.decide(self, i) if b.hp else None
            orders.append(command or {})
            intents.append(b.intent)
            b.intent = previous
        for b, intent in zip(self.boats, intents):
            b.intent = intent
        if self.ally_delay_ticks:
            self._reports.append(tuple(b.pos if b.hp else None for b in self.boats))
        self.tick += 1
        if issued:
            self._event(self.human_seat, "command", command=issued)
        while self.events and self.tick - self.events[0][2]["tick"] > 12 * HZ:
            self.events.popleft()
        for drop in self.drops:
            if drop is not None:
                drop["ticks"] -= 1
        self.pings = [p for p in self.pings if self.tick - p["tick"] < 3 * HZ]
        ready = [i for i, command in enumerate(orders) if self._prepare(i, command)]
        self._move(ready)
        # Launch all weapons before resolving this tick's impacts. New launches
        # start at progress zero and cannot hit a target until their first step.
        airborne, self.shots = self.shots, []
        for i in ready:
            self._act(i, orders[i])
        self.shots = [s for s in airborne if self._fly(s)] + self.shots
        self._finish()
        return self.state()
