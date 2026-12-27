"""Deterministic referee. 4 Hz input, continuous cruise, independent cooldowns."""

from __future__ import annotations

import math
import random
from collections import Counter
from dataclasses import dataclass, field

from .mines import Minefield
from .ordnance import RANGE, course, plan
from .sea import COMPASS, DIRS, Chart, Point, add, bearing, clear, delta, in_fan, make_chart
from .tracks import Sweep

HZ = 4
MOVE, SPEED = 10, 8  # ticks per boat / torpedo cell
SONAR, RELOAD, REFILL = 8 * HZ, 45 * HZ, 10 * HZ
ENDGAME, LIMIT = 120 * HZ, 300 * HZ
MODES = ("ring", "listen", "depot", "none")


@dataclass(frozen=True)
class Rules:
    mode: str = "ring"
    capacity: int = 32
    clutter: float = 0.18
    density: float = 0.06
    idle_cost: bool = True
    restart_noise: bool = False
    move_ticks: int = MOVE
    torpedo_ticks: int = SPEED
    sonar_ticks: int = SONAR
    reload_ticks: int = RELOAD
    refill_ticks: int = REFILL
    endgame_ticks: int = ENDGAME
    limit_ticks: int = LIMIT
    idle_after_ticks: int = 20 * HZ
    idle_repeat_ticks: int = 10 * HZ
    mine_loss: int = 8
    mine_detection: float = 0.90
    ammo_capacity: int = 0  # Explicitly unlimited for legacy recipes.
    detonate_mines: bool = False
    bot_guidance: bool = False

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError(f"未知残局规则 {self.mode}")
        for key, value in vars(self).items():
            if (key.endswith("_ticks") or key in ("capacity", "mine_loss")) and (
                type(value) is not int or value <= 0
            ):
                raise ValueError(f"{key} 应为正整数")
            if key in (
                "idle_cost",
                "restart_noise",
                "detonate_mines",
                "bot_guidance",
            ) and not isinstance(value, bool):
                raise ValueError(f"{key} 应为布尔值")
        for key, limit in (("density", 0.15), ("clutter", 1), ("mine_detection", 1)):
            val = getattr(self, key)
            if type(val) not in (int, float) or not 0 <= val <= limit:
                raise ValueError(f"{key} 应在 0 和 {limit} 之间")
        if type(self.ammo_capacity) is not int or self.ammo_capacity < 0:
            raise ValueError("ammo_capacity 应为非负整数，0 表示无限")
        if self.capacity < 8:
            raise ValueError("capacity 不得低于外围补给量 8")


DEFAULT_RULES = Rules()
VARIANTS = {
    "wake": {"density": 0.06, "idle_cost": True, "restart_noise": True},
    "classic": {"density": 0.0, "idle_cost": False},
    "mines": {"density": 0.06, "idle_cost": False},
    "idle": {"density": 0.0, "idle_cost": True},
    "both": {"density": 0.06, "idle_cost": True},
}


@dataclass(frozen=True)
class Order:
    kind: str = "wait"
    angle: int = 0
    target: Point | None = None


@dataclass(frozen=True)
class Echo:
    angle: int
    low: int
    high: int


@dataclass(frozen=True)
class Sound:
    kind: str
    angle: int


@dataclass
class Boat:
    pos: Point
    hp: int = 2
    power: int = 32
    heading: int | None = None
    progress: int = 0
    reload: int = 0
    sonar: int = 0
    refill: int = 0
    outside: int = 0
    idle: int = 0
    mines: set = field(default_factory=set)
    sweeps: list = field(default_factory=list)
    sounds: list = field(default_factory=list)
    rock: Point | None = None
    messages: list = field(default_factory=list)
    ammo: int = 0


