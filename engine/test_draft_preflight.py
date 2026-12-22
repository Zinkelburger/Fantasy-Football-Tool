"""engine/draft_preflight.py and engine/draft_data.sh against a small fixture
repo and the canned 2026 league (engine/fixtures/espn_draft_settings_2026.json,
and _changed.json for --recheck). No network, no real AI call."""
import contextlib
import copy
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "weekly"), os.path.join(os.path.dirname(HERE), "webapp")]
import build_data as bd                                       # noqa: E402
import draft_board as db                                      # noqa: E402
import draft_preflight as pf                                  # noqa: E402
from espn_league import draft_settings_from_payload           # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "espn_draft_settings_2026.json")
CHANGED = os.path.join(HERE, "fixtures", "espn_draft_settings_2026_changed.json")
HDR = "Rank,Player,Team,Bye,POS,ESPN_Rank,Sleeper_Rank,ADP\n"
# 240 board-priced rows = 12 teams x 16 rounds x 1.25 (P2's floor).
BOARD = HDR + "".join(f"{i},Player {i},BUF,7,WR,{i},{i},{i}.0\n" for i in range(1, 241)) \
    + "80,Tyler Warren,IND,11,TE,40,70,79.8\n"
MKT = os.path.join("engine", "league-sim", "data", "market")
DRAFT = "2026-09-06T13:30:00Z"
MORNING = "2026-09-06T08:00:00Z"          # the stand-in clock: draft morning


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def league(path=FIXTURE):
    with open(path) as f:
        return pf.league_record(draft_settings_from_payload(json.load(f), team_id=1))


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.environ.pop("SOURCE_DATE_EPOCH", None)
        self.write_repo()

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, text):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def write_repo(self, fetched="2026-09-06T03:53:06+00:00", board=BOARD, lg=None):
        for fname in db.FORMATS.values():
            self.put(f"data/ranks/{fname}", board)
        self.put("data/ranks/SOURCES.json", json.dumps({"fetched_at": fetched, "formats": {
            "standard": {"teams": 12, "rounds": 15, "total_drafts": 1606,
                         "start_date": "2026-08-29", "end_date": "2026-09-05"}}}))
        self.put("data/notes/Tyler Warren.md",
                 "**Tyler Warren** (IND, TE, bye 11) — board rank 80 · as of 2026-09-04\n")
        self.put(os.path.join(MKT, "roster_2026.parquet"), "x")
        self.put("data/draft_league.json", json.dumps(lg or league()))
        self.put_briefs()
        self.rebuild()

    def put_briefs(self, asof="2026-09-05", failed=(), partial=(), without=()):
        names = [r.split(",")[1] for r in BOARD.splitlines()[1:]]
        by = {n: {"line": "x", "facts": [], "cmp": {}} for n in names if n not in without}
        self.put("data/briefs/briefs_2026.json", json.dumps({
            "schema": "player-briefs/1", "season": 2026, "asof": asof,
            "sources": {"club": {"failed": list(failed), "partial": list(partial)}}, "byName": by}))

    def rebuild(self):
        with contextlib.redirect_stdout(io.StringIO()):
            text, _ = bd.build_bundle(self.root, quiet=True)
        self.put(bd.OUT_REL, text)

    def run_pf(self, *extra, league_file=True, today=MORNING, draft=DRAFT, ai=False):
        args = ["--root", self.root, "--no-write-league",
                "--json-out", os.path.join(self.root, "pf.json"), *extra]
        if draft:
            args += ["--draft-date", draft]
        if today:
            args += ["--today", today]
        if not ai:
            args.append("--no-ai")
        if league_file:
            lf = os.path.join(self.root, "league_in.json")
            with open(lf, "w") as f:
                json.dump(league(), f)
            args += ["--league-json", lf]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = pf.main(args)
        with open(os.path.join(self.root, "pf.json")) as f:
            rows = {r["id"]: r for r in json.load(f)["rows"]}
        return code, rows, out.getvalue()

    def test_consistent_repo_passes_every_hard_check(self):
        code, rows, text = self.run_pf()
        hard = {k: r["status"] for k, r in rows.items() if r["status"] in ("FAIL", "UNKNOWN")}
        self.assertEqual(hard, {}, text)
        self.assertEqual(code, 0)
        self.assertEqual(rows["F3"]["status"], "WARN")          # 15-round sample, 16-round league
        self.assertIn("rebuilds byte-identically", rows["B1"]["detail"])

    def test_rounds_mismatch_with_bundle_fails(self):
        lg = league()
        lg["rounds"] = 15                         # the app's old default
        self.write_repo(lg=lg)
        code, rows, _ = self.run_pf()
        self.assertEqual(code, 1)
        self.assertEqual(rows["L7"]["status"], "FAIL")
        self.assertIn("rounds", rows["L7"]["detail"])

    def test_wrong_league_size_scoring_or_lineup_fails(self):
        with open(FIXTURE) as f:
            raw = json.load(f)
        bad = copy.deepcopy(raw)
        bad["teams"] = bad["teams"][:10]
        bad["settings"]["rosterSettings"]["lineupSlotCounts"]["7"] = 1     # superflex
        bad["settings"]["draftSettings"]["type"] = "AUCTION"
        lf = os.path.join(self.root, "raw.json")
        with open(lf, "w") as f:
            json.dump(bad, f)
        code, rows, _ = self.run_pf("--league-json", lf, "--team-id", "1", league_file=False)
        self.assertEqual(code, 1)
        for cid in ("L1", "L5", "L6"):
            self.assertEqual(rows[cid]["status"], "FAIL", cid)

    def test_no_espn_is_unknown_and_fails_unless_allowed(self):
        code, rows, _ = self.run_pf("--no-espn", league_file=False)
        self.assertEqual(rows["L1"]["status"], "UNKNOWN")
        self.assertEqual(code, 1)
        code, _, _ = self.run_pf("--no-espn", "--allow-unknown", league_file=False)
        self.assertEqual(code, 0)

    def test_stale_board_fails(self):
        self.write_repo(fetched="2026-09-01T03:00:00+00:00")
        code, rows, _ = self.run_pf()
        self.assertEqual((code, rows["F1"]["status"], rows["F6"]["status"]), (1, "FAIL", "FAIL"))

    def test_no_marks_check(self):
        _, rows, _ = self.run_pf()
        self.assertNotIn("M1", rows)

    # --- A: season is never a hardcoded year; B: seasons, past draft, board age now
    def test_season_defaults_to_the_calendar_year_of_today(self):
        """2027 draft morning against the 2026 league and 2026 bundle."""
        code, rows, _ = self.run_pf(today="2027-08-30T12:00:00Z", draft="2027-09-05T17:00:00Z")
        self.assertEqual((code, rows["S1"]["status"]), (1, "FAIL"))
        d = rows["S1"]["detail"]
        self.assertIn("league 2026", d)
        self.assertIn("bundle 2026", d)
        self.assertIn("current 2027", d)
        code, rows, _ = self.run_pf("--season", "2026", today="2027-08-30T12:00:00Z",
                                    draft="2027-09-05T17:00:00Z")
        self.assertEqual(rows["S1"]["status"], "PASS")

    def test_league_season_disagreeing_with_bundle_fails(self):
        lg = league()
        lg["season"] = 2025
        lf = os.path.join(self.root, "old_league.json")
        with open(lf, "w") as f:
            json.dump(lg, f)
        code, rows, _ = self.run_pf("--league-json", lf, league_file=False)
        self.assertEqual((code, rows["S1"]["status"]), (1, "FAIL"))
        self.assertIn("league 2025", rows["S1"]["detail"])

    def test_bundle_without_season_fails(self):
        path = os.path.join(self.root, bd.OUT_REL)
        data, _ = bd.read_bundle(path)
        rep = pf.Report()
        data.pop("season")
        pf.check_season(rep, league(), "file", data, 2026, "calendar year of --today")
        self.assertEqual(rep.rows[0]["status"], "FAIL")
        self.assertIn("bundle None", rep.rows[0]["detail"])

    def test_past_draft_date_fails_and_board_age_is_checked_against_now(self):
        code, rows, text = self.run_pf(today="2026-11-30T12:00:00Z", draft=None)
        self.assertEqual(code, 1)
        self.assertEqual(rows["D1"]["status"], "FAIL")
        self.assertIn("in the past", rows["D1"]["detail"])
        self.assertEqual(rows["F6"]["status"], "FAIL")
        self.assertIn("limit 48 h", rows["F6"]["detail"])
        self.assertEqual(rows["S1"]["status"], "PASS")          # all three are 2026
        # E: offseason staleness is a WARN that names itself, not a coverage FAIL.
        self.assertEqual(rows["P1"]["status"], "WARN")
        self.assertIn("stale because offseason", rows["P1"]["detail"])
        self.assertIn("F1/F6", rows["P1"]["detail"])

    def test_no_espn_uses_the_morning_file_for_season_and_draft_date(self):
        code, rows, _ = self.run_pf("--no-espn", "--allow-unknown", league_file=False,
                                    today="2026-11-30T12:00:00Z", draft=None)
        self.assertEqual(code, 1)
        self.assertEqual(rows["D1"]["status"], "FAIL")
        self.assertIn("data/draft_league.json on disk", rows["S1"]["detail"])

    # --- E: P1 missing vs offseason, P2 any-price coverage and the source mix
    def test_fresh_board_missing_prices_fail_p1_and_mix_is_reported(self):
        board = HDR + "".join(f"{i},Player {i},BUF,7,WR,{i},{i},{i}.0\n" for i in range(1, 150)) \
            + "".join(f",Player {i},BUF,7,WR,,{i},\n" for i in range(150, 241))
        self.write_repo(board=board)
        code, rows, _ = self.run_pf()
        self.assertEqual((code, rows["P1"]["status"]), (1, "FAIL"))
        self.assertNotIn("offseason", rows["P1"]["detail"])
        self.assertEqual(rows["P2"]["status"], "PASS")
        self.assertIn("board 149, sleeper 43, espn 0, other format 0, none 0", rows["P2"]["detail"])

    def test_too_few_priced_rows_fail_p2(self):
        board = HDR + "".join(f"{i},Player {i},BUF,7,WR,{i},{i},{i}.0\n" for i in range(1, 200)) \
            + "".join(f",Nobody {i},BUF,7,WR,,,\n" for i in range(60))
        self.write_repo(board=board)
        code, rows, _ = self.run_pf()
        self.assertEqual((code, rows["P2"]["status"]), (1, "FAIL"))
        self.assertIn("need >= 12 x 16 x 1.25 = 240", rows["P2"]["detail"])
        self.assertIn("60 board rows have no price", rows["P2"]["detail"])

    # --- B2/B3: player briefs
    def test_missing_briefs_fail_and_last_seasons_do_not_count(self):
        os.rename(os.path.join(self.root, "data/briefs/briefs_2026.json"),
                  os.path.join(self.root, "data/briefs/briefs_2025.json"))
        self.rebuild()
        code, rows, _ = self.run_pf()
        self.assertEqual((code, rows["B2"]["status"]), (1, "FAIL"))
        self.assertIn("no player briefs for 2026", rows["B2"]["detail"])
        self.assertNotIn("B3", rows)

    def test_briefs_older_than_48_hours_at_the_draft_fail(self):
        for asof, want in (("2026-09-06", "PASS"), ("2026-09-05", "PASS"), ("2026-09-04", "FAIL"), ("2026-09-07", "FAIL")):
            self.put_briefs(asof)
            self.rebuild()
            code, rows, _ = self.run_pf()
            self.assertEqual((code, rows["B2"]["status"]), (int(want == "FAIL"), want), rows["B2"]["detail"])
            self.assertIn(asof, rows["B2"]["detail"])

    def test_failed_club_pages_and_players_without_a_brief_warn(self):
        _, rows, _ = self.run_pf()
        self.assertEqual(rows["B3"]["status"], "PASS")
        self.put_briefs(failed=["DAL"], partial=["SF"], without=["Player 7", "Player 200"])
        self.rebuild()
        code, rows, _ = self.run_pf()
        self.assertEqual((code, rows["B3"]["status"]), (0, "WARN"))
        self.assertIn("transaction page failed for DAL", rows["B3"]["detail"])
        self.assertIn("without the cut to 53 for SF", rows["B3"]["detail"])
        self.assertIn("no brief for 1 of the 150 cheapest players: Player 7", rows["B3"]["detail"])

    # --- C: recheck near draft time
    def run_recheck(self, path):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = pf.main(["--root", self.root, "--recheck", "--league-json", path,
                            "--team-id", "1", "--today", "2026-09-06T13:00:00Z"])
        return code, out.getvalue()

    def test_recheck_passes_when_unchanged_and_fails_on_new_order(self):
        code, text = self.run_recheck(FIXTURE)
        self.assertEqual(code, 0, text)
        self.assertIn("R1", text)
        before = read(os.path.join(self.root, "data/draft_league.json"))
        code, text = self.run_recheck(CHANGED)
        self.assertEqual(code, 1, text)
        self.assertIn("CHANGED since the morning", text)
        self.assertIn("my_slot 11 -> 2", text)
        self.assertIn("pick_order", text)
        self.assertIn("draft_date 2026-09-06T13:30:00Z -> 2026-09-06T14:00:00Z", text)
        # The morning file is never rewritten by a recheck.
        self.assertEqual(read(os.path.join(self.root, "data/draft_league.json")), before)

    def test_recheck_fails_when_the_read_fails(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = pf.main(["--root", self.root, "--recheck", "--no-espn"])
        self.assertEqual(code, 1)
        self.assertIn("could not re-read the league", out.getvalue())

    def test_morning_run_tells_the_owner_to_recheck(self):
        _, _, text = self.run_pf()                    # 5.5 h before the draft
        self.assertIn("--recheck", text)
        _, _, text = self.run_pf(today="2026-09-06T12:45:00Z")
        self.assertNotIn("--recheck", text)

    # --- F: one real Ask AI call through local_server (mocked here)
    def test_ai_check_fails_loudly_with_the_cli_error(self):
        import local_server as ls
        with mock.patch.object(ls, "ask_claude", return_value={
                "ok": False, "text": "", "model": None, "error": "model not found"}) as ask:
            code, rows, _ = self.run_pf(ai=True)
        ask.assert_called_once()
        self.assertEqual((code, rows["A1"]["status"]), (1, "FAIL"))
        self.assertIn("model not found", rows["A1"]["detail"])
        self.assertIn("decision card needs no AI", rows["A1"]["detail"])
        with mock.patch.object(ls, "ask_claude", return_value={
                "ok": True, "text": "OK", "model": ls.CLAUDE_MODEL, "error": ""}):
            code, rows, _ = self.run_pf(ai=True)
        self.assertEqual((code, rows["A1"]["status"]), (0, "PASS"))
        self.assertIn(f"ran {ls.CLAUDE_MODEL}", rows["A1"]["detail"])
        with mock.patch.object(ls, "ask_claude") as ask:
            _, rows, _ = self.run_pf()
        ask.assert_not_called()
        self.assertEqual(rows["A1"]["status"], "SKIP")

    def test_input_changed_after_build_fails(self):
        self.put("data/notes/Tyler Warren.md",
                 "**Tyler Warren** (IND, TE, bye 11) — board rank 80 · as of 2026-09-05\n")
        code, rows, _ = self.run_pf()
        self.assertEqual((code, rows["B1"]["status"]), (1, "FAIL"))
        self.assertIn("data/notes/", rows["B1"]["detail"])

    def test_draftable_player_with_only_a_carried_team_fails(self):
        self.write_repo(board=BOARD + ",Najee Harris,LAC,7,RB,,150,\n")
        code, rows, _ = self.run_pf()
        self.assertEqual((code, rows["T1"]["status"]), (1, "FAIL"))
        self.assertIn("Najee Harris", rows["T1"]["detail"])

    # --- verifier 2026-11-30, item 1: S1 board dates vs the season it claims
    def sources_2027(self, fetched, end):
        return {"season": 2027, "fetched_at": fetched, "formats": {
            "standard": {"teams": 12, "start_date": end[:8] + "01", "end_date": end},
            "ppr": {"teams": 12, "start_date": "2027-08-25", "end_date": "2027-09-01"}}}

    def test_s1_fails_when_the_board_claims_a_season_its_prices_are_not_from(self):
        lg = dict(league(), season=2027)
        src = self.sources_2027("2026-09-06T03:53:06+00:00", "2026-09-05")
        bundle = {"season": 2027, "rankSources": src}
        rep = pf.Report()
        pf.check_season(rep, lg, "file", bundle, 2027, "--season", src)
        self.assertEqual(rep.rows[0]["status"], "FAIL")
        d = rep.rows[0]["detail"]
        self.assertIn("claims season 2027", d)
        self.assertIn("fetched_at 2026-09-06T03:53:06+00:00", d)
        self.assertIn("standard sample end_date 2026-09-05", d)
        self.assertNotIn("ppr sample end_date", d)            # 2027 dates are fine
        # Without `sources`, the bundle's own rankSources are checked.
        rep = pf.Report()
        pf.check_season(rep, lg, "file", bundle, 2027, "--season")
        self.assertEqual(rep.rows[0]["status"], "FAIL")
        rep = pf.Report()
        good = self.sources_2027("2027-09-02T03:00:00+00:00", "2027-09-01")
        pf.check_season(rep, lg, "file", {"season": 2027, "rankSources": good}, 2027, "--season", good)
        self.assertEqual(rep.rows[0]["status"], "PASS", rep.rows[0]["detail"])

    def test_s1_end_to_end_with_a_2027_sources_file_over_2026_prices(self):
        self.write_repo(lg=dict(league(), season=2027))
        src = json.loads(read(os.path.join(self.root, "data/ranks/SOURCES.json")))
        src["season"] = 2027
        self.put("data/ranks/SOURCES.json", json.dumps(src))
        self.rebuild()
        lf = os.path.join(self.root, "lg27.json")
        with open(lf, "w") as f:
            json.dump(dict(league(), season=2027), f)
        code, rows, _ = self.run_pf("--league-json", lf, "--season", "2027", league_file=False)
        self.assertEqual((code, rows["S1"]["status"]), (1, "FAIL"))
        self.assertIn("standard sample end_date 2026-09-05", rows["S1"]["detail"])

    # --- item 1/2: F4 with retired notes
    def test_f4_says_notes_are_retired_and_counts_the_files(self):
        self.put("data/notes/Old Guy.md", "**Old Guy** (KC, WR, bye 5) · as of 2025-09-01\n\nOld.\n")
        self.rebuild()
        _, rows, _ = self.run_pf()
        f4 = rows["F4"]
        self.assertEqual(f4["status"], "PASS")
        self.assertIn("notes are retired: the bundle carries none for display", f4["detail"])
        self.assertIn("2 note files", f4["detail"])
        self.assertIn("1 from a season before 2026", f4["detail"])
        self.assertNotIn("d before the draft", f4["detail"])   # no age as if shown

    def test_f4_fails_a_bundle_that_still_carries_old_notes(self):
        """A mutation making F4 always PASS must be caught."""
        draft = pf.parse_dt(DRAFT)
        old = {"Tyler Warren": "**Tyler Warren** (IND, TE, bye 11) · as of 2026-08-01\n\nBuy.\n",
               "Najee Harris": "**Najee Harris** (NYG, RB, bye 8) · as of 2026-09-04\n\nx\n"}
        rep = pf.Report()
        pf.check_notes(rep, self.root, {"notes": old, "notesRetired": True}, draft, 2026)
        self.assertEqual(rep.rows[0]["status"], "FAIL")
        self.assertIn("1 older than 14 d", rep.rows[0]["detail"])
        self.assertIn("Tyler Warren", rep.rows[0]["detail"])
        rep = pf.Report()                                      # fresh but present: WARN
        pf.check_notes(rep, self.root, {"notes": {"Najee Harris": old["Najee Harris"]}}, draft, 2026)
        self.assertEqual(rep.rows[0]["status"], "WARN")
        self.assertIn("although notes are retired", rep.rows[0]["detail"])
        rep = pf.Report()                                      # undated text: FAIL
        pf.check_notes(rep, self.root, {"notes": {"X": "no header"}}, draft, 2026)
        self.assertEqual(rep.rows[0]["status"], "FAIL")
        rep = pf.Report()                                      # empty, unflagged bundle: WARN
        pf.check_notes(rep, self.root, {"notes": {}}, draft, 2026)
        self.assertEqual(rep.rows[0]["status"], "WARN")
        self.assertIn("no notesRetired flag", rep.rows[0]["detail"])

    # --- item 3: keepers and traded picks
    def l6(self, **kw):
        rep = pf.Report()
        pf.check_draft_type(rep, dict(league(), **kw))
        return rep.rows[0]

    def test_league_record_keeps_keepers_and_pick_owners(self):
        rec = pf.league_record(dict(league(), keepers=2, pick_owners=[1, 2]))
        self.assertEqual((rec["keepers"], rec["pick_owners"]), (2, [1, 2]))
        self.assertEqual(league()["keepers"], 0)                # read from the fixture

    def test_l6_fails_keepers_and_warns_traded_picks_are_unreadable(self):
        r = self.l6(keepers=1)
        self.assertEqual(r["status"], "FAIL")
        self.assertIn("does not handle keepers", r["detail"])
        r = self.l6()
        self.assertEqual(r["status"], "WARN")
        self.assertIn("traded picks cannot be read from the league settings", r["detail"])
        self.assertIn("straight snake", r["detail"])
        self.assertEqual(self.l6(draft_type="AUCTION")["status"], "FAIL")

    def test_l6_validates_pick_owners(self):
        lg = league()
        snake = [pf.snake_owner(lg["pick_order"], i) for i in range(12 * 16)]
        self.assertEqual(snake[:2] + snake[11:13], [7, 3, 6, 6])
        r = self.l6(pick_owners=snake)
        self.assertEqual(r["status"], "PASS", r["detail"])
        self.assertIn("0 differ from the straight snake", r["detail"])
        traded = list(snake)
        traded[0] = 1
        self.assertIn("1 differ", self.l6(pick_owners=traded)["detail"])
        r = self.l6(pick_owners=snake[:-1])
        self.assertEqual(r["status"], "FAIL")
        self.assertIn("191 entries, want teams x rounds = 12 x 16 = 192", r["detail"])
        bad = list(snake)
        bad[5] = 99
        r = self.l6(pick_owners=bad)
        self.assertEqual(r["status"], "FAIL")
        self.assertIn("not in pick_order", r["detail"])
        self.assertIn("99", r["detail"])

    def test_espn_rewrite_keeps_a_hand_added_pick_owners_for_the_same_season(self):
        lg = league()
        snake = [pf.snake_owner(lg["pick_order"], i) for i in range(192)]
        p = os.path.join(self.root, "data/draft_league.json")
        with open(p, "w") as f:
            json.dump(dict(lg, pick_owners=snake), f)
        with open(FIXTURE) as f:
            espn = draft_settings_from_payload(json.load(f), team_id=1)
        fake = mock.Mock()
        fake.return_value.draft_settings.return_value = espn
        import espn_league
        with mock.patch.object(espn_league, "League", fake), \
                contextlib.redirect_stdout(io.StringIO()):
            pf.main(["--root", self.root, "--league-only", "--season", "2026"])
        self.assertEqual(json.loads(read(p))["pick_owners"], snake)
        with open(p, "w") as f:                                # last season's list is dropped
            json.dump(dict(lg, season=2025, pick_owners=snake), f)
        with mock.patch.object(espn_league, "League", fake), \
                contextlib.redirect_stdout(io.StringIO()):
            pf.main(["--root", self.root, "--league-only", "--season", "2026"])
        self.assertIsNone(json.loads(read(p))["pick_owners"])

    # --- item 4: league shapes the card does not support
    def l5(self, starters, flex=None):
        lg = dict(league(), starters=starters,
                  lineup=dict(starters, BE=7), flex=flex if flex is not None else [])
        rep = pf.Report()
        pf.check_league(rep, lg, "file", None, {}, "STD")
        return next(r for r in rep.rows if r["id"] == "L5")

    def test_l5_fails_unsupported_starting_slots_and_names_them(self):
        base = {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "K": 1, "DST": 1}
        rbwr = [{"slot": "RB/WR", "count": 1, "eligible": ["RB", "WR"]}]
        self.assertEqual(self.l5(dict(base, **{"RB/WR": 1}), rbwr)["status"], "PASS")
        cases = {
            "OP (superflex": (dict(base, **{"RB/WR": 1, "OP": 1}),
                              rbwr + [{"slot": "OP", "count": 1, "eligible": ["QB", "RB", "WR", "TE"]}]),
            "FLEX (RB/WR/TE flex) x1": (dict(base, FLEX=1),
                                        [{"slot": "FLEX", "count": 1, "eligible": ["RB", "WR", "TE"]}]),
            "RB/WR flex x2": (dict(base, **{"RB/WR": 2}),
                              [{"slot": "RB/WR", "count": 2, "eligible": ["RB", "WR"]}]),
            "ESPN slot 10 (LB, IDP) x2": (dict(base, **{"RB/WR": 1, "10": 2}), rbwr),
            "WR/TE flex x1": (dict(base, **{"RB/WR": 1, "WR/TE": 1}),
                              rbwr + [{"slot": "WR/TE", "count": 1, "eligible": ["WR", "TE"]}]),
            "QB x2": (dict(base, QB=2, **{"RB/WR": 1}), rbwr),
            "RB/WR flex x0": (dict(base), []),
        }
        for words, (starters, flex) in cases.items():
            with self.subTest(words):
                r = self.l5(starters, flex)
                self.assertEqual(r["status"], "FAIL", r["detail"])
                self.assertIn(words, r["detail"])
                self.assertIn("does not support", r["detail"])

    def test_duplicate_names_fail_and_kdst_must_be_declared(self):
        self.write_repo(board=BOARD + "181,Player 1,KC,7,WR,,,181.0\n")
        code, rows, _ = self.run_pf()
        self.assertEqual(rows["N1"]["status"], "FAIL")
        rep = pf.Report()
        pf.check_kdst(rep, {"formats": {"STD": []}, "positions": {"absent": {}}}, "STD")
        self.assertEqual(rep.rows[0]["status"], "FAIL")


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class DraftDataScriptTests(unittest.TestCase):
    """engine/draft_data.sh with a stub interpreter (DRAFT_PY): every step is
    logged, one can be made to fail. No network, no real steps."""
    STUB = ('#!/bin/sh\necho "$*" >> "$STUB_LOG"\n'
            'case "$*" in *"$STUB_FAIL"*) exit 3;; esac\nexit 0\n')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = self.tmp.name
        os.makedirs(os.path.join(r, "engine", "league-sim"))
        shutil.copy(os.path.join(HERE, "draft_data.sh"), os.path.join(r, "engine"))
        self.stub = os.path.join(r, "stub.sh")
        with open(self.stub, "w") as f:
            f.write(self.STUB)
        os.chmod(self.stub, os.stat(self.stub).st_mode | stat.S_IEXEC)
        self.log = os.path.join(r, "log.txt")

    def tearDown(self):
        self.tmp.cleanup()

    def run_sh(self, *args, fail="__never__"):
        env = dict(os.environ, DRAFT_PY=self.stub, STUB_LOG=self.log, STUB_FAIL=fail)
        p = subprocess.run(["bash", os.path.join(self.tmp.name, "engine", "draft_data.sh"), *args],
                           env=env, capture_output=True, text=True, timeout=30)
        calls = read(self.log).splitlines() if os.path.exists(self.log) else []
        return p.returncode, calls

    def test_args_reach_the_league_read_and_the_preflight(self):
        code, calls = self.run_sh("--offline", "--allow-unknown", "--team-asof", "2026-09-10")
        self.assertEqual(code, 0)
        self.assertEqual(calls, [
            "engine/draft_preflight.py --league-only --allow-unknown --team-asof 2026-09-10",
            "analysis/position_room.py",
            "webapp/build_data.py --team-asof 2026-09-10",
            "engine/draft_preflight.py --no-write-league --allow-unknown --team-asof 2026-09-10"])
        self.assertFalse(any("findings_marks" in c for c in calls))

    def test_a_full_run_builds_the_briefs_from_the_new_board_before_the_bundle(self):
        code, calls = self.run_sh()
        self.assertEqual(code, 0)
        self.assertEqual(calls, [
            "engine/update_ranks.py", "engine/draft_preflight.py --league-only", "analysis/position_room.py",
            "engine/player_briefs.py news", "engine/player_briefs.py", "webapp/build_data.py",
            "engine/draft_preflight.py --no-write-league"])
        os.remove(self.log)
        code, calls = self.run_sh(fail="player_briefs.py")
        self.assertEqual((code, calls[-1]), (3, "engine/player_briefs.py news"))   # no bundle on old briefs

    def test_failed_espn_read_stops_the_script(self):
        code, calls = self.run_sh("--offline", fail="--league-only")
        self.assertEqual(code, 3)
        self.assertEqual(len(calls), 1)                    # nothing ran after it

    def test_no_espn_skips_the_read_and_any_failing_step_exits_non_zero(self):
        code, calls = self.run_sh("--offline", "--no-espn")
        self.assertEqual(code, 0)
        self.assertFalse(any("--league-only" in c for c in calls))
        code, _ = self.run_sh("--offline", "--no-espn", fail="position_room")
        self.assertNotEqual(code, 0)
        code, _ = self.run_sh("--offline", "--no-espn", fail="--no-write-league")
        self.assertEqual(code, 3)                          # the preflight's status


if __name__ == "__main__":
    unittest.main()
