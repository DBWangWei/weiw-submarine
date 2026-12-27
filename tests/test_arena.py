import json
import unittest
from itertools import combinations, product
from unittest.mock import patch

from submarine import arena, arena_ai
from submarine.sea import Chart, make_chart


def match(mode="ctf", count=2, teams=2, human=True):
    return arena.Arena(40, mode, ["runner"] * count, teams, human)


def wait(game, ticks):
    for _ in range(ticks):
        game.step()


class ArenaTests(unittest.TestCase):
    def setUp(self):
        bots = patch.object(arena_ai, "decide", return_value=None)
        self.pilot = bots.start()
        self.addCleanup(bots.stop)

    def test_configurations_and_safe_starts(self):
        for mode, count, teams in [
            ("ffa", 1, 2),
            ("ffa", 11, 2),
            ("duel", 3, 2),
            ("tdm", 8, 6),
            ("tdm", 2, 3),
            ("ctf", 6, 3),
        ]:
            with self.assertRaises(ValueError):
                match(mode, count, teams)
        for mode, count, teams in [("duel", 2, 2), ("ffa", 10, 2), ("tdm", 10, 5), ("ctf", 10, 2)]:
            game = match(mode, count, teams, False)
            self.assertEqual(game.chart, make_chart(21, 40))
            self.assertEqual(len(set(game.starts)), count)
            for p in game.starts + game.bases + game.depots:
                self.assertTrue(game.chart.water(p))
                self.assertNotIn(p, game.mines)
            for i, b in enumerate(game.boats):
                self.assertEqual(b.team, i % game.teams)
                self.assertEqual(b.hp, 2)
            self.assertTrue(all(b["pos"] for b in game.state()["boats"]))
            json.dumps(game.state())

    def test_only_permanent_team_elimination_switches_the_human_to_spectator(self):
        game = match("tdm", 6, 3)
        game._damage(0)
        game._damage(0)
        self.assertFalse(game.state()["spectating"])
        game._damage(3)
        game._damage(3)
        self.assertTrue(game.state()["spectating"])
        self.assertEqual(game.state()["boats"][1]["pos"], game.boats[1].pos)
        ctf = match()
        ctf._damage(0)
        ctf._damage(0)
        self.assertFalse(ctf.state()["spectating"])
        self.assertIsNone(ctf.state()["boats"][1]["pos"])

    def test_invalid_commands_do_not_advance_the_clock(self):
        game = match()
        for action in [
            {"kind": "ping", "angle": 15},
            {"kind": "move", "to": [True, 1]},
            {"kind": "fire", "to": [21, 4]},
            {"kind": "grab", "bad": 1},
            {},
        ]:
            with self.assertRaises(ValueError):
                game.step(action)
        self.assertEqual(game.tick, 0)
        with self.assertRaises(ValueError):
            match(human=False).step({"kind": "stop"})

    def test_fog_shared_contacts_expire_and_hidden_actions_stay_hidden(self):
        game = match("tdm", 4)
        game.boats[0].pos, game.boats[1].pos = (6, 10), (14, 10)
        game.boats[2].pos, game.boats[3].pos = (0, 10), (20, 10)
        game.mines = {(9, 10): None}
        game._act(1, {"kind": "ping", "angle": 90})
        game._act(1, {"kind": "fire", "angle": 90})
        state = game.state()
        self.assertIsNone(state["boats"][1]["pos"])
        self.assertIsNone(state["boats"][1]["heading"])
        for key in ("shots", "events", "pings", "mines"):
            self.assertEqual(state[key], [])
        state = game.step({"kind": "ping", "angle": 90})
        self.assertEqual(state["pings"][0]["echoes"], ((14, 10),))
        self.assertEqual(state["mines"], [(9, 10)])
        self.assertEqual(game.view(2)["boats"][1]["pos"], (14, 10))
        self.assertNotIn((9, 10), game.path(0, (13, 10)))
        self.assertFalse(any(e["actor"] == 1 for e in state["events"]))
        wait(game, 3 * game.hz)
        self.assertIsNone(game.state()["boats"][1]["pos"])
        self.assertFalse(game.state()["pings"])

    def test_shot_metadata_is_visible_to_its_team_and_spectators_only(self):
        game = match("tdm", 4)
        game.boats[0].pos, game.boats[1].pos = (6, 10), (11, 10)
        game.mines.clear()
        game.step({"kind": "fire", "to": [12, 10]})
        original = game.state()["shots"][0]
        self.assertEqual(original["origin"], (6, 10))
        self.assertEqual(original["target"], (12, 10))
        self.assertEqual((original["fired"], original["launchAngle"]), (1, 90))
        self.assertEqual(game.view(2)["shots"], game.view(None)["shots"])
        wait(game, arena.SPEED)
        later = game.view(2)["shots"][0]
        self.assertEqual(original["path"], later["path"])
        self.assertEqual(later["pos"], (7, 10))
        self.assertEqual(
            set(game.view(1)["shots"][0]), {"actor", "angle", "pos", "next", "progress"}
        )

    def test_only_proximity_mines_need_a_close_scan(self):
        game = match(count=4)
        game.chart = Chart(21)
        game.boats[0].pos, game.boats[1].pos = (3, 10), (12, 10)
        game.mines = {
            (7, 10): 1,  # Exactly four cells away.
            (8, 10): 1,
            (6, 13): 1,  # Inside the cone, more than four cells by Euclidean distance.
            (3, 8): 3,  # Close enough but outside the cone.
            (11, 8): None,
            (13, 10): None,
        }
        state = game.step({"kind": "ping", "angle": 90})
        self.assertEqual(state["mineScanRange"], 4)
        self.assertEqual(state["mines"], [(7, 10), (11, 8)])
        self.assertEqual(state["deployed"], [{"actor": 1, "pos": (7, 10)}])
        self.assertEqual(state["pings"][0]["echoes"], ((12, 10),))
        self.assertEqual(game.view(2)["mines"], state["mines"])
        self.assertEqual(game.view(None)["mines"], sorted(game.mines))

    def test_mine_behind_reef_or_beyond_range_does_not_influence_route_until_scanned(self):
        game = match()
        game.boats[0].pos = (4, 10)
        game.mines = {(9, 10): 1}
        game._ping(0, 90)
        self.assertFalse(game.state()["mines"])
        self.assertEqual(game.path(0, (9, 10))[-1], (9, 10))
        game.boats[0].pos = (5, 10)
        game.chart = Chart(21, frozenset({(7, 10)}))
        game._ping(0, 90)
        self.assertFalse(game.state()["mines"])
        game.chart = Chart(21)
        game._ping(0, 90)
        self.assertEqual(game.state()["mines"], [(9, 10)])
        self.assertFalse(game.path(0, (8, 9)))

    def test_collision_and_surface(self):
        game = match("duel")
        a, b = game.boats
        a.pos, b.pos = (9, 10), (11, 10)
        self.pilot.return_value = {"kind": "move", "to": [10, 10]}
        game.step({"kind": "move", "to": [10, 10]})
        self.pilot.return_value = None
        wait(game, game.move_ticks - 1)
        self.assertEqual(sum(boat.pos == (10, 10) for boat in (a, b)), 1)
        self.assertEqual(a.energy + b.energy, 2 * arena.ENERGY - 1)
        self.assertEqual(sorted([a.yielding, b.yielding]), [0, 1])
        wait(game, 2 * game.move_ticks)
        self.assertFalse(a.route or b.route)
        a.ammo, a.energy = 0, 0
        game.step()
        self.assertEqual(a.refill, arena.REFILL)
        wait(game, arena.REFILL)
        self.assertEqual((a.energy, a.ammo), (arena.ENERGY, arena.AMMO))

    def test_all_four_boat_claim_graphs_are_collision_free_with_no_unresolved_cycles(self):
        game = match(count=4)
        cells = [(9, 9), (10, 9), (10, 10), (9, 10), (11, 10)]
        for b, p in zip(game.boats, cells):
            b.pos = p
        starts = set(range(4))
        for proposals in product(range(5), repeat=4):
            # Asking for the current cell in this abstract graph means no move.
            requests = {i: cells[target] for i, target in enumerate(proposals) if target != i}
            moved = game._traffic(requests)
            self.assertLessEqual(moved, requests.keys())
            positions = {requests[i] if i in moved else cells[i] for i in starts}
            self.assertEqual(len(positions), 4, proposals)
            losers = requests.keys() - moved
            for n in range(1, len(losers) + 1):
                for group in combinations(losers, n):
                    extra = moved.union(group)
                    positions = {requests[i] if i in extra else cells[i] for i in starts}
                    self.assertLess(len(positions), 4, (proposals, moved, extra))

    def test_simultaneous_intents_are_published_only_after_all_pilots_decide(self):
        game = match(mode="tdm", count=4, human=False)
        previous = []

        def choose(referee, i):
            if i == 2:
                previous.append(referee.view(2)["boats"][0]["intent"])
            referee.boats[i].intent = {"kind": "pursue"}

        self.pilot.side_effect = choose
        state = game.step()
        self.assertEqual(previous, [{"kind": "hold"}])
        self.assertEqual(state["boats"][0]["intent"], {"kind": "pursue"})

    def test_both_teams_can_win_a_tie_reproducibly_and_no_cost_for_yielding(self):
        winners = []
        for seed in range(12):
            pair = []
            for _ in range(2):
                game = arena.Arena(40, "ctf", ["runner"] * 2, 2, True, battle_seed=seed)
                a, b = game.boats
                a.pos, b.pos = (9, 10), (11, 10)
                a.route, b.route = [(10, 10)], [(10, 10)]
                wait(game, game.move_ticks)
                self.assertNotEqual(a.pos, b.pos)
                winner = 0 if a.pos == (10, 10) else 1
                self.assertEqual(game.boats[winner].pos, (10, 10))
                self.assertEqual(game.boats[winner].energy, arena.ENERGY - 1)
                self.assertEqual(game.boats[1 - winner].energy, arena.ENERGY)
                self.assertEqual(game.boats[1 - winner].yielding, 1)
                self.assertEqual(game.view(winner)["boats"][1 - winner]["yielding"], 0)
                self.assertEqual(game.view(None)["boats"][1 - winner]["yielding"], 1)
                pair.append(winner)
            self.assertEqual(*pair)
            winners.append(pair[0])
        self.assertEqual(set(winners), {0, 1})

    def test_enemy_swap_succeeds_even_with_asynchronous_arrival(self):
        for mode in ("duel", "ctf"):
            for delay in (0, 1, 3):
                game = match(mode)
                a, b = game.boats
                a.pos, b.pos = (9, 10), (10, 10)
                a.route, b.route = [b.pos], [a.pos]
                a.progress = delay
                wait(game, game.move_ticks)
                self.assertEqual((a.pos, b.pos), ((10, 10), (9, 10)))
                self.assertEqual((a.energy, b.energy), (47, 47))
                self.assertFalse(a.yielding or b.yielding or a.route or b.route)

    def test_allied_and_enemy_cycle_with_a_contender_cannot_duplicate_any_cell(self):
        game = match(count=4)
        cells = [(9, 10), (10, 10), (10, 11), (9, 11)]
        for boat, pos, dest in zip(game.boats, cells, [cells[1], cells[2], cells[0], cells[0]]):
            boat.pos, boat.route = pos, [dest]
        wait(game, game.move_ticks)
        self.assertEqual([b.pos for b in game.boats], [cells[1], cells[2], cells[0], cells[3]])
        self.assertEqual([b.energy for b in game.boats], [47, 47, 47, 48])
        self.assertEqual(game.boats[3].yielding, 1)

    def test_follow_through_retries_chain_blocked_by_stationary_boat(self):
        game = match(count=4)
        game.mines.clear()
        for i, b in enumerate(game.boats):
            b.pos = (8 + i, 10)
            b.route = [] if i == 3 else [(9 + i, 10)]
        wait(game, game.move_ticks)
        self.assertEqual([b.yielding for b in game.boats], [1, 1, 1, 0])
        game.boats[3].route = [(12, 10)]
        wait(game, game.move_ticks)
        self.assertEqual([b.pos for b in game.boats], [(9, 10), (10, 10), (11, 10), (12, 10)])
        self.assertEqual([b.energy for b in game.boats], [47] * 4)
        self.assertFalse(any(b.route or b.yielding for b in game.boats))

    def test_temporary_obstruction_replans_intermediate_cell_and_stops_at_occupied_goal(self):
        game = match()
        a, b = game.boats
        a.pos, b.pos = (8, 10), (9, 10)
        a.route = [(9, 10), (10, 10)]
        wait(game, game.move_ticks * 4)
        self.assertEqual((a.pos, b.pos), ((10, 10), (9, 10)))
        self.assertEqual(a.energy, 46)
        self.assertIn("yield", [e["kind"] for e in game.state()["events"]])
        game.step({"kind": "move", "to": list(b.pos)})
        wait(game, game.move_ticks * 4)
        self.assertEqual(a.energy, 46)
        self.assertFalse(a.route or a.yielding or a.progress)
        self.assertEqual([e["kind"] for e in game.state()["events"]][-1], "stop")

    def test_mine_contact_waits_for_the_final_occupancy_of_an_enemy_swap(self):
        game = match()
        a, b = game.boats
        a.pos, b.pos = (10, 10), (11, 10)
        a.route, b.route = [b.pos], [a.pos]
        a.active = 1
        game.mines = {(9, 10): 0}
        game.known[0].add((9, 10))
        wait(game, game.move_ticks)
        self.assertEqual((a.pos, b.pos), ((11, 10), (10, 10)))
        self.assertEqual((a.hp, b.hp), (2, 1))
        self.assertEqual((a.energy, b.energy), (47, 39))
        self.assertFalse(a.active or game.mines)

    def test_guided_shot_clears_mine_before_seeker_and_skips_teammate(self):
        game = match("tdm", 3)
        a, b, friend = game.boats
        a.pos, b.pos, friend.pos = (6, 10), (10, 10), (7, 10)
        game.mines = {(9, 10): None}
        game.step({"kind": "fire", "to": [10, 10]})
        wait(game, arena.SPEED * 3)
        self.assertFalse(game.mines or game.shots)
        self.assertEqual((b.hp, friend.hp), (2, 2))
        wait(game, arena.RELOAD)
        b.hp = 1
        game.step({"kind": "fire", "angle": 90})
        wait(game, arena.SPEED * 3)
        self.assertEqual((game.winner, game.scores, a.kills), (0, [1, 0], 1))
        self.assertTrue(game.done)
        self.assertEqual(game.step(), game.state())
        self.assertFalse(b.respawn)

    def test_simultaneous_last_hits_draw(self):
        game = match("ffa")
        a, b = game.boats
        a.hp = b.hp = 1
        a.pos, b.pos = (9, 10), (11, 10)
        self.pilot.return_value = {"kind": "fire", "angle": 270}
        game.step({"kind": "fire", "angle": 90})
        self.pilot.return_value = None
        wait(game, arena.SPEED)
        self.assertTrue(game.done)
        self.assertIsNone(game.winner)
        self.assertEqual(game.scores, [1, 1])

    def test_zone_timeout_and_last_team_priority(self):
        game = match("tdm", 4)
        game.tick = 90 * arena.HZ - 1
        for b, pos in zip(game.boats, [(10, 10), (0, 10), (11, 10), (20, 10)]):
            b.pos = pos
        game.scores[1] = 9
        wait(game, 20 * arena.HZ)
        self.assertEqual(game.winner, 0)
        self.assertTrue(game.done)
        self.assertFalse(game.boats[1].respawn)
        game = match("ffa")
        game.tick = game.limit - 1
        game.boats[1].hp = 1
        game.step()
        self.assertEqual(game.winner, 0)

    def test_grab_interrupt_then_reveal_score_and_home_condition(self):
        game = match()
        a, b = game.boats
        a.pos, b.pos = game.bases[1], (10, 10)
        a.hp, a.energy, a.ammo = 1, 1, 0
        game.step({"kind": "grab"})
        wait(game, arena.GRAB - 1)
        self.assertEqual(a.grab, 1)
        self.assertIsNone(a.carry)
        game.step({"kind": "stop"})
        self.assertIsNone(a.carry)
        game.step({"kind": "grab"})
        wait(game, 3 * arena.HZ)
        self.assertEqual(game.flags, [None, 0])
        self.assertEqual((a.hp, a.energy, a.ammo), (2, arena.ENERGY, arena.AMMO))
        self.assertIsNone(game.view(1)["boats"][0]["pos"])
        b.pos = (12, 10)
        self.assertEqual(game.view(1)["boats"][0]["pos"], a.pos)
        a.pos = game.bases[0]
        b.carry, game.flags[0] = 0, 1
        game.step()
        self.assertEqual(game.scores, [0, 0])
        game.scores[0] = game.target - 1
        game._damage(1, 0)
        game._damage(1, 0)
        wait(game, arena.DROP - 1)
        self.assertEqual(game.scores, [game.target - 1, 0])
        self.assertEqual(game.state()["drops"][0], {"pos": b.pos, "ticks": 1})
        game.step()
        self.assertEqual(game.state()["drops"], [None, None])
        self.assertEqual(game.flags, [None, None])
        self.assertEqual(game.scores, [game.target, 0])
        self.assertTrue(game.done)
        self.assertEqual(game.winner, 0)

    def test_mine_capacity_stock_and_reuse_after_torpedo_or_contact(self):
        game = match()
        a, b = game.boats
        game.mines.clear()
        a.pos = (5, 10)
        game.step({"kind": "move", "to": list(game.depots[0])})
        wait(game, game.move_ticks - 1)
        wait(game, game.load_ticks)
        self.assertEqual(a.stock, 3)
        game.step({"kind": "lay"})
        self.assertEqual(a.active, 0)
        for x in (7, 8, 9):
            a.pos = (x, 10)
            game.step({"kind": "lay"})
            wait(game, arena.LAY)
        self.assertEqual((a.stock, a.active), (0, 3))
        a.pos = game.depots[0]
        game.step({"kind": "load"})
        wait(game, game.load_ticks)
        a.pos = (10, 10)
        game.step({"kind": "lay"})
        self.assertEqual((a.stock, a.active), (3, 3))
        game.step({"kind": "fire", "angle": 270})
        wait(game, arena.SPEED)
        self.assertEqual(a.active, 2)
        self.assertIn("mine_lost", [event["kind"] for event in game.state()["events"]])
        game.step({"kind": "lay"})
        wait(game, arena.LAY)
        self.assertEqual((a.stock, a.active), (2, 3))
        a.pos = (2, 10)
        b.pos = (12, 10)
        b.hp = 1
        b.carry, game.flags[0] = 0, 1
        self.pilot.return_value = {"kind": "move", "to": [11, 10]}
        wait(game, game.move_ticks)
        self.pilot.return_value = None
        self.assertEqual((b.hp, b.respawn, a.active), (0, arena.RESPAWN, 2))
        self.assertEqual(game.flags, [None, None])
        self.assertEqual(game.drops[0], {"pos": (11, 10), "ticks": arena.DROP})
        self.assertEqual(game.scores, [0, 0])
        self.assertEqual(a.kills, 1)
        wait(game, arena.RESPAWN)
        self.assertEqual(game.boats[1].hp, 2)
        self.assertNotIn(game.boats[1].pos, game.mines)

    def test_loading_requires_a_full_uninterrupted_stay_and_is_private(self):
        game = match()
        game.mines.clear()
        a, b = game.boats
        a.pos, a.stock, b.pos = (5, 10), 1, (8, 10)
        game.step({"kind": "move", "to": game.depots[0]})
        wait(game, game.move_ticks - 1)
        self.assertEqual(game.state()["loadTicks"], 4 * game.hz)
        self.assertEqual((a.loading, a.stock), (game.load_ticks, 1))
        enemy = game.view(1)
        self.assertEqual(enemy["boats"][0]["pos"], game.depots[0])
        self.assertIsNone(enemy["boats"][0]["loading"])
        self.assertFalse(enemy["events"])
        wait(game, game.load_ticks - 1)
        self.assertEqual((a.loading, a.stock), (1, 1))
        game.step({"kind": "stop"})
        self.assertEqual((a.loading, a.stock), (0, 1))
        game.step({"kind": "load"})
        self.assertEqual(a.loading, game.load_ticks)
        wait(game, game.load_ticks - 1)
        self.assertEqual((a.loading, a.stock), (1, 1))
        game.step()
        self.assertEqual((a.loading, a.stock), (0, 3))
        self.assertEqual(
            [e["kind"] for e in game.state()["events"]],
            ["loading", "load_cancel", "loading", "load"],
        )
        self.assertFalse(game.view(1)["events"])

    def test_drive_through_enemy_depots_and_full_holds_do_not_start_loading(self):
        for depot, stock, goal in [(0, 0, (7, 10)), (1, 0, (14, 10)), (0, 3, (6, 10))]:
            with self.subTest(depot=depot, stock=stock, goal=goal):
                game = match()
                game.mines.clear()
                a = game.boats[0]
                a.pos, a.stock = (game.depots[depot][0] - 1, 10), stock
                game.step({"kind": "move", "to": goal})
                wait(game, 2 * game.move_ticks - 1)
                self.assertEqual((a.pos, a.stock, a.loading), (goal, stock, 0))
                self.assertFalse(game.state()["events"])

    def test_picking_up_a_dropped_flag_at_the_depot_does_not_trigger_loading(self):
        game = match(count=4)
        game.mines.clear()
        a, _, carrier, _ = game.boats
        carrier.pos, carrier.carry, carrier.hp = game.depots[0], 1, 1
        game.flags[1] = 2
        game._damage(2)
        a.pos = (7, 10)
        game.step({"kind": "move", "to": game.depots[0]})
        wait(game, game.move_ticks - 1)
        self.assertEqual((a.carry, a.loading, a.stock), (1, 0, 0))
        self.assertEqual(game.flags, [None, 0])

    def test_mine_placement_is_stationary_interruptible_and_hidden(self):
        game = match()
        game.mines.clear()
        a, b = game.boats
        a.pos, b.pos, a.stock = (7, 10), (19, 10), 3
        game.step({"kind": "move", "to": [9, 10]})
        frame = game.step({"kind": "lay"})
        self.assertEqual(frame["layTicks"], arena.HZ / 2)
        self.assertEqual(frame["boats"][0]["lay"], 2)
        self.assertFalse(a.progress or a.route or a.active or game.mines)
        self.assertIsNone(game.view(1)["boats"][0]["lay"])
        self.assertEqual(game.view(1)["events"], [])
        game.step()
        self.assertEqual((a.lay, a.stock), (1, 3))
        game.step({"kind": "stop"})
        self.assertFalse(a.lay or a.active or game.mines)
        game.step({"kind": "lay"})
        game.step({"kind": "lay"})
        self.assertFalse(game.mines)
        game.step()
        self.assertEqual((a.lay, a.stock, a.active, a.pos), (0, 2, 1, (7, 10)))
        self.assertEqual(game.mines, {(7, 10): 0})
        self.assertEqual(game.view(1)["deployed"], [])

    def test_immediate_proximity_hits_all_enemies_once_including_diagonals(self):
        game = match(count=8)
        game.mines.clear()
        positions = [(10, 10), (11, 11), (9, 10), (9, 9), (10, 9), (10, 11), (11, 10), (12, 10)]
        for b, p in zip(game.boats, positions):
            b.pos = p
        game.boats[0].stock = 1
        game.step({"kind": "lay"})
        wait(game, arena.LAY)
        self.assertFalse(game.mines or game.boats[0].active)
        self.assertEqual([b.hp for b in game.boats], [2, 1, 2, 1, 2, 1, 2, 2])
        self.assertEqual([b.energy for b in game.boats], [48, 40, 48, 40, 48, 40, 48, 48])
        events = game.state()["events"]
        self.assertEqual(sum(e["kind"] == "mine_lost" for e in events), 1)
        self.assertEqual([e["actor"] for e in events if e["kind"] == "mine"], [1, 3, 5])
        self.assertEqual({e["mineType"] for e in events if e["kind"] == "mine"}, {"proximity"})
        wait(game, arena.HZ)
        self.assertEqual([b.hp for b in game.boats], [2, 1, 2, 1, 2, 1, 2, 2])

    def test_simultaneous_arrivals_use_one_post_move_occupancy_snapshot(self):
        game = match(count=4)
        game.mines = {(10, 10): 0}
        game.boats[0].active = 1
        for i, pos, target in [(1, (8, 10), (9, 10)), (3, (12, 11), (11, 11))]:
            b = game.boats[i]
            b.pos, b.route, b.progress = pos, [target], game.move_ticks - 1
        game.step()
        self.assertEqual([b.hp for b in game.boats], [2, 1, 2, 1])
        self.assertEqual([b.energy for b in game.boats], [48, 39, 48, 39])
        self.assertEqual(game.boats[0].active, 0)

    def test_overlapping_mines_do_not_damage_a_sunk_boat_or_skip_a_trigger(self):
        game = match(teams=2, count=4)
        a, b, c, _ = game.boats
        game.mines = {(10, 10): 0, (9, 10): 2}
        a.active = c.active = b.hp = 1
        b.pos = (10, 10)
        game.step()
        self.assertEqual((b.hp, b.respawn), (0, arena.RESPAWN))
        self.assertFalse(game.mines or a.active or c.active)
        self.assertEqual(a.kills + c.kills, 1)
        self.assertEqual(sum(e["kind"] == "sink" for e in game.view(None)["events"]), 1)

    def test_friendly_crossing_and_known_hostile_mines_and_neutral_rules(self):
        game = match(count=4)
        a, b, c, _ = game.boats
        game.mines = {(9, 10): 0, (12, 10): None}
        a.active = 1
        b.pos, c.pos = (11, 10), (8, 10)
        game.known[0].add((9, 10))
        self.assertEqual(game.path(2, (9, 10)), [(9, 10)])
        self.assertEqual(game.path(1, (10, 10)), [(10, 10)])
        game.step()
        self.assertEqual(b.hp, 2)
        game._ping(1, 270)
        self.assertFalse(game.path(1, (10, 10)))
        self.assertFalse(game.path(1, (10, 9)))
        b.route = [(12, 10)]
        c.route = [(9, 10)]
        wait(game, game.move_ticks)
        self.assertEqual((b.hp, b.energy), (2, arena.ENERGY - 2 - 1 - 8))
        self.assertEqual((c.hp, c.energy, c.pos), (2, arena.ENERGY - 1, (9, 10)))
        self.assertEqual(game.mines, {(9, 10): 0})
        hits = [e for e in game.view(None)["events"] if e["kind"] == "mine"]
        self.assertEqual([e["mineType"] for e in hits], ["contact"])

    def test_drop_continues_without_new_grab_healing_or_revealing_hidden_carrier(self):
        game = match(count=4)
        game.mines.clear()
        a, b, c, d = game.boats
        a.pos, b.pos, c.pos, d.pos = (4, 10), (19, 10), (5, 10), (19, 12)
        a.carry, game.flags[1], a.hp = 1, 0, 1
        game._damage(0)
        self.assertEqual(game.view(1)["drops"][1], {"pos": (4, 10), "ticks": 40})
        self.assertIsNone(game.view(1)["boats"][2]["pos"])
        self.assertEqual(game.state()["dropTicks"], 10 * arena.HZ)
        c.hp, c.energy, c.ammo, c.route = 1, 12, 1, [a.pos]
        wait(game, game.move_ticks)
        self.assertEqual((c.hp, c.energy, c.ammo, c.grab, c.carry), (1, 11, 1, 0, 1))
        self.assertEqual((game.flags, game.drops), ([None, 2], [None, None]))
        self.assertIsNone(game.view(1)["boats"][2]["pos"])
        self.assertTrue(any(e["kind"] == "recover" for e in game.view(1)["events"]))
        c.pos = game.bases[0]
        game.step()
        self.assertEqual(game.scores, [1, 0])

    def test_both_flags_dropped_can_be_returned_and_continued_independently(self):
        game = match(count=6)
        game.mines.clear()
        a, b, c, d, e, f = game.boats
        a.carry, b.carry = 1, 0
        a.pos, b.pos = (8, 10), (13, 10)
        a.hp = b.hp = 1
        game.flags = [1, 0]
        game._damage(1)
        game._damage(0)
        self.assertTrue(all(game.drops))
        c.pos, c.route = (7, 10), [a.pos]
        e.pos, e.route = (12, 10), [b.pos]
        d.pos, f.pos = (18, 10), (19, 12)
        wait(game, game.move_ticks)
        self.assertEqual((game.drops, game.flags), ([None, None], [None, 2]))
        self.assertIsNone(e.carry)
        self.assertEqual(c.carry, 1)
        self.assertEqual(game.scores, [0, 0])

    def test_cannot_grab_flag_at_empty_base_during_timeout(self):
        game = match(count=4)
        a, carrier = game.boats[0], game.boats[2]
        carrier.pos, carrier.hp, carrier.carry, game.flags[1] = (10, 10), 1, 1, 2
        a.pos = game.bases[1]
        game._damage(2)
        game.step({"kind": "grab"})
        self.assertEqual(a.grab, 0)
        wait(game, arena.DROP - 2)
        self.assertIsNotNone(game.drops[1])
        game.step()
        self.assertEqual(game.drops, [None, None])
        game.step({"kind": "grab"})
        self.assertEqual(a.grab, arena.GRAB)

    def test_carrier_can_return_own_flag_at_home_and_score_on_the_final_tick(self):
        game = match()
        game.mines.clear()
        a, b = game.boats
        a.carry, b.carry = 1, 0
        game.flags = [1, 0]
        b.pos, b.hp = game.bases[0], 1
        a.pos = (2, 10)
        game._damage(1)
        original = game.state()
        wait(game, arena.DROP - game.move_ticks)
        a.route = [b.pos]
        wait(game, game.move_ticks)
        self.assertEqual(original["drops"][0]["ticks"], arena.DROP)
        kinds = [e["kind"] for e in game.state()["events"] if e["tick"] == game.tick]
        self.assertEqual(kinds, ["return", "score"])
        self.assertEqual(game.scores, [1, 0])
        self.assertEqual(game.flags, [None, None])
        self.assertEqual(game.drops, [None, None])

    def test_intents_are_only_shared_by_living_allies_and_current_tick_events_are_complete(self):
        game = match(count=4)
        self.assertEqual(game.state()["boats"][2]["intent"], {"kind": "hold"})
        self.assertIsNone(game.state()["boats"][0].get("intent"))
        game.boats[1].pos = (3, 10)
        game.boats[1].intent = {"kind": "attack", "to": [4, 9]}
        self.assertIsNone(game.state()["boats"][1].get("intent"))
        observer = game.view(None)
        self.assertEqual(observer["boats"][1]["intent"], game.boats[1].intent)
        game.boats[1].intent["to"][0] = 7
        self.assertEqual(observer["boats"][1]["intent"]["to"], [4, 9])
        game._damage(1)
        game._damage(1)
        self.assertIsNone(game.view(None)["boats"][1].get("intent"))
        for _ in range(35):
            game._event(2, "stop")
        self.assertEqual(len(game.view(None)["events"]), 36)
        game.step()
        self.assertEqual(len(game.view(None)["events"]), 24)


