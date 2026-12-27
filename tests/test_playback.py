import json
import unittest
from unittest.mock import patch

from submarine import playback, review
from submarine.game import Game, Order, Rules, match
from submarine.sea import Chart

STYLES = ["玩家", "静听"]


def duel(*, start=(2, 8), enemy=(8, 8), rocks=(), **settings):
    return Game(
        Chart(21, frozenset(rocks)),
        [start, enemy],
        seed=3,
        rules=Rules(mode="none", density=0, idle_cost=False, **settings),
    )


def events(replay, kind):
    return [e for e in replay["events"] if e["kind"] == kind]


class PlaybackTests(unittest.TestCase):
    def test_postgame_only_and_read_only_json(self):
        g = duel(limit_ticks=1)
        with self.assertRaises(ValueError):
            playback.build(g, 3, STYLES)
        g.step({0: Order("fire", 90)})
        original = repr(g.events), g.rng.getstate()
        data = playback.build(g, 3, STYLES)
        self.assertEqual(data, json.loads(json.dumps(data)))
        self.assertEqual((repr(g.events), g.rng.getstate()), original)
        self.assertEqual(data["duration"], 1)
        self.assertEqual(data["title"], "平局")
        (fire,) = events(data, "fire")
        self.assertEqual((fire["until"], fire["outcome"]), (2, "inflight"))
        self.assertNotIn("打空", str(data["moments"]))

    def test_launch_origin_and_hit_at_actual_tick(self):
        g = duel(torpedo_ticks=4, move_ticks=4)
        g.boats[1].hp = 1
        g.step({0: Order("fire", 90)})
        g.step({0: Order("move", 0)})
        g.advance(100)
        data = playback.build(g, 3, STYLES)
        (shot,) = events(data, "fire")
        (hit,) = events(data, "hit")
        self.assertEqual(data["winner"], 0)
        self.assertEqual(data["initialHp"], [2, 1])
        self.assertEqual(hit["targetHp"], 0)
        self.assertEqual(shot["pos"], [2, 8])
        self.assertNotEqual(shot["pos"], hit["pos"])
        self.assertEqual(shot["path"][-1], [7, 8])
        self.assertEqual(shot["until"], hit["tick"])
        self.assertEqual(shot["outcome"], "hit")
        self.assertEqual(data["moments"][-1]["tick"], hit["tick"])
        self.assertLessEqual(data["moments"][-1]["start"], shot["tick"])
        self.assertIn("C9", data["moments"][-1]["text"])
        self.assertIn("I9", data["moments"][-1]["text"])

    def test_scan_noise_truth_and_occlusion(self):
        g = duel(rocks=[(5, 7)], clutter=1, limit_ticks=3)
        g.step({0: Order("ping", 90)})
        g.advance(2)
        data = playback.build(g, 3, STYLES)
        (scan,) = events(data, "ping")
        (heard,) = events(data, "heard")
        self.assertEqual(heard["sound"], "ping")
        self.assertEqual(len(scan["echoes"]), 2)
        self.assertIn(["boat", [8, 8]], scan["truth"])
        self.assertIn([5, 7], scan["cells"])
        self.assertNotIn([8, 6], scan["cells"])
        self.assertIn("F8", str(data["moments"]))
        self.assertIn("I9", str(data["moments"]))

    def test_initial_mines_and_refills(self):
        g = duel(limit_ticks=24, refill_ticks=5)
        g.field.active = {(3, 8), (4, 7)}
        g.step({0: Order("move", 90)})
        g.advance(9)
        g.step({0: Order("surface")})
        g.advance(20)
        data = playback.build(g, 3, STYLES)
        self.assertEqual(data["mines"], [[3, 8], [4, 7]])
        self.assertFalse(events(data, "mine")[0]["known"])
        self.assertEqual(events(data, "refill")[0]["tick"], 16)
        self.assertIn("D9", str(data["moments"]))
        self.assertEqual(
            [e["tick"] for e in data["events"]], sorted(e["tick"] for e in data["events"])
        )

    def test_miss_and_reef_blocked_are_distinct(self):
        g = duel(rocks=[(5, 8)], limit_ticks=90)
        g.step({0: Order("fire", 90), 1: Order("fire", 90)})
        g.advance(90)
        data = playback.build(g, 3, STYLES)
        self.assertEqual([e["outcome"] for e in events(data, "fire")], ["blocked", "miss"])
        self.assertEqual(events(data, "fire")[0]["path"], [[3, 8], [4, 8]])
        self.assertIn("F9", str(data["moments"]))
        self.assertIn("礁", str(data["moments"]))

    def test_legacy_uses_actual_orders_and_validates_every_result(self):
        g = match(21, 2, 40, Rules(idle_cost=False))
        g.step({0: Order("ping", 90)})
        g.step({0: Order("move", 180)})
        g.advance(9)
        g.step({0: Order("stop"), 1: Order("surface")})
        g.event(1, "decision", rule="潜伏")
        g.step({0: Order("fire", 90)})
        g.advance(1200)
        text = review.report(g, 40, STYLES)
        replay = playback.parse(text)
        self.assertTrue(replay["legacy"])
        self.assertEqual(replay["events"], playback.build(g, 40, STYLES)["events"])
        self.assertEqual(replay["starts"], [[6, 9], [14, 9]])
        self.assertEqual(replay["mines"], [list(p) for p in sorted(g.field.active)])
        with patch.object(
            review, "report", return_value=text.replace("## 决策", "新增参数。\n\n## 决策")
        ):
            self.assertEqual(playback.parse(text)["events"], replay["events"])
        with self.assertRaises(ValueError):
            playback.parse(text.replace("潜艇(14,9)", "潜艇(19,9)"))
        for bad in (
            "",
            "not a report",
            text.replace("地图 21×21", "地图 99999×99999"),
            text.replace("向 090° 探测", "向 999° 探测"),
            text[:-60],
        ):
            with self.assertRaises(ValueError):
                playback.parse(bad)

    def test_guided_fire_uses_actual_path_to_mine_and_ammo_refills(self):
        g = duel(
            rocks=[(4, 8)],
            enemy=(13, 10),
            ammo_capacity=2,
            detonate_mines=True,
            limit_ticks=55,
            refill_ticks=12,
            reload_ticks=54,
        )
        g.field.active = {(6, 8)}
        g.step({0: Order("fire", 90, target=(6, 8))})
        g.step({0: Order("surface")})
        g.advance(55)
        data = playback.build(g, 3, STYLES)
        (shot,) = events(data, "fire")
        (clear,) = events(data, "mine_clear")
        self.assertEqual(data["ammoCapacity"], 2)
        self.assertEqual(shot["ammo"], 1)
        self.assertEqual(events(data, "refill")[0]["ammo"], 2)
        self.assertEqual(shot["target_cell"], [6, 8])
        self.assertNotIn([4, 8], shot["path"])
        self.assertEqual(shot["path"][-1], [6, 8])
        self.assertEqual(shot["until"], clear["tick"])
        self.assertEqual(shot["outcome"], "mine_clear")
        self.assertEqual(data["mines"], [[6, 8]])
        self.assertEqual(clear["end"], [6, 8])
        self.assertIn("引爆", str(data["moments"]))

    def test_markdown_fallback_with_waypoint_ammo_and_last_tick_shot(self):
        rules = Rules(mode="none", idle_cost=False, ammo_capacity=4, detonate_mines=True)
        g = match(21, 2, 40, rules)
        g.advance(rules.limit_ticks - 1)
        g.step({0: Order("fire", 90, target=g.starts[1])})
        report = review.report(g, 40, STYLES)
        self.assertIn("结束时仍在途", report)
        replay = playback.parse(report)
        self.assertEqual(replay["ammoCapacity"], 4)
        self.assertEqual(replay["events"], playback.build(g, 40, STYLES)["events"])
        with self.assertRaises(ValueError):
            playback.parse(report.replace("鱼雷位于(6,9)", "鱼雷位于(19,9)"))

    def test_no_same_tick_surface_could_inform_shot(self):
        g = duel(enemy=(4, 8), limit_ticks=15)
        g.step({0: Order("fire", 90), 1: Order("surface")})
        g.advance(15)
        data = playback.build(g, 3, STYLES)
        impact = next(m for m in data["moments"] if m["title"] == "我方命中对手")
        self.assertNotIn("上浮", impact["text"])
        self.assertIn("看不到来雷", impact["text"])

    def test_target_moving_into_seeker_uses_actual_impact_cell(self):
        g = duel(enemy=(3, 10), limit_ticks=18)
        g.step({0: Order("fire", 90), 1: Order("move", 0)})
        g.advance(18)
        data = playback.build(g, 3, STYLES)
        (hit,) = events(data, "hit")
        self.assertEqual(hit["tick"], 10)
        self.assertEqual(hit["end"], [3, 9])
        self.assertEqual(events(data, "fire")[0]["path"], [[3, 8]])
        self.assertIn("一格自导", str(data["moments"]))
