"""In-season guards: lineup lint, drop guard, season log, freshness, the
propose/execute gate. Offline: the fixture is an INVENTED season
(testdata/replay_synthetic.json, testdata/make_synthetic.py; real league data
never goes in this public repo) or built in each test."""
import asyncio
import csv
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import polars as pl

import advisor
import replay
import guards
import mcp_server as S
import schedule_view as sv
import season_log

FIX = replay.load(replay.SYNTHETIC)
UTC = timezone.utc
SEASON = FIX["season"]


def lint_ctx(week: int, **over) -> dict:
    c = replay.lint_context(FIX, week)
    c.update(over)
    return c


def drop_ctx(name: str, **over) -> dict:
    c = json.loads(json.dumps(FIX["drop"][name]))
    c["byes"] = set(c["byes"])
    for k in ("points", "opportunity"):
        if c.get(k):
            c[k] = {(k2 if k2.startswith("name:") else int(k2)): v for k2, v in c[k].items()}
    c.setdefault("log", {"adds_week": 0, "adds_season": 0, "added_week": {}})
    c.setdefault("holes", set())
    c.update(over)
    return c


def codes(items):
    return [f["code"] for f in items]


# ------------------------------------------------------------------ helpers for synthetic lineups
NOW = datetime(2026, 11, 29, 15, 0, tzinfo=UTC)          # Sunday 10:00 ET
SUN1 = datetime(2026, 11, 29, 18, 0, tzinfo=UTC)         # 13:00 ET
SUN4 = datetime(2026, 11, 29, 21, 25, tzinfo=UTC)        # 16:25 ET
THU = datetime(2026, 11, 27, 1, 15, tzinfo=UTC)          # Thu 20:15 ET (relative to a Thu run)
SLOTS = {0: 1, 2: 2, 3: 1, 4: 2, 6: 1, 16: 1, 17: 1, 20: 7}
ELIG = {"QB": [0, 20], "RB": [2, 3, 20], "WR": [4, 3, 20], "TE": [6, 20], "DST": [16, 20], "K": [17, 20]}


def P(pid, name, pos, team, slot, **kw):
    return {"id": pid, "name": name, "pos": pos, "team": team, "slot": slot,
            "eligible_slots": ELIG[pos], "locked": False, "espn_tag": "ACTIVE", **kw}


def base_roster():
    return [P(1, "Q One", "QB", "AAA", 0), P(2, "R One", "RB", "AAA", 2), P(3, "R Two", "RB", "BBB", 2),
            P(4, "W Flex", "WR", "CCC", 3), P(5, "W One", "WR", "AAA", 4), P(6, "W Two", "WR", "BBB", 4),
            P(7, "T One", "TE", "CCC", 6), P(8, "D One", "DST", "AAA", 16), P(9, "K One", "K", "BBB", 17),
            P(10, "R Bench", "RB", "DDD", 20), P(11, "W Bench", "WR", "DDD", 20), P(12, "T Bench", "TE", "DDD", 20)]


def synth(roster=None, **over):
    roster = roster or base_roster()
    c = {"season": 2026, "week": 13, "phase": "adhoc", "now": NOW, "slots": SLOTS, "roster": roster,
         "byes": {"ZZZ"}, "kickoffs": {t: SUN1 for t in ("AAA", "BBB", "CCC", "DDD")},
         "official": {p["id"]: {"status": "not_listed", "source": "club report", "retrieved_at": "2026-11-28T20:00:00Z"}
                      for p in roster},
         "ppg": {p["id"]: {"ppg": 10.0, "games": 10} for p in roster}, "stale": []}
    c.update(over)
    return c


