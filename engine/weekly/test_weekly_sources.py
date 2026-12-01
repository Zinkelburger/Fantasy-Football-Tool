"""weekly_sources + build_week: ECR is saved every run or the run goes red;
optional sources report their failure without stopping the build."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import build_week
import weekly_sources as ws


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data, self.cache = self.root / "data", self.root / "cache"
        self.data.mkdir()
        self.cache.mkdir()
        for name, value in (("DATA", self.data), ("CACHE", self.cache), ("ARCHIVE", self.cache / "ecr_archive")):
            p = patch.object(ws, name, value)
            p.start()
            self.addCleanup(p.stop)

    def writer(self, rows=3):
        def fn():
            ws.ecr_path(2026, 13).write_text("pos,rank_ecr,name\n" + "RB,1,A\n" * rows)
            ws.ecr_path(2026, 13).with_suffix(".sources.json").write_text("{}")
            return [{}] * rows
        return fn


class Ecr(Base):
    def test_first_provider_with_rows_wins_and_no_key_is_not_an_error(self):
        st = ws.snapshot_ecr(2026, 13, fetchers=(("fantasypros API", lambda: None), ("fftiers", self.writer())))
        self.assertTrue(st["ok"])
        self.assertEqual((st["provider"], st["rows"], st["required"]), ("fftiers", 3, True))

    def test_every_provider_failing_is_reported_with_each_reason(self):
        def boom():
            raise RuntimeError("fftiers rankings do not match 2026 week 13")
        st = ws.snapshot_ecr(2026, 13, fetchers=(("fantasypros API", lambda: None), ("fftiers", boom)))
        self.assertFalse(st["ok"])
        self.assertIn("do not match", st["error"])
        self.assertIn("cannot be backfilled", st["note"])

    def test_rows_without_a_file_are_not_ok(self):
        st = ws.snapshot_ecr(2026, 13, fetchers=(("fftiers", lambda: [{}]),))
        self.assertFalse(st["ok"])

    def test_an_older_file_for_the_week_is_not_this_runs_snapshot(self):
        import os
        self.writer()()
        p = ws.ecr_path(2026, 13)
        old = p.stat().st_mtime - 4 * 86400            # Tuesday's file, read on Saturday
        os.utime(p, (old, old))
        st = ws.snapshot_ecr(2026, 13, fetchers=(("fftiers", lambda: [{}]),))
        self.assertFalse(st["ok"])
        self.assertIn("not written by this run", st["error"])

    def test_local_archive_keeps_every_decision_time_copy(self):
        self.writer()()
        a = ws.archive_ecr(2026, 13, now=datetime(2026, 12, 6, 15, 0, tzinfo=timezone.utc))
        b = ws.archive_ecr(2026, 13, now=datetime(2026, 12, 7, 15, 30, tzinfo=timezone.utc))
        self.assertNotEqual(a, b)
        self.assertTrue(a.exists() and b.exists() and a.with_suffix(".sources.json").exists())
        self.assertEqual(a.name, "ecr_2026_wk13_20261206T1500Z.csv")


class Snapshot(Base):
    def test_ci_runs_ecr_and_club_reports_only(self):
        calls = []
        with patch.object(ws, "snapshot_ecr", lambda *a, **k: calls.append("ecr") or ws._status("ecr", True)), \
                patch.object(ws, "snapshot_club_reports", lambda *a: calls.append("club") or ws._status("club_reports", True)), \
                patch.object(ws, "snapshot_subvertadown", lambda *a: calls.append("sub")), \
                patch.object(ws, "snapshot_firstdown", lambda *a: calls.append("fd")):
            ws.snapshot(2026, 13, local=False)
        self.assertEqual(calls, ["ecr", "club"])

    def test_optional_failure_is_reported_not_raised(self):
        def club(*a):
            raise TimeoutError("www.example-club.com timed out")
        with patch.object(ws, "snapshot_ecr", lambda *a, **k: ws._status("ecr", True, rows=5)), \
                patch.object(ws, "snapshot_club_reports", club):
            st = ws.snapshot(2026, 13)
        self.assertEqual([s["ok"] for s in st], [True, False])
        self.assertEqual(ws.required_failures(st), [])
        lines = ws.summary_lines(st, github=True)
        self.assertTrue(lines[1].startswith("::warning title=club_reports snapshot::"))

    def test_firstdown_without_a_saved_page_is_manual_not_fetched(self):
        import firstdown
        with patch.object(firstdown, "import_saved", return_value=None):
            st = ws.snapshot_firstdown(2026, 13)
        self.assertFalse(st["ok"])
        self.assertTrue(st["manual"])
        self.assertFalse(st["required"])


class Check(Base):
    def test_check_exit_codes(self):
        p = self.root / "status.json"
        ws.write_status(p, 2026, 13, [ws._status("ecr", True, rows=266), ws._status("club_reports", False, error="x")])
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(ws.check(p, github=True), 0)
        self.assertIn("::warning title=club_reports", out.getvalue())
        ws.write_status(p, 2026, 13, [ws._status("ecr", False, error="bucket unreachable")])
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(ws.check(p, github=True), 1)
        self.assertIn("REQUIRED", err.getvalue())


class BuildWeekExit(unittest.TestCase):
    def _main(self, statuses):
        def fake_build(season, week, refresh=True, local_sources=False, status=None, **kw):
            status += statuses
            return {}
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        f = Path(tmp.name) / "s.json"
        with patch.object(build_week, "build", fake_build), \
                patch.object(build_week, "nfl_state", return_value={"season": 2026, "week": 13,
                                                                    "season_type": "regular"}), \
                redirect_stderr(io.StringIO()):
            code = build_week.main(["--status-file", str(f)])
        return code, json.loads(f.read_text())

    def test_missing_ecr_exits_3_after_writing_status(self):
        code, d = self._main([ws._status("ecr", False, error="unreachable")])
        self.assertEqual(code, 3)
        self.assertEqual(d["sources"][0]["source"], "ecr")

    def test_optional_failure_still_exits_0(self):
        code, _ = self._main([ws._status("ecr", True), ws._status("club_reports", False, error="x"),
                              {"source": "nfelo", "ok": False, "required": False, "error": "STALE"}])
        self.assertEqual(code, 0)


class SeasonStates(unittest.TestCase):
    """The build's source logic in each Sleeper season_type, with the real
    fetchers: fftiers raises outside the regular season (fftiers.py:135)."""

    def _run(self, season_type, argv=()):
        import fantasypros
        import fftiers
        state = {"season": 2026, "week": 1 if season_type in ("pre", "off") else 19 if season_type == "post" else 13,
                 "season_type": season_type}
        built = []

        def fake_build(season, week, status=None, season_type="regular", **kw):
            # the real source step, with real fftiers state checks
            status += ws.snapshot(season, week, schedule={"KC": "DEN"}, season_type=season_type)
            built.append(week)
            return {}
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        f = Path(tmp.name) / "s.json"
        out, err = io.StringIO(), io.StringIO()
        with patch.object(build_week, "build", fake_build), \
                patch.object(build_week, "nfl_state", return_value=state), \
                patch.object(fftiers, "nfl_state", return_value=state), \
                patch.object(fantasypros, "fetch", return_value=None), \
                patch.object(fftiers, "http_text", side_effect=OSError("offline test")), \
                patch.object(ws, "snapshot_club_reports", lambda *a: ws._status("club_reports", True, rows=1)), \
                redirect_stdout(out), redirect_stderr(err):
            code = build_week.main(["--status-file", str(f), *argv])
        return code, json.loads(f.read_text()), out.getvalue(), built

    def test_offseason_playoffs_and_preseason_stay_green_and_say_why(self):
        for st in ("off", "post", "pre"):
            with self.subTest(season_type=st):
                code, d, out, built = self._run(st)
                self.assertEqual(code, 0)
                self.assertEqual(built, [])
                self.assertIn("ECR not expected", out)
                self.assertEqual(ws.required_failures(d["sources"]), [])
                self.assertTrue(all(s["skipped"] and not s["required"] for s in d["sources"]))

    def test_regular_season_requires_ecr(self):
        code, d, _, built = self._run("regular")
        self.assertEqual((code, built), (3, [13]))
        self.assertEqual([s["source"] for s in ws.required_failures(d["sources"])], ["ecr"])

    def test_explicit_week_out_of_season_builds_without_requiring_ecr(self):
        code, d, _, built = self._run("off", ["--week", "18"])
        self.assertEqual((code, built), (0, [18]))
        self.assertEqual(ws.required_failures(d["sources"]), [])

    def test_only_ecr_is_ever_required(self):
        self.assertEqual(ws.required_for("regular"), ("ecr",))
        for st in ("pre", "post", "off", None):
            self.assertEqual(ws.required_for(st), ())


if __name__ == "__main__":
    unittest.main()
