import json
import tempfile
import unittest
from pathlib import Path

from submarine.gui_server import GameServer, RequestError, valid_action
from submarine.gui_session import Session


class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.logs = Path(tmp.name)
        self.server = GameServer(logs=self.logs, bot="camp")
        self.addCleanup(self.server.server_close)

    def post(self, endpoint, **data):
        return self.server.dispatch("/api/" + endpoint, data)

    def test_guided_flight_and_stock(self):
        self.assertTrue(valid_action({"kind": "fire", "angle": 90, "to": [12, 9]}, 21))
        for target in ([True, 1], [21, 4], [2.0, 2], [1], None):
            self.assertFalse(valid_action({"kind": "fire", "angle": 90, "to": target}, 21))
        self.assertFalse(valid_action({"kind": "ping", "angle": 90, "to": [2, 4]}, 21))
        new = self.post("new")
        state = new["state"]
        self.assertEqual(state["ammoCapacity"], 4)
        self.assertEqual(state["ammo"], 4)
        self.assertEqual(state["intel"]["fixes"], [])
        self.assertNotIn("playback", state)
        plan = self.post("course", id=new["id"], to=[12, 9])
        self.assertIn([12, 9], plan["path"])
        self.assertIn([12, 10], plan["seeker"])
        self.assertEqual(plan["origin"], state["pos"])
        self.assertEqual(self.post("course", id=new["id"], to=[20, 0])["path"], [])
        state = self.post(
            "step", id=new["id"], tick=0, action={"kind": "fire", "angle": 90, "to": [12, 9]}
        )
        self.assertEqual(state["ammo"], 3)
        self.assertEqual(state["outgoing"][0]["path"], plan["path"])

    def test_completion_and_history_are_separate_from_live_state(self):
        live = Session(seed=40, bot="tracker", logs=self.logs)
        live.step({"kind": "ping", "angle": 90})
        self.assertTrue(live.state()["intel"]["cells"])
        self.assertEqual(self.post("history")["entries"], [])
        while not live.game.done:
            state = live.step()
        result = state["result"]
        saved = self.post("history")["entries"]
        self.assertEqual(len(saved), 1)
        self.assertEqual(result["filename"], saved[0]["name"])
        data = self.post("replay", name=result["filename"])
        self.assertEqual(data["duration"], state["tick"])
        self.assertEqual(data["starts"][0], [6, 9])
        self.assertEqual(result["playback"], data)
        self.assertTrue(data["moments"])
        self.assertEqual(json.loads(json.dumps(data)), data)
        for bad in ("../" + saved[0]["name"], "settings.json", None, "dummy.md"):
            with self.assertRaises(RequestError):
                self.post("replay", name=bad)

    def test_settings_strict_and_persistent(self):
        settings = self.post("settings")
        self.assertEqual(settings["threshold"], 10)
        self.assertTrue(settings["guided"])
        self.assertTrue(settings["history"])
        self.assertTrue(settings["speech"])
        edited = dict(settings, threshold=0, history=False, fixes=6, guided=False, rate=1.8)
        self.post("settings", settings=edited)
        fresh = GameServer(logs=self.logs)
        self.addCleanup(fresh.server_close)
        self.assertEqual(fresh.dispatch("/api/settings", {}), edited)
        for bad in ({"threshold": 1}, {"fixes": 0}, {"speech": "off"}, {"rate": 9}, {"foo": 1}):
            with self.assertRaises(RequestError):
                self.post("settings", settings={**settings, **bad})
        self.assertEqual(self.post("settings"), edited)
