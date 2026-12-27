"""Regression tests for the opt-in GUI weapons and paired legacy rules."""

import unittest
from dataclasses import replace

from submarine import bots, game, review
from submarine.ordnance import echo_target, guided, plan
from submarine.policy import parse_policy
from submarine.sea import Chart, add, bearing, delta
from submarine.tracks import Sweep


def arena(rocks=(), start=(4, 10), enemy=(15, 14), **changes):
    settings = {
        "ammo_capacity": 4,
        "detonate_mines": True,
        "density": 0,
        "torpedo_ticks": 2,
        "idle_cost": False,
        "refill_ticks": 3,
        "reload_ticks": 3,
    }
    settings.update(changes)
    return game.Game(Chart(21, frozenset(rocks)), [start, enemy], rules=game.Rules(**settings))


class GuidanceTests(unittest.TestCase):
    def test_at_an_exact_bearing_match_the_existing_straight_course(self):
        p = (10, 10)
        chart = Chart(21)
        for a in range(0, 360, 15):
            path = tuple(add(p, d) for d in game.course(a))
            self.assertEqual(guided(chart, p, path[6]), path, a)

    def test_unreachable_or_invalid_never_spends_power_or_a_shot(self):
        for target in ((4, 10), (14, 10), (-1, 0), (6, 10), (True, 5), (3,), "xy", (7, 10)):
            g = arena([(6, y) for y in range(21)])
            self.assertFalse(guided(g.chart, (4, 10), target))
            g.step({0: game.Order("fire", 90, target)})
            self.assertEqual((g.view(0).power, g.view(0).ammo, g.view(0).reload), (32, 4, 0))
            self.assertFalse(g.torpedoes)
            self.assertEqual(g.stats[0].shots, 0)
            self.assertTrue(g.view(0).messages)
            self.assertFalse(g.view(1).sounds)

    def test_shortest_legal_detour_then_continue_on_final_course(self):
        g = arena([(6, 10), (6, 9), (4, 9), (5, 9)])
        start, target = (4, 10), (8, 10)
        path = guided(g.chart, start, target)
        self.assertEqual(len(path), 9)
        self.assertEqual(path.index(target), 3)
        self.assertTrue(all(g.chart.can_move(p, q) for p, q in zip((start, *path), path)))
        angles = [bearing(delta(p, q)) for p, q in zip((start, *path), path)]
        self.assertTrue(all((a - b) % 360 in (0, 45, 315) for a, b in zip(angles, angles[1:])))
        self.assertEqual(len(set(angles[path.index(target) :])), 1)
        g.step({0: game.Order("fire", 90, target)})
        shot = next(e for e in g.events if e["kind"] == "fire")
        self.assertEqual((shot["target_cell"], shot["path"]), (target, path))
        self.assertEqual(g.torpedoes[0].path, path)
        for p in path[:-1]:
            g.advance(2)
            self.assertEqual(g.torpedoes[0].pos, p)
        g.advance(2)
        self.assertFalse(g.torpedoes)
        self.assertEqual(g.events[-1]["kind"], "miss")
        self.assertEqual(g.events[-1]["end"], path[-1])

    def test_straight_guided_flight_keeps_its_bearing_between_rasterized_cells(self):
        g = arena()
        target = add(g.boats[0].pos, game.course(75)[6])
        g.step({0: game.Order("fire", 75, target)})
        for _ in range(8):
            g.advance(2)
            self.assertEqual(g.torpedoes[0].angle, 75)

    def test_continuation_keeps_flying_past_target_but_never_through_a_reef(self):
        g = arena([(9, 10)])
        path, obstacle = plan(g.chart, (4, 10), (6, 10))
        self.assertEqual(path, ((5, 10), (6, 10), (7, 10), (8, 10)))
        self.assertEqual(obstacle, (9, 10))
        g.step({0: game.Order("fire", 90, (6, 10))})
        g.advance(10)
        self.assertFalse(g.torpedoes)
        self.assertEqual(g.events[-1]["kind"], "blocked")
        self.assertEqual(g.events[-1]["end"], obstacle)
        self.assertIn("撞礁", "".join(review.lines(g)))

    def test_cannot_clip_a_closed_diagonal(self):
        chart = Chart(21, frozenset([(0, 1), (1, 0)]))
        self.assertFalse(guided(chart, (0, 0), (1, 1)))

    def test_guide_uses_one_cell_seeker_and_debrief_uses_actual_path(self):
        g = arena([(7, 10), (8, 10)], enemy=(11, 10))
        g.step({0: game.Order("fire", 90, (11, 10))})
        first_seen = None
        while g.torpedoes:
            g.step({})
            if g.view(1).threats and first_seen is None:
                first_seen = g.tick
        self.assertIsNotNone(first_seen)
        self.assertEqual(g.view(1).hp, 1)
        self.assertIn(f"{first_seen / game.HZ:g}秒 来雷首次可见", "".join(review.lines(g, 1)))
        self.assertIn("航点", "".join(review.lines(g)))
        self.assertIn("航点", review.report(g, 0, ["甲", "乙"]))

    def test_echo_target_only_uses_water_candidates(self):
        echo = game.Echo(90, 3, 5)
        sweep = Sweep(1, (5, 8), 90, (echo,))
        self.assertEqual(echo_target(Chart(21), sweep, echo), (9, 8))
        self.assertEqual(echo_target(Chart(21, frozenset({(9, 8)})), sweep, echo), (8, 8))
        self.assertIsNone(echo_target(Chart(21, frozenset({(8, 8)})), sweep, echo))


