"""Execute com python3 -B tests/media_render_test.py."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "hub"))
from media_render import render, verify


class StudioTest(unittest.TestCase):
    def setUp(self):
        base = BASE / ".fotos" / "studio-test"
        base.mkdir(parents=True, exist_ok=True)
        work = tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.rows = [dict(duration=3, character="José", dialogue=text)
                     for text in ("Olá!\n\nDialogue: 1,{\\pos(1,2)}<b>", "Tchau!")]

    def test_limits(self):
        for duration in (True, 0, -1, 121, "3"):
            with self.assertRaises(ValueError):
                render(self.root, [dict(self.rows[0], duration=duration)])
        with self.assertRaises(InterruptedError):
            render(self.root, self.rows, technical=True, cancelled=lambda: True)
        with self.assertRaises(ValueError):
            verify(self.root / "missing.mp4", 6)

    def test_technical(self):
        events = []
        def report(i, state):
            events.append((i, state))

        with self.assertRaises(InterruptedError):
            render(self.root, self.rows, technical=True, progress=report,
                   cancelled=lambda: (1, "ready") in events)
        events.clear()
        out = render(self.root, self.rows, technical=True, progress=report)
        self.assertEqual(out, self.root / "final" / "final.mp4")
        self.assertEqual(events, [(1, "rendering"), (1, "cached"), (2, "rendering"), (2, "ready")])
        verify(out, 6)
        with self.assertRaises(ValueError):
            verify(out, 5)
        for ext in ("srt", "ass"):
            text = out.with_suffix(".pt-BR." + ext).read_text()
            self.assertIn("José: Olá!", text)
            for unsafe in ("\\pos", "<b>", "\nDialogue: 1,"):
                self.assertNotIn(unsafe, text)
        self.assertEqual(json.loads((out.parent / "timeline.json").read_text())[1]["start"], 3)
        with self.assertRaises(ValueError):
            render(self.root, self.rows)
        verify(out, 6)

    def test_import(self):
        videos = self.root / "videos"
        videos.mkdir()
        for i, size, seconds in [(1, "320x180", 2.75), (2, "240x320", 4), (3, "160x160", 3)]:
            args = ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                    f"testsrc2=size={size}:rate=24"]
            if i != 3:
                args.extend(["-f", "lavfi", "-i", "sine=frequency=1000"])
            subprocess.run([*args, "-t", str(seconds), "-c:v", "mpeg4",
                            str(videos / f"cena_{i:03}.mp4")], check=True, timeout=15)
        verify(render(self.root, self.rows), 6)
        shutil.copyfile(videos / "cena_003.mp4", videos / "cena_001.mp4")
        with self.assertRaisesRegex(ValueError, "áudio"):
            render(self.root, self.rows)
        verify(render(self.root, [dict(self.rows[0], mute=True), self.rows[1]]), 6)

    def test_captions(self):
        rows = [dict(duration=4, character="Rafael, Helena", dialogue="RAFAEL: Clara herdou tudo!\nHELENA: O quê?!"),
                dict(duration=2, character="Clara", dialogue="Deve haver algum engano.")]
        out = render(self.root, rows, technical=True)
        srt = out.with_suffix(".pt-BR.srt").read_text()
        self.assertEqual(srt.count(" --> "), 3)
        self.assertIn("00:00:04,000 --> 00:00:06,000\nClara: Deve haver", srt)
        self.assertIn("\nHELENA: O quê?!", srt)


if __name__ == "__main__":
    unittest.main()