class LintGolden(unittest.TestCase):
    """The invented season's rule shapes (testdata/make_synthetic.py)."""
    def test_two_bye_starters_fail_with_bench_fixes(self):
        res = guards.lint(lint_ctx(6))
        self.assertEqual((res["verdict"], res["exit_code"]), ("FAIL", 2))
        byes = {h["name"]: h["fix"] for h in res["hard"] if h["code"] == "BYE"}
        self.assertEqual(sorted(byes), ["Reed Cedar", "Tad Ivy"])
        self.assertEqual((byes["Reed Cedar"]["name"], byes["Tad Ivy"]["name"]), ("Rex Dunmore", "Ted Oak"))
        self.assertIn("pts/game", byes["Reed Cedar"]["basis"])
        self.assertIn("not a projection", byes["Reed Cedar"]["basis"])
        moves = {(m["name"], m["to"]) for m in res["fix_moves"]}
        self.assertIn(("Reed Cedar", "BE"), moves)
        self.assertIn(("Rex Dunmore", "RB"), moves)

    def test_out_te_with_no_healthy_cover_is_a_hole(self):
        res = guards.lint(lint_ctx(8))
        h = next(h for h in res["hard"] if h["name"] == "Tad Ivy")
        self.assertEqual((h["code"], h["fix"]["hole"]), ("OFFICIAL_OUT", "TE"))
        self.assertIn("HOLE", h["fix"]["move"])
        self.assertNotIn("Tad Ivy", {m["name"] for m in res["fix_moves"]})   # a hole is not a move

    def test_questionable_starter_with_clean_alternatives_warns_never_swaps(self):
        res = guards.lint(lint_ctx(4))
        self.assertEqual((res["verdict"], res["exit_code"]), ("WARN", 1))
        self.assertEqual(res["hard"], [])
        q = [s for s in res["soft"] if s["code"] == "Q_WITH_CLEAN_ALT"]
        self.assertEqual(len(q), 1)
        self.assertEqual(q[0]["name"], "Reed Cedar")
        self.assertTrue(q[0]["ack_required"])
        self.assertFalse(q[0]["fix"]["auto"])
        self.assertEqual(sorted(a["name"] for a in q[0]["evidence"]["alternatives"]), ["Lou Maple", "Rex Dunmore"])
        self.assertEqual(res["fix_moves"], [])

    def test_table_is_short_and_names_the_fix(self):
        text = guards.table(guards.lint(lint_ctx(6)))
        self.assertIn("FAIL (exit 2)", text)
        self.assertIn("Rex Dunmore BE -> RB", text)
        self.assertLess(len(text.splitlines()), 40)