class OrdnanceTests(unittest.TestCase):
    def test_finite_supply_refills_only_on_surface_completion(self):
        g = arena(ammo_capacity=1)
        g.step({0: game.Order("fire", 90)})
        self.assertEqual(g.view(0).ammo, 0)
        self.assertEqual(g.view(1).ammo, 1)
        g.advance(3)
        g.step({0: game.Order("fire", 90)})
        self.assertEqual(g.stats[0].shots, 1)
        self.assertEqual(g.view(0).power, 28)
        self.assertIn("上浮", "".join(g.view(0).messages))
        g.step({0: game.Order("surface")})
        g.advance(2)
        self.assertEqual(g.view(0).ammo, 0)
        g.step({})
        self.assertEqual(g.view(0).ammo, 1)
        self.assertIn("备弹", review.report(g, 0, ["甲", "乙"]))

    def test_cooldown_or_insufficient_power_wont_consume_ammo(self):
        g = arena()
        g.step({0: game.Order("fire", 90)})
        g.step({0: game.Order("fire", 90)})
        g.advance(3)
        g.boats[0].power = 3
        g.step({0: game.Order("fire", 90)})
        self.assertEqual(g.view(0).ammo, 3)
        self.assertEqual(g.stats[0].shots, 1)

    def test_mine_intercepts_before_homing_and_does_not_erase_opponents_chart(self):
        for target in (None, (9, 10)):
            g = arena(enemy=(8, 10))
            p = (7, 10)
            g.field.active.add(p)
            for b in g.boats:
                b.mines.add(p)
            g.step({0: game.Order("fire", 90, target)})
            g.advance(6)
            self.assertFalse(g.torpedoes)
            self.assertFalse(g.field.active)
            self.assertNotIn(p, g.view(0).mines)
            self.assertIn(p, g.view(1).mines)
            self.assertEqual(g.view(1).hp, 2)
            self.assertEqual(g.view(1).power, 32)
            self.assertEqual(g.view(1).sounds[0].kind, "mine")
            event = next(e for e in g.events if e["kind"] == "mine_clear")
            self.assertEqual((event["end"], event["fired"]), (p, 1))
            self.assertIn("引爆水雷", review.report(g, 0, ["甲", "乙"]))
            self.assertIn("引爆水雷", "".join(review.lines(g)))

    def test_undiscovered_mine_uses_explosion_location_for_sound(self):
        g = arena(enemy=(13, 18))
        g.field.active.add((13, 10))
        g.step({0: game.Order("fire", 90, (10, 10))})
        self.assertNotIn((13, 10), g.view(0).mines)
        g.advance(18)
        self.assertTrue(g.view(1).sounds)
        self.assertEqual(g.view(1).sounds[0].kind, "mine")
        self.assertIn(g.view(1).sounds[0].angle, (315, 0, 45))
        self.assertIn("水雷(13,10)", review.report(g, 0, ["甲", "乙"]))

    def test_flying_through_a_spent_mine_confirms_it_is_gone_for_the_shooter(self):
        g = arena()
        p = (6, 10)
        g.boats[0].mines.add(p)
        g.step({0: game.Order("fire", 90)})
        g.advance(3)
        self.assertIn(p, g.view(0).mines)
        g.step({})
        self.assertNotIn(p, g.view(0).mines)
        self.assertEqual(g.torpedoes[0].pos, p)
        self.assertFalse(any(e["kind"] == "mine_clear" for e in g.events))

    def test_seeded_armed_duels_reproduce_across_endgames(self):
        settings = {"ammo_capacity": 4, "detonate_mines": True, "bot_guidance": True}
        for seed, mode in enumerate(("ring", "depot", "listen")):
            styles = bots.STYLES[2 * seed : 2 * seed + 2]
            with self.subTest(mode=mode):
                g = bots.run(seed, mode, styles, **settings)
                self.assertEqual(g.events, bots.run(seed, mode, styles, **settings).events)
                for e in g.events:
                    if e["kind"] != "fire":
                        continue
                    self.assertIn(e["ammo"], range(settings["ammo_capacity"]))
                    if "path" in e:
                        self.assertEqual(e["path"], guided(g.chart, e["pos"], e["target_cell"]))
                        for p, q in zip((e["pos"], *e["path"]), e["path"]):
                            self.assertTrue(g.chart.can_move(p, q))
                            self.assertEqual(max(map(abs, delta(p, q))), 1)

    def test_legacy_shots_still_cross_mines_and_are_unlimited(self):
        g = arena(ammo_capacity=0, detonate_mines=False)
        g.field.active.add((5, 10))
        for _ in range(6):
            g.step({0: game.Order("fire", 90)})
            g.advance(2)
        self.assertEqual(g.stats[0].shots, 6)
        self.assertEqual(g.field.active, {(5, 10)})
        for e in g.events:
            if e["kind"] == "fire":
                self.assertEqual(set(e), {"kind", "actor", "tick", "pos", "angle"})

    def test_invalid_flags(self):
        for kw in (
            {"ammo_capacity": -1},
            {"ammo_capacity": True},
            {"ammo_capacity": 3.0},
            {"detonate_mines": 1},
            {"bot_guidance": None},
        ):
            with self.assertRaises(ValueError):
                game.Rules(**kw)

    def test_pilots_only_target_public_contacts_and_can_manage_inventory(self):
        policy = parse_policy(
            {
                "名称": "手写",
                "规则": [
                    {"名称": "空仓", "当": {"备弹至多": 0}, "动作": "上浮"},
                    {"名称": "开火", "动作": "发射", "方向": "上浮艇"},
                ],
            }
        )
        g = arena([(7, 10)], enemy=(9, 10), bot_guidance=True)
        g.step({1: game.Order("surface")})
        v = g.view(0)
        for pilot in (bots.Pilot("tracker", 1), policy.pilot(1)):
            pilot.next_action = 0
            self.assertEqual(pilot.order(v).target, (9, 10))
            pilot.next_action = 0
            self.assertEqual(pilot.order(replace(v, ammo=0)).kind, "surface")
        self.assertEqual(
            policy.pilot(0).order(replace(v, ammo=0, rules=game.Rules())), game.Order("fire", 90)
        )
        self.assertIsNone(policy.pilot(1).order(replace(v, surfaced=())))

    def test_unarmed_policy_skips_fire_even_if_ready_on_other_counts(self):
        g = arena()
        pilot = parse_policy(
            {"名称": "盲打", "规则": [{"名称": "开火", "动作": "发射", "方向": 90}]}
        ).pilot(0)
        self.assertIsNone(pilot.order(replace(g.view(0), ammo=0)))


if __name__ == "__main__":
    unittest.main()