class IntegrationTests(unittest.TestCase):
    def test_full_ctf_occupancy_and_inventory(self):
        self.check_ctf(0)

    def check_ctf(self, seed):
        """Replay with any seed via IntegrationTests().check_ctf(seed)."""
        styles = [
            "minelayer",
            "runner",
            "runner",
            "minelayer",
            "scout",
            "escort",
            "aggressive",
            "intercept",
            "defender",
            "defender",
        ]
        game = arena.Arena(seed, "ctf", styles, 2, False, battle_seed=seed)
        while not game.done:
            game.step()
            cells = [b.pos for b in game.boats if b.hp]
            self.assertEqual(len(cells), len(set(cells)))
            for i, b in enumerate(game.boats):
                self.assertEqual(b.active, list(game.mines.values()).count(i))
                self.assertTrue(0 <= b.hp <= 2 and b.energy >= 0)
                if b.carry is not None:
                    self.assertEqual(game.flags[b.carry], i)
                    self.assertIsNone(game.drops[b.carry])
            for team, carrier in enumerate(game.flags):
                if carrier is not None:
                    self.assertEqual(game.boats[carrier].carry, team)
                    self.assertGreater(game.boats[carrier].hp, 0)
                if game.drops[team]:
                    self.assertTrue(0 < game.drops[team]["ticks"] <= arena.DROP)

    def test_seeded_pilots_reproduce_match(self):
        games = [match("tdm", 6, 3, False) for _ in range(2)]
        for game in games:
            while not game.done:
                game.step()
            self.assertLessEqual(game.tick, game.limit)
        self.assertEqual(games[0].state(), games[1].state())