class LintRules(unittest.TestCase):
    def test_clean_lineup_passes(self):
        res = guards.lint(synth())
        self.assertEqual((res["verdict"], res["exit_code"]), ("PASS", 0), res)

    def test_no_bench_outscores_starter_rule(self):
        c = synth()
        c["ppg"][10] = {"ppg": 30.0, "games": 10}      # bench RB far ahead on season PPG
        c["ppg"][2] = {"ppg": 2.0, "games": 10}
        self.assertEqual(guards.lint(c)["verdict"], "PASS")

    def test_pending_status_is_unverified_never_pass(self):
        c = synth()
        c["official"][5]["status"] = "pending"
        res = guards.lint(c)
        self.assertEqual((res["verdict"], res["exit_code"]), ("UNVERIFIED", 3))
        self.assertIn("STATUS_UNKNOWN", codes(res["unknown"]))

    def test_missing_status_row_is_unknown_not_healthy(self):
        c = synth()
        del c["official"][5]
        self.assertEqual(guards.lint(c)["verdict"], "UNVERIFIED")

    def test_pending_two_hours_before_kickoff_on_final_run_is_hard(self):
        c = synth(phase="sun", now=SUN1 - timedelta(hours=2))
        c["official"][5]["status"] = "pending"
        res = guards.lint(c)
        self.assertEqual((res["verdict"], res["exit_code"]), ("FAIL", 2))
        self.assertIn("UNVERIFIED_FINAL", codes(res["hard"]))

    def test_missing_schedule_week_is_unknown_not_no_byes(self):
        res = guards.lint(synth(byes=None))
        self.assertEqual(res["verdict"], "UNVERIFIED")
        self.assertIn("UNKNOWN_SCHEDULE", codes(res["unknown"]))
        self.assertTrue(all(r["on_bye"] is None for r in res["lineup"]))

    def test_out_and_doubtful_are_hard_with_bench_fix(self):
        c = synth()
        c["official"][2]["status"] = "out"
        c["official"][7]["status"] = "doubtful"
        res = guards.lint(c)
        self.assertEqual(sorted(codes(res["hard"])), ["OFFICIAL_DOUBTFUL", "OFFICIAL_OUT"])
        fixes = {h["name"]: h["fix"]["name"] for h in res["hard"]}
        self.assertEqual(fixes, {"R One": "R Bench", "T One": "T Bench"})

    def test_espn_ir_without_official_row_is_hard(self):
        r = base_roster()
        r[4]["espn_tag"] = "INJURY_RESERVE"
        res = guards.lint(synth(r))
        self.assertIn("ESPN_OUT_IR_SUSP", codes(res["hard"]))

    def test_empty_slot_is_hard(self):
        r = [p for p in base_roster() if p["id"] != 7]
        res = guards.lint(synth(r))
        h = next(h for h in res["hard"] if h["code"] == "EMPTY_SLOT")
        self.assertEqual(h["fix"]["name"], "T Bench")

    def test_locked_players_never_moved(self):
        r = base_roster()
        r[1]["locked"] = True                                  # starter, game under way
        r[9]["locked"] = True                                  # bench RB, game under way
        c = synth(r)
        c["official"][2]["status"] = "out"
        c["official"][3]["status"] = "out"
        res = guards.lint(c)
        self.assertNotIn("R One", [h["name"] for h in res["hard"]])
        r2 = next(h for h in res["hard"] if h["name"] == "R Two")
        self.assertNotEqual(r2["fix"].get("name"), "R Bench")
        self.assertNotIn(10, {m["player_id"] for m in res["fix_moves"]})
        self.assertNotIn(2, {m["player_id"] for m in res["fix_moves"]})

    def test_bye_bench_player_is_never_the_fix(self):
        r = base_roster()
        r[9]["team"] = "ZZZ"                                   # bench RB on bye
        c = synth(r)
        c["official"][2]["status"] = "out"
        h = guards.lint(c)["hard"][0]
        self.assertEqual(h["fix"].get("hole"), "RB")

    def test_thursday_player_in_flex_is_a_timing_warning(self):
        c = synth()
        c["kickoffs"] = dict(c["kickoffs"], CCC=SUN1 - timedelta(days=3), DDD=SUN4)
        r = c["roster"]
        r[5]["team"] = "DDD"                                   # W Two plays latest, in a WR slot
        res = guards.lint(c)
        t = next(s for s in res["soft"] if s["code"] == "TIMING_ONLY")
        self.assertIn("no points change", t["fix"]["move"])

    def test_thursday_run_ignores_sunday_reports(self):
        c = synth(phase="thu", now=THU - timedelta(hours=3))
        for o in c["official"].values():
            o["status"] = "pending"
        c["kickoffs"] = dict(c["kickoffs"], AAA=THU)
        res = guards.lint(c)
        names = {f["name"] for f in res["hard"] + res["unknown"]}
        self.assertTrue(names)
        self.assertTrue(names <= {"Q One", "R One", "W One"}, names)

    def test_stale_input_is_a_warning(self):
        res = guards.lint(synth(stale=["saved bundle is 2026 week 8"]))
        self.assertEqual(res["verdict"], "WARN")
        self.assertEqual(codes(res["soft"]), ["STALE_INPUT"])

    def test_error_result_is_exit_4(self):
        res = guards.error_result(2026, 13, "sun", "EspnError: refused")
        self.assertEqual((res["verdict"], res["exit_code"]), ("ERROR", 4))
        self.assertIn("ERROR", guards.table(res))


