"""Private, per-tab fleet footage. Only the referee can create or finish it."""

from __future__ import annotations

import json
import zlib
from copy import deepcopy


def _freeze(state):
    frame = dict(state)
    del frame["rocks"]
    frame.pop("spectating", None)
    frame["events"] = [e for e in state["events"] if e["tick"] == state["tick"]]
    return json.dumps(frame, separators=(",", ":")).encode()


class FleetRecording:
    def __init__(self, arena):
        initial = arena.view(None)
        self.metadata = {
            k: initial[k] for k in ("mode", "hz", "side", "seed", "battleSeed", "rocks")
        }
        self.frames = []
        self.append(initial)

    def append(self, state):
        """Freeze a full observer view once per tick, without repeating old events."""
        if state["tick"] < len(self.frames):
            return  # Another step after the result.
        if state["tick"] != len(self.frames) or not state.get("spectating", True):
            raise ValueError("Missing observer frame")
        self.frames.append(zlib.compress(_freeze(state), level=1))

    def snapshot(self, arena):
        """Take under the session lock. Immutable frame bytes are safe to share."""
        if arena.human and not arena.done:
            raise ValueError("Human round still in progress")
        return self.metadata, self.frames.copy(), None if arena.done else deepcopy(arena)


def complete(snapshot):
    """Finish an unplayed bot suffix privately, outside the live referee lock."""
    metadata, packed, arena = snapshot
    frames = [json.loads(zlib.decompress(raw)) for raw in packed]
    if arena is not None:
        while not arena.done:
            frames.append(json.loads(_freeze(arena.step())))
    return dict(metadata, version=1, duration=frames[-1]["tick"], frames=frames)
