"""Check validation, project recovery and HTTP responses without loading the models.

Run from the Saki checkout.
"""

import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
import studio


class ProjectTests(unittest.TestCase):
    def test_inputs(self):
        simple = dict(
            kind="video", size=320, seconds=60, seed=0, style="continue", text="A robot turns."
        )
        self.assertEqual(studio.parameters(simple), simple)
        for key, value in [
            ("size", 0),
            ("seconds", 31),
            ("seed", -1),
            ("style", "unknown"),
            ("text", " "),
        ]:
            with self.assertRaises(ValueError):
                studio.parameters({**simple, key: value})
        for name in ("../outputs", "foo.png", "x/../test.png", "..\\pins.png", None):
            with self.assertRaises(ValueError):
                studio.image_path(name)
            with self.assertRaises(ValueError):
                studio.job_dir(name)

    def test_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            with (
                mock.patch.object(studio, "SOURCES", Path(tmp)),
                mock.patch.object(studio, "OUTPUT", Path(tmp) / "motion"),
            ):
                app = studio.Studio()
                job = "20261227-121212-1234abcd"
                d = studio.OUTPUT / job
                d.mkdir()
                studio.save_meta(
                    d,
                    dict(
                        options=dict(
                            kind="video",
                            size=320,
                            seconds=30,
                            seed=1,
                            style="shots",
                            text="A robot waves.",
                        )
                    ),
                )
                self.assertFalse(studio.history()[0]["done"])
                (d / "result.mp4").write_bytes(b"01234567")
                app.refresh()
                self.assertTrue(app.snapshot()["jobs"][0]["done"])
                with studio.serve(app) as svr:
                    threading.Thread(target=svr.serve_forever, daemon=True).start()
                    try:

                        def call(url, post=False, **headers):
                            conn = http.client.HTTPConnection(
                                "127.0.0.1", svr.server_port, timeout=5
                            )
                            conn.request(
                                "POST" if post else "GET", url, b"{}" if post else None, headers
                            )
                            with conn.getresponse() as res:
                                body = res.read()
                                return res.status, body

                        self.assertEqual(call("/")[0], 200)
                        self.assertEqual(call("/state", Host="example.com")[0], 403)
                        self.assertEqual(call("/pause", True)[0], 403)
                        self.assertEqual(
                            call(
                                "/refresh",
                                True,
                                **{
                                    "X-Session": svr.key,
                                    "Content-Type": "application/json",
                                    "Origin": "http://" + svr.address,
                                },
                            )[0],
                            200,
                        )
                        self.assertEqual(
                            call("/item/" + job + "/result.mp4", Range="bytes=1-4"), (206, b"1234")
                        )
                        self.assertEqual(call("/item/" + job + "/settings.json")[0], 404)
                        self.assertEqual(json.loads(call("/state")[1])["jobs"][0]["id"], job)
                    finally:
                        svr.shutdown()


if __name__ == "__main__":
    unittest.main()
