"""Reproduce the seeded multiplayer smoke matches, without opening a GUI or saving replays."""

import argparse
import csv
import io
from collections import Counter
from itertools import groupby
from pathlib import Path

from submarine.arena import Arena
from submarine.arena_ai import STYLES

OUT = Path(__file__).resolve().parents[1] / "experiments" / "fleet-v5.1"
SEEDS = (40, 12, 3, 4)
EVENTS = (
    "ping",
    "fire",
    "hit",
    "sink",
    "surface",
    "loading",
    "load_cancel",
    "load",
    "lay",
    "mine",
    "mine_clear",
    "mine_lost",
    "drop",
    "recover",
    "return",
    "yield",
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


def trial(mode, count, seed, battle_seed=0, styles=None):
    styles = styles or (STYLES * 2)[:count]
    game = Arena(seed, mode, styles, 2, False, battle_seed=battle_seed)
    starts = " ".join(f"{x},{y}" for x, y in game.starts)
    first_shot = None
    events = Counter()
    while not game.done:
        game.step()
        live = [b.pos for b in game.boats if b.hp]
        if len(set(live)) != len(live):
            raise RuntimeError(f"占格冲突 {seed} / {battle_seed} @ {game.tick}")
        # Read each event exactly once, before it leaves the short history.
        for _, _, event in reversed(game.events):
            if event["tick"] != game.tick:
                break
            events[event["kind"]] += 1
            if event["kind"] == "fire" and first_shot is None:
                first_shot = game.tick
    if sum(game.scores) != (events["score"] if mode == "ctf" else sum(b.kills for b in game.boats)):
        raise RuntimeError(f"计分与事件不符，{mode} {count} 艇，海图 {seed}")
    return {
        "mode": mode,
        "players": count,
        "seed": seed,
        "teams": game.teams,
        "battle_seed": battle_seed,
        "starts": starts,
        "first_shot_tick": first_shot,
        "styles": " ".join(styles),
        "tick_hz": game.hz,
        "ticks": game.tick,
        "limit": game.limit,
        "mine_scan_range": game.mine_scan_range,
        "load_ticks": game.load_ticks,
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


def summary(rows, variation):
    lines = [
        "# 舰队模拟对局",
        "",
        f"共 {len(rows) + len(variation)} 局，见[规则回归](matches.csv)、[固定海图实验](variation.csv)和[复现方法](README.md)。",
        "",
        "夺旗模式以交旗得分，其他模式以击沉敌艇得分。平局和到时结束可能出现在同一局。",
        "",
        "本表覆盖 53 局规则回归，对局编号固定为 0。另有 60 局固定海图的随机性测试，结果见下表。",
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
    lines += [
        "",
        "## 固定海图 40，仅改变对局编号",
        "",
        "同一行使用完全相同的阵容。各列为局数或事件总数。样本用于检测玩法变化，未校正出生侧和地形差异。",
        "",
        "| 编队 | 场次 | A 胜 | B 胜 | 平 | 首次开火时刻种数 | 落旗 | 接力 | 交旗 | 布雷 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for title, batch in groupby(variation, key=lambda row: row["case"]):
        group = list(batch)
        wins = Counter(row["winner"] for row in group)
        times = {row["first_shot_tick"] for row in group} - {None}
        totals = [sum(row[k] for row in group) for k in ("drop", "recover", "score", "lay")]
        cells = [title, len(group), wins[0], wins[1], wins[None], len(times), *totals]
        lines.append("| " + " | ".join(map(str, cells)) + " |")
    return "\n".join(lines) + "\n"


def variants():
    paired = ["runner", "runner", "escort", "escort", "minelayer", "minelayer"]
    opposed = ["runner", "runner", "escort", "intercept", "minelayer", "defender"]
    for title, mode, styles, n in [
        ("强攻对强攻", "duel", ["aggressive"] * 2, 24),
        ("同编队夺旗", "ctf", paired, 12),
        ("不同编队夺旗", "ctf", opposed, 12),
        ("双方互换编队", "ctf", [opposed[i ^ 1] for i in range(len(opposed))], 12),
    ]:
        for battle in range(n):
            yield {"case": title, **trial(mode, len(styles), 40, battle, styles)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT, help="结果目录")
    parser.add_argument("--check", action="store_true", help="重新模拟并比对已保存的结果，不写文件")
    args = parser.parse_args()
    rows = [trial(*case) for case in schedule()]
    variation = list(variants())
    outputs = {
        "matches.csv": csv_text(rows),
        "variation.csv": csv_text(variation),
        "summary.md": summary(rows, variation),
    }
    if args.check:
        for filename, text in outputs.items():
            path = args.out / filename
            if not path.is_file() or path.read_bytes() != text.encode("utf8"):
                parser.error(f"缺少文件或复现结果不同，详见 {path}")
        print(f"{len(rows) + len(variation)} 局复现一致")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        for filename, text in outputs.items():
            (args.out / filename).write_bytes(text.encode("utf8"))
        print(outputs["summary.md"])


if __name__ == "__main__":
    main()
