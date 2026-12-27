"""Run paired duels from a saved recipe, including fully user-authored matchups."""

import argparse
import csv
import hashlib
import json
import platform
import statistics
import tempfile
import zipfile
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime
from itertools import combinations
from pathlib import Path

from . import bots, review
from .game import HZ, Rules
from .policy import load_policy
from .trials import metrics

ROOT = Path(__file__).resolve().parents[1]


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"实验设置重复字段 {key}")
        result[key] = value
    return result


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def read_plan(path):
    plan = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    keys = {"版本", "首个种子", "地图数", "边长", "策略", "场景"}
    if not isinstance(plan, dict) or set(plan) != keys:
        raise ValueError("实验应包含且仅包含 版本、首个种子、地图数、边长、策略、场景")
    for key in ("版本", "首个种子", "地图数", "边长"):
        if type(plan[key]) is not int:
            raise ValueError(f"{key} 应为整数")
    if plan["版本"] != 1 or plan["地图数"] < 1 or not 15 <= plan["边长"] <= 100:
        raise ValueError("版本应为 1，地图数须大于零，边长范围为 15–100")
    cases = plan["场景"]
    if not isinstance(cases, dict) or not cases:
        raise ValueError("场景须为非空对象")
    for title, settings in cases.items():
        if not title or not all(c.isalnum() or c in "_- " for c in title) or not title[0].isalnum():
            raise ValueError(f"场景名称无效 {title!r}")
        try:
            cases[title] = asdict(Rules(**settings))
        except (TypeError, ValueError) as error:
            raise ValueError(f"场景 {title} 设置错误，{error}") from error
    refs = plan["策略"]
    if not isinstance(refs, list) or len(refs) < 2:
        raise ValueError("请给出至少两份策略")
    styles, copies = [], {}
    for i, ref in enumerate(refs):
        if not isinstance(ref, str) or not ref:
            raise ValueError("策略必须是内置名称或 JSON 相对路径")
        if ref in (*bots.STYLES, "drift"):
            styles.append(ref)
        elif ref.endswith(".json"):
            src = path.parent / ref
            styles.append(load_policy(src))
            refs[i] = f"policy-{i + 1:02}.json"
            copies[refs[i]] = src.read_bytes()
        else:
            raise ValueError(f"无法识别策略 {ref!r}")
    names = [bots.name_of(style) for style in styles]
    if len(set(names)) != len(names):
        raise ValueError("每个参赛策略的名称应不同，便于统计")
    return plan, styles, copies


def simulate(plan, styles, out, replays):
    replay_id = 0
    for title, settings in plan["场景"].items():
        for pair in combinations(styles, 2):
            for seed in range(plan["首个种子"], plan["首个种子"] + plan["地图数"]):
                for left, right in (pair, pair[::-1]):
                    g = bots.run(seed, styles=[left, right], side=plan["边长"], **settings)
                    names = [bots.name_of(left), bots.name_of(right)]
                    record = metrics(g)
                    winner = record.pop("winner")
                    # Including event history makes rule/decision drift visible even on equal scores.
                    trace = json.dumps(g.events, sort_keys=True, ensure_ascii=False).encode()
                    replay_id += 1
                    filename = f"replay-{replay_id:03}.md"
                    report = review.report(g, seed, names)
                    replays.writestr(filename, report)
                    sample = seed == plan["首个种子"]
                    if sample:
                        (out / filename).write_text(report, encoding="utf8")
                    yield {
                        "case": title,
                        "seed": seed,
                        "left": names[0],
                        "right": names[1],
                        "won": names[winner] if winner is not None else "",
                        **record,
                        "mines0": g.stats[0].mine_hits,
                        "mines1": g.stats[1].mine_hits,
                        "pumps0": g.stats[0].pump_events,
                        "pumps1": g.stats[1].pump_events,
                        "scans0": g.stats[0].pings,
                        "scans1": g.stats[1].pings,
                        "shots0": g.stats[0].shots,
                        "shots1": g.stats[1].shots,
                        "hits0": g.stats[0].hits,
                        "hits1": g.stats[1].hits,
                        "surfaces0": g.stats[0].surfaces,
                        "surfaces1": g.stats[1].surfaces,
                        "replay": filename,
                        "trace_sha256": hashlib.sha256(trace).hexdigest(),
                    }


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[(row["case"], *sorted([row["left"], row["right"]]))].append(row)
    text = [
        "# 手写策略对战记录",
        "",
        f"共 {len(rows)} 局。每张地图各打两局，第二局交换出生点。平局包括同时沉没和超时。",
        "",
        "| 场景 | 甲 | 乙 | 甲胜 | 乙胜 | 平局 | 局长中位数 | 首图双方复盘 |",
        "|---|---|---|---:|---:|---:|---:|---|",
    ]
    for (title, a, b), group in groups.items():
        w = sum(row["won"] == a for row in group)
        l = sum(row["won"] == b for row in group)
        duration = statistics.median(row["elapsed"] for row in group)
        links = " · ".join(f"[{r['left']} 在一号位]({r['replay']})" for r in group[:2])
        text.append(
            f"| {title} | {a} | {b} | {w} | {l} | {len(group) - w - l} | {duration:g} 秒 | {links} |"
        )
    text += [
        "",
        "[逐局数据](matches.csv) · [所有复盘](replays.zip) · [完整设置](experiment.json) · [运行环境与校验值](manifest.json)",
    ]
    return "\n".join(text) + "\n"


