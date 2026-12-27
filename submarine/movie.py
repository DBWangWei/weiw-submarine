"""Encode finished duel and fleet films for phones. Never run a referee or a live session.

The game launcher only needs the standard library. The short-lived, offline renderer
uses a local Playwright Python, Chromium (or Chrome) and FFmpeg with x264/AAC.
"""

from __future__ import annotations

import base64
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

GUI = Path(__file__).resolve().parent / "gui"
FPS = 24
HOLD = 4


class MovieError(ValueError):
    """A safe, user-facing failure. Do not return browser paths or stderr to clients."""


def _ffmpeg():
    for candidate in ("ffmpeg", "/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        path = shutil.which(candidate)
        if path:
            return path
    raise MovieError("导出视频需要本机安装 FFmpeg（支持 H.264 和 AAC）。")


def _python():
    # The Finder launcher uses /usr/bin/python3 and may have a minimal PATH.
    candidates = [
        sys.executable,
        shutil.which("python3"),
        shutil.which("/opt/homebrew/bin/python3"),
        shutil.which("/usr/local/bin/python3"),
    ]
    for root in (Path("/opt/anaconda3"), Path.home() / "miniconda3"):
        candidates.extend(root.glob("envs/*/bin/python3"))
    for path in dict.fromkeys(candidates):
        if not path:
            continue
        try:
            result = subprocess.run(
                [str(path), "-c", "from playwright.sync_api import sync_playwright"],
                stderr=subprocess.DEVNULL,
                check=False,
                stdout=subprocess.DEVNULL,
                timeout=5,
            )
            if result.returncode == 0:
                return str(path)
        except (OSError, subprocess.TimeoutExpired):
            continue
    raise MovieError("导出视频需要 Python Playwright。请安装 playwright 和 Chromium。")


def _soundtrack(music):
    if not music:
        return None
    slug = "voyage" if music is True else music
    if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9_-]{1,48}", slug):
        raise MovieError("无效的背景音乐。")
    track = GUI / f"{slug}.mp3"
    return track.name if track.is_file() and not track.is_symlink() else None


def _timing(data, *, fleet=False):
    if not (
        isinstance(data, dict)
        and data.get("side") == 21
        and data.get("version") == 1
        and type(data.get("duration")) is int
        and type(data.get("hz")) is int
        and data["hz"] == 4
        and 0 < data["duration"] <= 300 * data["hz"]
    ):
        raise MovieError("仅支持完整的 21×21 回放。")
    if fleet:
        _check_fleet(data)
    elif not (
        isinstance(data.get("starts"), list)
        and len(data["starts"]) == 2
        and isinstance(data.get("events"), list)
        and isinstance(data.get("moments"), list)
    ):
        raise MovieError("仅支持完整的 21×21 双艇回放。")
    # Keep short encounters legible and cap a full five-minute match at one minute.
    seconds = data["duration"] / data["hz"]
    speed = math.ceil(seconds / 56)
    return speed, math.ceil(seconds * FPS / speed)


def _check_fleet(data):
    # Require a contiguous, full spectator timeline so no lost frame is filled
    # by guessing a hidden boat's position or replaying a previous event.
    frames = data.get("frames")
    if (
        data.get("mode") not in ("duel", "ffa", "tdm", "ctf")
        or not isinstance(frames, list)
        or len(frames) != data["duration"] + 1
        or not isinstance(data.get("rocks"), (list, tuple))
    ):
        raise MovieError("舰队回放不完整。")
    count = None
    for tick, frame in enumerate(frames):
        if not isinstance(frame, dict) or frame.get("tick") != tick:
            raise MovieError("舰队回放缺少时间记录。")
        boats = frame.get("boats")
        if not isinstance(boats, list) or not 2 <= len(boats) <= 10:
            raise MovieError("舰队回放应包含 2 至 10 艘艇。")
        if count is None:
            count = len(boats)
        if len(boats) != count or any(
            not isinstance(b, dict) or b.get("id") != i or b.get("pos") is None
            for i, b in enumerate(boats)
        ):
            raise MovieError("导出需要每艘艇的完整回放。")
        events = frame.get("events")
        if not isinstance(events, list) or any(
            not isinstance(e, dict) or e.get("tick") != tick for e in events
        ):
            raise MovieError("舰队事件时间不匹配。")


def render(data, output: Path, *, music=False, effects=True, lang="zh-CN"):
    """Atomically write a 720×1280 fast-start MP4. Supply already localised replay data."""
    _render(data, output, music, effects, lang, fleet=False)


def render_fleet(data, output: Path, *, music=False, effects=True, lang="zh-CN"):
    """Encode a full Arena.view(None) timeline with events only on their actual tick."""
    _render(data, output, music, effects, lang, fleet=True)


def _render(data, output, music, effects, lang, *, fleet):
    speed, frames = _timing(data, fleet=fleet)
    ffmpeg = _ffmpeg()
    python = _python()
    output = Path(output).absolute()
    options = {
        "data": data,
        "fleet": fleet,
        "speed": speed,
        "frames": frames,
        "fps": FPS,
        "hold": HOLD,
        "music": _soundtrack(music),
        "effects": bool(effects),
        "lang": lang,
    }
    try:
        # Isolate Playwright's event loop and optional Python environment from the GUI
        # server, including callers already inside an asyncio event loop.
        with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
            job = subprocess.run(
                [python, str(Path(__file__).resolve()), ffmpeg, tmp],
                input=json.dumps(
                    options, ensure_ascii=False, allow_nan=False, separators=(",", ":")
                ).encode(),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=180,
            )
            if job.returncode:
                raise MovieError(
                    job.stdout.decode().strip() or "生成视频失败，请检查本机回放文件。"
                )
            (Path(tmp) / "film.mp4").replace(output)
    except subprocess.TimeoutExpired as exc:
        raise MovieError("视频生成超时，请稍后重试。") from exc
    except OSError as exc:
        raise MovieError("无法写入视频，请检查磁盘空间和目录权限。") from exc


