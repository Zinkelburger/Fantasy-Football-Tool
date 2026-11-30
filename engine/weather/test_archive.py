"""Forecast archive: every open-air 2026 game gets forecasts before kickoff,
decided from the schedule, whatever day or hour it is played."""
from __future__ import annotations

import csv
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive as A  # noqa: E402

UTC = timezone.utc
with A.FIXTURE.open(newline="") as _f:
    GAMES = A.games_from_rows(csv.DictReader(_f))
OPEN = [g for g in GAMES if g.open_air]
START = datetime(2026, 9, 1, 0, 23, tzinfo=UTC)
END = datetime(2027, 1, 31, tzinfo=UTC)


def g(game_id):
    return next(x for x in GAMES if x.game_id == game_id)


class Replay(unittest.TestCase):
    def test_every_venue_resolves(self):
        self.assertEqual([x.game_id for x in GAMES if x.venue is None], [])
        self.assertEqual(len(GAMES), 272)
        self.assertGreater(len(OPEN), 200)

    def test_on_time_runs_save_all_three_bands_for_every_open_air_game(self):
        r = A.replay(GAMES, START, END)
        for x in OPEN:
            hours = r["saved"].get(x.game_id, [])
            with self.subTest(game=x.game_id):
                self.assertEqual(len(hours), 3)
                self.assertTrue(any(h <= 6 for h in hours))
                self.assertTrue(all(0 < h <= 48 for h in hours))
        self.assertFalse(set(r["saved"]) - {x.game_id for x in OPEN})   # fixed roofs never

    def test_late_and_dropped_runs_still_leave_a_forecast_within_24h(self):
        r = A.replay(GAMES, START, END, delay=lambda i: timedelta(minutes=(i * 37) % 181),
                     skip=lambda i: i % 6 == 5)
        missing = [x.game_id for x in OPEN if not any(h <= 24 for h in r["saved"].get(x.game_id, []))]
        self.assertEqual(missing, [])

    def test_games_before_the_old_sunday_run_are_covered(self):
        # The old cron ran Sunday 14:00 UTC: after London 09:30 EDT (13:30 UTC)
        # kickoffs, and never before Wednesday, Friday or Saturday games.
        r = A.replay(GAMES, START, END)
        for gid in ("2026_04_IND_WAS", "2026_10_NE_DET", "2026_01_NE_SEA", "2026_12_DEN_PIT",
                    "2026_15_SEA_PHI", "2026_16_GB_CHI"):
            with self.subTest(game=gid):
                if g(gid).open_air:
                    self.assertTrue(any(h <= 6 for h in r["saved"][gid]))

    def test_no_runs_save_anything_outside_the_season(self):
        r = A.replay(GAMES, datetime(2027, 1, 12, tzinfo=UTC), datetime(2027, 8, 31, tzinfo=UTC))
        self.assertEqual(r["saved"], {})

    def test_command_line_replay(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(A.main(["--replay"]), 0)
        self.assertIn("0 games with no forecast, 0 with none in the last 24 h", out.getvalue())


class Due(unittest.TestCase):
    def test_bands(self):
        self.assertEqual([A.band(h) for h in (60, 48, 30, 24, 7, 6, 0.5)], [None, 48, 48, 24, 24, 6, 6])

    def test_a_row_in_a_closer_band_satisfies_farther_ones(self):
        x = next(o for o in OPEN if o.week == 13)
        now = x.kickoff - timedelta(hours=20)
        self.assertEqual([b for y, b in A.due([x], now, {}) if y == x], [24])
        self.assertEqual(A.due([x], now, {x.game_id: [22.0]}), [])
        self.assertEqual([b for _, b in A.due([x], now, {x.game_id: [30.0]})], [24])
        self.assertEqual(A.due([x], x.kickoff + timedelta(minutes=1), {}), [])

    def test_snapshot_reads_saved_rows_and_survives_one_bad_venue(self):
        a, b = next((x, y) for x, y in zip(OPEN, OPEN[1:]) if x.kickoff == y.kickoff)
        now = a.kickoff - timedelta(hours=3)

        def fetch(game, t):
            if game is a:
                raise TimeoutError("api.weather.gov")
            return {f: "" for f in A.FIELDS} | {"game_id": game.game_id, "hours_before_kickoff": 3.0}
        with tempfile.TemporaryDirectory() as d, patch.object(A, "OUT", Path(d)):
            rows, todo, errors = A.snapshot(2026, now, games=[a, b], fetch=fetch)
            self.assertEqual([r["game_id"] for r in rows], [b.game_id])
            self.assertTrue(errors[0].startswith(f"{a.away}@{a.home}: TimeoutError"))
            A.append(rows, 2026)
            self.assertEqual(A.saved_hours(2026), {b.game_id: [3.0]})
            rows2, todo2, _ = A.snapshot(2026, now, games=[a, b], fetch=fetch)
            self.assertEqual([x.game_id for x, _ in todo2], [a.game_id])   # b is not fetched twice

    def test_unknown_venue_is_reported(self):
        x = OPEN[50]
        ghost = A.Game(x.season, x.week, "2026_99_X_Y", "X", "Y", x.kickoff, None, None)
        _, _, errors = A.snapshot(2026, x.kickoff - timedelta(hours=10), games=[ghost], fetch=lambda *a: None)
        self.assertIn("no venue", errors[0])

    def test_existing_archive_header_is_unchanged(self):
        path = A.OUT / "forecasts_2026.csv"
        if path.exists():
            with path.open(newline="") as f:
                self.assertEqual(next(csv.reader(f)), A.FIELDS)


if __name__ == "__main__":
    unittest.main()
