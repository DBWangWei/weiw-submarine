import argparse
import curses
import random
import sys

from . import bots, review, terminal
from .game import MODES, VARIANTS
from .policy import load_policy


def main():
    parser = argparse.ArgumentParser(description="Submarine 潜艇 · 终端实时 1 对 1")
    parser.add_argument("--seed", type=int, help="指定海图与对手随机种子")
    parser.add_argument(
        "--mode", choices=MODES, default="ring", help="缩圈、增强监听、补给争夺、无干预"
    )
    rivals = parser.add_mutually_exclusive_group()
    rivals.add_argument("--policy", help="让对手使用手写策略 JSON")
    rivals.add_argument(
        "--bot", choices=("unknown", "drift", *bots.STYLES), default="unknown", help="选择电脑对手"
    )
    parser.add_argument("--demo", action="store_true", help="快速模拟 AI 对战，查看赛后摘要")
    parser.add_argument(
        "--variant",
        choices=VARIANTS,
        default="both",
        help="classic 原版，mines 仅水雷，idle 仅辅助泵，both 两者，wake 另加久停起步声",
    )
    args = parser.parse_args()
    if args.policy:
        try:
            args.bot = load_policy(args.policy)
        except ValueError as exc:
            parser.error(str(exc))
    seed = args.seed if args.seed is not None else random.randrange(1000000)
    if args.demo:
        actual = random.Random(seed).choice(bots.STYLES[:-1]) if args.bot == "unknown" else args.bot
        g = bots.run(seed, args.mode, ["tracker", actual], **VARIANTS[args.variant])
        print(
            f"Submarine   /   {args.mode}   /   海图 {seed}   /   tracker vs {bots.name_of(actual)}"
        )
        print("\n".join(review.lines(g)))
    elif not (sys.stdin.isatty() and sys.stdout.isatty()):
        parser.error("实时操作需要交互式终端。可用 --demo 查看自动对战。")
    else:
        try:
            curses.wrapper(terminal.session, seed, args.mode, args.bot, args.variant)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
