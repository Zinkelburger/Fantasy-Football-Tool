"""engine/player_briefs.py and engine/brief_feeds.py.

    .venv-league-sim/bin/python -m unittest discover -s engine -p 'test_player_briefs.py'

`Feeds` builds a small invented league, so a clean clone tests the season, the
as-of day and every refusal. The rebuild of the committed 2026 file needs the
local feed cache (data/briefs/cache/, gitignored) and skips without it."""
import contextlib
import datetime
import io
import json
import pathlib
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import brief_feeds as C  # noqa: E402
import player_briefs as B  # noqa: E402

ASOF, DRAFT = "2026-09-05", "2026-09-06"
COMMITTED = json.loads((C.REPO / "data/briefs/briefs_2026.json").read_text(encoding="utf-8"))
BOARD = C.REPO / "webapp/fixtures/board_2026_std.json"
CACHE = C.CACHE / "2026"


def dates(obj):
    return re.findall(r"\b20\d\d-\d\d-\d\d", json.dumps(obj))


def quiet(fn, *a, **kw):
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        return fn(*a, **kw), err.getvalue()


class CommittedBriefs(unittest.TestCase):
    def test_nothing_is_dated_after_the_draft(self):
        body = {k: v for k, v in COMMITTED.items() if k != "sources"}
        self.assertGreater(len(dates(body)), 200)
        self.assertLess(max(dates(body)), DRAFT)
        self.assertLess(COMMITTED["sources"]["board"]["asof"], "2026-09-06T13:30", "ADP fetched the night before a 13:30 UTC draft")

    def test_every_fact_has_a_source_and_a_date_and_every_status_a_link(self):
        for n, b in COMMITTED["byName"].items():
            for f in b["facts"]:
                self.assertTrue(f.get("src") and f.get("date"), (n, f))
            st = [f for f in b["facts"] if f["k"] == "status"]
            self.assertEqual(bool(st), bool(b.get("out")), n)
            for f in st:
                self.assertTrue(f["url"].startswith("https://"), n)

    def test_no_reddit_and_no_unreviewed_paraphrase(self):
        self.assertNotIn("reddit.com", json.dumps(COMMITTED["byName"]))
        for n, b in COMMITTED["byName"].items():
            for f in b["facts"]:
                self.assertNotEqual(f["k"], "gem", n)
                if f["k"] in ("report", "job", "hurt") and not f["t"].startswith("His club's log"):
                    self.assertTrue(f["url"].startswith("https://bsky.app/") and "2026-06-01" <= f["date"] <= COMMITTED["asof"], (n, f))

    def test_length_and_no_verdict_or_projection_words(self):
        for n, b in COMMITTED["byName"].items():
            self.assertLessEqual(B.words(b["line"]), B.MAX_WORDS, n)
            self.assertNotRegex(b["line"], r"(?i)\b(project\w*|sleeper|bust|avoid|must|should|steal|value|upside|espn)\b", n)

    def test_why_says_how_he_got_the_job(self):
        g = COMMITTED["byName"]
        for n, *parts in (("Jahmyr Gibbs", "DET's RB1", "David Montgomery (36% of carries, now HOU)", "RB4 in standard", "New play-caller Drew Petzing", "for ARI, 2023-25"),
                          ("Chuba Hubbard", "Rico Dowdle (51% of carries, now PIT)"), ("A.J. Brown", "NE's WR1", "traded Jun 1, was with PHI")):
            for x in parts:
                self.assertIn(x, g[n]["why"])
        for n, b in g.items():
            self.assertLessEqual(B.words(b.get("why", "")), B.WHY_WORDS, n)
            self.assertNotRegex(b.get("why", ""), r"(?i)\b(project\w*|sleeper|bust|avoid|must|should|steal|value|upside|likes?|None)\b", n)
            if b.get("out"):
                self.assertRegex(b["why"], r"^(On|Released|Waived|Suspended)", n)

    def test_a_new_coordinator_is_not_news_when_the_coach_still_calls_the_plays(self):
        """Chicago, 2026: Press Taylor's title is new; Ben Johnson calls the plays."""
        b = COMMITTED["byName"]["D'Andre Swift"]
        self.assertNotIn("Taylor", b["line"] + b["why"])
        self.assertIn("Press Taylor replaced Declan Doyle as offensive coordinator; Ben Johnson still calls the plays.", [f["t"] for f in b["facts"]])

    def test_changes_and_rooms_read_as_sentences(self):
        gone = [{"name": "Rico Dowdle", "pos": "RB", "share": 0.51, "now": "PIT"}]
        self.assertEqual(B.departed(gone, "51%", "carries", "CAR", 2025), "Rico Dowdle left for PIT; he had 51% of CAR carries in 2025.")
        self.assertEqual(B.departed([{**gone[0], "now": None}], "51%", "carries", "CAR", 2025),
                         "Rico Dowdle is no longer with CAR; he had 51% of CAR carries in 2025.")
        self.assertEqual(B.departed(gone + [{"name": "Al Bee", "pos": "RB", "share": 0.09, "now": None}], "60%", "carries", "CAR", 2025),
                         "2 players who left had 60% of CAR carries in 2025: Rico Dowdle 51%, now with PIT; Al Bee 9%.")
        mate = lambda n, s, pr: {"name": n, "slot": s, "price": pr}
        room = [mate("Al Bee", 1, 36.2), mate("Cy Dee", 3, None), mate("Ed Eff", 4, 200)]
        self.assertEqual(B.room_fact({"pos": "RB", "slot": 2, "room": room}), "Listed RB2, behind Bee (pick 36) and ahead of Dee (no price) and Eff (pick 200).")
        self.assertEqual(B.room_fact({"pos": "RB", "slot": 1, "room": []}), "Listed RB1.")
        self.assertIn("Rico Dowdle left for PIT; he had 51% of CAR carries in 2025.", [f["t"] for f in COMMITTED["byName"]["Jonathon Brooks"]["facts"]])
        for n, b in COMMITTED["byName"].items():
            for f in b["facts"]:
                if f["k"] in ("changed", "room"):
                    self.assertRegex(f["t"], r"^[A-Z0-9].*\.$", n)
                    self.assertNotRegex(f["t"], r"Gone since|None|: (RB|WR|TE|QB)\d", n)

    def test_known_players(self):
        g = COMMITTED["byName"]
        status = {n: next(f["t"] for f in b["facts"] if f["k"] == "status") for n, b in g.items() if b.get("out")}
        for name, text in {"James Conner": "on injured reserve", "Isiah Pacheco": "on injured reserve", "Trey Benson": "on injured reserve",
                           "Jerome Ford": "released with an injury settlement",
                           "Zach Charbonnet": "on the PUP list", "Devin Neal": "released with an injury settlement",
                           "Josh Jacobs": "on the commissioner's exempt list", "Christian Kirk": "on injured reserve"}.items():
            self.assertEqual(status.get(name), text, name)
        for name in ("George Kittle", "Rashod Bateman", "Alec Pierce", "DeVonta Smith"):      # camp PUP, no list, activated, namesake
            self.assertNotIn(name, status)
        self.assertTrue(g["Tyreek Hill"]["line"].startswith("No team and on no depth chart (Sep 5)."))
        for n, b in g.items():
            if b.get("out"):
                self.assertEqual(b["facts"][0]["k"], "status", f"{n}: whether he can play comes first")
        self.assertIn("two-receiver sets over Reed", g["Matthew Golden"]["question"])
        self.assertNotIn("New QB", g["Christian McCaffrey"]["line"])
        self.assertIn("New coach Kubiak", g["Brock Bowers"]["line"])
        self.assertIn("status", g["CeeDee Lamb"]["missing"], "the Cowboys' page failed, and that is said")
        self.assertIn("status", g["George Kittle"]["missing"], "the 49ers' page skips the cutdown")

    @unittest.skipUnless((CACHE / "club_transactions.json").exists(), "needs the local feed cache (data/briefs/cache/2026)")
    def test_feeds_cut_at_the_draft_give_the_same_bytes(self):
        import polars as pl
        opened = []
        real_pq, real_txt = C.read_parquet, C.read_text
        board = C.file_board(BOARD)
        with mock.patch.object(C, "read_parquet", lambda p, c=None: (opened.append(str(p)), real_pq(p, c))[1]), \
                mock.patch.object(C, "read_text", lambda p: (opened.append(str(p)), real_txt(p))[1]):
            facts, _ = quiet(C.collect, 2026, ASOF, board)
        built, want = B.build(facts), json.loads(json.dumps(COMMITTED))
        for x in (built, want):
            x["sources"]["news"].pop("items")           # the news cache keeps growing after the draft
        self.assertEqual(built, want, "rerun engine/player_briefs.py (data/briefs/README.md has the 2026 command)")
        self.assertEqual([p for p in opened if re.search(r"(pbp|stats|snaps|injuries|schedules)_2026|/data/weekly/", p)], [])
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            for p in CACHE.iterdir():
                (d / p.name).symlink_to(p)
            for name in ("depth_2026.parquet", "club_transactions.json"):
                (d / name).unlink()
            depth = pl.read_parquet(CACHE / "depth_2026.parquet")
            self.assertGreater(depth["dt"].max(), "2026-11", "the full feed does hold later snapshots")
            depth.filter(pl.col("dt") < DRAFT).write_parquet(d / "depth_2026.parquet")
            club = json.loads((CACHE / "club_transactions.json").read_text())
            n = sum(len(v) for v in club["rows"].values() if isinstance(v, list))
            club["rows"] = {t: [r for r in v if r["date"] < "09/06"] if isinstance(v, list) else v for t, v in club["rows"].items()}
            self.assertLess(sum(len(v) for v in club["rows"].values() if isinstance(v, list)), n)
            (d / "club_transactions.json").write_text(json.dumps(club))
            cut, _ = quiet(C.collect, 2026, ASOF, board, d)
        self.assertEqual(json.dumps(cut, sort_keys=True), json.dumps(facts, sort_keys=True))


