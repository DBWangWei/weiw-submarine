import csv
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from submarine import lab


class LabTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.spec = self.root / "test.json"
        self.plan = {
            "版本": 1,
            "首个种子": 40,
            "地图数": 2,
            "边长": 21,
            "策略": ["human.json", "camp"],
            "场景": {"限时": {"limit_ticks": 24}, "对照": {"limit_ticks": 16, "density": 0}},
        }
        self.manual = self.root / "human.json"
        self.manual.write_text(
            json.dumps(
                {
                    "名称": "手写",
                    "规则": [
                        {"名称": "主动试探", "动作": "探测", "方向": "中心"},
                        {"名称": "保持", "动作": "等待"},
                    ],
                }
            ),
            encoding="utf8",
        )

    def test_archive_is_portable_paired_and_deterministic(self):
        self.spec.write_text(json.dumps(self.plan))
        out = self.root / "data"
        lab.execute(self.spec, out)
        with (out / "matches.csv").open(encoding="utf8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 8)
        self.assertEqual({r["left"] for r in rows}, {"手写", "camp"})
        self.assertEqual({r["elapsed"] for r in rows}, {"4.0", "6.0"})
        self.assertIn("主动试探", (out / "replay-001.md").read_text(encoding="utf8"))
        self.assertIn("手写", (out / "summary.md").read_text(encoding="utf8"))
        with zipfile.ZipFile(out / "source.zip") as z:
            self.assertIn("submarine/game.py", z.namelist())
            self.assertIn("tests/test_lab.py", z.namelist())
            for filename in (
                "Submarine GUI.command",
                "submarine/gui/index.html",
                "submarine/gui/audio.js",
                "submarine/gui/map.js",
                "submarine/gui/app.js",
                "submarine/gui/style.css",
                "tools/gui_checks.py",
                "tests/audio_test.mjs",
                "tests/voice_test.mjs",
                "tools/speech_check.py",
                "submarine/doubao.py",
                "submarine/gui/replay.js",
                "submarine/gui/film.css",
                "tools/export_replay.py",
                "strategies/stock.json",
                "experiments/ordnance.json",
            ):
                self.assertIn(filename, z.namelist())
        with zipfile.ZipFile(out / "replays.zip") as z:
            self.assertEqual(len(z.namelist()), 8)
            for row in rows:
                self.assertIn("主动试探", z.read(row["replay"]).decode("utf8"))
                self.assertEqual(int(row["scans"]), int(row["scans0"]) + int(row["scans1"]))
        self.manual.unlink()
        self.spec.unlink()
        lab.execute(out / "experiment.json", self.root / "rerun")
        self.assertEqual(
            (out / "matches.csv").read_bytes(), (self.root / "rerun" / "matches.csv").read_bytes()
        )
        with self.assertRaises(FileExistsError):
            lab.execute(out / "experiment.json", out)
        self.assertEqual(lab.verify(out), 8)
        (out / "policy-01.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "policy-01.json"):
            lab.verify(out)

    def test_typos_do_not_leave_partial_experiment(self):
        for key, bad in [
            ("地图数", True),
            ("版本", 3),
            ("策略", ["no", "camp"]),
            ("场景", {"A": {"sonar_tick": 20}}),
            ("拼错的键", 1),
            ("策略", ["camp", "camp"]),
        ]:
            self.spec.write_text(json.dumps({**self.plan, key: bad}))
            with self.assertRaises(ValueError):
                lab.execute(self.spec, self.root / "out")
            self.assertFalse((self.root / "out").exists())

    def test_policy_in_terminal_replay(self):
        from submarine import bots, policy, terminal

        human = policy.load_policy(self.manual)
        g = bots.run(40, "ring", ["camp", human], limit_ticks=48)
        self.assertTrue(g.stats[1].pings)
        path = terminal.save_review(g, 40, human, "0", self.root)
        text = path.read_text()
        self.assertIn("手写", text)
        self.assertIn("主动试探", text)
