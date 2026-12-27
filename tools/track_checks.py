"""Stress-test public information filters against both true positions after each tick."""

from submarine import bots
from submarine.game import MODES, Rules, match
from submarine.intel import Estimate


def check():
    checked = 0
    for mode in MODES:
        for seed in range(38, 46):
            rules = Rules(mode=mode, ammo_capacity=4, detonate_mines=True, bot_guidance=True)
            game = match(21, 2, seed, rules)
            pilots = [
                bots.make_pilot(t, seed * 1000 + i) for i, t in enumerate(("tracker", "hunter"))
            ]
            tracks = [Estimate(game.chart) for _ in pilots]
            while not game.done:
                actions = {i: bots.decide(game, i, p) for i, p in enumerate(pilots)}
                game.step({i: a for i, a in actions.items() if a})
                for i, track in enumerate(tracks):
                    view = game.view(i)
                    track.observe(view)
                    if track.last is not None:
                        if game.boats[1 - i].pos not in track._reachable(view):
                            raise AssertionError((mode, seed, i, game.tick))
                        checked += 1
    return checked


if __name__ == "__main__":
    print(check(), "public track estimates include the actual opponent cell")