class DropGuard(unittest.TestCase):
    def test_producer_drop_needs_override(self):
        g = guards.drop_guard(drop_ctx("producer_wk4"))
        self.assertEqual(g["verdict"], "needs-override")
        r = next(r for r in g["rules"] if r["code"] == "G1_PRODUCER")
        self.assertLessEqual(r["evidence"]["points_rank"], 30)
        self.assertEqual(len(r["evidence"]["alternatives"]), 3)

    def test_user_override_of_the_named_rule_releases_the_drop(self):
        g = guards.drop_guard(drop_ctx("producer_wk4", override="G1_PRODUCER"))
        self.assertEqual(g["verdict"], "info")
        self.assertTrue(all(r["overridden"] for r in g["rules"]))
        self.assertEqual(g["overrides"], {"G1_PRODUCER": "user"})

    def test_injured_override_rejected_for_a_healthy_drop(self):
        g = guards.drop_guard(drop_ctx("producer_wk4", override="G1_PRODUCER:injured_multiweek"))
        self.assertEqual(g["verdict"], "needs-override")

    def test_injured_override_follows_the_official_report_not_espn(self):
        self.assertEqual(guards.drop_guard(drop_ctx("ir_rb_for_dst_wk4"))["verdict"], "needs-override")
        # ESPN says IR, no official row: the ESPN tag alone no longer clears him (bug 6).
        g = guards.drop_guard(drop_ctx("ir_rb_for_dst_wk4", override="G1_PRODUCER:injured_multiweek"))
        self.assertEqual(g["verdict"], "needs-override")
        self.assertTrue(any("not an official designation" in i for i in g["info"]))
        # Official club report Out: accepted.
        g = guards.drop_guard(drop_ctx("ir_rb_for_dst_wk4", override="G1_PRODUCER:injured_multiweek",
                                       official={1002: {"status": "out"}}))
        self.assertEqual(g["verdict"], "info")
        # Official Questionable with an ESPN IR tag: rejected.
        g = guards.drop_guard(drop_ctx("ir_rb_for_dst_wk4", override="G1_PRODUCER:injured_multiweek",
                                       official={1002: {"status": "questionable"}}))
        self.assertEqual(g["verdict"], "needs-override")

    def test_kicker_for_kicker_swap_needs_override(self):
        g = guards.drop_guard(drop_ctx("k_swap_wk3"))
        self.assertEqual(g["verdict"], "needs-override")
        self.assertEqual([r["code"] for r in g["rules"]], ["G2_KICKER_HOLD"])

    def test_kicker_swap_for_ir_kicker_allowed(self):
        g = guards.drop_guard(drop_ctx("ir_k_swap_wk5"))
        self.assertNotEqual(g["verdict"], "needs-override")

    def test_kicker_swap_on_bye_allowed(self):
        c = drop_ctx("k_swap_wk3")
        c["byes"] = {c["drop"]["team"]}
        self.assertNotEqual(guards.drop_guard(c)["verdict"], "needs-override")

    def test_role_lost_needs_a_note(self):
        self.assertEqual(guards.drop_guard(drop_ctx("producer_wk4", override="G1_PRODUCER:role_lost"))["verdict"],
                         "needs-override")
        g = guards.drop_guard(drop_ctx("producer_wk4", override="G1_PRODUCER:role_lost",
                                       override_note="depth_chart: WR4 now"))
        self.assertEqual(g["verdict"], "info")

    def test_unrankable_drop_needs_override(self):
        g = guards.drop_guard(drop_ctx("producer_wk4", points=None, opportunity=None))
        self.assertEqual([r["code"] for r in g["rules"]], ["G1_UNVERIFIED"])

    def test_bad_override_rejected(self):
        with self.assertRaises(ValueError):
            guards.drop_guard(drop_ctx("producer_wk4", override="because"))


