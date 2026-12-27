"""Bounded, on-demand speech for public game notifications only."""

import logging
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, TimeoutError

from . import doubao
from .cue_words import translate

LOG = logging.getLogger(__name__)
LIVE_BUDGET = 1.45


class Announcer:
    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="speech")
        self.lock = threading.RLock()
        self.pending = {}
        self.cache = OrderedDict()
        self.retry = {}

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)

    def _complete(self, k, job):
        with self.lock:
            del self.pending[k]
            if job.cancelled():
                return
            error = job.exception()
            if error:
                self.retry[k[0]] = time.monotonic() + 30
                if isinstance(error, doubao.SpeechError):
                    LOG.warning("Doubao %s %s", k[0], error)
                return
            self.retry.pop(k[0], None)
            self.cache[k] = job.result()
            if len(self.cache) > 128:
                self.cache.popitem(last=False)

    def render(self, body):
        if set(body) != {"text", "rate", "voice", "sample"}:
            raise ValueError("无效的语音参数")
        voice, rate, sample = body["voice"], body["rate"], body["sample"]
        if (
            not isinstance(voice, str)
            or voice not in doubao.SPEAKERS
            or type(sample) is not bool
            or type(rate) not in (int, float)
            or not 1 <= rate <= 2.2
        ):
            raise ValueError("无效的语音参数")
        profile = doubao.PROFILES[voice]
        phrase = translate(body["text"], profile.language)

        def fallback(reason):
            return {"reason": reason, "text": phrase, "language": profile.language}

        if profile.speaker is None:
            return fallback("local")
        if not doubao.configured():
            return fallback("unconfigured")
        speed = min(round(rate, 2), 2.0)
        k = (voice, phrase, speed)
        with self.lock:
            if k in self.cache:
                self.cache.move_to_end(k)
                return self.cache[k]
            if not sample and self.retry.get(voice, 0) > time.monotonic():
                return fallback("unavailable")
            job = self.pending.get(k)
            if job is None:
                # Never queue stale commands. Repeated requests share the same synthesis.
                if len(self.pending) >= 2:
                    return fallback("busy")
                job = self.pool.submit(doubao.synthesize, phrase, voice, speed)
                self.pending[k] = job
                job.add_done_callback(lambda done: self._complete(k, done))
        try:
            return job.result(timeout=6 if sample else LIVE_BUDGET)
        except TimeoutError:
            # The finished audio remains useful for the next occurrence.
            return fallback("slow")
        except doubao.SpeechError:
            return fallback("unavailable")