def execute(path, out):
    plan, styles, copies = read_plan(path)
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "experiment.json", plan)
    for filename, original in copies.items():
        (out / filename).write_bytes(original)
    with zipfile.ZipFile(out / "source.zip", "x", zipfile.ZIP_DEFLATED) as archive:
        for pattern in (
            "submarine/*.py",
            "submarine/gui/*.js",
            "submarine/gui/*.css",
            "submarine/gui/*.html",
            "submarine/gui/*.mp3",
            "submarine/gui/*.png",
            "submarine/gui/*.svg",
            "tools/fleet_trials.py",
            "tools/supply_trials.py",
            "tools/reef_preview.py",
            "docs/arena.md",
            "docs/terrain-audio.md",
            "tests/*.mjs",
            "tools/gui_checks.py",
            "tools/export_replay.py",
            "tools/track_checks.py",
            "tools/speech_check.py",
            "Submarine GUI.command",
            "docs/gui.md",
            "docs/help.html",
            "docs/voice.md",
            "tests/*.py",
            "tools/__init__.py",
            "tools/encounters.py",
            "tools/compare.py",
            "tools/archive_project.py",
            "tools/terminal_checks.*",
            "strategies/ambush.json",
            "strategies/probe.json",
            "strategies/stock.json",
            "strategies/preempt.json",
            "Submarine.command",
            "docs/strategy-format.md",
            "experiments/README.md",
            "experiments/duel.json",
            "experiments/ordnance.json",
            "experiments/tournament.json",
            "experiments/prediction.json",
        ):
            for p in sorted(ROOT.glob(pattern)):
                archive.write(p, p.relative_to(ROOT))
    with zipfile.ZipFile(out / "replays.zip", "x", zipfile.ZIP_DEFLATED) as replays:
        rows = list(simulate(plan, styles, out, replays))
    with (out / "matches.csv").open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (out / "summary.md").write_text(summarize(rows), encoding="utf8")
    checksums = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir())}
    write_json(
        out / "manifest.json",
        {"python": platform.python_version(), "hz": HZ, "matches": len(rows), "sha256": checksums},
    )
    return out


def verify(folder):
    """Verify the saved files, then replay with this interpreter and current referee."""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
    for name, expected in manifest["sha256"].items():
        if (
            Path(name).name != name
            or hashlib.sha256((folder / name).read_bytes()).hexdigest() != expected
        ):
            raise ValueError(f"存档文件有变化 {name}")
    with tempfile.TemporaryDirectory() as tmp:
        fresh = execute(folder / "experiment.json", Path(tmp) / "rerun")
        if (fresh / "matches.csv").read_bytes() != (folder / "matches.csv").read_bytes():
            raise ValueError("当前代码复跑与原始记录不一致，请用存档源码复查")
    return manifest["matches"]


def main():
    parser = argparse.ArgumentParser(description="让手写策略和内置对手在相同海图上交换出生点对战")
    parser.add_argument("plan", type=Path, nargs="?", help="实验 JSON")
    parser.add_argument("--verify", type=Path, help="校验存档，用当前代码复跑并核对逐局数据")
    parser.add_argument("--out", type=Path, help="新建结果目录，已有目录不会被覆盖")
    args = parser.parse_args()
    if args.verify and (args.plan or args.out):
        parser.error("--verify 单独使用，只需指定已保存的结果目录")
    folder = args.out or Path("runs", datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    try:
        if args.verify:
            print(f"校验通过，复跑 {verify(args.verify)} 局，逐局数据和事件记录一致")
            return
        if not args.plan:
            parser.error("请指定实验 JSON 或 --verify 存档目录")
        execute(args.plan, folder)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print((folder / "summary.md").read_text(encoding="utf8"))
    print((folder / "summary.md").resolve())


if __name__ == "__main__":
    main()
