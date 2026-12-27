"""Use SUBMARINE_TEST_MOVIE=1 to exercise the real browser and both media streams."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from submarine import movie
from submarine.arena import Arena
from submarine.fleet_recording import FleetRecording, complete

CASES = [
    ("duel", 2, 2, "zh-HK"),
    ("ffa", 10, 2, "en-US"),
    ("tdm", 10, 5, "en-GB"),
    ("ctf", 10, 2, "zh-CN"),
]


def footage(mode="ctf", count=10, teams=2):
    styles = ["runner", "aggressive", "defender", "minelayer", "scout"] * 2
    arena = Arena(40, mode, styles[:count], teams, False)
    # Exercise the same spectator snapshot used by the GUI, with a short limit.
    arena.limit = 16
    recording = FleetRecording(arena)
    recording.append(arena.step())
    return complete(recording.snapshot(arena))


class FleetMovieTests(unittest.TestCase):
    def test_timing_for_all_modes_and_team_sizes(self):
        for mode, count, teams, _ in CASES:
            with self.subTest(mode=mode):
                data = footage(mode, count, teams)
                self.assertEqual(movie._timing(data, fleet=True), (1, 4 * movie.FPS))
                self.assertEqual(len(data["frames"]), 17)
                self.assertTrue(data["frames"][-1]["done"])
                with self.assertRaises(movie.MovieError):
                    movie._timing(data)

    def test_corrupt_tick_or_non_spectator_view_rejected_before_encoding(self):
        with patch.object(movie, "_ffmpeg") as ffmpeg:
            for change in ("missing", "stale", "hidden", "gap"):
                with self.subTest(change=change):
                    data = footage()
                    if change == "missing":
                        data["frames"].pop()
                    elif change == "stale":
                        data["frames"][2]["events"].append({"tick": 1, "kind": "ping"})
                    elif change == "hidden":
                        data["frames"][4]["boats"][2]["pos"] = None
                    else:
                        data["frames"][4]["tick"] = 3
                    with self.assertRaises(movie.MovieError):
                        movie.render_fleet(data, Path("not-created.mp4"))
            ffmpeg.assert_not_called()

    @unittest.skipUnless(os.getenv("SUBMARINE_TEST_MOVIE") == "1", "optional local video tools")
    def test_phone_codec_all_modes_and_audio_preferences(self):
        with tempfile.TemporaryDirectory() as tmp:
            for mode, count, teams, lang in CASES:
                with self.subTest(mode=mode, lang=lang):
                    data = footage(mode, count, teams)
                    if mode == "ctf":
                        # Exercise the neutral dropped-flag state even in a four-second match.
                        data["frames"][3]["drops"][1] = {"pos": [10, 10], "ticks": 38}
                        data["frames"][3]["events"].append(
                            {
                                "tick": 3,
                                "pos": [10, 10],
                                "actor": 0,
                                "kind": "drop",
                                "target": None,
                            }
                        )
                    before = json.dumps(data)
                    output = Path(tmp, mode + ".mp4")
                    movie.render_fleet(
                        data,
                        output,
                        music="voyage" if mode == "ctf" else False,
                        effects=mode != "tdm",
                        lang=lang,
                    )
                    self.assertEqual(json.dumps(data), before)
                    raw = output.read_bytes()
                    self.assertLess(raw.index(b"moov"), raw.index(b"mdat"))
                    streams = json.loads(
                        subprocess.check_output(
                            ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(output)]
                        )
                    )["streams"]
                    video = streams[0]
                    self.assertEqual((video["width"], video["height"]), (720, 1280))
                    self.assertEqual((video["codec_name"], video["pix_fmt"]), ("h264", "yuv420p"))
                    self.assertEqual(int(video["nb_frames"]), movie.FPS * (4 + movie.HOLD))
                    if mode == "tdm":
                        self.assertEqual(len(streams), 1)
                    else:
                        self.assertEqual(streams[1]["codec_name"], "aac")
                        self.assertAlmostEqual(
                            float(video["duration"]), float(streams[1]["duration"]), delta=0.05
                        )
