"""Reproducible headless comparisons. CSV on stdout, one record per match."""

import argparse
import csv
import sys
from itertools import permutations
from multiprocessing import Pool

from .bots import STYLES, run
from .game import HZ, MODES, VARIANTS


def metrics(g):
    final = {e["kind"] for e in g.events if e["tick"] == g.tick}
    winner = g.live[0] if len(g.live) == 1 else None
    if not g.live:
        end = "mutual"
    elif winner is None:
        end = "timeout"
    elif "storm" in final:
        end = "storm"
    else:
        end = "torpedo"
    hit_times = [e["tick"] for e in g.events if e["kind"] == "hit"]
    later = [t for t in hit_times if t >= g.rules.endgame_ticks]
    return {
        "elapsed": g.tick / HZ,
        "ending": end,
        "winner": winner,
        "survivors": len(g.live),
        "storm_hits": sum(s.storm_hits for s in g.stats),
        "early": sum(0 < (s.first_clue or 0) <= 30 * HZ for s in g.stats),
        "first_hit": min(hit_times) / HZ if hit_times else None,
        "first_late_hit": (min(later) - g.rules.endgame_ticks) / HZ if later else None,
        "hits": len(hit_times),
        "shots": sum(s.shots for s in g.stats),
        "scans": sum(s.pings for s in g.stats),
        "surfaces": sum(s.surfaces for s in g.stats),
    }


def trial(task):
    seed, mode, side, styles, variant = task
    g = run(seed, mode, styles, side, **VARIANTS[variant])
    return dict(
        seed=seed,
        variant=variant,
        mines0=g.stats[0].mine_hits,
        mines1=g.stats[1].mine_hits,
        pumps0=g.stats[0].pump_events,
        pumps1=g.stats[1].pump_events,
        mode=mode,
        side=side,
        players=len(styles),
        left=styles[0],
        right=styles[1],
        **metrics(g),
    )


def matrix(start, n):
    for seed in range(start, start + n):
        for tag in ("classic", "mines", "idle", "both"):
            for pair in permutations(["tracker", "camp"], 2):
                yield seed, "ring", 21, list(pair), tag
        for pair in permutations(STYLES[:-1], 2):
            if set(pair) != {"tracker", "camp"}:
                yield seed, "ring", 21, list(pair), "both"


def schedule(start, n, fleets, tag="both"):
    for seed in range(start, start + n):
        for mode in MODES:
            yield seed, mode, 21, ["tracker", "tracker"], tag
        for other in STYLES[1:]:
            yield seed, "ring", 21, ["tracker", other], tag
            yield seed, "ring", 21, [other, "tracker"], tag
    for seed in range(start, start + fleets):
        for mode in ("ring", "none"):
            yield seed, mode, 100, ["hunter"] * 100, tag


def stress(start, n, tag="both"):
    for seed in range(start, start + n):
        for style in STYLES[:-1]:
            for pair in permutations(["drift", style]):
                yield seed, "ring", 21, list(pair), tag


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start", type=int, default=1000)
    p.add_argument("--seeds", type=int, default=20)
    p.add_argument("--fleets", type=int, default=0)
    p.add_argument("--jobs", type=int, default=4)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--matrix", action="store_true")
    group.add_argument("--stress", action="store_true")
    p.add_argument("--variant", choices=VARIANTS, default="both")
    args = p.parse_args()
    if args.matrix:
        tasks = matrix(args.start, args.seeds)
    elif args.stress:
        tasks = stress(args.start, args.seeds, args.variant)
    else:
        tasks = schedule(args.start, args.seeds, args.fleets, args.variant)
    with Pool(args.jobs) as pool:
        writer = None
        for row in pool.imap(trial, tasks, chunksize=1):
            if writer is None:
                writer = csv.DictWriter(sys.stdout, fieldnames=list(row), lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)


if __name__ == "__main__":
    main()
