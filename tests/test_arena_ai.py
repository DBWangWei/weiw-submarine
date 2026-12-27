"""Decisions from synthetic observations, with no access to the referee's hidden state."""

import unittest
from types import SimpleNamespace

from submarine.arena import Arena
from submarine.arena_ai import STYLES, decide
from submarine.sea import Chart


def boat(i, style, pos, team=0, **overrides):
    return {
        "id": i,
        "team": team,
        "style": style,
        "pos": pos,
        "hp": 2,
        "heading": None,
        "energy": 48,
        "ammo": 4,
        "cooldown": 0,
        "sonar": 12,
        "route": [],
        "progress": 0,
        "refill": 0,
        "grab": 0,
        "lay": 0,
        "loading": 0,
        "carry": None,
        "stock": 0,
        "active": 0,
        **overrides,
    }


class Observation:
    chart = Chart(21)

    def __init__(self, *boats, **overrides):
        # Only the outgoing intent can be written to the referee's seat.
        self.boats = [SimpleNamespace(intent=None) for _ in boats]
        self.data = {
            "mode": "ctf",
            "human": False,
            "seed": 27,
            "tick": 0,
            "moveTicks": 6,
            "torpedoTicks": 3,
            "sonarTicks": 24,
            "loadTicks": 16,
            "grabTicks": 12,
            "mineScanRange": 4,
            "inset": 0,
            "boats": list(boats),
            "mines": [],
            "deployed": [],
            "shots": [],
            "events": [],
            "bases": [(1, 10), (19, 10)],
            "depots": [(6, 10), (14, 10)],
            "flags": [None, None],
            "drops": [None, None],
            **overrides,
        }

    def view(self, i):
        return self.data


