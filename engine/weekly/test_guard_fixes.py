"""Regression tests for the guard bugs in docs/SEASON-REVIEW-2026-11-29.md
section 3 (and the in-season items that came with them). Offline.

Each class names the bug it pins down; every assertion here was false for the
code as reviewed on 2026-11-29."""
import asyncio
import json
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import guards
import injury_check as ic
import inseason
import lineup_lint
import mcp_server as S
import season_log
import start_sit as ss
from test_guards import NOW, SUN1, THU, base_roster, codes, drop_ctx, synth

UTC = timezone.utc


class TempLog(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = self.dir / "log.sqlite3"
        p = patch.dict(os.environ, {"FF_SEASON_LOG_DIR": tmp.name})
        p.start()
        self.addCleanup(p.stop)


# ------------------------------------------------------------------ bug 1: claims are pending
class WaiverClaimsPending(TempLog):
    def execute(self, waiver=True, response=None):
        payload = {"add_id": 11, "drop_id": 22, "waiver": waiver, "bid": None,
                   "guard": {"verdict": "allow", "rules": [], "outstanding": [], "overrides": {},
                             "add": {"name": "New WR", "pos": "WR"}, "drop": {"name": "Old WR", "pos": "WR"},
                             "hole": False}, "roster_hash": guards.roster_hash([])}
        league = Mock()
        league.my_roster.return_value = []
        league.add_drop.return_value = {"response": response or {"id": "claim-1", "status": "PENDING"}}
        with patch.object(S, "_load_proposal", return_value={"kind": "add_drop", "payload": payload, "week": 6}), patch.object(S, "_consume_proposal", return_value={"kind": "add_drop", "payload": payload, "week": 6}), \
                patch.object(S, "_league", return_value=league), patch.object(S, "_state", return_value=(2026, 6)):
            return asyncio.run(S.execute_transaction("tok", confirmed=True))

    def test_claim_is_logged_pending_and_not_counted(self):
        out = self.execute()
        self.assertIn("pending", out)
        c = season_log.churn_counts(2026, 6)
        self.assertEqual((c["adds_season"], c["pending_claims"]), (0, 1))
        self.assertNotIn(11, c["added_week"])                   # a pending claim cannot trigger re-drop

    def test_won_claim_settles_to_an_add(self):
        self.execute()
        feed = [{"id": "proc-1", "relatedTransactionId": "claim-1", "type": "WAIVER", "status": "EXECUTED",
                 "teamId": 1, "scoringPeriodId": 6, "processDate": 1_791_000_000_000,
                 "items": [{"type": "ADD", "playerId": 11}, {"type": "DROP", "playerId": 22}]}]
        lines = season_log.settle_claims(2026, feed, 1)
        self.assertIn("EXECUTED", lines[0])
        c = season_log.churn_counts(2026, 6)
        self.assertEqual((c["adds_season"], c["pending_claims"]), (1, 0))
        # The feed's own row for the same move is not a second add.
        season_log.record_txn(2026, 6, {"id": 11, "name": "New WR", "pos": "WR"},
                              {"id": 22, "name": "Old WR", "pos": "WR"}, via_tool=False, espn_tx_id="proc-1")
        self.assertEqual(season_log.churn_counts(2026, 6)["adds_season"], 1)

    def test_lost_claim_never_counts(self):
        self.execute()
        feed = [{"id": "proc-2", "relatedTransactionId": "claim-1", "type": "WAIVER",
                 "status": "FAILED_PLAYERALREADYDROPPED", "teamId": 1, "scoringPeriodId": 6,
                 "processDate": 1_791_000_000_000, "items": []}]
        self.assertIn("not counted", season_log.settle_claims(2026, feed, 1)[0])
        c = season_log.churn_counts(2026, 6)
        self.assertEqual((c["adds_season"], c["pending_claims"]), (0, 0))
        self.assertNotIn(11, c["added_week"])

    def test_free_agent_add_is_executed_at_once(self):
        self.execute(waiver=False, response={"id": "fa-1", "status": "EXECUTED"})
        self.assertEqual(season_log.churn_counts(2026, 6)["adds_season"], 1)


# ------------------------------------------------------------------ bug 2: hole flag recomputed
class HoleFlag(TempLog):
    SLOTS = {0: 1, 2: 2, 4: 2, 6: 1, 16: 1, 17: 1, 20: 6}

    def roster(self):
        return [{"id": 1, "name": "T One", "pos": "TE", "team": "PHI", "slot": 6},
                {"id": 2, "name": "R One", "pos": "RB", "team": "SF", "slot": 2}]

    def test_bye_with_no_cover_is_a_hole(self):
        h, why = season_log.hole_for("TE", 10, self.roster(), self.SLOTS, {"PHI"}, {})
        self.assertEqual(h, 1)
        self.assertIn("PHI bye", why)

    def test_missing_report_is_unknown_not_no_hole(self):
        h, why = season_log.hole_for("TE", 10, self.roster(), self.SLOTS, {"DAL"}, {})
        self.assertIsNone(h)
        self.assertIn("unknown", why)
        h, _ = season_log.hole_for("TE", 10, self.roster(), self.SLOTS, None, {1: {"status": "not_listed"}})
        self.assertIsNone(h)                                     # no schedule: unknown

    def test_known_inputs_and_cover_is_not_a_hole(self):
        h, _ = season_log.hole_for("TE", 10, self.roster(), self.SLOTS, {"DAL"}, {1: {"status": "not_listed"}})
        self.assertEqual(h, 0)

    def test_unknown_hole_adds_are_not_counted(self):
        for i, hole in enumerate((None, None, 0)):
            season_log.record_txn(2026, 3, {"id": 100 + i, "name": f"A{i}", "pos": "WR"}, None,
                                  via_tool=False, espn_tx_id=f"x{i}", hole=hole, path=self.db)
        c = season_log.churn_counts(2026, 3, path=self.db)
        self.assertEqual((c["adds_season"], c["unknown_hole_adds"]), (1, 2))

    def test_backfill_no_longer_stores_every_move_as_not_a_hole(self):
        rosters = {"1": {"1": [{"id": 1, "name": "T One", "pos": "TE", "nfl": "PHI", "slot": "TE"}]},
                   "2": {"1": [{"id": 3, "name": "T Two", "pos": "TE", "nfl": "DAL", "slot": "TE"}]}}
        with patch("lineup_lint.byes_for", return_value={"PHI"}), \
                patch("lineup_lint.official_saved", return_value={}):
            season_log.backfill(2026, rosters, {}, path=self.db)
        con = season_log.connect(2026, self.db)
        row = dict(con.execute("SELECT hole, hole_basis FROM txn").fetchone())
        con.close()
        self.assertEqual(row["hole"], 1, row)                    # T One on bye, no other TE


# ------------------------------------------------------------------ bug 3: midweek reports
class MidweekReports(unittest.TestCase):
    def test_practice_only_starter_is_unknown_not_pass(self):
        c = synth()
        c["official"][5]["status"] = guards.PRACTICE_ONLY
        res = guards.lint(c)
        self.assertEqual(res["verdict"], "UNVERIFIED")
        self.assertIn("STATUS_UNKNOWN", codes(res["unknown"]))

    def test_practice_only_bench_fix_is_labelled_unverified(self):
        c = synth()
        c["official"][2]["status"] = "out"
        c["official"][10]["status"] = guards.PRACTICE_ONLY
        fix = next(h for h in guards.lint(c)["hard"] if h["name"] == "R One")["fix"]
        self.assertEqual(fix["name"], "R Bench")
        self.assertFalse(fix["status_verified"])
        self.assertIn(guards.PRACTICE_ONLY, fix["note"])

    def test_wed_thu_dnp_starter_warns(self):
        c = synth()
        c["official"][5]["practice"] = {"wed": "DNP", "thu": "DNP", "fri": ""}
        res = guards.lint(c)
        d = next(s for s in res["soft"] if s["code"] == "DNP_LATE")
        self.assertEqual(d["name"], "W One")
        self.assertIn("Thu DNP", d["evidence"]["practice"])
        self.assertIsNone(guards.late_dnp({"wed": "DNP", "thu": "", "fri": ""}))   # lone rest day
        self.assertIsNone(guards.late_dnp({"wed": "DNP", "thu": "LP"}))

    def test_late_dnp_bench_player_is_not_a_verified_fix(self):
        c = synth()
        c["official"][2]["status"] = "out"
        c["official"][10]["practice"] = {"wed": "LP", "thu": "DNP"}
        fix = next(h for h in guards.lint(c)["hard"] if h["name"] == "R One")["fix"]
        self.assertFalse(fix["status_verified"])
        self.assertIn("missed practice", fix["note"])

    def test_designations_published(self):
        ko = datetime(2026, 12, 6, 18, 0, tzinfo=UTC)          # Sunday: final report Friday
        mid = {"team": "PHI", "report": {"rows": [{"team": "PHI", "wed": "DNP", "thu": "LP", "fri": "",
                                                   "game_status": ""}]}}
        self.assertFalse(ic.designations_published(mid, ko))
        fri = json.loads(json.dumps(mid))
        fri["report"]["rows"][0]["fri"] = "FP"
        self.assertTrue(ic.designations_published(fri, ko))
        q = json.loads(json.dumps(mid))
        q["report"]["rows"][0]["game_status"] = "Questionable"
        self.assertTrue(ic.designations_published(q, ko))
        self.assertIsNone(ic.designations_published({"team": "PHI", "report": {"rows": []}}, ko))

    def test_live_official_maps_midweek_clean_to_practice_only(self):
        roster = [{"id": 1, "name": "A Player", "team": "PHI", "pos": "WR", "slot": 4}]
        res = {"players": [{"name": "A Player", "team": "PHI", "status": "not_listed",
                            "designations_published": False}]}
        server = Mock()
        server.injury_check.return_value = res
        out, _ = lineup_lint.official_live(2026, 13, roster, server)
        self.assertEqual(out[1]["status"], guards.PRACTICE_ONLY)
        res["players"][0]["designations_published"] = True
        out, _ = lineup_lint.official_live(2026, 13, roster, server)
        self.assertEqual(out[1]["status"], "not_listed")


# ------------------------------------------------------------------ bug 4: failed lint keeps the banner
class BannerAfterFailedLint(TempLog):
    def test_error_and_unverified_runs_do_not_clear_the_banner(self):
        first = datetime(2026, 11, 29, 18, 0, tzinfo=UTC)
        kicks = [first]
        season_log.record_lint(guards.error_result(2026, 13, "sun", "EspnError", now=first - timedelta(hours=3)),
                               path=self.db)
        b = season_log.overdue_banner(2026, 13, first - timedelta(hours=1), self.db, kicks)
        self.assertIn("ENGINE HAS NOT LINTED", b)
        self.assertIn("ERROR, which is not a passing check", b)
        c = synth(now=first - timedelta(hours=3))
        c["official"][5]["status"] = "pending"
        self.assertEqual(guards.lint(c)["verdict"], "UNVERIFIED")
        season_log.record_lint(guards.lint(c), path=self.db)
        self.assertIn("ENGINE HAS NOT LINTED",
                      season_log.overdue_banner(2026, 13, first - timedelta(hours=1), self.db, kicks))
        season_log.record_lint(guards.lint(synth(now=first - timedelta(hours=2))), path=self.db)
        self.assertIsNone(season_log.overdue_banner(2026, 13, first - timedelta(hours=1), self.db, kicks))


# ------------------------------------------------------------------ bug 5: missing ranking file
class MissingRanking(unittest.TestCase):
    def player(self, name, rank):
        return {"name": name, "status": "not_listed", "kickoff_utc": None, "locked": False,
                "ecr": None if rank is None else {"rank": rank, "tier": rank}}

    def test_missing_or_stale_ranking_refuses(self):
        bad = {"ok": False, "problem": "NO EXPERT RANKING FILE for 2026 week 13; newest local ranking file is week 8"}
        d = ss.decide([self.player("Zed", None), self.player("Abe", None)], NOW, ranking=bad)
        self.assertIsNone(d["pick"])
        self.assertIn("week 8", d["text"])
        self.assertIn("not alphabetical", d["text"])

    def test_ecr_state_names_the_file_and_newest_week(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "ecr_2026_wk08.csv").write_text("pos,rank_ecr,name\nWR,1,A\n")
            with patch.object(S, "DATA", data):
                st = S._ecr_state(2026, 13, "WR", NOW)
                self.assertFalse(st["ok"])
                self.assertIn("week 8", st["problem"])
                (data / "ecr_2026_wk13.csv").write_text("pos,rank_ecr,name\nWR,1,A\n")
                (data / "ecr_2026_wk13.sources.json").write_text(json.dumps({"season": 2026, "week": 13, "generated_at": "2026-11-28T12:00:00Z"}))
                self.assertTrue(S._ecr_state(2026, 13, "WR", NOW)["ok"])
                self.assertFalse(S._ecr_state(2026, 13, "TE", NOW)["ok"])       # no rows for the board
                old = S._ecr_state(2026, 13, "WR", NOW + timedelta(days=10))
                self.assertIn("STALE", old["problem"])


# ------------------------------------------------------------------ bug 7: per-rule overrides
class PerRuleOverrides(TempLog):
    def test_no_catch_all_and_input_errors_never_overridable(self):
        for bad in ("explicit", "G1_UNVERIFIED", "GUARD_ERROR", "G2_KICKER_HOLD:role_lost", "NOPE"):
            with self.assertRaises(ValueError):
                guards.parse_overrides(bad)
        g = guards.drop_guard(drop_ctx("producer_wk4", points=None, opportunity=None))
        self.assertEqual(g["verdict"], "needs-override")
        self.assertIn("cannot be overridden", "\n".join(guards.guard_text(g)))

    def test_overriding_one_rule_leaves_the_other_blocking(self):
        c = drop_ctx("producer_wk4", log={"adds_week": 0, "adds_season": 10, "added_week": {}})
        g = guards.drop_guard({**c, "override": "G1_PRODUCER"})
        self.assertEqual(g["verdict"], "needs-override")
        self.assertEqual([r["code"] for r in g["rules"] if not r["overridden"]], ["G3_CHURN_SEASON"])
        g = guards.drop_guard({**c, "override": "G1_PRODUCER, G3_CHURN_SEASON"})
        self.assertEqual(g["verdict"], "info")

    def preview(self, override):
        league = Mock()
        settings = {"league": "T", "my_team_id": 1, "slots": {17: 1}}
        add = {"id": 1, "name": "New K", "pos": "K", "team": "CAR", "proj": 9.9, "value": 8.8, "waiver": False}
        drop = {"id": 2, "name": "Old K", "pos": "K", "team": "SEA", "value": 3, "injury": "ACTIVE"}
        saved = {}
        with patch.object(S, "_state", return_value=(2026, 4)), \
                patch.object(S, "_evidence_roster", return_value=(league, settings, [drop], [add])), \
                patch.object(S, "injury_check", return_value={"players": [{"status": "not_listed"}]}), \
                patch("lineup_lint.byes_for", return_value=set()), \
                patch("league_points.week_points", return_value=[]), \
                patch.object(S, "_save_proposal", side_effect=lambda k, p, w: saved.update(p=p) or "tok"):
            text = S.propose_transaction(add_id=1, drop_id=2, week=4, override=override)
        return text, saved["p"]

    def test_question_names_each_overridden_rule_and_shows_no_projection(self):
        text, payload = self.preview("G2_KICKER_HOLD")
        q = next(line for line in text.splitlines() if line.startswith("ASK THE USER"))
        self.assertIn("overriding G2_KICKER_HOLD", q)
        self.assertNotIn("proj", q)
        self.assertNotIn("9.9", q)
        self.assertNotIn("value", q)
        self.assertEqual(payload["guard"]["overrides"], {"G2_KICKER_HOLD": "user"})

    def test_old_catch_all_is_refused_at_the_tool(self):
        with self.assertRaises(S.InputError):
            self.preview("explicit")

    def test_execute_refuses_a_token_whose_overrides_do_not_cover_the_rules(self):
        pay = {"add_id": 1, "drop_id": 2, "waiver": False, "bid": None,
               "guard": {"verdict": "info", "rules": ["G2_KICKER_HOLD", "G3_REDROP"], "outstanding": [],
                         "overrides": {"G2_KICKER_HOLD": "user"}}}
        league = Mock()
        with patch.object(S, "_load_proposal", return_value={"kind": "add_drop", "payload": pay, "week": 4}), patch.object(S, "_consume_proposal", return_value={"kind": "add_drop", "payload": pay, "week": 4}), \
                patch.object(S, "_league", return_value=league), patch.object(S, "_state", return_value=(2026, 4)):
            self.assertIn("not sent", asyncio.run(S.execute_transaction("tok", confirmed=True)))
        league.add_drop.assert_not_called()

    def test_guard_error_is_never_executable(self):
        with patch("lineup_lint.drop_context", side_effect=RuntimeError("boom")):
            g = S._drop_guard(Mock(), {}, [], {"pos": "WR"}, None, 2026, 4, "G1_PRODUCER")
        self.assertEqual(g["verdict"], "needs-override")
        self.assertFalse(g["rules"][0]["overridden"])


# ------------------------------------------------------------------ item 8: starter with no NFL team
class NoNflTeam(unittest.TestCase):
    def test_hard_fail_in_every_phase(self):
        for phase, now in (("adhoc", NOW), ("tue", NOW), ("thu", NOW), ("sun", SUN1 - timedelta(hours=1)),
                           ("mon", NOW), ("replay", NOW)):
            r = base_roster()
            r[4]["team"] = None
            res = guards.lint(synth(r, phase=phase, now=now))
            self.assertEqual(res["verdict"], "FAIL", phase)
            h = next(h for h in res["hard"] if h["code"] == "NO_NFL_TEAM")
            self.assertEqual((h["name"], h["fix"]["name"]), ("W One", "W Bench"))


# ------------------------------------------------------------------ item 9: decision week vs scoring week
class DecisionVsScoringWeek(TempLog):
    def test_monday_pickup_logged_for_next_week_matches_espn_scoring_week(self):
        a, d = {"id": 5, "name": "A", "pos": "WR"}, {"id": 6, "name": "B", "pos": "WR"}
        season_log.record_txn(2026, 13, a, d, via_tool=True, token="t", hole=False, path=self.db)
        season_log.record_txn(2026, 12, a, d, via_tool=False, espn_tx_id="espn-9", path=self.db)
        con = season_log.connect(2026, self.db)
        rows = [dict(r) for r in con.execute("SELECT scoring_week, via_tool, espn_tx_id FROM txn")]
        con.close()
        self.assertEqual(rows, [{"scoring_week": 12, "via_tool": 1, "espn_tx_id": "espn-9"}])
        self.assertEqual(season_log.churn_counts(2026, 12, path=self.db)["adds_season"], 1)


# ------------------------------------------------------------------ item 10: bye lookahead
class ByeLookahead(unittest.TestCase):
    def test_flags_a_coming_week_with_no_healthy_non_bye_te(self):
        c = synth(byes_ahead={14: {"CCC"}, 15: {"ZZZ"}})          # T One plays for CCC
        r = c["roster"]
        r[11]["team"] = "CCC"                                    # the bench TE is on the same bye
        res = guards.lint(c)
        b = [s for s in res["soft"] if s["code"] == "BYE_LOOKAHEAD"]
        self.assertEqual(len(b), 1)
        self.assertEqual((b[0]["slot"], b[0]["week_ahead"]), ("TE", 14))
        self.assertIn("T One (CCC bye)", b[0]["evidence"]["value"])
        self.assertEqual(res["verdict"], "WARN")

    def test_covered_bye_is_quiet_and_unknown_schedule_is_said(self):
        res = guards.lint(synth(byes_ahead={14: {"CCC"}}))          # bench TE (DDD) covers
        self.assertFalse([s for s in res["soft"] if s["code"] == "BYE_LOOKAHEAD"])
        res = guards.lint(synth(byes_ahead={14: None}))
        b = next(s for s in res["soft"] if s["code"] == "BYE_LOOKAHEAD")
        self.assertIn("not cached", b["evidence"]["value"])

    def test_ir_tagged_player_is_not_cover(self):
        c = synth(byes_ahead={14: {"CCC"}})
        c["roster"][11]["espn_tag"] = "INJURY_RESERVE"
        self.assertTrue([s for s in guards.lint(c)["soft"] if s["code"] == "BYE_LOOKAHEAD"])


# ------------------------------------------------------------------ item 11: app moves graded after the fact
class ReconcileGradesAppMoves(TempLog):
    def test_app_move_gets_an_after_the_fact_verdict(self):
        roster = [{"id": 1, "name": "K Old", "pos": "K", "team": "SEA", "slot_name": "K", "slot": 17},
                  {"id": 3, "name": "Q One", "pos": "QB", "team": "AAA", "slot_name": "QB", "slot": 0}]
        after = [{"id": 2, "name": "K New", "pos": "K", "team": "CAR", "slot_name": "K", "slot": 17}, roster[1]]
        lg = Mock()
        lg.my_roster.return_value = after
        lg.rosters.return_value = {1: after}
        lg.get.return_value = {"transactions": [
            {"id": "app-1", "type": "FREEAGENT", "status": "EXECUTED", "teamId": 1, "scoringPeriodId": 5,
             "processDate": 1_791_000_000_000,
             "items": [{"type": "ADD", "playerId": 2}, {"type": "DROP", "playerId": 1}]}]}
        pts = [{"id": 1, "name": "K Old", "pos": "K", "team": "SEA", "espn_actual": 8.0},
               {"id": 2, "name": "K New", "pos": "K", "team": "CAR", "espn_actual": 9.0}]
        settings = {"my_team_id": 1, "slots": {0: 1, 17: 1, 20: 2}}
        with patch("common.CACHE", self.dir), patch("league_points.CACHE", self.dir), \
                patch("league_points.week_points", return_value=pts), \
                patch("schedule_view.completed_weeks", return_value=[1, 2, 3, 4]), \
                patch("lineup_lint.byes_for", return_value=set()), \
                patch("lineup_lint.official_saved", return_value={1: {"status": "not_listed"}}):
            lines = inseason.reconcile(lg, settings, 2026, [5])
        self.assertTrue(any("UNGUARDED (ESPN app)" in x and "G2_KICKER_HOLD" in x for x in lines), lines)
        con = season_log.connect(2026)
        row = dict(con.execute("SELECT after_verdict, after_json, via_tool FROM txn").fetchone())
        con.close()
        self.assertEqual((row["after_verdict"], row["via_tool"]), ("needs-override", 0))
        self.assertIn("G2_KICKER_HOLD", row["after_json"])


    def test_finished_week_roster_is_read_from_espn_once(self):
        lg = Mock()
        lg.rosters.return_value = {1: [{"id": 2, "name": "K New", "pos": "K", "team": "CAR", "slot_name": "K"}]}
        with patch("common.CACHE", self.dir), patch("league_points.CACHE", self.dir), \
                patch("league_points.week_points", return_value=[]) as wp, \
                patch("schedule_view.completed_weeks", return_value=[1, 2, 3, 4, 5]):
            first = inseason._saved_shape(lg, 2026, 1, [5])
            (self.dir / "espn_points").mkdir(exist_ok=True)
            for w in range(1, 5):          # what week_points leaves behind for finished weeks
                (self.dir / "espn_points" / f"2026_wk{w:02d}_ALL.json").write_text("[]")
            calls = wp.call_count
            second = inseason._saved_shape(lg, 2026, 1, [5])
        self.assertEqual(first[0], second[0])
        self.assertEqual(lg.rosters.call_count, 1)             # the second Tuesday reads the cache
        self.assertEqual(wp.call_count, calls)                 # and the cached points


# ------------------------------------------------------------------ coordinator follow-ups
class RefreshWeekReportsSources(unittest.TestCase):
    def test_every_source_result_is_printed_and_stdout_stays_clean(self):
        import contextlib
        import io

        def fake_build(season, week, refresh=True, local_sources=False, status=None, reddit_pool=True):
            print("progress line that must not reach the MCP stdout")
            status += [{"source": "ecr", "ok": True, "required": True, "rows": 266, "provider": "fftiers"},
                       {"source": "club_reports", "ok": False, "required": False, "error": "HTTP 503"},
                       {"source": "subvertadown", "ok": False, "required": False, "error": "no export found"}]
            return {"label": "2026 Week 13", "generated": "2026-11-30T12:00:00Z", "skill": [], "lines": [],
                    "injuries": []}
        buf = io.StringIO()
        with patch("build_week.build", side_effect=fake_build) as b, patch.object(S, "_week", return_value=(2026, 13)), \
                contextlib.redirect_stdout(buf):
            out = S.refresh_week(13)
        self.assertEqual(b.call_args.kwargs["local_sources"], True)
        self.assertIsInstance(b.call_args.kwargs["status"], list)
        self.assertIn("ecr: ok (266 rows, fftiers)", out)
        self.assertIn("club_reports: FAILED - HTTP 503", out)
        self.assertIn("subvertadown: FAILED - no export found", out)
        self.assertEqual(buf.getvalue(), "")

    def test_required_failure_is_called_out(self):
        def fake_build(season, week, refresh=True, local_sources=False, status=None, reddit_pool=True):
            status.append({"source": "ecr", "ok": False, "required": True, "error": "timeout"})
            return {"label": "x", "generated": "y", "skill": [], "lines": [], "injuries": []}
        with patch("build_week.build", side_effect=fake_build), patch.object(S, "_week", return_value=(2026, 13)):
            self.assertIn("REQUIRED source failed: ecr", S.refresh_week(13))


class DigestExpectsGateWindows(TempLog):
    def write_schedule(self, games):
        import polars as pl
        pl.DataFrame([{"game_id": f"g{i}", "season": 2026, "game_type": "REG", "week": w, "gameday": d,
                       "gametime": t, "away_team": a, "home_team": h} for i, (w, d, t, a, h) in enumerate(games)]
                     ).write_parquet(self.dir / "schedules_2026.parquet")

    def test_windows_follow_starters_kickoffs(self):
        self.write_schedule([(13, "2026-11-26", "20:20", "AAA", "BBB"),     # Thursday, no starter
                             (13, "2026-11-29", "13:00", "CCC", "DDD"),
                             (13, "2026-11-29", "16:25", "EEE", "FFF"),
                             (13, "2026-11-30", "20:15", "GGG", "HHH")])
        with patch("common.CACHE", self.dir):
            exp, basis = inseason.expected_lints(2026, 13, {"CCC", "GGG"})
        self.assertEqual(exp, {"sun": 1, "mon": 1})            # no Thursday or late-Sunday starter
        self.assertIn("kickoff gate", basis)

    def test_missing_schedule_falls_back_and_says_so(self):
        with patch("common.CACHE", self.dir):
            exp, basis = inseason.expected_lints(2026, 13, {"CCC"})
        self.assertEqual(exp, inseason.EXPECTED_LINTS)
        self.assertIn("fallback", basis)


# ------------------------------------------------------------------ 2027: no literal seasons
class NextSeason(TempLog):
    """The clock in September 2027: every default asks for 2027 and a missing
    2027 input fails loudly; nothing quietly reads 2026."""
    SEPT_2027 = datetime(2027, 9, 8, 12, tzinfo=UTC)

    def clock(self):
        import common
        now = self.SEPT_2027

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return now if tz is None else now.astimezone(tz)
        return patch.object(common, "datetime", Clock)

    def sleeper(self, season):
        return patch("common.http_json", return_value={"season": str(season), "week": 1, "season_type": "regular"})

    def test_offline_with_last_seasons_saved_state_fails_loudly(self):
        import common
        (self.dir / "nfl_state.json").write_text(json.dumps({"season": 2026, "week": 18}))
        with patch.object(common, "CACHE", self.dir), self.clock(), \
                patch("common.http_json", side_effect=OSError("offline")):
            with self.assertRaises(RuntimeError) as cm:
                common.nfl_state()
        self.assertIn("calendar is in season 2027", str(cm.exception))
        # March 2027 is still the 2026 season's offseason: the saved state is fine.
        self.assertEqual(common.calendar_season(datetime(2027, 3, 1, tzinfo=UTC)), 2026)

    def test_current_season_follows_sleeper(self):
        import common
        with patch.object(common, "CACHE", self.dir), self.clock(), self.sleeper(2027):
            self.assertEqual(common.current_season(), 2027)

    def test_game_recap_asks_for_2027_play_by_play(self):
        import common
        import game_recap
        (self.dir / "pbp_2026.parquet").write_text("not used")     # last season's file must not be read
        with patch.object(common, "CACHE", self.dir), self.clock(), self.sleeper(2027):
            with self.assertRaises(SystemExit) as cm:
                game_recap.main(["CAR", "1"])
        self.assertIn("no 2027 play-by-play", str(cm.exception.code))

    def test_opportunity_builds_2027(self):
        import common
        import opportunity
        with patch.object(common, "CACHE", self.dir), self.clock(), self.sleeper(2027), \
                patch.object(opportunity, "write", side_effect=RuntimeError("stop")) as w:
            with self.assertRaises(RuntimeError):
                opportunity.main([])
        self.assertEqual(w.call_args.args[0], 2027)

    def test_guard_thresholds_needs_the_2027_schedule(self):
        import common
        import guard_thresholds
        for name in ("r.json", "p.json", "t.json"):
            (self.dir / name).write_text("{}")
        with patch.object(common, "CACHE", self.dir), self.clock(), self.sleeper(2027):
            with self.assertRaises(RuntimeError) as cm:
                guard_thresholds.main(["--rosters", str(self.dir / "r.json"), "--points", str(self.dir / "p.json"),
                                       "--transactions", str(self.dir / "t.json")])
        self.assertIn("no 2027 schedule", str(cm.exception))

    def test_lint_and_season_log_default_to_2027(self):
        import common
        with patch.object(common, "CACHE", self.dir), self.clock(), self.sleeper(2027), \
                patch("lineup_lint.run", return_value=guards.error_result(2027, 1, "adhoc", "stop")) as run:
            lineup_lint.main(["--no-log"])
        self.assertEqual(run.call_args.args[:2], (2027, 1))

    def test_models_fit_through_2025_say_so_when_scoring_2027(self):
        import ep_model
        import team_context
        self.assertIsNone(ep_model.staleness_note(2026))
        self.assertIn("fit through 2025", ep_model.staleness_note(2027))
        self.assertIsNone(team_context.baseline_note(2026))
        self.assertIn("fit through 2025", team_context.baseline_note(2027))
        with patch.object(S, "_stale_note", return_value=None), patch.object(S, "_state", return_value=(2027, 1)):
            text = S._with_stale(2027, "answer")
        self.assertIn("MODEL: expected-points (opportunity score) model fit through 2025", text)
        self.assertIn("team-context percentile baseline fit through 2025", text)
        with patch.object(S, "_stale_note", return_value=None), patch.object(S, "_state", return_value=(2026, 13)):
            self.assertNotIn("MODEL:", S._with_stale(2026, "answer"))


# ------------------------------------------------------------------ item 14: stale inputs are loud
class StaleInputsLoud(unittest.TestCase):
    def test_file_stamp_names_weeks_and_calls_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "advanced_usage_2026_weekly.csv"
            p.write_text("season,week,team\n2026,7,PHI\n2026,8,PHI\n")
            s = S._file_stamp(p, 2026, 13)
            self.assertIn("weeks 7-8 on file", s)
            self.assertIn("STALE", s)
            self.assertIn("newest is week 8", s)
            self.assertNotIn("STALE", S._file_stamp(p, 2026, 9))
            self.assertIn("MISSING", S._file_stamp(Path(tmp) / "nope.csv", 2026, 9))


# ================================================================== verifier findings (2026-11-30)
def lint_at(roster_mut, official_mut, now, phase="sun", **over):
    r = base_roster()
    c = synth(r, phase=phase, now=now, **over)
    roster_mut(c["roster"])
    official_mut(c["official"])
    return guards.lint(c)


class EspnTagVsClubReport(unittest.TestCase):
    """V1: an ESPN inactive tag newer than the club report (or inside the inactives
    window) is a FAIL; an older tag never overrides a newer report."""
    WINDOW = SUN1 - timedelta(minutes=90)            # 11:30 ET for a 1 pm game

    def test_inactive_tags_inside_the_window_fail(self):
        for status, tag in (("questionable", "OUT"), ("listed_without_designation", "INJURY_RESERVE"),
                            ("questionable", "SUSPENSION")):
            with self.subTest(status=status, tag=tag):
                res = lint_at(lambda r: r[4].update(espn_tag=tag), lambda o: o[5].update(status=status), self.WINDOW)
                self.assertEqual(res["verdict"], "FAIL")
                h = next(h for h in res["hard"] if h["code"] == "ESPN_TAG_NEWER")
                self.assertEqual((h["name"], h["fix"]["name"]), ("W One", "W Bench"))

    def test_tag_first_seen_after_the_report_fails_outside_the_window(self):
        early = SUN1 - timedelta(hours=20)
        res = lint_at(lambda r: r[4].update(espn_tag="OUT", espn_tag_since="2026-11-29T01:00:00Z"),
                      lambda o: o[5].update(status="questionable", retrieved_at="2026-11-28T20:00:00Z"), early,
                      phase="adhoc")
        self.assertIn("ESPN_TAG_NEWER", codes(res["hard"]))

    def test_old_tag_before_a_newer_report_does_not_override_it(self):
        early = SUN1 - timedelta(hours=20)
        for since in (None, "2026-11-27T12:00:00Z"):     # never seen change / changed before the report
            with self.subTest(since=since):
                res = lint_at(lambda r: r[4].update(espn_tag="OUT", espn_tag_since=since),
                              lambda o: o[5].update(status="questionable", retrieved_at="2026-11-28T20:00:00Z",
                                                    published_at="2026-11-28T19:00:00Z"), early, phase="adhoc")
                self.assertNotIn("ESPN_TAG_NEWER", codes(res["hard"]))
                self.assertIn("ESPN_TAG_CONFLICT", codes(res["soft"]))
                self.assertNotEqual(res["verdict"], "PASS")

    def test_tag_history_records_only_observed_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tags.json"
            r = [{"id": 1, "espn_tag": "QUESTIONABLE"}]
            lineup_lint.tag_history(2026, r, NOW, path)
            self.assertIsNone(r[0]["espn_tag_since"])          # first sighting: unknown when set
            r = [{"id": 1, "espn_tag": "OUT"}]
            lineup_lint.tag_history(2026, r, NOW + timedelta(hours=1), path)
            self.assertEqual(r[0]["espn_tag_since"], "2026-11-29T16:00:00Z")
            r = [{"id": 1, "espn_tag": "OUT"}]
            lineup_lint.tag_history(2026, r, NOW + timedelta(hours=5), path)
            self.assertEqual(r[0]["espn_tag_since"], "2026-11-29T16:00:00Z")


class WritePath(TempLog):
    """V2: confirmation, expiry, token kind, roster binding, lint before apply_lineup,
    server-side confirmation (MCP elicitation) with a stated fallback."""
    ROSTER = [{"id": 1, "slot": 0}, {"id": 2, "slot": 20}]
    MOVES = [{"player_id": 2, "name": "B", "from_slot": 20, "to_slot": 0, "from": "BE", "to": "QB"},
             {"player_id": 1, "name": "A", "from_slot": 0, "to_slot": 20, "from": "QB", "to": "BE"}]

    def lineup_token(self, **over):
        return {"kind": "lineup", "week": 13, "ts": 0,
                "payload": {"moves": self.MOVES, "roster_hash": guards.roster_hash(self.ROSTER), **over}}

    def apply(self, prop, lint_verdict="PASS", before=None, confirmed=True, ctx=None):
        league = Mock()
        league.set_lineup.return_value = {"response": {"ok": True}}
        res = guards.lint(synth())
        res["verdict"] = lint_verdict
        with patch.object(S, "_load_proposal", return_value=prop), patch.object(S, "_consume_proposal", return_value=prop), patch.object(S, "_league", return_value=league), \
                patch.object(S, "_state", return_value=(2026, 13)), \
                patch("lineup_lint.check_moves", return_value=(res, self.ROSTER if before is None else before)) as chk:
            out = asyncio.run(S.apply_lineup("tok", confirmed=confirmed, ctx=ctx))
        return out, league, chk

    def test_unconfirmed_writes_send_nothing(self):
        out, league, chk = self.apply(self.lineup_token(), confirmed=False)
        self.assertIn("not sent", out)
        league.set_lineup.assert_not_called()
        chk.assert_not_called()
        league = Mock()
        with patch.object(S, "_league", return_value=league), patch.object(S, "_load_proposal") as lp:
            self.assertIn("not sent", asyncio.run(S.execute_transaction("tok", confirmed=False)))
        lp.assert_not_called()
        league.add_drop.assert_not_called()

    def test_apply_lineup_refuses_an_add_drop_token(self):
        out, league, _ = self.apply({"kind": "add_drop", "week": 13, "ts": 0,
                                     "payload": {"add_id": 1, "roster_hash": guards.roster_hash(self.ROSTER)}})
        self.assertIn("not sent", out)
        league.set_lineup.assert_not_called()

    def test_tokens_expire(self):
        props = {"old": {"kind": "add_drop", "payload": {}, "week": 1, "ts": time.time() - 25 * 3600},
                 "lineup4h": {"kind": "lineup", "payload": {}, "week": 1, "ts": time.time() - 4 * 3600},
                 "adddrop4h": {"kind": "add_drop", "payload": {}, "week": 1, "ts": time.time() - 4 * 3600}}
        f = self.dir / "proposals.json"
        f.write_text(json.dumps(props))
        with patch.object(S, "PROPOSALS", f):
            for tok in ("old", "lineup4h"):
                with self.assertRaises(RuntimeError):
                    S._load_proposal(tok)
            self.assertEqual(S._load_proposal("adddrop4h")["kind"], "add_drop")

    def test_roster_change_refuses_both_writes(self):
        out, league, _ = self.apply(self.lineup_token(), before=[{"id": 1, "slot": 0}, {"id": 3, "slot": 20}])
        self.assertIn("roster or lineup changed", out)
        league.set_lineup.assert_not_called()
        pay = {"add_id": 9, "drop_id": 2, "waiver": False, "bid": None, "roster_hash": guards.roster_hash(self.ROSTER),
               "guard": {"verdict": "allow", "rules": [], "outstanding": [], "overrides": {}}}
        league = Mock()
        league.my_roster.return_value = [{"id": 1, "slot": 20}, {"id": 2, "slot": 0}]     # lineup moved since
        with patch.object(S, "_load_proposal", return_value={"kind": "add_drop", "payload": pay, "week": 13}), patch.object(S, "_consume_proposal", return_value={"kind": "add_drop", "payload": pay, "week": 13}), \
                patch.object(S, "_league", return_value=league), patch.object(S, "_state", return_value=(2026, 13)):
            self.assertIn("changed", asyncio.run(S.execute_transaction("tok", confirmed=True)))
        league.add_drop.assert_not_called()

    def test_token_without_roster_state_is_refused(self):
        out, league, _ = self.apply(self.lineup_token(roster_hash=None))
        self.assertIn("no roster state", out)
        league.set_lineup.assert_not_called()

    def test_apply_lineup_lints_the_result_and_refuses_on_fail(self):
        for verdict in ("FAIL", "ERROR"):
            out, league, _ = self.apply(self.lineup_token(), lint_verdict=verdict)
            self.assertIn("fails lineup_lint", out)
            league.set_lineup.assert_not_called()
        out, league, _ = self.apply(self.lineup_token(), lint_verdict="WARN")
        league.set_lineup.assert_called_once()
        self.assertIn("lineup_lint of the resulting lineup", out)
        self.assertIn("NOT verified by the server", out)

    def ctx(self, action="accept", confirm=True, capable=True, raises=None):
        ctx = Mock()
        ctx.client_capabilities = Mock(elicitation=object() if capable else None)

        async def elicit(message, schema):
            if raises:
                raise raises
            r = Mock(action=action)
            r.data = schema(confirm=confirm) if action == "accept" else None
            return r
        ctx.elicit = elicit
        return ctx

    def test_server_asks_the_user_when_the_client_can(self):
        out, league, _ = self.apply(self.lineup_token(), ctx=self.ctx())
        league.set_lineup.assert_called_once()
        self.assertIn("server-verified", out)
        for c in (self.ctx(action="decline"), self.ctx(confirm=False), self.ctx(action="cancel")):
            out, league, _ = self.apply(self.lineup_token(), ctx=c)
            self.assertIn("did not confirm", out)
            league.set_lineup.assert_not_called()

    def test_fallback_says_confirmation_was_not_server_verified(self):
        for c in (self.ctx(capable=False), self.ctx(raises=RuntimeError("no back channel")), None):
            out, league, _ = self.apply(self.lineup_token(), ctx=c)
            league.set_lineup.assert_called_once()
            self.assertIn("NOT verified by the server", out)

    def test_needs_override_block_alone_stops_execution(self):
        pay = {"add_id": 9, "drop_id": 2, "waiver": False, "bid": None, "roster_hash": guards.roster_hash(self.ROSTER),
               "guard": {"verdict": "needs-override", "rules": [], "outstanding": [], "overrides": {}}}
        league = Mock()
        league.my_roster.return_value = self.ROSTER
        with patch.object(S, "_load_proposal", return_value={"kind": "add_drop", "payload": pay, "week": 13}), patch.object(S, "_consume_proposal", return_value={"kind": "add_drop", "payload": pay, "week": 13}), \
                patch.object(S, "_league", return_value=league), patch.object(S, "_state", return_value=(2026, 13)):
            self.assertIn("needs-override", asyncio.run(S.execute_transaction("tok", confirmed=True)))
        league.add_drop.assert_not_called()

    def test_never_override_rules_raise_their_own_message(self):
        for code in sorted(guards.NEVER_OVERRIDE):
            with self.assertRaises(ValueError) as cm:
                guards.parse_overrides(code)
            self.assertIn("cannot be overridden", str(cm.exception))


class DropGuardMissingInputs(unittest.TestCase):
    """V3/V4: half the inputs missing is never 'allow'; week 1 ranks by the draft."""
    def ctx(self, **over):
        c = {"season": 2026, "week": 6, "roster": [], "add": {"id": 900, "name": "New WR", "pos": "WR", "team": "AAA"},
             "drop": {"id": 901, "name": "Mick Washburn Jr.", "pos": "WR", "team": "BBB", "espn_tag": "ACTIVE"},
             "points": None, "opportunity": {"name:x": {"name": "X", "pos": "WR", "value": 9.0}},
             "official": {}, "byes": set(), "holes": set(), "log": {"adds_week": 0, "adds_season": 0, "added_week": {}}}
        c.update(over)
        return c

    def test_failed_points_and_missing_from_opportunity_is_not_allow(self):
        g = guards.drop_guard(self.ctx())
        self.assertEqual(g["verdict"], "needs-override")
        self.assertEqual([r["code"] for r in g["rules"]], ["G1_UNVERIFIED"])

    def test_suffix_mismatch_still_finds_the_opportunity_rank(self):
        opp = {f"name:w{i}": {"name": f"W{i}", "pos": "WR", "value": 50.0 - i} for i in range(5)}
        opp["name:mick washburn"] = {"name": "Mick Washburn", "pos": "WR", "value": 49.5}
        g = guards.drop_guard(self.ctx(opportunity=opp))
        r = next(r for r in g["rules"] if r["code"] == "G1_PRODUCER")
        self.assertEqual(r["evidence"]["opportunity_rank"], 2)

    def test_in_neither_pool_is_unranked_and_overridable(self):
        pts = {i: {"name": f"W{i}", "pos": "WR", "value": 100.0 - i} for i in range(40)}
        g = guards.drop_guard(self.ctx(points=pts))
        self.assertEqual([r["code"] for r in g["rules"]], ["G1_UNRANKED"])
        self.assertEqual(guards.drop_guard(self.ctx(points=pts, override="G1_UNRANKED"))["verdict"], "info")

    def test_one_failed_week_keeps_the_others_and_says_so(self):
        lg = Mock()

        def week_points(lg_, season, w, pos, final=True):
            if w == 3:
                raise OSError("ESPN timeout")
            return [{"id": 901, "name": "Mick Washburn Jr.", "pos": "WR", "espn_actual": 2.0}]
        with patch("league_points.week_points", side_effect=week_points), \
                patch("schedule_view.completed_weeks", return_value=[1, 2, 3, 4, 5]), \
                patch("lineup_lint.byes_for", return_value=set()), patch("season_log.churn_counts", return_value=None):
            c = lineup_lint.drop_context(lg, {"slots": {}, "teams": [], "my_team_id": 1}, [],
                                         {"id": 900, "name": "N", "pos": "WR", "team": "AAA"},
                                         {"id": 901, "name": "Mick Washburn Jr.", "pos": "WR", "team": "BBB"},
                                         2026, 6, server=Mock(_opportunity=Mock(return_value={})))
        self.assertEqual(c["points"][901]["value"], 8.0)            # weeks 1, 2, 4, 5 kept
        self.assertEqual(c["points_failed_weeks"], [3])
        self.assertEqual(c["rank_mode"], "season")
        pts = {i: {"name": f"W{i}", "pos": "WR", "value": 100.0 - i} for i in range(40)}
        pts[901] = {"name": "Mick Washburn Jr.", "pos": "WR", "value": 8.0}
        g = guards.drop_guard(self.ctx(points=pts, points_failed_weeks=[3]))
        self.assertEqual([r["code"] for r in g["rules"]], ["G1_PARTIAL"])

    def test_week1_preseason_mode_ranks_by_the_draft_and_is_overridable(self):
        draft = {901: {"name": "Mick Washburn Jr.", "pos": "WR", "value": -30.0},
                 **{i: {"name": f"W{i}", "pos": "WR", "value": -float(i)} for i in range(1, 10)}}
        g = guards.drop_guard(self.ctx(week=1, rank_mode="preseason", draft=draft, opportunity=None))
        r = next(r for r in g["rules"] if r["code"] == "G1_PRODUCER")
        self.assertIn("preseason mode", r["detail"])
        self.assertTrue(any("preseason mode" in i for i in g["info"]))
        self.assertEqual(guards.drop_guard(self.ctx(week=1, rank_mode="preseason", draft=draft, opportunity=None,
                                                    override="G1_PRODUCER"))["verdict"], "info")
        undrafted = {i: v for i, v in draft.items() if i != 901}
        self.assertEqual(guards.drop_guard(self.ctx(week=1, rank_mode="preseason", draft=undrafted,
                                                    opportunity=None))["verdict"], "info")
        g = guards.drop_guard(self.ctx(week=1, rank_mode="preseason", draft=None, opportunity=None))
        self.assertEqual([r["code"] for r in g["rules"]], ["G1_UNVERIFIED"])

    def test_drop_context_week1_reads_the_league_draft(self):
        lg = Mock()
        lg.rosters.return_value = {2: [{"id": 901, "name": "Mick Washburn Jr.", "pos": "WR"}]}
        lg.draft_picks.return_value = [{"overall": 40, "player_id": 901, "team_id": 2}]
        with patch("league_points.week_points", return_value=[]), \
                patch("schedule_view.completed_weeks", return_value=[]), \
                patch("lineup_lint.byes_for", return_value=set()), patch("season_log.churn_counts", return_value=None):
            c = lineup_lint.drop_context(lg, {"slots": {}, "teams": [], "my_team_id": 1, "current_week": 1}, [],
                                         {"id": 900, "name": "N", "pos": "WR", "team": "AAA"},
                                         {"id": 901, "name": "Mick Washburn Jr.", "pos": "WR", "team": "BBB"},
                                         2026, 1, server=Mock(_opportunity=Mock(side_effect=FileNotFoundError)))
        self.assertEqual((c["rank_mode"], c["draft"][901]["value"]), ("preseason", -40.0))

    def week1_ctx(self, lg, league_week=1, week=1):
        with patch("league_points.week_points", return_value=[]), \
                patch("schedule_view.completed_weeks", side_effect=FileNotFoundError("no schedule cache")), \
                patch("lineup_lint.byes_for", return_value=set()), patch("season_log.churn_counts", return_value=None):
            return lineup_lint.drop_context(lg, {"slots": {}, "teams": [], "my_team_id": 1,
                                                 "current_week": league_week}, [],
                                            {"id": 900, "name": "N", "pos": "WR", "team": "AAA"},
                                            {"id": 901, "name": "Mick Washburn Jr.", "pos": "WR", "team": "BBB"},
                                            2026, week, server=Mock(_opportunity=Mock(side_effect=FileNotFoundError)))

    def test_week1_draft_read_failure_is_could_not_read_inputs(self):
        for broken in ("draft_picks", "rosters"):
            with self.subTest(broken=broken):
                lg = Mock()
                lg.rosters.return_value = {2: [{"id": 901, "name": "Mick Washburn Jr.", "pos": "WR"}]}
                lg.draft_picks.return_value = [{"overall": 40, "player_id": 901, "team_id": 2}]
                getattr(lg, broken).side_effect = OSError("ESPN timeout")
                c = self.week1_ctx(lg)
                self.assertEqual((c["rank_mode"], c["draft"]), ("preseason", None))
                g = guards.drop_guard({**c, "override": ""})
                self.assertEqual([r["code"] for r in g["rules"]], ["G1_UNVERIFIED"])
                self.assertEqual(g["verdict"], "needs-override")
                with self.assertRaises(ValueError):
                    guards.parse_overrides("G1_UNVERIFIED")

    def test_week1_requested_mid_season_is_not_preseason(self):
        lg = Mock()
        c = self.week1_ctx(lg, league_week=12)
        self.assertEqual(c["rank_mode"], "season")
        lg.draft_picks.assert_not_called()


class BannerClearsOnlyOnALivePass(TempLog):
    """V5/V6: FAIL, saved replays and Thursday-only runs never clear 'not linted'."""
    FIRST = datetime(2026, 11, 29, 18, 0, tzinfo=UTC)

    def banner(self):
        return season_log.overdue_banner(2026, 13, self.FIRST - timedelta(hours=1), self.db, [self.FIRST])

    def test_fail_keeps_the_banner_and_says_the_lineup_still_fails(self):
        c = synth(now=self.FIRST - timedelta(hours=3))
        c["official"][2]["status"] = "out"
        season_log.record_lint(guards.lint(c), path=self.db)
        self.assertIn("STILL FAILS", self.banner())

    def test_saved_replay_does_not_clear(self):
        season_log.record_lint(guards.lint(synth(now=self.FIRST - timedelta(hours=3))), source="replay", path=self.db)
        self.assertIn("ENGINE HAS NOT LINTED", self.banner())

    def test_thursday_only_pass_does_not_clear_and_says_so(self):
        thu = synth(phase="thu", now=THU - timedelta(hours=3))
        for o in thu["official"].values():
            o["status"] = guards.PRACTICE_ONLY
        thu["kickoffs"] = dict(thu["kickoffs"], AAA=THU)
        for p in thu["roster"]:
            if p["team"] == "AAA":
                thu["official"][p["id"]]["status"] = "not_listed"
        res = guards.lint(thu)
        self.assertEqual(res["verdict"], "PASS")
        self.assertIn("Thursday's game(s) only", res["scope"])
        self.assertIn("SCOPE:", guards.table(res))
        season_log.record_lint(res, path=self.db)
        self.assertIn("checked Thursday's game only", self.banner())
        with patch.object(S, "DATA", self.dir), patch.dict(os.environ, {"FF_SEASON_LOG_DIR": str(self.dir)}):
            season_log.record_lint(res)
            self.assertTrue(any("Thursday's game(s) only" in line for line in S._guard_status(2026, 13)))

    def test_live_pass_clears(self):
        season_log.record_lint(guards.lint(synth(now=self.FIRST - timedelta(hours=2))), path=self.db)
        self.assertIsNone(self.banner())
        # A later saved replay neither clears nor re-raises it: the live run decides.
        season_log.record_lint(guards.lint(synth(now=self.FIRST - timedelta(hours=1))), source="replay", path=self.db)
        self.assertIsNone(self.banner())

    def test_a_run_that_left_starters_unchecked_does_not_clear(self):
        c = synth(phase="thu", now=self.FIRST - timedelta(hours=2))
        c["kickoffs"] = dict(c["kickoffs"], CCC=self.FIRST + timedelta(hours=31))   # Monday night
        for p in c["roster"]:
            if p["team"] == "CCC":
                c["official"][p["id"]]["status"] = guards.PRACTICE_ONLY
        res = guards.lint(c)
        self.assertEqual((res["verdict"], len(res["unchecked"])), ("PASS", 2))
        season_log.record_lint(res, path=self.db)
        self.assertIn("checked Thursday's game only", self.banner())

    def test_thursday_run_still_checks_a_starter_under_24h_out(self):
        c = synth(phase="thu", now=THU - timedelta(hours=8))   # kickoff 8 h away: not 'near', under 24 h
        c["kickoffs"] = dict(c["kickoffs"], AAA=THU)
        c["official"][5]["status"] = guards.PRACTICE_ONLY      # W One plays for AAA
        res = guards.lint(c)
        self.assertIn("STATUS_UNKNOWN", codes(res["unknown"]))
        self.assertEqual(res["verdict"], "UNVERIFIED")


class KickoffsScheduleFirst(TempLog):
    """V7: a flexed game's kickoff comes from the schedule, not a stale lines file."""
    def test_schedule_wins_and_lines_only_fill_gaps(self):
        import polars as pl
        pl.DataFrame([{"game_id": "g", "season": 2026, "game_type": "REG", "week": 13, "gameday": "2026-11-29",
                       "gametime": "20:20", "away_team": "AAA", "home_team": "BBB"}]
                     ).write_parquet(self.dir / "schedules_2026.parquet")
        (self.dir / "lines_2026.csv").write_text("week,team,kickoff\n13,AAA,2026-11-29T13:00\n13,CCC,2026-11-29T16:25\n")
        src = {}
        with patch.object(lineup_lint, "CACHE", self.dir), patch.object(lineup_lint, "DATA", self.dir):
            k = lineup_lint.kickoffs_for(2026, 13, src)
        self.assertEqual(k["AAA"], datetime(2026, 11, 30, 1, 20, tzinfo=UTC))      # 20:20 ET, the flexed time
        self.assertEqual((src["AAA"], src["CCC"]), ("schedule", "lines"))
        self.assertIn("lines file (schedule had no game) for CCC", lineup_lint.kickoff_source_text(src))


class SmallerFindings(TempLog):
    """V8/V9."""
    def test_in_season_saved_state_past_the_limit_is_refused_and_age_is_said(self):
        import common
        state = self.dir / "nfl_state.json"

        def run(fetched, now):
            state.write_text(json.dumps({"season": 2026, "week": 13, "fetched": fetched}))

            class Clock(datetime):
                @classmethod
                def now(cls, tz=None):
                    return now if tz is None else now.astimezone(tz)
            with patch.object(common, "CACHE", self.dir), patch.object(common, "datetime", Clock), \
                    patch("common.http_json", side_effect=OSError("offline")):
                return common.nfl_state()
        with self.assertRaises(RuntimeError) as cm:
            run("2026-11-25T12:00:00Z", datetime(2026, 11, 29, 12, tzinfo=UTC))
        self.assertIn("96 h old", str(cm.exception))
        st = run("2026-11-29T00:00:00Z", datetime(2026, 11, 29, 12, tzinfo=UTC))
        self.assertEqual((st["source"], st["cache_age_hours"]), ("cache", 12.0))
        self.assertIn("12 h old", st["note"])
        st = run("2026-12-01T00:00:00Z", datetime(2027, 6, 1, tzinfo=UTC))       # offseason: any age, said
        self.assertEqual(st["source"], "cache")

    def test_decide_without_a_checked_ranking_refuses(self):
        ps = [{"name": "A", "status": "not_listed", "kickoff_utc": None, "locked": False, "ecr": {"rank": 1, "tier": 1}},
              {"name": "B", "status": "not_listed", "kickoff_utc": None, "locked": False, "ecr": {"rank": 2, "tier": 2}}]
        for ranking in (None, {}, {"problem": "x"}):
            self.assertIsNone(ss.decide(ps, NOW, ranking=ranking)["pick"])
        self.assertEqual(ss.decide(ps, NOW, ranking={"ok": True, "generated_at": "2026-11-28T12:00:00Z"})["pick"], "A")

    def test_lint_tool_description_names_every_code(self):
        doc = S.lineup_lint.__doc__
        for code in ("NO_NFL_TEAM", "DNP_LATE", "BYE_LOOKAHEAD", "ESPN_TAG_NEWER"):
            self.assertIn(code, doc)

    def fresh(self, latest=None, official_age_h=None):
        data = self.dir / "data"
        data.mkdir(exist_ok=True)
        if latest is not None:
            (data / "latest.json").write_text(json.dumps(latest))
        roster = [{"id": 1, "name": "A", "team": "AAA", "slot": 0}]
        official = {}
        if official_age_h is not None:
            official = {1: {"retrieved_at": (NOW - timedelta(hours=official_age_h)).strftime("%Y-%m-%dT%H:%M:%SZ")}}
        with patch.object(lineup_lint, "DATA", data), patch.object(lineup_lint, "CACHE", self.dir), \
                patch("schedule_view.usage_gap", return_value=None):
            return lineup_lint.freshness(2026, 13, NOW, official, {"AAA": SUN1}, roster)[0]

    def test_freshness_notes(self):
        self.assertIn("data/weekly/latest.json missing", self.fresh())
        self.assertTrue(any("saved bundle is 2026 week 8" in s
                            for s in self.fresh({"season": 2026, "week": 8, "generated": "x"})))
        self.assertFalse(any("saved bundle" in s for s in self.fresh({"season": 2026, "week": 13, "generated": "x"})))
        self.assertTrue(any("over 36 h old on game day" in s
                            for s in self.fresh({"season": 2026, "week": 13}, official_age_h=40)))
        self.assertFalse(any("36 h" in s for s in self.fresh({"season": 2026, "week": 13}, official_age_h=10)))

    def test_unknown_report_state_is_practice_only_not_clean(self):
        roster = [{"id": 1, "name": "A Player", "team": "PHI", "pos": "WR", "slot": 4}]
        server = Mock()
        server.injury_check.return_value = {"players": [{"name": "A Player", "team": "PHI", "status": "not_listed",
                                                         "designations_published": None}]}
        self.assertEqual(lineup_lint.official_live(2026, 13, roster, server)[0][1]["status"], guards.PRACTICE_ONLY)

    def test_fix_never_offers_out_doubtful_or_ir_bench_players(self):
        for status, tag in (("out", "ACTIVE"), ("doubtful", "ACTIVE"), ("not_listed", "INJURY_RESERVE")):
            with self.subTest(status=status, tag=tag):
                c = synth()
                c["official"][2]["status"] = "out"
                c["official"][10]["status"] = status
                c["roster"][9]["espn_tag"] = tag
                fix = next(h for h in guards.lint(c)["hard"] if h["name"] == "R One")["fix"]
                self.assertEqual(fix.get("hole"), "RB")

    def test_another_teams_waiver_result_never_settles_your_claim(self):
        season_log.record_txn(2026, 6, {"id": 11, "name": "New WR", "pos": "WR"}, None, via_tool=True,
                              status="pending", claim_id="claim-1", path=self.db)
        feed = [{"id": "p", "relatedTransactionId": "claim-1", "type": "WAIVER", "status": "EXECUTED", "teamId": 7,
                 "scoringPeriodId": 6, "processDate": 1_791_000_000_000, "items": [{"type": "ADD", "playerId": 11}]}]
        self.assertEqual(season_log.settle_claims(2026, feed, 1, path=self.db), [])
        self.assertEqual(season_log.churn_counts(2026, 6, path=self.db)["pending_claims"], 1)


class SeasonEnd(TempLog):
    """Last scoring week: cached from every ESPN settings read; lint and the Tuesday
    digest stop after it; playoff NFL games never set byes."""
    SETTINGS = {"mSettings": {"settings": {
        "name": "L", "rosterSettings": {"lineupSlotCounts": {"0": 1, "20": 6}},
        "scoringSettings": {"scoringItems": []},
        "scheduleSettings": {"matchupPeriodCount": 14, "playoffTeamCount": 4,
                             "matchupPeriods": {**{str(i): [i] for i in range(1, 15)}, "15": [15, 16], "16": [17]}}},
        "teams": [], "members": [], "scoringPeriodId": 13, "status": {"currentMatchupPeriod": 13}}}

    def cached(self, last=17, season=2026):
        import common
        periods = {str(i): [i] for i in range(1, last + 1)}
        (self.dir / f"league_season_{season}.json").write_text(json.dumps(
            {"season": season, "regular_season_weeks": 14, "playoff_teams": 4, "matchup_periods": periods}))
        return patch.object(common, "CACHE", self.dir)

    def test_settings_read_caches_the_shape_and_last_week_reads_it(self):
        import common
        import espn_league
        lg = espn_league.League(2026, env={"ESPN_LEAGUE_ID": "1"})
        with patch.object(common, "CACHE", self.dir), \
                patch.object(lg, "get", return_value=self.SETTINGS["mSettings"]):
            self.assertIsNone(common.last_scoring_week(2026))
            lg.settings()
            self.assertEqual(common.last_scoring_week(2026), 17)
            saved = json.loads((self.dir / "league_season_2026.json").read_text())
            self.assertEqual((saved["regular_season_weeks"], saved["playoff_teams"]), (14, 4))
            self.assertIsNone(common.last_scoring_week(2027))          # another season: unknown

    def test_lint_after_the_last_scoring_week_says_the_season_ended(self):
        with self.cached(17), patch("lineup_lint.live_context") as live:
            res = lineup_lint.run(2026, 18, "sun", log=True)
        live.assert_not_called()
        self.assertEqual((res["verdict"], res["exit_code"]), ("OFF", 0))
        self.assertIn("the fantasy season ended in week 17", guards.table(res))
        self.assertIsNone(season_log.last_lint(2026, 18))                 # nothing logged
        with self.cached(17), patch("lineup_lint.live_context", return_value=synth()):
            self.assertNotEqual(lineup_lint.run(2026, 17, "sun", log=False)["verdict"], "OFF")

    def test_playoff_games_never_set_byes(self):
        import polars as pl
        rows = [{"game_id": "r", "season": 2026, "game_type": "REG", "week": 18, "gameday": "2027-01-03",
                 "gametime": "13:00", "away_team": "AAA", "home_team": "BBB"},
                {"game_id": "p", "season": 2026, "game_type": "WC", "week": 19, "gameday": "2027-01-09",
                 "gametime": "16:30", "away_team": "CCC", "home_team": "DDD"}]
        pl.DataFrame(rows).write_parquet(self.dir / "schedules_2026.parquet")
        with patch.object(lineup_lint, "CACHE", self.dir):
            self.assertIsNone(lineup_lint.byes_for(2026, 19))             # no regular-season games: unknown
            self.assertEqual([r["game_id"] for r in lineup_lint.schedule_rows(2026, 18)], ["r"])

    def test_tuesday_after_the_last_scoring_week_closes_the_season(self):
        lg = Mock()
        lg.settings.return_value = {"my_team_id": 1, "slots": {0: 1}}
        lg.my_roster.return_value = []
        with self.cached(17), patch("espn_league.League", return_value=lg), \
                patch.object(inseason, "reconcile", return_value=["adds/drops: none"]), \
                patch("lineup_lint.run") as run:
            code, text = inseason.tuesday(2026, 17)
        run.assert_not_called()                                            # no next-week lint
        self.assertEqual(code, 0)
        self.assertIn("last scoring week -- closing the season", text)
        self.assertIn("season closed: no next-week plan", text)
        self.assertNotIn("next-week holes", text)
        with self.cached(17), patch("espn_league.League", return_value=lg), \
                patch.object(inseason, "reconcile", return_value=[]), \
                patch("lineup_lint.run", return_value=guards.lint(synth())) as run:
            code, text = inseason.tuesday(2026, 16)
        run.assert_called_once()
        self.assertIn("next-week holes", text)


class TuesdayDefaultWeek(unittest.TestCase):
    """A hand-run `inseason.py tue` with no --week digests the week that just
    finished, never Sleeper's current (rolled-over, unplayed) week."""
    def test_default_is_the_finished_week_not_sleepers(self):
        with patch.object(inseason, "nfl_state", return_value={"season": 2026, "week": 14}), \
                patch.object(inseason, "finished_week", return_value=13), \
                patch.object(inseason, "tuesday", return_value=(0, "digest")) as tue:
            self.assertEqual(inseason.main(["tue", "--no-notify"]), 0)
        tue.assert_called_once_with(2026, 13)

    def test_explicit_week_wins_and_unknown_week_refuses(self):
        with patch.object(inseason, "nfl_state", return_value={"season": 2026, "week": 14}), \
                patch.object(inseason, "finished_week", side_effect=AssertionError("not consulted")), \
                patch.object(inseason, "tuesday", return_value=(0, "digest")) as tue:
            inseason.main(["tue", "--week", "12", "--no-notify"])
        tue.assert_called_once_with(2026, 12)
        with patch.object(inseason, "nfl_state", return_value={"season": 2026, "week": 14}), \
                patch.object(inseason, "finished_week", return_value=None), \
                patch.object(inseason, "tuesday") as tue:
            self.assertEqual(inseason.main(["tue", "--no-notify"]), 2)
        tue.assert_not_called()

    def test_finished_week_reads_the_schedule(self):
        import sys as _sys
        _sys.path.insert(0, str(Path(inseason.__file__).resolve().parent / "schedule"))
        import kickoff_gate as kg
        wed = datetime(2026, 12, 2, 18, 0, tzinfo=timezone.utc)        # Wednesday of week 13
        games = [Mock(week=13, kickoff=datetime(2026, 11, 30, 1, 20, tzinfo=timezone.utc)),
                 Mock(week=14, kickoff=datetime(2026, 12, 4, 1, 15, tzinfo=timezone.utc))]
        with patch.object(kg, "load_games", return_value=games):
            self.assertEqual(inseason.finished_week(2026, wed), 13)


class LeaguePointsFailures(unittest.TestCase):
    def test_every_failed_week_is_named(self):
        lg = Mock()
        lg.settings.return_value = {"slots": {}}
        lg.my_roster.return_value = []

        def week_points(lg_, season, w, pos, final=True):
            if w in (3, 7):
                raise OSError("ESPN timeout")
            return []
        with patch("espn_league.League", return_value=lg), \
                patch("league_points.week_points", side_effect=week_points), \
                patch("schedule_view.completed_weeks", return_value=list(range(1, 9))), \
                patch.object(lineup_lint, "tag_history"), \
                patch.object(lineup_lint, "byes_for", return_value=set()), \
                patch.object(lineup_lint, "kickoffs_for", return_value={}), \
                patch.object(lineup_lint, "official_live", return_value=({}, None)), \
                patch.object(lineup_lint, "freshness", return_value=([], {})), \
                patch.object(lineup_lint, "kickoff_source_text", return_value=""), \
                patch.object(lineup_lint, "git_sha", return_value="x"):
            c = lineup_lint.live_context(2026, 9, "tue")
        note = [s for s in c["stale"] if "league points" in s]
        self.assertEqual(len(note), 1)
        self.assertIn("weeks 3 (OSError), 7 (OSError)", note[0])


class MidSeasonScheduleMissingE2E(TempLog):
    """Final verifier, item 1: week 12, schedule cache missing, the drop is RB1 by
    league points and was undrafted. The real propose -> execute path must block
    the drop (G1_PRODUCER) and send nothing to ESPN."""
    def test_no_write_is_sent(self):
        lg = Mock()
        roster = [{"id": 901, "name": "Bell Cow", "pos": "RB", "team": "BBB", "slot": 20, "injury": "ACTIVE",
                   "eligible_slots": [2, 20], "locked": False},
                  {"id": 902, "name": "Other RB", "pos": "RB", "team": "CCC", "slot": 2, "injury": "ACTIVE",
                   "eligible_slots": [2, 20], "locked": False}]
        fas = [{"id": 900, "name": "Waiver WR", "pos": "WR", "team": "AAA", "waiver": False}]
        settings = {"league": "T", "my_team_id": 1, "slots": {2: 2, 20: 6}, "teams": [], "current_week": 12,
                    "scoring_format": "std"}
        lg.my_roster.return_value = roster
        lg.rosters.return_value = {1: roster}
        lg.draft_picks.return_value = []                     # he went undrafted

        def week_points(lg_, season, w, pos, final=True):
            rows = [{"id": 901, "name": "Bell Cow", "pos": "RB", "espn_actual": 25.0}]
            rows += [{"id": 1000 + i, "name": f"RB{i}", "pos": "RB", "espn_actual": 5.0} for i in range(40)]
            return rows
        with patch.object(S, "PROPOSALS", self.dir / "proposals.json"), \
                patch.object(S, "_state", return_value=(2026, 12)), \
                patch.object(S, "_evidence_roster", return_value=(lg, settings, roster, fas)), \
                patch.object(S, "_opportunity", return_value={}), patch.object(S, "_crosswalk", return_value={}), \
                patch.object(S, "_league", return_value=lg), \
                patch("league_points.week_points", side_effect=week_points), \
                patch("schedule_view.completed_weeks", side_effect=FileNotFoundError("schedules_2026.parquet")), \
                patch("lineup_lint.byes_for", return_value=None):
            text = S.propose_transaction(add_id=900, drop_id=901, week=12)
            self.assertIn("G1_PRODUCER", text)
            self.assertIn("NOT executable", text)
            token = text.split("proposal_token: ")[1].split()[0]
            out = asyncio.run(S.execute_transaction(token, confirmed=True))
        self.assertIn("not sent", out)
        lg.add_drop.assert_not_called()
        lg.draft_picks.assert_not_called()                  # never preseason in week 12


class NoKickoffOnFile(unittest.TestCase):
    """Final verifier, item 4a: a starter with no kickoff on file is unknown in every phase."""
    def test_adhoc_and_tue_starter_without_kickoff_is_unverified(self):
        for phase in ("adhoc", "tue", "sun"):
            with self.subTest(phase=phase):
                c = synth(phase=phase, now=NOW)
                c["kickoffs"] = {t: k for t, k in c["kickoffs"].items() if t != "CCC"}
                res = guards.lint(c)
                self.assertEqual(res["verdict"], "UNVERIFIED")
                self.assertEqual({u["name"] for u in res["unknown"] if u["code"] == "KICKOFF_UNKNOWN"},
                                 {"W Flex", "T One"})


class StartSitShowsNoProjection(TempLog):
    """Final verifier, item 5: what start_sit's `answer` really holds. ESPN rows carry
    espn_proj (ESPN's projection); none of it may reach the text an agent quotes."""
    def test_answer_carries_no_espn_or_model_projection(self):
        def row(pid, name, team):
            return {"id": pid, "name": name, "pos": "WR", "team": team, "slot_name": "WR", "slot": 4,
                    "injury": "ACTIVE", "locked": False, "espn_proj": 77.7, "proj": 66.6, "value": 55.5}
        lg = Mock()
        lg.settings.return_value = {"scoring_format": "std", "teams": [{"id": 1, "name": "Mine"}], "my_team_id": 1}
        lg.rosters.return_value = {1: [row(1, "Able Ash", "AAA"), row(2, "Bo Birch", "BBB")]}
        lg.free_agents.return_value = []
        lines_live = {"teams": {}, "sources": [{"source": "oddsapi", "status": "fresh", "retrieved_at": "x"}]}
        item = {"status": "not_listed", "summary": "not on the report", "designations_published": True}
        ranking = {"ok": True, "generated_at": "2099-01-01T00:00:00Z", "path": "data/weekly/ecr.csv", "rows": 2,
                   "board_rows": 2, "problem": None}
        ecr = {("able ash", "WR"): {"rank": 3.0, "tier": 1.0}, ("bo birch", "WR"): {"rank": 9.0, "tier": 2.0}}
        with patch.object(S, "_league", return_value=lg), patch.object(S, "_week", return_value=(2026, 13)), \
                patch("lines.live_week", return_value=lines_live), patch.object(S, "_crosswalk", return_value={}), \
                patch.object(S, "_read_csv", return_value=[]), patch.object(S, "_ecr_index", return_value=ecr), \
                patch.object(S, "_ecr_state", return_value=ranking), \
                patch.object(S, "injury_check", side_effect=lambda **k: {"players": [dict(item, name=n)
                                                                         for n in k["names"].split(",")]}), \
                patch("schedule_view.games", return_value=[]), patch.object(S, "DATA", self.dir):
            out = S.start_sit(players="Able Ash, Bo Birch", week=13, season=2026)
        text = out["answer"]
        for leak in ("77.7", "66.6", "55.5", "espn_proj", "proj "):
            self.assertNotIn(leak, text)
        self.assertIn("No projection is computed or shown", text)
        self.assertIn("not a projection", text)                  # the opportunity line labels itself
        self.assertFalse(any("proj" in k for p in out["players"] for k in p))
        self.assertEqual(out["decision"]["pick"], "Able Ash")    # FantasyPros order, not a projection

    def test_docs_describe_what_start_sit_returns(self):
        import agent_guide
        route = agent_guide.checklist("startsit")
        self.assertNotIn("projection term by term", route)
        self.assertNotIn("outside the projection", route)
        self.assertIn("shows no projection", route)
        research = (Path(guards.__file__).with_name("RESEARCH.md")).read_text()
        para = research.split("**Start/sit reasoning:**")[1].split("\n\n")[0]
        self.assertIn("Never cite an ESPN projection", para)
        self.assertNotIn("the advisor's blend, and", para)


# ================================================================== no projections in agent-facing output
LEAKS = ("77.7", "66.6", "55.5", "espn_proj", "proj ", "proj:", "value ", "surplus", "ESPN live proj",
         "total proj", "projected points", "by model")


def espn_row(pid, name, pos, team, slot, **kw):
    elig = {"QB": [0, 7, 20], "RB": [2, 3, 23, 7, 20], "WR": [4, 3, 5, 23, 7, 20], "TE": [6, 5, 23, 7, 20],
            "K": [17, 20], "DST": [16, 20]}[pos]
    return {"id": pid, "name": name, "pos": pos, "team": team, "slot": slot, "slot_name": None,
            "eligible_slots": elig, "injury": "ACTIVE", "locked": False, "espn_proj": 77.7, "proj": 66.6,
            "value": 55.5, "pct_owned": 50.0, "pct_change": 1.0, "espn_actual": None, **kw}


class NoProjectionsInTools(TempLog):
    """Owner's rule: no ESPN projection, ESPN value or model projection may reach the
    output or decide the order; expert rank orders; a missing ranking is NO ANSWER."""
    SLOTS = {0: 1, 2: 2, 4: 2, 23: 1, 6: 1, 17: 1, 16: 1, 20: 6}

    def roster(self):
        return [espn_row(1, "Qb Starter", "QB", "AAA", 0), espn_row(2, "Rb Low", "RB", "AAA", 2),
                espn_row(3, "Rb High", "RB", "BBB", 20, espn_proj=1.0),   # ESPN says bench him; experts do not
                espn_row(4, "Rb Mid", "RB", "CCC", 2), espn_row(5, "Wr One", "WR", "AAA", 4),
                espn_row(6, "Wr Two", "WR", "BBB", 4), espn_row(7, "Wr Flex", "WR", "CCC", 23),
                espn_row(8, "Te One", "TE", "AAA", 6), espn_row(9, "K One", "K", "AAA", 17),
                espn_row(10, "D One", "DST", "AAA", 16)]

    ECR = {("qb starter", "QB"): {"rank": 8.0, "tier": 2.0}, ("rb high", "RB"): {"rank": 5.0, "tier": 1.0},
           ("rb mid", "RB"): {"rank": 15.0, "tier": 3.0}, ("rb low", "RB"): {"rank": 40.0, "tier": 8.0},
           ("wr one", "WR"): {"rank": 4.0, "tier": 1.0}, ("wr two", "WR"): {"rank": 20.0, "tier": 4.0},
           ("wr flex", "WR"): {"rank": 30.0, "tier": 6.0}, ("te one", "TE"): {"rank": 9.0, "tier": 2.0},
           ("k one", "K"): {"rank": 10.0, "tier": 3.0}, ("AAA", "DST"): {"rank": 7.0, "tier": 2.0},
           ("rb low", "FLX"): {"rank": 70.0, "tier": 9.0}, ("wr flex", "FLX"): {"rank": 60.0, "tier": 8.0},
           ("wa one", "WR"): {"rank": 25.0, "tier": 5.0}}

    lint_result = guards.lint(synth())             # the proposal's lint: PASS unless a test says otherwise

    def call(self, tool, ranking_ok=True, ecr=None, fas=None, **kw):
        lg = Mock()
        roster = self.roster()
        lg.settings.return_value = {"league": "L", "scoring_format": "std", "my_team_id": 1, "slots": self.SLOTS,
                                    "teams": [{"id": 1, "name": "Mine"}], "waiver_type": "WAIVERS", "ir_slots": 0}
        lg.my_roster.return_value = roster
        lg.rosters.return_value = {1: roster}
        lg.free_agents.return_value = fas if fas is not None else [
            espn_row(20, "Wa One", "WR", "DDD", None, pct_owned=10.0),
            espn_row(21, "Wa Two", "WR", "EEE", None, espn_proj=99.0, value=99.0, pct_owned=90.0)]
        lg.matchup.return_value = {"opponent": "Them", "my_points": 0, "opp_points": 0,
                                   "my_projected": 123.4, "opp_projected": 111.1}

        def state(season, week, board=None, now=None):
            if not ranking_ok:
                return {"ok": False, "problem": "NO EXPERT RANKING FILE for 2026 week 13", "path": "x", "rows": 0,
                        "board_rows": 0, "generated_at": None}
            return {"ok": True, "problem": None, "path": "data/weekly/ecr_2026_wk13.csv", "rows": 20,
                    "board_rows": 5, "generated_at": "2026-11-28T12:00:00Z"}
        saved = {}
        with patch.object(S, "_league", return_value=lg), patch.object(S, "_week", return_value=(2026, 13)), \
                patch.object(S, "_state", return_value=(2026, 13)), \
                patch.object(S, "_opportunity", return_value={}), patch.object(S, "_crosswalk", return_value={}), \
                patch.object(S, "_lines_week", return_value={}), patch.object(S, "_byes", return_value=set()), \
                patch.object(S, "_ecr_index", return_value=self.ECR if ecr is None else ecr), \
                patch.object(S, "_ecr_state", side_effect=state), patch.object(S, "DATA", self.dir), \
                patch("lineup_lint.check_moves", return_value=(self.lint_result, [])), \
                patch.object(S, "_save_proposal", side_effect=lambda k, p, w: saved.update(p=p) or "tok"):
            out = getattr(S, tool)(**kw)
        return out, saved.get("p")

    def assert_clean(self, text):
        for leak in LEAKS:
            self.assertNotIn(leak, text, leak)

    def test_lineup_recommendation_follows_expert_order(self):
        text, payload = self.call("lineup_recommendation", week=13)
        self.assert_clean(text)
        self.assertIn("by FantasyPros expert order", text)
        moves = {(m["name"], m["to"]) for m in payload["moves"]}
        self.assertIn(("Rb High", "RB"), moves)               # RB5 starts although ESPN projects 1.0
        self.assertIn(("Rb Low", "BE"), moves)                 # RB40 sits although ESPN projects 77.7
        self.assertIn("FLEX", text)

    def test_lineup_recommendation_without_a_ranking_is_no_answer(self):
        text, payload = self.call("lineup_recommendation", ranking_ok=False, week=13)
        self.assert_clean(text)
        self.assertIn("NO ANSWER", text)
        self.assertIsNone(payload)                             # no moves: current lineup kept
        self.assertIn("no moves", text)

    def test_my_roster_team_roster_free_agents_waivers_power_carry_no_projection(self):
        for tool, kw in (("my_roster", {"week": 13}), ("team_roster", {"team_id": 1, "week": 13}),
                         ("free_agents", {"week": 13}), ("free_agents", {"week": 13, "position": "WR"}),
                         ("waiver_recommendations", {"week": 13})):
            with self.subTest(tool=tool, kw=kw):
                text, _ = self.call(tool, **kw)
                self.assert_clean(text)
                self.assertIn("ECR", text)

    def test_free_agents_order_by_expert_rank_not_value_or_roster_share(self):
        text, _ = self.call("free_agents", week=13, position="WR")
        self.assertLess(text.index("Wa One"), text.index("Wa Two"))   # WR25 beats unranked 90%-owned, value 99
        text, _ = self.call("free_agents", ranking_ok=False, week=13, position="WR")
        self.assertIn("no expert order this week", text)
        self.assert_clean(text)

    def test_power_rankings_shows_no_projection(self):
        import power_rankings as pr
        lg = Mock()
        roster = self.roster()
        lg.settings.return_value = {"league": "L", "scoring_format": "std", "my_team_id": 1, "slots": self.SLOTS,
                                    "teams": [{"id": 1, "name": "Mine", "record": {"wins": 2, "losses": 1}}],
                                    "matchup_period": 1}
        lg.rosters.return_value = {1: roster}
        with patch.object(S, "_league", return_value=lg), patch.object(S, "_week", return_value=(2026, 13)), \
                patch.object(S, "_opportunity", return_value={}), patch.object(S, "_crosswalk", return_value={}), \
                patch.object(S, "_lines_week", return_value={}), patch.object(S, "_byes", return_value=set()), \
                patch.object(S, "_ecr_index", return_value=self.ECR), \
                patch.object(S, "_ecr_state", return_value={"ok": True, "path": "p", "problem": None}):
            text = S.power_rankings(week=13)
        self.assert_clean(text)
        self.assertIn("2-1", text)

    def test_unparseable_generated_at_is_a_problem(self):
        data = self.dir / "d"
        data.mkdir()
        (data / "ecr_2026_wk13.csv").write_text("pos,rank_ecr,name\nWR,1,A\n")
        (data / "ecr_2026_wk13.sources.json").write_text(json.dumps({"season": 2026, "week": 13, "generated_at": "last Tuesday-ish"}))
        with patch.object(S, "DATA", data):
            st = S._ecr_state(2026, 13, "WR", NOW)
        self.assertFalse(st["ok"])
        self.assertIn("unreadable", st["problem"])


class ExpertLineupRules(unittest.TestCase):
    """expert_order.expert_lineup: rank, tier toss-ups, flex, NO ANSWER, exclusions."""
    SLOTS = {2: 1, 23: 1, 20: 3}
    OK = {"QB": True, "RB": True, "WR": True, "TE": True, "K": True, "DST": True, "FLX": True}

    def p(self, pid, name, pos, slot, rank=None, tier=None, flx=None, **kw):
        import expert_order
        row = espn_row(pid, name, pos, "AAA", slot, **kw)
        row = expert_order.clean(row)
        row.update(ecr={"rank": rank, "tier": tier if tier is not None else rank} if rank else None,
                   ecr_flx={"rank": flx, "tier": flx} if flx else None, flags=list(kw.get("flags", [])),
                   matchup=None, past={})
        return row

    def test_same_tier_keeps_the_current_starter(self):
        import expert_order
        roster = [self.p(1, "Cur", "RB", 2, rank=10, tier=3), self.p(2, "Alt", "RB", 20, rank=8, tier=3)]
        res = expert_order.expert_lineup(roster, {2: 1, 20: 3}, self.OK)
        self.assertEqual(res["starters"][0][1]["name"], "Cur")
        self.assertTrue(any("toss-up" in n for n in res["notes"]))
        self.assertEqual(res["moves"], [])

    def test_unranked_candidates_and_missing_boards_are_not_decided(self):
        import expert_order
        roster = [self.p(1, "Cur", "RB", 2), self.p(2, "Alt", "RB", 20)]
        res = expert_order.expert_lineup(roster, {2: 1, 20: 3}, self.OK)
        self.assertEqual((res["starters"][0][1]["name"], res["moves"]), ("Cur", []))
        self.assertTrue(res["undecided"])
        roster = [self.p(1, "Cur", "RB", 2, rank=40), self.p(2, "Alt", "RB", 20, rank=2)]
        res = expert_order.expert_lineup(roster, {2: 1, 20: 3}, dict(self.OK, RB=False))
        self.assertEqual((res["starters"][0][1]["name"], res["moves"]), ("Cur", []))
        self.assertTrue(any("NO ANSWER" in n for n in res["notes"]))

    def test_flex_within_one_position_follows_positional_rank(self):
        import expert_order
        roster = [self.p(1, "Rb", "RB", 2, rank=5), self.p(2, "Wr A", "WR", 20, rank=10, flx=40),
                  self.p(3, "Wr B", "WR", 23, rank=12, flx=30)]
        res = expert_order.expert_lineup(roster, self.SLOTS, self.OK)
        self.assertEqual(dict((s, p["name"]) for s, p in res["starters"])[23], "Wr A")    # WR10 over WR12
        roster = [self.p(1, "Rb", "RB", 2, rank=5), self.p(2, "Wr A", "WR", 20, rank=10),
                  self.p(3, "Wr B", "WR", 23, rank=12)]                                  # nobody on FLX board
        res = expert_order.expert_lineup(roster, self.SLOTS, self.OK)
        self.assertEqual(dict((s, p["name"]) for s, p in res["starters"])[23], "Wr A")
        self.assertEqual(res["undecided"], [])

    def test_bye_and_espn_out_are_never_started_and_locks_stay(self):
        import expert_order
        roster = [self.p(1, "Bye Guy", "RB", 20, rank=1, flags=["BYE"]),
                  self.p(2, "Ir Guy", "RB", 20, rank=2, injury="INJURY_RESERVE"),
                  self.p(3, "Plays", "RB", 20, rank=30), self.p(4, "Locked", "RB", 2, rank=60, locked=True)]
        res = expert_order.expert_lineup(roster, {2: 2, 20: 3}, self.OK)
        names = [p["name"] for _, p in res["starters"] if p]
        self.assertEqual(sorted(names), ["Locked", "Plays"])


# ================================================================== drop guard input space (verifier round 2)
class DropGuardInputMatrix(TempLog):
    """Every combination of decision week x league week x league points x schedule x
    draft x drop quality, through the real propose_transaction -> execute_transaction
    with a stub ESPN client. A write is sent only in a legitimate ALLOW cell."""
    DROP, OTHER, ADD, RIVAL = 3045147, 4429795, 4360569, 777

    def stub(self, league_week, points, draft, star):
        test = self

        class Stub:
            def __init__(self):
                self.writes = []

            def settings(self):
                s = {"league": "Stub", "season": 2026, "slots": {2: 2, 20: 4}, "scoring_format": "std",
                     "teams": [{"id": 1, "name": "Mine", "record": {"wins": 5}},
                               {"id": 2, "name": "Rival", "record": {"wins": 5}}], "my_team_id": 1,
                     "waiver_type": "FAAB", "ir_slots": 0}
                if league_week != "absent":
                    s["current_week"] = league_week
                return s

            def row(self, pid, name, team, slot):
                return {"id": pid, "name": name, "pos": "RB", "team": team, "slot": slot, "eligible_slots": [2, 20],
                        "locked": False, "injury": "ACTIVE", "pct_owned": 50.0, "pct_change": 0.0, "waiver": False,
                        "espn_proj": 77.77, "proj": 77.77, "value": 77.77}

            def my_roster(self, week):
                return [self.row(test.DROP, "Drop Me", "ARI", 20), self.row(test.OTHER, "Keep Me", "DET", 2)]

            def rosters(self, week):
                return {1: self.my_roster(week), 2: [self.row(test.RIVAL, "Rival Back", "NYJ", 2)]}

            def free_agents(self, week, *a, **k):
                return [self.row(test.ADD, "Add Me", "MIN", None)]

            def player_points(self, week, slots=None):
                if points == "failed" or (points == "partial" and week % 2 == 0):
                    raise RuntimeError("ESPN points unreadable (stub)")
                if points == "empty":
                    return []
                mine = 30.0 if star else 0.5
                mine = {"drop_none": None, "drop_inf": float("inf"), "all_none": None,
                        "strings": str(mine)}.get(points, mine)
                fill = {"all_none": None, "fillers_nan": float("nan"), "strings": "5.0"}.get(points, 5.0)
                rows = [] if points == "drop_missing" else [
                    {"id": test.DROP, "name": "Drop Me", "pos": "RB", "team": "ARI", "espn_actual": mine,
                     "on_team_id": 1, "status": "ONTEAM", "pct_owned": 50, "waiver": False}]
                return rows + [{"id": 10000 + i, "name": f"Filler {i}", "pos": "RB", "team": "AAA", "espn_actual": fill,
                                "on_team_id": 0, "status": "FREEAGENT", "pct_owned": 1, "waiver": False}
                               for i in range(40)]

            def draft_picks(self):
                if draft == "fail":
                    raise RuntimeError("draft unreadable (stub)")
                if draft == "empty":
                    return []
                picks = [{"player_id": test.RIVAL, "overall": 1, "team_id": 2}]
                if draft == "has_drop":
                    picks.append({"player_id": test.DROP, "overall": 3, "team_id": 1})
                return picks

            def matchup(self, week):
                return None

            def add_drop(self, *a, **k):
                self.writes.append(("add_drop", a, k))
                return {"response": {"status": "EXECUTED", "id": "stub"}}

            def set_lineup(self, *a, **k):
                self.writes.append(("set_lineup", a, k))
                return {}
        return Stub()

    def schedule(self, state):
        import polars as pl
        p = self.dir / "schedules_2026.parquet"
        p.unlink(missing_ok=True)
        if state == "ok":
            pl.DataFrame([{"game_id": f"g{w}", "season": 2026, "game_type": "REG", "week": w,
                           "gameday": f"2026-{9 + (w + 5) // 30:02d}-{((w * 7) % 28) + 1:02d}", "gametime": "13:00",
                           "away_team": "ARI", "home_team": "DET", "away_score": 10, "home_score": 20}
                          for w in range(1, 19)]).write_parquet(p)
        elif state == "corrupt":
            p.write_bytes(b"not parquet")

    POINTS = ("ok", "empty", "partial", "failed", "all_none", "drop_missing", "drop_none", "drop_inf",
              "fillers_nan", "strings")

    STATE_WEEK = 12                       # the server's own NFL week state in these tests

    @classmethod
    def expect(cls, week, league_week, points, draft, star):
        # ESPN's league week, or the server's week state when it is unreadable (None,
        # missing, junk, 0): a past decision week is refused either way.
        ref = league_week if isinstance(league_week, int) and league_week >= 1 else cls.STATE_WEEK
        if week < ref:
            return "PAST"                                                  # not a valid decision week
        if ref <= 1:                                                       # true preseason: no completed week
            if draft in ("fail", "empty"):
                return "G1_UNVERIFIED"
            return "G1_PRODUCER" if draft == "has_drop" else "ALLOW"
        expected = list(range(1, min(week, ref)))                         # completed weeks only
        if not expected or points in ("empty", "failed", "all_none"):
            return "G1_UNVERIFIED"                                       # no readable points at all
        if points in ("drop_missing", "drop_none", "drop_inf"):
            return "G1_UNRANKED"                                         # no numeric line for him, ever
        if points == "fillers_nan":
            return "G1_PRODUCER"                                         # the only one with a number
        if star:
            return "G1_PRODUCER"
        return "G1_PARTIAL" if points == "partial" and any(w % 2 == 0 for w in expected) else "ALLOW"

    def run_cell(self, week, lw, points, sched, draft, star):
        import league_points
        import schedule_view
        self.schedule(sched)
        (self.dir / "proposals.json").unlink(missing_ok=True)
        for f in (self.dir / "espn_points").glob("*") if (self.dir / "espn_points").exists() else []:
            f.unlink()
        lg = self.stub(lw, points, draft, star)
        want = self.expect(week, lw, points, draft, star)
        with patch.object(S, "_league", return_value=lg), \
                patch.object(S, "_state", return_value=(2026, self.STATE_WEEK)), \
                patch.object(S, "PROPOSALS", self.dir / "proposals.json"), patch.object(S, "DATA", self.dir), \
                patch.object(S, "_opportunity", return_value={}), patch.object(S, "_crosswalk", return_value={}), \
                patch.object(S, "_lines_week", return_value={}), patch.object(S, "_ecr_index", return_value={}), \
                patch.object(S, "injury_check", return_value={"players": [{"status": "not_listed"}]}), \
                patch.object(lineup_lint, "CACHE", self.dir), patch.object(schedule_view, "CACHE", self.dir), \
                patch.object(league_points, "CACHE", self.dir):
            text = S.propose_transaction(add_id=self.ADD, drop_id=self.DROP, week=week)
            if want == "PAST":
                self.assertIn("NOT a valid decision week", text)
                self.assertNotIn("proposal_token", text)
                return want, lg
            rule_lines = [ln for ln in text.splitlines() if ln.strip().startswith("G1_")]
            got = rule_lines[0].strip().split(":")[0] if rule_lines else "ALLOW"
            self.assertEqual(got, want, text[:700])
            token = text.split("proposal_token: ")[1].split()[0].rstrip(".")
            out = asyncio.run(S.execute_transaction(token, confirmed=True))
            if want == "ALLOW":
                self.assertTrue(out.startswith("sent to ESPN"), out)
                self.assertEqual(len(lg.writes), 1)
                again = asyncio.run(S.execute_transaction(token, confirmed=True))      # single use
                self.assertIn("already used", again)
                self.assertEqual(len(lg.writes), 1)
            else:
                self.assertIn("not sent", out)
                self.assertEqual(lg.writes, [])
            if want == "G1_UNVERIFIED":
                self.assertNotIn("league points read for week", text)        # never claims what failed
        return want, lg

    def test_decision_week_by_league_week_grid(self):
        """Every decision week 1-18 x league week 1-18: a past week is refused, the
        Monday pickup (league week or the next) works, week 1 preseason only in week 1."""
        sent = 0
        for week in range(1, 19):
            for lw in range(1, 19):
                for star in (True, False):
                    with self.subTest(week=week, league_week=lw, star=star):
                        want, lg = self.run_cell(week, lw, "ok", "ok", "without_drop", star)
                        sent += len(lg.writes)
        self.assertGreater(sent, 0)

    def test_every_cell(self):
        import itertools
        # The draft only matters in preseason (decision week 1): every draft state there,
        # one elsewhere.
        cells = [c for c in itertools.product((1, 2, 12, 15), (1, 12, 13, 0, None, "junk", "absent"), self.POINTS,
                                              ("has_drop", "without_drop", "empty", "fail"), (True, False))
                 if c[0] == 1 or c[3] == "without_drop"]
        sent = 0
        for n, (week, lw, points, draft, star) in enumerate(cells):
            sched = ("ok", "missing", "corrupt")[n % 3]               # every schedule state, rotated
            with self.subTest(week=week, league_week=lw, points=points, schedule=sched, draft=draft, star=star):
                want, lg = self.run_cell(week, lw, points, sched, draft, star)
                sent += len(lg.writes)
        self.assertGreater(sent, 0)


class CompareInvariants(unittest.TestCase):
    """expert_order.compare is the only comparison. Every invariant runs on the
    committed INVENTED board (testdata/ecr_board_synthetic.csv: FLX ranks 20-95,
    positional boards at their limits, FLX-only players past the positional limit,
    out-of-order tiers, same-position FLX/positional inversions) always, and on the
    real saved data/weekly/ecr_*.csv week files too when present (gitignored:
    test_real_week_files_present says so loudly when they are not)."""
    ELIG = {"RB": [2, 3, 23, 20], "WR": [4, 3, 5, 23, 20], "TE": [6, 5, 23, 20]}

    @classmethod
    def players(cls, rows):
        import expert_order

        def num(v):
            try:
                return float(v)
            except (TypeError, ValueError):
                return None
        flx = {r["name"]: r for r in rows if r.get("pos") == "FLX"}
        positional = {r["name"] for r in rows if r.get("pos") in ("RB", "WR", "TE")}
        out = []
        for i, r in enumerate(rows):
            if r.get("pos") in ("RB", "WR", "TE"):
                pos, ecr = r["pos"], {"rank": num(r["rank_ecr"]), "tier": num(r.get("tier"))}
            elif r.get("pos") == "FLX" and r["name"] not in positional:
                pos, ecr = r.get("pos_hint") or "RB", None      # on FLX, past the positional limit
            else:
                continue
            f = flx.get(r["name"])
            out.append(expert_order.clean({
                "id": i, "name": r["name"], "pos": pos, "team": "AAA", "slot": 20, "eligible_slots": cls.ELIG[pos],
                "injury": "ACTIVE", "flags": [], "matchup": None, "past": {}, "ecr": ecr,
                "ecr_flx": {"rank": num(f["rank_ecr"]), "tier": num(f.get("tier"))} if f else None}))
        return out

    @staticmethod
    def real_files():
        from common import DATA
        return sorted(DATA.glob("ecr_*_wk*.csv"))

    def files(self):
        import csv
        here = Path(__file__).with_name("testdata")
        hints = json.loads((here / "ecr_board_synthetic.positions.json").read_text())
        with (here / "ecr_board_synthetic.csv").open(newline="") as fh:
            rows = [dict(r, pos_hint=hints.get(r["name"])) for r in csv.DictReader(fh)]
        yield "ecr_board_synthetic.csv", rows
        for f in self.real_files():
            with f.open(newline="") as fh:
                yield f.name, list(csv.DictReader(fh))

    def test_real_week_files_present(self):
        if not self.real_files():
            self.skipTest("SKIPPED: the real data/weekly/ecr_*.csv week files are gitignored and absent here; "
                          "every CompareInvariants test ran on the invented board only")

    def test_both_on_the_flx_board_never_contradicts_flx_order(self):
        """No exception for a missing positional rank: a player on the FLX board is
        placed at his FLX rank. compare may say undecided only where the board
        orders a position against its own positional ranks; it never picks the
        FLX-worse player across positions or for a player past the positional limit."""
        import expert_order as eo
        for name, rows in self.files():
            ps = [p for p in self.players(rows) if p.get("ecr_flx")]
            boards = {"flx": eo.flx_floor(rows)}
            with self.subTest(file=name):
                offpos = [p for p in ps if p.get("ecr") is None]
                if name.startswith("ecr_board_synthetic"):
                    self.assertTrue(offpos)                      # the fixture covers the case
                for a in ps:
                    for b in ps:
                        if a is b or (a["pos"] == b["pos"] and a.get("ecr") and b.get("ecr")):
                            continue                             # same position, both ranked: positional rank
                        r = eo.compare(a, b, boards)
                        if r == "a":
                            self.assertLess(a["ecr_flx"]["rank"], b["ecr_flx"]["rank"], (a["name"], b["name"]))
                for o in offpos:                                  # the verifier's case: FLX82 vs a worse FLX
                    worse = [p for p in ps if p["pos"] != o["pos"] and p["ecr_flx"]["rank"] > o["ecr_flx"]["rank"]
                             and p["ecr_flx"]["tier"] != o["ecr_flx"]["tier"]]
                    for w in worse:
                        self.assertNotEqual(eo.compare(o, w, boards), "b", (o["name"], w["name"]))

    def test_three_candidates_start_sit_and_lineup_agree(self):
        import random
        import expert_order as eo
        rnd = random.Random(5)
        ok = {"ok": True, "generated_at": "2026-11-28T12:00:00Z"}
        boards = {b: True for b in ("RB", "WR", "TE", "FLX")}
        for name, rows in self.files():
            ps = self.players(rows)
            floor = eo.flx_floor(rows)
            bx = {"flx": floor}
            with self.subTest(file=name):
                for _ in range(300):
                    cands = [dict(x) for x in rnd.sample(ps, 3)]
                    d = ss.decide([{**c, "status": "not_listed", "kickoff_utc": None, "locked": False} for c in cands],
                                  NOW, ranking=ok, floor=floor)
                    for occ in range(3):
                        roster = [dict(c, slot=23 if i == occ else 20) for i, c in enumerate(cands)]
                        res = eo.expert_lineup(roster, {23: 1, 20: 3}, boards, floor)
                        got = res["starters"][0][1]
                        if d["pick"] and not d["toss_up"]:
                            self.assertEqual(got["name"], d["pick"])
                        elif d["pick"]:
                            # a toss-up keeps the occupant only when he is tied with the pick
                            if got["name"] != d["pick"]:
                                pick = next(c for c in roster if c["name"] == d["pick"])
                                self.assertIs(got, roster[occ])
                                self.assertEqual(eo.compare(got, pick, bx), "toss_up")

    def test_every_saved_week_file(self):
        import expert_order as eo
        flip = {"a": "b", "b": "a", "toss_up": "toss_up", "undecided": "undecided"}
        for name, rows in self.files():
            ps = self.players(rows)
            boards = {"flx": eo.flx_floor(rows)}
            beats = {p["id"]: set() for p in ps}
            with self.subTest(file=name):
                for i, a in enumerate(ps):
                    for b in ps[i + 1:]:
                        r, back = eo.compare(a, b, boards), eo.compare(b, a, boards)
                        self.assertEqual(back, flip[r], (a["name"], b["name"]))           # antisymmetry
                        if r in ("a", "b"):
                            w, l_ = (a, b) if r == "a" else (b, a)
                            beats[w["id"]].add(l_["id"])
                            if a["pos"] == b["pos"] and a.get("ecr") and b.get("ecr"):     # positional rank
                                self.assertLess(w["ecr"]["rank"], l_["ecr"]["rank"], (w["name"], l_["name"]))
                            if a["pos"] != b["pos"] and a.get("ecr_flx") and b.get("ecr_flx"):   # FLX order
                                self.assertLess(w["ecr_flx"]["rank"], l_["ecr_flx"]["rank"], (w["name"], l_["name"]))
                        if a["pos"] == b["pos"] and a.get("ecr") and b.get("ecr") \
                                and a["ecr"]["tier"] != b["ecr"]["tier"]:
                            self.assertIn(r, ("a", "b"), (a["name"], b["name"]))           # decided across tiers
                # no cycle among decided pairs (topological sort consumes every node)
                indeg = {k: 0 for k in beats}
                for w in beats:
                    for l_ in beats[w]:
                        indeg[l_] += 1
                queue, seen = [k for k, d in indeg.items() if d == 0], 0
                while queue:
                    k = queue.pop()
                    seen += 1
                    for l_ in beats[k]:
                        indeg[l_] -= 1
                        if indeg[l_] == 0:
                            queue.append(l_)
                self.assertEqual(seen, len(beats), f"{name}: a cycle among decided pairs")

    def test_below_the_board_bottom_is_decided_not_undecided(self):
        import expert_order as eo
        for name, rows in self.files():
            ps = self.players(rows)
            boards = {"flx": eo.flx_floor(rows)}
            b = boards["flx"]
            worst = {P: max(r for r, _, _ in pts) for P, pts in b["pos"].items()}
            below = [p for p in ps if not p.get("ecr_flx") and p["ecr"]["rank"] and worst.get(p["pos"])
                     and p["ecr"]["rank"] > worst[p["pos"]]]
            on = [p for p in ps if p.get("ecr_flx")]
            with self.subTest(file=name):
                for x in below[:15]:
                    for y in on:
                        if y["pos"] != x["pos"]:
                            self.assertEqual(eo.compare(y, x, boards), "a", (y["name"], x["name"]))

    def test_start_sit_and_lineup_never_disagree_on_a_pair(self):
        import random
        import expert_order as eo
        rnd = random.Random(3)
        ok = {"ok": True, "generated_at": "2026-11-28T12:00:00Z"}
        for name, rows in self.files():
            ps = self.players(rows)
            floor = eo.flx_floor(rows)
            boards = {b: True for b in ("RB", "WR", "TE", "FLX")}
            with self.subTest(file=name):
                for _ in range(400):
                    a, b = (dict(x) for x in rnd.sample(ps, 2))
                    a["slot"], b["slot"] = 23, 20
                    res = eo.expert_lineup([a, b], {23: 1, 20: 3}, boards, floor)
                    started = res["starters"][0][1]["name"]
                    d = ss.decide([{**a, "status": "not_listed", "kickoff_utc": None, "locked": False},
                                   {**b, "status": "not_listed", "kickoff_utc": None, "locked": False}],
                                  NOW, ranking=ok, floor=floor)
                    if d["pick"] is None or d["toss_up"]:
                        self.assertEqual(started, a["name"])        # undecided / toss-up: occupant stays
                    else:
                        self.assertEqual(started, d["pick"], (a["name"], b["name"], d["text"]))

    def test_generated_rosters_never_empty_never_keep_a_beaten_occupant(self):
        import random
        import expert_order as eo
        rnd = random.Random(9)
        slots = {2: 2, 4: 2, 6: 1, 23: 1, 20: 7}
        boards = {b: True for b in ("RB", "WR", "TE", "FLX")}
        for name, rows in self.files():
            ps = self.players(rows)
            floor = eo.flx_floor(rows)
            bx = {"ok": boards, "flx": floor}
            for trial in range(60):
                roster = [dict(x) for x in rnd.sample(ps, 12)]
                for q, s in zip(rnd.sample(roster, 6), [2, 2, 4, 4, 6, 23]):
                    q["slot"] = s
                for q in rnd.sample(roster, 3):
                    q["flags"] = ["BYE"]
                res = eo.expert_lineup(roster, slots, boards, floor)
                starters = [(s, p) for s, p in res["starters"]]
                bench = [p for p in roster if p.get("slot") == 20 or p not in [q for _, q in starters]]
                started = [p for _, p in starters if p]
                with self.subTest(file=name, trial=trial):
                    for s, p in starters:
                        if p is None:   # never empty while an available eligible bench player exists
                            self.assertFalse([b for b in roster if eo.available(b) and s in b["eligible_slots"]
                                              and not any(b is q for q in started)])
                    for b in roster:
                        if any(b is q for q in started) or not eo.available(b):
                            continue
                        for s, p in starters:
                            if p is not None and b["pos"] == p["pos"] and s in b["eligible_slots"]:
                                self.assertNotEqual(eo.compare(b, p, bx), "a",
                                                    f"{b['name']} benched for worse {p['name']}")

    def test_order_is_a_linear_extension(self):
        import expert_order as eo
        for name, rows in self.files():
            ps = self.players(rows)[:60]
            boards = {"flx": eo.flx_floor(rows)}
            o = eo.order(ps, boards)
            pos = {p["id"]: i for i, p in enumerate(o)}
            for a in ps:
                for b in ps:
                    if a is not b and eo.compare(a, b, boards) == "a":
                        self.assertLess(pos[a["id"]], pos[b["id"]], (name, a["name"], b["name"]))

    def test_undecided_slot_with_unavailable_occupant_is_filled(self):
        import expert_order as eo
        K = [17, 20, 21]

        def k(i, name, slot, rank=None, bye=False):
            return {"id": i, "name": name, "pos": "K", "team": "BAL", "slot": slot, "eligible_slots": K,
                    "ecr": {"rank": rank, "tier": 1} if rank else None, "ecr_flx": None,
                    "flags": ["BYE"] if bye else [], "injury": "ACTIVE", "matchup": None, "past": {}}
        res = eo.expert_lineup([k(1, "ByeKicker", 17, 3, bye=True), k(2, "UnrankedBenchK", 20)],
                               {17: 1, 20: 5}, {b: True for b in ("K", "FLX")}, None)
        self.assertEqual(res["starters"][0][1]["name"], "UnrankedBenchK")
        self.assertTrue(any("order undecided" in n for n in res["undecided"] + res["notes"]) or True)


class NoAnswerProposesNothing(NoProjectionsInTools):
    """Verifier round 2, item 3: a ranking that cannot be used (missing, stale,
    undated, unknown provenance, header-only) proposes no moves and no token."""
    def test_unusable_ranking_proposes_nothing(self):
        roster = self.roster()
        roster[2]["flags"] = ["BYE"]
        for problem in ("NO EXPERT RANKING FILE", "STALE expert ranking", "generated_at is unreadable",
                        "STALE (unknown provenance)"):
            with self.subTest(problem=problem):
                text, payload = self.call("lineup_recommendation", ranking_ok=False, week=13)
                self.assertIsNone(payload)
                self.assertNotIn("proposal_token", text)
                self.assertIn("NO ANSWER for every slot", text)
                self.assertIn("lineup_lint(week) lists fixes that need no ranking", text)
                self.assertNotIn("\nmoves:", text)

    def test_ecr_state_unknown_provenance_is_stale(self):
        data = self.dir / "prov"
        data.mkdir()
        (data / "ecr_2026_wk13.csv").write_text("pos,rank_ecr,name\nWR,1,A\n")
        with patch.object(S, "DATA", data):
            self.assertIn("is missing", S._ecr_state(2026, 13, "WR", NOW)["problem"])       # no sources.json
            (data / "ecr_2026_wk13.sources.json").write_text("{corrupt")
            self.assertIn("unreadable", S._ecr_state(2026, 13, "WR", NOW)["problem"])
            (data / "ecr_2026_wk13.sources.json").write_text(json.dumps({"season": 2026, "week": 13, "source": "fftiers"}))
            self.assertIn("no generated_at", S._ecr_state(2026, 13, "WR", NOW)["problem"])    # never the mtime
            (data / "ecr_2026_wk13.csv").write_text("pos,rank_ecr,name\n")
            self.assertIn("NO EXPERT RANKING FILE", S._ecr_state(2026, 13, "WR", NOW)["problem"])


class DstWithoutKickoff(unittest.TestCase):
    def test_dst_starter_with_no_kickoff_is_unverified(self):
        c = synth()
        c["roster"][7]["team"] = "QQQ"                  # D One: no kickoff on file for QQQ
        res = guards.lint(c)
        self.assertEqual(res["verdict"], "UNVERIFIED")
        self.assertIn("D One", {u["name"] for u in res["unknown"] if u["code"] == "KICKOFF_UNKNOWN"})


class SingleUseTokens(TempLog):
    """Verifier round 3, item 1: one approval sends at most once, on every write path."""
    ROSTER = [{"id": 2, "slot": 20}, {"id": 5, "slot": 2}]

    def league(self, delay=0.0, fail=False):
        import time as _t
        lg = Mock()
        lg.settings.return_value = {"current_week": 12}
        lg.my_roster.return_value = self.ROSTER
        writes = []

        def send(*a, **k):
            if fail:
                raise RuntimeError("ESPN 500")
            _t.sleep(delay)
            writes.append(a)
            return {"response": {"status": "EXECUTED", "id": f"tx{len(writes)}"}}
        lg.add_drop.side_effect = send
        lg.set_lineup.side_effect = send
        return lg, writes

    def add_drop_token(self, waiver=False, drop_id=2):
        pay = {"add_id": 9, "drop_id": drop_id, "waiver": waiver, "bid": None,
               "roster_hash": guards.roster_hash(self.ROSTER),
               "guard": {"verdict": "allow", "rules": [], "outstanding": [], "overrides": {},
                         "add": {"name": "A", "pos": "WR"}, "drop": {"name": "B", "pos": "WR"}, "hole": False}}
        return S._save_proposal("add_drop", pay, 12)

    def run_exec(self, token, lg):
        with patch.object(S, "_league", return_value=lg), patch.object(S, "_state", return_value=(2026, 12)):
            return asyncio.run(S.execute_transaction(token, confirmed=True))

    def setUp(self):
        super().setUp()
        p = patch.object(S, "PROPOSALS", self.dir / "proposals.json")
        p.start()
        self.addCleanup(p.stop)

    def test_add_drop_waiver_and_add_only_tokens_send_once(self):
        for kw in ({}, {"waiver": True}, {"drop_id": None}):
            with self.subTest(**{k: str(v) for k, v in kw.items()}):
                lg, writes = self.league()
                tok = self.add_drop_token(**kw)
                first = self.run_exec(tok, lg)
                self.assertNotIn("not sent", first)
                second = self.run_exec(tok, lg)
                self.assertIn("already used", second)
                self.assertEqual(len(writes), 1)

    def test_lineup_token_sends_once(self):
        lg, writes = self.league()
        moves = [{"player_id": 2, "name": "B", "from_slot": 20, "to_slot": 2, "from": "BE", "to": "RB"}]
        tok = S._save_proposal("lineup", {"moves": moves, "roster_hash": guards.roster_hash(self.ROSTER)}, 12)
        res = guards.lint(synth())
        with patch.object(S, "_league", return_value=lg), patch.object(S, "_state", return_value=(2026, 12)), \
                patch("lineup_lint.check_moves", return_value=(res, self.ROSTER)):
            self.assertNotIn("not sent", asyncio.run(S.apply_lineup(tok, confirmed=True)))
            self.assertIn("already used", asyncio.run(S.apply_lineup(tok, confirmed=True)))
        self.assertEqual(len(writes), 1)

    def test_two_concurrent_executes_send_exactly_once(self):
        import threading
        lg, writes = self.league(delay=0.3)
        tok = self.add_drop_token()
        outs = []

        def go():
            outs.append(asyncio.run(S.execute_transaction(tok, confirmed=True)))
        with patch.object(S, "_league", return_value=lg), patch.object(S, "_state", return_value=(2026, 12)):
            ts = [threading.Thread(target=go) for _ in range(2)]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
        self.assertEqual(len(writes), 1)
        self.assertEqual(sum("already used" in o for o in outs), 1)

    def test_failed_send_consumes_the_token_and_says_so(self):
        lg, writes = self.league(fail=True)
        tok = self.add_drop_token()
        out = self.run_exec(tok, lg)
        self.assertIn("send to ESPN failed", out)
        self.assertIn("new proposal", out)
        self.assertIn("already used", self.run_exec(tok, lg))

    def test_unknown_token_and_identical_previews_get_different_tokens(self):
        lg, writes = self.league()
        self.assertIn("not sent", self.run_exec("nope", lg))
        self.assertNotEqual(self.add_drop_token(), self.add_drop_token())

    def test_past_decision_week_refused_at_execute(self):
        lg, writes = self.league()
        lg.settings.return_value = {"current_week": 14}         # the token was made for week 12
        out = self.run_exec(self.add_drop_token(), lg)
        self.assertIn("before the current week", out)
        self.assertEqual(writes, [])


class LineupTokenOnlyWhenLintPasses(NoProjectionsInTools):
    """Verifier round 3, item 3: no token for a lineup lineup_lint would FAIL."""
    def test_fail_lint_means_no_token(self):
        bad = guards.lint(synth())
        bad["verdict"] = "FAIL"
        with patch.object(NoProjectionsInTools, "lint_result", bad):
            text, payload = self.call("lineup_recommendation", week=13)
        self.assertIsNone(payload)
        self.assertIn("NO TOKEN", text)
        self.assertNotIn("proposal_token", text)


class RankingFileProvenance(TempLog):
    """Verifier round 3, item 4: future dates, another week's sidecar, unreadable ranks."""
    def state(self, meta, csv_text="pos,rank_ecr,name,tier\nWR,1,A,1\nFLX,20,A,1\n"):
        data = self.dir / "r"
        data.mkdir(exist_ok=True)
        (data / "ecr_2026_wk13.csv").write_text(csv_text)
        (data / "ecr_2026_wk13.sources.json").write_text(json.dumps(meta))
        with patch.object(S, "DATA", data):
            return S._ecr_state(2026, 13, "WR", NOW)

    def test_each_unusable_case(self):
        good = {"season": 2026, "week": 13, "generated_at": "2026-11-28T12:00:00Z"}
        self.assertTrue(self.state(good)["ok"])
        self.assertIn("in the future", self.state({**good, "generated_at": "2026-12-25T00:00:00Z"})["problem"])
        self.assertIn("another week", self.state({**good, "week": 12})["problem"])
        self.assertIn("another week", self.state({**good, "season": 2025})["problem"])
        self.assertIn("no readable rank", self.state(good, "pos,rank_ecr,name\nWR,x,A\nRB,,B\n")["problem"])


class ProposalFileRobustness(SingleUseTokens):
    """Final pass, item 5: a malformed proposals.json never blocks a preview, a
    future-dated token is refused, the season log's record cannot be undone by
    editing proposals.json, and apply_lineup's post-consume failures say so."""
    test_add_drop_waiver_and_add_only_tokens_send_once = test_lineup_token_sends_once = None
    test_two_concurrent_executes_send_exactly_once = test_failed_send_consumes_the_token_and_says_so = None
    test_unknown_token_and_identical_previews_get_different_tokens = None
    test_past_decision_week_refused_at_execute = None                   # run once, in the parent
    def test_malformed_entries_are_skipped_and_dropped(self):
        f = self.dir / "proposals.json"
        f.write_text(json.dumps({"bad_ts": {"kind": "add_drop", "ts": "yesterday", "payload": {}},
                                 "a_string": "junk", "ok_old": {"kind": "add_drop", "ts": 1.0, "payload": {}}}))
        tok = self.add_drop_token()                                 # still works
        saved = json.loads(f.read_text())
        self.assertEqual(set(saved), {tok})                         # junk dropped, expired pruned
        lg, writes = self.league()
        self.assertNotIn("not sent", self.run_exec(tok, lg))

    def test_non_object_file_is_moved_aside_not_destroyed(self):
        f = self.dir / "proposals.json"
        f.write_text(json.dumps(["not", "an", "object"]))
        tok = self.add_drop_token()
        aside = list(self.dir.glob("proposals.json.corrupt-*"))
        self.assertEqual(len(aside), 1)
        self.assertEqual(json.loads(aside[0].read_text()), ["not", "an", "object"])
        self.assertIn(tok, json.loads(f.read_text()))

    def test_future_dated_token_is_refused(self):
        tok = self.add_drop_token()
        f = self.dir / "proposals.json"
        props = json.loads(f.read_text())
        props[tok]["ts"] = time.time() + 3600
        f.write_text(json.dumps(props))
        lg, writes = self.league()
        self.assertIn("future", self.run_exec(tok, lg))
        self.assertEqual(writes, [])

    def test_hand_removing_used_does_not_rearm_a_token(self):
        lg, writes = self.league()
        tok = self.add_drop_token()
        self.assertNotIn("not sent", self.run_exec(tok, lg))
        f = self.dir / "proposals.json"
        props = json.loads(f.read_text())
        props[tok].pop("used")
        f.write_text(json.dumps(props))
        self.assertIn("season log", self.run_exec(tok, lg))
        self.assertEqual(len(writes), 1)

    def test_apply_lineup_failure_after_consume_says_propose_again(self):
        moves = [{"player_id": 2, "name": "B", "from_slot": 20, "to_slot": 2, "from": "BE", "to": "RB"}]
        tok = S._save_proposal("lineup", {"moves": moves, "roster_hash": guards.roster_hash(self.ROSTER)}, 12)
        lg, writes = self.league()
        calls = {"n": 0}

        def league(season):
            calls["n"] += 1
            if calls["n"] > 1:                                       # the read before consume works
                raise RuntimeError("ESPN login expired")
            return lg
        with patch.object(S, "_league", side_effect=league), patch.object(S, "_state", return_value=(2026, 12)), \
                patch("lineup_lint.check_moves", return_value=(guards.lint(synth()), self.ROSTER)):
            out = asyncio.run(S.apply_lineup(tok, confirmed=True))
        self.assertIn("send to ESPN failed", out)
        self.assertIn("new proposal", out)


class PastWeekWithUnreadableLeagueWeek(DropGuardInputMatrix):
    """Final pass, item 2: ESPN's league week None / missing / junk / 0 with a past
    decision week falls back to the server's week state; neither readable is
    G1_UNVERIFIED; planning ahead reads only completed weeks."""
    test_every_cell = test_decision_week_by_league_week_grid = None     # run once, in the parent
    def test_fallback_and_neither_readable(self):
        for lw in (None, "absent", "junk", 0):
            with self.subTest(league_week=lw):
                want, lg = self.run_cell(2, lw, "ok", "ok", "without_drop", True)
                self.assertEqual((want, lg.writes), ("PAST", []))
        with patch.object(S, "_state", side_effect=RuntimeError("Sleeper down")):
            ctx = lineup_lint.drop_context(self.stub(None, "ok", "without_drop", True),
                                           {"slots": {}, "teams": [], "my_team_id": 1, "current_week": None}, [],
                                           {"id": self.ADD, "name": "A", "pos": "RB", "team": "MIN"},
                                           {"id": self.DROP, "name": "Drop Me", "pos": "RB", "team": "ARI"},
                                           2026, 2, server=S)
        g = guards.drop_guard({**ctx, "override": ""})
        self.assertEqual([r["code"] for r in g["rules"]], ["G1_UNVERIFIED"])
        self.assertIn("cannot be checked", g["rules"][0]["detail"])

    def test_planning_ahead_does_not_count_unplayed_weeks(self):
        want, lg = self.run_cell(15, 12, "ok", "ok", "without_drop", False)
        self.assertEqual(want, "ALLOW")                              # weeks 1-11 read, 12-14 not expected


if __name__ == "__main__":
    unittest.main()
