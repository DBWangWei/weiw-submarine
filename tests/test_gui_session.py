import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from submarine.game import HZ, MOVE, Game, Rules, Torpedo
from submarine.gui_session import Session
from submarine.policy import parse_policy
from submarine.sea import Chart


def waiting_bot():
    return parse_policy({"名称": "静听测试", "规则": [{"名称": "等", "动作": "等待"}]})


def arena(rocks=(), start=(4, 10), enemy=(12, 10), logs=None, **settings):
    """A controlled chart and inert, still observation-limited opponent."""
    chart = Chart(21, frozenset(rocks))
    rules = Rules(density=0, idle_cost=False, **settings)
    game = Game(chart, [start, enemy], rules=rules)
    with patch("submarine.gui_session.match", return_value=game):
        return Session(bot=waiting_bot(), logs=logs)


def move(x, y, queue=False):
    return {"kind": "move", "to": [x, y], "queue": queue}


def advance(session, ticks):
    for _ in range(ticks):
        session.step()
    return session.state()


class SessionTests(unittest.TestCase):
    def test_public_state_hides_bot_fields_mines_and_private_opponent_information(self):
        session = Session(bot="tracker")
        before = session.state()
        self.assertEqual(json.loads(json.dumps(before)), before)
        self.assertEqual((before["tick"], before["aim"], before["pos"]), (0, 90, [6, 9]))
        for name in ("bot", "result", "ghosts", "events", "enemy"):
            self.assertNotIn(name, before)
        self.assertEqual(before["mines"], [])
        g = session.game
        g.boats[1].pos = (16, 9)
        g.ghosts.clear()
        g.field.active.clear()
        g.boats[1].mines.add((6, 12))
        g.torpedoes.append(Torpedo(1, (16, 9), 45, 0, (16, 9)))
        self.assertEqual(session.state(), before)
        self.assertEqual(len(before["preview"]["fans"]), 8)
        self.assertEqual(len(before["preview"]["courses"]), 24)

    def test_ferret_out_reefs_by_changing_angle_scan_memory_and_local_discovery(self):
        session = Session(bot="camp")
        start = session.state()
        self.assertNotIn([14, 9], start["explored"])
        self.assertIn([6, 11], start["explored"])
        first = session.step({"kind": "ping", "angle": 90})
        scan = first["sweeps"][-1]
        self.assertEqual(scan["cells"], start["preview"]["fans"]["90"])
        self.assertEqual(len(scan["echoes"]), 2)
        for echo in scan["echoes"]:
            self.assertEqual(set(echo), {"angle", "low", "high", "cells"})
        self.assertTrue(any([14, 9] in echo["cells"] for echo in scan["echoes"]))
        self.assertIn([14, 9], first["explored"])
        self.assertIn([8, 10], first["mines"])
        session.step(move(6, 10))
        advanced = advance(session, first["sonar"] - 2)
        self.assertEqual(advanced["notebook"]["scans"], 1)
        second = session.step({"kind": "ping", "angle": 90})
        self.assertEqual(second["sweeps"][0], scan)
        self.assertTrue(second["overlap"])
        self.assertTrue(all(p in second["explored"] for p in first["explored"]))
        self.assertEqual(json.loads(json.dumps(second)), second)

    def test_reef_shadow_corner_and_exact_seeker_preview(self):
        session = arena([(7, 10), (7, 9), (4, 11), (5, 11)])
        preview = session.state()["preview"]
        self.assertIn([7, 10], preview["fans"]["90"])
        self.assertNotIn([8, 10], preview["fans"]["90"])
        course = preview["courses"]["90"]
        self.assertEqual(course["path"], [[5, 10], [6, 10]])
        self.assertEqual(course["blocked"], [7, 10])
        self.assertNotIn([7, 10], course["seeker"])
        self.assertNotIn([7, 11], course["seeker"])
        self.assertIn([6, 11], course["seeker"])
        corner = arena([(5, 10), (4, 11)]).state()["preview"]
        self.assertEqual(corner["courses"]["135"]["path"], [])
        self.assertNotIn([5, 11], corner["fans"]["135"])
        view = session.step({"kind": "fire", "angle": 90})
        self.assertEqual(
            view["outgoing"],
            [
                {
                    "angle": 90,
                    "launchAngle": 90,
                    "target": None,
                    "origin": [4, 10],
                    "fired": 1,
                    "pos": [4, 10],
                    "path": course["path"],
                }
            ],
        )
        for cell in course["path"]:
            self.assertEqual(advance(session, view["torpedoTicks"])["outgoing"][0]["pos"], cell)
        self.assertEqual(advance(session, view["torpedoTicks"])["outgoing"], [])

    def test_route_avoids_known_mines_reefs_and_stops_then_append_waypoints(self):
        session = arena([(5, 10)])
        session.game.boats[0].mines.add((5, 9))
        first = session.step(move(6, 10))
        self.assertEqual(first["route"], [[5, 11], [6, 10]])
        second = session.step(move(6, 8, True))
        self.assertEqual(second["waypoints"], [[6, 10], [6, 8]])
        self.assertEqual(second["progress"], 2)
        third = advance(session, 2 * MOVE - 2)
        self.assertEqual(third["waypoints"], [[6, 8]])
        self.assertEqual(third["pos"], [6, 10])
        last = advance(session, 3 * MOVE)
        self.assertEqual(last["pos"], [6, 8])
        self.assertEqual(last["power"], 28)
        self.assertIsNone(last["heading"])
        self.assertFalse(last["route"])
        self.assertFalse(last["waypoints"])

    def test_automatic_reroute_only_after_a_mine_was_observed(self):
        session = arena(mine_detection=1)
        session.game.field.active.add((6, 10))
        first = session.step(move(7, 10))
        self.assertEqual(first["route"], [[5, 10], [6, 10], [7, 10]])
        update = session.step({"kind": "ping", "angle": 90})
        self.assertNotIn([6, 10], update["route"])
        self.assertEqual(update["mines"], [[6, 10]])
        end = advance(session, 3 * MOVE)
        self.assertEqual(end["pos"], [7, 10])
        self.assertEqual(end["power"], 27)
        blind = arena()
        blind.game.field.active.add((6, 10))
        blind.step(move(7, 10))
        hit = advance(blind, 2 * MOVE - 1)
        self.assertEqual(hit["power"], 22)
        self.assertIn("触雷", "".join(hit["messages"]))

    def test_revealing_a_mine_at_the_destination_cancels_and_stops(self):
        session = arena(mine_detection=1)
        session.game.field.active.add((5, 10))
        session.step(move(5, 10))
        advance(session, MOVE - 3)
        scan = session.step({"kind": "ping", "angle": 90})
        self.assertFalse(scan["route"])
        self.assertFalse(scan["waypoints"])
        fired = session.step({"kind": "fire", "angle": 90})
        self.assertEqual(fired["pos"], [4, 10])
        self.assertTrue(session.step()["outgoing"])
        self.assertEqual(advance(session, MOVE)["pos"], [4, 10])

    def test_stop_and_surface_clear_course_and_do_not_leak_commands(self):
        session = arena()
        session.step(move(8, 10))
        stop = session.step({"kind": "stop"})
        self.assertEqual((stop["heading"], stop["route"], stop["progress"]), (None, [], 0))
        session.step(move(7, 10))
        up = session.step({"kind": "surface"})
        self.assertEqual(up["refill"], 10 * HZ)
        self.assertFalse(up["route"])
        self.assertTrue(session.step(move(9, 10))["messages"])
        end = advance(session, up["refill"] + 1)
        self.assertEqual((end["pos"], end["refill"]), ([4, 10], 0))

    def test_change_heading_with_shots_queued_while_steering(self):
        session = arena()
        session.step(move(5, 10))
        session.step(move(5, 12, True))
        advance(session, MOVE - 2)
        session.step({"kind": "ping", "angle": 90})
        session.step({"kind": "fire", "angle": 45})
        state = session.step()
        self.assertEqual(len(state["sweeps"]), 1)
        self.assertEqual(state["outgoing"][0]["angle"], 45)
        self.assertEqual((state["heading"], state["progress"]), (180, 3))

    def test_illegal_mouse_orders_are_rejected_and_current_route_is_maintained(self):
        session = arena([(4, 9)])
        session.step(move(8, 10))
        for malformed in (
            move(4, 9),
            move(-1, 8),
            move(1, 2, 1),
            move(True, 1),
            {"kind": "move", "to": [1]},
            {"kind": "ping", "angle": 15},
            {"kind": "fire", "angle": -15},
            {"kind": "fire", "angle": 90.0},
            {"kind": "attack"},
            {"kind": []},
            [],
            True,
        ):
            state = session.step(malformed)
            self.assertTrue(state["messages"], malformed)
            self.assertEqual(state["waypoints"], [[8, 10]])
            self.assertEqual(state["reload"], 0)
            self.assertEqual(state["sonar"], 0)

    def test_close_encounter_feedback_remains_a_bearing_and_threat(self):
        session = arena()
        g = session.game
        g.torpedoes.append(Torpedo(1, (9, 10), 270, 0, (12, 10)))
        g.boats[1].power = 0
        visible = session.step()
        self.assertEqual(visible["threats"], [[[9, 10], 270]])
        self.assertEqual(visible["outgoing"], [])
        self.assertEqual(visible["surfaced"], [[12, 10]])
        self.assertEqual(json.loads(json.dumps(visible)), visible)

    def test_a_collision_cancels_the_rest_of_the_route(self):
        session = arena(enemy=(5, 10))
        first = session.step(move(7, 10))
        self.assertEqual(first["route"][0], [5, 10])
        blocked = advance(session, MOVE - 1)
        self.assertIn("航道受阻", "".join(blocked["messages"]))
        self.assertFalse(blocked["route"])
        self.assertFalse(blocked["waypoints"])
        self.assertEqual(advance(session, 2 * MOVE)["pos"], [4, 10])

    def test_heard_fire_exposes_angle_without_range_and_only_counts_full_windows(self):
        session = arena()
        session.pilot = parse_policy(
            {
                "名称": "反击测试",
                "规则": [
                    {"名称": "还击", "当": {"听音类型": "声呐"}, "动作": "发射", "方向": "听音"}
                ],
            }
        ).pilot(1)
        session.step({"kind": "ping", "angle": 90})
        reply = session.step()
        (sound,) = reply["sounds"]
        self.assertEqual(set(sound), {"kind", "angle"})
        self.assertEqual(sound["kind"], "fire")
        self.assertEqual(reply["notebook"]["shotTick"], 2)
        self.assertEqual(reply["notebook"]["fire"], 0)
        finished = advance(session, 4 * HZ - 1)
        self.assertEqual(finished["notebook"]["fire"], 1)

    def test_result_available_even_when_replay_folder_cannot_be_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            unavailable = Path(tmp) / "file"
            unavailable.touch()
            session = arena(logs=unavailable, limit_ticks=1)
            end = session.step()
            self.assertTrue(end["result"]["report"])
            self.assertEqual(end["result"]["filename"], "")
            self.assertIn("保存失败", "".join(end["messages"]))

    def test_finish_writes_one_report_without_disclosing_the_opponent_earlier(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = arena(logs=Path(tmp), limit_ticks=2)
            self.assertNotIn("静听测试", json.dumps(session.step(), ensure_ascii=False))
            end = session.step()
            self.assertTrue(end["done"])
            self.assertEqual(end["result"]["bot"], "静听测试")
            self.assertEqual(end["result"]["title"], "平局")
            self.assertEqual(end, session.step(move(7, 10)))
            (path,) = Path(tmp).glob("*.md")
            self.assertEqual(path.name, end["result"]["filename"])
            self.assertEqual(path.read_text(encoding="utf8"), end["result"]["report"])

    def test_validates_startup_and_unknown_bot_retained_for_rematch(self):
        first = Session()
        self.assertNotEqual(first.bot, "unknown")
        for opts in ({"variant": "test"}, {"bot": "noone"}, {"mode": "test"}, {"seed": True}):
            with self.assertRaises(ValueError):
                Session(**opts)
        other = Session(bot=first.bot)
        for _ in range(12):
            self.assertEqual(first.step(), other.step())