class ClubLogs(unittest.TestCase):
    """Names and list wording as the clubs write them."""
    NAMES = {"Jordyn Tyson": "WR", "DeVonta Smith": "WR", "James Conner": "RB", "Trey Benson": "RB", "George Kittle": "TE",
             "Alec Pierce": "WR", "A.J. Brown": "WR", "Tyrone Tracy": "RB", "Devin Neal": "RB"}

    def kinds(self, text, name, team="NO", date="08/30"):
        raw = {team: [{"date": date, "text": text, "source": "https://club.example/transactions/"}]}
        return [e["kind"] for e in C.club_moves(raw, self.NAMES, "2026-12-31", 2026).get(name, [])]

    def test_the_list_named_after_him_is_his(self):
        t = "Placed CB Al Bee, RB Cy Dee (designated to return) and WR Jordyn Tyson (designated to return) on Injured Reserve, WR Ed Eff on Reserve/PUP and WR Gus Aitch on Reserve/Suspended by Commissioner."
        self.assertEqual(self.kinds(t, "Jordyn Tyson"), ["ir"])

    def test_another_position_is_another_man(self):
        self.assertEqual(self.kinds("Signed OL Al Bee, CB DeVonta Smith and WR Cy Dee to the practice squad.", "DeVonta Smith", "CAR"), [])
        self.assertEqual(self.kinds("Devin Neal Jr. (S) waived.", "Devin Neal", "JAX"), [])
        self.assertEqual(self.kinds("Signed WR DeVonta Smith.", "DeVonta Smith", "PHI"), ["signed"])

    def test_capitals_parentheses_suffixes_and_initials(self):
        self.assertEqual(self.kinds("Cardinals place RB JAMES CONNER (ankle) and DL AL BEE (knee) on IR/designated to return. Place TE CY DEE on PUP.", "James Conner"), ["ir"])
        self.assertEqual(self.kinds("Waive/injured RB TREY BENSON (knee). Placed WR AL BEE (hamstring) on Injured Reserve.", "Trey Benson"), ["waived-injured"])
        self.assertEqual(self.kinds("Removed (WR) Alec Pierce from the Active/Physically Unable to Perform list", "Alec Pierce"), ["activated"])
        self.assertEqual(self.kinds("RB Tyrone Tracy Jr. - Reserve/Injured", "Tyrone Tracy"), ["ir"])
        self.assertEqual(self.kinds("Acquired WR A.J. Brown in a trade with Philadelphia.", "A.J. Brown"), ["traded"])
        self.assertEqual(self.kinds("Reached injury settlements with RB Devin Neal and EDGE Al Bee .", "Devin Neal"), ["settlement"])

    def test_no_known_verb_means_no_event(self):
        self.assertEqual(self.kinds("Elevated WR Jordyn Tyson for Sunday's game.", "Jordyn Tyson"), [])

    def test_cutdown_day_is_read_from_the_logs(self):
        def log(d):
            return [{"date": "08/20", "text": "Waived WR A.", "source": "u"}, {"date": d, "text": "Waived A, B, C, D, E.", "source": "u"}]
        raw = {t: log("08/31") for t in ("NO", "SF", "GB")}
        self.assertEqual(C.cutdown_day(raw, "2027-09-05", 2027), "2027-08-31")
        raw = {"NO": log("08/31"), "SF": [], "GB": [{"date": "08/21", "text": "Signed WR B.", "source": "u"}]}
        self.assertIsNone(C.cutdown_day(raw, "2027-08-25", 2027), "not come yet")

    def test_a_page_that_skips_the_cutdown_is_named(self):
        cut = [{"date": "08/30", "text": "Waived " + "A, " * 20, "source": "u"}]
        raw = {"NO": cut, "GB": [dict(cut[0], date="08/31")], "SF": [{"date": "08/31", "text": "Signed P Al Bee.", "source": "u"}], "DAL": {"error": "x"}}
        self.assertEqual(C.without_cutdown(raw, "2027-09-05", 2027, "2027-08-30"), ["SF"])
        self.assertEqual(C.without_cutdown(raw, "2027-08-20", 2027, None), [])


