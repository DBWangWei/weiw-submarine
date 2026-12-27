import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from submarine.game import HZ, MOVE, RELOAD, Echo, Game, Order, Sound, match
from submarine.policy import load_policy, parse_policy
from submarine.sea import Chart
from submarine.tracks import Sweep


def rule(name="静候", action="等待", direction=None, **when):
    row = {"名称": name, "动作": action, "当": when}
    if direction is not None:
        row["方向"] = direction
    return row


def policy(*rules):
    return parse_policy({"名称": "测试艇", "规则": list(rules)})


class ValidationTests(unittest.TestCase):
    def test_strict_schema(self):
        for data, text in [
            (None, "对象"),
            ({}, "名称"),
            ({"名称": "", "规则": [rule()]}, "名称"),
            ({"名称": "A\nB", "规则": [rule()]}, "名称"),
            ({"名称": "艇", "规则": []}, "规则"),
            ({"名称": "艇", "规则": [None]}, "第 1 条"),
            ({"名称": "艇", "规则": [rule()], "源码": "pass"}, "源码"),
            ({"名称": "艇", "规则": [rule(), rule()]}, "重复"),
        ]:
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, text):
                parse_policy(data)

    def test_unknown_values_and_units_are_rejected(self):
        for row, key in [
            ({"名称": "缺动作"}, "动作"),
            (dict(rule(), 方位=0), "方位"),
            (dict(rule(), 当=[]), "当"),
            (rule(移动中=1), "移动中"),
            (rule(匿名=True), "匿名"),
            (rule(电量至多=-1), "电量至多"),
            (rule(电量至多=True), "电量至多"),
            (rule(电量至少=10001), "电量至少"),
            (rule(电量至少=17, 电量至多=15), "电量"),
            (rule(回波近秒=0.1), "回波近秒"),
            (rule(听音近秒=float("inf")), "听音近秒"),
            (rule(听音类型="敌人"), "听音类型"),
            (rule(听音类型=[]), "听音类型"),
            (rule(action="转头"), "动作"),
            (rule(action="发射"), "方向"),
            (rule(action="发射", direction=-15), "方向"),
            (rule(action="发射", direction=360), "方向"),
            (rule(action="发射", direction=[]), "方向"),
            (rule(action="发射", direction="对方坐标"), "方向"),
            (rule(action="探测", direction=15), "方向"),
            (rule(action="移动", direction=True), "方向"),
            (rule(action="停止", direction=0), "方向"),
            (dict(rule(), 间隔秒=301), "间隔秒"),
        ]:
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, key):
                policy(row)

    def test_load_errors_are_actionable(self):
        with TemporaryDirectory() as folder:
            p = Path(folder) / "艇.json"
            for content, message in [
                (b"{", "行"),
                (b"\xff", "UTF-8"),
                ('{"名称":"甲","名称":"乙"}'.encode(), "重复"),
                (b'{"bad":NaN}', "NaN"),
            ]:
                p.write_bytes(content)
                with self.assertRaisesRegex(ValueError, message):
                    load_policy(p)
            p.write_text(json.dumps({"名称": "好艇", "规则": [rule()]}), encoding="utf-8")
            self.assertEqual(load_policy(p).name, "好艇")


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.v = Game(Chart(21), [(3, 10), (10, 10)]).view(0)

    def test_priority_cooldowns_and_explicit_wait(self):
        p = policy(
            rule("还击", "发射", "听音", 听音近秒=2, 听音类型="声呐"),
            rule("补电", "上浮", 电量至多=4),
            rule(),
        ).pilot(7)
        self.assertEqual(p.order(self.v), Order())
        self.assertEqual(p.last_rule, "静候")
        fresh = replace(self.v, tick=1, sounds=(Sound("ping", 90),))
        self.assertEqual(p.order(fresh), Order("fire", 90))
        self.assertEqual(p.last_rule, "还击")
        self.assertEqual(p.order(replace(self.v, tick=2, power=4, reload=50)), Order("surface"))
        self.assertEqual(p.last_rule, "补电")
        self.assertEqual(p.order(replace(self.v, tick=9)), Order("fire", 90))
        self.assertEqual(p.order(replace(self.v, tick=10)), Order())
        self.assertIsNone(p.order(replace(self.v, tick=11, refill=2)))

    def test_recent_echo_is_cleared_by_empty_sweep(self):
        p = policy(rule("发射", "发射", "回波", 回波近秒=3)).pilot(1)
        scan = Sweep(1, self.v.pos, 90, (Echo(105, 3, 5),))
        self.assertEqual(p.order(replace(self.v, tick=1, sweeps=(scan,))), Order("fire", 105))
        empty = Sweep(2, self.v.pos, 90, ())
        self.assertIsNone(p.order(replace(self.v, tick=2, sweeps=(scan, empty))))
        self.assertIsNone(p.order(replace(self.v, tick=14, sweeps=(scan,))))

    def test_known_mines_and_actions(self):
        bow = replace(self.v, heading=90, mines=frozenset({(4, 10)}))
        p = policy(
            rule("停车", "停止", 前方有雷=True),
            rule("进圈", "移动", "中心", 圈外=True),
            rule("扫中", "探测", "中心", 移动中=False),
        ).pilot(9)
        self.assertEqual(p.order(bow), Order("stop"))
        self.assertEqual(p.order(replace(self.v, tick=1, outside=3)), Order("move", 90))
        self.assertEqual(p.order(replace(self.v, tick=2)), Order("ping", 90))
        self.assertIsNone(policy(rule("直航", "移动", 90)).pilot(7).order(bow))

    def test_visible_target_and_perpendicular_dodge(self):
        p = policy(
            rule("横避", "移动", "侧移", 来雷=True), rule("抢攻", "发射", "上浮艇", 发现上浮艇=True)
        ).pilot(7)
        threat = replace(self.v, threats=(((5, 10), 270),))
        self.assertIn(p.order(threat), (Order("move", 0), Order("move", 180)))
        self.assertEqual(p.order(replace(self.v, tick=1, surfaced=((4, 11),))), Order("fire", 135))

    def test_notebook_observations_and_no_shared_memory(self):
        plan = policy(rule("试探", "探测", 45, 扫后发射声至少=1, 推测装填中=True))
        p = plan.pilot(1)
        scan = Sweep(1, self.v.pos, 90, ())
        for tick in range(1, 4 * HZ + 2):
            v = replace(
                self.v, tick=tick, sweeps=(scan,), sounds=(Sound("fire", 90),) if tick == 2 else ()
            )
            act = p.order(v)
        self.assertEqual(act, Order("ping", 45))
        self.assertIsNone(plan.pilot(1).order(v))
        self.assertIsNone(p.order(replace(self.v, tick=2 + RELOAD)))

    def test_interval_and_energy_after_a_move(self):
        p = policy(dict(rule("试探", "探测", "中心"), 间隔秒=1)).pilot(2)
        self.assertEqual(p.order(self.v), Order("ping", 90))
        self.assertIsNone(p.order(replace(self.v, tick=HZ - 1)))
        self.assertIsNone(p.order(replace(self.v, tick=HZ, heading=90, power=2, progress=MOVE - 1)))
        self.assertEqual(p.order(replace(self.v, tick=HZ + 1)), Order("ping", 90))

    def test_custom_timers_and_capacity_use_the_current_views_rules(self):
        rules = replace(self.v.rules, capacity=1000, move_ticks=2, reload_ticks=3, endgame_ticks=4)
        v = replace(self.v, power=1000, rules=rules)
        p = policy(
            rule("末段", "探测", 90, 残局=True, 电量至少=999),
            rule("对方装填", "发射", "听音", 推测装填中=True),
        ).pilot(2)
        self.assertEqual(p.order(replace(v, sounds=(Sound("fire", 90),))), Order("fire", 90))
        self.assertIsNone(p.order(replace(v, tick=3)))
        self.assertEqual(p.order(replace(v, tick=4)), Order("ping", 90))
        moving = replace(v, heading=0, progress=1, power=2)
        self.assertIsNone(policy(rule("试探", "探测", 90)).pilot(1).order(moving))

    def test_unobserved_launch_never_triggers_a_rule(self):
        p = policy(rule("还击", "发射", "听音"), rule("趁机扫描", "探测", "中心", 推测装填中=True))
        g = Game(Chart(21), [(2, 7), (18, 7)])
        g.step({1: Order("fire", 270)})
        self.assertIsNone(p.pilot(0).order(g.view(0)))

    def test_replayable_example_duel(self):
        folder = Path(__file__).resolve().parents[1] / "strategies"
        plans = [load_policy(folder / filename) for filename in ("ambush.json", "probe.json")]

        def run():
            g = match(21, 2, 40)
            pilots = [plan.pilot(i) for i, plan in enumerate(plans)]
            while not g.done:
                orders = {}
                for i, pilot in enumerate(pilots):
                    action = pilot.order(g.view(i))
                    if action:
                        self.assertTrue(pilot.last_rule)
                        orders[i] = action
                g.step(orders)
            self.assertGreater(g.stats[1].pings, 0)
            self.assertGreater(sum(s.shots for s in g.stats), 0)
            return g.events

        self.assertEqual(run(), run())
