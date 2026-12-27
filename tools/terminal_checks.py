"""Automate the curses client in a disposable 80x24 PTY. See terminal_checks.md."""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import pexpect
except ImportError:
    raise SystemExit("终端测试需要 pexpect。请运行 python3 -m pip install pexpect") from None

ROOT = Path(__file__).resolve().parents[1]
PYTHON = os.environ.get("SUBMARINE_PYTHON", sys.executable)

# Keep the referee's tick rate, cooldowns and timestamps. Only the client's wall
# clock runs faster, and each round ends after 24 simulated seconds.
SHORT_ROUND = """
import random, time
from types import SimpleNamespace
from submarine import game, terminal
from submarine.__main__ import main

terminal.LIMIT = 24 * game.HZ
terminal.Rules = lambda **kw: game.Rules(limit_ticks=terminal.LIMIT, **kw)
terminal.time = SimpleNamespace(monotonic=lambda: time.monotonic() * 8)
random.seed(17)
main()
"""


class TerminalChecks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="submarine-check-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "game"
        shutil.copytree(
            ROOT / "submarine",
            self.root / "submarine",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )

    def launch(self, *args, launcher=False):
        cwd = self.root
        program = PYTHON
        if launcher:
            program = shutil.copy2(ROOT / "Submarine.command", cwd)
            cwd = cwd.parent  # Exercise the launcher's own directory change.
        env = dict(os.environ, TERM="xterm-256color", PYTHONDONTWRITEBYTECODE="1")
        env["LC_ALL"] = "zh_CN.UTF-8" if sys.platform == "darwin" else "C.UTF-8"
        env.pop("PYTHONPATH", None)
        child = pexpect.spawn(
            str(program),
            list(args),
            cwd=str(cwd),
            env=env,
            dimensions=(24, 80),
            encoding="utf-8",
            timeout=12,
        )
        self.addCleanup(child.close, force=True)
        self.child = child
        self.expect = child.expect_exact
        self.send = child.send
        self.expect("对手风格赛后揭晓")
        self.expect("识别率 90%")
        self.expect("辅助泵")
        self.start_round()

    def start_round(self):
        self.expect("Enter 开始")
        self.send("\r")
        self.expect("艇体")

    def quit(self):
        self.send("\x1b")
        self.expect(pexpect.EOF)
        self.child.close()
        self.assertEqual(self.child.exitstatus, 0)

    @unittest.skipUnless(sys.platform == "darwin", "Submarine.command 只针对 macOS")
    def test_launcher_and_hidden_opponent(self):
        self.launch(launcher=True)
        self.send(" ")
        self.expect("扫到 2")
        self.send("m")
        self.expect("试探反制")
        self.send("4")
        self.expect("艇体")
        self.send("m")
        self.expect("上次猜想 · 静默伏击")
        self.send("\r")
        self.expect("艇体")
        self.quit()

    def test_pause_and_surface(self):
        self.launch("-m", "submarine", "--seed", "12")
        self.send(" ")
        self.expect("扫到")
        self.send("1fw")
        self.expect("发射 000°")
        self.expect("移格")
        self.send("h")
        self.expect("已暂停")
        self.send("\r")
        self.expect("艇体")
        self.send("u")
        self.expect("上浮暴露")
        self.quit()

    def test_custom_policy(self):
        path = ROOT / "strategies" / "ambush.json"
        self.launch("-m", "submarine", "--policy", str(path), "--seed", "40")
        self.send(" ")
        self.expect("扫到 2")
        self.quit()

    def test_cross_bearing_and_fire_then_turn(self):
        self.launch("-m", "submarine", "--seed", "40", "--bot", "tracker")
        self.send(" ")
        self.expect("扫到 2")
        self.expect("新标水雷")
        self.send("x")
        self.expect("180°S")
        self.expect("10)")  # The boat moved from (6, 9) to (6, 10).
        self.send("s")
        self.expect("静止")
        self.expect("就绪")
        self.send(" ")
        self.expect("R")  # A newly drawn reef marker, after the initial legend.
        self.send("2fw")
        self.expect("发射 090°")
        self.expect("000°N")
        self.quit()

    def test_review_rematch_and_new_chart(self):
        self.launch("-c", SHORT_ROUND, "--seed", "40", "--bot", "tracker")
        for feedback, next_key in [("1", "r"), ("2", "n")]:
            self.send(" ")
            self.expect("扫到 2")
            self.send("m")
            self.expect("试探反制")
            self.send("4")
            self.expect("艇体")
            self.send("f")
            self.expect("揭晓艇位前")
            self.send(feedback)
            self.expect("你的判断 · 静默伏击")
            self.expect("对手 · 择机探测")
            self.expect("完整记录已保存到 replays/")
            self.send(next_key)
            self.start_round()
        self.expect("揭晓艇位前")
        self.send("\r")
        self.expect("完整记录已保存到 replays/")
        self.quit()

        logs = sorted((self.root / "replays").glob("*.md"))
        self.assertEqual(len(logs), 3)
        self.assertFalse(logs[2].name.endswith("-40.md"))
        for path, action, feedback in [
            (logs[0], "重打同图", "回波或听音判断"),
            (logs[1], "换图继续", "射向或开火时机"),
        ]:
            self.assertTrue(path.name.endswith("-40.md"))
            text = path.read_text(encoding="utf-8")
            for token in (action, feedback, "静默伏击", "择机探测", "辅助泵", "识别水雷"):
                self.assertIn(token, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