def player(**kw):
    return dict({"team": "SF", "pos": "TE", "price": 60, "slot": 1, "last": None, "rookie": None, "room": [],
                 "moves": [], "reviewed": [], "news": None, "summer": None, "listed": True, "list": None, "gems": [], "inBrief": True}, **kw)


class Status(unittest.TestCase):
    F = {"season": 2026, "asof": ASOF, "cutdown": "2026-08-30"}

    def move(self, kind, date, team="SF"):
        return {"kind": kind, "date": date, "team": team, "url": "u"}

    def text(self, facts=None, **kw):
        st = B.status(player(**kw), facts or self.F)
        return st and st["text"]

    def test_camp_pup_ends_at_the_cut_and_the_regular_season_list_does_not(self):
        camp = [self.move("pup", "2026-07-26")]
        self.assertIsNone(self.text(moves=camp))
        self.assertEqual(self.text(dict(self.F, cutdown=None), moves=camp), "on the PUP list", "before the cut he is on it")
        self.assertEqual(self.text(moves=[self.move("pup", "2026-08-30")]), "on the PUP list")

    def test_activation_clears_and_last_season_does_not_count(self):
        self.assertIsNone(self.text(moves=[self.move("ir", "2026-08-21"), self.move("activated", "2026-09-01")]))
        self.assertIsNone(self.text(moves=[self.move("ir", "2026-01-13")]))

    def test_only_a_reviewed_status_or_a_club_log_sets_one(self):
        entry = {"player": "X", "date": "2026-08-30", "status": "exempt", "url": "https://nfl.example/x", "src": "NFL.com"}
        self.assertEqual(self.text(reviewed=[entry]), "on the commissioner's exempt list")
        self.assertIsNone(self.text(reviewed=[entry, dict(entry, status="active", date="2026-09-02")]))
        news = {"date": "2026-09-01", "text": "X placed on injured reserve", "url": "u", "src": "s"}
        self.assertIsNone(self.text(news=news), "a headline never puts a player on a list")
        self.assertIsNone(self.text(reviewed=[{"date": "2026-09-01", "text": "X on the exempt list", "url": "u", "src": "s"}]))


    def test_the_leagues_roster_fills_what_the_club_page_leaves_out(self):
        on = {"date": ASOF, "kind": "ir", "url": "u"}
        self.assertEqual(self.text(list=on), "on injured reserve")
        self.assertEqual(self.text(list=on, moves=[self.move("signed", "2026-07-20")]), "on injured reserve")
        self.assertIsNone(self.text(list=on, moves=[self.move("activated", "2026-09-04")]), "the roster may trail the club by days")
        self.assertEqual(self.text(list=on, moves=[self.move("pup", "2026-08-30")]), "on injured reserve", "the later word wins")

    def club(self, roster=False, **pages):
        return dict(self.F, sources={"club": {"failed": [], "partial": [], **pages}, "roster": {"used": roster}, "usage": {"asof": "2026-01"},
                                     "depth": {"asof": ASOF}}, teams={})

    def test_a_list_from_a_partial_log_is_unverified_until_a_second_source_agrees(self):
        """Jerome Ford, 2026: the Commanders' page showed injured reserve on
        Aug 18 and not that he was released on Aug 23."""
        on = [self.move("ir", "2026-08-18")]
        for pages in ({"partial": ["SF"]}, {"failed": ["SF"]}):
            f = self.club(**pages)
            self.assertIsNone(self.text(f, moves=on))
            b = B.brief(player(moves=on), f)
            self.assertNotIn("out", b)
            self.assertIn("status", b["missing"])
            self.assertTrue(b["line"].startswith("Not confirmed: on injured reserve (Aug 18)."), b["line"])
            self.assertEqual([x["k"] for x in b["facts"]], ["report", "room"])
            self.assertIn("could not be confirmed", b["facts"][0]["t"])
        f = self.club(partial=["SF"])
        entry = {"player": "X", "date": "2026-08-30", "status": "ir", "url": "https://x.example", "src": "NFL.com"}
        self.assertEqual(self.text(f, moves=on, reviewed=[entry]), "on injured reserve")
        self.assertIsNone(self.text(f, moves=on, reviewed=[dict(entry, date="2026-08-10")]), "an older report confirms nothing")
        for kind in ("ir", None):                                   # the same list, or one with a code we cannot name
            self.assertEqual(self.text(self.club(True, partial=["SF"]), moves=on, list={"date": ASOF, "kind": kind, "url": "u"}), "on injured reserve")
        self.assertIsNone(self.text(self.club(True, partial=["SF"]), moves=on), "on no roster: released, for all we know")
        self.assertEqual(self.text(self.club(partial=["GB"]), moves=on), "on injured reserve", "his own club's page is whole")

    def test_the_roster_overrules_an_old_list_but_not_a_new_one(self):
        off = {"date": ASOF, "kind": "off", "url": "u"}
        self.assertIsNone(self.text(self.club(True), moves=[self.move("ir", "2026-08-18")], list=off))
        self.assertEqual(self.text(self.club(True), moves=[self.move("ir", "2026-09-04")], list=off), "on injured reserve", "the roster may trail by days")

    def test_waived_injured_lasts_a_day_and_the_latest_event_wins(self):
        """Trey Benson, 2026: waived injured on Aug 24, on injured reserve on Aug 25."""
        waived = [self.move("waived-injured", "2026-08-24")]
        self.assertIsNone(self.text(self.club(), moves=waived), "unclaimed he is on injured reserve; the log does not say")
        self.assertEqual(self.text(dict(self.club(), asof="2026-08-25"), moves=waived), "waived injured")
        entry = {"player": "X", "date": "2026-08-25", "status": "ir", "url": "https://x.example", "src": "RotoWire"}
        self.assertEqual(self.text(self.club(), moves=waived, reviewed=[entry]), "on injured reserve")
        on = {"date": ASOF, "kind": "ir", "url": "u"}
        self.assertEqual(self.text(self.club(True), moves=waived, list=on), "on injured reserve")

    def test_reviewed_releases(self):
        entry = {"player": "X", "date": "2026-08-23", "status": "settlement", "url": "https://x.example", "src": "CBS Sports"}
        on = [self.move("ir", "2026-08-18")]
        self.assertEqual(self.text(self.club(partial=["SF"]), moves=on, reviewed=[entry]), "released with an injury settlement")
        self.assertEqual(self.text(self.club(), reviewed=[dict(entry, status="released")]), "released")
        self.assertIsNone(self.text(self.club(), moves=[self.move("settlement", "2026-08-20", "NO")]), "an old club's settlement")
        self.assertEqual(B.brief(player(moves=on, reviewed=[entry]), self.club())["question"], "Does anyone sign him?")

    def test_an_unknown_roster_code_is_named_not_guessed(self):
        import polars as pl
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "r.parquet"
            pl.DataFrame([{"full_name": n, "position": "RB", "team": "SF", "status": st, "status_description_abbr": code} for n, st, code in
                          (("Al Bee", "RES", "R48"), ("Cy Dee", "RES", "R99"), ("Ed Eff", "INA", "A01"), ("Not Ours", "RES", "R01"))]).write_parquet(path)
            got, err = quiet(C.roster_lists, path, {"Al Bee": "RB", "Cy Dee": "RB", "Ed Eff": "RB"}, ASOF)
        self.assertEqual({n: e["kind"] for n, e in got.items()}, {"Al Bee": "ir", "Cy Dee": None, "Ed Eff": "off"})
        self.assertIn("Cy Dee (RES R99)", err)


