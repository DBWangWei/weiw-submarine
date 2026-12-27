import unicodedata
import unittest

from submarine import game
from submarine import terminal as ui
from submarine.sea import Chart


class Controls(unittest.TestCase):
    def test_aim_is_independent_of_heading(self):
        g = game.Game(Chart(21), [(4, 10), (11, 10)])
        panel = ui.Panel(90)
        self.assertEqual(panel.key("w", g.view(0)), game.Order("move", 0))
        panel.key("l", g.view(0))
        self.assertEqual(panel.key("f", g.view(0)), game.Order("fire", 105))
        self.assertEqual(panel.key(" ", g.view(0)), game.Order("ping", 90))
        g.step({0: panel.key(" ", g.view(0))})
        panel.key("1", g.view(0))
        self.assertEqual(panel.aim, 90)
        self.assertEqual(panel.key("s", g.view(0)), game.Order("stop"))

    def test_status_fits_and_does_not_show_hidden_enemy(self):
        g = game.Game(Chart(21), [(4, 10), (11, 10)])
        p = ui.Panel(90)
        self.assertNotIn("!", "".join(p.grid(g.view(0))))
        g.step({0: game.Order("ping", 90), 1: game.Order("ping", 270)})
        v = g.view(0)
        p.observe(v)
        self.assertIn("?", p.grid(v)[10])
        self.assertNotIn("(11,10)", "".join(p.sidebar(v)))
        self.assertIn("回波", "".join(p.sidebar(v)))
        self.assertLessEqual(len(p.sidebar(v)), 21)
        for line in p.sidebar(v):
            self.assertLessEqual(
                sum(1 + (unicodedata.east_asian_width(c) in "FW") for c in line), 35
            )
        g.step({1: game.Order("surface")})
        self.assertIn("!", p.grid(g.view(0))[10])

    def test_input_burst_keeps_fire_then_turn(self):
        inputs = ui.Commands()
        for cmd in [game.Order("fire", 90), game.Order("move", 90), game.Order("move", 0)]:
            inputs.submit(cmd)
        self.assertEqual(inputs.take(), game.Order("fire", 90))
        self.assertEqual(inputs.take(), game.Order("move", 0))
        self.assertIsNone(inputs.take())

    def test_own_shot_visible_and_expiration_reported(self):
        g = game.Game(Chart(21), [(4, 10), (20, 20)])
        g.step({0: game.Order("fire", 90)})
        g.advance(game.SPEED)
        self.assertIn("o", ui.Panel(90).grid(g.view(0))[10])
        g.advance(game.SPEED * 8)
        self.assertIn("打空", "".join(g.view(0).messages))

    def test_reflection_and_replay_choice_stay_with_local_round(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        g = game.Game(Chart(21), [(0, 0), (10, 10)])
        g.advance(game.LIMIT)
        with TemporaryDirectory() as temp:
            path = ui.save_review(g, 101, "tracker", "3", Path(temp))
            ui.record_next(path, "r")
            report = path.read_text(encoding="utf8")
            self.assertIn("上浮", report)
            self.assertIn("重打", report)
            self.assertIn("赛后核对", report)

    def test_only_known_mines_are_shown(self):
        g = game.Game(Chart(21), [(4, 10), (12, 10)])
        g.field.active = {(6, 10), (12, 14)}
        g.boats[0].mines.add((6, 10))
        p = ui.Panel(90)
        self.assertEqual("".join(p.grid(g.view(0))).count("M"), 1)
        self.assertNotIn("M", "".join(p.grid(g.view(1))))

    def test_opponent_is_concealed_and_bets_are_sealed(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        g = game.match(21, 2, 40)
        with TemporaryDirectory() as temp:
            path = ui.save_review(g, 40, "camp", "4", Path(temp), [(20, "silent"), (80, "camp")])
            text = path.read_text()
            self.assertIn("5秒", text)
            self.assertIn("静默游走", text)
            self.assertIn("静默伏击", text)

    def test_help_and_notes_follow_enabled_rules(self):
        self.assertFalse(
            any("辅助泵" in line or "水雷" in line for line in ui.help_lines("classic"))
        )
        self.assertTrue(any("辅助泵" in line for line in ui.help_lines("both")))
        g = game.match(21, 2, 40)
        p = ui.Panel(90)
        g.step({0: game.Order("ping", 90)})
        p.observe(g.view(0))
        self.assertIn("新标水雷", "".join(p.log))
