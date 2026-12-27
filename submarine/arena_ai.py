"""Multiplayer pilots. Every decision uses one team's visible state and the public chart."""

from __future__ import annotations

import math
import random
from functools import lru_cache
from typing import NamedTuple

from .ordnance import RANGE, guided
from .sea import COMPASS, DIRS, add, bearing, delta

STYLES = ("aggressive", "scout", "defender", "escort", "intercept", "runner", "minelayer")
_ATTACK_ORDER = ("runner", "aggressive", "scout", "intercept", "escort", "defender", "minelayer")


class _Tactics(NamedTuple):
    patrol: int
    lane: int
    evade: int
    flank: int
    priority: tuple[int, ...]


@lru_cache(maxsize=256)
def _tactics(seed, seat):
    """One set of preferences per seat and battle, independent of the referee's RNG."""
    if seed is None:
        return _Tactics(0, 7, -1, 1, tuple(range(10)))
    rng = random.Random(f"fleet:{seed}:{seat}")
    return _Tactics(
        rng.randrange(8),
        rng.choice((-8, -7, -6, -5, 5, 6, 7, 8)),
        rng.choice((-1, 1)),
        rng.choice((-1, 1)),
        tuple(rng.sample(range(10), 10)),
    )


def _distance(p, q):
    return max(abs(p[0] - q[0]), abs(p[1] - q[1]))


def _offset(p, direction, forward, sideways=0):
    dx, dy = direction
    return p[0] + dx * forward - dy * sideways, p[1] + dy * forward + dx * sideways


