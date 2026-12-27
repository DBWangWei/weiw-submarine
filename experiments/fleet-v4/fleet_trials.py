"""Reproduce the seeded multiplayer smoke matches, without opening a GUI or saving replays."""

import argparse
import csv
import io
from collections import Counter
from itertools import groupby
from pathlib import Path

from submarine.arena import Arena
from submarine.arena_ai import STYLES

OUT = Path(__file__).resolve().parents[1] / "experiments" / "fleet-v4"
SEEDS = (40, 12, 3, 4)
EVENTS = (
    "ping",
    "fire",
    "hit",
    "sink",
    "surface",
    "load",
    "lay",
    "grab",
    "steal",
    "score",
    "stop",
    "invalid",
)


def schedule():
    # The first batch targets the flag exchange that can deadlock two solo runners.
    for seed in (40, *range(24)):
        yield "ctf", 2, seed
    for mode, count in (
        ("ctf", 4),
        ("ctf", 6),
        ("ctf", 8),
        ("ctf", 10),
        ("duel", 2),
        ("ffa", 10),
        ("tdm", 6),
    ):
        for seed in SEEDS:
            yield mode, count, seed


def trial(mode, count, seed):
    styles = (STYLES * 2)[:count]
    game = Arena(seed, mode, styles, 2, False)
    events = Counter()
    while not game.done:
        game.step()
        # Read each event exactly once, before it leaves the short history.
        for _, _, event in reversed(game.events):
            if event["tick"] != game.tick:
                break
            events[event["kind"]] += 1
    if sum(game.scores) != (events["score"] if mode == "ctf" else sum(b.kills for b in game.boats)):
        raise RuntimeError(f"计分与事件不符，{mode} {count} 艇，海图 {seed}")
    return {
        "mode": mode,
        "players": count,
        "seed": seed,
        "teams": game.teams,
        "styles": " ".join(styles),
        "tick_hz": game.hz,
        "ticks": game.tick,
        "limit": game.limit,
        "target": game.target,
        "winner": game.winner,
        "scores": " ".join(map(str, game.scores)),
        **{kind: events[kind] for kind in EVENTS},
    }


def csv_text(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def summary(rows):
    lines = [
        "# 舰队模拟对局",
        "",
        f"共 {len(rows)} 局，逐局数据见 [matches.csv](matches.csv)，复现方法见 [README.md](README.md)。",
        "",
        "夺旗模式中，得分需要将敌旗送回本方基地。其他模式统计击沉敌艇的局数。平局和到时结束可能出现在同一局。",
        "",
        "| 模式 | 艇数 | 场次 | 有得分的对局 | 平局 | 到时结束 | 成功夺旗次数 | 布雷次数 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for (mode, count), batch in groupby(rows, key=lambda row: (row["mode"], row["players"])):
        group = list(batch)
        scored = sum(any(int(n) for n in row["scores"].split()) for row in group)
        draws = sum(row["winner"] is None for row in group)
        limit = sum(row["ticks"] == row["limit"] for row in group)
        steals = sum(row["steal"] for row in group)
        mines = sum(row["lay"] for row in group)
        lines.append(
            f"| {mode} | {count} | {len(group)} | {scored} | {draws} | {limit} | {steals} | {mines} |"
        )
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT, help="结果目录")
    parser.add_argument("--check", action="store_true", help="重新模拟并比对已保存的结果，不写文件")
    args = parser.parse_args()
    rows = [trial(*case) for case in schedule()]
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
