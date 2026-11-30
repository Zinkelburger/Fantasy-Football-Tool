"""Kickoff gate: replay of the whole 2026 schedule plus the decision rules.

Acceptance (agenda item 10): with the 15-minute timer, zero regular-season
games without a passing lint in the 3 hours before kickoff, and zero lint runs
outside the regular season.
"""
from __future__ import annotations

import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import kickoff_gate as kg  # noqa: E402

ET = kg.ET

_FALLBACK = tempfile.TemporaryDirectory()      # the back-off fallback copy never leaves the test's temp dir
_fb = patch.object(kg, "_net_fallback_path", lambda: Path(_FALLBACK.name) / f"net-{abs(hash(str(kg.cache_dir())))}.json")


def setUpModule():
    _fb.start()


def tearDownModule():
    _fb.stop()
    _FALLBACK.cleanup()
UTC = timezone.utc
GAMES = kg.games_from_csv(HERE / "testdata" / "schedule_2026.csv")
START = datetime(2026, 7, 1, tzinfo=ET).astimezone(UTC)
END = datetime(2027, 3, 1, tzinfo=ET).astimezone(UTC)


def et(*a):
    return datetime(*a, tzinfo=ET).astimezone(UTC)


class Replay2026(unittest.TestCase):
    def test_fixture_has_every_kind_of_kickoff(self):
        days = {g.kickoff.astimezone(ET).strftime("%A") for g in GAMES}
        self.assertEqual(len(GAMES), 272)
        self.assertTrue({"Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "Monday"} <= days)
        self.assertEqual(sum(g.kickoff.astimezone(ET).strftime("%H:%M") == "09:30" for g in GAMES), 6)

    def test_every_game_gets_a_lint_and_nothing_fires_outside_the_season(self):
        r = kg.replay(GAMES, START, END)
        self.assertEqual([g.game_id for g in r["missed"]], [])
        self.assertEqual(r["outside"], [])
        self.assertEqual(r["games"], 272)
        first, last = kg.season_bounds(GAMES)
        self.assertTrue(all(first <= t <= last for t, *_ in r["runs"]))
        # Thanksgiving, Black Friday, Christmas and London get their own runs.
        for game_id in ("2026_12_DEN_PIT", "2026_16_GB_CHI", "2026_04_IND_WAS", "2026_01_NE_SEA",
                        "2026_15_SEA_PHI"):
            g = next(x for x in GAMES if x.game_id == game_id)
            self.assertTrue(any(g.kickoff - kg.WINDOW <= ts < g.kickoff for ts, _ in r["lints"]), game_id)

    def test_a_status_change_inside_the_window_forces_a_new_lint(self):
        changes = sorted({g.kickoff - timedelta(minutes=60) for g in GAMES})
        r = kg.replay(GAMES, START, END, changes=changes)
        self.assertEqual([g.game_id for g in r["missed"]], [])
        self.assertEqual(r["outside"], [])

    def test_only_the_owners_starters_count(self):
        teams = {"DET", "KC", "SF", "PHI", "BUF", "MIA", "LA", "CIN", "DAL"}
        r = kg.replay(GAMES, START, END, starter_teams=teams)
        self.assertEqual(r["missed"], [])
        everyone = kg.replay(GAMES, START, END)
        self.assertLess(len(r["runs"]), len(everyone["runs"]))
        for t, *_ in r["runs"]:
            self.assertTrue(any(t < g.kickoff <= t + kg.WINDOW and {g.home, g.away} & teams for g in GAMES))

    def test_a_failing_lint_is_retried_every_45_minutes_not_every_tick(self):
        r = kg.replay(GAMES, START, END, verdict=lambda now: "FAIL")
        times = [t for t, *_ in r["runs"]]
        gaps = [b - a for a, b in zip(times, times[1:]) if b - a < kg.WINDOW]
        self.assertTrue(gaps)
        self.assertGreaterEqual(min(gaps), kg.RETRY_AFTER)
        self.assertEqual(len(r["missed"]), 272)   # FAIL is never a pass

    def test_offseason_and_next_season_never_fire(self):
        r = kg.replay(GAMES, et(2027, 1, 12), et(2027, 9, 1))
        self.assertEqual(r["runs"], [])
        r = kg.replay(GAMES, et(2026, 3, 1), et(2026, 9, 9, 17, 0))
        self.assertEqual(r["runs"], [])
        self.assertFalse(kg.decide(et(2026, 8, 20, 19, 0), GAMES, None, [], None).run)   # preseason

    def test_command_line_replay_reports_zero(self):
        out = io.StringIO()
        # Hermetic: no cached league settings or .env (both gitignored) decide the result.
        with redirect_stdout(out), patch.object(kg, "last_scoring_week", return_value=(17, kg.SRC_DEFAULT)):
            code = kg.main(["replay"])
        self.assertEqual(code, 0)
        self.assertRegex(out.getvalue(), r"0 games without a passing lint in the prior 3 h, 0 runs outside")


class Rules(unittest.TestCase):
    def setUp(self):
        self.sun = next(g for g in GAMES if g.game_id == "2026_13_ATL_NYJ" or
                        (g.week == 13 and g.kickoff.astimezone(ET).strftime("%a %H:%M") == "Sun 13:00"))
        self.teams = {self.sun.home}

    def test_thursday_pass_does_not_cover_sunday(self):
        thu = self.sun.kickoff - timedelta(days=3)
        now = self.sun.kickoff - timedelta(hours=2)
        d = kg.decide(now, GAMES, self.teams, [(thu, "PASS")], None)
        self.assertTrue(d.run)
        self.assertEqual((d.week, d.phase), (13, "sun"))

    def test_pass_inside_window_after_change_is_enough(self):
        now = self.sun.kickoff - timedelta(hours=1)
        lint = self.sun.kickoff - timedelta(hours=2)
        self.assertFalse(kg.decide(now, GAMES, self.teams, [(lint, "PASS")], None).run)
        self.assertFalse(kg.decide(now, GAMES, self.teams, [(lint, "WARN")], None).run)
        change = self.sun.kickoff - timedelta(minutes=90)
        self.assertTrue(kg.decide(now, GAMES, self.teams, [(lint, "PASS")], change).run)

    def test_unverified_is_not_a_pass_but_waits_45_minutes(self):
        lint = self.sun.kickoff - timedelta(hours=2)
        self.assertFalse(kg.decide(lint + timedelta(minutes=30), GAMES, self.teams, [(lint, "UNVERIFIED")], None).run)
        self.assertTrue(kg.decide(lint + timedelta(minutes=45), GAMES, self.teams, [(lint, "UNVERIFIED")], None).run)

    def test_no_starter_in_window(self):
        now = self.sun.kickoff - timedelta(hours=2)
        self.assertFalse(kg.decide(now, GAMES, {"ZZZ"}, [], None).run)
        self.assertTrue(kg.decide(now, GAMES, None, [], None).run)   # roster unreadable: every game

    def test_phase_by_et_weekday(self):
        want = {"2026_01_NE_SEA": "thu", "2026_12_DEN_PIT": "thu", "2026_15_SEA_PHI": "thu",
                "2026_04_IND_WAS": "sun", "2026_01_SF_LA": "thu"}
        for gid, ph in want.items():
            g = next(x for x in GAMES if x.game_id == gid)
            self.assertEqual(kg.phase_for(g.kickoff), ph, gid)
        mon = next(g for g in GAMES if g.kickoff.astimezone(ET).weekday() == 0)
        self.assertEqual(kg.phase_for(mon.kickoff), "mon")

    def test_london_kickoff_is_et_wall_clock(self):
        g = next(x for x in GAMES if x.game_id == "2026_10_NE_DET")   # 09:30 ET, after DST ends
        self.assertEqual(g.kickoff, datetime(2026, 11, 15, 14, 30, tzinfo=UTC))
        g = next(x for x in GAMES if x.game_id == "2026_04_IND_WAS")  # 09:30 EDT
        self.assertEqual(g.kickoff, datetime(2026, 10, 4, 13, 30, tzinfo=UTC))

    def test_expected_windows_per_week(self):
        w12 = kg.windows(GAMES, 12)
        self.assertEqual(w12["thu"], len({g.kickoff for g in GAMES if g.week == 12 and kg.phase_for(g.kickoff) == "thu"}))
        self.assertEqual(kg.windows(GAMES, 12, {"DEN"}), {"thu": 1})          # Black Friday only
        self.assertEqual(kg.windows(GAMES, 12, {"ZZZ"}), {})

    def test_intended_tuesday_and_digest_week(self):
        self.assertEqual(kg.intended_tuesday(et(2026, 12, 1, 9, 0)), et(2026, 12, 1, 9))
        self.assertEqual(kg.intended_tuesday(et(2026, 12, 1, 20, 0)), et(2026, 12, 1, 9))   # same-day catch-up
        self.assertEqual(kg.intended_tuesday(et(2026, 12, 2, 8, 0)), et(2026, 12, 1, 9))    # next morning
        self.assertEqual(kg.intended_tuesday(et(2026, 12, 1, 8, 59)), et(2026, 11, 24, 9))
        self.assertEqual(kg.digest_week(et(2026, 12, 1, 9), GAMES), 12)    # MNF Nov 30 closed week 12
        self.assertEqual(kg.digest_week(et(2027, 1, 5, 9), GAMES), 17)
        self.assertEqual(kg.digest_week(et(2027, 1, 12, 9), GAMES), 18)
        self.assertIsNone(kg.digest_week(et(2026, 9, 8, 9), GAMES))       # before the opener
        self.assertIsNone(kg.digest_week(et(2027, 6, 1, 9), GAMES))


class State(unittest.TestCase):
    def test_fingerprint_change_moves_the_change_time(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "gate.json"
            t0, t1, t2 = et(2026, 12, 6, 9), et(2026, 12, 6, 10), et(2026, 12, 6, 11)
            self.assertEqual(kg.observe(2026, "a", t0, p), t0)
            self.assertEqual(kg.observe(2026, "a", t1, p), t0)
            self.assertEqual(kg.observe(2026, None, t1, p), t0)    # unreadable roster keeps the old time
            self.assertEqual(kg.observe(2026, "b", t2, p), t2)
            self.assertNotIn("Testplayer", p.read_text())

    def test_fingerprint_sees_slot_and_tag_changes_and_holds_no_names(self):
        base = [{"id": 1, "name": "A Testplayer", "slot": 2, "injury": None},
                {"id": 2, "name": "B", "slot": 20, "injury": None}]
        fp = kg.fingerprint(base)
        self.assertEqual(fp, kg.fingerprint(list(reversed(base))))
        swapped = [{**base[0], "slot": 20}, {**base[1], "slot": 2}]
        tagged = [{**base[0], "injury": "OUT"}, base[1]]
        self.assertNotEqual(fp, kg.fingerprint(swapped))
        self.assertNotEqual(fp, kg.fingerprint(tagged))
        self.assertNotIn("Testplayer", fp)


class Commands(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, value in (("cache_dir", lambda: Path(tmp.name)),
                            ("last_scoring_week", lambda *a, **k: (17, "test"))):
            p = patch.object(kg, name, value)
            p.start()
            self.addCleanup(p.stop)
    def test_lint_does_nothing_and_reads_no_roster_outside_the_season(self):
        with patch.object(kg, "current_season", return_value=2026), \
                patch.object(kg, "load_games", return_value=GAMES), \
                patch.object(kg, "roster_inputs", side_effect=AssertionError("no ESPN read")), \
                patch.object(kg, "run_inseason", side_effect=AssertionError("no lint")), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(kg.cmd_lint(et(2027, 2, 20, 12), dry_run=False), 0)
            self.assertEqual(kg.cmd_lint(et(2026, 11, 30, 3), dry_run=False), 0)   # in season, no game soon
        self.assertIn("outside the fantasy season", out.getvalue())

    def test_rolled_over_season_without_a_schedule_is_quiet_offseason_loud_in_season(self):
        with patch.object(kg, "current_season", return_value=2027), \
                patch.object(kg, "load_games", return_value=[]), redirect_stdout(io.StringIO()), \
                patch("sys.stderr", io.StringIO()):
            self.assertEqual(kg.cmd_lint(et(2027, 5, 1, 12), dry_run=False), 0)
            self.assertEqual(kg.cmd_lint(et(2027, 9, 13, 12), dry_run=False), 4)

    def test_missing_schedule_december_is_an_error_january_is_not(self):
        cases = [  # (now, saved Sleeper state or None, exit)
            (et(2026, 12, 13, 12), {"season": 2026, "week": 15, "season_type": "regular"}, 4),
            (et(2027, 1, 10, 12), {"season": 2026, "week": 18, "season_type": "regular"}, 0),  # after week 17
            (et(2027, 1, 17, 12), {"season": 2026, "week": 19, "season_type": "post"}, 0),
            (et(2026, 12, 13, 12), None, 4),          # no saved state: the calendar
            (et(2027, 1, 10, 12), None, 0),
        ]
        for now, state, code in cases:
            with self.subTest(now=now, state=state), tempfile.TemporaryDirectory() as d, \
                    patch.object(kg, "cache_dir", return_value=Path(d)), \
                    patch.object(kg, "current_season", return_value=2026), \
                    patch.object(kg, "load_games", return_value=[]), \
                    redirect_stdout(io.StringIO()), patch("sys.stderr", io.StringIO()):
                if state:
                    stamp = (now - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
                    (Path(d) / "nfl_state.json").write_text(json.dumps({**state, "fetched": stamp}))
                self.assertEqual(kg.cmd_lint(now, dry_run=False), code)

    def test_in_window_runs_inseason_with_phase_and_week_after_the_snapshot(self):
        sun = next(g for g in GAMES if g.week == 13 and g.kickoff.astimezone(ET).strftime("%a %H:%M") == "Sun 13:00")
        calls = []
        with tempfile.TemporaryDirectory() as d, \
                patch.object(kg, "current_season", return_value=2026), \
                patch.object(kg, "load_games", return_value=GAMES), \
                patch.object(kg, "roster_inputs", return_value=({sun.home}, "fp1")), \
                patch.object(kg, "state_path", return_value=Path(d) / "s.json"), \
                patch.object(kg, "logged_lints", return_value=[]), \
                patch.object(kg, "snapshot_sources", lambda s, w: calls.append(("snapshot", w))), \
                patch.object(kg, "run_inseason", lambda args: calls.append(tuple(args)) or 0), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(kg.cmd_lint(sun.kickoff - timedelta(hours=2), dry_run=False), 0)
        self.assertEqual(calls, [("snapshot", 13), ("sun", "--week", "13")])


class Tuesday(unittest.TestCase):
    """The digest names the week from the scheduled firing, never from Sleeper."""

    def tue(self, now, last=17):
        calls, out = [], io.StringIO()
        with patch.object(kg, "current_season", return_value=2026), \
                patch.object(kg, "load_games", return_value=GAMES), \
                patch.object(kg, "last_scoring_week", return_value=(last, "test")), \
                patch.object(kg, "run_inseason", lambda args: calls.append(args) or 0), redirect_stdout(out):
            code = kg.cmd_tue(now, dry_run=False)
        return code, calls, out.getvalue()

    def test_on_time_and_late_catch_up_pass_the_finished_week(self):
        for now in (et(2026, 12, 1, 9, 1), et(2026, 12, 1, 20, 30)):   # 20:30 ET: Sleeper has rolled over
            code, calls, _ = self.tue(now)
            self.assertEqual((code, calls), (0, [["tue", "--week", "12"]]))

    def test_catch_up_more_than_12_hours_late_is_skipped_with_a_reason(self):
        code, calls, out = self.tue(et(2026, 12, 2, 7, 0))               # 22 h late
        self.assertEqual((code, calls), (0, []))
        self.assertIn("22.0 h after the Tuesday 09:00 ET digest (limit 12 h)", out)
        self.assertIn("inseason.py tue --week 12", out)

    def test_no_digest_after_the_fantasy_season(self):
        self.assertEqual(self.tue(et(2027, 1, 5, 9, 1))[1], [["tue", "--week", "17"]])   # final week, reconciled
        code, calls, out = self.tue(et(2027, 1, 12, 9, 1))
        self.assertEqual(calls, [])
        self.assertIn("after the fantasy season's last scoring week 17", out)
        self.assertEqual(self.tue(et(2027, 1, 5, 9, 1), last=16)[1], [])
        self.assertEqual(self.tue(et(2027, 1, 19, 9, 1))[1], [])          # playoffs: not in the REG schedule
        self.assertEqual(self.tue(et(2027, 6, 1, 9, 1))[1], [])


class FantasySeason(unittest.TestCase):
    def test_last_scoring_week_default_and_env(self):
        self.assertEqual(kg.last_scoring_week(env={}, cached=None), (17, kg.SRC_DEFAULT))
        self.assertEqual(kg.last_scoring_week(env={"FF_LAST_SCORING_WEEK": "16"}, cached=None), (16, kg.SRC_ENV))
        with patch("sys.stderr", io.StringIO()):
            self.assertEqual(kg.last_scoring_week(env={"FF_LAST_SCORING_WEEK": "nineteen"}, cached=None)[0], 17)
            self.assertEqual(kg.last_scoring_week(env={"FF_LAST_SCORING_WEEK": "19"}, cached=None)[0], 17)

    def test_cached_league_settings_win_over_env_and_default(self):
        import common
        env = {"FF_LAST_SCORING_WEEK": "16"}
        with patch.object(common, "last_scoring_week", return_value=15) as cl:
            self.assertEqual(kg.last_scoring_week(2026, env=env), (15, kg.SRC_LEAGUE))
            cl.assert_called_once_with(2026)
        with patch.object(common, "last_scoring_week", return_value=None):      # no cache file yet
            self.assertEqual(kg.last_scoring_week(2026, env=env), (16, kg.SRC_ENV))
            self.assertEqual(kg.last_scoring_week(2026, env={}), (17, kg.SRC_DEFAULT))
        with patch.object(common, "last_scoring_week", side_effect=ValueError("corrupt")):
            self.assertEqual(kg.last_scoring_week(2026, env={}), (17, kg.SRC_DEFAULT))

    def test_cached_league_read_makes_no_network_call(self):
        import socket
        with tempfile.TemporaryDirectory() as d, patch("common.CACHE", Path(d)), \
                patch.object(socket.socket, "connect", side_effect=AssertionError("network")):
            self.assertIsNone(kg.cached_league_last_week(2026))

    def test_log_line_names_the_source(self):
        wk = next(g for g in GAMES if g.week == 13)
        for src in (kg.SRC_LEAGUE, kg.SRC_ENV, kg.SRC_DEFAULT):
            with tempfile.TemporaryDirectory() as d, \
                    patch.object(kg, "cache_dir", return_value=Path(d)), \
                    patch.object(kg, "current_season", return_value=2026), \
                    patch.object(kg, "load_games", return_value=GAMES), \
                    patch.object(kg, "last_scoring_week", return_value=(16, src)), \
                    redirect_stdout(io.StringIO()) as out:
                kg.cmd_lint(wk.kickoff - timedelta(days=2), dry_run=True)
                kg.cmd_tue(et(2026, 12, 8, 9, 5), dry_run=True)
            self.assertEqual(out.getvalue().count(f"last scoring week 16 ({src})"), 2)

    def test_off_verdict_is_nothing_to_do(self):
        k = next(g for g in GAMES if g.week == 17).kickoff
        self.assertFalse(kg.decide(k - timedelta(hours=1), GAMES, None, [(k - timedelta(hours=2), "OFF")], None).run)
        self.assertIn("OFF", kg.decide(k - timedelta(hours=1), GAMES, None,
                                       [(k - timedelta(hours=2), "OFF")], k - timedelta(minutes=90)).reason)
        # Gate thinks the season runs to 17, the lint's cached settings say 16:
        # one OFF run per week-17 window at most, no misses, no retries.
        r = kg.replay(GAMES, START, END, last_week=17, lint_last_week=16)
        wk17 = [x for x in r["runs"] if x[1] == 17]
        self.assertEqual([v for *_, v in wk17], ["OFF"])
        self.assertEqual(r["missed"], [])
        self.assertTrue(r["off"] and all(g.week == 17 for g in r["off"]))

    def test_no_lint_after_the_last_scoring_week(self):
        before = kg.replay(GAMES, START, END)
        self.assertTrue(any(w == 18 for _, w, *_ in before["runs"]))      # what the old gate did
        r = kg.replay(GAMES, START, END, last_week=17)
        self.assertEqual(r["after_last_week"], [])
        self.assertFalse(any(w > 17 for _, w, *_ in r["runs"]))
        self.assertEqual((r["missed"], r["outside"]), ([], []))
        self.assertEqual(r["dropped_games"], 16)

    def test_cmd_lint_is_quiet_in_week_18(self):
        wk18 = next(g for g in GAMES if g.week == 18)
        with tempfile.TemporaryDirectory() as d, \
                patch.object(kg, "cache_dir", return_value=Path(d)), \
                patch.object(kg, "current_season", return_value=2026), \
                patch.object(kg, "load_games", return_value=GAMES), \
                patch.object(kg, "last_scoring_week", return_value=(17, "test")), \
                patch.object(kg, "roster_inputs", side_effect=AssertionError("no ESPN read")), \
                patch.object(kg, "run_inseason", side_effect=AssertionError("no lint")), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(kg.cmd_lint(wk18.kickoff - timedelta(hours=1), dry_run=False), 0)
        self.assertIn("outside the fantasy season", out.getvalue())


class Network(unittest.TestCase):
    """Off-window ticks: at most one Sleeper read and one schedule refresh a
    day; a failing endpoint is retried hourly, not every tick."""

    def day(self, start, fail=False, have_cache=True, saved_state=None, codes=None):
        counts = {"state": 0, "schedule": 0, "espn": 0, "lint": 0}

        def state():
            counts["state"] += 1
            if fail:
                raise OSError("down")
            return {"season": 2026, "week": 13, "season_type": "regular"}

        def sched(season):
            counts["schedule"] += 1
            if fail:
                raise OSError("down")

        with tempfile.TemporaryDirectory() as d, \
                patch.object(kg, "cache_dir", return_value=Path(d)), \
                patch.object(kg, "fetch_nfl_state", state), \
                patch.object(kg, "refresh_schedule", sched), \
                patch.object(kg, "read_schedule", return_value=GAMES if have_cache else []), \
                patch.object(kg, "last_scoring_week", return_value=(17, "test")), \
                patch.object(kg, "roster_inputs", lambda *a: counts.__setitem__("espn", counts["espn"] + 1) or (None, None)), \
                patch.object(kg, "run_inseason", lambda a: counts.__setitem__("lint", counts["lint"] + 1) or 0), \
                redirect_stdout(io.StringIO()), patch("sys.stderr", io.StringIO()):
            if saved_state:
                (Path(d) / "nfl_state.json").write_text(json.dumps(saved_state))
            for i in range(96):
                c = kg.cmd_lint(start + timedelta(minutes=15 * i), dry_run=False)
                if codes is not None:
                    codes[c] = codes.get(c, 0) + 1
        return counts

    def test_stale_in_season_state_in_january_and_july_is_ignored(self):
        stale = [  # (day, saved state left over from the season)
            (et(2027, 1, 15), {"season": 2026, "week": 17, "season_type": "regular", "fetched": "2026-12-29T00:00:00Z"}),
            (et(2027, 7, 15), {"season": 2026, "week": 10, "season_type": "regular", "fetched": "2026-11-10T00:00:00Z"}),
            (et(2026, 7, 15), {"season": 2025, "week": 12, "season_type": "regular", "fetched": "2026-07-15T00:00:00Z"}),
        ]
        for day, st in stale:
            for have_cache in (False, True):
                with self.subTest(day=day, schedule_cached=have_cache):
                    codes = {}
                    c = self.day(day, fail=True, have_cache=have_cache, saved_state=st, codes=codes)
                    self.assertEqual((c["state"], c["schedule"], c["espn"], c["lint"]), (1, 1, 0, 0))
                    self.assertEqual(codes, {0: 96})

    def test_fresh_state_is_still_trusted(self):
        with tempfile.TemporaryDirectory() as d, patch.object(kg, "cache_dir", return_value=Path(d)):
            p = Path(d) / "nfl_state.json"
            p.write_text(json.dumps({"season": 2026, "week": 15, "season_type": "regular",
                                     "fetched": "2026-12-15T00:00:00Z"}))
            self.assertEqual(kg.cached_state(et(2026, 12, 15, 6))["week"], 15)
            self.assertIsNone(kg.cached_state(et(2026, 12, 17, 6)))          # 41 h old
            self.assertIsNone(kg.cached_state(et(2026, 12, 14, 6)))          # stamped in the future
            p.write_text(json.dumps({"season": 2026, "week": 15, "season_type": "regular"}))   # unstamped: mtime
            now = datetime.now(UTC)
            self.assertIsNotNone(kg.cached_state(now) if kg.calendar_season(now) == 2026 else {"x": 1})
            self.assertIsNone(kg.cached_state(now + timedelta(days=3)))
            self.assertEqual(kg.calendar_season(et(2027, 1, 15)), 2026)
            self.assertEqual(kg.calendar_season(et(2027, 3, 1)), 2027)

    def test_offseason_day(self):
        self.assertEqual(self.day(et(2027, 4, 15)), {"state": 1, "schedule": 1, "espn": 0, "lint": 0})

    def test_in_season_day_without_a_window(self):
        self.assertEqual(self.day(et(2026, 12, 1)), {"state": 1, "schedule": 1, "espn": 0, "lint": 0})

    def test_a_future_timestamp_does_not_suppress_refreshes(self):
        with tempfile.TemporaryDirectory() as d, patch.object(kg, "cache_dir", return_value=Path(d)):
            kg.net_mark("state", et(2027, 1, 12), True)                 # e.g. a --now dry run
            self.assertTrue(kg.net_due("state", et(2026, 12, 1), kg.STATE_MAX_AGE))
            kg.net_mark("state", et(2026, 12, 1, 6), True)
            self.assertFalse(kg.net_due("state", et(2026, 12, 1, 12), kg.STATE_MAX_AGE))

    def test_failing_endpoints_in_season_back_off_1_to_4_hours(self):
        c = self.day(et(2026, 12, 1), fail=True)
        # attempts at 0, +1, +2, +4, +4, +4, +4, +4 h: 8 a day, not 96 (or 24)
        self.assertEqual((c["state"], c["schedule"]), (8, 8))
        self.assertEqual(c["espn"], 0)

    def test_failing_endpoints_off_season_cost_no_more_than_success(self):
        ok = self.day(et(2027, 4, 15))
        bad = self.day(et(2027, 4, 15), fail=True)
        self.assertEqual((bad["state"], bad["schedule"]), (ok["state"], ok["schedule"]))
        self.assertEqual((bad["state"], bad["schedule"]), (1, 1))

    def test_after_the_last_scoring_week_failures_back_off_a_day(self):
        with tempfile.TemporaryDirectory() as d, patch.object(kg, "cache_dir", return_value=Path(d)), \
                patch.object(kg, "last_scoring_week", return_value=(17, "test")):
            (Path(d) / "nfl_state.json").write_text('{"season": 2026, "week": 18, "season_type": "regular", '
                                                    '"fetched": "2027-01-08T00:00:00Z"}')
            self.assertEqual(kg.failure_backoff(et(2027, 1, 8), 1), kg.OFFSEASON_BACKOFF)
            (Path(d) / "nfl_state.json").write_text('{"season": 2026, "week": 15, "season_type": "regular", '
                                                    '"fetched": "2026-12-15T00:00:00Z"}')
            self.assertEqual([kg.failure_backoff(et(2026, 12, 15), n) for n in (1, 2, 3, 4, 9)],
                             [timedelta(hours=h) for h in (1, 2, 4, 4, 4)])


class Sleep(unittest.TestCase):
    TEAMS = {"KC", "DET", "CIN", "SF", "PHI", "MIA", "BUF", "DAL", "GB"}

    def test_waking_inside_an_open_window_lints_at_once(self):
        k = next(g.kickoff for g in GAMES if g.week == 12 and g.kickoff.astimezone(ET).strftime("%a %H:%M") == "Sun 13:00")
        asleep = [(k - timedelta(hours=4), k - timedelta(minutes=37))]      # wake at 12:23 ET, off-grid
        r = kg.replay(GAMES, et(2026, 11, 28), et(2026, 12, 2), asleep=asleep, starter_teams=self.TEAMS)
        self.assertEqual(r["missed"], [])
        self.assertIn(asleep[0][1], [t for t, *_ in r["runs"]])              # ran on wake, not at 12:30

    def test_a_game_that_kicks_off_while_asleep_is_reported_not_hidden(self):
        k = next(g.kickoff for g in GAMES if g.week == 12 and g.kickoff.astimezone(ET).strftime("%a %H:%M") == "Sun 13:00")
        asleep = [(k - timedelta(hours=4), k + timedelta(minutes=5))]
        r = kg.replay(GAMES, et(2026, 11, 28), et(2026, 12, 2), asleep=asleep, starter_teams=self.TEAMS)
        self.assertEqual(r["missed"], [])
        self.assertTrue(r["slept_through"])
        self.assertTrue(all(g.kickoff == k for g in r["slept_through"]))

    def test_timer_catches_up_on_boot_and_login(self):
        timer = (HERE / "ff-inseason-gate.timer").read_text()
        self.assertIn("Persistent=true", timer)
        self.assertRegex(timer, r"(?m)^OnStartupSec=")


BAD_JSON = {  # what a broken or hand-edited cache file can hold
    "list": "[1, 2]",
    "string": '"abc"',
    "wrong types": '{"season": "abc", "week": "x", "season_type": 5, "fetched": 7}',
    "naive time": '{"season": 2026, "week": 13, "season_type": "regular", "fetched": "2026-12-01T00:00:00"}',
    "truncated": '{"season": 20',
    "binary": "\x00\xff\x00",
    "nested wrong": '{"state": [1], "schedule_2026": {"ok_at": 5, "failed_at": "x", "fails": "many", "season": "y"}}',
}


class MalformedCaches(unittest.TestCase):
    """Every cache file the gate reads, fed garbage: the documented exit code,
    at most one stderr line per file, never a traceback."""
    OFFSEASON = et(2026, 7, 15, 12)
    IDLE = et(2026, 12, 1, 12)                                   # in season, no game within 3 h
    SUN = next(g for g in GAMES if g.week == 13 and g.kickoff.astimezone(ET).strftime("%a %H:%M") == "Sun 13:00")

    def tick(self, now, files: dict, schedule: bool | bytes = True):
        import common
        import polars as pl
        kg._WARNED.clear()
        with tempfile.TemporaryDirectory() as d:
            cache = Path(d)
            if schedule is True:
                with (HERE / "testdata" / "schedule_2026.csv").open() as f:
                    import csv as _csv
                    pl.DataFrame(list(_csv.DictReader(f))).write_parquet(cache / "schedules_2026.parquet")
            elif schedule:
                (cache / "schedules_2026.parquet").write_bytes(schedule)
            for name, text in files.items():
                (cache / name).write_bytes(text.encode("latin-1") if isinstance(text, str) else text)
            err, out = io.StringIO(), io.StringIO()
            with patch.object(kg, "cache_dir", return_value=cache), patch.object(common, "CACHE", cache), \
                    patch.dict(os.environ, {"FF_SEASON_LOG_DIR": d}), \
                    patch.object(kg, "fetch_nfl_state", side_effect=OSError("offline")), \
                    patch.object(kg, "refresh_schedule", side_effect=OSError("offline")), \
                    patch.object(kg, "roster_inputs", return_value=({self.SUN.home}, "fp")), \
                    patch.object(kg, "run_inseason", side_effect=AssertionError("dry run")), \
                    patch.object(kg, "last_scoring_week", wraps=kg.last_scoring_week), \
                    redirect_stdout(out), patch("sys.stderr", err):
                code = kg.cmd_lint(now, dry_run=True)
        self.assertNotIn("Traceback", err.getvalue() + out.getvalue())
        return code, err.getvalue(), out.getvalue()

    def test_sleeper_state(self):
        for kind, text in BAD_JSON.items():
            with self.subTest(kind=kind):
                self.assertEqual(self.tick(self.OFFSEASON, {"nfl_state.json": text}, schedule=False)[0], 0)
                self.assertEqual(self.tick(self.IDLE, {"nfl_state.json": text})[0], 0)
                code, err, _ = self.tick(self.IDLE, {"nfl_state.json": text}, schedule=False)
                self.assertEqual(code, 4)                       # December: the calendar says in season
                self.assertLessEqual(sum("nfl_state.json" in ln for ln in err.splitlines()), 1)
        code, err, _ = self.tick(self.IDLE, {"nfl_state.json": BAD_JSON["naive time"]}, schedule=False)
        self.assertIn("nfl_state.json has an unusable fetched time; using the calendar", err)

    def test_backoff_record(self):
        for kind, text in BAD_JSON.items():
            with self.subTest(kind=kind):
                self.assertEqual(self.tick(self.OFFSEASON, {"kickoff_gate_net.json": text}, schedule=False)[0], 0)
                self.assertEqual(self.tick(self.IDLE, {"kickoff_gate_net.json": text})[0], 0)
                self.assertEqual(self.tick(self.IDLE, {"kickoff_gate_net.json": text}, schedule=False)[0], 4)

    def test_schedule_cache(self):
        import polars as pl
        buf = io.BytesIO()
        pl.DataFrame({"x": [1, 2]}).write_parquet(buf)                       # valid parquet, wrong columns
        wrong_cols = buf.getvalue()
        buf = io.BytesIO()
        pl.DataFrame({"game_id": ["a"], "game_type": ["REG"], "week": ["abc"], "gameday": ["not a date"],
                      "away_team": ["X"], "home_team": ["Y"]}).write_parquet(buf)
        bad_rows = buf.getvalue()
        for kind, blob in (("garbage", b"\x00\xffnot parquet"), ("truncated", wrong_cols[:20]),
                           ("wrong columns", wrong_cols), ("bad rows", bad_rows)):
            with self.subTest(kind=kind):
                self.assertEqual(self.tick(self.OFFSEASON, {}, schedule=blob)[0], 0)
                self.assertEqual(self.tick(self.IDLE, {}, schedule=blob)[0], 4)   # in season: unreadable = missing

    def test_league_settings_cache(self):
        for kind, text in {**BAD_JSON, "weeks wrong": '{"season": 2026, "matchup_periods": {"1": ["a"]}}',
                           "week 99": '{"season": 2026, "matchup_periods": {"1": [99]}}'}.items():
            with self.subTest(kind=kind):
                code, err, out = self.tick(self.IDLE, {"league_season_2026.json": text})
                self.assertEqual(code, 0)
                self.assertNotIn("league settings cached", out)          # fell back to .env or the default

    def test_roster_fingerprint_and_season_log(self):
        for kind, text in BAD_JSON.items():
            with self.subTest(kind=kind):
                code, _, out = self.tick(self.SUN.kickoff - timedelta(hours=2),
                                         {"kickoff_gate_2026.json": text, "season_log_2026.sqlite3": text})
                self.assertEqual(code, 0)
                self.assertIn("RUN:", out)                               # unreadable log: lint, the safe side


class Durability(unittest.TestCase):
    """Long outages and unwritable cache files: the gate never crashes and
    never calls the network more often than its cap."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / "cache"
        self.cache.mkdir()
        self.fb = Path(tmp.name) / "fallback.json"
        kg._WARNED.clear()
        for name, value in (("cache_dir", lambda: self.cache), ("_net_fallback_path", lambda: self.fb),
                            ("last_scoring_week", lambda *a, **k: (17, "test"))):
            p = patch.object(kg, name, value)
            p.start()
            self.addCleanup(p.stop)

    def day(self, start, fail=True, schedule=GAMES):
        calls = {"state": 0, "schedule": 0}

        def state():
            calls["state"] += 1
            if fail:
                raise OSError("down")
            return {"season": 2026, "week": 13, "season_type": "regular"}

        def sched(season):
            calls["schedule"] += 1
            if fail:
                raise OSError("down")
        codes, err = {}, io.StringIO()
        with patch.object(kg, "fetch_nfl_state", state), patch.object(kg, "refresh_schedule", sched), \
                patch.object(kg, "read_schedule", return_value=schedule), \
                patch.object(kg, "roster_inputs", return_value=(None, None)), \
                patch.object(kg, "logged_lints", return_value=[]), \
                redirect_stdout(io.StringIO()), patch("sys.stderr", err):
            for i in range(96):
                c = kg.cmd_lint(start + timedelta(minutes=15 * i), dry_run=True)
                codes[c] = codes.get(c, 0) + 1
        self.assertNotIn("Traceback", err.getvalue())
        return calls, codes, err.getvalue()

    def test_ten_thousand_failures_then_recovery(self):
        t = et(2026, 11, 1)
        for i in range(10_000):
            self.assertTrue(kg.net_mark("state", t + timedelta(seconds=i), False))
        rec = kg._net_load()["state"]
        self.assertEqual(rec["fails"], kg.MAX_FAILS)
        self.assertEqual(kg.failure_backoff(et(2026, 12, 1), rec["fails"]), kg.NET_BACKOFF_CAP)
        calls, codes, _ = self.day(et(2026, 12, 1), fail=False)     # network back
        self.assertEqual((calls["state"], calls["schedule"]), (1, 1))
        self.assertEqual(kg._net_load()["state"]["fails"], 0)
        self.assertEqual(set(codes), {0})

    def test_any_stored_failure_count_loads(self):
        for fails in (10 ** 6, 2 ** 70, -5, "9" * 5000, "-3", 1e30, None, "abc", [1], {"x": 1}, True):
            with self.subTest(fails=str(fails)[:20]):
                kg._net_path().write_text(json.dumps({"state": {"failed_at": "2026-11-30T00:00:00+00:00",
                                                                 "fails": fails}}))
                kg.net_due("state", et(2026, 12, 1), kg.STATE_MAX_AGE)
                kg.failure_backoff(et(2026, 12, 1), fails)
                self.assertTrue(kg.net_mark("state", et(2026, 12, 1), False))
                self.assertLessEqual(kg._net_load()["state"]["fails"], kg.MAX_FAILS)

    def _break(self, path: Path, how: str):
        if how == "directory":
            path.mkdir()
        else:
            path.write_text("{}")
            path.chmod(0)
            self.addCleanup(path.chmod, 0o600)

    @unittest.skipIf(os.geteuid() == 0, "root ignores file modes")
    def test_unwritable_backoff_record_uses_the_fallback(self):
        for how in ("directory", "mode 000"):
            with self.subTest(how=how):
                for f in self.cache.iterdir():
                    f.chmod(0o700) if f.is_dir() else f.chmod(0o600)
                    (f.rmdir() if f.is_dir() else f.unlink())
                self.fb.unlink(missing_ok=True)
                kg._WARNED.clear()
                self._break(kg._net_path(), how)
                calls, codes, err = self.day(et(2027, 7, 15), schedule=[])          # July, network down
                self.assertEqual((calls["state"], calls["schedule"]), (1, 1))
                self.assertEqual(codes, {0: 96})
                self.assertEqual(err.count("cannot be written; keeping the back-off record in"), 1)
                calls, codes, _ = self.day(et(2026, 12, 1))                         # in season: the cap holds
                self.assertLessEqual(max(calls.values()), 8)

    @unittest.skipIf(os.geteuid() == 0, "root ignores file modes")
    def test_read_only_record_with_a_readable_old_copy_still_backs_off(self):
        kg._net_path().write_text(json.dumps({"state": {"ok_at": "2026-11-20T00:00:00+00:00", "fails": 0}}))
        kg._net_path().chmod(0o444)
        self.addCleanup(kg._net_path().chmod, 0o600)
        calls, codes, err = self.day(et(2026, 12, 1))            # in season, network down
        self.assertLessEqual(max(calls.values()), 8)
        self.assertEqual(codes, {0: 96})

    def test_a_working_cache_write_removes_the_fallback(self):
        self.fb.write_text(json.dumps({"state": {"failed_at": "2027-01-20T00:00:00+00:00", "fails": 3}}))
        self.assertTrue(kg.net_mark("state", et(2026, 12, 1), True))
        self.assertFalse(self.fb.exists())
        self.assertEqual(kg._net_load()["state"]["fails"], 0)

    @unittest.skipIf(os.geteuid() == 0, "root ignores file modes")
    def test_nothing_writable_means_no_network_calls(self):
        self._break(kg._net_path(), "directory")
        self.fb.mkdir()
        calls, codes, err = self.day(et(2027, 7, 15), schedule=[])
        self.assertEqual((calls["state"], calls["schedule"]), (0, 0))
        self.assertEqual(codes, {0: 96})
        self.assertEqual(err.count("cannot write the network back-off record anywhere"), 1)

    @unittest.skipIf(os.geteuid() == 0, "root ignores file modes")
    def test_unwritable_roster_fingerprint(self):
        sun = next(g for g in GAMES if g.week == 13 and g.kickoff.astimezone(ET).strftime("%a %H:%M") == "Sun 13:00")
        for how in ("directory", "mode 000"):
            with self.subTest(how=how):
                p = Path(self.cache) / f"x-{how.replace(' ', '')}.json"
                self._break(p, how)
                kg._WARNED.clear()
                with patch("sys.stderr", io.StringIO()) as err:
                    self.assertIsNone(kg.observe(2026, "fp", sun.kickoff - timedelta(hours=2), p))
                self.assertIn("cannot be written; roster changes are not tracked", err.getvalue())
                # None = unknown change time: one passing lint covers the window, no re-lint every tick
                lint = sun.kickoff - timedelta(hours=2)
                self.assertFalse(kg.decide(lint + timedelta(minutes=30), GAMES, {sun.home}, [(lint, "PASS")], None).run)
        with patch.object(kg, "state_path", lambda s: Path(self.cache) / "x-directory.json"), \
                patch.object(kg, "current_season", return_value=2026), \
                patch.object(kg, "load_games", return_value=GAMES), \
                patch.object(kg, "roster_inputs", return_value=({sun.home}, "fp")), \
                patch.object(kg, "logged_lints", return_value=[]), \
                redirect_stdout(io.StringIO()), patch("sys.stderr", io.StringIO()):
            self.assertEqual(kg.cmd_lint(sun.kickoff - timedelta(hours=2), dry_run=True), 0)


class Install(unittest.TestCase):
    """install.sh against a temporary systemd user dir and a fake systemctl: nothing is installed."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dest = self.root / "cfg" / "systemd" / "user"
        self.dest.mkdir(parents=True)
        self.log = self.root / "systemctl.log"
        fake = self.root / "systemctl"
        fake.write_text(f'#!/usr/bin/env bash\necho "$*" >> {self.log}\n'
                        '[ "$2" = is-enabled ] && [ "$3" = ff-inseason-thu.timer ] && exit 0\n'
                        '[ "$2" = is-enabled ] && exit 1\nexit 0\n')
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        for u in ("ff-inseason-thu.timer", "ff-inseason-mon.timer", "ff-inseason@.service"):
            (self.dest / u).write_text(f"# old {u}\n")

    def run_sh(self, *args, stdin=None):
        env = {**os.environ, "XDG_CONFIG_HOME": str(self.root / "cfg"), "SYSTEMCTL": str(self.root / "systemctl")}
        return subprocess.run(["bash", str(HERE / "install.sh"), *args], env=env, capture_output=True,
                              text=True, timeout=60, stdin=subprocess.DEVNULL)

    @unittest.skipUnless((HERE.parents[2] / ".venv-league-sim" / "bin" / "python").exists(), "--apply needs the venv")
    def test_apply_backs_up_old_units_and_restore_puts_them_back(self):
        r = self.run_sh("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        backups = sorted(self.dest.glob("ff-inseason-backup-*"))
        self.assertEqual(len(backups), 1)
        b = backups[0]
        self.assertEqual(sorted(p.name for p in b.iterdir()),
                         ["enabled.txt", "ff-inseason-mon.timer", "ff-inseason-thu.timer", "ff-inseason@.service"])
        self.assertEqual((b / "enabled.txt").read_text().split(), ["ff-inseason-thu.timer"])
        self.assertFalse((self.dest / "ff-inseason-thu.timer").exists())
        self.assertTrue((self.dest / "ff-inseason-gate.timer").exists())
        self.assertIn("@REPO@", (HERE / "ff-inseason-gate.service").read_text())
        self.assertNotIn("@REPO@", (self.dest / "ff-inseason-gate.service").read_text())
        self.assertIn("enable-linger", r.stdout)
        r = self.run_sh("--remove")                    # not a tty: says how to restore
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"--restore {b}", r.stdout)
        self.assertFalse((self.dest / "ff-inseason-gate.timer").exists())
        r = self.run_sh("--restore")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.dest / "ff-inseason@.service").read_text(), "# old ff-inseason@.service\n")
        self.assertIn("--user enable --now ff-inseason-thu.timer", self.log.read_text())

    def test_dry_run_changes_nothing(self):
        r = self.run_sh()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("back up and remove older", r.stdout)
        self.assertFalse(list(self.dest.glob("ff-inseason-backup-*")))
        self.assertFalse(self.log.exists())


class Units(unittest.TestCase):
    def test_gate_timer_is_every_15_minutes_and_services_call_the_gate(self):
        timer = (HERE / "ff-inseason-gate.timer").read_text()
        self.assertRegex(timer, r"(?m)^OnCalendar=\*-\*-\* \*:00/15:00$")
        self.assertIn("Unit=ff-inseason-gate.service", timer)
        self.assertIn("kickoff_gate.py lint", (HERE / "ff-inseason-gate.service").read_text())
        self.assertIn("kickoff_gate.py tue", (HERE / "ff-inseason-tue.service").read_text())
        for f in HERE.glob("ff-inseason*"):
            self.assertNotRegex(f.read_text(), r"inseason\.py (thu|sun|mon)\b", f.name)
        install = (HERE / "install.sh").read_text()
        self.assertIn("TIMERS=(ff-inseason-gate ff-inseason-tue)", install)
        self.assertFalse(list(HERE.glob("ff-inseason-thu.timer")))


if __name__ == "__main__":
    unittest.main()
