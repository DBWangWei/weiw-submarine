"""Use SUBMARINE_TEST_MOVIE=1 python3 -m unittest tests.test_movie for the codec check."""

import json
import os
import subprocess
import tempfile
import unittest
from array import array
from pathlib import Path
from unittest.mock import patch

from submarine import movie, playback
from submarine.game import Order
from tests.test_playback import duel


def recording():
    game = duel(torpedo_ticks=1, move_ticks=2)
    game.boats[1].hp = 1
    game.step({0: Order("ping", 90)})
    game.step({0: Order("fire", 90)})
    game.step({0: Order("move", 0)})
    game.advance(20)
    return playback.build(game, 3, ["</script><b>literal", "静听"])


class MovieTests(unittest.TestCase):
    def test_timing_reaches_the_last_tick_in_at_most_a_minute(self):
        data = recording()
        for ticks in range(1, 1201):
            data["duration"] = ticks
            speed, frames = movie._timing(data)
            self.assertLess((frames - 1) * speed * data["hz"] / movie.FPS, ticks)
            self.assertGreaterEqual(frames * speed * data["hz"] / movie.FPS, ticks)
            self.assertLessEqual(frames / movie.FPS + movie.HOLD, 60)

    def test_invalid_recording_does_not_launch_codecs(self):
        data = recording()
        with patch("submarine.movie._ffmpeg") as codec:
            for edit in ({"duration": 1201}, {"duration": True}, {"starts": []}, {"hz": 0}):
                with self.assertRaises(movie.MovieError):
                    movie.render({**data, **edit}, Path("unused.mp4"))
            codec.assert_not_called()

    def test_missing_dependencies_are_actionable(self):
        with (
            patch("shutil.which", return_value=None),
            patch("subprocess.run", side_effect=FileNotFoundError),
        ):
            with self.assertRaisesRegex(movie.MovieError, "FFmpeg"):
                movie._ffmpeg()
            with self.assertRaisesRegex(movie.MovieError, "Playwright"):
                movie._python()

    def test_only_local_music_slug_can_select_a_file(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(movie, "GUI", Path(tmp)):
            self.assertIsNone(movie._soundtrack(True))
            Path(tmp, "voyage.mp3").touch()
            self.assertEqual(movie._soundtrack(True), "voyage.mp3")
            self.assertEqual(movie._soundtrack("voyage"), "voyage.mp3")
            self.assertIsNone(movie._soundtrack(False))
            for value in ("../other", "https://host/music", "voyage.mp3", ["other"]):
                with self.assertRaises(movie.MovieError):
                    movie._soundtrack(value)

    def test_failed_render_preserves_previous_file_and_input(self):
        data = recording()
        before = json.dumps(data)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp, "movie.mp4")
            output.write_bytes(b"existing file")
            with (
                patch.object(movie, "_ffmpeg", return_value="ffmpeg"),
                patch.object(movie, "_python", return_value="python3"),
                patch("subprocess.run", side_effect=subprocess.TimeoutExpired("movie", 180)),
                self.assertRaises(movie.MovieError),
            ):
                movie.render(data, output)
            self.assertEqual(output.read_bytes(), b"existing file")
            self.assertEqual(list(output.parent.iterdir()), [output])
            self.assertEqual(json.dumps(data), before)

    @unittest.skipUnless(os.getenv("SUBMARINE_TEST_MOVIE") == "1", "optional local video tools")
    def test_real_phone_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp, "双艇 (1).mp4")
            data = recording()
            movie.render(data, output, effects=True, music=False)
            raw = output.read_bytes()
            self.assertLess(raw.index(b"moov"), raw.index(b"mdat"))
            streams = json.loads(
                subprocess.check_output(
                    ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(output)]
                )
            )["streams"]
            video, audio = streams
            self.assertEqual((video["codec_name"], video["pix_fmt"]), ("h264", "yuv420p"))
            self.assertEqual((video["width"], video["height"]), (720, 1280))
            self.assertEqual((audio["codec_name"], audio["channels"]), ("aac", 2))
            speed, frames = movie._timing(data)
            self.assertEqual(speed, 1)
            self.assertEqual(int(video["nb_frames"]), frames + movie.HOLD * movie.FPS)
            self.assertAlmostEqual(float(video["duration"]), float(audio["duration"]), delta=0.05)
            samples = array(
                "h",
                subprocess.check_output(
                    [
                        movie._ffmpeg(),
                        "-loglevel",
                        "error",
                        "-i",
                        str(output),
                        "-f",
                        "s16le",
                        "-ar",
                        "8000",
                        "-ac",
                        "1",
                        "pipe:1",
                    ]
                ),
            )
            # The first ping is scheduled at 0.25 seconds. Leave some room for the AAC filter.
            self.assertLess(max(map(abs, samples[:1600])), 100)
            self.assertGreater(max(map(abs, samples[2000:3000])), 500)
