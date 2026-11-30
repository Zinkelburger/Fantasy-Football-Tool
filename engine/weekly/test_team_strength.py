"""team_strength: nfelo age check, retrieval date on every forecast, no August fallback."""
from __future__ import annotations

import csv
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import team_strength as ts

FIELDS = ["season", "week", "team", "opp", "home", "imp_own", "imp_opp"]


def _lines(path: Path, weeks):
    rows = []
    for w in weeks:
        for team, opp, home, own in (("LA", "MIA", "true", 26.0), ("MIA", "LA", "false", 20.0),
                                     ("DET", "GB", "true", 27.0), ("GB", "DET", "false", 22.0)):
            rows.append({"season": 2026, "week": w, "team": team, "opp": opp, "home": home,
                         "imp_own": own, "imp_opp": 46.0 - own if team in ("LA", "MIA") else 49.0 - own})
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data, self.cache = Path(tmp.name) / "data", Path(tmp.name) / "cache"
        self.data.mkdir()
        self.cache.mkdir()
        for name, value in (("DATA", self.data), ("CACHE", self.cache)):
            p = patch.object(ts, name, value)
            p.start()
            self.addCleanup(p.stop)
        ts._fit.cache_clear()

    def elo(self, week, retrieved="2026-10-28T15:37:36Z"):
        (self.data / "nfelo_2026.json").write_text(json.dumps({
            "season": 2026, "week": week, "retrieved_at": retrieved, "hfa_elo": 40.0,
            "ratings": {"LA": 1550.0, "MIA": 1500.0, "DET": 1600.0, "GB": 1500.0}}))

    def state(self, week):
        (self.cache / "nfl_state.json").write_text(json.dumps({"season": 2026, "week": week}))


class Status(Base):
    def test_stale_when_ratings_week_is_older_than_the_decision_week(self):
        self.elo(8)
        self.state(13)
        st = ts.nfelo_status(2026, now=datetime(2026, 11, 30, tzinfo=timezone.utc))
        self.assertTrue(st["stale"])
        self.assertEqual((st["ratings_week"], st["decision_week"]), (8, 13))
        self.assertAlmostEqual(st["age_days"], 32.35, delta=0.1)
        self.assertIn("STALE for decision week 13 (5 week(s)", st["text"])
        self.assertIn("retrieved 2026-10-28", st["text"])

    def test_current_ratings_are_not_stale(self):
        self.elo(13, "2026-11-25T12:00:00Z")
        self.state(13)
        st = ts.nfelo_status(2026)
        self.assertFalse(st["stale"])
        self.assertNotIn("STALE", st["text"])

    def test_missing_snapshot_is_said_not_hidden(self):
        st = ts.nfelo_status(2026, decision=5)
        self.assertFalse(st["available"])
        self.assertIn("no nfelo snapshot", st["text"])

    def test_decision_week_falls_back_to_the_lines_file(self):
        _lines(self.data / "lines_2026.csv", [1, 2, 3])
        self.assertEqual(ts.decision_week(2026), 3)
        self.state(9)
        self.assertEqual(ts.decision_week(2026), 9)


class Forecast(Base):
    def test_every_forecast_names_the_ratings_date_and_staleness(self):
        _lines(self.data / "lines_2026.csv", [1, 2, 3])
        self.elo(3, "2026-09-24T00:00:00Z")
        own, opp, label = ts.forecast(2026, 6, "LA", "MIA", True, decision=4)
        self.assertEqual(label, "forecast (nfelo wk3, retrieved 2026-09-24, STALE)")
        _, _, label = ts.forecast(2026, 6, "LA", "MIA", True, decision=3)
        self.assertEqual(label, "forecast (nfelo wk3, retrieved 2026-09-24)")
        self.assertTrue(label.startswith("forecast"))
        self.assertNotIn("line", label)

    def test_no_nfelo_label(self):
        _lines(self.data / "lines_2026.csv", [1, 2])
        self.assertEqual(ts.forecast(2026, 4, "LA", "MIA", True)[2], ts.LABEL_NO_NFELO)

    def test_never_none_once_the_season_has_a_posted_line(self):
        # Lines only from week 3 on (e.g. a gap in the file): week 2 still gets a
        # forecast, so schedule_view never falls through to the August prior.
        _lines(self.data / "lines_2026.csv", [3, 4])
        self.assertIsNone(ts.fit(2026, 2))
        self.assertIsNotNone(ts.forecast(2026, 2, "LA", "MIA", True))

    def test_none_before_any_line(self):
        self.assertIsNone(ts.forecast(2026, 1, "LA", "MIA", True))


if __name__ == "__main__":
    unittest.main()
