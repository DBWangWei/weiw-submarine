"""在完全相同的编队与海图上交叉测试感应雷探测半径和装雷时间。"""

import argparse
import math
from collections import Counter
from itertools import product
from pathlib import Path

from submarine.arena import Arena
from tools.fleet_trials import csv_text

OUT = Path(__file__).resolve().parents[1] / "experiments" / "supply-v5.1"
SETTINGS = ((9, 0), (4, 0), (9, 4), (4, 4))


def cases():
    """Change the defensive role, keeping the runner and escort in both fleets."""
    for seed, battle, team in product((40, 12, 3, 4), (0, 9), (0, 1)):
        styles = ["runner", "runner", "escort", "escort", "defender", "defender"]
        styles[4 + team] = "minelayer"
        yield seed, battle, team, styles


def mine_events(events, miner):
    """Only deployments generate mine_lost. A single blast can hit many boats."""
    counts = Counter()
    for e in events:
        kind = e["kind"]
        if kind in ("load", "load_cancel") and e["actor"] != miner:
            continue
        if kind in ("lay", "mine_lost", "load", "load_cancel", "score"):
            counts[kind] += 1
        elif e.get("mineType") == "proximity":
            if kind == "mine_clear":
                counts["cleared"] += 1
            elif kind == "mine":
                counts["damage"] += 1
    counts["blasts"] = counts["mine_lost"] - counts["cleared"]
    return counts


def trial(seed, battle, team, styles, radius, seconds):
    game = Arena(
        seed,
        "ctf",
        styles,
        2,
        False,
        battle_seed=battle,
        mine_scan_range=radius,
        load_ticks=seconds * Arena.hz,
    )
    counts = Counter()
    marked = set()
    miner = styles.index("minelayer")
    home = game.bases[team]
    while not game.done:
        if game.boats[miner].loading:
            counts["loading"] += 1
            if (
                game.flags[team] is None
                and game.drops[team] is None
                and not any(
                    b.hp and b.team == team and math.dist(b.pos, home) <= 4 for b in game.boats
                )
            ):
                counts["uncovered"] += 1
        frame = game.step()
        counts.update(mine_events((e for e in frame["events"] if e["tick"] == game.tick), miner))
        # Removed mines immediately lose their marks. A later deployment on the
        # same tile can therefore be detected and counted again.
        visible = {m["pos"] for m in frame["deployed"] if m["pos"] in game.known[1 - team]}
        counts["detected"] += len(visible - marked)
        marked = visible
    if (
        counts["lay"] != counts["blasts"] + counts["cleared"] + len(frame["deployed"])
        or counts["detected"] > counts["lay"]
        or counts["score"] != sum(game.scores)
    ):
        raise RuntimeError(f"布雷或计分记录有误，海图 {seed}，对局 {battle}，布雷方 {team}")
    return {
        "seed": seed,
        "battle_seed": battle,
        "miner_team": "AB"[team],
        "styles": " ".join(styles),
        "scan_cells": radius,
        "load_seconds": seconds,
        "ticks": game.tick,
        "hz": game.hz,
        "mining_score": game.scores[team],
        "other_score": game.scores[1 - team],
        "result": "draw" if game.winner is None else "win" if game.winner == team else "loss",
        "loading_seconds": counts["loading"] / game.hz,
        "uncovered_seconds": counts["uncovered"] / game.hz,
        **{
            k: counts[k]
            for k in ("load", "load_cancel", "lay", "detected", "cleared", "blasts", "damage")
        },
    }


def summary(rows):
    lines = [
        "# 感应雷探测与雷库补给对照",
        "",
        (
            f"共 {len(rows)} 局六艇夺旗。每组采用相同的海图、对局编号与换边顺序。"
            "见[各局数据](matches.csv)和[统计口径](README.md)。"
        ),
        "",
        "| 探测半径 | 装雷耗时 | 局数 | 布雷 | 敌方发现 | 发现占比 | 鱼雷排除 | 感应引爆 | 扣艇体 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    defense = [
        "",
        (
            "下表从布雷一方看比分。无人掩护时间为整局累计均值，仅统计布雷艇装雷期间，"
            "己旗在家且基地 4 格内没有己方存活艇的时间。"
        ),
        "",
        "| 探测半径 | 装雷耗时 | 补满次数 | 取消次数 | 场均无人掩护 | 本方总分 | 对手总分 | 胜 | 平 | 负 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for radius, seconds in SETTINGS:
        group = [r for r in rows if (r["scan_cells"], r["load_seconds"]) == (radius, seconds)]
        n = len(group)
        total = Counter(r["result"] for r in group)
        for field in (
            "lay",
            "detected",
            "cleared",
            "blasts",
            "damage",
            "load",
            "load_cancel",
            "uncovered_seconds",
            "mining_score",
            "other_score",
        ):
            total[field] = sum(r[field] for r in group)
        rate = f"{total['detected'] / total['lay']:.1%}" if total["lay"] else "—"
        start = f"| {radius} 格 | {seconds} 秒 |"
        lines.append(
            f"{start} {n} | {total['lay']} | {total['detected']} | {rate} |"
            f" {total['cleared']} | {total['blasts']} | {total['damage']} |"
        )
        defense.append(
            f"{start} {total['load']} | {total['load_cancel']} | {total['uncovered_seconds'] / n:.1f} 秒 |"
            f" {total['mining_score']} | {total['other_score']} |"
            f" {total['win']} | {total['draw']} | {total['loss']} |"
        )
    return "\n".join(lines + defense) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT, help="结果目录")
    parser.add_argument("--check", action="store_true", help="只核对已有结果，不写文件")
    args = parser.parse_args()
    rows = [trial(*case, *settings) for case in cases() for settings in SETTINGS]
    outputs = {"matches.csv": csv_text(rows), "summary.md": summary(rows)}
    if args.check:
        for filename, text in outputs.items():
            path = args.out / filename
            if not path.is_file() or path.read_bytes() != text.encode("utf8"):
                parser.error(f"缺少文件或复现结果不同，详见 {path}")
        print(f"{len(rows)} 局复现一致")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        for filename, text in outputs.items():
            (args.out / filename).write_bytes(text.encode("utf8"))
        print(outputs["summary.md"])


if __name__ == "__main__":
    main()