def _direction(p, q):
    return DIRS[COMPASS[bearing(delta(p, q), 45) // 45]]


class _Pilot:
    def __init__(self, chart, view, i):
        self.chart = chart
        self.view = view
        self.me = view["boats"][i]
        self.pos = self.me["pos"]
        self.team = self.me["team"]
        self.style = self.me["style"]
        self.intent = {"kind": "hold"}
        self.drops = view["drops"]
        self.human_id = view.get("humanSeat", 0) if view["human"] else None
        self.shared_map = view.get("sharedMap", True)
        self.directive = self.me.get("order") or "auto"
        self.battle_seed = view.get("battleSeed")
        self.tactics = _tactics(self.battle_seed, i)
        self.team_priority = _tactics(self.battle_seed, self.team).priority
        self.mines = set(view["mines"])
        self.traps = {
            mine["pos"]
            for mine in view["deployed"]
            if view["boats"][mine["actor"]]["team"] != self.team
        }
        self.danger = {add(p, d) for p in self.traps for d in DIRS.values()} | self.traps
        self.blocked = self.danger | (self.mines - {mine["pos"] for mine in view["deployed"]})
        self.occupied = set()
        self.moving = set()
        self.allies = []
        self.targets = []
        for boat in view["boats"]:
            p = boat["pos"]
            if boat["id"] == i or p is None or boat["hp"] == 0:
                continue
            if view["mode"] != "ffa" and boat["team"] == self.team:
                self.allies.append(boat)
                # A delayed report can guide an escort, but cannot establish
                # that this square is still occupied or about to be vacated.
                if not self.shared_map:
                    continue
                if boat["route"]:
                    self.moving.add(p)
            else:
                self.targets.append(boat)
                if boat["heading"] is not None and not (
                    boat["refill"] or boat["grab"] or boat["lay"]
                ):
                    self.moving.add(p)
            self.occupied.add(p)
        self.targets.sort(
            key=lambda b: (
                b["carry"] != self.team,
                _distance(self.pos, b["pos"]),
                b["hp"],
                self.tactics.priority[b["id"]],
            )
        )
        self.commander = next((b for b in self.allies if b["id"] == self.human_id), None)
        self.carrier = next((b for b in self.allies if b["id"] in view["flags"]), None)
        if self.directive == "recover":
            stolen = view["flags"][self.team] is not None or self.drops[self.team] is not None
            self.directive = "defend" if stolen else "attack"
        if self.directive == "escort" and self.commander is None:
            self.directive = "defend"

    def _safe(self, p):
        return self.chart.water(p) and p not in self.blocked and p not in self.occupied

    def _move(self, target, intent):
        # The referee plans the actual route using only the pilot's known obstacles.
        # Keep the current route while it is safe. Do not restart it every tick.
        edge = self.view["inset"]
        last = self.chart.side - 1 - edge
        x, y = target
        goal = min(last, max(edge, x)), min(last, max(edge, y))
        # A visible enemy can keep requesting the same empty cell as us. After
        # a blocked move, sidestep once without looking at their planned route.
        if self.targets and any(
            e["actor"] == self.me["id"]
            and e["kind"] == "stop"
            and self.view["tick"] - e["tick"] < self.view["moveTicks"]
            for e in self.view["events"]
        ):
            side = _offset(self.pos, _direction(self.pos, goal), 0, self.tactics.flank)
            if self._safe(side) and self.chart.can_move(self.pos, side):
                goal = side
        if goal in self.danger:
            intent = "avoid"
            # A dropped flag or the entrance to a base may be inside the blast
            # radius. Clear it from outside when a safe shot is available.
            if (
                not self.me["route"]
                and not self.me["cooldown"]
                and self.me["ammo"]
                and self.me["energy"] >= 4
            ):
                for mine in sorted(self.traps):
                    if _distance(goal, mine) <= 1 and guided(self.chart, self.pos, mine):
                        self.intent = {"kind": "clear", "to": list(mine)}
                        return {"kind": "fire", "to": list(mine)}
        route = self.me["route"]
        # A moving neighbour may vacate the cell in the same tick. Leave
        # simultaneous swaps and follow-through to the referee.
        if not self._safe(goal) and not (goal in self.moving and goal not in self.blocked):
            nearby = (add(goal, d) for d in DIRS.values())
            goal = min(
                (p for p in nearby if self._safe(p)),
                key=lambda p: _distance(self.pos, p),
                default=self.pos,
            )
        self.intent = {"kind": intent, "to": list(goal)}
        if goal == self.pos:
            if self.me["cooldown"] and self.targets and intent in ("pursue", "intercept"):
                self.intent = {"kind": "reload"}
            return {"kind": "stop"} if route else None
        if self.blocked.intersection(route):
            self.intent = {"kind": "avoid", "to": list(goal)}
            return {"kind": "move", "to": list(goal)}
        if route and route[-1] == goal:
            return None
        return {"kind": "move", "to": list(goal)}

    def _shoot(self):
        # Movement resolves before launch. A target on the range boundary can
        # become unreachable on this tick, or a step can spend the last unit.
        origin = self.pos
        if self.me["route"] and self.me["progress"] + 1 == self.view["moveTicks"]:
            if self.me["energy"] <= 4:
                return None
            origin = self.me["route"][0]
        for boat in self.targets:
            p = boat["pos"]
            distance = _distance(self.pos, p)
            if distance > RANGE:
                continue
            # Lead by the observed heading, never by an opponent's intended route.
            ahead = [p]
            if p in self.moving:
                direction = DIRS[COMPASS[boat["heading"] // 45]]
                delay = distance * self.view["torpedoTicks"] // self.view["moveTicks"]
                for _ in range(min(delay, 3)):
                    q = add(ahead[-1], direction)
                    if not self.chart.can_move(ahead[-1], q):
                        break
                    ahead.append(q)
            for aim in reversed(ahead):
                path = guided(self.chart, origin, aim)
                if path and not self.mines.intersection(path[: path.index(aim) + 1]):
                    return {"kind": "fire", "to": list(aim)}
        return None

    def _dodge(self):
        for shot in self.view["shots"]:
            actor = shot["actor"]
            if actor == self.me["id"] or (
                self.view["mode"] != "ffa" and self.view["boats"][actor]["team"] == self.team
            ):
                continue
            if not shot["next"] or _distance(self.pos, shot["pos"]) > 4:
                continue
            step = delta(shot["pos"], shot["next"])
            line = [_offset(shot["pos"], step, n) for n in range(1, 5)]
            if min(_distance(q, self.pos) for q in line) > 1:
                continue
            for sign in (self.tactics.evade, -self.tactics.evade):
                p = _offset(self.pos, step, 0, sign * 2)
                if self._safe(p) and self.chart.can_move(self.pos, p):
                    return p
        return None

    def _patrol(self, center, radius):
        # Offset sweeps so even identical pilots cover different approach lanes.
        phase = (
            self.view["tick"] // 54 + 3 * self.me["id"] + self.view["seed"] + self.tactics.patrol
        ) % 8
        return _offset(center, DIRS[COMPASS[phase]], radius)

    def _screen(self, ally, toward):
        p = ally["pos"]
        # Even if we only know the last report, give the escort target room.
        self.occupied.add(p)
        if ally["route"]:
            toward = ally["route"][0]
        if self.directive == "escort":
            # If all escorts receive the same order, assign different corners.
            rank = sum(
                b["id"] < self.me["id"]
                and b is not self.commander
                and (not self.shared_map or b.get("order") == "escort")
                for b in self.allies
            )
            return _offset(p, _direction(p, toward), 1 if rank < 2 else -1, 1 if rank % 2 else -1)
        rank = sum(b["id"] < self.me["id"] for b in self.allies)
        flank = self.tactics.flank if rank % 2 else -self.tactics.flank
        return _offset(p, _direction(p, toward), 1, flank)

    def _approach(self, base):
        # Cross away from the central sonar corridor. A seeded pilot keeps its
        # lane throughout the battle. Legacy pilots alternate on a timer.
        if abs(base[0] - self.pos[0]) > self.chart.side // 2:
            mid = self.chart.side // 2
            lane = self.tactics.lane
            if self.battle_seed is None:
                phase = self.view["seed"] + self.me["id"] + self.view["tick"] // 240
                lane = 7 if phase % 2 else -7
            return self._move((mid, mid + lane), "flank")
        return self._move(base, "attack")

    def _mine_order(self, home, away):
        depot = self.view["depots"][self.team]
        if not self.me["stock"]:
            return {"kind": "load"} if self.pos == depot else self._move(depot, "load")
        # Guard the central approach and both flanks, leaving the flag itself clear.
        for flank in (0, -2, 2, -3, 3):
            flank *= self.tactics.flank
            p = _offset(home, _direction(home, away), 3, flank)
            if self._safe(p) and p not in self.mines and p not in self.view["depots"]:
                return {"kind": "lay"} if self.pos == p else self._move(p, "deploy")
        return self._move(self._patrol(home, 4), "guard")

    def _guard_before_loading(self):
        """Compare the time to return from the depot with a visible raider's ETA."""
        if not self.targets or self.view["flags"][self.team] is not None:
            return None
        home = self.view["bases"][self.team]
        depot = self.view["depots"][self.team]
        raider = min(self.targets, key=lambda b: _distance(home, b["pos"]))
        gap = _distance(home, raider["pos"])
        if gap > 2:
            # A nearby teammate can cover the trip, unless already leaving the base.
            if self.shared_map and any(
                _distance(home, ally["pos"]) <= 3
                and not (ally["refill"] or ally.get("loading") or ally["carry"] is not None)
                and (not ally["route"] or _distance(home, ally["route"][-1]) <= 3)
                for ally in self.allies
            ):
                return None
            step = self.view["moveTicks"]
            remaining = self.me.get("loading") or self.view["loadTicks"]
            travel = _distance(self.pos, depot) + _distance(depot, home)
            if travel * step + remaining < gap * step + self.view["grabTicks"]:
                return None
        # Meet the approach close to the flag rather than following a decoy out to sea.
        return _offset(home, _direction(home, raider["pos"]), min(gap, 2))

    def _dropped_flag(self):
        """Send a single available pilot per flag, prioritising a handoff before expiry."""
        candidates = [
            boat
            for boat in (self.me, *self.allies)
            if (boat is self.me or self.shared_map)
            and not (boat["grab"] or boat["refill"] or boat["lay"])
            and boat["id"] != self.human_id
            and boat.get("order") in (None, "auto")
        ]
        for team in (1 - self.team, self.team):
            drop = self.drops[team]
            if not drop:
                continue
            target = drop["pos"]
            options = []
            for boat in candidates:
                if team != self.team and boat["carry"] is not None:
                    continue
                distance = _distance(boat["pos"], target)
                eta = distance * self.view["moveTicks"] - boat["progress"]
                if eta <= drop["ticks"] and distance <= boat["energy"]:
                    tie = self.team_priority[boat["id"]]
                    options.append((eta, boat["carry"] is not None, tie, boat))
            if options:
                responder = min(options)[-1]
                if responder is self.me:
                    return target, "recover" if team == self.team else "pickup"
                candidates.remove(responder)
        return None

    def _flag_order(self):
        bases, flags = self.view["bases"], self.view["flags"]
        home = bases[self.team]
        rivals = [t for t in range(len(bases)) if t != self.team]
        other = min(rivals, key=lambda t: (flags[t] is not None, _distance(self.pos, bases[t])))
        away = bases[other]
        thief_id = flags[self.team]
        thief = self.view["boats"][thief_id] if thief_id is not None else None
        carrier = self.carrier
        if self.me["carry"] is not None:
            # In a one-on-one flag swap, one carrier must give chase. Otherwise
            # both would wait at their own bases for the rest of the match.
            seed = self.view["seed"] if self.battle_seed is None else self.battle_seed
            pursuit_team = (seed + self.view["tick"] // 240 + 1) % 2
            if (
                thief
                and not self.allies
                and (self.team == pursuit_team or thief["id"] == self.human_id)
            ):
                if thief["pos"]:
                    if self.me["cooldown"] and _distance(self.pos, thief["pos"]) < 5:
                        return self._move(
                            _offset(thief["pos"], _direction(away, home), 3, 4), "intercept"
                        )
                    return self._move(thief["pos"], "intercept")
                # Take up an oblique firing position instead of waiting nose to
                # nose at the enemy base for another simultaneous exchange.
                base = bases[thief["team"]]
                if _distance(self.pos, base) < 7:
                    flank = -4 if (self.view["tick"] // 240) % 2 else 4
                    return self._move(_offset(base, _direction(base, home), 4, flank), "intercept")
                return self._move(base, "intercept")
            return self._move(home, "deliver")
        hunters = self.shared_map and any(
            b["carry"] is None and b["style"] != "escort" for b in self.allies
        )
        if thief and not (carrier and hunters and self.style == "escort"):
            # A stolen flag identifies its team, not a hidden boat's position.
            goal = thief["pos"] or bases[thief["team"]]
            if self.style == "intercept" and thief["pos"]:
                goal = self._cut_off(goal, bases[thief["team"]])
            return self._move(goal, "intercept")
        if carrier and self.style not in ("defender", "minelayer"):
            return self._move(self._screen(carrier, home), "escort")
        if self.style == "minelayer" and self.me["active"] < 3:
            return self._mine_order(home, away)

        # Elect one attacker even in a team made entirely of supporting roles.
        if self.shared_map:
            pilots = [
                b
                for b in [self.me, *self.allies]
                if b["style"] in _ATTACK_ORDER and b.get("order") not in ("defend", "escort")
            ]
            runner = min(
                pilots,
                key=lambda b: (
                    _ATTACK_ORDER.index(b["style"]),
                    self.team_priority[b["id"]],
                ),
            )
        else:
            # Without role reports, screen the most advanced reported position.
            runner = min(
                [self.me, *self.allies],
                key=lambda b: (_distance(b["pos"], away), self.team_priority[b["id"]]),
            )
        if not carrier and runner is self.me:
            return self._approach(away)
        if self.style in ("defender", "minelayer"):
            guards = [b for b in self.targets if _distance(home, b["pos"]) <= 6]
            if guards:
                return self._move(guards[0]["pos"], "guard")
            return self._move(self._patrol(_offset(home, _direction(home, away), 2), 2), "guard")
        if self.style == "escort":
            return self._move(self._screen(runner, away), "escort")
        if self.style == "intercept":
            if self.targets:
                return self._move(self._cut_off(self.targets[0]["pos"], home), "intercept")
            return self._move(_offset(home, _direction(home, away), 6), "guard")
        if self.style == "aggressive":
            return (
                self._move(self.targets[0]["pos"], "pursue")
                if self.targets
                else self._move(away, "attack")
            )
        return self._approach(away)

    def _cut_off(self, p, destination):
        ahead = min(2, _distance(p, destination))
        return _offset(p, _direction(p, destination), ahead)

    def _combat_order(self, center):
        if self.style == "escort" and self.allies:
            leader = min(
                self.allies,
                key=lambda b: (
                    b["hp"] if self.shared_map else _distance(self.pos, b["pos"]),
                    self.team_priority[b["id"]],
                ),
            )
            return self._move(self._screen(leader, center), "escort")
        if self.targets:
            target = self.targets[0]
            p = target["pos"]
            if self.style == "intercept" and target["heading"] is not None:
                return self._move(
                    _offset(p, DIRS[COMPASS[target["heading"] // 45]], 2), "intercept"
                )
            if self.style in ("scout", "runner") and _distance(self.pos, p) < 5:
                return self._move(_offset(p, _direction(p, self.pos), 3, 2), "flank")
            if self.style != "defender" or _distance(self.pos, p) <= 4:
                return self._move(p, "pursue")
        radius = {"scout": 6, "runner": 5, "defender": 1, "minelayer": 2}.get(self.style, 3)
        return self._move(
            self._patrol(center, radius), "guard" if self.style == "defender" else "patrol"
        )

    def _command_order(self, center):
        """Resolve the commander's persistent assignment using this team's view."""
        ctf = self.view["mode"] == "ctf"
        home = self.view["bases"][self.team] if ctf else self.view["home"]
        away = self.view["bases"][1 - self.team] if ctf else center
        if self.me["carry"] is not None:
            return self._move(home, "deliver")
        if self.directive == "escort":
            toward = home if self.commander is self.carrier else away
            return self._move(self._screen(self.commander, toward), "escort")
        if self.directive == "defend":
            if ctf:
                drop = self.drops[self.team]
                if drop:
                    return self._move(drop["pos"], "recover")
                thief = self.view["flags"][self.team]
                if thief is not None:
                    # We know the thief's destination even if contact was lost.
                    return self._move(self.view["boats"][thief]["pos"] or away, "intercept")
            for contact in self.targets:
                if _distance(home, contact["pos"]) <= 5:
                    return self._move(contact["pos"], "guard")
            return self._move(self._patrol(home, 2), "guard")
        if ctf:
            drop = self.drops[1 - self.team]
            if drop:
                return self._move(drop["pos"], "pickup")
            if self.carrier:
                return self._move(self._screen(self.carrier, home), "escort")
            return self._approach(away)
        if self.targets:
            return self._move(self.targets[0]["pos"], "pursue")
        return self._move(self._patrol(center, 3), "patrol")

    def order(self):
        me = self.me
        if not me["hp"]:
            self.intent = None
            return None
        ctf = self.view["mode"] == "ctf"
        auto = self.directive == "auto"
        assault = self.directive in ("auto", "attack")
        # Let compatible timed actions finish. New assignments may interrupt
        # grabbing, laying and loading, but surfacing cannot be cancelled.
        if me["refill"] or (me["grab"] and assault) or (me["lay"] and auto):
            self.intent = {"kind": "supply" if me["refill"] else "grab" if me["grab"] else "lay"}
            return None
        if auto and me["route"] and me["route"][0] in self.danger:
            return self._move(me["route"][-1], "avoid")
        handoff = self._dropped_flag() if auto and ctf and any(self.drops) else None
        # Start moving immediately. Once under way it is still possible to
        # fire in self-defence without abandoning the race to the flag.
        if handoff and (not me["route"] or me["route"][-1] != handoff[0]):
            return self._move(*handoff)
        guard = None
        if auto and ctf and self.style == "minelayer" and not me["stock"] and me["active"] < 3:
            guard = self._guard_before_loading()
        if (
            me.get("loading")
            and auto
            and self.style == "minelayer"
            and me["carry"] is None
            and guard is None
            and self.view["flags"][self.team] is None
        ):
            dodge = self._dodge()
            if dodge:
                return self._move(dodge, "dodge")
            # A routine sonar ping or speculative shot would restart the whole transfer.
            self.intent = {"kind": "load", "to": list(self.pos)}
            return None
        if ctf and assault and me["carry"] is None:
            for t, base in enumerate(self.view["bases"]):
                if (
                    t != self.team
                    and self.pos == base
                    and self.view["flags"][t] is None
                    and not self.drops[t]
                ):
                    return {"kind": "grab"}
        if me["ammo"] and not me["cooldown"] and me["energy"] >= 4:
            shot = self._shoot()
            if shot:
                return shot
        if handoff:
            return self._move(*handoff)
        dodge = self._dodge()
        if dodge:
            return self._move(dodge, "dodge")
        if me["energy"] < 4 or (
            not me["ammo"] and (me["carry"] is None or self.view["flags"][self.team] is not None)
        ):
            return {"kind": "surface"}
        if guard is not None and me["carry"] is None:
            return self._move(guard, "guard")
        center = (self.chart.side // 2,) * 2
        if auto:
            action = self._flag_order() if ctf else self._combat_order(center)
        else:
            action = self._command_order(center)
            if action is None and (me.get("loading") or me["lay"] or me["grab"]):
                return {"kind": "stop"}
        if action and (not auto or action["kind"] in ("lay", "load", "fire")):
            return action
        scout = auto and self.style == "scout"
        if (
            not me["sonar"]
            and me["energy"] >= 8
            and me["carry"] is None
            and (not self.targets or scout)
        ):
            aim = center
            if ctf and self.intent["kind"] in ("attack", "flank", "escort"):
                # Keep a sweep in reserve for the likely defensive belt three cells
                # in front of the enemy flag. Never consult unrevealed mine locations.
                away = self.view["bases"][1 - self.team]
                gap = math.dist(self.pos, away) - 3
                radius = self.view["mineScanRange"]
                if radius < gap <= radius + self.view["sonarTicks"] / self.view["moveTicks"]:
                    return action
                if gap <= radius:
                    return {"kind": "ping", "angle": bearing(delta(self.pos, away), 45)}
            if ctf and _distance(self.pos, center) < 5:
                aim = self.view["bases"][(self.team + 1) % len(self.view["bases"])]
            direction = bearing(delta(self.pos, aim), 45)
            if scout:
                direction += (-45, 0, 45)[(self.view["tick"] // 24) % 3]
            return {"kind": "ping", "angle": direction % 360}
        return action


def decide(arena, i):
    pilot = _Pilot(arena.chart, arena.view(i), i)
    action = pilot.order()
    # Publish only an activity label and, where applicable, its chart cell.
    # The referee filters it from enemy views and hides it after sinking.
    if action and action["kind"] in ("fire", "ping", "surface", "lay", "load", "grab"):
        kind = action["kind"]
        if pilot.intent["kind"] != "clear":
            pilot.intent = {"kind": {"surface": "supply", "ping": "probe"}.get(kind, kind)}
            if "to" in action:
                pilot.intent["to"] = list(action["to"])
    arena.boats[i].intent = pilot.intent
    return action