class ArenaPilotTests(unittest.TestCase):
    def test_all_styles_act_from_visible_state_alone(self):
        for style in STYLES:
            for mode in ("ffa", "tdm", "ctf"):
                with self.subTest(mode=mode, style=style):
                    me = boat(0, style, (1, 11))
                    hidden = boat(1, "runner", None, 1)
                    frame = Observation(me, hidden, mode=mode)
                    action = decide(frame, 0)
                    self.assertEqual(action["kind"], "move")
                    hidden.update(heading=270, route=[(2, 10)])
                    self.assertEqual(action, decide(frame, 0))

    def test_fire_uses_visible_contact_heading_not_its_orders(self):
        for mode in ("tdm", "ctf"):
            me = boat(0, "aggressive", (4, 10))
            ally = boat(1, "escort", (4, 11))
            target = boat(2, "defender", (8, 10), 1, heading=0, route=[(7, 10)])
            frame = Observation(me, ally, target, mode=mode)
            self.assertEqual(decide(frame, 0), {"kind": "fire", "to": [8, 8]})
            target["pos"] = None
            self.assertNotEqual(decide(frame, 0)["kind"], "fire")

    def test_runner_grabs_once_and_brings_flag_home(self):
        me = boat(0, "runner", (19, 10), sonar=0)
        frame = Observation(me, boat(1, "aggressive", None, 1))
        self.assertEqual(decide(frame, 0), {"kind": "grab"})
        me.update(grab=5)
        self.assertIsNone(decide(frame, 0))
        me.update(grab=0, carry=1)
        frame.data["flags"][1] = 0
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [1, 10]})
        me.update(route=[(18, 10), (1, 10)])
        self.assertIsNone(decide(frame, 0))

    def test_escort_screens_instead_of_obstructing_the_carrier(self):
        me = boat(0, "escort", (14, 10))
        carrier = boat(1, "runner", (10, 10), carry=1)
        frame = Observation(me, carrier, flags=[None, 1])
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [9, 11]})

    def test_intercept_cuts_off_visible_thief_or_heads_to_their_base(self):
        me = boat(0, "intercept", (10, 10), cooldown=2)
        target = boat(1, "runner", (6, 10), 1, carry=0)
        frame = Observation(me, target, flags=[1, None])
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [8, 10]})
        target["pos"] = None
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [19, 10]})

    def test_solo_flag_swap_prompts_one_pursuit(self):
        runner = boat(0, "runner", (1, 10), carry=1)
        thief = boat(1, "runner", None, 1, carry=0)
        frame = Observation(runner, thief, flags=[1, 0])
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [19, 10]})
        runner["pos"] = None
        thief["pos"] = (19, 10)
        self.assertIsNone(decide(frame, 1))

    def test_minelayer_resupplies_and_avoids_known_mines(self):
        me = boat(0, "minelayer", (6, 10))
        frame = Observation(me, boat(1, "runner", (13, 10)))
        self.assertEqual(decide(frame, 0), {"kind": "load"})
        me.update(stock=3)
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [4, 10]})
        me.update(pos=(4, 10))
        self.assertEqual(decide(frame, 0), {"kind": "lay"})
        frame.data["mines"].append((4, 10))
        me.update(active=1, stock=2)
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [4, 8]})
        me.update(active=3, stock=0)
        self.assertNotIn((decide(frame, 0) or {}).get("kind"), ("lay", "load"))

    def test_loading_ignores_routine_shots_and_pings_but_breaks_off_for_a_raid(self):
        me = boat(0, "minelayer", (6, 10), loading=12, sonar=0)
        raider = boat(1, "runner", (13, 10), 1)
        frame = Observation(me, raider, moveTicks=4)
        for pos in (None, (13, 10)):
            raider["pos"] = pos
            self.assertIsNone(decide(frame, 0))
            self.assertEqual(frame.boats[0].intent, {"kind": "load", "to": [6, 10]})
        raider.update(pos=(1, 10), grab=8)
        self.assertEqual(decide(frame, 0), {"kind": "fire", "to": [1, 10]})
        me["cooldown"] = 10
        action = decide(frame, 0)
        self.assertEqual(action["kind"], "move")
        self.assertIn(action["to"], [[2, 9], [2, 10], [2, 11]])
        self.assertEqual(frame.boats[0].intent["kind"], "guard")

    def test_minelayer_checks_home_cover_before_leaving_or_continuing_to_depot(self):
        me = boat(0, "minelayer", (4, 10), cooldown=4)
        raider = boat(1, "runner", (7, 10), 1)
        ally = boat(2, "defender", (1, 11))
        frame = Observation(me, raider, ally, moveTicks=4)
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [6, 10]})
        me["route"] = [(5, 10), (6, 10)]
        ally["route"] = [(2, 11), (9, 11)]
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [3, 10]})
        self.assertEqual(frame.boats[0].intent["kind"], "guard")
        raider["pos"] = None
        self.assertIsNone(decide(frame, 0))
        self.assertEqual(frame.boats[0].intent["kind"], "load")

    def test_nearly_finished_transfer_can_beat_a_distant_threat(self):
        me = boat(0, "minelayer", (6, 10), loading=3, cooldown=12)
        frame = Observation(me, boat(1, "runner", (6, 11), 1), moveTicks=4)
        self.assertIsNone(decide(frame, 0))
        me["loading"] = 16
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [3, 10]})

    def test_runner_reserves_close_sonar_for_the_flag_approach_in_both_directions(self):
        for team, x, dx, angle in [(0, 10, 1, 90), (1, 10, -1, 270)]:
            me = boat(0, "runner", (x, 10), team, sonar=0)
            frame = Observation(me, moveTicks=4)
            base = frame.data["bases"][1 - team]
            self.assertEqual(decide(frame, 0), {"kind": "move", "to": list(base)})
            me["pos"] = (x + dx * 2, 10)
            self.assertEqual(decide(frame, 0), {"kind": "ping", "angle": angle})
            self.assertEqual(frame.boats[0].intent["kind"], "probe")

    def test_minelayer_completes_a_calm_supply_run_in_real_time(self):
        arena = Arena(40, "ctf", ["minelayer", "scout"], 2, False)
        arena.boats[1].refill = 90
        events = {}
        for _ in range(64):
            state = arena.step()
            for event in state["events"]:
                if event["actor"] == 0:
                    events.setdefault(event["kind"], event["tick"])
            if "lay" in events:
                break
        self.assertNotIn("load_cancel", events)
        self.assertEqual(events["load"] - events["loading"], state["loadTicks"])
        self.assertEqual(events["lay"] - events["laying"], state["layTicks"])
        self.assertEqual((arena.boats[0].stock, arena.boats[0].active), (2, 1))

    def test_attack_order_supersedes_mine_work_and_supports_the_flag_run(self):
        me = boat(0, "minelayer", (6, 10), order="attack", loading=8, sonar=0)
        leader = boat(1, "human", (15, 10))
        frame = Observation(me, leader, human=True, humanSeat=1)
        self.assertEqual(decide(frame, 0)["kind"], "move")
        self.assertEqual(frame.boats[0].intent["kind"], "flank")
        me.update(loading=0, lay=2, pos=(12, 10))
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [19, 10]})
        me.update(lay=0)
        frame.data["drops"][1] = {"pos": (13, 11), "ticks": 34}
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [13, 11]})
        self.assertEqual(frame.boats[0].intent["kind"], "pickup")
        frame.data["drops"][1] = None
        frame.data["flags"][1], leader["carry"] = 1, 1
        decide(frame, 0)
        self.assertEqual(frame.boats[0].intent["kind"], "escort")
        leader["carry"], frame.data["flags"][1] = None, None
        me.update(pos=(19, 10))
        self.assertEqual(decide(frame, 0), {"kind": "grab"})
        me.update(carry=1, order="defend")
        frame.data["flags"][1] = 0
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [1, 10]})
        self.assertEqual(frame.boats[0].intent["kind"], "deliver")

    def test_recover_order_uses_contacts_and_public_flag_state(self):
        me = boat(0, "minelayer", (10, 10), cooldown=6, order="recover")
        thief = boat(1, "runner", (8, 10), 1, carry=0, heading=90)
        frame = Observation(me, thief, flags=[1, None])
        for order in ("defend", "recover"):
            me["order"] = order
            thief["pos"] = (8, 10)
            self.assertEqual(decide(frame, 0), {"kind": "move", "to": [8, 10]})
            self.assertEqual(frame.boats[0].intent["kind"], "intercept")
            thief.update(pos=None, route=[(4, 5)])
            self.assertEqual(decide(frame, 0), {"kind": "move", "to": [19, 10]})
        thief["carry"], frame.data["flags"][0] = None, None
        frame.data["drops"][0] = {"pos": (7, 9), "ticks": 30}
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [7, 9]})
        self.assertEqual(frame.boats[0].intent["kind"], "recover")
        frame.data["drops"][0] = None
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [19, 10]})
        self.assertEqual(frame.boats[0].intent["kind"], "attack")

    def test_escort_follows_commander_and_defends_during_respawn(self):
        me = boat(0, "runner", (8, 10), order="escort")
        other = boat(1, "escort", (3, 5))
        human = boat(2, "human", (14, 10), route=[(15, 10)])
        frame = Observation(me, other, human, human=True, humanSeat=2)
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [15, 9]})
        human.update(hp=0)
        self.assertLessEqual(decide(frame, 0)["to"][0], 3)
        self.assertEqual(frame.boats[0].intent["kind"], "guard")
        human.update(hp=2, route=[(13, 10)])
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [13, 11]})

    def test_nonzero_human_is_never_assigned_an_automatic_flag_handoff(self):
        me = boat(0, "runner", (10, 10))
        player = boat(1, "human", (7, 10))
        drop = {"pos": (7, 11), "ticks": 40}
        frame = Observation(me, player, human=True, humanSeat=1, drops=[drop, None])
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [7, 11]})
        self.assertEqual(frame.boats[0].intent["kind"], "recover")

    def test_tdm_orders_override_style_and_use_the_correct_team_home(self):
        me = boat(0, "defender", (11, 10), team=1, order="attack", cooldown=8)
        rival = boat(1, "escort", (4, 10), team=0, heading=90)
        frame = Observation(me, rival, mode="tdm", home=(18, 10), flags=[], drops=[])
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [4, 10]})
        self.assertEqual(frame.boats[0].intent["kind"], "pursue")
        me["order"] = "defend"
        self.assertGreaterEqual(decide(frame, 0)["to"][0], 16)
        self.assertEqual(frame.boats[0].intent["kind"], "guard")

    def test_actual_commander_orders_interrupt_loading_and_change_only_allies(self):
        styles = ["runner", "human", "aggressive", "minelayer", "escort", "defender"]
        arena = Arena(40, "ctf", styles, 2, True, human_seat=1)
        layer = arena.boats[3]
        layer.pos = arena.depots[1]
        layer.loading = arena.load_ticks
        frame = arena.step(team_order={"target": 3, "order": "attack"})
        self.assertEqual(layer.loading, 0)
        self.assertEqual(layer.stock, 0)
        self.assertEqual(layer.intent["kind"], "flank")
        self.assertEqual(frame["boats"][5]["order"], "auto")
        self.assertIsNone(frame["boats"][1].get("intent"))
        self.assertIsNone(arena.view(0)["boats"][3]["order"])
        frame = arena.step(team_order={"target": "all", "order": "defend"})
        for i in (3, 5):
            self.assertEqual(frame["boats"][i]["intent"]["kind"], "guard")
        frame = arena.step(team_order={"target": "all", "order": "split"})
        by_order = {frame["boats"][i]["order"]: frame["boats"][i]["intent"]["kind"] for i in (3, 5)}
        self.assertEqual(by_order, {"escort": "escort", "recover": "flank"})
        frame = arena.step(team_order={"target": "all", "order": "auto"})
        self.assertEqual([frame["boats"][i]["order"] for i in (3, 5)], ["auto", "auto"])

    def test_delayed_contact_guides_escorts_using_public_flag_ownership(self):
        me = boat(0, "escort", (9, 10))
        ally = boat(1, None, (13, 10), hp=None, energy=None)
        frame = Observation(me, ally, sharedMap=False)
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [14, 9]})
        frame.data["flags"][1] = 1
        for order in ("auto", "attack"):
            me["order"] = order
            self.assertEqual(decide(frame, 0), {"kind": "move", "to": [12, 11]})
            self.assertEqual(frame.boats[0].intent["kind"], "escort")

    def test_delayed_contact_cannot_guarantee_cover_or_pick_up_a_flag(self):
        me = boat(0, "minelayer", (4, 10), cooldown=4)
        ally = boat(1, None, (1, 11), hp=None, energy=None)
        raider = boat(2, "runner", (7, 10), 1)
        frame = Observation(me, ally, raider, sharedMap=False, moveTicks=4)
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [3, 10]})
        self.assertEqual(frame.boats[0].intent["kind"], "guard")
        frame.data["drops"][0] = {"pos": (1, 11), "ticks": 28}
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [1, 11]})
        self.assertEqual(frame.boats[0].intent["kind"], "recover")

    def test_escort_waits_for_the_first_commander_report_without_a_shared_map(self):
        for mode in ("ctf", "tdm"):
            with self.subTest(mode=mode):
                arena = Arena(
                    40,
                    mode,
                    ["runner", "human", "scout", "escort"],
                    2,
                    True,
                    human_seat=1,
                    shared_map=False,
                    ally_delay_ticks=4,
                )
                escort = arena.boats[3]
                arena.step(team_order={"target": 3, "order": "escort"})
                self.assertEqual(escort.intent["kind"], "guard")
                for _ in range(3):
                    arena.step()
                    self.assertNotEqual(escort.intent["kind"], "escort")
                report = arena.view(3)["boats"][1]
                self.assertIsNotNone(report["pos"])
                self.assertIsNone(report["hp"])
                arena.step()
                self.assertEqual(escort.intent["kind"], "escort")
                self.assertNotEqual(escort.intent["to"], list(report["pos"]))

    def test_inset_steering_surface_and_active_sonar(self):
        me = boat(0, "scout", (1, 1), sonar=0)
        frame = Observation(me, mode="ffa", inset=6)
        self.assertEqual(decide(frame, 0)["kind"], "ping")
        me.update(sonar=8)
        action = decide(frame, 0)
        self.assertTrue(all(6 <= n <= 14 for n in action["to"]))
        me.update(energy=1)
        self.assertEqual(decide(frame, 0), {"kind": "surface"})
        me.update(refill=12)
        self.assertIsNone(decide(frame, 0))

    def test_shot_range_accounts_for_upcoming_step(self):
        me = boat(0, "aggressive", (5, 10), route=[(4, 10)], progress=5)
        frame = Observation(me, boat(1, "defender", (14, 10), 1), mode="tdm")
        self.assertNotEqual(decide(frame, 0)["kind"], "fire")

    def test_real_matches_reach_combat_and_objectives(self):
        for mode, count in (("duel", 2), ("ffa", 5), ("tdm", 6), ("ctf", 8)):
            with self.subTest(mode=mode):
                arena = Arena(40, mode, (STYLES * 2)[:count], 2, False)
                events = set()
                needed = {"fire", "hit"}
                if mode == "ctf":
                    needed.update(("load", "lay", "grab", "steal", "score"))
                while not arena.done and not needed.issubset(events):
                    state = arena.step()
                    events.update(e["kind"] for e in state["events"])
                self.assertFalse(needed - events, (mode, needed - events))

    def test_only_reachable_drops_are_assigned_and_two_pilots_can_split_up(self):
        carrier = boat(0, "runner", (7, 10))
        support = boat(1, "escort", (10, 10))
        own = {"pos": (6, 10), "ticks": 40}
        away = {"pos": (10, 11), "ticks": 40}
        frame = Observation(carrier, support, drops=[own, away])
        for i, kind, target in ((0, "recover", [6, 10]), (1, "pickup", [10, 11])):
            self.assertEqual(decide(frame, i), {"kind": "move", "to": target})
            self.assertEqual(frame.boats[i].intent, {"kind": kind, "to": target})
        away["ticks"] = 2
        decide(frame, 1)
        self.assertNotIn(frame.boats[1].intent["kind"], ("pickup", "recover"))
        frame.data["drops"] = [None, away]
        carrier.update(pos=(19, 10))
        self.assertNotEqual(decide(frame, 0), {"kind": "grab"})

    def test_carrier_can_recover_own_flag_then_go_home(self):
        me = boat(0, "runner", (4, 10), carry=1)
        frame = Observation(me, flags=[None, 0], drops=[{"pos": (3, 10), "ticks": 40}, None])
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [3, 10]})
        self.assertEqual(frame.boats[0].intent["kind"], "recover")
        me.update(pos=(3, 10))
        frame.data["drops"][0] = None
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [1, 10]})
        self.assertEqual(frame.boats[0].intent["kind"], "deliver")

    def test_timed_orders_hold_position_and_have_an_activity(self):
        me = boat(0, "minelayer", (4, 10), sonar=0)
        frame = Observation(me, boat(1, "runner", (5, 10), 1))
        for timer, label in (("lay", "lay"), ("refill", "supply"), ("grab", "grab")):
            me[timer] = 2
            self.assertIsNone(decide(frame, 0))
            self.assertEqual(frame.boats[0].intent, {"kind": label})
            me[timer] = 0
        action = decide(frame, 0)
        self.assertEqual(frame.boats[0].intent, {"kind": "fire", "to": action["to"]})

    def test_known_enemy_mine_requires_reroute_including_diagonals(self):
        me = boat(0, "runner", (9, 10), carry=1, route=[(8, 10), (7, 10), (1, 10)])
        enemy = boat(1, "defender", None, 1)
        frame = Observation(
            me,
            enemy,
            flags=[None, 0],
            mines=[(7, 9)],
            deployed=[{"actor": 1, "pos": (7, 9)}],
        )
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [1, 10]})
        self.assertEqual(frame.boats[0].intent["kind"], "avoid")
        frame.data["deployed"][0]["actor"] = 0
        self.assertIsNone(decide(frame, 0))
        self.assertEqual(frame.boats[0].intent["kind"], "deliver")

    def test_clear_mine_covering_required_flag_destination(self):
        me = boat(0, "runner", (7, 10), carry=1)
        frame = Observation(
            me,
            boat(1, "minelayer", None, 1),
            flags=[None, 0],
            mines=[(2, 9)],
            deployed=[{"actor": 1, "pos": (2, 9)}],
        )
        self.assertEqual(decide(frame, 0), {"kind": "fire", "to": [2, 9]})
        self.assertEqual(frame.boats[0].intent, {"kind": "clear", "to": [2, 9]})

    def test_spectator_sees_activities_but_opponents_and_human_are_excluded(self):
        arena = Arena(40, "ctf", ["aggressive", "scout", "runner", "escort"], 2, True)
        arena.step()
        view = arena.view(0)
        self.assertIsNone(view["boats"][0].get("intent"))
        self.assertIsNone(view["boats"][1].get("intent"))
        self.assertTrue(view["boats"][2]["intent"]["kind"])
        for boat in arena.view(None)["boats"][1:]:
            self.assertTrue(boat["intent"]["kind"])
            self.assertFalse(boat["intent"].keys() - {"kind", "to"})
        arena._damage(2)
        arena._damage(2)
        self.assertIsNone(arena.view(None)["boats"][2].get("intent"))

    def test_a_teammate_can_finish_the_run_after_a_carrier_sinks(self):
        arena = Arena(40, "ctf", ["runner", "defender", "escort", "scout"], 2, False)
        arena.mines.clear()
        carrier, support = arena.boats[0], arena.boats[2]
        carrier.pos, support.pos = (6, 10), (5, 10)
        arena.flags[1], carrier.carry = 0, 1
        arena._damage(0)
        arena._damage(0)
        for enemy in (arena.boats[1], arena.boats[3]):
            enemy.refill = 60
        state = arena.step()
        self.assertEqual(state["boats"][2]["intent"], {"kind": "pickup", "to": [6, 10]})
        for _ in range(arena.move_ticks - 1):
            state = arena.step()
        self.assertEqual(state["flags"][1], 2)
        self.assertIsNone(state["drops"][1])
        for _ in range(5 * arena.move_ticks):
            state = arena.step()
        self.assertEqual(state["scores"], [1, 0])

    def test_battle_seed_changes_maneuvers_but_preserves_aim_and_does_not_jitter(self):
        me = boat(0, "runner", (2, 10))
        enemy = boat(1, "defender", None, 1)
        frame = Observation(me, enemy)
        legacy = decide(frame, 0)
        frame.data["battleSeed"] = None
        self.assertEqual(legacy, decide(frame, 0))
        lanes = set()
        for seed in range(10):
            frame.data.update(battleSeed=seed, tick=1)
            enemy["pos"] = None
            opening = decide(frame, 0)
            self.assertEqual(frame.boats[0].intent["kind"], "flank")
            lanes.add(tuple(opening["to"]))
            frame.data["tick"] += 10
            self.assertEqual(decide(frame, 0), opening)
            enemy["pos"] = (6, 10)
            self.assertEqual(decide(frame, 0), {"kind": "fire", "to": [6, 10]})
        self.assertGreaterEqual(len(lanes), 3)

    def test_seeded_dodges_and_contact_ties_stay_consistent(self):
        me = boat(0, "aggressive", (10, 10))
        left = boat(1, "defender", None, 1)
        right = boat(2, "defender", None, 1)
        shot = {"actor": 1, "pos": (7, 10), "next": (8, 10)}
        frame = Observation(me, left, right, mode="tdm", shots=[shot])
        dodges, targets = set(), set()
        for seed in range(12):
            frame.data["battleSeed"] = seed
            left["pos"] = right["pos"] = None
            dodge = decide(frame, 0)
            self.assertEqual(frame.boats[0].intent["kind"], "dodge")
            self.assertEqual(dodge, decide(frame, 0))
            dodges.add(tuple(dodge["to"]))
            left["pos"], right["pos"] = (7, 10), (13, 10)
            aim = decide(frame, 0)
            self.assertEqual(aim["kind"], "fire")
            self.assertEqual(aim, decide(frame, 0))
            targets.add(tuple(aim["to"]))
        self.assertEqual(dodges, {(10, 8), (10, 12)})
        self.assertEqual(targets, {(7, 10), (13, 10)})

    def test_battle_seed_is_reproducible_on_the_same_chart(self):
        def trace(seed):
            arena = Arena(
                40,
                "ffa",
                ["scout", "aggressive", "intercept", "defender"],
                2,
                False,
                battle_seed=seed,
            )
            return arena.chart, [[boat["pos"] for boat in arena.step()["boats"]] for _ in range(48)]

        chart, first = trace(104)
        self.assertEqual((chart, first), trace(104))
        other, second = trace(105)
        self.assertEqual(chart, other)
        self.assertNotEqual(first[-1], second[-1])

    def test_route_can_follow_or_swap_with_a_moving_neighbour(self):
        me = boat(0, "runner", (2, 10), carry=1)
        ally = boat(1, "escort", (1, 10), route=[(2, 10)])
        frame = Observation(me, ally, flags=[None, 0])
        self.assertEqual(decide(frame, 0), {"kind": "move", "to": [1, 10]})
        me.update(route=[(1, 10)])
        self.assertIsNone(decide(frame, 0))
        self.assertEqual(frame.boats[0].intent["kind"], "deliver")