class Churn(unittest.TestCase):
    def ctx(self, **over):
        add = {"id": 900, "name": "New WR", "pos": "WR", "team": "AAA"}
        drop = {"id": 901, "name": "Old WR", "pos": "WR", "team": "BBB", "espn_tag": "ACTIVE"}
        # 40 WRs ahead of the drop on points: he is ranked and not a producer.
        pts = {i: {"name": f"W{i}", "pos": "WR", "value": 100.0 - i} for i in range(1, 41)}
        pts[901] = {"name": "Old WR", "pos": "WR", "value": 0.0}
        c = {"season": 2026, "week": 6, "roster": [], "add": add, "drop": drop, "points": pts, "opportunity": {},
             "official": {}, "byes": set(), "holes": set(),
             "log": {"adds_week": 0, "adds_season": 0, "added_week": {}}}
        c.update(over)
        return c

    def test_third_skill_add_in_a_week_needs_override(self):
        g = guards.drop_guard(self.ctx(log={"adds_week": 2, "adds_season": 4, "added_week": {}}))
        self.assertIn("G3_CHURN_WEEK", [r["code"] for r in g["rules"]])
        self.assertEqual(g["verdict"], "needs-override")

    def test_hole_fill_is_exempt_from_counts(self):
        g = guards.drop_guard(self.ctx(log={"adds_week": 5, "adds_season": 20, "added_week": {}}, holes={"WR"}))
        self.assertNotEqual(g["verdict"], "needs-override")

    def test_season_budget(self):
        g = guards.drop_guard(self.ctx(log={"adds_week": 0, "adds_season": 10, "added_week": {}}))
        self.assertIn("G3_CHURN_SEASON", [r["code"] for r in g["rules"]])

    def test_redrop_within_two_weeks(self):
        g = guards.drop_guard(self.ctx(log={"adds_week": 0, "adds_season": 1, "added_week": {901: 5}}))
        self.assertIn("G3_REDROP", [r["code"] for r in g["rules"]])
        g = guards.drop_guard(self.ctx(log={"adds_week": 0, "adds_season": 1, "added_week": {901: 5}},
                                       official={901: {"status": "out"}}))
        self.assertNotIn("G3_REDROP", [r["code"] for r in g["rules"]])

    def test_dst_swap_is_exempt(self):
        g = guards.drop_guard(self.ctx(add={"id": -1, "name": "A D/ST", "pos": "DST", "team": "AAA"},
                                       drop={"id": -2, "name": "B D/ST", "pos": "DST", "team": "BBB"},
                                       log={"adds_week": 6, "adds_season": 30, "added_week": {-2: 6}}))
        self.assertEqual(g["verdict"], "allow")

    def test_rival_info_is_info_only(self):
        c = drop_ctx("producer_wk4", override="G1_PRODUCER",
                     rivals=[{"team": "Rival", "healthy": 1, "slots": 2}, {"team": "Fine", "healthy": 3, "slots": 2}])
        g = guards.drop_guard(c)
        self.assertEqual(g["verdict"], "info")
        self.assertTrue(any("RIVAL_INFO" in i and "Rival" in i and "Fine" not in i for i in g["info"]))