class News(unittest.TestCase):
    NAMES, TEAMS = {"Al Bee": "RB", "Cy Dee": "WR"}, {"Al Bee": "GB", "Cy Dee": "SF"}

    def got(self, *items):
        rows = [dict({"src": "www.packers.com", "team": "GB", "date": "2026-09-01T12:00:00+00:00", "url": "u"}, **i) for i in items]
        return {n: r["text"] for n, r in C.news_reports(rows, self.NAMES, self.TEAMS, ASOF).items()}

    def test_newest_work_or_health_item_naming_him_in_full(self):
        self.assertEqual(self.got({"text": "Al Bee returns to practice"}, {"text": "Al Bee has ankle surgery", "date": "2026-09-03T01:00:00Z"}),
                         {"Al Bee": "Al Bee has ankle surgery"})

    def test_whether_he_can_play_beats_newer_role_news_and_leads_the_brief(self):
        rows = [{"src": "www.packers.com", "team": "GB", "url": "u", "text": t, "date": d} for t, d in
                (("Al Bee holds out of camp", "2026-08-28T12:00:00Z"), ("Al Bee listed first on depth chart", "2026-09-03T12:00:00Z"))]
        news = C.news_reports(rows, self.NAMES, self.TEAMS, ASOF)["Al Bee"]
        self.assertEqual((news["text"], news["health"]), ("Al Bee holds out of camp", True))
        src = {"club": {"failed": [], "partial": []}, "roster": {"used": False}, "usage": {"asof": "2026-01"}, "depth": {"asof": ASOF}}
        b = B.brief(player(team="GB", pos="RB", news=news, rookie=9), dict(Status.F, sources=src, teams={}))
        self.assertTrue(b["line"].startswith("Availability news Aug 28 (packers.com). Rookie, pick 9."), b["line"])
        self.assertEqual([f["k"] for f in b["facts"]][:2], ["report", "role"])
        self.assertNotIn("out", b)

    def test_what_is_refused(self):
        for item in ({"text": "Bee returns to practice"}, {"text": "Photos: Al Bee at practice"}, {"text": "Al Bee hosts a camp"},
                     {"text": "Al Bee fantasy projection after his injury"}, {"text": "CB Al Bee returns to practice"},
                     {"text": "Cy Dee returns to practice"},                                    # another club's player
                     {"text": "Al Bee returns to practice", "date": "2026-09-06T00:00:00Z"},     # after the as-of day
                     {"text": "Al Bee returns to practice", "date": "2026-08-01T00:00:00Z"},     # stale
                     {"text": "Al Bee returns to practice", "date": ""}):
            self.assertEqual(self.got(item), {}, item)

    def heard(self, *posts, names=None, teams=None, team=None):
        rows = [{"src": "Bluesky @a.x", "team": team, "url": "https://bsky.app/profile/a.x/post/1", "text": t, "date": f"2026-{d}T12:00:00Z"} for d, t in posts]
        return C.summer(rows, names or self.NAMES, teams or self.TEAMS, ASOF, 2026)

    def test_what_was_said_of_his_job_since_june_in_its_own_words(self):
        said = "Al Bee can still be a workhorse and will take the lion's share early on, per Jane Doe."
        got = self.heard(("06-07", said + "\nOriginal post"), ("08-24", "Coach: Al Bee will be part of a committee"))["Al Bee"]
        self.assertEqual([(j["date"], j["text"]) for j in got["jobs"]], [("2026-06-07", said), ("2026-08-24", "Coach: Al Bee will be part of a committee")])
        for text in ("Al Bee is great", "Al Bee named the starter for the preseason opener", "Al Bee fantasy projection: workhorse", "Is Al Bee a workhorse?"):
            self.assertEqual(self.heard(("08-01", text)), {}, text)
        self.assertEqual(self.heard(("05-30", said)), {}, "before June")
        self.assertEqual(self.heard(("09-20", said)), {}, "after the as-of day")

    def test_a_line_about_one_back_is_shown_under_the_other(self):
        names, teams = {"Al Bee": "RB", "Ed Eff": "RB", "Cy Dee": "WR", "Gi Hay": "RB"}, {"Al Bee": "GB", "Ed Eff": "GB", "Cy Dee": "GB", "Gi Hay": "SF"}
        got = self.heard(("07-30", "Ed Eff has gotten the majority of carries with the first team. Al Bee got the rest."), names=names, teams=teams)
        self.assertEqual(sorted(got), ["Al Bee", "Ed Eff"])
        self.assertEqual((got["Al Bee"]["jobs"], got["Al Bee"]["mate"]["date"]), ([], "2026-07-30"))
        src = {"club": {"failed": [], "partial": []}, "roster": {"used": False}, "usage": {"asof": "2026-01"}, "depth": {"asof": ASOF}}
        b = B.brief(player(team="GB", pos="RB", summer=got["Al Bee"], rookie=9), dict(Status.F, sources=src, teams={}))
        self.assertTrue([f["t"] for f in b["facts"] if f["k"] == "job"][0].startswith("About a teammate: Ed Eff has gotten"))

    def test_an_injury_open_for_three_weeks(self):
        first, still = ("08-01", "Al Bee (knee) carted off the field"), ("08-30", "Al Bee (knee) not practicing")
        got = self.heard(first, still)["Al Bee"]["hurt"]
        self.assertEqual((got["since"], got["date"], got["body"], got["between"]), ("2026-08-01", "2026-08-30", "knee", False))
        self.assertTrue(self.heard(first, ("08-12", "Al Bee returns to practice"), still)["Al Bee"]["hurt"]["between"])
        self.assertEqual(self.heard(first, still, ("09-02", "Al Bee returns to practice")), {})
        src = {"club": {"failed": [], "partial": []}, "roster": {"used": False}, "usage": {"asof": "2026-01"}, "depth": {"asof": ASOF}}
        b = B.brief(player(team="GB", pos="RB", summer=self.heard(first, still)["Al Bee"], rookie=9), dict(Status.F, sources=src, teams={}))
        self.assertIn("Reported hurt since Aug 1 (knee), with no report of a return. Newest: missed practice, Aug 30.", [f["t"] for f in b["facts"]])

    def test_a_post_with_an_odd_line_separator_does_not_break_the_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "news.jsonl"
            path.write_text(json.dumps({"src": "Bluesky @a.x", "team": None, "date": "2031-08-20T01:00:00Z", "text": "one\u2028two", "url": "u"}, ensure_ascii=False) + "\n", encoding="utf-8")
            sys.path.insert(0, str(HERE / "weekly"))
            import bluesky
            import club_reports
            with mock.patch.object(bluesky, "ACCOUNTS", {}), mock.patch.object(club_reports, "CLUB_HOSTS", {}):
                self.assertEqual(C.fetch_news(2031, path), (0, []))

    def test_a_missed_month_fills_itself_in(self):
        """The accounts are paged back to the newest saved post, or to June 1."""
        sys.path.insert(0, str(HERE / "weekly"))
        import bluesky
        import club_reports
        asked = []

        def since(handle, day):
            asked.append((handle, day))
            return [{"handle": handle, "created_at": "2031-07-02T10:00:00Z", "text": "Al Bee returns", "url": f"https://b/{handle}"}]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(bluesky, "ACCOUNTS", {"a.x": "", "b.x": ""}), \
                mock.patch.object(bluesky, "author_feed_since", side_effect=since), mock.patch.object(club_reports, "CLUB_HOSTS", {}):
            path = pathlib.Path(d) / "news.jsonl"
            path.write_text(json.dumps({"src": "Bluesky @a.x", "team": None, "date": "2031-08-20T01:00:00Z", "text": "t", "url": "u"}) + "\n")
            self.assertEqual(C.fetch_news(2031, path), (2, []))
            self.assertEqual(C.fetch_news(2031, path), (0, []), "nothing twice")
        self.assertEqual(asked, [("a.x", "2031-08-20"), ("b.x", "2031-06-01"), ("a.x", "2031-08-20"), ("b.x", "2031-07-02")])

    def test_paging_stops_at_the_day_and_never_passes_a_gap_off_as_news(self):
        sys.path.insert(0, str(HERE / "weekly"))
        import bluesky
        post = lambda d: {"post": {"author": {"handle": "a.x"}, "uri": "at://x/" + d, "record": {"createdAt": d + "T01:00:00Z", "text": d}}}  # noqa: E731
        pages = {None: {"feed": [post("2031-08-03"), dict(post("2030-01-01"), reason={"by": "x"})], "cursor": "1"},
                 "1": {"feed": [post("2031-06-01"), post("2031-05-31")], "cursor": "2"}}
        with mock.patch.object(bluesky, "_get", side_effect=lambda m, **kw: pages[kw.get("cursor")]):
            self.assertEqual([p["text"] for p in bluesky.author_feed_since("a.x", "2031-06-01")], ["2031-08-03", "2031-06-01"])
            with self.assertRaisesRegex(RuntimeError, "did not reach"):
                bluesky.author_feed_since("a.x", "2031-06-01", max_pages=1)

    def test_club_feed_keeps_only_its_own_dated_articles(self):
        xml = """<rss><channel>
          <item><title><![CDATA[Al Bee  returns]]></title><link>https://www.packers.com/news/al-bee</link><pubDate>Tue, 01 Sep 2026 20:27:26 GMT</pubDate></item>
          <item><title>Undated</title><link>https://www.packers.com/news/x</link></item>
          <item><title>Elsewhere</title><link>https://ads.example/news/x</link><pubDate>Tue, 01 Sep 2026 20:27:26 GMT</pubDate></item>
        </channel></rss>"""
        self.assertEqual([(i["text"], i["date"], i["team"]) for i in C.club_news(xml, "GB", "www.packers.com")],
                         [("Al Bee returns", "2026-09-01T20:27:26+00:00", "GB")])


