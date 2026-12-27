"""One local Submarine match per browser tab. The browser owns the 4 Hz clock."""

from __future__ import annotations

import argparse
import json
import secrets
import tempfile
import threading
import time
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import doubao, gui_storage, voice_local
from .announcer import Announcer
from .bots import STYLES
from .game import MODES, VARIANTS
from .policy import load_policy

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {
    "index.html": "text/html",
    **{k + ".js": "text/javascript" for k in ("lang", "guide", "reefs", "intents", "arena")},
    **{k + ".mp3": "audio/mpeg" for k in gui_storage.THEMES},
    "arena.css": "text/css",
    "hearing.png": "image/png",
    "submarine.svg": "image/svg+xml",
    "style.css": "text/css",
    "app.js": "text/javascript",
    "audio.js": "text/javascript",
    "map.js": "text/javascript",
    "voice.js": "text/javascript",
    "replay.js": "text/javascript",
    "bridge.css": "text/css",
    "film.css": "text/css",
}
IDLE = 30 * 60
CLOSE_GRACE = 90
MAX_SESSIONS = 12


class RequestError(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


@dataclass
class Match:
    game: object
    snapshot: dict
    updated: float
    last_action: dict | None = None
    arena: object = None
    recording: object = None


def valid_action(action, side):
    if action is None:
        return True
    if not isinstance(action, dict):
        return False
    kind = action.get("kind")
    if kind in ("surface", "stop"):
        return len(action) == 1
    if kind in ("ping", "fire"):
        angle = action.get("angle")
        targeted = kind == "fire" and "to" in action
        return (
            len(action) == 2 + int(targeted)
            and (not targeted or valid_action({"kind": "move", "to": action["to"]}, side))
            and type(angle) is int
            and 0 <= angle < 360
            and angle % (45 if kind == "ping" else 15) == 0
        )
    if kind == "move":
        point = action.get("to")
        return (
            not action.keys() - {"kind", "to", "queue"}
            and isinstance(action.get("queue", False), bool)
            and isinstance(point, list)
            and len(point) == 2
            and all(type(x) is int and 0 <= x < side for x in point)
        )
    return False


class GameServer(ThreadingHTTPServer):
    """Keep one atomic tick per request, even if the client retries over another socket."""

    def __init__(
        self,
        port=0,
        seed=40,
        bot="unknown",
        mode="ring",
        variant="both",
        *,
        assets=ROOT / "submarine" / "gui",
        logs=ROOT / "replays",
        factory=None,
    ):
        if factory is None:
            from .gui_session import Session

            factory = Session
        super().__init__(("127.0.0.1", port), Handler)
        self.origin = f"http://127.0.0.1:{self.server_port}"
        self.factory = factory
        self.seed = seed
        self.bot = bot
        self.settings = {"mode": mode, "variant": variant, "logs": logs}
        self.assets = assets
        self.logs = logs
        self.speech = Announcer()
        self.sessions = {}
        self.lock = threading.Lock()
        self.encoder = threading.Lock()
        self.last_activity = time.monotonic()
        self.lease = IDLE

    def server_close(self):
        if hasattr(self, "speech"):
            self.speech.close()
        super().server_close()

    def announce(self, body):
        session = body.get("id")
        with self.lock:
            if not isinstance(session, str) or session not in self.sessions:
                raise RequestError(403, "未找到对局")
        # Do not hold the referee lock while waiting for speech.
        return self.speech.render({k: v for k, v in body.items() if k != "id"})

    def expired(self, now=None):
        with self.lock:
            return (time.monotonic() if now is None else now) - self.last_activity >= self.lease

    def new_match(self, body, now):
        previous = body.get("previous", "")
        seed = body.get("seed", self.seed)
        if (
            body.keys() - {"previous", "random", "seed"}
            or not isinstance(previous, str)
            or type(seed) is not int
            or abs(seed) >= 2**53
            or ("random" in body and (body["random"] is not True or "seed" in body))
        ):
            raise RequestError(400, "海图设置无效")
        old = self.sessions.get(previous)
        bot = self.bot
        if body.get("random"):
            old_seed = old.snapshot["seed"] if old else self.seed
            seed = secrets.randbelow(1_000_000)
            if seed == old_seed:
                seed = (seed + 1) % 1_000_000
        elif old and seed == old.snapshot["seed"]:
            bot = old.game.bot
        game = self.factory(seed=seed, bot=bot, **self.settings)
        snapshot = game.state()
        self.sessions.pop(previous, None)
        if len(self.sessions) >= MAX_SESSIONS:
            oldest = min(self.sessions, key=lambda key: self.sessions[key].updated)
            del self.sessions[oldest]
        key = secrets.token_urlsafe(18)
        self.sessions[key] = Match(game, snapshot, now)
        return {
            "id": key,
            "state": snapshot,
            "localVoice": voice_local.available(),
            "cloudVoice": doubao.configured(),
        }

    def export(self, kind, body):
        """Export server-owned footage. Never accept raw playback, paths or HTML."""
        key = body.get("id")
        lang = body.get("lang", "zh-CN")
        theme = body.get("theme", "voyage")
        music = body.get("music", False)
        effects = body.get("effects", True)
        if (
            lang not in gui_storage.LANGUAGES.values()
            or theme not in gui_storage.THEMES
            or type(music) is not bool
            or type(effects) is not bool
            or kind not in ("html", "mp4", "fleet")
            or (kind == "fleet" and body.keys() - {"id", "lang", "music", "effects", "theme"})
            or not isinstance(key, str)
        ):
            raise RequestError(400, "无效的导出设置")
        with self.lock:
            if key not in self.sessions:
                raise RequestError(404, "对局已过期，请重新开局")
            match = self.sessions[key]
            match.updated = self.last_activity = time.monotonic()
            if kind == "fleet":
                if not match.recording or (match.arena.human and not match.arena.done):
                    raise RequestError(400, "参战时须等到终局才能导出全图")
                data = match.recording.snapshot(match.arena)
            else:
                data = match.snapshot.get("result", {}).get("playback")
        if body.get("name"):
            try:
                data = gui_storage.read_game(self.logs, body["name"])
            except (ValueError, OSError, TypeError, KeyError, IndexError) as e:
                raise RequestError(400, "回放不可用") from e
        if not data:
            raise RequestError(400, "仅可导出已结束的对局")
        from .ui_text import localize_playback

        if kind != "fleet":
            data = localize_playback(data, lang)
        if kind == "html":
            from tools.export_replay import page

            return page(data, lang=lang, theme=theme, music=music, effects=effects).encode("utf8")
        from . import movie

        if not self.encoder.acquire(blocking=False):
            raise RequestError(409, "正在导出，请稍后再试")
        try:
            with tempfile.TemporaryDirectory() as temp:
                target = Path(temp) / "submarine.mp4"
                render = movie.render
                if kind == "fleet":
                    from .fleet_recording import complete

                    data = complete(data)
                    render = movie.render_fleet
                render(data, target, music=theme if music else False, effects=effects, lang=lang)
                return target.read_bytes()
        except movie.MovieError as e:
            raise RequestError(422, str(e)) from e
        finally:
            self.encoder.release()

    def fleet(self, match, path, body):
        if path == "/api/arena/new":
            from .arena import HZ, Arena
            from .arena_ai import STYLES
            from .fleet_recording import FleetRecording

            seat = body.get("humanSeat", 0)
            shared = body.get("sharedMap", True)
            delay = body.get("allyDelayTicks", HZ)
            mirror = body.get("mirror", False)
            battle_seed = body.get("battleSeed")
            styles = body.get("styles")
            mode = body.get("mode")
            teams = body.get("teams")
            human = body.get("human")
            seed = body.get("seed")
            if (
                mode not in ("duel", "ffa", "tdm", "ctf")
                or not isinstance(styles, list)
                or not 2 <= len(styles) <= 10
                or not all(isinstance(i, str) and i in STYLES for i in styles)
                or type(seat) is not int
                or not 0 <= seat < len(styles)
                or (not human and seat != 0)
                or type(shared) is not bool
                or type(delay) is not int
                or not 0 <= delay <= 2 * HZ
                or type(mirror) is not bool
                or (
                    battle_seed is not None
                    and (type(battle_seed) is not int or not 0 <= battle_seed < 100_000_000)
                )
                or (mode == "duel" and len(styles) != 2)
                or type(teams) is not int
                or not 2 <= teams <= min(5, len(styles))
                or (mode == "ctf" and teams != 2)
                or type(human) is not bool
                or type(seed) is not int
                or abs(seed) >= 2**53
            ):
                raise RequestError(400, "无效的舰队设置")
            if mirror:
                # Seats are dealt round-robin, so each rank contains one seat per team.
                n = len(styles) if mode in ("duel", "ffa") else teams
                if (
                    human
                    or len(styles) % n
                    or any(s != styles[i - i % n] for i, s in enumerate(styles))
                ):
                    raise RequestError(400, "各队需要相同的战术编成")
            if battle_seed is None and not human:
                battle_seed = secrets.randbelow(100_000_000)
            match.arena = Arena(
                seed=seed,
                mode=mode,
                styles=styles,
                teams=teams,
                human=human,
                battle_seed=battle_seed,
                human_seat=seat,
                shared_map=shared,
                ally_delay_ticks=delay,
            )
            match.recording = FleetRecording(match.arena)
            return match.arena.state()
        game = match.arena
        if game is None or body.get("tick") != game.tick:
            raise RequestError(409, "舰队时钟已变化")
        action = body.get("action")
        from .arena import valid_action as arena_action

        valid = arena_action(action) and (action is None or game.human)
        team_order = body.get("teamOrder")
        if not valid or (team_order is not None and not game.valid_team_order(team_order)):
            raise RequestError(400, "无效指令")
        state = game.step(action, team_order=team_order)
        match.recording.append(game.view(None) if game.human else state)
        return state

    def dispatch(self, path, body):
        if path in ("/api/new", "/api/step", "/api/replay", "/api/view") and "_lang" in body:
            from .ui_text import localize_playback, localize_state, translate

            data = dict(body)
            lang = data.pop("_lang")
            if lang not in gui_storage.LANGUAGES.values():
                raise RequestError(400, "语言选项无效")
            result = self._dispatch(path, data)
            if path == "/api/replay":
                return result if lang == "zh-CN" else localize_playback(result, lang)
            raw = result["state"] if path == "/api/new" else result
            state = dict(raw) if lang == "zh-CN" else localize_state(raw, lang)
            # Keep the readable log in the chosen language even across mid-match changes.
            if raw.get("messages"):
                state["logVariants"] = [
                    {"en": translate(m, "en"), "zh-HK": translate(m, "zh-HK")}
                    for m in raw["messages"]
                ]
            if lang != "zh-CN" and state.get("result", {}).get("playback"):
                state["result"]["playback"] = localize_playback(state["result"]["playback"], lang)
            return dict(result, state=state) if path == "/api/new" else state
        return self._dispatch(path, body)

    def _dispatch(self, path, body):
        with self.lock:
            now = time.monotonic()
            for key, match in list(self.sessions.items()):
                if now - match.updated >= IDLE:
                    del self.sessions[key]
            key = body.get("id")
            if path == "/api/new":
                result = self.new_match(body, now)
            elif path in ("/api/settings", "/api/history", "/api/replay"):
                try:
                    if path == "/api/settings":
                        result = gui_storage.options(self.logs, body)
                    elif path == "/api/history":
                        result = gui_storage.list_games(self.logs)
                    else:
                        result = gui_storage.read_game(self.logs, body.get("name"))
                except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
                    raise RequestError(400, "无法读取或保存。请检查设置或战报版本。") from exc
            elif not isinstance(key, str):
                raise RequestError(400, "缺少对局编号")
            elif path == "/api/close":
                self.sessions.pop(key, None)
                result = {"closed": True}
            elif path in ("/api/arena/new", "/api/arena/step", "/api/view"):
                match = self.sessions.get(key)
                if not match:
                    raise RequestError(404, "对局已过期，请重新开局")
                match.updated = now
                result = match.snapshot if path == "/api/view" else self.fleet(match, path, body)
            elif path == "/api/course":
                match = self.sessions.get(key)
                if not match or not valid_action(
                    {"kind": "move", "to": body.get("to")}, match.snapshot["side"]
                ):
                    raise RequestError(400, "无效的鱼雷目标")
                result = match.game.course(tuple(body["to"]))
                match.updated = now
            else:
                match = self.sessions.get(key)
                if not match:
                    raise RequestError(404, "对局已过期，请重新开局")
                tick, action = body.get("tick"), body.get("action")
                if (
                    body.keys() != {"tick", "action", "id"}
                    or type(tick) is not int
                    or tick < 0
                    or not valid_action(action, match.snapshot["side"])
                ):
                    raise RequestError(400, "指令或时钟无效")
                current = match.snapshot["tick"]
                if tick == current and not match.snapshot["done"]:
                    match.snapshot = match.game.step(action)
                    match.last_action = action
                elif tick != current and not (tick == current - 1 and action == match.last_action):
                    raise RequestError(409, "对局时钟已变化，请重新开局")
                match.updated = now
                result = match.snapshot
            self.last_activity = now
            self.lease = IDLE if self.sessions else CLOSE_GRACE
            return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, data, content_type="application/json"):
        if content_type == "application/json":
            data = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf8")
        self.send_response(status)
        self.send_header(
            "Content-Type",
            content_type
            if content_type.startswith(("audio/", "video/", "image/"))
            else content_type + "; charset=utf-8",
        )
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        path = self.path.partition("?")[0]
        name = "index.html" if path == "/" else path.removeprefix("/")
        if name in ASSETS:
            try:
                data = (self.server.assets / name).read_bytes()
            except OSError:
                pass
            else:
                return self.send(200, data, ASSETS[name])
        self.send(404, {"error": "未找到资源"})

    def do_POST(self):
        origin = self.server.origin
        if (
            "http://" + self.headers.get("Host", "") != origin
            or self.headers.get("Origin", origin) != origin
        ):
            return self.send(403, {"error": "仅限本机游戏页面"})
        if self.path not in (
            "/api/new",
            "/api/arena/new",
            "/api/arena/step",
            "/api/view",
            "/api/export/html",
            "/api/export/mp4",
            "/api/export/fleet",
            "/api/step",
            "/api/close",
            "/api/settings",
            "/api/history",
            "/api/replay",
            "/api/course",
            "/api/cue",
            "/api/announce",
        ):
            return self.send(404, {"error": "未知请求"})
        if self.headers.get_content_type() != "application/json":
            return self.send(415, {"error": "只接受 JSON 指令"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise RequestError(400, "指令长度无效")
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise RequestError(400, "指令格式无效")
            if self.path.startswith("/api/export/"):
                kind = self.path.rsplit("/", 1)[-1]
                return self.send(
                    200,
                    self.server.export(kind, body),
                    "text/html" if kind == "html" else "video/mp4",
                )
            if self.path == "/api/announce":
                if self.headers.get("Origin") != origin:
                    return self.send(403, {"error": "仅限本机游戏页面"})
                answer = self.server.announce(body)
                if isinstance(answer, bytes):
                    return self.send(200, answer, "audio/wav")
                return self.send(200, answer)
            if self.path == "/api/cue":
                return self.send(200, voice_local.cue(body), "audio/wav")
            response = self.server.dispatch(self.path, body)
        except RequestError as exc:
            return self.send(exc.status, {"error": str(exc)})
        except (ValueError, RecursionError):
            return self.send(400, {"error": "指令格式无效"})
        self.send(200, response)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Submarine 潜艇 · 本地图形版")
    parser.add_argument("--port", type=int, default=0, help="监听端口，默认自动分配")
    parser.add_argument("--no-open", action="store_true", help="只打印地址，不打开浏览器")
    parser.add_argument("--seed", type=int, default=40, help="初始海图，默认 40")
    parser.add_argument("--mode", choices=MODES, default="ring")
    parser.add_argument("--variant", choices=VARIANTS, default="both")
    rivals = parser.add_mutually_exclusive_group()
    rivals.add_argument("--policy", help="对手的手写策略 JSON")
    rivals.add_argument("--bot", choices=("unknown", "drift", *STYLES), default="unknown")
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("端口应在 0–65535 之间")
    if abs(args.seed) >= 2**53:
        parser.error("海图编号超出浏览器整数精度")
    if args.policy:
        try:
            args.bot = load_policy(args.policy)
        except ValueError as exc:
            parser.error(str(exc))
    return args


def main():
    args = parse_args()
    try:
        server = GameServer(args.port, args.seed, args.bot, args.mode, args.variant)
    except OSError as exc:
        raise SystemExit(f"本地游戏启动失败，{exc}") from exc
    with server:
        print(f"Submarine 潜艇   {server.origin}/", flush=True)
        print("游戏时请保留此窗口。按 Ctrl+C 结束，关闭游戏页后约 90 秒自动退出。", flush=True)
        try:
            if not args.no_open:
                webbrowser.open_new_tab(server.origin + "/")
            server.timeout = 1
            while not server.expired():
                server.handle_request()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