class ProposeExecuteGate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = patch.dict(os.environ, {"FF_SEASON_LOG_DIR": tmp.name})
        p.start()
        self.addCleanup(p.stop)

    def preview(self, verdict):
        league = Mock()
        settings = {"league": "Test League", "my_team_id": 1}
        add = {"id": 1, "name": "New K", "pos": "K", "team": "CAR", "proj": 5, "value": 6, "waiver": False}
        drop = {"id": 2, "name": "Old K", "pos": "K", "team": "SEA", "value": 3}
        ok = verdict != "needs-override"
        guard = {"verdict": verdict, "override": "G2_KICKER_HOLD:user" if ok else None,
                 "overrides": {"G2_KICKER_HOLD": "user"} if ok else {}, "info": [], "hole": False,
                 "rules": [{"code": "G2_KICKER_HOLD", "detail": "hold", "accepts": ["user"],
                            "overridden": ok, "override_reason": "user" if ok else None}]}
        saved = {}
        with patch.object(S, "_state", return_value=(2026, 4)), \
                patch.object(S, "_evidence_roster", return_value=(league, settings, [drop], [add])), \
                patch.object(S, "_drop_guard", return_value=guard), \
                patch.object(S, "_save_proposal", side_effect=lambda k, p, w: saved.update(p=p) or "tok"):
            text = S.propose_transaction(add_id=1, drop_id=2, week=4)
        league.add_drop.assert_not_called()
        return text, saved["p"]

    def test_needs_override_preview_is_not_executable(self):
        text, payload = self.preview("needs-override")
        self.assertIn("NOT executable", text)
        self.assertNotIn("ASK THE USER", text)
        self.assertEqual(payload["guard"]["verdict"], "needs-override")

    def test_execute_refuses_needs_override_token(self):
        _, payload = self.preview("needs-override")
        league = Mock()
        with patch.object(S, "_load_proposal", return_value={"kind": "add_drop", "payload": payload, "week": 4}), patch.object(S, "_consume_proposal", return_value={"kind": "add_drop", "payload": payload, "week": 4}), \
                patch.object(S, "_league", return_value=league), patch.object(S, "_state", return_value=(2026, 4)):
            out = asyncio.run(S.execute_transaction("tok", confirmed=True))
        self.assertIn("not sent", out)
        league.add_drop.assert_not_called()

    def test_execute_refuses_token_without_guard(self):
        league = Mock()
        pay = {"add_id": 1, "drop_id": 2, "waiver": False, "bid": None}
        with patch.object(S, "_load_proposal", return_value={"kind": "add_drop", "payload": pay, "week": 4}), patch.object(S, "_consume_proposal", return_value={"kind": "add_drop", "payload": pay, "week": 4}), \
                patch.object(S, "_league", return_value=league), patch.object(S, "_state", return_value=(2026, 4)):
            self.assertIn("not sent", asyncio.run(S.execute_transaction("tok", confirmed=True)))
        league.add_drop.assert_not_called()

    def test_execute_sends_allowed_token_and_logs_it(self):
        text, payload = self.preview("info")
        self.assertIn("ASK THE USER", text)
        league = Mock()
        league.add_drop.return_value = {"response": {"ok": True}}
        league.my_roster.return_value = [{"id": 2, "name": "Old K", "pos": "K", "team": "SEA", "value": 3}]
        with patch.object(S, "_load_proposal", return_value={"kind": "add_drop", "payload": payload, "week": 4}), patch.object(S, "_consume_proposal", return_value={"kind": "add_drop", "payload": payload, "week": 4}), \
                patch.object(S, "_league", return_value=league), patch.object(S, "_state", return_value=(2026, 4)):
            out = asyncio.run(S.execute_transaction("tok", confirmed=True))
        self.assertIn("sent to ESPN", out)
        league.add_drop.assert_called_once()
        self.assertEqual(season_log.churn_counts(2026, 4)["adds_season"], 1)

    def test_override_travels_in_the_token_payload(self):
        league = Mock()
        settings = {"league": "T", "my_team_id": 1, "slots": {17: 1}}
        add = {"id": 1, "name": "New K", "pos": "K", "team": "CAR", "proj": 5, "value": 6, "waiver": False}
        drop = {"id": 2, "name": "Old K", "pos": "K", "team": "SEA", "value": 3, "injury": "ACTIVE"}
        saved = {}
        with patch.object(S, "_state", return_value=(2026, 4)), \
                patch.object(S, "_evidence_roster", return_value=(league, settings, [drop], [add])), \
                patch.object(S, "injury_check", return_value={"players": [{"status": "not_listed"}]}), \
                patch("lineup_lint.byes_for", return_value=set()), \
                patch("league_points.week_points", return_value=[]), \
                patch.object(S, "_save_proposal", side_effect=lambda k, p, w: saved.update(p=p) or "tok"):
            blocked = S.propose_transaction(add_id=1, drop_id=2, week=4)
            p1 = saved["p"]
            allowed = S.propose_transaction(add_id=1, drop_id=2, week=4, override="G2_KICKER_HOLD")
            p2 = saved["p"]
        self.assertIn("G2_KICKER_HOLD", blocked)
        self.assertEqual(p1["guard"]["verdict"], "needs-override")
        self.assertEqual((p2["guard"]["verdict"], p2["guard"]["overrides"]), ("info", {"G2_KICKER_HOLD": "user"}))
        self.assertIn("OVERRIDDEN", allowed)


