import unicodedata
import unittest
from dataclasses import replace

from submarine.game import HZ, RELOAD, Echo, Game, Order, Sound
from submarine.notebook import Notebook
from submarine.sea import Chart
from submarine.tracks import Sweep


class NotebookTests(unittest.TestCase):
    def setUp(self):
        self.base = Game(Chart(21), [(3, 7), (9, 7)]).view(0)
        self.book = Notebook()
        self.now = self.base

    def record(self, tick, *sounds, scan=False, pos=(3, 7)):
        echoes = (Echo(75, 5, 7), Echo(90, 3, 5))
        sweeps = (Sweep(tick, pos, 90, echoes),) if scan else ()
        self.now = replace(self.base, tick=tick, sounds=sounds, pos=pos, sweeps=sweeps)
        self.book.observe(self.now)

    def until(self, tick):
        for i in range(self.now.tick + 1, tick + 1):
            self.record(i)

    def text(self):
        lines = self.book.lines(self.now)
        self.assertEqual(lines, self.book.lines(self.now))
        self.assertLessEqual(len(lines), 15)
        for line in lines:
            width = sum(2 if unicodedata.east_asian_width(c) in "WFA" else 1 for c in line)
            self.assertLessEqual(width, 70, line)
        return "\n".join(lines)

    def test_only_view_readings_and_no_duplicate_observations(self):
        self.record(1, Sound("ping", 45), scan=True)
        self.book.observe(self.now)
        self.record(2, Sound("move", 315), pos=(3, 8))
        text = self.text()
        self.assertEqual(text.count("我扫 090°"), 1)
        self.assertIn("075° 5至7格", text)
        self.assertIn("0.25秒", text)
        self.assertIn("(3,7)", text)
        self.assertIn("(3,8)", text)
        self.assertIn("约 045°", text)
        self.assertIn("约 315°", text)
        self.assertNotIn("(9,7)", text)
        self.assertIn("样本", text)
        self.assertIn("未知", text)

    def test_only_closed_windows_count_and_first_tick_is_excluded(self):
        self.record(1, Sound("ping", 90), scan=True)
        self.until(4 * HZ)
        self.assertNotIn("1/1", self.text())
        self.record(1 + 4 * HZ, Sound("fire", 45))
        text = self.text()
        self.assertIn("发射声 1/1", text)
        self.assertIn("声呐 0/1", text)
        self.assertIn("45秒", text)
        self.assertIn("49.25秒", text)
        self.until(1 + 8 * HZ - 1)
        self.record(1 + 8 * HZ, scan=True)
        self.until(1 + 12 * HZ)
        self.assertIn("发射声 1/1", self.text())
        self.until(1 + 4 * HZ + RELOAD)
        self.assertIn("未知", self.text())

    def test_repeated_firing_observations_offer_an_experiment(self):
        for start in (1, RELOAD + 4):
            self.until(start - 1)
            self.record(start, scan=True)
            self.record(start + 1, Sound("fire", 90))
            self.until(start + 4 * HZ)
        text = self.text()
        self.assertIn("发射声 2/2", text)
        self.assertIn("横移", text)
        self.assertIn("下次", text)
        self.assertNotIn("%", text)

    def test_wrapped_bearing_and_own_motion(self):
        self.record(1, Sound("fire", 315))
        self.record(2, Sound("ping", 0))
        self.assertIn("来向差至少 90°  0/1", self.text())
        self.until(RELOAD)
        self.record(RELOAD + 1, Sound("fire", 315))
        self.record(RELOAD + 2, Sound("move", 45))
        self.assertIn("来向差至少 90°  1/2", self.text())
        self.until(2 * RELOAD)
        self.record(2 * RELOAD + 1, Sound("fire", 90))
        self.record(2 * RELOAD + 2, Sound("move", 270), pos=(3, 6))
        self.assertIn("来向差至少 90°  1/2", self.text())
        self.assertIn("噪声", self.text())

    def test_inaudible_shot_has_no_effect_on_notebook(self):
        results = []
        for action in (Order("fire", 180), Order()):
            g = Game(Chart(21), [(3, 7), (18, 7)])
            g.step({1: action})
            book = Notebook()
            book.observe(g.view(0))
            results.append(book.lines(g.view(0)))
        self.assertEqual(*results)

    def test_ambient_clues_are_not_firing_signals(self):
        self.record(1, Sound("mine", 135), Sound("pump", 180))
        text = self.text()
        self.assertIn("触雷", text)
        self.assertIn("辅机", text)
        self.assertIn("未知", text)

    def test_log_is_bounded_and_does_not_confuse_remote_listening_with_a_ping(self):
        self.record(1, scan=True)
        for tick in range(2, 25):
            self.record(tick, Sound("listen", 270))
        text = self.text()
        self.assertIn("远听", text)
        self.assertIn("声呐 0/1", text)
        self.assertNotIn("0.25秒", text)
