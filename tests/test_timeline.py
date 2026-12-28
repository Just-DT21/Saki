"""A synthetic frame fixture tests timing and resume without downloading weights."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
from PIL import Image
from timeline import FPS, render


class Fixture:
    calls = 0

    def generate(self, frame, seed, report, nframes):
        self.calls += 1
        report("Test step", 5)
        return [
            Image.new("RGB", frame.size, ((seed + n) % 250, n % 230, 15)) for n in range(nframes)
        ]


class Timing(unittest.TestCase):
    def test_timecode_and_resume(self):
        for seconds in (3, 15, 30, 60):
            with self.subTest(seconds=seconds), tempfile.TemporaryDirectory() as d:
                folder = Path(d)
                image = Image.new("RGB", (175, 224), "#1a303a")
                engine = Fixture()
                settings = dict(size=320, seed=123, style="continue", seconds=seconds)

                def run(cb):
                    return render(
                        image,
                        settings,
                        folder / "clip.mp4",
                        folder / "parts",
                        os.environ.get("FFMPEG", "ffmpeg"),
                        lambda report: engine,
                        cb,
                    )

                if seconds == 30:

                    def stop(label, n):
                        if label.startswith("Shot 3/"):
                            raise InterruptedError

                    with self.assertRaises(InterruptedError):
                        run(stop)
                    assert len(list((folder / "parts").glob("s*.mp4"))) == 2
                print(run(lambda label, n: None), flush=True)
                self.assertEqual(engine.calls, seconds // 3)
                raw = subprocess.check_output(
                    [
                        "ffprobe",
                        "-loglevel",
                        "error",
                        "-select_streams",
                        "v:0",
                        "-show_entries",
                        "stream=duration,nb_frames,r_frame_rate,codec_name",
                        "-of",
                        "json",
                        str(folder / "clip.mp4"),
                    ]
                )
                s = json.loads(raw)["streams"][0]
                self.assertAlmostEqual(float(s["duration"]), seconds, places=4)
                self.assertEqual(int(s["nb_frames"]), FPS * seconds)
                self.assertEqual(s["codec_name"], "h264")
                self.assertEqual(s["r_frame_rate"], "24/1")


if __name__ == "__main__":
    unittest.main()
