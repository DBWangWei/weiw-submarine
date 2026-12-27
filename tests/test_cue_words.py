import unittest

from submarine.cue_words import translate


class CueWordsTests(unittest.TestCase):
    def assert_cue(self, text, english):
        with self.subTest(text=text):
            self.assertEqual(translate(text, "zh"), text)
            for lang in ("en-GB", "en-US", "en-IN", "en"):
                self.assertEqual(translate(text, lang), english)

    def test_preview_and_fixed_reports(self):
        self.assert_cue("声呐就绪，向东扫描", "Sonar ready. Scanning east.")
        reports = [
            "对战胜利",
            "对战失利",
            "平局",
            "圈外受损",
            "艇体受损",
            "触雷",
            "触雷，电量过低",
            "已出圈",
            "电量耗尽",
            "敌艇上浮",
            "命中敌艇",
            "上浮补给",
            "补给完成",
            "最后一枚已发射",
            "鱼雷发射",
            "已清除水雷",
            "鱼雷受阻",
            "未命中",
            "备弹用尽",
            "航路受阻",
            "绕开水雷",
            "开始缩圈",
            "装填完毕",
            "辅助泵启动",
            "到达航点",
            "已停船",
            "航线已设定",
        ]
        english = set()
        cantonese = set()
        for text in reports:
            with self.subTest(text=text):
                self.assertEqual(translate(text, "zh"), text)
                spoken = translate(text, "en-GB")
                self.assertTrue(spoken.isascii())
                self.assertNotIn(spoken, english)
                english.add(spoken)
                spoken = translate(text, "zh-HK")
                self.assertFalse(spoken.isascii())
                self.assertNotIn(spoken, cantonese)
                cantonese.add(spoken)

    def test_all_eight_bearings_distinguish_threats_from_sounds(self):
        directions = ["北", "东北", "东", "东南", "南", "西南", "西", "西北"]
        bearings = [
            "north",
            "north-east",
            "east",
            "south-east",
            "south",
            "south-west",
            "west",
            "north-west",
        ]
        for direction, bearing in zip(directions, bearings):
            self.assert_cue(direction + "来雷", f"Incoming torpedo, {bearing}.")
            self.assert_cue(direction + "方发射声", f"Launch heard, {bearing}.")
            self.assert_cue(direction + "方声呐", f"Sonar ping, {bearing}.")
            self.assert_cue(direction + "方爆炸", f"Explosion, {bearing}.")
            self.assert_cue(direction + "方泵声", f"Pump noise, {bearing}.")
            self.assert_cue(direction + "方动静", f"Contact, {bearing}.")
            self.assert_cue(direction + "方起步声", f"Engine starting, {bearing}.")
            self.assert_cue(direction + "方螺旋桨", f"Propeller noise, {bearing}.")
            zh_hk = direction.replace("东", "東")
            self.assertEqual(translate(direction + "来雷", "zh-HK"), f"{zh_hk}面有魚雷射過嚟！")
            self.assertEqual(translate(direction + "方发射声", "zh-HK"), f"{zh_hk}面有發射聲。")

    def test_cantonese_reports_preserve_counts_and_distinguish_mines(self):
        for cue, phrase in (
            ("声呐就绪，向东扫描", "聲納準備好喇，向東掃描。"),
            ("无回波", "冇回波。"),
            ("无回波，两枚水雷", "冇回波，有兩枚水雷。"),
            ("两条回波，一枚水雷", "兩個回波，有一枚水雷。"),
            ("11条回波，20枚水雷", "11個回波，有20枚水雷。"),
            ("电量还剩两格", "得返兩格電。"),
            ("触雷，电量过低", "撞到水雷，就嚟冇電！"),
        ):
            self.assertEqual(translate(cue, "zh-HK"), phrase)

    def test_battery_and_scan_counts(self):
        self.assert_cue("电量耗尽", "Battery flat.")
        self.assert_cue("无回波", "No echoes.")
        self.assert_cue("无回波，一枚水雷", "No echoes, one mine.")
        self.assert_cue("一条回波", "One echo.")
        self.assert_cue("电量还剩一格", "Battery down to one bar.")
        self.assert_cue("一条回波，两枚水雷", "One echo, two mines.")
        counts = ["两", "三", "四", "五", "六", "七", "八", "九", "十", "11", "20", "100"]
        words = [
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "11",
            "20",
            "100",
        ]
        for count, word in zip(counts, words):
            self.assert_cue(f"电量还剩{count}格", f"Battery down to {word} bars.")
            self.assert_cue(f"{count}条回波，一枚水雷", f"{word.capitalize()} echoes, one mine.")
            self.assert_cue(f"无回波，{count}枚水雷", f"No echoes, {word} mines.")

    def test_rejects_unknown_languages(self):
        for lang in ("", "zh-CN", "yue", "en-AU", "en_US", None, []):
            with self.subTest(lang=lang), self.assertRaises(ValueError):
                translate("无回波", lang)

    def test_rejects_non_game_text_in_all_languages(self):
        for text in (
            None,
            1,
            [],
            "",
            "Sonar ready.",
            "任意中文",
            "鱼雷发射\n",
            "声呐就绪，向东扫描！",
            "北方来雷",
            "正北方声呐",
            "南方声呐，西方声呐",
            "一枚水雷",
            "零条回波",
            "无回波，零枚水雷",
            "二条回波",
            "电量还剩零格",
            "电量还剩10格",
            "电量还剩011格",
            "１２条回波",
            "11条回波,三枚水雷",
            "无回波，1000枚水雷",
        ):
            for lang in ("zh", "zh-HK", "en-GB", "en-US", "en-IN", "en"):
                with self.subTest(text=text, lang=lang), self.assertRaises(ValueError):
                    translate(text, lang)
