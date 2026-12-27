"""Compare two policy versions against common opponents on the same maps and seats."""

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev


def compare(rows, original, revised):
    versions = original, revised
    if original == revised:
        raise ValueError("请选择两个不同的策略名")
    groups = defaultdict(dict)
    for row in rows:
        for seat, (who, other) in enumerate((("left", "right"), ("right", "left"))):
            name, rival = row[who], row[other]
            if name not in versions or rival in versions:
                continue
            group = groups[row["case"], rival]
            key = row["seed"], name, seat
            if key in group:
                raise ValueError(f"同一席位有重复记录 {key}")
            group[key] = row
    if not groups:
        raise ValueError("没有共同对手，请检查策略名，实验需要至少三种策略")
    result = []
    for (case, opponent), group in groups.items():
        seeds = sorted({key[0] for key in group})
        if len(group) != 4 * len(seeds):
            raise ValueError(f"{case} 对 {opponent} 缺少同图或交换席位的记录")

        def win_rate(seed, name, group=group):
            return sum(group[seed, name, seat]["won"] == name for seat in (0, 1)) / 2

        def totals(metric, group=group):
            return tuple(
                sum(
                    int(row[metric + str(seat)])
                    for (_, name, seat), row in group.items()
                    if name == version
                )
                for version in versions
            )

        diffs = [100 * (win_rate(s, revised) - win_rate(s, original)) for s in seeds]
        result.append(
            {
                "case": case,
                "opponent": opponent,
                "maps": len(seeds),
                "wins": tuple(int(sum(2 * win_rate(s, v) for s in seeds)) for v in versions),
                "mines": totals("mines"),
                "surfaces": totals("surfaces"),
                "effect": mean(diffs),
                "margin": 1.96 * stdev(diffs) / math.sqrt(len(diffs)) if len(diffs) > 1 else None,
            }
        )
    return result


def main():
    parser = argparse.ArgumentParser(description="按海图配对，比较两种策略打共同对手的表现")
    parser.add_argument("folder", type=Path, help="实验结果目录")
    parser.add_argument("original", help="原策略名")
    parser.add_argument("revised", help="新策略名")
    args = parser.parse_args()
    try:
        with (args.folder / "matches.csv").open(encoding="utf8", newline="") as stream:
            groups = compare(csv.DictReader(stream), args.original, args.revised)
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))
    print(f"每一对数字依次为 {args.original}、{args.revised}。独赢率变化按地图配对，单位为百分点。")
    for group in groups:
        diff, margin = group["effect"], group["margin"]
        interval = (
            "仅一张地图"
            if margin is None
            else f"约 95% 区间 [{diff - margin:+.1f}, {diff + margin:+.1f}]"
        )
        print(
            f"{group['case']} · 对 {group['opponent']} · {group['maps']} 张图，各打 {2 * group['maps']} 局"
        )
        print(
            f"独赢 {group['wins']}，触雷 {group['mines']}，上浮 {group['surfaces']}，变化 {diff:+.1f}，{interval}"
        )


if __name__ == "__main__":
    main()
