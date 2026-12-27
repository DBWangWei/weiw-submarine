import unicodedata
import unittest

from submarine import game, review
from submarine.sea import Chart


def duel(b=(10, 8), rocks=()):
    return game.Game(Chart(17, frozenset(rocks)), [(4, 8), b], seed=9, rules=game.Rules(clutter=1))


class ReviewTests(unittest.TestCase):
    def summary(self, g, player=0):
        rows = review.lines(g, player)
        self.assertLessEqual(len(rows), 12)
        for row in rows:
            width = sum(2 if unicodedata.east_asian_width(c) in "WFA" else 1 for c in row)
            self.assertLessEqual(width, 74, row)
        self.assertIn("再试", rows[-1])
        return "\n".join(rows)

    def test_reef_echo_and_blocked_shot_reveal_the_reef(self):
        g = duel(rocks={(7, 8)})
        g.step({0: game.Order("ping", 90)})
        low = g.view(0).echoes[0].low
        g.step({0: game.Order("fire", 90)})
        g.advance(3 * game.SPEED)
        summary = self.summary(g)
        self.assertIn("礁石(7,8)", summary)
        self.assertIn(f"{low}至{low + 2}格", summary)
        self.assertIn("0.5秒", summary)
        self.assertIn("撞礁", summary)
        self.assertIn("(10,8)", summary)
        self.assertIn("撞礁", review.report(g, 9, ["human", "hunter"]))

    def test_first_shot_heard_and_impact_use_launch_origin(self):
        g = duel()
        g.boats[1].hp = 1
        g.step({0: game.Order("fire", 90)})
        g.step({0: game.Order("move", 0)})
        g.advance(5 * game.SPEED)
        self.assertTrue(g.done)
        summary = self.summary(g, 1)
        self.assertIn("听到", summary)
        self.assertIn("0.25秒", summary)
        self.assertIn("命中", summary)
        self.assertIn("(4,8)", summary)
        final = f"(4,{8 - 5 * game.SPEED // game.MOVE})"
        self.assertNotIn(final, summary)
        md = review.report(g, 9, ["hunter", "human"])
        self.assertIn("hunter", md)
        self.assertIn("human", md)
        self.assertIn("命中", md)
        self.assertIn("航向", md)
        self.assertIn(final, md)

    def test_miss_uses_enemy_positions_at_launch_and_expiry_not_end(self):
        g = duel((10, 8))
        g.step({0: game.Order("fire", 90)})
        g.step({1: game.Order("move", 0)})
        flight = 9 * game.SPEED
        g.advance(flight + game.MOVE)
        summary = self.summary(g)
        self.assertIn("打空", summary)
        self.assertIn("(10,8)", summary)
        self.assertIn(f"(10,{8 - flight // game.MOVE})", summary)
        self.assertNotIn(f"(10,{g.boats[1].pos[1]})", summary)
        self.assertIn("打空", review.report(g, 9, ["human", "hunter"]))

    def test_map_edge_is_not_a_reef(self):
        g = duel()
        g.step({0: game.Order("fire", 270)})
        g.advance(9 * game.SPEED)
        summary = self.summary(g)
        self.assertIn("边界", summary)
        self.assertNotIn("撞礁", summary)

    def test_mixed_contacts_and_noncombat_endings(self):
        g = duel(rocks={(6, 7), (6, 9)})
        g.step({0: game.Order("ping", 90), 1: game.Order("surface")})
        g.advance(game.LIMIT)
        self.summary(g)
        md = review.report(g, 9, ["human", "hunter"])
        for token in ["礁石(6,7)", "礁石(6,9)", "潜艇(10,8)", "上浮", "圈外受损"]:
            self.assertIn(token, md)
        g = duel((0, 0))
        g.advance(game.LIMIT)
        self.assertIn("圈外", self.summary(g, 1))
        g = game.Game(Chart(17), [(4, 8), (10, 8)], rules=game.Rules(mode="none"))
        g.advance(game.LIMIT)
        self.assertIn("超时", self.summary(g))

    def test_report_distinguishes_miss_from_pending_and_is_read_only(self):
        g = duel()
        g.tick = game.LIMIT - 1
        g.step({0: game.Order("fire", 90)})
        before = (repr(g.events), g.rng.getstate())
        md = review.report(g, 9, ["human", "hunter"])
        self.assertIn("在途", md)
        self.assertNotIn("打空", md)
        self.summary(g)
        self.assertEqual(before, (repr(g.events), g.rng.getstate()))

    def test_a_same_tick_sound_is_not_a_pre_fire_clue(self):
        g = duel()
        g.step({0: game.Order("ping", 90), 1: game.Order("fire", 180)})
        g.advance(9 * game.SPEED)
        self.assertNotIn("听到声呐", self.summary(g, 1))

    def test_visible_surface_position_can_inform_shot(self):
        g = duel()
        g.step({1: game.Order("surface")})
        g.step({0: game.Order("fire", 180)})
        g.advance(9 * game.SPEED)
        self.assertIn("上浮", self.summary(g))

    def test_newer_noise_does_not_hide_the_launch_warning(self):
        g = duel()
        g.step({1: game.Order("fire", 270)})
        g.step({1: game.Order("ping", 270)})
        g.advance(5 * game.SPEED)
        self.assertIn("听到发射声", self.summary(g))
