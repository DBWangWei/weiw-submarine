"""Rule-based opponents. A pilot gets only its own public View."""

import random

from .game import HZ, Order, Rules, at_depot, margin, match
from .notebook import Notebook
from .ordnance import echo_target, guided
from .sea import COMPASS, DIRS, add, bearing, delta
from .tracks import candidates

STYLES = ("tracker", "hunter", "silent", "camp", "reader", "blind")


class Pilot:
    def __init__(self, style, seed):
        self.style = style
        self.notes = Notebook() if style == "reader" else None
        self.rng = random.Random(seed)
        self.next_action = self.rng.randint(4, 12)
        self.sweep_angle = None
        self.cue = self.target = self.waypoint = None
        self.last_sound = self.last_target = -1000
        self.last_dodge = self.last_move = -1000

    def listen(self, v):
        if self.notes:
            self.notes.observe(v)
        if v.sounds:
            self.cue = self.rng.choice(v.sounds).angle
            self.last_sound = v.tick
        if v.echoes:
            options = []
            for index, e in enumerate(v.echoes):
                cells = candidates(v.chart, v.sweeps[-1], e)
                if cells - v.chart.rocks:
                    options.append((bool(cells & v.chart.rocks), e.low, e.angle, index))
            if options:
                _, _, self.target, index = min(options)
                if v.rules.bot_guidance:
                    self.waypoint = echo_target(v.chart, v.sweeps[-1], v.echoes[index])
                self.last_target = v.tick
        if v.surfaced:
            self.target = bearing(delta(v.pos, v.surfaced[0]))
            self.waypoint = v.surfaced[0]
            self.last_target = v.tick

    def move(self, v, angle):
        for off in (0, 45, -45, 90, -90, 135, -135, 180):
            a = (angle + off) % 360
            p = add(v.pos, DIRS[COMPASS[a // 45]])
            if p not in v.mines and v.chart.can_move(v.pos, p):
                self.last_move = v.tick
                return Order("move", a)
        return Order("stop")

    def order(self, v):
        self.listen(v)
        if v.refill or v.tick < self.next_action:
            return None
        self.next_action = v.tick + self.rng.randint(6, 11)
        mid = v.chart.side // 2
        center = bearing(delta(v.pos, (mid, mid)), 45)
        late = v.tick >= v.rules.endgame_ticks
        edge = margin(v.chart.side, v.pos)
        flee = v.mode == "ring" and late and edge <= v.inset
        depot = v.mode == "depot" and late and not at_depot(v.chart, v.pos)
        if self.sweep_angle is None:
            self.sweep_angle = center
        if flee and edge < mid - 1:
            return self.move(v, center)
        if v.rules.ammo_capacity and not v.ammo:
            return Order("surface")
        if v.power < 4 and not (depot and v.power):
            return Order("surface")
        if v.threats and v.tick - self.last_dodge > 9 * HZ:
            self.last_dodge = v.tick
            if self.rng.random() < 0.92:
                angle = v.threats[0][1] + self.rng.choice([-90, 90])
                return self.move(v, round(angle / 45) * 45)
        # Against someone who shoots back after hearing a ping, move off
        # the disclosed position immediately. Don't assume an unheard shot.
        if self.notes and self.notes.replies["fire"] and v.sweeps:
            sweep = v.sweeps[-1]
            if v.tick - sweep.tick < 4 * HZ and self.last_move < sweep.tick:
                return self.move(v, (sweep.angle + self.rng.choice((-90, 90))) % 360)
        recent = v.tick - self.last_sound <= 12 * HZ
        fix = v.tick - self.last_target <= 9 * HZ
        if not v.reload and v.power >= 4:
            if self.style == "blind":
                return Order("fire", self.rng.randrange(8) * 45)
            if fix:
                self.last_target = -1000
                if v.rules.bot_guidance and self.waypoint and guided(v.chart, v.pos, self.waypoint):
                    return Order("fire", bearing(delta(v.pos, self.waypoint)), self.waypoint)
                return Order("fire", self.target)
            if self.notes and recent and (v.sonar or v.power < 6):
                self.last_sound = -1000
                return Order("fire", self.cue)
            if (
                recent
                and self.style not in ("tracker", "reader")
                and (self.style != "hunter" or v.sonar > 4 * HZ)
            ):
                self.last_sound = -1000
                return Order("fire", self.cue)
        if depot and (v.power < 12 or v.tick - self.last_move >= 4 * HZ):
            return self.move(v, center)
        scan = self.style == "hunter" or (self.style == "tracker" and v.reload <= 10 * HZ)
        if self.notes:
            # Use the noisy window after a known launch to check a route.
            rearming = (
                self.notes.shot_tick is not None
                and v.tick - self.notes.shot_tick < v.rules.reload_ticks
            )
            scan = (
                (recent and not v.reload)
                or (rearming and v.heading is not None)
                or v.idle >= 16 * HZ
            )
            if scan and not recent and v.heading is not None:
                self.sweep_angle = v.heading
        if scan and not v.sonar and v.power >= 6:
            angle = self.cue if recent else self.sweep_angle
            self.sweep_angle = (angle + 90) % 360
            return Order("ping", angle)
        if v.heading is not None:
            if add(v.pos, DIRS[COMPASS[v.heading // 45]]) in v.mines:
                return self.move(v, v.heading)
            if v.tick - self.last_move >= 6 * HZ or (fix and not depot and not v.threats):
                return Order("stop")
            return None
        if self.style != "camp" and v.tick - self.last_move >= 13 * HZ:
            if recent:
                return self.move(v, (self.cue + self.rng.choice([-90, 90, 0])) % 360)
            angle = center if self.rng.random() < 0.4 else self.rng.randrange(8) * 45
            return self.move(v, angle)
        return None


class Drifter(Pilot):
    """Stress test: camp, but try moving just one cell before each penalty."""

    def __init__(self, seed):
        super().__init__("camp", seed)
        self.anchor = None

    def order(self, v):
        if self.anchor is not None and self.anchor != v.pos:
            self.anchor = None
            self.listen(v)
            return Order("stop")
        ready = self.next_action <= v.tick
        act = super().order(v)
        if not act and ready and v.idle >= 14 * HZ and v.heading is None and not v.refill:
            self.anchor = v.pos
            return self.move(v, self.rng.randrange(8) * 45)
        return act


def name_of(style):
    return style if isinstance(style, str) else style.name


def decide(g, i, pilot):
    """The policy sees only its View. Record rule changes outside the pilot."""
    order = pilot.order(g.view(i))
    if hasattr(pilot, "last_rule"):
        rule = pilot.last_rule
        if rule and (rule != getattr(pilot, "_logged", None) or order.kind in ("fire", "ping")):
            g.event(i, "decision", rule=rule)
        pilot._logged = rule
    return order


def make_pilot(style, seed):
    if not isinstance(style, str):
        return style.pilot(seed)
    if style not in (*STYLES, "drift"):
        raise ValueError(f"未知策略 {style}")
    return Drifter(seed) if style == "drift" else Pilot(style, seed)


def run(seed, mode, styles, side=21, **options):
    g = match(side, len(styles), seed, Rules(mode=mode, **options))
    pilots = [make_pilot(style, seed * 1000 + i) for i, style in enumerate(styles)]
    while not g.done:
        orders = {}
        for i in g.live:
            pilot = pilots[i]
            b = g.boats[i]
            # Skip constructing a full view when no input can affect the pilot.
            if (
                isinstance(pilot, Pilot)
                and g.tick < pilot.next_action
                and not isinstance(pilot, Drifter)
                and not pilot.notes
                and not b.sounds
                and not g.on_surface
                and not (b.sweeps and b.sweeps[-1].tick == g.tick)
            ):
                continue
            order = decide(g, i, pilot)
            if order:
                orders[i] = order
        g.step(orders)
    return g
