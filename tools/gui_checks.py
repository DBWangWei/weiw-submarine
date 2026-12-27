"""Drive the real canvas UI against an isolated local referee. No running server needed."""

import io
import os
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from playwright.sync_api import sync_playwright

from submarine import gui_storage, ui_text, voice_local
from submarine.gui_server import GameServer, Match
from submarine.gui_session import Session
from tools.export_replay import page as offline_page

ASSETS = ROOT / "submarine/gui"
ORIGIN = "http://127.0.0.1:8765"


class GuiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = sync_playwright().start()
        cls.browser = getattr(cls.p, os.getenv("GUI_ENGINE", "chromium")).launch(
            executable_path=os.getenv("GUI_BROWSER")
        )

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.p.stop()

    def setUp(self):
        self.logs = tempfile.TemporaryDirectory()
        self.addCleanup(self.logs.cleanup)
        self.errors = []
        self.server = GameServer(logs=Path(self.logs.name))
        self.addCleanup(self.server.server_close)
        self.seeds = []
        self.actions = []
        self.announcements = []
        self.page = self.browser.new_page(
            viewport={"width": 1440, "height": 900}, device_scale_factor=1
        )
        self.addCleanup(self.page.close)
        # Never send test calls to the host speaker. Voice selection and synthesis
        # are independently exercised by tests/voice_browser.py and test_voice_local.py.
        self.page.add_init_script("if(window.speechSynthesis) speechSynthesis.speak = () => {}")
        self.page.set_default_timeout(4800)
        self.page.on("pageerror", lambda e: self.errors.append(str(e) + " " + str(e.stack)))
        self.page.route("**/*", self.route)
        self.page.goto(ORIGIN)
        self.page.locator('body[data-phase="ready"]').wait_for()

    def route(self, route):
        path = route.request.url[len(ORIGIN) :]
        if path == "/api/new":
            data = route.request.post_data_json
            seed = data.get("seed", 91 if data.get("random") else 40)
            self.seeds.append(seed)
            self.session = Session(seed=seed, bot="tracker", logs=Path(self.logs.name))
            self.server.sessions[str(len(self.seeds))] = Match(
                self.session, self.session.state(), time.monotonic()
            )
            route.fulfill(
                json={
                    "id": str(len(self.seeds)),
                    "state": self.session.state(),
                    "localVoice": getattr(self, "use_system", False),
                    "cloudVoice": getattr(self, "use_cloud", False),
                }
            )
        elif path.startswith("/api/arena/") or path == "/api/view":
            data = route.request.post_data_json
            self.server.sessions[data["id"]].snapshot = self.session.state()
            route.fulfill(json=self.server.dispatch(path, data))
        elif path.startswith("/api/export/"):
            data = route.request.post_data_json
            self.server.sessions[data["id"]].snapshot = self.session.state()
            kind = path.split("/")[-1]
            route.fulfill(
                content_type="text/html" if kind == "html" else "video/mp4",
                body=self.server.export(kind, data),
            )
        elif path == "/api/announce":
            self.announcements.append(route.request.post_data_json)
            # Silent WAV fixture. No external service needed, even with a key in the shell.
            target = io.BytesIO()
            with wave.open(target, "wb") as wav:
                wav.setparams((1, 2, 24000, 0, "NONE", "uncompressed"))
                wav.writeframes(bytes(12000))
            route.fulfill(content_type="audio/wav", body=target.getvalue())
        elif path == "/api/cue":
            self.cue = route.request.post_data_json
            route.fulfill(content_type="audio/wav", body=voice_local.cue(self.cue))
        elif path == "/api/step":
            data = route.request.post_data_json
            action = data["action"]
            if action:
                self.actions.append(action)
            if not self.session.game.done and data["tick"] != self.session.state()["tick"]:
                self.errors.append("duplicate tick")
            state = self.session.step(action)
            route.fulfill(
                json=ui_text.localize_state(state, data["_lang"])
                if data.get("_lang", "zh-CN") != "zh-CN"
                else state
            )
        elif path == "/api/settings":
            route.fulfill(
                json=gui_storage.options(Path(self.logs.name), route.request.post_data_json)
            )
        elif path == "/api/history":
            route.fulfill(json=gui_storage.list_games(Path(self.logs.name)))
        elif path == "/api/replay":
            route.fulfill(
                json=gui_storage.read_game(
                    Path(self.logs.name), route.request.post_data_json["name"]
                )
            )
        elif path == "/api/course":
            route.fulfill(json=self.session.course(tuple(route.request.post_data_json["to"])))
        elif path == "/api/close":
            route.fulfill(json={})
        else:
            asset = ASSETS / (path.strip("/") or "index.html")
            if asset.is_file():
                route.fulfill(path=str(asset))
            else:
                route.fulfill(status=404)

    def tearDown(self):
        self.assertFalse(self.errors)

    def snap(self, name):
        if folder := os.getenv("GUI_SCREENSHOTS"):
            self.page.wait_for_timeout(100)
            self.page.screenshot(path=str(Path(folder) / (name + ".png")))

    def point(self, x, y):
        box = self.page.locator("#sea").bounding_box()
        return box["x"] + (x + 0.5) * box["width"] / 21, box["y"] + (y + 0.5) * box["height"] / 21

    def phase(self, phase):
        self.page.locator(f'body[data-phase="{phase}"]').wait_for()

    def test_passive_area(self):
        p = self.page
        p.keyboard.press("Enter")
        p.wait_for_function("document.querySelector('#intelLabel').innerText.includes('045°')")
        self.assertTrue(p.locator("#intelLabel").is_visible())
        self.assertEqual(p.locator("#estimate").get_attribute("aria-pressed"), "true")
        self.snap("hearing")
        p.keyboard.press("x")
        self.assertFalse(p.locator("#intelLabel").is_visible())
        p.keyboard.press("h")
        p.locator(".subGuide").wait_for()
        self.snap("manual")

    def test_fleet_spectator_and_player(self):
        p = self.page
        p.locator("#fleet").click()
        p.locator('[data-mode="ctf"]').click()
        p.locator("#fleetCount").select_option("3")
        p.locator("#pilots select").first.select_option("runner")
        self.snap("fleet-setup")
        p.locator("#launchFleet").click()
        p.locator("#fleetSpeed").select_option("3")
        p.locator("#fleetTheme").select_option("1")
        self.assertEqual(p.locator("#fleetMusic").get_attribute("aria-pressed"), "true")
        p.wait_for_function("document.querySelector('#fleetTime').textContent==='04:56'")
        p.locator("#fleetPause").click()
        self.snap("fleet-ctf")
        self.assertEqual(p.locator(".fleetTeam").count(), 2)
        self.assertEqual(p.locator("#mineKey b").all_text_contents(), ["接触雷", "感应雷", "雷库"])
        self.assertTrue(
            p.locator("#mineKey img").evaluate_all(
                "(a) => a.length===3 && new Set(a.map(i=>i.src)).size===3 && a.every(i=>i.naturalWidth>0)"
            )
        )
        self.assertEqual(p.locator("[data-cmd]").count(), 0)
        p.locator("#backFleet").click()
        p.locator("#fleetHuman").select_option("1")
        p.locator("#launchFleet").click()
        p.locator("#fleetStatus").wait_for()
        self.assertIn("0/3", p.locator("#fleetStatus").text_content())
        self.assertTrue(p.locator('[data-cmd="lay"]').is_disabled())
        p.locator("button[data-cmd=ping]").click()
        box = p.locator("#arena canvas").bounding_box()
        p.mouse.click(box["x"] + box["width"] * 0.53, box["y"] + box["height"] * 0.51)
        p.wait_for_function("document.querySelector('#fleetEvents').innerText.includes('声呐')")
        self.snap("fleet-player")
        p.locator("#fleetClose").click()
        self.phase("ready")

    def test_lineup_lock_and_bot_film_download(self):
        p = self.page
        p.locator("#fleet").click()
        p.locator('[data-mode="ctf"]').click()

        def seat(n):
            return p.locator(f'[data-seat="{n}"]')

        self.assertEqual(p.locator(".fleetGroup").count(), 2)
        self.assertEqual((seat(2).input_value(), seat(3).input_value()), ("escort", "intercept"))
        p.locator("#swapTeams").click()
        self.assertEqual((seat(2).input_value(), seat(3).input_value()), ("intercept", "escort"))
        p.locator("#fleetCount").select_option("5")
        p.locator("#mirror").check()
        self.assertEqual(p.locator("#fleetCount").input_value(), "5")
        self.assertEqual(p.locator("#pilots select").count(), 10)
        p.locator("#fleetCount").select_option("3")
        seat(3).select_option("scout")
        self.assertEqual(seat(2).input_value(), "scout")
        p.locator("#reroll").click()
        for i in (0, 2, 4):
            self.assertEqual(seat(i).input_value(), seat(i + 1).input_value())
        p.locator("#mirror").uncheck()
        seat(3).select_option("defender")
        seat(2).select_option("escort")
        self.assertEqual(seat(3).input_value(), "defender")
        p.locator("#mirror").check()
        for i, role in enumerate(["runner", "escort", "minelayer"]):
            seat(i * 2).select_option(role)
        p.locator("#randomBattle").uncheck()
        p.locator("#battleSeed").fill("9")
        self.snap("fleet-locked")
        p.locator("#launchFleet").click()
        p.locator("#fleetPause").click()
        self.assertIn("对局 9", p.locator("#fleetHint").inner_text())
        self.assertEqual(p.locator(".fleetBoat").count(), 6)
        self.assertIn("6/6", p.locator("#fleetLive").inner_text())
        self.assertEqual(p.locator(".afloat").all_text_contents(), ["3/3", "3/3"])
        self.assertNotIn("意图未知", p.locator("#fleetRoster").inner_text())
        game = self.server.sessions["1"].arena
        tick = game.tick
        game.limit = tick + 4

        def encode(data, path, **preferences):
            self.assertTrue(data["frames"][-1]["done"])
            self.assertEqual(data["battleSeed"], 9)
            path.write_bytes(b"export")

        with patch("submarine.movie.render_fleet", side_effect=encode):
            with p.expect_download() as download:
                p.locator("#fleetExport").click()
            self.assertEqual(download.value.suggested_filename, "Submarine-ctf-40-9.mp4")
            self.assertEqual(download.value.path().read_bytes(), b"export")
        self.assertEqual(game.tick, tick)
        p.locator("#backFleet").click()
        p.locator('[data-mode="tdm"]').click()
        p.locator("#fleetTeams").select_option("5")
        self.assertEqual(p.locator("#fleetCount").input_value(), "2")
        seat(9).select_option("scout")
        self.assertEqual([seat(i).input_value() for i in range(5, 10)], ["scout"] * 5)
        p.locator("#launchFleet").click()
        p.locator("#fleetPause").click()
        self.assertEqual(p.locator(".fleetTeam").count(), 5)
        self.assertEqual(p.locator(".fleetBoat").count(), 10)
        self.snap("fleet-five")
        p.locator("#fleetClose").click()

    def test_team_size_is_independent_of_strategy_lock_and_solo_count(self):
        p = self.page
        p.locator("#fleet").click()
        count = p.locator("#fleetCount")
        self.assertTrue(count.is_disabled())
        p.locator('[data-mode="ffa"]').click()
        count.select_option("7")
        self.assertEqual(p.locator("#pilots select").count(), 7)
        p.locator('[data-mode="tdm"]').click()
        self.assertEqual(count.input_value(), "3")
        self.assertIn("每队", p.locator("#fleetCountLabel").inner_text())
        p.locator("#fleetHuman").select_option("1")
        p.locator("#fleetSeat").select_option("3")
        p.locator('[data-seat="2"]').select_option("scout")
        p.locator("#fleetTeams").select_option("3")
        self.assertEqual(count.input_value(), "3")
        self.assertEqual(p.locator("#fleetSeat").input_value(), "4")
        self.assertEqual(p.locator('[data-seat="3"]').input_value(), "scout")
        self.assertIn("共 9 艘", p.locator("#fleetTotal").inner_text())
        self.assertEqual(p.locator("#fleetSeat option").count(), 9)
        self.assertEqual(p.locator("#fleetCount option").count(), 3)
        self.snap("fleet-teams")
        p.locator("#launchFleet").click()
        p.locator("#fleetPause").click()
        self.assertEqual(p.locator(".afloat").all_text_contents(), ["3/3"] * 3)
        self.assertIn("B05", p.locator("#fleetStatus").inner_text())
        p.locator("#backFleet").click()
        p.locator('[data-mode="ffa"]').click()
        self.assertEqual(count.input_value(), "7")
        self.assertTrue(p.locator("#fleetTotal").is_hidden())
        p.locator('[data-mode="ctf"]').click()
        self.assertEqual(count.input_value(), "3")
        self.assertEqual(p.locator("#fleetSeat option").count(), 6)
        p.locator("#fleetClose").click()

    def test_automatic_depot_and_targeted_placement(self):
        p = self.page
        p.locator("#fleet").click()
        p.locator('[data-mode="ctf"]').click()
        p.locator("#fleetCount").select_option("1")
        p.locator("#fleetHuman").select_option("1")
        self.assertTrue(p.locator("#mirror").is_disabled())
        with patch("submarine.arena_ai.decide", return_value=None):
            p.locator("#launchFleet").click()
            p.locator("#fleetStatus").wait_for()
            self.assertFalse(p.locator("#fleetExport").is_visible())
            self.assertIn("意图未知", p.locator("#fleetRoster").inner_text())
            p.locator("#fleetSpeed").select_option("2")
            p.keyboard.press("g")
            p.wait_for_function(
                "document.querySelector('#fleetStatus').innerText.includes('装雷中')"
            )
            self.snap("fleet-dock")
            p.keyboard.press("s")
            p.wait_for_function(
                "document.querySelector('#fleetEvents').innerText.includes('装雷中断')"
            )
            self.assertTrue(p.locator('[data-cmd="lay"]').is_disabled())
            p.keyboard.press("g")
            p.wait_for_function(
                "!document.querySelector('[data-cmd=deploy]').disabled", timeout=9500
            )
            p.locator('[data-cmd="deploy"]').click()
            box = p.locator("#arena canvas").bounding_box()
            x, y = box["x"] + box["width"] * 7.5 / 21, box["y"] + box["height"] / 2
            p.mouse.move(x, y)
            self.snap("fleet-mine-preview")
            p.mouse.click(x, y)
            p.wait_for_function(
                "document.querySelector('#fleetStatus').innerText.includes('已布 1/3')"
            )
            self.assertEqual(self.server.sessions["1"].arena.mines[(7, 10)], 0)
            self.snap("fleet-mine")
        p.locator("#fleetClose").click()

    def test_team_command_and_private_map(self):
        p = self.page
        p.locator("#fleet").click()
        p.locator('[data-mode="ctf"]').click()
        p.locator("#fleetHuman").select_option("1")
        self.assertTrue(p.locator("#sharedMap").is_checked())
        p.locator("#fleetSeat").select_option("3")
        p.locator("#sharedMap").uncheck()
        p.locator("#allyDelay").select_option("6")
        self.snap("fleet-captain-setup")
        p.locator("#launchFleet").click()
        p.locator("#fleetCommand").wait_for()
        self.assertIn("B04", p.locator("#fleetStatus").inner_text())
        self.assertIn("O11", p.locator("#fleetStatus").inner_text())
        self.assertEqual(p.locator("#fleetSpeed").input_value(), "1")
        self.assertEqual(p.locator("[data-ally]").count(), 2)
        p.locator("#fleetSpeed").select_option("2")
        p.keyboard.press("1")
        p.wait_for_function("document.querySelector('#fleetEvents').innerText.includes('进攻')")
        p.locator("[data-team-order=defend]").click()
        p.wait_for_function("document.querySelector('#fleetEvents').innerText.includes('防守')")
        p.locator("[data-team-order=split]").click()
        p.wait_for_function("document.querySelector('#fleetEvents').innerText.includes('护我追旗')")
        self.assertEqual(
            sorted(p.locator("[data-ally]").evaluate_all("a=>a.map(x=>x.value)")),
            ["escort", "recover"],
        )
        self.assertEqual(p.locator(".fleetBoat").filter(has_text="位置报告").count(), 2)
        self.assertIn("1.5s", p.locator("#fleetRoster").inner_text())
        p.locator("#fleetPause").click()
        p.locator("#fleetSpeed").select_option("0.5")
        p.wait_for_timeout(150)
        stopped = self.server.sessions["1"].arena.tick
        p.wait_for_timeout(600)
        self.assertEqual(stopped, self.server.sessions["1"].arena.tick)
        p.locator("#fleetPause").click()
        p.keyboard.press("p")
        rect = p.locator("#arena canvas").bounding_box()
        p.mouse.move(rect["x"] + rect["width"] * 0.6, rect["y"] + rect["height"] * 0.51)
        self.snap("fleet-commander")
        p.locator("[data-ally='1']").select_option("defend")
        p.wait_for_function(
            "document.querySelector('#fleetEvents').innerText.includes('B02 · 防守')"
        )
        p.keyboard.press("0")
        p.wait_for_function("document.querySelector('#fleetEvents').innerText.includes('自主')")
        p.locator("#backFleet").click()
        p.locator('[data-mode="tdm"]').click()
        p.locator("#sharedMap").check()
        p.locator("#launchFleet").click()
        p.locator("[data-team-order=defend]").click()
        self.assertFalse(p.locator("[data-team-order=split]").count())
        p.wait_for_function("document.querySelector('#fleetEvents').innerText.includes('防守')")
        self.assertNotIn("位置报告", p.locator("#fleetRoster").inner_text())
        self.snap("fleet-defend")
        p.locator("#fleetClose").click()

    def test_team_help_and_localised_seats(self):
        p = self.page
        for lang, label, term in [
            ("british", "Share team map", "Guard + chase"),
            ("cantonese", "全隊共享地圖", "護我追旗"),
            ("mandarin", "全队共享地图", "护我追旗"),
        ]:
            p.locator("#settings").click()
            p.locator("#language").select_option(lang)
            p.locator("#apply").click()
            self.phase("ready")
            p.locator("#help").click()
            self.assertIn(term, p.locator(".subGuide").inner_text())
            p.keyboard.press("Escape")
            self.phase("ready")
            p.locator("#fleet").click()
            p.locator('[data-mode="ctf"]').click()
            p.locator("#fleetHuman").select_option("1")
            self.assertIn(label, p.locator("#visionSetup").inner_text())
            p.locator("#fleetCount").select_option("3")
            p.locator("#fleetSeat").select_option("5")
            p.locator("#fleetCount").select_option("2")
            self.assertEqual(p.locator("#fleetSeat").input_value(), "0")
            p.locator('[data-mode="duel"]').click()
            self.assertFalse(p.locator("#visionSetup").is_visible())
            p.locator("#fleetClose").click()
            self.phase("ready")

    def test_about_localisation_and_return_to_play(self):
        p = self.page
        about = p.locator("#aboutButton")
        dialog = p.locator("#dialog[data-view=about]")
        for lang, label in [("mandarin", "关于"), ("cantonese", "關於"), ("british", "About")]:
            p.locator("#settings").click()
            p.locator("#language").select_option(lang)
            p.locator("#apply").click()
            self.phase("ready")
            about.click()
            dialog.wait_for()
            self.assertEqual(dialog.locator("h2").inner_text(), label + " Submarine")
            self.assertIn("5.2", dialog.inner_text())
            self.assertIn("Wei Wang", dialog.inner_text())
            self.assertIn("Codex", dialog.inner_text())
            self.assertEqual(
                dialog.locator("a").get_attribute("href"),
                "https://github.com/DBWangWei/weiw-submarine",
            )
            p.wait_for_function("document.querySelector('.aboutPage img').naturalWidth>0")
            self.snap("about-" + lang)
            p.keyboard.press("Escape")
            self.phase("ready")
            self.assertTrue(about.evaluate("b=>b===document.activeElement"))
        p.locator("#start").click()
        self.phase("running")
        p.set_viewport_size({"width": 390, "height": 844})
        about.click()
        self.phase("paused")
        self.assertTrue(dialog.evaluate("d=>d.scrollWidth<=d.clientWidth"))
        self.snap("about-mobile")
        p.locator("#dismiss").click()
        self.phase("running")

    def test_toolbar_fits_at_responsive_breakpoints(self):
        p = self.page
        for lang in ("mandarin", "british", "cantonese"):
            p.locator("#settings").click()
            p.locator("#language").select_option(lang)
            p.locator("#apply").click()
            self.phase("ready")
            for width in (320, 390, 451, 476, 511, 751, 981, 1151, 1221, 1291, 1311, 1440):
                p.set_viewport_size({"width": width, "height": 900})
                clipped = p.evaluate("""() => {
                    const bar = document.querySelector('.bar').getBoundingClientRect();
                    return ['.brand','.sector','.time', '#fleet','#history','#settings',
                            '#mute','#help','#aboutButton','#start'].filter(k => {
                      const el = document.querySelector(k), rect = el.getBoundingClientRect();
                      return rect.width && (rect.x < 0 || rect.right > innerWidth + 1 ||
                        rect.bottom > bar.bottom + 2 || el.scrollWidth > el.clientWidth + 3 ||
                        (k === '.sector' && rect.height > 38));
                    });
                }""")
                self.assertFalse(clipped, (width, lang, clipped))

    def test_player_speed(self):
        p = self.page
        self.assertEqual(p.locator("#gameSpeed").input_value(), "1")
        p.locator("#gameSpeed").select_option("0.25")
        p.keyboard.press("Enter")
        self.phase("running")
        p.wait_for_timeout(600)
        start = self.session.game.tick
        self.assertLessEqual(start, 1)
        p.locator("#gameSpeed").select_option("4")
        p.wait_for_timeout(700)
        self.assertGreaterEqual(self.session.game.tick - start, 5)

    def test_language_and_audio(self):
        p = self.page
        for lang, voice in [
            ("cantonese", "cantonese"),
            ("british", "stokie"),
            ("indian", "indian"),
            ("mandarin", "xiaohe"),
        ]:
            p.locator("#settings").click()
            p.locator("#language").select_option(lang)
            self.assertEqual(p.locator("#voice").input_value(), voice)
            p.locator("#music").check()
            p.locator("#theme").select_option("pearl")
            p.locator("#apply").click()
            self.phase("ready")
            self.snap("locale-" + lang)
        p.keyboard.press("Enter")
        self.phase("running")
        p.wait_for_timeout(500)
        p.keyboard.press("Escape")
        self.phase("paused")

    def test_responsive(self):
        p = self.page
        for w, h in [(1440, 900), (1280, 720), (1024, 768), (1512, 982), (390, 844)]:
            p.set_viewport_size({"width": w, "height": h})
            p.wait_for_timeout(200)
            self.snap("ready" + str(w))
            self.assertLessEqual(p.evaluate("document.documentElement.scrollWidth"), w + 1)
            box = p.locator("#sea").bounding_box()
            self.assertAlmostEqual(box["width"], box["height"], delta=1)
            if w >= 1024:
                self.assertGreater(box["width"], min(520, h - 180))
                for selector in ("#sea", "#commands", "#legend"):
                    box = p.locator(selector).bounding_box()
                    self.assertLessEqual(box["height"] + box["y"], h + 1)

    def test_duel(self):
        p = self.page
        p.mouse.move(*self.point(14, 9))
        p.keyboard.press("Space")
        self.phase("running")
        p.locator(".echo").first.wait_for()
        self.assertEqual(p.locator(".echo").count(), 2)
        self.assertEqual(self.actions[0], {"kind": "ping", "angle": 90})
        self.snap("scan")
        p.mouse.click(*self.point(4, 4), button="right")
        self.assertEqual(p.locator("#flagCount").text_content(), "1")
        p.mouse.click(*self.point(4, 4), button="right")
        self.assertEqual(p.locator("#flagCount").text_content(), "0")
        p.locator('[data-order="fire"]').click()
        p.mouse.move(*self.point(14, 9))
        self.snap("attack")
        p.mouse.click(*self.point(14, 9))
        p.wait_for_timeout(380)
        self.assertIn({"kind": "fire", "angle": 90, "to": [14, 9]}, self.actions)
        p.mouse.click(*self.point(6, 11))
        p.wait_for_timeout(800)
        self.assertTrue(self.session.state()["route"])
        self.snap("cruise")
        p.keyboard.press("s")
        p.wait_for_timeout(400)
        self.assertFalse(self.session.state()["route"])
        p.keyboard.press("Escape")
        self.phase("paused")
        p.wait_for_timeout(200)
        tick = self.session.state()["tick"]
        p.wait_for_timeout(400)
        self.assertEqual(tick, self.session.state()["tick"])
        self.snap("pause")
        p.keyboard.press("Escape")
        self.phase("running")
        p.locator('[data-order="surface"]').click()
        p.wait_for_timeout(400)
        self.assertGreater(self.session.state()["refill"], 0)
        p.locator("#mute").click()
        self.assertEqual(p.locator("#mute").get_attribute("aria-pressed"), "true")

    def test_new_controls(self):
        p = self.page
        p.locator("#settings").click()
        p.locator("#threshold").select_option("5")
        p.locator("#fixes").select_option("3")
        p.locator("#guided").uncheck()
        self.snap("settings")
        p.locator("#apply").click()
        self.phase("ready")
        p.keyboard.press("a")
        p.mouse.move(*self.point(6, 4))
        self.assertIn("直航", p.locator("#confirmShot").inner_text())
        p.keyboard.press("Escape")
        p.keyboard.press("g")
        p.keyboard.press("Escape")
        p.locator("#settings").click()
        self.assertEqual(p.locator("#threshold").input_value(), "5")
        self.assertEqual(p.locator("#fixes").input_value(), "3")
        p.locator("#guided").check()
        p.locator("#apply").click()
        self.phase("ready")
        p.keyboard.press("a")
        p.mouse.move(*self.point(6, 4))
        p.wait_for_function("document.querySelector('#confirmShot').textContent.includes('G5')")
        self.snap("guided")
        p.mouse.click(*self.point(6, 4))
        p.wait_for_function("document.querySelector('#ammoText').textContent.includes('3/4')")
        self.assertIn([6, 4], self.session.state()["outgoing"][0]["path"])
        p.mouse.move(*self.point(14, 9))
        p.keyboard.press("Space")
        p.locator(".echo").first.wait_for()
        p.keyboard.press("x")
        self.assertEqual(p.locator("#estimate").get_attribute("aria-pressed"), "true")
        self.snap("estimate")

    def test_cloud_samples_and_english_gameplay(self):
        p = self.page
        self.use_cloud = True
        p.reload()
        self.phase("ready")
        p.locator("#settings").click()
        self.assertEqual(p.locator("#voice").input_value(), "vivi")
        for name in ("vivi", "stokie", "tobias"):
            p.locator("#voice").select_option(name)
            p.locator("#sample").click()
            p.wait_for_function(
                "document.querySelector('#voiceStatus').textContent.includes('试听成功')"
            )
            self.assertEqual(
                self.announcements[-1],
                {
                    "voice": name,
                    "rate": 1.55,
                    "id": str(len(self.seeds)),
                    "sample": True,
                    "text": "声呐就绪，向东扫描",
                },
            )
        self.snap("english")
        p.locator("#apply").click()
        self.phase("ready")
        with p.expect_request("**/api/announce"):
            p.keyboard.press("Space")
        p.locator(".echo").first.wait_for()
        self.assertFalse(self.announcements[-1]["sample"])
        self.assertEqual(self.announcements[-1]["voice"], "tobias")
        p.locator("#settings").click()
        self.assertEqual(p.locator("#voice").input_value(), "tobias")
        p.locator("#voice").select_option("local")
        p.locator("#sample").click()
        p.locator("#discard").click()
        self.phase("running")
        self.assertEqual(len(self.announcements), 4)

    def test_macos_voice_fallback(self):
        if not voice_local.available():
            self.skipTest("No macOS Mandarin voice")
        p = self.page
        self.use_system = True
        p.add_init_script("""Object.defineProperty(window,'SpeechSynthesisUtterance',{value:undefined,configurable:true});
            window.durations=[];
            const start=AudioBufferSourceNode.prototype.start;
            AudioBufferSourceNode.prototype.start=function(...args){
              window.durations.push(this.buffer.duration);
              this.disconnect();
              return start.call(this,...args)
            }""")
        p.reload()
        self.phase("ready")
        p.locator("#settings").click()
        p.locator("#sample").click()
        p.wait_for_function("window.durations.some(t=>t>0.4)")
        self.assertEqual(self.cue["text"], "声呐就绪，向东扫描")
        p.locator("#discard").click()
        p.keyboard.press("Space")
        self.phase("running")
        p.wait_for_function("window.durations.filter(t=>t>1.4).length>=2")
        self.assertEqual(self.cue, {"text": "两条回波，四枚水雷", "rate": 1.55})

    def test_low_battery_countdown_and_silence(self):
        p = self.page
        self.session.game.boats[0].power = 3
        p.mouse.click(*self.point(6, 13))
        p.wait_for_function("document.querySelector('#warning').textContent.includes('秒耗尽')")
        self.assertIn("3/32", p.locator("#warning").inner_text())
        self.snap("low")
        p.locator("#settings").click()
        p.locator("#threshold").select_option("0")
        p.locator("#apply").click()
        self.phase("running")
        self.assertFalse(p.locator("#warning").is_visible())
        p.keyboard.press("s")
        p.wait_for_timeout(450)
        self.assertFalse(self.session.state()["route"])

    def test_mouse_and_restart(self):
        p = self.page
        p.locator("#help").click()
        self.snap("help")
        p.keyboard.press("Escape")
        self.phase("ready")
        p.locator('[data-order="ping"]').click()
        p.mouse.click(*self.point(13, 9))
        p.locator(".echo").first.wait_for()
        p.locator(".echo").first.click()
        # A pointer crossing the ocean on the way to the confirmation must not turn the shot.
        p.mouse.move(*self.point(6, 18))
        self.assertIn("075°", p.locator("#confirmShot").inner_text())
        p.locator("#confirmShot").click()
        p.wait_for_timeout(450)
        self.assertEqual(self.actions[1], {"kind": "fire", "angle": 75})
        p.keyboard.press("Escape")
        self.phase("paused")
        p.locator("#rematch").click()
        self.phase("ready")
        self.assertEqual(self.seeds, [40, 40])
        p.keyboard.press("Enter")
        self.phase("running")
        p.keyboard.press("Escape")
        p.locator("#newmap").click()
        self.phase("ready")
        self.assertEqual(self.seeds, [40, 40, 91])

    def test_orders_and_automatic_end(self):
        p = self.page
        p.locator('[data-order="flag"]').click()
        p.mouse.click(*self.point(11, 8))
        self.assertEqual(p.locator("#flagCount").text_content(), "1")
        p.keyboard.press("m")
        p.mouse.click(*self.point(6, 11))
        p.keyboard.down("Shift")
        p.mouse.click(*self.point(8, 13))
        p.keyboard.up("Shift")
        p.wait_for_timeout(800)
        self.assertEqual(self.session.state()["waypoints"], [[6, 11], [8, 13]])
        p.keyboard.press("n")
        self.phase("paused")
        p.keyboard.press("n")
        self.phase("running")
        p.keyboard.press("ArrowLeft")
        p.keyboard.press("f")
        p.wait_for_timeout(500)
        self.assertEqual(self.actions[-1]["angle"] % 15, 0)
        # Skip to the last tick with the same full game and pilot. UI still handles
        # the real round result, review, file download and new-map command.
        while not self.session.game.done:
            self.session.step()
        self.phase("done")
        p.locator("#content summary").click()
        self.snap("debrief")
        p.locator("#playRound").click()
        p.locator("#film[open]").wait_for()
        with p.expect_download() as replay_download:
            p.locator("#saveHTML").click()
        src = replay_download.value.path().read_text(encoding="utf8")
        self.assertIn("data:audio/mpeg;base64,", src)
        self.assertNotIn("script src=", src)
        p.locator(".moment").last.click()
        p.locator("#filmPlay").click()
        p.wait_for_timeout(300)
        self.snap("playback")
        self.assertGreater(float(p.locator("#scrub").input_value()), 0)
        p.keyboard.press("Space")
        p.locator("#scrub").evaluate("(el)=>{el.value=el.max;el.dispatchEvent(new Event('input'))}")
        self.assertIn("重播", p.locator("#filmPlay").inner_text())
        p.keyboard.press("ArrowLeft")
        self.assertLess(float(p.locator("#scrub").input_value()), self.session.game.tick)
        p.locator(".moment").first.click()
        self.assertTrue(p.locator(".analysis p").inner_text())
        p.locator("#speed").select_option("4")
        p.keyboard.press("Escape")
        with p.expect_download() as download:
            p.locator("#content a").click()
        self.assertEqual(
            download.value.path().read_text(), self.session.state()["result"]["report"]
        )
        offline = self.browser.new_page()
        self.addCleanup(offline.close)
        offline.on("pageerror", lambda exc: self.errors.append(str(exc)))
        offline.set_default_timeout(4800)
        report = Path(self.logs.name) / "offline.html"
        report.write_text(
            offline_page(self.session.state()["result"]["playback"], 5), encoding="utf8"
        )
        offline.goto(report.as_uri())
        self.assertEqual(float(offline.locator("#scrub").input_value()), 20)
        offline.locator(".moment").last.click()
        offline.locator("#filmPlay").click()
        offline.wait_for_function("document.querySelector('#scrub').valueAsNumber>0")
        p.locator("#rematch").click()
        self.phase("ready")
        self.assertEqual(p.locator("#flagCount").text_content(), "0")
        p.locator("#history").click()
        p.locator(".stored").first.click()
        p.locator("#film[open]").wait_for()
        p.keyboard.press("Escape")
        p.locator("#film").wait_for(state="hidden")
        p.locator("#dialog[open]").wait_for()
        p.keyboard.press("Escape")
        self.phase("ready")


if __name__ == "__main__":
    unittest.main(verbosity=2)
