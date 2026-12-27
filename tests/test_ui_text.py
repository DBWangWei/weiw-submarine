import unittest
from copy import deepcopy

from submarine import playback, review
from submarine.game import Order, Rules, match
from submarine.gui_session import Session
from submarine.ui_text import localize_playback, localize_state, translate


class DisplayTextTests(unittest.TestCase):
    def test_live_messages_and_intel_preserve_audio_inputs_and_session(self):
        session = Session(seed=40, bot="tracker")
        state = session.step({"kind": "ping", "angle": 90})
        state["intel"]["fixes"] = [{"tick": 1, "pos": [6, 8], "source": "上浮目视"}]
        original = deepcopy(state)
        for lang in ("en", "en-GB", "en-US", "en-IN"):
            with self.subTest(lang=lang):
                shown = localize_state(state, lang)
                self.assertEqual(shown["messages"], original["messages"])
                self.assertIn("2 echoes", shown["displayMessages"][0])
                self.assertIn("090°", shown["notebook"]["log"][0])
                self.assertEqual(shown["intel"]["label"], "Active sonar")
                self.assertEqual(shown["intel"]["fixes"][0]["source"], "Surface sighting")
                self.assertNotIn("displayResult", shown)
                self.assertNotRegex(str(shown["notebook"]["log"]), "[一-龥]")
        self.assertIn("新識別", localize_state(state, "zh-HK")["displayMessages"][0])
        self.assertEqual(localize_state(state, "zh-CN")["displayMessages"], state["messages"])
        self.assertEqual(state, original)

    def test_replay_preserves_timing_and_truth_including_legacy(self):
        game = match(21, 2, 40, Rules(idle_cost=False))
        game.step({0: Order("ping", 90)})
        game.step({1: Order("surface")})
        game.step({0: Order("fire", 90)})
        game.advance(1200)
        styles = ["玩家", "择机探测"]
        legacy = playback.parse(review.report(game, 40, styles))
        self.assertTrue(legacy["legacy"])
        for data in (legacy, playback.build(game, 40, styles)):
            original = deepcopy(data)
            self.assertEqual(localize_playback(data, "zh-CN"), data)
            shown = localize_playback(data, "en-GB")
            self.assertEqual(shown["styles"], ["Player", "Selective sonar"])
            self.assertNotRegex(str(shown), "[一-龥]")
            self.assertEqual(shown["duration"], data["duration"])
            if data["legacy"]:
                self.assertIn("verified", shown["note"])
            for event, source in zip(shown["events"], data["events"]):
                self.assertEqual(dict(event, text=source["text"]), source)
            self.assertIn("O10", str(shown["moments"]))
            self.assertIn("reef at N8", str(shown["moments"]))
            hk = localize_playback(data, "zh-HK")
            self.assertEqual(hk["styles"], ["玩家", "擇機探測"])
            self.assertIn("聲納", str(hk["events"]))
            self.assertIn("潛艇", str(hk["moments"]))
            self.assertEqual(data, original)

    def test_finished_duel_has_a_separate_readable_report_and_verified_download(self):
        session = Session(seed=40, bot="tracker")
        session.step({"kind": "ping", "angle": 90})
        while not session.game.done:
            state = session.step()
        original = deepcopy(state["result"])
        shown = localize_state(state, "en-IN")
        result = shown["displayResult"]
        self.assertEqual(result["bot"], "Selective sonar")
        self.assertNotIn("playback", result)
        self.assertNotRegex(str(result), "[一-龥、。]")
        self.assertIn("090°", result["report"])
        self.assertEqual(result["report"].count("\n"), original["report"].count("\n"))
        self.assertEqual(shown["result"], original)
        self.assertEqual(
            playback.parse(shown["result"]["report"])["events"], original["playback"]["events"]
        )
        shown["result"]["playback"] = localize_playback(shown["result"]["playback"], "en")
        self.assertEqual(session.result, original)

    def test_exact_values_and_custom_names(self):
        self.assertEqual(translate("听到声呐，约 045°", "zh-HK"), "聽到聲納，約 045°")
        self.assertIn("1 echo · 1 new mine", translate("扫描完成，1 条回波，新识别 1 枚水雷", "en"))
        self.assertIn("(-1,8)", translate("越过地图边界，下一格为(-1,8)", "en"))
        self.assertIn("K6", translate("我方的鱼雷在 K6 引爆水雷，航程提前结束。", "en"))
        self.assertIn("0.25 s", translate("0.25秒 1号艇从(6,9)经航点(12,9)开火。", "en"))
        self.assertEqual(translate("海鸥七号", "en"), "海鸥七号")
