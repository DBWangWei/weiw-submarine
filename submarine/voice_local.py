"""Offline game cues for browsers that cannot enumerate macOS voices."""

import subprocess
import sys
import tempfile
import threading
from functools import lru_cache
from pathlib import Path

from .cue_words import translate

_SAY = "/usr/bin/say"
_SLOTS = threading.BoundedSemaphore(2)
# Use exact locales for regional profiles. Don't silently substitute a different
# accent, Mandarin, or one of the novelty voices in the macOS English list.
_VOICES = {
    "zh": ("zh_CN", ("Tingting", "Meijia")),
    "zh-HK": ("zh_HK", ("Sinji",)),
    "en-GB": ("en_GB", ("Daniel", "Kate", "Oliver", "Serena")),
    "en-US": ("en_US", ("Samantha", "Alex", "Ava", "Tom")),
    "en-IN": ("en_IN", ("Rishi", "Tara", "Aman", "Veena")),
}


@lru_cache(maxsize=1)
def _installed():
    if sys.platform != "darwin":
        return set()
    try:
        voices = subprocess.check_output([_SAY, "-v", "?"], timeout=3)
    except (OSError, subprocess.SubprocessError):
        return set()
    return {
        tuple(line.partition("#")[0].split())
        for line in voices.decode("utf8", "replace").splitlines()
    }


def _voice(language):
    installed = _installed()
    for region in ("en-US", "en-GB", "en-IN") if language == "en" else (language,):
        locale, names = _VOICES[region]
        for name in names:
            if (name, locale) in installed:
                return name
    return None


def available(language="zh"):
    return _voice(language) is not None


def cue(body):
    text, rate = body.get("text"), body.get("rate")
    if type(rate) not in (int, float) or not 1 <= rate <= 2.2:
        raise ValueError("无效的播报请求")
    language = body.get("language", "zh")
    phrase = translate(text, language)
    wpm = round(rate * 180)
    if language == "zh":
        return _render(phrase, wpm)
    return _render(phrase, wpm, language)


@lru_cache(maxsize=64)
def _render(text, wpm, language="zh"):
    # Always render to a temporary file, never to the host speaker. The browser
    # owns volume, interruption and cancellation. Keep synthesis off the game lock.
    name = _voice(language)
    if not name or not _SLOTS.acquire(blocking=False):
        raise ValueError("语音暂不可用")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cue.wav"
            subprocess.run(
                [
                    _SAY,
                    "-v",
                    name,
                    "-r",
                    str(wpm),
                    "--file-format=WAVE",
                    "--data-format=LEI16@22050",
                    "-o",
                    str(path),
                    text,
                ],
                check=True,
                timeout=3,
                stderr=subprocess.DEVNULL,
            )
            return path.read_bytes()
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("语音合成失败") from exc
    finally:
        _SLOTS.release()