class Reviewed(unittest.TestCase):
    OK = {"player": "Al Bee", "date": "2026-09-01", "src": "NFL.com", "url": "https://nfl.example/a", "text": "Practised in full."}

    def read(self, entry, season=2026):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "reports_2026.json"
            p.write_text(json.dumps({"season": season, "reports": [entry]}))
            return C.reviewed(p, 2026, {"Al Bee": "RB"}, ASOF)

    def test_good_entry_and_as_of(self):
        self.assertEqual(list(self.read(self.OK)), ["Al Bee"])
        self.assertEqual(self.read(dict(self.OK, date="2026-09-06")), {})

    def test_a_release_can_be_reviewed(self):
        for status in ("settlement", "released"):
            self.assertEqual(self.read(dict(self.OK, status=status))["Al Bee"][0]["status"], status)

    def test_every_error_stops_the_build(self):
        for change, words in (({"player": "Al Be"}, "not a name on the board"), ({"date": "2025-09-01"}, "YYYY-MM-DD in 2026"),
                              ({"url": "https://www.reddit.com/r/x"}, "not Reddit"), ({"url": ""}, "url"), ({"status": "hurt"}, "unknown status"),
                              ({"text": ""}, "needs a text or a status"), ({"text": "a " * 41}, "over 40 words")):
            with self.assertRaisesRegex(SystemExit, words):
                self.read(dict(self.OK, **change))
        with self.assertRaisesRegex(SystemExit, "is for 2025, not 2026"):
            self.read(self.OK, 2025)


