"""Local preferences and finished games. Only issue recorded GUI rounds by filename."""

import json
import re
from pathlib import Path

from .doubao import SPEAKERS

LANGUAGES = {
    "northeast": "zh-CN",
    "mandarin": "zh-CN",
    "cantonese": "zh-HK",
    "british": "en-GB",
    "american": "en-US",
    "indian": "en-IN",
    "english": "en",
}
THEMES = ("voyage", "pearl", "monsoon")
DEFAULTS = {
    "language": "northeast",
    "followVoice": True,
    "autoIntel": True,
    "music": False,
    "theme": "voyage",
    "effects": True,
    "guided": True,
    "history": True,
    "fixes": 5,
    "speech": True,
    "voice": "vivi",
    "rate": 1.55,
    "threshold": 10,
}
NAME = re.compile(r"\d{8}-\d{6}-\d{6}-gui-(-?\d+)\.md")
PREFS = ".bridge-settings.json"


def valid(data):
    return (
        isinstance(data, dict)
        and data.keys() == DEFAULTS.keys()
        and all(type(data[k]) is bool for k, v in DEFAULTS.items() if type(v) is bool)
        and isinstance(data["language"], str)
        and data["language"] in LANGUAGES
        and data["theme"] in THEMES
        and isinstance(data["voice"], str)
        and (data["voice"] == "local" or data["voice"] in SPEAKERS)
        and type(data["fixes"]) is int
        and 1 <= data["fixes"] <= 10
        and type(data["threshold"]) is int
        and data["threshold"] in (0, 5, 10)
        and type(data["rate"]) in (int, float)
        and 1 <= data["rate"] <= 2.2
    )


def options(folder: Path, body):
    path = folder / PREFS
    if not body:
        try:
            settings = json.loads(path.read_text(encoding="utf8"))
            # v3.0 settings predate selectable voices.
            if isinstance(settings, dict):
                settings.setdefault("voice", DEFAULTS["voice"])
                # Preserve a deliberate, independent v3.1 voice selection.
                settings.setdefault("followVoice", settings["voice"] == "vivi")
                for key in ("language", "autoIntel", "music", "theme", "effects"):
                    settings.setdefault(key, DEFAULTS[key])
            if valid(settings):
                return settings
        except (OSError, ValueError):
            pass
        return DEFAULTS.copy()
    if set(body) != {"settings"} or not valid(body["settings"]):
        raise ValueError("设置值超出范围")
    folder.mkdir(exist_ok=True, parents=True)
    from tempfile import NamedTemporaryFile

    with NamedTemporaryFile(dir=folder, mode="w", encoding="utf8", delete=False) as dest:
        json.dump(body["settings"], dest, ensure_ascii=False, indent=2)
    Path(dest.name).replace(path)
    return body["settings"]


def list_games(folder):
    entries = []
    for path in sorted(folder.glob("*-gui-*.md"), reverse=True):
        match = NAME.fullmatch(path.name)
        if not match or path.is_symlink() or not path.is_file():
            continue
        name = path.name
        entries.append(
            {
                "name": name,
                "seed": int(match[1]),
                "legacy": not path.with_suffix(".json").exists(),
                "date": f"{name[0:4]}-{name[4:6]}-{name[6:8]} {name[9:11]}:{name[11:13]}:{name[13:15]}",
            }
        )
    return {"entries": entries}


def read_game(folder, name):
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError("无效的战报名称")
    path = folder / name
    recording = path.with_suffix(".json")
    if not path.is_file() or path.is_symlink() or recording.is_symlink():
        raise ValueError("找不到该场对战")
    if recording.is_file():
        if recording.stat().st_size > 8_000_000:
            raise ValueError("回放文件过大")
        data = json.loads(recording.read_text(encoding="utf8"))
        if (
            not isinstance(data, dict)
            or data.get("version") != 1
            or not isinstance(data.get("events"), list)
        ):
            raise ValueError("无法读取这份回放")
        # v3.1 stored only the travelled prefix. Recover a direct shot's slope
        # from its original waypoint, but never replace an inconsistent route.
        from .ordnance import plan
        from .sea import Chart

        chart = Chart(data.get("side", 21), frozenset(map(tuple, data.get("rocks", []))))
        for e in data["events"]:
            if e.get("kind") == "fire" and e.get("target_cell") and not e.get("plannedPath"):
                path, _ = plan(chart, e["pos"], e["target_cell"])
                points = list(map(list, path))
                if points[: len(e["path"])] == e["path"]:
                    e["plannedPath"] = points
        return data
    from . import playback

    if path.stat().st_size > 2_000_000:
        raise ValueError("战报文件过大")
    return playback.parse(path.read_text(encoding="utf8"))