class LintTool(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = patch.dict(os.environ, {"FF_SEASON_LOG_DIR": tmp.name})
        p.start()
        self.addCleanup(p.stop)

    def test_tool_returns_table_logs_run_and_saves_fix_token(self):
        c = synth()
        c["official"][2]["status"] = "out"
        with patch.object(S, "_week", return_value=(2026, 13)), \
                patch("lineup_lint.live_context", return_value=c) as live, \
                patch.object(S, "_save_proposal", return_value="fixtok") as save:
            res = S.lineup_lint(week=13, phase="sun")
        self.assertIs(live.call_args.args[-1], S)               # the running server is passed in
        self.assertEqual((res["verdict"], res["fix_token"]), ("FAIL", "fixtok"))
        self.assertEqual(save.call_args.args[0], "lineup")
        self.assertIn("R Bench BE -> RB", res["table"])
        self.assertEqual(season_log.last_lint(2026, 13)["verdict"], "FAIL")

    def test_read_failure_is_error_exit_4_and_logged(self):
        with patch.object(S, "_week", return_value=(2026, 13)), \
                patch("lineup_lint.live_context", side_effect=RuntimeError("ESPN refused")):
            res = S.lineup_lint(week=13)
        self.assertEqual((res["verdict"], res["exit_code"]), ("ERROR", 4))
        self.assertEqual(season_log.last_lint(2026, 13)["verdict"], "ERROR")


class KickerAndAdvisor(unittest.TestCase):
    def test_no_kicker_upgrade_flag(self):
        roster = [{"id": 1, "name": "My K", "pos": "K", "value": 5.0, "team": "AAA"}]
        fas = [{"id": i, "name": f"Wire K{i}", "pos": "K", "value": 12.0, "team": "BBB"} for i in range(2, 5)]
        needs = advisor.positional_needs(roster, fas, SLOTS)
        self.assertFalse([n for n in needs if n["pos"] == "K" and n["kind"] == "upgrade"])

    def test_kicker_rankings_says_hold(self):
        bundle = {"label": "2026 Week 13", "k": [{"abbr": "AAA", "home": True, "opp": "BBB", "imp": 25.0, "dome": False}]}
        with patch.object(S, "_week", return_value=(2026, 13)), patch.object(S, "_bundle", return_value=bundle):
            self.assertIn("HOLD your kicker", S.kicker_rankings(week=13))


class Freshness(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.data, self.cache = root / "data", root / "cache"
        self.data.mkdir()
        self.cache.mkdir()
        for name, value in (("DATA", self.data), ("CACHE", self.cache)):
            p = patch.object(sv, name, value)
            p.start()
            self.addCleanup(p.stop)

        def g(week, away, home, day, a=None, h=None):
            return {"game_id": f"x{week}{away}", "season": 2026, "game_type": "REG", "week": week,
                    "gameday": day, "weekday": "Sunday", "gametime": "13:00", "away_team": away,
                    "home_team": home, "away_score": a, "home_score": h, "spread_line": None,
                    "total_line": None, "roof": "outdoors", "stadium": "X"}
        pl.DataFrame([g(7, "AAA", "BBB", "2026-10-25", 10, 20), g(8, "CCC", "DDD", "2026-11-01"),
                      g(13, "AAA", "CCC", "2026-11-29")]).write_parquet(self.cache / "schedules_2026.parquet")
        with (self.data / "advanced_usage_2026_weekly.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["week", "team"])
            w.writeheader()
            w.writerows([{"week": 7, "team": "AAA"}, {"week": 7, "team": "BBB"}])

    def test_game_past_kickoff_counts_as_finished_without_a_cached_score(self):
        gap = sv.usage_gap(2026, now=datetime(2026, 11, 26, tzinfo=UTC))
        self.assertIn("CCC@DDD", gap)
        self.assertIn("schedule cache is stale too", gap)
        self.assertNotIn("AAA@CCC", gap)                      # not kicked off yet

    def test_no_gap_when_everything_past_is_on_file(self):
        self.assertIsNone(sv.usage_gap(2026, now=datetime(2026, 10, 30, tzinfo=UTC)))

    def test_week_status_reports_build_age_and_lint(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (self.data / "latest.json").write_text(json.dumps({
            "season": 2026, "week": 8, "label": "2026 Week 8", "generated": "2026-10-28T13:41:00Z", "skill": []}))
        with patch.object(S, "DATA", self.data), patch.object(S, "_state", return_value=(2026, 12)), \
                patch.object(S, "load_env", return_value={}), \
                patch.dict(os.environ, {"FF_SEASON_LOG_DIR": tmp.name}):
            text = S.week_status(week=13, season=2026)
            self.assertIn("last successful weekly build:", text)
            self.assertIn("may be failing", text)
            self.assertIn("lineup lint this week: none recorded for week 13", text)
            season_log.record_lint(guards.lint(synth()))
            self.assertIn("lineup lint this week: ", S.week_status(week=13, season=2026))
            self.assertIn("PASS", S.week_status(week=13, season=2026))


class SeasonLog(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "log.sqlite3"

    def test_lint_run_roundtrip_and_report(self):
        res = guards.lint(lint_ctx(6))
        season_log.record_lint(res, source="replay", path=self.db)
        last = season_log.last_lint(SEASON, 6, path=self.db)
        self.assertEqual((last["verdict"], last["exit_code"]), ("FAIL", 2))
        self.assertIn("BYE Reed Cedar", season_log.report(SEASON, path=self.db))

    def test_tool_move_and_espn_feed_row_are_one_move(self):
        season_log.record_txn(2026, 5, {"id": 1, "name": "A", "pos": "WR"}, {"id": 2, "name": "B", "pos": "WR"},
                              via_tool=True, token="t", path=self.db)
        season_log.record_txn(2026, 5, {"id": 1, "name": "A", "pos": "WR"}, {"id": 2, "name": "B", "pos": "WR"},
                              via_tool=False, espn_tx_id="espn-1", path=self.db)
        season_log.record_txn(2026, 5, {"id": 3, "name": "C", "pos": "DST"}, None, via_tool=False,
                              espn_tx_id="espn-2", path=self.db)
        c = season_log.churn_counts(2026, 5, path=self.db)
        self.assertEqual((c["adds_week"], c["adds_season"]), (1, 1))      # D/ST not counted
        self.assertEqual(c["added_week"][1], 5)

    def test_missing_log_is_zero_and_flagged_without_creating_a_file(self):
        c = season_log.churn_counts(2026, 5, path=self.db)
        self.assertTrue(c["log_missing"])
        self.assertFalse(self.db.exists())

    def test_backfill_from_saved_rosters(self):
        rosters = {"1": {"1": [{"id": 1, "name": "A", "pos": "WR", "nfl": "AAA", "slot": "WR", "pts": 5.0},
                               {"id": 2, "name": "K1", "pos": "K", "nfl": "BBB", "slot": "K", "pts": 7.0}]},
                   "2": {"1": [{"id": 1, "name": "A", "pos": "WR", "nfl": "AAA", "slot": "WR", "pts": 9.0},
                               {"id": 3, "name": "K2", "pos": "K", "nfl": "CCC", "slot": "K", "pts": 4.0}]}}
        out = season_log.backfill(2026, rosters, {}, path=self.db)
        self.assertEqual(out["final_rows"], 4)
        self.assertEqual(out["txns"], 1)
        rep = season_log.report(2026, path=self.db)
        self.assertIn("2 different kickers", rep)

    def test_overdue_banner_window(self):
        first = datetime(2026, 11, 29, 18, 0, tzinfo=UTC)
        kicks = [first, first + timedelta(hours=7)]
        self.assertIsNone(season_log.overdue_banner(2026, 13, first - timedelta(hours=5), self.db, kicks))
        b = season_log.overdue_banner(2026, 13, first - timedelta(hours=1), self.db, kicks)
        self.assertIn("ENGINE HAS NOT LINTED WEEK 13", b)
        res = guards.lint(synth(now=first - timedelta(hours=3)))
        season_log.record_lint(res, path=self.db)
        self.assertIsNone(season_log.overdue_banner(2026, 13, first - timedelta(hours=1), self.db, kicks))


if __name__ == "__main__":
    unittest.main()
