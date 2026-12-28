"""Small offline tests of Saki's user-visible behavior. No model downloads."""

import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
import app
import dialogue
from PIL import Image


class Characters(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base = Path(t.name)
        self.a = app.Saki(self.base)
        self.addCleanup(self.a.api.close)

    def run_job(self, kind, **d):
        self.a.action("/" + kind, dict(id=self.a.key, **d))
        deadline = time.monotonic() + 6
        while self.a.data["busy"] and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertFalse(self.a.data["busy"])
        self.assertFalse(self.a.data["error"], self.a.data["error"])

    def test_cards(self):
        a = self.a
        k = a.key
        with self.assertRaises(ValueError):
            a.action("/save", dict(id=k, p=dict(age=17)))
        a.action("/save", dict(id=k, p=dict(name="Rose", memory="Blue notebook")))
        a.action("/new", dict(id=k))
        self.assertFalse(a.card["settings"]["memory"])
        a.action("/switch", dict(id=a.key, to=k))
        self.assertEqual(app.Saki(self.base).card["settings"]["name"], "Rose")
        self.assertTrue(dialogue.repeats("Hello! How are you?", ["Hello how are you"]))

    def test_style_private(self):
        with (
            patch.object(self.a.api, "start"),
            patch.object(self.a.api, "generate", return_value="Short lines"),
        ):
            self.run_job("style", text="Do not persist this sample, please")
            self.assertEqual(self.a.task["suggestion"], "Short lines")
            text = self.a.db.read_text()
            self.assertNotIn("persist this", text)
            self.assertNotIn("Short lines", text)

    def test_picture(self):
        self.assertTrue(app.image_intent("Send me a selfie"))
        self.assertTrue(app.image_intent("photo bhej do"))
        self.assertFalse(app.image_intent("Have you seen today's news?"))
        name = "saki-20261228-112233-12345678.png"
        with (
            patch.object(app.pics, "OUTPUT", self.base),
            patch.object(self.a, "picture", return_value=name),
        ):
            Image.new("RGB", (96, 96), "purple").save(self.base / name)
            self.run_job("message", text="/pic coffee by the window")
            self.assertTrue(self.a.ref.is_file())
            self.assertEqual(self.a.card["messages"][-1]["image"], name)

    def test_repetition(self):
        with (
            patch.object(self.a.api, "start"),
            patch.object(
                self.a.api, "generate", side_effect=["A poem.", "A poem.", "A different thought."]
            ),
        ):
            self.run_job("message", text="Hello")
            self.run_job("message", text="And then?")
            self.assertEqual(self.a.card["messages"][-1]["text"], "A different thought.")
            self.assertEqual(len(self.a.card["messages"]), 4)

    def test_manifest(self):
        cat = dialogue.CAT
        for row in [cat["engine"]] + cat["models"]:
            self.assertRegex(row["sha256"], "^[0-9a-f]{64}$")
            self.assertEqual(Path(row["file"]).name, row["file"])
            self.assertGreater(row["size"], 10000)


if __name__ == "__main__":
    unittest.main()