def _track(page, folder, kind):
    # Keep browser transport messages bounded even on a busy ten-boat chart.
    # Each block ends on a base64 quartet, so it decodes independently.
    length = page.evaluate(
        "async kind => { window.track = await Movie[kind](); return window.track?.length || 0; }",
        kind,
    )
    if not length:
        return None
    path = folder / kind
    block = 512 * 1024
    with path.open("wb") as stream:
        for start in range(0, length, block):
            part = page.evaluate("([i,j]) => window.track.slice(i,j)", [start, start + block])
            stream.write(base64.b64decode(part))
    page.evaluate("() => { delete window.track; }")
    return path


def _encode(page, ffmpeg, folder, options):
    # The first hold frame is the exact last tick, including final impacts.
    total = options["frames"] + HOLD * FPS
    avc = _track(page, folder, "avc")
    args = [ffmpeg, "-nostdin", "-loglevel", "error"]
    if avc:
        args += ["-f", "h264", "-r", str(FPS)]
    else:
        args += ["-f", "image2pipe", "-framerate", str(FPS), "-vcodec", "mjpeg"]
    args += ["-i", str(avc) if avc else "pipe:0"]
    if options["effects"]:
        audio = _track(page, folder, "audio")
        args += ["-f", "s16le", "-ar", "48000", "-ac", "2", "-i", str(audio)]
    if options["music"]:
        args += ["-stream_loop", "-1", "-i", str(GUI / options["music"])]
        start = total / FPS - 1.5
        fade = f"volume=0.19,afade=t=in:d=0.6,afade=t=out:st={start}:d=1.5"
        if options["effects"]:
            args += [
                "-filter_complex",
                f"[2:a]{fade}[bg];[1:a][bg]amix=duration=first:normalize=0[mix]",
                "-map",
                "0:v",
                "-map",
                "[mix]",
            ]
        else:
            args += ["-af", fade]
    if options["effects"] or options["music"]:
        args += ["-c:a", "aac", "-b:a", "144k", "-ac", "2", "-ar", "48000"]
    if avc:
        # Annex B carries no packet timestamps. Use the frame clock used to schedule audio.
        period = f"1/({FPS}*TB)"
        args += ["-c:v", "copy", "-bsf:v", f"setts=pts=N*{period}:dts=N*{period}:duration={period}"]
    else:
        args += [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "17",
            "-vf",
            "scale=out_range=tv,format=yuv420p",
            "-color_range",
            "tv",
        ]
    args += ["-movflags", "+faststart", "-t", str(total / FPS), str(folder / "film.mp4")]
    message = "FFmpeg 编码失败，请确认本机支持 H.264 和 AAC。"
    try:
        with subprocess.Popen(args, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL) as encoder:
            if not avc:
                for i in range(0, options["frames"] + 1, 8):
                    for jpeg in page.evaluate("i => Movie.batch(i)", i):
                        frame = base64.b64decode(jpeg)
                        encoder.stdin.write(frame)
                for _ in range(HOLD * FPS - 1):
                    encoder.stdin.write(frame)
            encoder.stdin.close()
            if encoder.wait():
                raise MovieError(message)
    except BrokenPipeError as exc:
        raise MovieError(message) from exc


def _worker(ffmpeg, folder, options):
    from playwright.sync_api import Error, sync_playwright

    with sync_playwright() as driver:
        try:
            browser = driver.chromium.launch(headless=True)
        except Error:
            try:
                browser = driver.chromium.launch(channel="chrome", headless=True)
            except Error as exc:
                raise MovieError(
                    "请安装 Playwright Chromium 或本机 Google Chrome 后导出。"
                ) from exc
        with browser:
            page = browser.new_page(offline=True)
            # Local files give WebCodecs a secure origin without network access.
            html = folder / "film.html"
            html.write_text('<meta charset="utf-8"><dialog id="film"></dialog>', encoding="utf8")
            page.goto(html.as_uri())
            if (GUI / "lang.js").exists():
                page.add_script_tag(path=str(GUI / "lang.js"))
                page.evaluate("lang => SubLang.set(lang)", options["lang"])
            if (GUI / "reefs.js").exists():
                page.add_script_tag(path=str(GUI / "reefs.js"))
            for name in ("map.js", "audio.js", "replay.js", "movie.js"):
                page.add_script_tag(path=str(GUI / name))
            if options.get("fleet"):
                for name in ("intents.js", "fleet_movie.js"):
                    page.add_script_tag(path=str(GUI / name))
            # Large ten-boat timelines contain hundreds of thousands of tiny
            # arrays. Send a single JSON string across the browser boundary.
            page.evaluate(
                "s => Movie.prepare(JSON.parse(s))",
                json.dumps(options, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
            )
            _encode(page, ffmpeg, folder, options)


if __name__ == "__main__":
    try:
        _worker(sys.argv[1], Path(sys.argv[2]), json.load(sys.stdin.buffer))
    except MovieError as error:
        print(str(error))
        sys.exit(1)
