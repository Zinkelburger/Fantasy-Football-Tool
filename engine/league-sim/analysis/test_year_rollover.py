"""Year-rollover tests: pretend the draft board is for 2027.

Each season-named step must either use 2027 inputs or stop with a
message naming the missing input. None may write a file named for one
season from another season's data, make a network call, or exit 0 after
a failed download. Every test writes only to temp dirs; nothing touches
the network or the real data files.

Run:  .venv-league-sim/bin/python engine/league-sim/analysis/test_year_rollover.py
"""
import importlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))
import draft_board as dbd                                   # noqa: E402
import pandas.core.arrays.arrow.extension_types             # noqa: E402,F401 (register once)

MKT = ROOT / "data" / "market"
BOARD_2027 = {"season": 2027, "fetched_at": "2027-08-20T12:00:00+00:00"}


def board(season=2027):
    return mock.patch.object(dbd, "load_rank_sources",
                             lambda *a, **k: dict(BOARD_2027, season=season))


class Rollover(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    # ---------------------------------------------------- fetch_market_data
    def test_fetch_lists_2027_roster_and_fails_loudly(self):
        with board(), mock.patch.object(dbd, "current_season", lambda *a: 2027):
            import fetch_market_data as fmd
            fmd = importlib.reload(fmd)
            names = [n for _, n in fmd.FILES]
            self.assertIn("roster_2027.parquet", names)
            good = self.tmp / "draft_picks.parquet"
            good.write_bytes(b"old")

            def fail(url, dst):
                raise OSError("network down")
            import contextlib
            import io
            err = io.StringIO()            # keep the expected failure lines out of CI logs
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                rc = fmd.main([], out=self.tmp, retrieve=fail)
            self.assertEqual(rc, 1)
            self.assertIn("download(s) failed", err.getvalue())
            self.assertEqual(good.read_bytes(), b"old")      # never truncated
            self.assertFalse(list(self.tmp.glob("*.part")))

            def ok(url, dst):
                Path(dst).write_bytes(b"new")
            self.assertEqual(fmd.main([], out=self.tmp, retrieve=ok), 0)
            self.assertEqual(good.read_bytes(), b"new")      # living file refreshed
        importlib.reload(fmd)

    def test_unpublished_future_roster_is_not_a_failure(self):
        with board(2026), mock.patch.object(dbd, "current_season", lambda *a: 2027):
            import fetch_market_data as fmd
            fmd = importlib.reload(fmd)

            def only_rosters_missing(url, dst):
                if "roster_2027" in url:
                    raise OSError("404")
                Path(dst).write_bytes(b"x")
            self.assertEqual(fmd.main([], out=self.tmp,
                                      retrieve=only_rosters_missing), 0)
        importlib.reload(fmd)

    # ------------------------------------------------------ market_implied
    def test_implied_refuses_partial_snapshot(self):
        import market_implied as mi
        dst = self.tmp / "implied_2026.csv"
        dst.write_text("team,games,imp_ppg,imp_opp_ppg,imp_wins\n"
                       + "".join(f"T{i},17,22,22,8.5\n" for i in range(32)))
        before = dst.read_bytes()
        self.assertIsNotNone(mi.coverage_guard(dst, 16))
        self.assertIsNotNone(mi.coverage_guard(dst, 250))     # < 272 on disk
        self.assertIsNone(mi.coverage_guard(dst, 272))
        self.assertIsNone(mi.coverage_guard(dst, 16, force=True))
        snap = self.tmp / "one_week.json"
        book = {"markets": [
            {"key": "spreads", "outcomes": [{"name": "Home", "point": -3.0}]},
            {"key": "totals", "outcomes": [{"name": "Over", "point": 44.0}]}]}
        snap.write_text(json.dumps([{"home_team": "Home", "away_team": "Away",
                                     "commence_time": "2026-09-14T00:20:00Z",
                                     "bookmakers": [book]}]))
        with mock.patch.object(mi, "MKT", self.tmp), board(2026):
            with self.assertRaises(SystemExit):
                mi.season(str(snap))
        self.assertEqual(dst.read_bytes(), before)

    # -------------------------------------------------- export_player_teams
    def test_player_teams_stops_without_2027_roster(self):
        import export_player_teams as ept
        mkt = self.tmp / "mkt"
        mkt.mkdir()
        shutil.copy(MKT / "roster_2026.parquet", mkt)
        out = self.tmp / "out"
        out.mkdir()
        with board():
            with self.assertRaises(SystemExit) as e:
                ept.main(out_dir=out, mkt=mkt)
            self.assertIn("roster_2027.parquet", str(e.exception))
            self.assertEqual(list(out.iterdir()), [])
            shutil.copy(MKT / "roster_2026.parquet", mkt / "roster_2027.parquet")
            dst = ept.main(out_dir=out, mkt=mkt)
            self.assertEqual(dst.name, "player_teams_2027.csv")

    # --------------------------------------------------- export_opportunity
    def test_opportunity_stops_naming_missing_inputs(self):
        import export_opportunity as eo
        with board():
            self.assertEqual(eo.default_year(), 2026)
            miss = eo.missing_inputs(2026, data=self.tmp)
            self.assertTrue(any("weekly_2026" in m for m in miss))
            self.assertTrue(any("ff_opportunity_2026" in m for m in miss))
            with mock.patch.object(eo, "MKT", self.tmp), \
                    mock.patch.object(eo, "missing_inputs", lambda y: miss), \
                    mock.patch.object(sys, "argv", ["x"]):
                with self.assertRaises(SystemExit) as e:
                    eo.main()
            self.assertIn("--fetch", str(e.exception))
            self.assertEqual(list(self.tmp.glob("opportunity_*")), [])
        # a range file covering the year is found
        (self.tmp / "ff_opportunity_2017_2025.parquet").write_bytes(b"")
        self.assertEqual(eo.source("ff_opportunity", 2024, self.tmp).name,
                         "ff_opportunity_2017_2025.parquet")
        self.assertIsNone(eo.source("ff_opportunity", 2026, self.tmp))

    # ------------------------------------- partial seasons (simfl cache rules)
    def test_weekly_raw_refuses_partial_unless_allowed(self):
        import player_model as pm
        src = ROOT / "data" / "weekly_2025.parquet"
        shutil.copy(src, self.tmp / "weekly_2031.partial.parquet")
        with mock.patch.object(pm, "DATA", self.tmp), \
                mock.patch.object(pm, "_WEEKLY", {}):
            with self.assertRaises(FileNotFoundError) as e:
                pm.weekly_raw(2031)
            self.assertIn("partial", str(e.exception))
            self.assertGreater(len(pm.weekly_raw(2031, allow_partial=True)), 0)
            with self.assertRaises(FileNotFoundError):
                pm.weekly_raw(2032, allow_partial=True)

    def test_in_season_export_with_fake_fetch(self):
        """The season in progress: --fetch must call simfl with fetch=True
        and allow_partial=True, delete both weekly files first on refresh,
        and the export must then read the .partial file."""
        import pandas as pd
        import export_opportunity as eo
        import player_model as pm
        import simfl.data as sd
        data, mkt = self.tmp / "data", self.tmp / "mkt"
        data.mkdir(), mkt.mkdir()
        (data / "weekly_2026.parquet").write_bytes(b"stale")
        (data / "weekly_2026.partial.parquet").write_bytes(b"stale")
        calls = []

        def as_2026(name, out):                 # 2025 rows relabelled as 2026
            d = pd.read_parquet(ROOT / "data" / name)
            d = d[d.season.astype(int) == 2025].copy()
            d["season"] = 2026
            d.to_parquet(out)

        def fake_load_weekly(year, sc, fetch=False, allow_partial=False):
            calls.append(dict(year=year, fetch=fetch, allow_partial=allow_partial,
                              stale_left=[p.name for p in data.glob("weekly_2026*")]))
            shutil.copy(ROOT / "data" / "weekly_2025.parquet",
                        data / "weekly_2026.partial.parquet")

        class FakeNfl:
            @staticmethod
            def load_ff_opportunity(years):
                return mock.Mock(write_parquet=lambda p: as_2026(
                    "ff_opportunity_2017_2025.parquet", p))

            @staticmethod
            def load_player_stats(years):
                class T:
                    columns = eo.ADV_KEEP

                    def select(self, cols):
                        return mock.Mock(write_parquet=lambda p: as_2026(
                            "adv_weekly_2017_2025.parquet", p))
                return T()
        with board(2026), mock.patch.object(dbd, "current_season", lambda *a: 2026), \
                mock.patch.object(eo, "DATA", data), mock.patch.object(eo, "MKT", mkt), \
                mock.patch.object(pm, "DATA", data), mock.patch.object(pm, "_WEEKLY", {}), \
                mock.patch.object(sd, "load_weekly", fake_load_weekly), \
                mock.patch.object(sys, "argv", ["x", "--year", "2026", "--fetch"]):
            real = sys.modules.get("nflreadpy")
            sys.modules["nflreadpy"] = FakeNfl      # only this key, so the
            try:                                    # pandas/pyarrow imports stay
                eo.main()
            finally:
                if real is None:
                    sys.modules.pop("nflreadpy", None)
                else:
                    sys.modules["nflreadpy"] = real
        self.assertEqual(calls, [dict(year=2026, fetch=True, allow_partial=True,
                                      stale_left=[])])
        self.assertFalse((data / "weekly_2026.parquet").exists())
        out = pd.read_csv(mkt / "opportunity_2026.csv")
        self.assertGreater(len(out), 400)
        self.assertTrue((mkt / "opportunity_weekly_2026.csv").exists())

    def test_failed_refresh_keeps_the_old_weekly_files(self):
        """Offline or rate-limited: --fetch must not leave the season with no input."""
        import export_opportunity as eo
        import simfl.data as sd
        data = self.tmp / "data"
        data.mkdir()
        (data / "weekly_2026.parquet").write_bytes(b"old-final")
        (data / "weekly_2026.partial.parquet").write_bytes(b"old-partial")

        def offline(*a, **k):
            raise OSError("network unreachable")
        real = sys.modules.get("nflreadpy")
        sys.modules["nflreadpy"] = mock.Mock()
        try:
            with mock.patch.object(eo, "DATA", data), mock.patch.object(sd, "load_weekly", offline):
                with self.assertRaises(OSError):
                    eo.fetch(2026, refresh=True, allow_partial=True)
        finally:
            if real is None:
                sys.modules.pop("nflreadpy", None)
            else:
                sys.modules["nflreadpy"] = real
        self.assertEqual((data / "weekly_2026.parquet").read_bytes(), b"old-final")
        self.assertEqual((data / "weekly_2026.partial.parquet").read_bytes(), b"old-partial")
        self.assertEqual(sorted(p.name for p in data.iterdir()),
                         ["weekly_2026.parquet", "weekly_2026.partial.parquet"])

    # ------------------------------------------------------- position_room
    def test_position_room_stops_without_2027_adp_or_draft(self):
        import position_room as pr

        def no_network(*a, **k):
            raise AssertionError("build_pool would fetch over the network")
        with board(), mock.patch.object(pr, "build_pool", no_network):
            with self.assertRaises(SystemExit) as e:
                pr.adp_by_pid(2027)
            self.assertIn("adp_2027.csv", str(e.exception))
            with self.assertRaises(SystemExit) as e:
                pr.rookie_capital(2027)
            self.assertIn("2027", str(e.exception))


if __name__ == "__main__":
    sys.exit(0 if unittest.main(exit=False).result.wasSuccessful() else 1)
