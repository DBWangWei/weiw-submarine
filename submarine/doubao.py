"""Small, stateless Doubao speech client. Only fixed provider hosts receive credentials."""

from __future__ import annotations

import base64
import io
import json
import math
import os
import re
import sys
import time
import uuid
import wave
from array import array
from contextlib import closing
from http.client import HTTPException, HTTPSConnection
from typing import NamedTuple


class Profile(NamedTuple):
    language: str  # Locale for cue translation and device voices.
    speaker: str | None  # None means the profile only uses an installed voice.
    v3_code: str | None = None  # Doubao 3.0 uses its own language codes.


PROFILES = {
    "vivi": Profile("zh", "zh_female_vv_uranus_bigtts"),
    "xiaohe": Profile("zh", "zh_female_xiaohe_uranus_bigtts"),
    "cantonese": Profile("zh-HK", "multi_female_cantonesefemalevoicedb_4_v3_uranus_bigtts", "yue"),
    "stokie": Profile("en-GB", "multi_female_stokie_v3_uranus_bigtts", "en-GB"),
    "tobias": Profile("en-GB", "multi_male_benukaudiobook_v3_uranus_bigtts", "en-GB"),
    "american": Profile("en-US", "multi_male_jamie_v3_uranus_bigtts", "en"),
    "english": Profile("en", "multi_female_sarah_v3_uranus_bigtts", "en"),
    "indian": Profile("en-IN", None),
}
SPEAKERS = {key: profile.speaker for key, profile in PROFILES.items()}
RATE = 24000
MAX_BYTES = 2 * 1024 * 1024


def configured():
    return bool(os.getenv("DOUBAO_SPEECH_API_KEY", "").strip())


class SpeechError(Exception):
    """Only bounded codes and request identifiers may cross the transport boundary."""

    def __init__(self, status, logid=""):
        key = os.getenv("DOUBAO_SPEECH_API_KEY", "").strip()

        def clean(value):
            s = str(value or "")
            return s if re.fullmatch(r"[A-Za-z0-9_-]{1,96}", s) and not (key and key in s) else "-"

        self.status = clean(status)
        self.logid = clean(logid)
        super().__init__(f"status={self.status} logid={self.logid}")


def _request(text, voice, speed, key):
    request_id = str(uuid.uuid4())
    headers = {
        "Content-Type": "application/json",
        "X-Api-Key": key,
        "X-Api-Request-Id": request_id,
    }
    profile = PROFILES[voice]
    audio = {"format": "pcm", "sample_rate": RATE}
    if profile.v3_code:
        # Model 3.0 has a separate host, path-based voice ID and final event.
        host = "voice.cn-beijing.volces.com"
        path = f"/api/v3/text-to-speech/{profile.speaker}/streaming"
        headers["X-Request-Id"] = request_id
        # This host routes by model and voice. A resource header from the older
        # API overrides that routing and makes otherwise valid requests fail.
        body = {
            "model_id": "doubao-seed-tts-3.0",
            "text": text,
            "language_code": profile.v3_code,
            "output_format": audio,
            "voice_settings": {"speed": speed},
        }
    else:
        host = "openspeech.bytedance.com"
        path = "/api/v3/tts/unidirectional"
        headers["X-Api-Resource-Id"] = "seed-tts-2.0"
        audio["speech_rate"] = round((speed - 1) * 100)
        params = {"text": text, "speaker": profile.speaker, "audio_params": audio}
        if voice == "vivi":
            params["additions"] = json.dumps({"explicit_dialect": "dongbei"})
        body = {"user": {"uid": "submarine"}, "req_params": params}
    return host, path, json.dumps(body, ensure_ascii=False).encode("utf8"), headers


def level_pcm(pcm):
    """Attenuate hot clips once before caching. Preserve quieter cues, pauses and pitch."""
    samples = array("h", pcm)
    if sys.byteorder != "little":
        samples.byteswap()
    rms = math.sqrt(sum(n * n for n in samples) / len(samples))
    if rms <= 2600:
        return pcm
    factor = 2600 / rms
    scaled = array("h", (round(x * factor) for x in samples))
    if sys.byteorder != "little":
        scaled.byteswap()
    return scaled.tobytes()


def _decode(response, v3, logid, deadline):
    pcm = bytearray()
    total = 0
    while True:
        line = response.readline(MAX_BYTES + 1)
        if not line:
            raise SpeechError("incomplete", logid)
        total += len(line)
        if total > MAX_BYTES or time.monotonic() > deadline:
            raise SpeechError("limit", logid)
        if not line.strip():
            continue
        event = json.loads(line)
        if not isinstance(event, dict):
            raise SpeechError("malformed", logid)
        if v3:
            kind = event.get("event")
            if kind == "error":
                raise SpeechError("stream_error", logid)
            if kind == "final" and event.get("is_final") is True:
                break
            if kind != "audio":
                continue
            chunk = event["audio"]
        else:
            code = event.get("code")
            if code == 20000000:
                break
            if code != 0:
                raise SpeechError(code or "bad_status", logid)
            # Some sentence-boundary frames carry only metadata, with a null data field.
            chunk = event.get("data")
            if chunk is None:
                continue
        pcm.extend(base64.b64decode(chunk, validate=True))
    if not pcm or len(pcm) % 2:
        raise SpeechError("bad_pcm", logid)
    stream = io.BytesIO()
    with wave.open(stream, "wb") as dest:
        dest.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        dest.writeframes(level_pcm(pcm))
    return stream.getvalue()


def synthesize(text, voice="vivi", rate=1.55):
    if (
        not isinstance(voice, str)
        or not SPEAKERS.get(voice)
        or type(rate) not in (int, float)
        or not 0.5 <= rate <= 2.2
    ):
        raise ValueError("无效的音色或语速")
    key = os.getenv("DOUBAO_SPEECH_API_KEY", "").strip()
    if not key:
        raise SpeechError("no_key")
    host, path, raw, headers = _request(text, voice, min(rate, 2.0), key)
    logid = ""
    try:
        deadline = time.monotonic() + 6
        with closing(HTTPSConnection(host, timeout=5)) as conn:
            conn.request("POST", path, raw, headers)
            with conn.getresponse() as response:
                logid = response.getheader("X-Tt-Logid") or response.getheader("X-Request-Id") or ""
                if response.status != 200:
                    raise SpeechError(f"HTTP_{response.status}", logid)
                return _decode(response, bool(PROFILES[voice].v3_code), logid, deadline)
    except (HTTPException, OSError):
        raise SpeechError("network", logid) from None
    except (TypeError, ValueError, KeyError, RecursionError):
        raise SpeechError("malformed", logid) from None
