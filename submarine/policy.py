"""A small declarative priority list. The pilot only observes its own View."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

from .game import HZ, Order, View
from .notebook import SOUNDS, Notebook
from .ordnance import echo_target, guided
from .sea import COMPASS, DIRS, add, bearing, delta

ACTIONS = {
    "等待": "wait",
    "移动": "move",
    "停止": "stop",
    "探测": "ping",
    "发射": "fire",
    "上浮": "surface",
}
STEPS = {"move": 45, "ping": 45, "fire": 15}
DIRECTIONS = ("中心", "回波", "听音", "上浮艇", "前方", "侧移", "随机")
FLAGS = (
    "移动中",
    "圈外",
    "来雷",
    "发现上浮艇",
    "前方有雷",
    "已知水雷",
    "推测装填中",
    "可发射",
    "可探测",
    "残局",
)
AGES = ("听音近秒", "回波近秒", "我扫近秒")
TIMES = (*AGES, "静默至少秒", "航行至少秒", "开局至少秒")
COUNTS = ("扫后发射声至少", "扫后声呐至少", "来向改变至少")
MAX_POWER = 10_000


@dataclass(frozen=True)
class _Rule:
    name: str
    conditions: tuple
    action: str
    direction: int | str | None
    interval: int


@dataclass(frozen=True)
class Policy:
    name: str
    rules: tuple[_Rule, ...]

    def pilot(self, seed: int):
        return _Pilot(self.rules, seed)


def _fields(obj, keys, label):
    if not isinstance(obj, dict):
        raise ValueError(f"{label}必须是 JSON 对象")  # noqa: TRY004 - malformed policy data
    for key in obj:
        if key not in keys:
            raise ValueError(f"{label}有未知字段 {key!r}")


def _name(value, label):
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 12
        or value.strip() != value
        or not all(c.isalnum() or c in "-_ " for c in value)
    ):
        raise ValueError(
            f"{label}名称须为 1 至 12 个汉字、字母、数字、短横线或下划线，可含内部空格"
        )
    return value


def _ticks(value, label):
    if type(value) not in (int, float) or not 0 <= value <= 300 or value * HZ % 1:
        raise ValueError(f"{label}须为 0 至 300 秒，以 0.25 秒为单位")
    return int(value * HZ)


def _conditions(when, label):
    _fields(
        when,
        (*FLAGS, *TIMES, *COUNTS, "电量至少", "电量至多", "备弹至少", "备弹至多", "听音类型"),
        label,
    )
    for key, value in when.items():
        if key in FLAGS:
            if type(value) is not bool:
                raise ValueError(f"{label}{key}须为 true 或 false")
        elif key == "听音类型":
            if value not in SOUNDS.values():
                raise ValueError(f"{label}听音类型须为 {'、'.join(SOUNDS.values())}")
        elif key in TIMES:
            value = _ticks(value, label + key)
        else:
            limit = MAX_POWER if key.startswith(("电量", "备弹")) else 300
            if type(value) is not int or not 0 <= value <= limit:
                raise ValueError(f"{label}{key}须为 0 至 {limit} 的整数")
        yield key, value
    for resource in ("电量", "备弹"):
        if when.get(resource + "至少", 0) > when.get(resource + "至多", MAX_POWER):
            raise ValueError(f"{label}{resource}至少不能大于{resource}至多")


def _direction(row, action, label):
    if action not in STEPS:
        if "方向" in row:
            raise ValueError(f"{label}{row['动作']}不接受方向，请删去方向字段")
        return None
    step = STEPS[action]
    value = row.get("方向")
    if type(value) is int and 0 <= value < 360 and value % step == 0:
        return value
    choices = DIRECTIONS + (("轮扫",) if action == "ping" else ())
    if value not in choices:
        raise ValueError(
            f"{label}方向须为 0 至 {360 - step} 内 {step} 的整数倍，或 {'、'.join(choices)}"
        )
    return value


def parse_policy(data: dict) -> Policy:
    _fields(data, ("名称", "规则"), "策略")
    name = _name(data.get("名称"), "策略")
    rows = data.get("规则")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 64:
        raise ValueError("规则须为含 1 至 64 条规则的数组")
    rules = []
    used = set()
    for i, row in enumerate(rows, 1):
        label = f"第 {i} 条规则"
        _fields(row, ("名称", "动作", "方向", "当", "间隔秒"), label)
        title = _name(row.get("名称"), label)
        if title in used:
            raise ValueError(f"{label}名称「{title}」重复")
        used.add(title)
        label += f"「{title}」"
        action = row.get("动作")
        if not isinstance(action, str) or action not in ACTIONS:
            raise ValueError(f"{label}动作须为 {'、'.join(ACTIONS)}")
        kind = ACTIONS[action]
        rules.append(
            _Rule(
                title,
                tuple(_conditions(row.get("当", {}), label + "的条件「当」")),
                kind,
                _direction(row, kind, label),
                _ticks(row.get("间隔秒", 0), label + "间隔秒"),
            )
        )
    return Policy(name, tuple(rules))


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"字段 {key!r} 重复")
        obj[key] = value
    return obj


def _invalid_number(value):
    raise ValueError(f"{value} 不是有效的 JSON 数值")


def load_policy(path: Path) -> Policy:
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
        return parse_policy(
            json.loads(text, object_pairs_hook=_unique, parse_constant=_invalid_number)
        )
    except OSError as exc:
        raise ValueError(f"无法读取策略文件 {path}（{exc.strerror}）") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path} 请将文件保存为 UTF-8") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} 第 {exc.lineno} 行第 {exc.colno} 列有 JSON 语法错误") from exc
    except RecursionError as exc:
        raise ValueError(f"{path} JSON 嵌套层次过深") from exc
    except ValueError as exc:
        raise ValueError(f"{path} {exc}") from exc


def _matches(key, actual, requested):
    if actual is None:
        return False
    if key in AGES or key in ("电量至多", "备弹至多"):
        return actual <= requested
    if key in FLAGS or key == "听音类型":
        return actual == requested
    return actual >= requested


def _cell(v, angle):
    return add(v.pos, DIRS[COMPASS[angle // 45]])


class _Pilot:
    def __init__(self, rules, seed):
        self.rules = rules
        self.notes = Notebook()
        self.rng = random.Random(seed)
        self.side = self.rng.choice((-90, 90))
        self.used = {}
        self.sound = self.heard = self.started = None
        self.last_rule = ""

    def _observe(self, v):
        self.notes.observe(v)
        if v.sounds:
            self.sound, self.heard = v.sounds[-1], v.tick
        if v.heading is None:
            self.started = None
        elif self.started is None:
            self.started = max(0, v.tick - 1)
        self.sweep = v.sweeps[-1] if v.sweeps else None
        self.echo = (
            min(self.sweep.echoes, key=lambda e: e.low, default=None) if self.sweep else None
        )
        # Movement is resolved before firing and can spend the last unit of power.
        moving = v.heading is not None
        budget = v.power - int(moving and v.progress + 1 >= v.rules.move_ticks)
        return {
            "移动中": moving,
            "圈外": bool(v.outside),
            "来雷": bool(v.threats),
            "发现上浮艇": bool(v.surfaced),
            "已知水雷": bool(v.mines),
            "前方有雷": moving and _cell(v, v.heading) in v.mines,
            "电量至少": v.power,
            "电量至多": v.power,
            "备弹至少": v.ammo if v.rules.ammo_capacity else float("inf"),
            "备弹至多": v.ammo if v.rules.ammo_capacity else float("inf"),
            "可发射": v.reload <= 1 and budget >= 4 and (not v.rules.ammo_capacity or v.ammo > 0),
            "可探测": v.sonar <= 1 and budget >= 2,
            "残局": v.tick >= v.rules.endgame_ticks,
            "静默至少秒": v.idle if v.idle >= 0 else None,
            "航行至少秒": v.tick - self.started if moving else None,
            "开局至少秒": v.tick,
            "听音类型": SOUNDS.get(self.sound.kind) if self.sound else None,
            "听音近秒": v.tick - self.heard if self.sound else None,
            "回波近秒": v.tick - self.sweep.tick if self.echo else None,
            "我扫近秒": v.tick - self.sweep.tick if self.sweep else None,
            "扫后发射声至少": self.notes.replies["fire"],
            "扫后声呐至少": self.notes.replies["ping"],
            "来向改变至少": self.notes.shifts,
            "推测装填中": self.notes.shot_tick is not None
            and v.tick - self.notes.shot_tick < v.rules.reload_ticks,
        }

    def _angle(self, v, direction):
        if type(direction) is int:
            return direction
        if direction == "随机":
            return self.rng.randrange(8) * 45
        if direction == "前方":
            return v.heading
        if direction == "听音":
            return self.sound.angle if self.sound else None
        if direction == "回波":
            return self.echo.angle if self.echo else None
        if direction == "上浮艇":
            return bearing(delta(v.pos, v.surfaced[0])) if v.surfaced else None
        if direction == "侧移":
            if v.threats:
                return v.threats[0][1] + self.side
            if self.sweep and (self.sound is None or self.sweep.tick >= self.heard):
                return self.sweep.angle + self.side
            return self.sound.angle + self.side if self.sound else None
        if direction == "轮扫" and self.sweep:
            return self.sweep.angle + 90
        mid = (v.chart.side // 2,) * 2
        if v.pos == mid:
            return 0 if direction == "轮扫" else None
        return bearing(delta(v.pos, mid))

    def _order(self, v, facts, rule):
        kind = rule.action
        if kind == "stop" and v.heading is None:
            return None
        if kind not in STEPS:
            return Order(kind)
        if (kind == "fire" and not facts["可发射"]) or (kind == "ping" and not facts["可探测"]):
            return None
        angle = self._angle(v, rule.direction)
        if angle is None:
            return None
        step = STEPS[kind]
        angle = round(angle / step) * step % 360
        if kind == "fire" and v.rules.bot_guidance:
            target = None
            if rule.direction == "回波":
                target = echo_target(v.chart, self.sweep, self.echo)
            elif rule.direction == "上浮艇":
                target = v.surfaced[0]
            if target and guided(v.chart, v.pos, target):
                return Order("fire", bearing(delta(v.pos, target)), target)
        if kind != "move":
            return Order(kind, angle)
        offsets = (0,)
        if rule.direction == "侧移":
            offsets = (0, 180)
        elif rule.direction == "中心":
            offsets = (0, 45, -45, 90, -90)
        for offset in offsets:
            target = (angle + offset) % 360
            p = _cell(v, target)
            if p not in v.mines and v.chart.can_move(v.pos, p):
                return Order(kind, target)
        return None

    def order(self, view: View) -> Order | None:
        facts = self._observe(view)
        self.last_rule = ""
        if view.refill or view.power == 0:
            return None
        for rule in self.rules:
            if rule.name in self.used and view.tick - self.used[rule.name] < rule.interval:
                continue
            if all(_matches(k, facts[k], value) for k, value in rule.conditions):
                order = self._order(view, facts, rule)
                if order is not None:
                    self.last_rule = rule.name
                    self.used[rule.name] = view.tick
                    return order
        return None
