"""在线自检豆包语音。合成固定短句，再把内存中的 WAV 发给录音文件识别极速版。"""

import argparse
import base64
import json
import re
import sys
import unicodedata
import uuid
from contextlib import closing
from http.client import HTTPException, HTTPSConnection
from os import getenv

from submarine.doubao import SpeechError, synthesize

PHRASE = "准备就绪，向东扫描"


def _diagnostics(status, logid, key):
    # Never echo response messages, exception text, or an arbitrary header value.
    def safe(value):
        if value and key not in value and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value):
            return value
        return "-"

    return f"status={safe(status)} logid={safe(logid)}"


def _words(text):
    return "".join(
        c for c in text if not c.isspace() and not unicodedata.category(c).startswith("P")
    )


def _check_response(response, key):
    status = response.getheader("X-Api-Status-Code") or ""
    if not status.isdigit():
        status = ""
    logid = response.getheader("X-Tt-Logid")
    info = f"HTTP={response.status} {_diagnostics(status, logid, key)}"
    if response.status != 200 or status != "20000000":
        return False, f"识别失败，{info}"
    try:
        text = json.loads(response.read(1024 * 1024))["result"]["text"]
    except (ValueError, KeyError, TypeError, RecursionError):
        return False, f"识别响应无效，{info}"
    if not isinstance(text, str) or _words(text) != _words(PHRASE):
        return False, f"识别结果与测试句不符，{info}"
    return True, f"合成和识别自检通过「{PHRASE}」 {info}"


def _recognize(wav, key):
    body = {
        "user": {"uid": "submarine-speech-check"},
        "audio": {"data": base64.b64encode(wav).decode("ascii")},
        "request": {"model_name": "bigmodel"},
    }
    headers = {
        "Content-Type": "application/json",
        "X-Api-Key": key,
        "X-Api-Resource-Id": "volc.bigasr.auc_turbo",
        "X-Api-Request-Id": str(uuid.uuid4()),
        "X-Api-Sequence": "-1",
    }
    with closing(HTTPSConnection("openspeech.bytedance.com", timeout=20)) as conn:
        conn.request("POST", "/api/v3/auc/bigmodel/recognize/flash", json.dumps(body), headers)
        with conn.getresponse() as response:
            return _check_response(response, key)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voice", default="vivi", help="合成音色，默认 vivi")
    args = parser.parse_args(argv)
    key = getenv("DOUBAO_SPEECH_API_KEY", "").strip()
    if not key:
        print("请先设置 DOUBAO_SPEECH_API_KEY。", file=sys.stderr)
        return 1
    try:
        wav = synthesize(PHRASE, voice=args.voice, rate=1.0)
    except SpeechError as error:
        print(f"合成失败，{_diagnostics(error.status, error.logid, key)}", file=sys.stderr)
        return 1
    except ValueError:
        print("合成参数无效，请检查音色。", file=sys.stderr)
        return 1
    try:
        ok, message = _recognize(wav, key)
    except (HTTPException, OSError, ValueError):
        print("识别请求失败，请检查网络和配置。", file=sys.stderr)
        return 1
    print(message, file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