TEAMS = sorted(C.NICK.values())


def make_feeds(d, season=2031, **change):
    """Every feed of an invented league: each team has one RB, "Rb <team>"."""
    import polars as pl
    prev = season - 1
    who = {t: (f"id{t}", f"Rb {t.title()}") for t in TEAMS}
    weeks = range(1, change.get("weeks", 18) + 1)
    pl.DataFrame([{"player_id": i, "player_display_name": n, "position": "RB", "season_type": "REG", "week": w, "team": t,
                   "targets": 2, "carries": 10, "attempts": 0, "fantasy_points": 5.0, "fantasy_points_ppr": 7.0} for t, (i, n) in who.items() for w in weeks]).write_parquet(d / f"stats_{prev}.parquet")
    pl.DataFrame([{"game_type": "REG", "week": w, "pfr_player_id": "p" + i, "offense_snaps": 30, "offense_pct": 0.5}
                  for i, _ in who.values() for w in weeks]).write_parquet(d / f"snaps_{prev}.parquet")
    pl.DataFrame([{"season_type": "REG", "week": w, "posteam": t, "yardline_100": 3, "rush_attempt": 1, "qb_kneel": 0, "rusher_player_id": i}
                  for t, (i, _) in who.items() for w in weeks]).write_parquet(d / f"pbp_{prev}.parquet")
    pl.DataFrame([{"gsis_id": i, "pfr_id": "p" + i, "display_name": n, "position": "RB"} for i, n in who.values()]).write_parquet(d / "players.parquet")
    pl.DataFrame([{"dt": f"{season}-{x}T07:00:00Z", "team": t, "player_name": n if x != "09-20" else "Later Man", "gsis_id": i, "pos_abb": "RB", "pos_rank": 1}
                  for x in change.get("depth", ("09-04", "09-20")) for t, (i, n) in who.items()]).write_parquet(d / f"depth_{season}.parquet")
    rows = {t: [{"date": "09/20", "text": f"Placed RB Rb {t.title()} on injured reserve.", "source": "https://club.example"},
                {"date": "09/02", "text": "Signed K Al Bee.", "source": "https://club.example"}] for t in TEAMS}
    rows["SF"].append({"date": "09/01", "text": "Placed RB Rb Sf on injured reserve.", "source": "https://club.example"})
    rows["DAL"] = {"error": "HTTPError"}
    (d / "club_transactions.json").write_text(json.dumps({"season": change.get("club", season), "retrieved": f"{season}-10-01", "rows": rows}))
    (d / "fetched.json").write_text(json.dumps({"season": season, "retrieved": change.get("read", f"{season}-10-01")}))
    pl.DataFrame([{"full_name": f"Rb {t.title()}", "position": "RB", "team": t, "status": "RES" if t == "DAL" else "ACT",
                   "status_description_abbr": "R01" if t == "DAL" else "A01"} for t in TEAMS]).write_parquet(d / f"roster_{season}.parquet")
    nick = {v: k for k, v in C.NICK.items()}
    for key in ("oc", "hc"):
        for when, stamp in (("prev", f"{season}-01-02"), ("cur", change.get("wiki", f"{season}-08-01"))):
            coach = "New Man" if when == "cur" else "Old Man"
            text = "\n".join(f"|-\n| [[X {nick[t]}]] || {{{{sortname|{coach.replace(' ', '|')}}}}} || [[{season} X season|{season}]]" if key == "oc" else
                             f"|-\n|[[List of X head coaches|X {nick[t]}]]\n|[[File:a.jpg|120px]]\n! scope=\"row\"|{{{{Sortname|{coach.replace(' ', '|')}}}}}\n" for t in TEAMS)
            (d / f"{key}_{when}.json").write_text(json.dumps({"query": {"pages": {"1": {"revisions": [
                {"revid": 7, "timestamp": stamp + "T00:00:00Z", "slots": {"main": {"*": text}}}]}}}}))
    pl.DataFrame([{"season": change.get("picks", season), "pick": 9, "pfr_player_name": "Al Rook", "position": "WR"}]).write_parquet(d / "picks.parquet")
    return {"season": change.get("board", season), "asof": change.get("priced", f"{season}-09-05T02:00:00Z"), "what": "test",
            "players": [{"name": n, "pos": "RB", "team": t, "price": 10.0 + k} for k, (t, (_, n)) in enumerate(sorted(who.items()))]}


