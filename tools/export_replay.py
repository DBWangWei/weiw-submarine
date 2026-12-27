"""Save an offline, interactive chart without requiring a running game server."""

import argparse
import base64
import json
import math
from pathlib import Path

from submarine.gui_storage import LANGUAGES, NAME, THEMES, read_game
from submarine.playback import parse
from submarine.ui_text import localize_playback

GUI = Path(__file__).resolve().parents[1] / "submarine" / "gui"


def page(recording, seconds=0, *, lang="zh-CN", theme="voyage", music=False, effects=True):
    def asset(name):
        return (GUI / name).read_text(encoding="utf8")

    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("起点需为非负秒数")
    if lang not in LANGUAGES.values() or theme not in THEMES:
        raise ValueError("无效的回放设置")
    track = base64.b64encode((GUI / (theme + ".mp3")).read_bytes()).decode("ascii")
    options = json.dumps(
        {
            "inline": True,
            "start": round(seconds * recording["hz"]),
            "music": music,
            "effects": effects,
            "theme": theme,
        }
    )
    data = json.dumps(recording, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return f"""<!doctype html><html lang="{lang}">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Submarine · 双艇回放</title>
<style>{asset("film.css")}
{asset("offline.css")}</style>
<dialog id="film" aria-label="双艇回放"></dialog>
<script>{asset("lang.js")}</script>
<script>SubLang.set("{lang}");window.SubMusic="data:audio/mpeg;base64,{track}";</script>
<script>{asset("audio.js")}</script>
<script>{asset("reefs.js")}</script>
<script>{asset("map.js")}</script>
<script>{asset("replay.js")}</script>
<script>ReplayFilm.open({data},{options});</script></html>
"""


def main():
    parser = argparse.ArgumentParser(description="将战报导出为单文件双艇回放")
    parser.add_argument("record", type=Path, help="本机生成的 .md 或 .json 回放")
    parser.add_argument("--lang", choices=sorted(set(LANGUAGES.values())), default="zh-CN")
    parser.add_argument("--music", choices=THEMES, help="开启配乐并指定舰队")
    parser.add_argument("--no-effects", action="store_true", help="关闭战术音效")
    parser.add_argument("--start", type=float, default=0, help="初始时间（秒）")
    parser.add_argument("--out", type=Path, help="输出路径。默认在战报旁生成同名 .html")
    args = parser.parse_args()
    try:
        text = args.record.read_text(encoding="utf8")
        data = json.loads(text) if args.record.suffix == ".json" else parse(text)
        out = args.out or args.record.with_suffix(".html")
        if (
            args.record.suffix == ".json"
            and NAME.fullmatch(args.record.with_suffix(".md").name)
            and args.record.with_suffix(".md").exists()
        ):
            data = read_game(args.record.parent, args.record.with_suffix(".md").name)
        html = page(
            localize_playback(data, args.lang),
            args.start,
            lang=args.lang,
            theme=args.music or "voyage",
            music=bool(args.music),
            effects=not args.no_effects,
        )
        with out.open("x", encoding="utf8") as f:
            f.write(html)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(out)


if __name__ == "__main__":
    main()