@dataclass(frozen=True)
class View:
    chart: Chart
    tick: int
    mode: str
    inset: int
    pos: Point
    hp: int
    power: int
    heading: int | None
    progress: int
    reload: int
    sonar: int
    refill: int
    outside: int
    sweeps: tuple
    sounds: tuple
    rock: Point | None
    surfaced: tuple
    threats: tuple
    outgoing: tuple
    messages: tuple
    idle: int
    mines: frozenset[Point]
    rules: Rules = DEFAULT_RULES
    ammo: int = 0

    @property
    def echoes(self):
        if self.sweeps and self.sweeps[-1].tick == self.tick:
            return self.sweeps[-1].echoes
        return ()


@dataclass
class Stats:
    first_clue: int | None = None
    first_hit: int | None = None
    contacts: int = 0
    pings: int = 0
    shots: int = 0
    hits: int = 0
    surfaces: int = 0
    storm_hits: int = 0
    mine_hits: int = 0
    pump_events: int = 0


@dataclass
class Torpedo:
    owner: int
    pos: Point
    angle: int
    fired: int
    origin: Point
    path: tuple[Point, ...] = ()
    blocked: Point | None = None
    turning: bool = False


def margin(side, pos):
    x, y = pos
    return min(x, y, side - 1 - x, side - 1 - y)


def at_depot(chart, pos):
    mid = chart.side // 2
    return max(abs(pos[0] - mid), abs(pos[1] - mid)) <= 2