class Feeds(unittest.TestCase):
    """An invented 2031 season, so no year can be written into the code."""

    def collect(self, asof="2031-09-05", **change):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            board = make_feeds(d, **change)
            with mock.patch.object(C, "PICKS", d / "picks.parquet"):
                return quiet(C.collect, 2031, asof, board, d, d)

    def test_a_new_season_builds_from_its_own_files_up_to_the_day(self):
        facts, err = self.collect()
        out = B.build(facts)
        self.assertEqual((out["season"], out["asof"], out["schema"]), (2031, "2031-09-05", "player-briefs/1"))
        b = out["byName"]["Rb Gb"]
        self.assertEqual(b["line"], "2030: 100% of GB carries, 100% of targets, 18 of 18 carries inside the 5, in 18 games. New coach Man. "
                                    "Listed RB1; nobody behind him has a price.")
        self.assertNotIn("out", b)                                  # the list of Sep 20 is after the day
        self.assertEqual([n for n, x in out["byName"].items() if x.get("out")], ["Rb Sf"])
        self.assertNotIn("Later Man", json.dumps(out))
        self.assertEqual(b["missing"], ["report", "gem"])
        self.assertEqual(out["byName"]["Rb Dal"]["missing"], ["status", "report", "gem"])
        self.assertIn("no transaction page for DAL", err)
        self.assertIn("no saved club or Bluesky news", err)
        self.assertNotRegex(json.dumps(out), r"\b20(?!30|31)\d\d-\d\d", "another season's date")

    def test_last_season_is_scored_in_the_leagues_format(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            board = make_feeds(d)
            for fmt, points in ((None, "standard scoring in 2030: 90 points in 18 games, 5.0"), ("0.5PPR", "half PPR scoring in 2030: 108 points in 18 games, 6.0"),
                                ("PPR", "PPR scoring in 2030: 126 points in 18 games, 7.0")):
                with mock.patch.object(C, "PICKS", d / "picks.parquet"):
                    facts, _ = quiet(C.collect, 2031, "2031-09-05", dict(board, **({"fmt": fmt} if fmt else {})), d, d)
                self.assertIn(f"RB1 in {points} a game.", [f["t"] for f in B.build(facts)["byName"]["Rb Gb"]["facts"]])

    def callers(self, d, stamp="2031-08-01", season=2031, move=True):
        """GB's caller of 2029 and 2030 calls SF's plays in 2031; the rest stay."""
        import polars as pl
        rows = [(y, w, t, "Guru" if t == "GB" and y < season or t == "SF" and y == season and move else f"Caller {t}")
                for y in (season - 2, season - 1, season) for w in range(1, 19) for t in TEAMS]
        rows += [(season - 1, 19, "SF", "Playoff Man"), (season, 5, "SF", "Later Man")]
        (d / "callers.csv").write_text("season,week,team,off_play_caller\n" + "\n".join(",".join(map(str, r)) for r in rows))
        (d / "callers.json").write_text(json.dumps({"timestamp": stamp + "T00:00:00Z", "revision": "abc", "url": "https://list.example"}))
        pl.DataFrame([{"season": y, "week": w, "team": t, "targets": 30, "rbTargets": 9 if t == "GB" else 6, "rbCarries": 20}
                      for y in (season - 2, season - 1) for w in range(1, 19) for t in TEAMS]).write_parquet(d / f"backs_{season - 1}.parquet")

    def test_a_new_play_caller_comes_with_his_record_and_an_old_one_is_not_news(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            board = make_feeds(d)
            self.callers(d)
            with mock.patch.object(C, "PICKS", d / "picks.parquet"):
                facts, err = quiet(C.collect, 2031, "2031-09-05", board, d, d)
            by = B.build(facts)["byName"]
            self.assertNotIn("play-caller list", err)
            self.assertIn("running backs got 30% of targets (league 20%) and 20 carries a game (league 20)", by["Rb Sf"]["why"])
            f = next(f for f in by["Rb Sf"]["facts"] if "calls the plays now" in f["t"])
            self.assertTrue(f["t"].startswith("Guru calls the plays now; in 2030 it was Caller SF. In his 36 games before (GB, 2029-30)"), f)
            self.assertEqual((f["date"], f["url"]), ("2031-08-01", "https://list.example"))
            self.assertNotRegex(json.dumps(by), "Playoff Man|Later Man")
            self.assertIn("no recent record", by["Rb Gb"]["why"], "Caller GB never called a game before")
            self.assertNotIn("play-caller", by["Rb Kc"]["why"])
            self.callers(d, stamp="2031-09-20")
            with mock.patch.object(C, "PICKS", d / "picks.parquet"), self.assertRaisesRegex(SystemExit, "after 2031-09-05"):
                quiet(C.collect, 2031, "2031-09-05", board, d, d)

    def test_the_league_roster_counts_only_on_the_day_it_was_read(self):
        facts, _ = self.collect(read="2031-09-05")
        dal = B.build(facts)["byName"]["Rb Dal"]                    # whose club page failed
        self.assertEqual((dal["out"], dal["facts"][0]["t"], dal["facts"][0]["src"]), (True, "on injured reserve", "NFL roster via nflverse"))
        self.assertNotIn("status", dal["missing"])
        facts, err = self.collect()
        self.assertNotIn("out", B.build(facts)["byName"]["Rb Dal"])
        self.assertIn("league roster was read on 2031-10-01, not on 2031-09-05", err)

    def test_missing_unfinished_or_other_season_inputs_stop_the_build(self):
        for change, words in (({"weeks": 12}, "stops at week 12 of 18"), ({"depth": ("08-01",)}, "no depth chart within 7 days"),
                              ({"picks": 2030}, "has no 2031 draft"), ({"board": 2030}, "board is for 2030, not 2031"),
                              ({"priced": "2031-09-11T00:00:00Z"}, "after the as-of day"), ({"club": 2030}, "club pages were read"),
                              ({"wiki": "2031-09-30"}, "is after 2031-09-05")):
            with self.subTest(words), self.assertRaisesRegex(SystemExit, words):
                self.collect(**change)
        with tempfile.TemporaryDirectory() as d, self.assertRaisesRegex(SystemExit, "is missing; run engine/player_briefs.py"):
            C.collect(2031, "2031-09-05", {"season": 2031, "asof": "2031-09-05", "players": []}, d)

    def test_gems_written_down_after_the_day_are_not_used(self):
        used, in_file = C.gems(ASOF, 2026)
        self.assertGreaterEqual(in_file, 14)
        self.assertEqual(used, {}, "all 2026 gems were logged on 2026-11-30, whatever date they quote")

    def test_undated_rows_are_dropped(self):
        self.assertEqual(C.clip([{"d": None}, {"d": ""}, {"d": "2026-09-05T23:00Z"}, {"d": "2026-09-06"}], ASOF, lambda r: r["d"]),
                         [{"d": "2026-09-05T23:00Z"}])


class CommandLine(unittest.TestCase):
    def test_a_day_after_the_draft_or_of_another_year_writes_nothing(self):
        today = datetime.date.today().isoformat()
        for args in (["--season", "2026", "--asof", "2026-09-07"], ["--season", "2025", "--asof", today], ["--season", "2099", "--asof", "2099-09-01"]):
            with mock.patch.object(C, "fetch") as fetch, mock.patch.object(B, "write") as write, \
                    mock.patch.object(B, "league", return_value={"draft_date": "2026-09-06T13:30:00Z"} if "2026" in args else {}), \
                    self.assertRaisesRegex(SystemExit, "Nothing written"):
                B.main(args)
            fetch.assert_not_called()
            write.assert_not_called()

    def test_last_seasons_league_file_is_not_this_seasons(self):
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "data").mkdir()
            (pathlib.Path(d) / "data/draft_league.json").write_text(json.dumps({"season": 2026, "draft_date": "2026-09-06"}))
            self.assertEqual(B.league(d, 2027), {})
            self.assertEqual(B.league(d, 2026)["draft_date"], "2026-09-06")

    def test_no_season_is_written_in_the_code(self):
        for name in ("brief_feeds.py", "player_briefs.py"):
            text = re.sub(r'""".*?"""', "", (HERE / name).read_text(encoding="utf-8"), flags=re.S)
            code = "\n".join(x.split("#")[0] for x in text.splitlines())
            self.assertEqual(re.findall(r"\b20[2-9]\d\b", code), [], name)

    def test_rewrite_that_invents_is_refused(self):
        b = COMMITTED["byName"]["Matthew Golden"]
        self.assertEqual(B.prose_problems("Golden had 12% of targets; Doubs and Wicks have left. The question is whether he plays over Reed.", b), [])
        self.assertTrue(B.prose_problems("Golden had 12% of targets and should see 25% now.", b))
        self.assertTrue(B.prose_problems("He starts over Reed, says Matt LaFleur.", b))


if __name__ == "__main__":
    unittest.main()
