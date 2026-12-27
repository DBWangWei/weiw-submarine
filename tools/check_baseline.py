"""Check the frozen experiment and rerun its tests. No writes to source or saved CSVs."""

import argparse
import csv
import hashlib
import json
import random
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "experiments" / "baseline-v1"


def verify(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit(f"校验失败，文件有变化 {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="重跑全部对局再逐字节核对")
    parser.add_argument("--live", action="store_true", help="检验当前源码能否复现旧结果")
    args = parser.parse_args()
    settings = json.loads((BASE / "settings.json").read_text(encoding="utf8"))
    source = BASE / "source.zip"
    verify(source, settings["source_sha256"])
    with tempfile.TemporaryDirectory() as tmp:
        cwd = ROOT if args.live else Path(tmp)
        if not args.live:
            with zipfile.ZipFile(source) as z:
                z.extractall(cwd)

        def run(*args, **options):
            subprocess.run([sys.executable, *args], cwd=cwd, check=True, **options)

        run("-m", "unittest", "discover")
        run("-m", "doctest", "tools/encounters.py")
        for name, spec in settings["runs"].items():
            raw = ROOT / spec["file"]
            verify(raw, spec["sha256"])
            with raw.open(encoding="utf8", newline="") as f:
                rows = list(csv.DictReader(f))
            if len(rows) != spec["matches"]:
                raise SystemExit(f"{name} 记录数量有变化")
            if args.full:
                result = Path(tmp, name + ".csv")
                with result.open("wb") as out:
                    run("-m", "submarine.trials", *spec["args"], stdout=out)
                verify(result, spec["sha256"])
            else:
                sample = random.Random(45).sample([r for r in rows if r["players"] == "2"], 16)
                run("-c", CHECK_SAMPLE, input=json.dumps(sample), text=True)
            print(
                name,
                len(rows),
                "局，完整复跑一致" if args.full else "局，存档完整，抽查 16 局一致",
                flush=True,
            )


CHECK_SAMPLE = """
import sys, json
from submarine.trials import trial
for row in json.load(sys.stdin):
    task = (int(row['seed']), row['mode'], int(row['side']), [row['left'],row['right']], row['variant'])
    actual = {k: '' if v is None else str(v) for k,v in trial(task).items()}
    if actual != row:
        raise SystemExit(f'对局有变化 {task} {actual} != {row}')
"""


if __name__ == "__main__":
    main()