class Game:
    def __init__(self, chart, positions, seed=0, rules=DEFAULT_RULES):
        self.chart, self.rules = chart, rules
        self.rng = random.Random(seed)
        self.tick = self.inset = 0
        self.boats = [
            Boat(pos, power=rules.capacity, ammo=rules.ammo_capacity) for pos in positions
        ]
        self.starts = tuple(b.pos for b in self.boats)
        self.field = Minefield(chart, self.starts, seed, rules.density)
        self.live = list(range(len(self.boats)))
        self.stats = [Stats() for b in self.boats]
        self.ghosts = {p for p in sorted(chart.rocks) if self.rng.random() < rules.clutter}
        self.torpedoes = []
        self.events = []  # referee-only timeline for post-match analysis
        self.on_surface = {}

    @property
    def done(self):
        return len(self.live) < 2 or self.tick >= self.rules.limit_ticks

    def view(self, i):
        b = self.boats[i]
        surfaced = tuple(
            p for j, p in self.on_surface.items() if j != i and math.dist(p, b.pos) <= 12
        )
        threats = tuple(
            (t.pos, t.angle)
            for t in self.torpedoes
            if i != t.owner
            and t.pos != t.origin
            and math.dist(t.pos, b.pos) <= 5
            and clear(b.pos, t.pos, self.chart.rocks)
        )
        return View(
            self.chart,
            self.tick,
            self.rules.mode,
            self.inset,
            b.pos,
            b.hp,
            b.power,
            b.heading,
            b.progress,
            b.reload,
            b.sonar,
            b.refill,
            b.outside,
            tuple(b.sweeps),
            tuple(b.sounds),
            b.rock,
            surfaced,
            threats,
            tuple(t.pos for t in self.torpedoes if t.owner == i),
            tuple(b.messages),
            b.idle if self.rules.idle_cost else -1,
            frozenset(b.mines),
            self.rules,
            b.ammo,
        )

    def event(self, i, kind, **data):
        self.events.append(dict(tick=self.tick, actor=i, pos=self.boats[i].pos, kind=kind, **data))

    def clue(self, i):
        if self.stats[i].first_clue is None:
            self.stats[i].first_clue = self.tick

    def noise(self, i, kind, radius, direction=None, *, location=None):
        origin = location if location is not None else self.boats[i].pos
        for j in self.live:
            if j == i:
                continue
            b = self.boats[j]
            v = delta(origin, b.pos)
            if abs(v[0]) > radius or abs(v[1]) > radius or math.hypot(*v) > radius:
                continue
            if direction and not in_fan(v, direction, radius) and math.hypot(*v) > 4:
                continue
            if kind != "listen" and not clear(origin, b.pos, self.chart.rocks):
                continue
            # Report a random octant centre within 45 degrees of the true source.
            raw = math.degrees(math.atan2(-v[0], v[1]))
            angle = self.rng.randint(math.ceil(raw / 45 - 1), math.floor(raw / 45 + 1)) * 45 % 360
            b.sounds.append(Sound(kind, angle))
            self.clue(j)
            extra = {"location": location} if location is not None else {}
            self.event(j, "heard", source=i, sound=kind, angle=angle, **extra)

    def scan(self, i, angle):
        b, stat = self.boats[i], self.stats[i]
        direction = COMPASS[angle // 45]
        stat.pings += 1
        b.idle = 0
        found = self.field.scan(b.pos, angle, self.rules.mine_detection)
        b.mines.update(found)
        self.noise(i, "ping", 12, direction)
        echoes, truth = [], []

        def visible(p):
            return in_fan(delta(b.pos, p), direction, 9) and clear(b.pos, p, self.chart.rocks)

        def record(p, kind):
            v = delta(b.pos, p)
            distance = math.ceil(math.hypot(*v))
            low = self.rng.randint(max(1, distance - 2), min(7, distance))
            echoes.append(Echo(bearing(v), low, low + 2))
            truth.append((kind, p))

        for j in self.live:
            if j != i and visible(self.boats[j].pos):
                record(self.boats[j].pos, "boat")
                stat.contacts += 1
                self.clue(i)
        rocks = [p for p in self.chart.rocks if visible(p)]
        b.rock = min(rocks, key=lambda p: (math.dist(b.pos, p), p), default=None)
        for p in sorted(rocks):
            if p in self.ghosts:
                record(p, "reef")
        pairs = list(zip(echoes, truth))
        self.rng.shuffle(pairs)
        echoes = [e for e, _ in pairs]
        truth = [t for _, t in pairs]
        b.sweeps.append(Sweep(self.tick, b.pos, angle, tuple(echoes)))
        b.sweeps[:] = b.sweeps[-3:]
        self.event(
            i,
            "ping",
            angle=angle,
            truth=truth,
            mines=found,
            echoes=[(e.angle, e.low, e.high) for e in echoes],
        )

    def prepare(self, i, order):
        b = self.boats[i]
        b.sounds.clear()
        b.messages.clear()
        b.rock = None
        b.sonar = max(0, b.sonar - 1)
        b.reload = max(0, b.reload - 1)
        if b.refill:
            b.idle = 0
            b.refill -= 1
            if not b.refill:
                remote = (
                    self.rules.mode == "depot"
                    and self.tick >= self.rules.endgame_ticks
                    and not at_depot(self.chart, b.pos)
                )
                b.power = max(8, b.power) if remote else self.rules.capacity
                b.ammo = self.rules.ammo_capacity
                b.messages.append("补给完成，备弹已补满" if b.ammo else "补给完成")
            return None
        if order.kind == "surface" or b.power == 0:
            b.idle = 0
            b.refill = self.rules.refill_ticks
            b.heading, b.progress = None, 0
            self.stats[i].surfaces += 1
            self.event(i, "surface", forced=b.power == 0)
            return None
        b.idle += 1
        if order.kind in ("move", "stop"):
            self.event(i, "steer", angle=order.angle if order.kind == "move" else None)
        if order.kind == "stop":
            b.heading, b.progress = None, 0
        if order.kind == "move":
            b.heading = order.angle
        if b.heading is not None:
            b.progress += 1
            if b.progress == self.rules.move_ticks:
                b.progress = 0
                return add(b.pos, DIRS[COMPASS[b.heading // 45]])
        return None

    def steer(self, orders):
        moves = {i: self.prepare(i, orders.get(i, Order())) for i in self.live}
        counts = Counter(moves.values())
        occupied = {self.boats[i].pos for i in self.live}
        moved = []
        restarts = set()
        for i, p in moves.items():
            if p is None:
                continue
            b = self.boats[i]
            if counts[p] > 1 or p in occupied or not self.chart.can_move(b.pos, p):
                b.heading = None
                b.messages.append("航道受阻，已停船")
                continue
            if self.rules.restart_noise and b.idle >= 16 * HZ:
                restarts.add(i)
            b.pos = p
            b.idle = 0
            b.power -= 1
            moved.append(i)
            self.event(i, "move")
        for i in moved:
            b = self.boats[i]
            spotted = b.pos in b.mines
            b.mines.discard(b.pos)
            if self.field.trigger(b.pos):
                b.power = max(0, b.power - self.rules.mine_loss)
                self.stats[i].mine_hits += 1
                self.event(i, "mine", known=spotted)
                b.messages.append(f"触雷！损失至多 {self.rules.mine_loss} 电，发出噪声")
                self.noise(i, "mine", 12)
            elif i in restarts:
                self.noise(i, "restart", 9)
                b.messages.append("久停后起步，噪声增大")
            else:
                self.noise(i, "move", 4)
        return moved

    def act(self, i, order):
        b = self.boats[i]
        if b.refill or order.kind not in ("ping", "fire"):
            return
        ping = order.kind == "ping"
        cost = 2 if ping else 4
        cooldown = b.sonar if ping else b.reload
        if not ping and self.rules.ammo_capacity and not b.ammo:
            b.messages.append("备弹耗尽，请按 U 上浮补给")
        elif b.power < cost:
            b.messages.append("电量不足，按 U 上浮")
        elif cooldown:
            b.messages.append("声呐冷却中" if ping else "鱼雷装填中")
        elif ping:
            b.power -= cost
            b.sonar = self.rules.sonar_ticks
            self.scan(i, order.angle)
        else:
            path, block = (), None
            details = {}
            if order.target is not None:
                path, block = plan(self.chart, b.pos, order.target)
                if not path:
                    b.messages.append("航点不可达，请选择九步内的水域")
                    return
                details.update(path=path, target_cell=tuple(order.target))
            b.power -= cost
            if self.rules.ammo_capacity:
                b.ammo -= 1
                details["ammo"] = b.ammo
            b.reload = self.rules.reload_ticks
            self.stats[i].shots += 1
            shot = Torpedo(i, b.pos, order.angle, self.tick, b.pos, path, block)
            if path:
                # A straight 15° ray alternates diagonal and axial grid steps.
                # Keep its bearing steady when displaying the incoming threat.
                shot.turning = any(p != add(b.pos, d) for p, d in zip(path, course(order.angle)))
            self.torpedoes.append(shot)
            self.noise(i, "fire", 8)
            self.event(i, "fire", angle=order.angle, **details)
            b.messages.append(f"发射 {order.angle:03}°")

    def fly(self, t, moved):
        age = self.tick - t.fired
        if age < self.rules.torpedo_ticks:
            return True
        k = age // self.rules.torpedo_ticks
        stepping = age % self.rules.torpedo_ticks == 0
        if stepping:
            if t.path:
                p = t.path[k - 1] if k <= len(t.path) else t.blocked
            else:
                p = add(t.origin, course(t.angle)[k - 1])
            if not self.chart.can_move(t.pos, p):
                self.event(t.owner, "blocked", fired=t.fired, end=p)
                self.boats[t.owner].messages.append("鱼雷受阻，已失效")
                return False
            if t.turning:
                # Only the observed direction of travel is public, never the waypoint.
                t.angle = bearing(delta(t.pos, p))
            t.pos = p
            if self.rules.detonate_mines:
                # Only the shooter knows the torpedo actually entered this cell.
                # Even a safe crossing disproves an out-of-date mine mark.
                owner = self.boats[t.owner]
                owner.mines.discard(p)
                if self.field.trigger(p):
                    self.event(t.owner, "mine_clear", fired=t.fired, end=p)
                    owner.messages.append(f"鱼雷引爆水雷，已清除 ({p[0]},{p[1]})")
                    self.noise(t.owner, "mine", 12, location=p)
                    return False
        # A submarine can enter the seeker radius between two torpedo steps.
        p = t.pos
        targets = []
        for j in self.live if stepping else moved:
            if j == t.owner:
                continue
            q = self.boats[j].pos
            if math.dist(p, q) <= 1 and clear(p, q, self.chart.rocks):
                targets.append((math.dist(p, q), j))
        if targets:
            nearest = min(targets)[0]
            j = self.rng.choice([j for d, j in targets if d == nearest])
            self.boats[j].hp -= 1
            self.boats[j].messages.append("遭鱼雷命中，艇体 −1")
            self.boats[t.owner].messages.append("命中敌艇！")
            stat = self.stats[t.owner]
            stat.hits += 1
            if stat.first_hit is None:
                stat.first_hit = self.tick
            self.event(t.owner, "hit", target=j, fired=t.fired, end=self.boats[j].pos)
            return False
        if k == RANGE:
            self.event(t.owner, "miss", fired=t.fired, end=p)
            self.boats[t.owner].messages.append("鱼雷打空，射程耗尽")
            return False
        return True

    def machinery(self, i):
        """Quiet ambush is free for a while. Actual motion or a ping restarts the timer."""
        b = self.boats[i]
        elapsed = b.idle - self.rules.idle_after_ticks
        if elapsed < 0 or elapsed % self.rules.idle_repeat_ticks:
            return
        level = 1 + elapsed // self.rules.idle_repeat_ticks
        loss = min(b.power, 2 * level, 8)
        b.power -= loss
        self.stats[i].pump_events += 1
        self.event(i, "pump", loss=loss)
        b.messages.append(f"辅助泵启动，耗 {loss} 电并发声")
        self.noise(i, "pump", min(6 + 2 * level, 12))

    def pressure(self):
        if self.tick < self.rules.endgame_ticks:
            return
        elapsed = self.tick - self.rules.endgame_ticks
        if self.rules.mode == "ring":
            self.inset = min(
                (self.chart.side - 3) // 2, 1 + (self.chart.side - 3) * elapsed // (2 * 135 * HZ)
            )
            for i in self.live:
                b = self.boats[i]
                b.outside = b.outside + 1 if margin(self.chart.side, b.pos) < self.inset else 0
                if b.outside and b.outside % (10 * HZ) == 0:
                    b.hp -= 1
                    self.stats[i].storm_hits += 1
                    b.messages.append("圈外受损，艇体 −1")
                    self.event(i, "storm")
        elif self.rules.mode == "listen" and elapsed % (12 * HZ) == 0:
            radius = 6 + self.chart.side * 2 * elapsed // (120 * HZ)
            for i in self.live:
                self.noise(i, "listen", radius)

    def step(self, orders):
        if self.done:
            return
        self.tick += 1
        moved = self.steer(orders)
        self.on_surface = {i: self.boats[i].pos for i in self.live if self.boats[i].refill}
        for i in self.live:
            for j, p in self.on_surface.items():
                if i != j and math.dist(p, self.boats[i].pos) <= 12:
                    self.clue(i)
            if i in orders:
                self.act(i, orders[i])
            if self.rules.idle_cost:
                self.machinery(i)
        self.torpedoes = [t for t in self.torpedoes if self.fly(t, moved)]
        self.pressure()
        self.live = [i for i in self.live if self.boats[i].hp > 0]

    def advance(self, ticks):
        for _ in range(ticks):
            if self.done:
                break
            self.step({})


def match(side, count, seed, rules=DEFAULT_RULES):
    """A close, unobstructed initial contact for duels. Spread out fleets."""
    rng = random.Random(seed + 101)
    chart = make_chart(side, seed)
    cells = [(x, y) for x in range(side) for y in range(side) if chart.water((x, y))]
    rng.shuffle(cells)
    if count == 2:
        for a in cells:
            for b in cells:
                if 7 <= math.dist(a, b) <= 9 and clear(a, b, chart.rocks):
                    pair = [a, b]
                    rng.shuffle(pair)
                    return Game(chart, pair, seed, rules)
        raise ValueError("地图太小，找不到无遮挡的双人出生点")
    positions = []
    for p in cells:
        if all(max(abs(x - p[0]), abs(y - p[1])) >= 3 for x, y in positions):
            positions.append(p)
        if len(positions) == count:
            rng.shuffle(positions)
            return Game(chart, positions, seed, rules)
    raise ValueError("地图太小，无法布置出生点")
