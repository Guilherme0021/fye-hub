"""Testes independentes em SQLite na memória, sem acesso externo."""
import sqlite3
import sys
import unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hub"))
import db
import radar


class RadarTest(unittest.TestCase):
    def setUp(self):
        db._l.c = sqlite3.connect(":memory:", isolation_level=None)
        db._l.c.row_factory = sqlite3.Row
        db.con().executescript(db.SCHEMA)
        self.args = dict(action="search", source="apple", country="BR", days=7,
                         query="editor", category="Aplicativos")
        mock = patch("radar_sources.search", return_value=[dict(title="Editor de teste",
                     url="https://apps.apple.com/br/example", platform="App Store",
                     country="BR", date="2026-12-25")])
        self.source = mock.start()
        self.addCleanup(mock.stop)

    def tearDown(self):
        db.con().close()
        db._l.c = None

    def test_private_cache(self):
        d = radar.change(1, "p", self.args)
        self.assertIsNone(d["items"][0]["score"])
        radar.change(1, "p", self.args)
        self.assertEqual(self.source.call_count, 1)
        self.assertFalse(radar.read(2, "p")["items"])
        self.assertFalse(radar.read(1, "q")["items"])
        d = radar.change(1, "p", dict(self.args, days=30))
        self.assertEqual(len(d["items"]), 1)

    def test_grade(self):
        item = radar.change(1, "p", self.args)["items"][0]
        body = dict(action="item", id=item["id"], metrics=[100,100,100,100,100,100,0])
        with self.assertRaises(ValueError):
            radar.change(1,"p",body)
        d = radar.change(1,"p",dict(body, saved=True, evidence="Amostra manual"))
        self.assertEqual(d["items"][0]["score"], 95)
        self.assertTrue(radar.read(1,"p")["items"][0]["saved"])
        with self.assertRaises(ValueError):
            radar.change(1,"p",dict(body, metrics=[-1]*7))

    def test_cron(self):
        radar.change(1, "p", self.args)
        radar.change(1, "p", dict(action="config", schedule=[True]*6, weights=radar.DEFAULT,
                                  alerts=[False]*7))
        for _ in range(2):
            radar.run(1, "p", datetime.now(radar.TZ).replace(hour=9))
        self.assertEqual(len(radar.read(1, "p")["notifications"]), 1)

    def test_limits(self):
        self.source.side_effect = ValueError("Limite atingido")
        with patch("radar.LIMIT", 1):
            d = radar.change(1,"p",self.args)
            self.assertEqual(d["sources"]["apple"], "Limite atingido")
            radar.change(1,"p",self.args)
            self.source.assert_called_once()
        with self.assertRaises(ValueError):
            radar.change(1, "p", dict(self.args, source="github"))

    def test_observations(self):
        d = radar.initial()
        d["alerts"][2] = True
        item = dict(title="Teste", monitor=True)
        for time, stars in [(100, 1), (200, 2), (300, 10)]:
            with patch("radar.time.time", return_value=time):
                radar.observe(item, dict(stars=stars), d)
        self.assertEqual(len(d["notifications"]), 1)
        self.assertEqual(len(item["samples"]), 3)


if __name__ == "__main__":
    unittest.main()
