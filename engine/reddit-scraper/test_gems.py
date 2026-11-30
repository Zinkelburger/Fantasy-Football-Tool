"""Offline, deterministic tests for the gems log, prefilter and grader.

    cd engine/reddit-scraper && ../../.venv-league-sim/bin/python -m unittest test_gems

GEMS_CORPUS_TEST=1 also re-runs measure_prefilter.py on the local corpus
(~2 min; the corpus is gitignored, so it is skipped elsewhere).
"""
import datetime
import inspect
import json
import multiprocessing
import os
import pathlib
import shutil
import tempfile
import unittest
from unittest.mock import patch

import gems as G
import grade_gems as GR
import measure_prefilter as M

HERE = pathlib.Path(__file__).resolve().parent
SEED = G.gems_path(2026)
SEED_IDS = {
    "g2026-p6zxd49-emanuel-wilson", "g2026-p7hedr2-matthew-golden", "g2026-1vlzwks-tre-tucker",
    "g2026-p62skih-christian-watson", "g2026-p7fopff-chuba-hubbard", "g2026-p69rd69-stefon-diggs",
    "g2026-p7f8ae6-isaiah-likely", "g2026-1vz4aky-eli-stowers", "g2026-p61slo8-jaylen-warren",
    "g2026-p7lvifh-tony-pollard", "g2026-p7rrm58-denzel-boston", "g2026-p7l3vg5-jalen-coker",
    "g2026-p61057e-alec-pierce", "g2026-p71g3vg-kenneth-walker"}


def entry(**over):
    base = dict(season=2026, player="Chase Brown", team="CIN", position="RB",
                source_date="2026-08-30", permalink="https://www.reddit.com/r/bengals/comments/abc123/_/def456/",
                source_type="commenter", claim="Chase Brown gets at least 60% of the Bengals running-back touches in weeks 1-4.",
                mechanism="The beat writer has him atop the running-back depth chart.",
                quote="The beat writer says Chase Brown carries most of the load", against="market",
                market_at_log={"adp_rank": 30, "source": "test ADP"},
                check="position_touch_share>=0.60 wk1-4", logged_at="2026-08-31T00:00:00+00:00")
    base.update(over)
    return G.new_entry(**base)


class TempDirs(unittest.TestCase):
    """Gems files, quote sidecar and locks in a temp dir."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        for name, value in (("QUOTES_DIR", self.tmp / "corpus"), ("LOCK_DIR", self.tmp / "locks"),
                            ("GEMS_DIR", self.tmp / "gems")):
            p = patch.object(G, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.path = self.tmp / "gems" / "gems_2026.jsonl"


class Validator(unittest.TestCase):
    def test_a_complete_entry_is_valid_and_ordered(self):
        e = entry()
        self.assertEqual(G.validate(e), [])
        self.assertEqual(list(e), list(G.FIELDS))
        self.assertEqual(e["comment_id"], "def456")
        self.assertEqual(e["check"], {"metric": "position_touch_share", "op": ">=",
                                      "threshold": 0.6, "weeks": [1, 4]})

    def test_the_seeded_2026_file_is_valid_and_holds_the_seed(self):
        rows = G.load(SEED)
        self.assertGreaterEqual(len(rows), 14)                 # real gems may follow the seed
        self.assertLessEqual(SEED_IDS, {g["id"] for g in rows})
        for g in rows:
            self.assertEqual(G.validate(g, 2026), [], g["id"])
        self.assertEqual(len({g["id"] for g in rows}), len(rows))

    def test_the_committed_log_carries_no_verbatim_quote(self):
        if G.COMMIT_QUOTES:
            self.skipTest("the owner chose to commit quotes")
        self.assertTrue(all(g["quote"] is None for g in G.load(SEED)))

    def test_fields_must_be_exact_and_never_carry_usernames(self):
        e = entry()
        self.assertTrue(any("username" in p for p in G.validate({**e, "author": "x"})))
        self.assertTrue(any("unknown field" in p for p in G.validate({**e, "extra": 1})))
        missing = dict(e)
        missing.pop("mechanism")
        self.assertTrue(any("missing" in p for p in G.validate(missing)))
        for over in ({"quote": "per u/beatguy, he starts"}, {"mechanism": "see /u/someone"},
                     {"quote": "per U/SomeBeatGuy he starts"}, {"quote": "per @SomeBeatGuy on X he starts"},
                     {"primary_url": "https://www.reddit.com/user/SomeBeatGuy/"},
                     {"primary_url": "https://www.reddit.com/u/SomeBeatGuy"},
                     {"market_at_log": {"adp_rank": 30, "source": "t", "note": "via reddit.com/u/xyzabc"}}):
            self.assertTrue(any("username" in p for p in G.validate({**e, **over})), over)
        self.assertEqual(G.validate({**e, "quote": "email me at a@b.com about the starter"}), [])

    def test_claim_is_one_sentence(self):
        for good in ("A.J. Brown plays at least 80% of snaps in weeks 1-4.",
                     "Amon-Ra St. Brown leads Detroit in targets vs. the room.",
                     "He averages 4.5 targets per game in weeks 1-4.",
                     "Marvin Harrison Jr. leads Arizona receivers in routes in weeks 1-4."):
            self.assertTrue(G.one_sentence(good), good)
        for bad in ("Two claims. In one line.", "No period at the end", "One; two.", "Line\nbreak.", "",
                    "He starts.He gets 60% of touches.", "He starts… he gets 60% of the touches.",
                    "He starts... he gets the work.", "He starts;he gets 60% of touches.",
                    "Does Chase Brown get 60% of the touches?", "Wow! He gets 60% of the touches.",
                    "He plays the X. He gets 8 targets.", "He starts. and he gets the touches."):
            self.assertFalse(G.one_sentence(bad), bad)
        self.assertTrue(any("one sentence" in p for p in G.validate({**entry(), "claim": "He starts. He scores."})))

    def test_suffixes_initials_and_source_urls(self):
        self.assertFalse(G.one_sentence("Marvin Harrison Jr. He leads Arizona in targets."))
        self.assertTrue(G.one_sentence("Marvin Harrison Jr. leads Arizona in targets in weeks 1-4."))
        self.assertTrue(G.one_sentence("He leads every receiver who trained in the U.S."))
        self.assertTrue(G.one_sentence("He played in the U.S. last year and starts in weeks 1-4."))
        self.assertTrue(G.one_sentence("He leads the room vs. Dallas in weeks 1-4."))
        e = entry()
        for profile in ("https://x.com/RapSheet", "https://twitter.com/RapSheet/", "https://x.com/RapSheet?s=20",
                        "https://bsky.app/profile/someone.bsky.social", "https://x.com/RapSheet/media",
                        "https://x.com/RapSheet/with_replies", "https://x.com/i/user/12345",
                        "https://bsky.app/profile/someone.bsky.social/followers",
                        "https://staging.bsky.app/profile/someone.bsky.social/post/3kabc",
                        "https://www.reddit.com/user/SomeName/"):
            self.assertTrue(any("not a profile" in p for p in G.validate({**e, "primary_url": profile})), profile)
        for post in ("https://x.com/RapSheet/status/2087319528267272452",
                     "https://bsky.app/profile/someone.bsky.social/post/3kabc",
                     "https://www.espn.com/nfl/story/_/id/49574464/camp-notes"):
            self.assertEqual(G.validate({**e, "primary_url": post}), [], post)

    def test_source_urls_table(self):
        accepted = [
            "https://x.com/someone/status/2087319528267272452",
            "https://x.com/someone/status/2087319528267272452/photo/1",
            "https://x.com/i/status/2087319528267272452",
            "https://x.com/i/web/status/2087319528267272452",
            "https://mobile.twitter.com/someone/status/123",
            "https://twitter.com/someone/status/123/?s=20&t=abc",
            "https://X.COM/someone/status/123/",
            "https://nitter.net/someone/status/123",
            "https://xcancel.com/someone/status/123",
            "https://bsky.app/profile/someone.bsky.social/post/3kabc",
            "https://www.threads.net/@someone/post/C1abc_d",
            "https://www.espn.com/nfl/story/_/id/49574464/camp-notes",
            "https://m.twitter.com/someone/status/123",
            "https://fxtwitter.com/someone/status/123",
            "https://vxtwitter.com/someone/status/123/photo/2",
            "https://fixupx.com/someone/status/123",
            "https://x.com/someone/statuses/123",
            "https://twitter.com/statuses/123",
            "https://x.com/someone/Status/123",
            "https://nitter.privacydev.net/someone/status/123",
            "https://www.threads.net/t/C1abc_d",
            "https://threads.com/@someone/post/C1abc",
            # Not X: an X-looking prefix or path on another registered domain is an
            # ordinary article host, never mistaken for X either way.
            "https://x.com.evil.com/someone",
            "https://evil.com/x.com/someone/status/1",
            "https://notx.com/someone",
        ]
        refused = [
            "https://x.com/someone", "https://x.com/someone/media", "https://x.com/someone/with_replies",
            "https://x.com/i/user/12345", "https://x.com:443/someone", "https://user@x.com/someone",
            "https://user:pw@x.com/someone/status/1", "https://x.com./someone", "https://nitter.net/someone",
            "https://xcancel.com/someone", "https://bsky.app/profile/someone.bsky.social",
            "https://bsky.app/profile/someone.bsky.social/followers",
            "https://staging.bsky.app/profile/someone.bsky.social/post/3kabc",
            "https://www.threads.net/@someone", "https://www.reddit.com/user/SomeName/",
            "https://old.reddit.com/u/SomeName", "ftp://x.com/someone/status/1",
            "https://m.twitter.com/someone", "https://fxtwitter.com/someone", "https://vxtwitter.com/someone",
            "https://fixupx.com/someone/media", "https://t.co/abc123", "https://www.threads.net/t/",
            "https://x.com/someone/statusx/1", "https://x.com/someone/status/notanumber",
        ]
        for url in accepted:
            self.assertIsNone(G.source_url_problem(url), url)
        for url in refused:
            self.assertIsNotNone(G.source_url_problem(url), url)
        e = entry()
        self.assertTrue(any("not a profile" in p for p in G.validate({**e, "primary_url": refused[0]})))
        self.assertEqual(G.validate({**e, "primary_url": accepted[1]}), [])

    def test_quote_is_short_or_null(self):
        self.assertTrue(any("under 200" in p for p in G.validate({**entry(), "quote": "x" * 200})))
        self.assertEqual(G.validate({**entry(), "quote": "x" * 199}), [])
        self.assertEqual(G.validate({**entry(), "quote": None}), [])
        self.assertTrue(G.validate({**entry(), "quote": "  "}))

    def test_check_must_parse_with_a_known_metric_that_can_fail(self):
        self.assertEqual(G.parse_check("snap_share>=0.70 wk1-4"),
                         {"metric": "snap_share", "op": ">=", "threshold": 0.7, "weeks": [1, 4]})
        self.assertEqual(G.parse_check("room_rank_tgt <= 2 weeks 3-8")["threshold"], 2)
        for bad in ("snap_share>=70 wk1-4", "vibes>=1 wk1-4", "room_rank_tgt<=1.5 wk1-4",
                    "games>=2 wk5-3", "snap share is high", "team_rank_nonsense<=1 wk1-2",
                    "tgt>=0 wk1-4", "tgt>=-1 wk1-4", "snap_share<=1 wk1-4"):
            with self.assertRaises(ValueError, msg=bad):
                G.parse_check(bad)
        nan = {"metric": "tgt", "op": ">=", "threshold": float("nan"), "weeks": [1, 4]}
        self.assertTrue(any("finite" in p for p in G.check_problems(nan)))
        self.assertTrue(G.check_problems({"metric": "tgt", "op": ">=", "threshold": 4, "weeks": [1.0, 4]}))
        self.assertTrue(G.known_metric("team_rank_pts_half"))

    def test_dates_permalink_season_and_market_rules(self):
        e = entry()
        self.assertTrue(any("after logged_at" in p for p in G.validate({**e, "source_date": "2027-01-01"})))
        ctx = entry(permalink="https://www.reddit.com/r/bengals/comments/abc123/some_title/def456/?context=3")
        self.assertEqual(ctx["permalink"], "https://www.reddit.com/r/bengals/comments/abc123/some_title/def456/")
        self.assertEqual((ctx["comment_id"], G.validate(ctx)), ("def456", []))
        self.assertTrue(any("query" in p for p in G.validate({**ctx, "permalink": ctx["permalink"] + "?context=3"})))
        self.assertTrue(any("file's season" in p for p in G.validate(e, file_season=2027)))
        self.assertTrue(G.validate({**e, "market_at_log": {"adp_rank": 30}}))
        self.assertTrue(G.validate({**e, "market_at_log": {"adp_rank": True, "source": "x"}}))
        self.assertEqual(G.validate({**e, "market_at_log": {"roster_pct": 12.5, "source": "ESPN"}}), [])
        self.assertTrue(G.validate({**e, "outcome": "graded early"}))
        self.assertTrue(G.validate({**e, "status": "right"}))
        self.assertEqual(G.validate({**e, "status": "right", "graded_at": "2026-10-01", "outcome": "Done."}), [])
        self.assertTrue(any("id must be" in p for p in G.validate({**e, "id": "g2026-other"})))
        self.assertTrue(any("team" in p for p in G.validate({**e, "team": "Bengals"})))
        self.assertEqual(G.make_id(2026, "Tre' Harris", e["permalink"]), G.make_id(2026, "Tre Harris", e["permalink"]))

    def test_adp_market_reads_the_seasons_file_and_names_it(self):
        walker = G.adp_market("Kenneth Walker", 2026)
        self.assertEqual(walker["adp_rank"], 22)
        self.assertRegex(walker["source"], r"FantasyPros_2026_Overall_ADP_Rankings\.csv \(file dated \d{4}-\d{2}-\d{2}\)")
        none = G.adp_market("Example Newcomer", 2026)
        self.assertIsNone(none["adp_rank"])
        self.assertIn("undrafted", none["note"])

    def test_2027_never_uses_2026_prices(self):
        with tempfile.TemporaryDirectory() as d:
            here, ranks = pathlib.Path(d) / "scraper", pathlib.Path(d) / "ranks"
            here.mkdir()
            ranks.mkdir()
            shutil.copy(HERE / "FantasyPros_2026_Overall_ADP_Rankings.csv", here)
            (ranks / "SOURCES.json").write_text(json.dumps({"season": 2026, "fetched_at": "2026-09-11T00:00:00+00:00"}))
            (ranks / G.BOARD_CSV).write_text("Rank,Player,Team,Bye,POS,ESPN_Rank,Sleeper_Rank,ADP\n5,Kenneth Walker,KC,5,RB,5,5,5.0\n")
            with patch.object(G, "HERE", here), patch.object(G, "RANKS", ranks):
                with self.assertRaisesRegex(G.MarketMissing, "no 2027 price file"):
                    G.adp_market("Kenneth Walker", 2027)
                (ranks / "SOURCES.json").write_text(json.dumps({"season": 2027, "fetched_at": "2027-08-20T00:00:00+00:00",
                                                                "board_source": "Fantasy Football Calculator"}))
                got = G.adp_market("Kenneth Walker", 2027)
                self.assertEqual(got["adp_rank"], 5)
                self.assertIn("fetched 2027-08-20", got["source"])
                (here / "FantasyPros_2027_Overall_ADP_Rankings.csv").write_text(
                    "Rank,Player (Bye),POS,Sleeper,RTSports,AVG,Real-Time\n9,Kenneth Walker III   KC (5),RB3,9,9,9.0,9\n")
                got = G.adp_market("Kenneth Walker", 2027)
                self.assertEqual(got["adp_rank"], 9)
                self.assertIn("FantasyPros_2027", got["source"])
        self.assertEqual(G.current_season(datetime.date(2027, 9, 1)), 2027)


def _append_many(path, start, n, quotes_dir, lock_dir):
    with patch.object(G, "QUOTES_DIR", quotes_dir), patch.object(G, "LOCK_DIR", lock_dir):
        for i in range(start, start + n):
            G.append(entry(permalink=f"https://www.reddit.com/r/x/comments/abc123/_/c{i:05d}/"), path)


class Storage(TempDirs):
    def test_concurrent_appends_lose_nothing_and_duplicate_nothing(self):
        ctx = multiprocessing.get_context("fork")
        procs = [ctx.Process(target=_append_many, args=(self.path, k * 10, 10, G.QUOTES_DIR, G.LOCK_DIR))
                 for k in range(6)]
        for p in procs:
            p.start()
        for p in procs:
            p.join(60)
        rows = G.load(self.path)
        self.assertEqual(len(rows), 60)
        self.assertEqual(len({r["id"] for r in rows}), 60)
        self.assertEqual(len(G.quotes(2026)), 60)

    def test_duplicate_ids_are_recoverable_not_fatal(self):
        a = entry()
        b = dict(a, mechanism="A different mechanism.")
        self.path.parent.mkdir(parents=True)
        self.path.write_text("".join(json.dumps(x) + "\n" for x in (a, a, b)))
        G.append(entry(permalink="https://www.reddit.com/r/x/comments/abc123/_/zzz999/"), self.path)
        rows = G.load(self.path)
        self.assertEqual([r["id"] for r in rows].count(a["id"]), 1)
        self.assertEqual(len(rows), 2)
        conflicts = self.path.with_suffix(".conflicts.jsonl")
        self.assertEqual(json.loads(conflicts.read_text())["mechanism"], "A different mechanism.")
        G.write_all(rows + [rows[0]], self.path)                 # an exact repeat collapses
        self.assertEqual(len(G.load(self.path)), 2)

    def test_append_checks_duplicates_season_and_writes_nothing_on_failure(self):
        G.append(entry(), self.path)
        with self.assertRaisesRegex(ValueError, "already logged"):
            G.append(entry(), self.path)
        with self.assertRaisesRegex(ValueError, "one sentence"):
            G.append(entry(player="Joe Mixon", claim="Bad. Claim."), self.path)
        with self.assertRaisesRegex(ValueError, "file's season"):
            G.append(entry(season=2027), self.path)
        self.assertEqual(len(G.load(self.path)), 1)
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            G.write_all([dict(G.load(self.path)[0], status="right")], self.path)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [])

    def test_quotes_live_in_the_local_sidecar(self):
        stored = G.append(entry(), self.path)
        self.assertIsNone(stored["quote"])
        self.assertIsNone(G.load(self.path)[0]["quote"])
        self.assertIn("beat writer", G.quotes(2026)[stored["id"]])
        self.assertIn("beat writer", G.with_quotes(G.load(self.path))[0]["quote"])
        with patch.object(G, "COMMIT_QUOTES", True):
            kept = G.append(entry(permalink="https://www.reddit.com/r/x/comments/abc123/_/qqq111/"), self.path)
        self.assertIsNotNone(kept["quote"])


POOL_ROWS = [
    {"Player": "Jaylen Warren", "Team": "PIT", "POS": "RB27", "Average_ADP": "60", "Depth": "RB1"},
    {"Player": "Tyler Warren", "Team": "IND", "POS": "TE4", "Average_ADP": "58", "Depth": "TE1"},
    {"Player": "Isaiah Likely", "Team": "NYG", "POS": "TE10", "Average_ADP": "107", "Depth": "TE1"},
    {"Player": "Tre Tucker", "Team": "LV", "POS": "WR70", "Average_ADP": "222", "Depth": "WR2"},
    {"Player": "Matthew Golden", "Team": "GB", "POS": "WR57", "Average_ADP": "165", "Depth": "WR3"},
    {"Player": "Jayden Reed", "Team": "GB", "POS": "WR40", "Average_ADP": "95", "Depth": "WR2"},
    {"Player": "Kenneth Walker", "Team": "KC", "POS": "RB13", "Average_ADP": "21", "Depth": "RB1"},
    {"Player": "Denzel Boston", "Team": "CLE", "POS": "WR61", "Average_ADP": "182", "Depth": "WR3"},
    {"Player": "Taylen Green", "Team": "CLE", "POS": "QB40", "Average_ADP": "999", "Depth": "QB3"},
    {"Player": "Breece Hall", "Team": "NYJ", "POS": "RB10", "Average_ADP": "25", "Depth": "RB1"},
    {"Player": "Puka Nacua", "Team": "LAR", "POS": "WR2", "Average_ADP": "6", "Depth": "WR1"},
    {"Player": "Bijan Robinson", "Team": "ATL", "POS": "RB2", "Average_ADP": "2", "Depth": "RB1"},
    {"Player": "Jonathan Taylor", "Team": "IND", "POS": "RB4", "Average_ADP": "5", "Depth": "RB1", "Nickname": "JT"},
]


class Prefilter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.idx = G.NameIndex.from_rows(POOL_ROWS)

    def test_names_come_from_the_resolver(self):
        named = self.idx.named("Warren tops the depth chart, likely the starter")
        self.assertEqual(sorted(named["Warren"]), ["Jaylen Warren", "Tyler Warren"])   # shared: ambiguous
        self.assertNotIn("likely", named)
        self.assertIn(["Tre Tucker"], self.idx.named("I like Tre Tucker late").values())
        for name, who in (("Puka", "Puka Nacua"), ("Bijan", "Bijan Robinson"), ("JT", "Jonathan Taylor")):
            text = f"{name} is going to get 10-12 targets a game in this offense."
            ok, sig = G.keep(text, "fantasyfootball", self.idx)
            self.assertTrue(ok, name)
            self.assertEqual(sig["players"], [who])
        self.assertNotIn("/usr/share/dict", inspect.getsource(G))      # no second word list
        self.assertFalse(hasattr(G, "_load_dict_words"))

    def test_titles_use_the_resolver_title_rule(self):
        self.assertEqual(self.idx.named("Boston college product shines in camp, per the beat", is_title=True), {})
        self.assertEqual(self.idx.named("Hall of famers react to the opener", is_title=True), {})
        self.assertIn(["Denzel Boston"], self.idx.named("Denzel Boston earns a starting job", is_title=True).values())
        reply = "He lines up on the boundary now and should see 72%+ of the snaps."
        self.assertFalse(G.keep(reply, "fantasyfootball", self.idx, title="Boston college camp notes")[0])
        self.assertTrue(G.keep(reply, "fantasyfootball", self.idx, title="Denzel Boston camp notes")[0])

    def test_every_seeded_gem_quote_passes_when_the_sidecar_is_present(self):
        q = G.quotes(2026)
        if not q:
            self.skipTest("quote sidecar is local and gitignored")
        real = G.NameIndex.from_csv()
        for g in G.load(SEED):
            text = f"{g['player']}: {q[g['id']]}"
            ok, sig = G.keep(text, G.subreddit_of(g["permalink"]), real)
            self.assertTrue(ok, (g["player"], sig))

    def test_noise_does_not_pass(self):
        for text in ("Jaylen Warren is a stud, lock him in, smash.",
                     "Should I start Jaylen Warren or Tyler Warren this week?",
                     "lol Golden",
                     "Isaiah Likely is my favourite player and I love watching him play football."):
            self.assertFalse(G.keep(text, "fantasyfootball", self.idx)[0], text)

    def test_general_mechanism_vocabulary_passes(self):
        # Wording that is in none of the 14 gems.
        for text in ("Matthew Golden is lining up in the slot with Reed moving outside in 11 personnel.",
                     "Tre Tucker took first-team reps all week and is the starting X receiver.",
                     "Breece Hall will be the short-yardage back and get the passing-down work.",
                     "Jaylen Warren's snap count should climb now that the timeshare is over.",
                     "Kenneth Walker was placed on IR with an ankle injury today.",
                     "Denzel Boston is ahead of the vets in the pecking order, per the beat writer."):
            self.assertTrue(G.keep(text, "fantasyfootball", self.idx)[0], text)

    def test_weak_terms_need_context(self):
        text = "Tre Tucker gets targets when they go to three wide; he is behind nobody."
        self.assertTrue(G.keep(text, "fantasyfootball", self.idx)[0])            # cheap player
        pricey = "Kenneth Walker gets targets when they throw it; he is behind nobody."
        self.assertFalse(G.keep(pricey, "fantasyfootball", self.idx)[0])
        self.assertTrue(G.keep(pricey, "KansasCityChiefs", self.idx)[0])         # team subreddit

    def test_team_voiced_role_change_for_a_cheap_player(self):
        text = "Tre Tucker is the receiver the Raiders say could break out in a bigger role."
        ok, sig = G.keep(text, "fantasyfootball", self.idx)
        self.assertTrue(ok)
        self.assertTrue(sig["team_voice"] and sig["role_change"] and sig["cheap_player"])

    def test_a_pronoun_reply_takes_its_players_from_the_parent_or_title(self):
        text = "He lines up on the boundary now and should see 72%+ of the snaps."
        self.assertFalse(G.keep(text, "fantasyfootball", self.idx)[0])
        ok, sig = G.keep(text, "fantasyfootball", self.idx, title="Matthew Golden hype check")
        self.assertTrue(ok)
        self.assertEqual((sig["players"], sig["players_inferred"]), (["Matthew Golden"], True))

    def test_keep_matches_passes_of_signals_and_rules_can_be_dropped(self):
        texts = ["Tre Tucker gets targets and routes in the slot.", "Golden behind Reed", "x" * 50,
                 "Tre Tucker might break out, coaches said, in a bigger role.",
                 "Reed and Golden split snaps 50/50 at camp per the beat writer"]
        for t in texts:
            ok, _ = G.keep(t, "fantasyfootball", self.idx)
            self.assertEqual(ok, G.passes(G.signals(t, "fantasyfootball", index=self.idx)), t)
        text = "Matthew Golden is the slot receiver now."
        self.assertTrue(G.keep(text, "", self.idx)[0])
        no_alignment = [r for r in G.RULES if r[0] != "alignment"]
        self.assertFalse(G.keep(text, "", self.idx, rules=no_alignment)[0])

    def test_draft_checks(self):
        cases = {
            "expect him around 72%+ of the snaps": "snap_share >= 0.72 wk1-4",
            "should handle 55-65% of the touches": "position_touch_share >= 0.55 wk1-4",
            "maybe 8-11 touches per week early on": "touches >= 8 wk1-4",
            "worth 6-7 targets weekly from the slot": "tgt >= 6 wk1-4",
            "he was limping off the practice field": "missed_games >= 1 wk1-4",
            "could sit as a gameday inactive": "games <= 2 wk1-4",
            "he looks like a three-down workhorse": "snap_share >= 0.65 wk1-4",
            "the #1 target for the rookie passer": "team_rank_tgt <= 1 wk1-4",
            "listed as a top 2 WR this summer": "room_rank_snap_share <= 2 wk1-4",
        }
        for text, want in cases.items():
            self.assertEqual(G.format_check(G.draft_check(text, "WR", (1, 4))), want, text)
        self.assertIsNone(G.draft_check("he is a stud", "WR", (1, 4)))
        self.assertEqual(G.draft_check("starter", "RB", (5, 7))["weeks"], [5, 7])


USAGE_COLUMNS = ("snap_share", "target_share", "tgt", "rush_att", "receptions", "opportunities",
                 "rushing_yards", "receiving_yards", "tgt_rz", "air_yds")


def usage_row(week, team, name, pos, **vals):
    """A full usage row, as the real file has: every column present, real
    zeros unless a value is given."""
    row = {"week": str(week), "team": team, "name": name, "position": pos, "player_id": name,
           "snaps_off": "40", "snap_status": "available", **{c: "0" for c in USAGE_COLUMNS}}
    row.update({k: str(v) for k, v in vals.items()})
    return row


def sched(weeks_by_team, pending=()):
    """lines_<season>.csv rows: {team: [weeks]}; (team, week) in pending is not final."""
    return [{"week": str(w), "team": t, "played": "false" if (t, w) in pending else "true"}
            for t, ws in weeks_by_team.items() for w in ws]


class Grader(unittest.TestCase):
    def build(self, extra_rows=(), injuries=(), pending=(), schedule=None):
        rows = []
        for wk in (1, 2, 4, 5):                       # GB bye in week 3
            rows += [usage_row(wk, "GB", "Matthew Golden", "WR", snap_share={1: .8, 2: .7, 4: .9, 5: .8}[wk], tgt=6),
                     usage_row(wk, "GB", "Jayden Reed", "WR", snap_share=.6, tgt=4),
                     usage_row(wk, "GB", "Josh Jacobs", "RB", rush_att=15, receptions=3, snap_share=.7),
                     usage_row(wk, "GB", "Emanuel Wilson", "RB", rush_att=5, receptions=1, snap_share=.3)]
        rows.append(usage_row(1, "GB", "Romeo Doubs", "WR", snap_share=.5, tgt=2))   # then healthy, absent
        rows += [usage_row(wk, "PHI", "Saquon Barkley", "RB", snap_share=.8) for wk in (1, 2, 3, 4, 5)]
        rows += [usage_row(wk, "LV", "Brock Bowers", "TE", snap_share=.9) for wk in (1, 2, 3, 4, 5)]
        rows += list(extra_rows)
        inj = [{"week": "1", "team": "PHI", "full_name": "Eli Stowers", "report_status": "Out", "report_primary_injury": "Hamstring"},
               {"week": "2", "team": "GB", "full_name": "Jayden Reed", "report_status": "", "report_primary_injury": ""}] + list(injuries)
        pts = [{"player_id": "Matthew Golden", "week": str(w), "pts_half": "12"} for w in (1, 2, 4, 5)] + \
              [{"player_id": "Jayden Reed", "week": str(w), "pts_half": "8"} for w in (1, 2, 4, 5)]
        schedule = schedule if schedule is not None else sched(
            {"GB": [1, 2, 4, 5], "PHI": [1, 2, 3, 4, 5], "LV": [1, 2, 3, 4, 5]}, pending)
        return GR.Usage(rows, inj, pts, schedule, generated="2026-10-01T00:00:00Z")

    def setUp(self):
        self.usage = self.build()

    def gem(self, player, check, team="GB", position="WR", **over):
        return entry(player=player, team=team, position=position, check=check,
                     claim=f"{player} meets the check.", **over)

    def verdict(self, player, check, usage=None, final=False, keys=None, **gem_kw):
        return GR.grade_one(self.gem(player, check, **gem_kw), usage or self.usage, keys, final=final)

    def test_mean_excludes_byes(self):
        status, outcome = self.verdict("Matthew Golden", "snap_share>=0.80 wk1-4")
        self.assertEqual(status, "right")
        self.assertIn("averaged 0.80 over the 3 game(s) with a figure, of 3 healthy team games", outcome)

    def test_a_missing_row_is_never_a_miss_but_a_real_zero_is(self):
        # Doubs has a week-1 row only: weeks 2 and 4 are gaps, not zeros.
        status, outcome = self.verdict("Romeo Doubs", "snap_share>=0.40 wk1-4")
        self.assertEqual(status, "right")
        self.assertIn("no row (healthy scratch or not in the file) wk2, wk4", outcome)
        # games: weeks 2 and 4 have no row, so he played 1-3 games.
        self.assertEqual(self.verdict("Romeo Doubs", "games>=2 wk1-4")[0], "ungradable")
        self.assertEqual(self.verdict("Romeo Doubs", "games>=4 wk1-4")[0], "wrong")
        # No row at all this season: ungradable, never "averaged 0".
        status, why = self.verdict("Keisean Nixon", "touches>=8 wk1-4", keys={"keisean nixon"})
        self.assertEqual(status, "ungradable")
        self.assertIn("Not counted as a miss", why)
        self.assertNotIn("averaged 0", why)
        u = self.build(injuries=[{"week": "1", "team": "GB", "full_name": "Keisean Nixon", "report_status": "",
                                  "report_primary_injury": ""}])
        status, why = self.verdict("Keisean Nixon", "touches>=8 wk1-4", u, keys={"keisean nixon"})
        self.assertEqual(status, "ungradable")                # team known from a report, still no rows
        self.assertIn("no usage row anywhere this season", why)
        # Rows this season but none in the window: ungradable for a per-game metric.
        self.assertEqual(self.verdict("Romeo Doubs", "tgt>=1 wk2-4")[0], "ungradable")
        # A row with real zeros is still a miss.
        zeros = self.build([usage_row(w, "GB", "Dontayvion Wicks", "WR", snap_share=.3, tgt=0) for w in (1, 2, 4)])
        status, outcome = self.verdict("Dontayvion Wicks", "tgt>=1 wk1-4", zeros)
        self.assertEqual(status, "wrong")
        self.assertIn("averaged 0 over the 3 game(s) with a figure", outcome)

    def test_out_then_silence_is_injured_and_voids(self):
        status, outcome = self.verdict("Eli Stowers", "games<=2 wk1-4", team="PHI", position="TE")
        self.assertEqual(status, "void")
        self.assertIn("no report after Out", outcome)
        self.assertEqual(self.verdict("Eli Stowers", "missed_games>=1 wk1-4", team="PHI", position="TE")[0], "right")

    def test_void_only_when_more_than_half_injured(self):
        rows = [usage_row(w, "LV", "Tre Tucker", "WR", snap_share=.9) for w in (1, 2)]
        half = [{"week": str(w), "team": "LV", "full_name": "Tre Tucker", "report_status": "Out",
                 "report_primary_injury": "Knee"} for w in (3, 4)]
        u = self.build(rows, half)
        status, outcome = self.verdict("Tre Tucker", "snap_share>=0.80 wk1-4", u, team="LV")
        self.assertEqual(status, "right")                         # exactly half injured: graded
        three = half + [{"week": "2", "team": "LV", "full_name": "Tre Tucker", "report_status": "Out",
                         "report_primary_injury": "Knee"}]
        u = self.build(rows[:1], three)
        self.assertEqual(self.verdict("Tre Tucker", "snap_share>=0.80 wk1-4", u, team="LV")[0], "void")
        one = self.build([], [{"week": "1", "team": "LV", "full_name": "Tre Tucker", "report_status": "Out",
                               "report_primary_injury": "Knee"}])
        self.assertEqual(self.verdict("Tre Tucker", "snap_share>=0.80 wk1-1", one, team="LV")[0], "void")

    def test_questionable_then_absent_is_injured(self):
        rows = [usage_row(w, "LV", "Tre Tucker", "WR", snap_share=.9) for w in (1, 2, 3)]
        q = [{"week": "4", "team": "LV", "full_name": "Tre Tucker", "report_status": "Questionable",
              "report_primary_injury": "Ankle"}]
        status, outcome = self.verdict("Tre Tucker", "snap_share>=0.85 wk1-4", self.build(rows, q), team="LV")
        self.assertEqual(status, "right")                         # week 4 excluded, not a zero
        self.assertIn("wk4 (Questionable: Ankle)", outcome)

    def test_ranks_shares_and_points(self):
        self.assertEqual(self.verdict("Matthew Golden", "room_rank_snap_share<=1 wk1-5")[0], "right")
        self.assertEqual(self.verdict("Jayden Reed", "room_rank_tgt<=1 wk1-5")[0], "wrong")
        self.assertEqual(self.verdict("Josh Jacobs", "position_touch_share>=0.70 wk1-5", position="RB")[0], "right")
        self.assertEqual(self.verdict("Emanuel Wilson", "team_rank_rush_att<=1 wk1-5", position="RB")[0], "wrong")
        self.assertEqual(self.verdict("Matthew Golden", "room_rank_pts_half<=1 wk1-5")[0], "right")
        self.assertIn("Ranked 1 of 2 GB WRs", self.verdict("Matthew Golden", "room_rank_tgt<=1 wk1-5")[1])

    def test_a_partial_week_settles_nothing_until_final(self):
        # The Saturday build: PHI played Thursday of week 6, GB has not.
        sat = self.build([usage_row(6, "PHI", "Saquon Barkley", "RB", snap_share=.9)],
                         schedule=sched({"GB": [1, 2, 4, 5, 6], "PHI": [1, 2, 3, 4, 5, 6]}, pending={("GB", 6)}))
        self.assertIsNone(self.verdict("Matthew Golden", "snap_share>=0.5 wk5-6", sat))
        self.assertEqual(self.verdict("Saquon Barkley", "snap_share>=0.5 wk5-6", sat, team="PHI", position="RB")[0], "right")
        # Final in the schedule but the usage file has not caught up: still open.
        stale = self.build(schedule=sched({"GB": [1, 2, 4, 5, 6], "PHI": [1, 2, 3, 4, 5]}))
        self.assertIsNone(self.verdict("Matthew Golden", "snap_share>=0.5 wk5-6", stale))
        mon = self.build([usage_row(6, "GB", "Matthew Golden", "WR", snap_share=.2)],
                         schedule=sched({"GB": [1, 2, 4, 5, 6], "PHI": [1, 2, 3, 4, 5]}))
        self.assertEqual(self.verdict("Matthew Golden", "snap_share>=0.6 wk5-6", mon)[0], "wrong")
        # A week the schedule does not have yet is pending; --final drops it at season end.
        self.assertIsNone(self.verdict("Matthew Golden", "snap_share>=0.5 wk4-8"))
        status, _ = self.verdict("Matthew Golden", "snap_share>=0.5 wk4-8", final=True)
        self.assertEqual(status, "right")

    def test_verdicts_record_their_data_and_verify_catches_changes(self):
        early = self.build([usage_row(6, "GB", "Matthew Golden", "WR", tgt=10)],
                           schedule=sched({"GB": [1, 2, 4, 5, 6]}))
        gem = self.gem("Matthew Golden", "tgt>=7 wk5-6")
        [graded], changed, errors = GR.grade([gem], early, today=datetime.date(2026, 10, 24))
        self.assertEqual((graded["status"], changed, errors), ("right", [gem["id"]], []))
        self.assertIn("[data: usage generated 2026-10-01T00:00:00Z; schedule final through week", graded["outcome"])
        corrected = self.build([usage_row(6, "GB", "Matthew Golden", "WR", tgt=2)],
                               schedule=sched({"GB": [1, 2, 4, 5, 6]}))
        same, changed, _ = GR.grade([graded], corrected)             # settled: left alone
        self.assertEqual((same[0]["status"], changed), ("right", []))
        self.assertEqual(GR.verify([graded], corrected), [(gem["id"], "right", "wrong")])
        self.assertEqual(GR.verify([graded], early), [])

    def test_a_traded_player_is_ranked_with_his_team_that_week(self):
        rows = [usage_row(w, "PHI", "Kirk Cousins", "QB", snap_share=.5) for w in (1, 2)]
        rows += [usage_row(w, "LV", "Kirk Cousins", "QB", snap_share=.6) for w in (3, 4, 5)]
        rows += [usage_row(w, "PHI", "Jalen Hurts", "QB", snap_share=1.0) for w in (1, 2, 3, 4, 5)]
        rows += [usage_row(w, "LV", "Geno Smith", "QB", snap_share=.4) for w in (1, 2, 3, 4, 5)]
        u = self.build(rows)
        status, outcome = self.verdict("Kirk Cousins", "room_rank_snap_share<=1 wk3-5", u, team="PHI", position="QB")
        self.assertEqual(status, "right")
        self.assertIn("LV QBs", outcome)
        status, outcome = self.verdict("Kirk Cousins", "room_rank_snap_share<=1 wk1-5", u, team="PHI", position="QB")
        self.assertIn("LV/PHI", outcome)

    def test_no_week_is_credited_to_a_team_before_he_joined_it(self):
        # Signed by LV in week 3: weeks 1-2 have no evidence of any team.
        u = self.build([usage_row(w, "LV", "Jakobi Meyers", "WR", snap_share=.7, tgt=5) for w in (3, 4, 5)])
        status, outcome = self.verdict("Jakobi Meyers", "games>=4 wk1-5", u, team="LV")
        self.assertEqual(status, "wrong")                     # 3 of 3 known weeks, not 3 of 5
        self.assertIn("Games played (of 3 healthy team games) is 3", outcome)
        self.assertIn("team unknown before his first row or report, not counted: wk1, wk2", outcome)
        self.assertEqual(self.verdict("Jakobi Meyers", "games>=1 wk1-2", u, team="LV")[0], "ungradable")
        # An injury report is evidence of his team that week.
        hurt = [{"week": "1", "team": "LV", "full_name": "Jakobi Meyers", "report_status": "Out",
                 "report_primary_injury": "Knee"}]
        u = self.build([usage_row(w, "LV", "Jakobi Meyers", "WR", snap_share=.7, tgt=5) for w in (3, 4, 5)], hurt)
        self.assertIn("Missed games (of 5 team games) is 2", self.verdict("Jakobi Meyers", "missed_games>=1 wk1-5", u, team="LV")[1])

    def test_names_match_through_the_resolver_and_unknown_players_are_errors(self):
        u = self.build([usage_row(w, "LV", "Tre Harris", "WR", snap_share=.8) for w in (1, 2, 3, 4)])
        keys = {"tre harris"}
        status, outcome = self.verdict("Tre' Harris", "games>=4 wk1-4", u, keys=keys, team="LV")
        self.assertEqual(status, "right")
        self.assertIn("is 4 in weeks 1-4", outcome)
        status, why = self.verdict("Jammar Chaise", "games<=1 wk1-4", u, keys=keys, team="CIN")
        self.assertEqual(status, "error")
        gem = self.gem("Jammar Chaise", "games<=1 wk1-4", team="CIN")
        [left], changed, errors = GR.grade([gem], u, keys)
        self.assertEqual((left["status"], changed, len(errors)), ("open", [], 1))

    def test_grade_is_idempotent_and_never_touches_graded_gems(self):
        gems = [self.gem("Matthew Golden", "snap_share>=0.80 wk1-4"),
                self.gem("Matthew Golden", "snap_share>=0.5 wk4-8", permalink="https://www.reddit.com/r/x/comments/abc999/")]
        day = datetime.date(2026, 10, 1)
        first, changed, _ = GR.grade(gems, self.usage, today=day)
        self.assertEqual(len(changed), 1)
        self.assertEqual((first[0]["status"], first[0]["graded_at"], first[1]["status"]), ("right", "2026-10-01", "open"))
        again, changed, _ = GR.grade(first, self.usage, today=datetime.date(2026, 10, 9))
        self.assertEqual((changed, again), ([], first))
        regraded, changed, _ = GR.grade(first, self.usage, today=datetime.date(2026, 10, 9), regrade=True)
        self.assertEqual((changed, regraded[0]["graded_at"]), ([], "2026-10-01"))
        tampered = [dict(first[0], status="wrong"), first[1]]
        fixed, _, _ = GR.grade(tampered, self.usage, today=day, regrade=True)
        self.assertEqual(fixed[0]["status"], "right")

    def test_report_states_n_for_each_group(self):
        a = dict(self.gem("Matthew Golden", "snap_share>=0.8 wk1-4"), status="right", graded_at="2026-10-01", outcome="x.")
        b = dict(self.gem("Jayden Reed", "snap_share>=0.8 wk1-4", source_type="beat", against="room"),
                 status="wrong", graded_at="2026-10-01", outcome="x.")
        text = GR.report([a, b])
        self.assertIn("2 gems: open 0, right 1, wrong 1, void 0", text)
        self.assertRegex(text, r"commenter\s+1\s+1\s+100%")
        self.assertRegex(text, r"beat\s+1\s+0\s+0%")
        self.assertIn("Small n", text)


METRIC_COLUMNS = {
    "snap_share": ("snap_share",), "target_share": ("target_share",), "tgt": ("tgt",),
    "rush_att": ("rush_att",), "receptions": ("receptions",), "touches": ("rush_att", "receptions"),
    "opportunities": ("opportunities",), "rushing_yards": ("rushing_yards",),
    "receiving_yards": ("receiving_yards",), "tgt_rz": ("tgt_rz",), "air_yds": ("air_yds",),
    "pts_std": ("pts_std",), "pts_half": ("pts_half",), "pts_ppr": ("pts_ppr",),
    "position_touch_share": ("rush_att", "receptions"), "position_rush_share": ("rush_att",),
    "room_rank_tgt": ("tgt",), "team_rank_snap_share": ("snap_share",), "room_rank_pts_half": ("pts_half",),
}


class MissingData(unittest.TestCase):
    """Every metric x {real value, real zero, blank, row absent, snaps unavailable}.
    Missing data is never a zero: blank or unavailable figures and absent rows
    give ungradable for that metric, a real zero is a miss."""

    def usage(self, metric, case):
        cols = METRIC_COLUMNS.get(metric, ())
        base = {"snap_share": ".8", "snaps_off": "40", "target_share": ".2", "tgt": "5", "rush_att": "4",
                "receptions": "3", "opportunities": "9", "rushing_yards": "20", "receiving_yards": "30",
                "tgt_rz": "1", "air_yds": "40", "snap_status": "available"}
        pts = {"pts_std": "8", "pts_half": "9", "pts_ppr": "10"}
        if case == "zero":
            for c in cols:
                (pts if c in pts else base)[c] = "0"
        elif case == "blank":
            for c in cols:
                (pts if c in pts else base)[c] = ""
        elif case == "unavailable":
            base.update(snap_status="unavailable", snaps_off="", snap_share="")
        rows = [] if case == "absent" else [dict(base, week="1", team="GB", name="Test Player",
                                                  position="WR", player_id="tp")]
        # A teammate who is worse at everything, so a real value ranks first.
        mate = {k: ("0.1" if k in ("snap_share", "target_share") else "1") for k in base}
        mate.update(week="1", team="GB", name="Other Player", position="WR", player_id="op",
                    snap_status="available", snaps_off="10")
        rows.append(mate)
        pts_rows = [dict(pts, player_id="tp", week="1"), {"player_id": "op", "week": "1", "pts_std": "1",
                                                          "pts_half": "1", "pts_ppr": "1"}]
        return GR.Usage(rows, [], pts_rows, sched({"GB": [1]}), generated="t")

    def verdict(self, metric, case):
        if metric.startswith(("room_rank_", "team_rank_")):
            check = f"{metric}<=1 wk1-1"
        elif metric in G.UNIT_METRICS:
            check = f"{metric}>=0.05 wk1-1"
        elif metric == "games":
            check = "games>=1 wk1-1"
        elif metric == "missed_games":
            check = "missed_games>=1 wk1-1"
        else:
            check = f"{metric}>=0.5 wk1-1"
        gem = entry(player="Test Player", team="GB", position="WR", check=check, claim="Test Player meets it.")
        return GR.grade_one(gem, self.usage(metric, case), {"test player", "other player"})

    def test_every_metric_and_every_kind_of_missing_data(self):
        snap_metrics = {"snap_share", "team_rank_snap_share"}
        for metric in list(METRIC_COLUMNS) + ["games", "missed_games"]:
            for case in ("value", "zero", "blank", "absent", "unavailable"):
                with self.subTest(metric=metric, case=case):
                    status, why = self.verdict(metric, case)
                    if metric == "games":
                        want = "ungradable" if case == "absent" else "right"
                    elif metric == "missed_games":
                        want = "ungradable" if case == "absent" else "wrong"
                    elif case == "absent":
                        want = "ungradable"
                    elif case == "blank":
                        want = "ungradable"
                    elif case == "unavailable":
                        want = "ungradable" if metric in snap_metrics else "right"
                    elif case == "zero":
                        # A real zero ranks last of two only if the mate has more.
                        want = "wrong"
                    else:
                        want = "right"
                    self.assertEqual(status, want, why)
                    if status == "ungradable":
                        self.assertIn("Not counted as a miss", why)

    def mate_usage(self, metric, case, better=False):
        """Subject with normal figures; one teammate whose figures vary by case."""
        cols = METRIC_COLUMNS[metric]
        me = {"snap_share": ".5", "snaps_off": "30", "target_share": ".2", "tgt": "5", "rush_att": "4",
              "receptions": "3", "opportunities": "9", "rushing_yards": "20", "receiving_yards": "30",
              "tgt_rz": "1", "air_yds": "40", "snap_status": "available"}
        hi = "9" if better else "1"
        mate = {k: (".9" if better else ".1") if k in ("snap_share", "target_share") else hi for k in me}
        mate.update(snap_status="available", snaps_off="40" if better else "10")
        mpts = {"pts_std": hi, "pts_half": hi, "pts_ppr": hi}
        if case == "zero":
            for c in cols:
                (mpts if c in mpts else mate)[c] = "0"
        elif case == "blank":
            for c in cols:
                (mpts if c in mpts else mate)[c] = ""
        elif case == "unavailable":
            mate.update(snap_status="unavailable", snaps_off="", snap_share="")
        rows = [dict(me, week="1", team="GB", name="Test Player", position="WR", player_id="tp")]
        if case != "absent":
            rows.append(dict(mate, week="1", team="GB", name="Other Player", position="WR", player_id="op"))
        pts = [{"player_id": "tp", "week": "1", "pts_std": "5", "pts_half": "5", "pts_ppr": "5"},
               dict(mpts, player_id="op", week="1")]
        return GR.Usage(rows, [], pts, sched({"GB": [1]}), generated="t")

    def test_teammates_with_missing_figures_never_promote_a_rank_or_bend_a_share(self):
        compared = [m for m in METRIC_COLUMNS if m.startswith(("room_rank_", "team_rank_"))] + \
            ["position_touch_share", "position_rush_share"]
        snap = {"team_rank_snap_share"}
        for metric in compared:
            check = f"{metric}<=1 wk1-1" if "rank" in metric else f"{metric}>=0.05 wk1-1"
            for case in ("value", "zero", "blank", "absent", "unavailable"):
                with self.subTest(metric=metric, teammate=case):
                    gem = entry(player="Test Player", team="GB", position="WR", check=check,
                                claim="Test Player meets it.")
                    status, why = GR.grade_one(gem, self.mate_usage(metric, case), {"test player", "other player"})
                    want = ("ungradable" if case == "blank" or (case == "unavailable" and metric in snap)
                            else "right")
                    self.assertEqual(status, want, why)
        # The verifier's case: better teammates whose snap data is unavailable.
        gem = entry(player="Test Player", team="GB", position="WR", check="team_rank_snap_share<=1 wk1-1",
                    claim="Test Player meets it.")
        self.assertEqual(GR.grade_one(gem, self.mate_usage("team_rank_snap_share", "unavailable", better=True),
                                      {"test player"})[0], "ungradable")
        self.assertEqual(GR.grade_one(gem, self.mate_usage("team_rank_snap_share", "value", better=True),
                                      {"test player"})[0], "wrong")

    def test_text_that_is_not_a_number_is_missing(self):
        for text in ("", "   ", "nan", "NaN", "inf", "-inf", "Infinity", "n/a", None):
            self.assertIsNone(GR._f(text), repr(text))
        for text, want in (("0", 0.0), (" 0.5 ", 0.5), ("12", 12.0), ("-3", -3.0)):
            self.assertEqual(GR._f(text), want)

    def test_a_missing_figure_week_is_dropped_and_named(self):
        rows = [usage_row(1, "GB", "Test Player", "QB", snap_share=1.0, tgt=0, rush_att=2),
                dict(usage_row(2, "GB", "Test Player", "QB", tgt=0, rush_att=3), snap_status="unavailable",
                     snaps_off="", snap_share="")]
        u = GR.Usage(rows, [], [], sched({"GB": [1, 2]}), generated="t")
        gem = entry(player="Test Player", team="GB", position="QB", check="snap_share>=0.5 wk1-2",
                    claim="Test Player meets it.")
        status, why = GR.grade_one(gem, u, {"test player"})
        self.assertEqual(status, "right")
        self.assertIn("no snap_share figure (blank or unavailable) wk2", why)
        gem = entry(player="Test Player", team="GB", position="QB", check="snap_share>=0.5 wk2-2",
                    claim="Test Player meets it.")
        self.assertEqual(GR.grade_one(gem, u, {"test player"})[0], "ungradable")

    def test_games_count_is_given_only_when_unreadable_weeks_cannot_change_it(self):
        rows = [usage_row(w, "GB", "Test Player", "WR", snap_share=.5) for w in (1, 2)]
        rows += [usage_row(w, "GB", "Other Player", "WR", snap_share=.5) for w in (1, 2, 3, 4)]
        u = GR.Usage(rows, [], [], sched({"GB": [1, 2, 3, 4]}), generated="t")

        def g(check):
            return GR.grade_one(entry(player="Test Player", team="GB", position="WR", check=check,
                                      claim="Test Player meets it."), u, {"test player"})
        self.assertEqual(g("games>=2 wk1-4")[0], "right")         # 2-4 played: >=2 either way
        self.assertEqual(g("games>=3 wk1-4")[0], "ungradable")    # depends on weeks 3-4
        self.assertEqual(g("games>=5 wk1-4")[0], "wrong")         # at most 4
        self.assertIn("is 2-4 in weeks 1-4", g("games>=2 wk1-4")[1])
        self.assertEqual(g("missed_games>=3 wk1-4")[0], "wrong")  # at most 2 missed


class NoRedditText(unittest.TestCase):
    """No Reddit text in any file that would be committed under
    engine/reddit-scraper or data/gems. Two checks, run only on a machine that
    has the gitignored quote sidecar (and, for the second, the corpus):
      - no 5-word run from a gem quote, or from the comment a logged gem links to;
      - no 8-word run from anywhere in the local corpus (5 words would flag
        ordinary football English such as "at the top of the").
    URLs are stripped first: an article link is not Reddit text."""

    # Files another builder is paraphrasing; checked separately below.
    OWNED_ELSEWHERE = {"engine/reddit-scraper/resolve_names.py", "engine/reddit-scraper/test_resolve_names.py"}
    WORD = __import__("re").compile(r"[a-z0-9']+")
    URL = __import__("re").compile(r"https?://\S+|www\.\S+")

    @classmethod
    def setUpClass(cls):
        import subprocess
        quotes = G.quotes_path(2026)
        if not quotes.exists():
            raise unittest.SkipTest("the gem quote sidecar is local and gitignored")
        root = G.REPO
        try:
            out = subprocess.check_output(["git", "ls-files", "--cached", "--others", "--exclude-standard",
                                           "engine/reddit-scraper", "data/gems"], cwd=root, text=True)
        except (OSError, subprocess.CalledProcessError):
            raise unittest.SkipTest("git is not available to list would-be-committed files")
        cls.files = [f for f in out.split() if (root / f).is_file() and not f.endswith((".gz", ".csv"))]
        cls.text = {f: (root / f).read_text(encoding="utf-8", errors="ignore") for f in cls.files}
        sources = [json.loads(line)["quote"] for line in quotes.read_text(encoding="utf-8").splitlines() if line.strip()]
        linked = {g["comment_id"] for p in G.GEMS_DIR.glob("gems_*.jsonl") for g in G.load(p) if g["comment_id"]}
        cls.corpus = []
        comments = HERE / "corpus" / "comments.jsonl"
        if comments.exists():
            for line in comments.read_text(encoding="utf-8").splitlines():
                c = json.loads(line)
                cls.corpus.append(c.get("body") or "")
                if c["id"] in linked:
                    sources.append(c.get("body") or "")
            for line in (HERE / "corpus" / "posts.jsonl").read_text(encoding="utf-8").splitlines():
                p = json.loads(line)
                cls.corpus.append(f"{p.get('title') or ''}\n{p.get('selftext') or ''}")
        cls.quote_grams = set().union(*[cls.grams(t, 5) for t in sources])

    @classmethod
    def grams(cls, text, n):
        w = cls.WORD.findall(cls.URL.sub(" ", text.lower()))
        return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}

    def offenders(self, files):
        file8 = {f: self.grams(self.text[f], 8) for f in files}
        wanted = set().union(*file8.values()) if file8 else set()
        corpus8 = set()
        for t in self.corpus:
            w = self.WORD.findall(self.URL.sub(" ", t.lower()))
            corpus8.update(g for g in (" ".join(w[i:i + 8]) for i in range(len(w) - 7)) if g in wanted)
        bad = {}
        for f in files:
            hits = sorted((self.grams(self.text[f], 5) & self.quote_grams) | (file8[f] & corpus8))
            if hits:
                bad[f] = hits[:5]
        return bad

    def test_no_reddit_text_in_committed_files(self):
        mine = [f for f in self.files if f not in self.OWNED_ELSEWHERE]
        self.assertEqual(self.offenders(mine), {})

    def test_no_reddit_text_in_the_resolver_builders_files(self):
        """resolve_names.py and test_resolve_names.py once quoted corpus comments
        in comments and fixtures; they were paraphrased on 2026-11-30 and must
        stay that way."""
        self.assertEqual(self.offenders([f for f in self.files if f in self.OWNED_ELSEWHERE]), {})


class Unattended(TempDirs):
    """grade_gems.main as a weekly job: idempotent, exit codes, one summary line."""

    def setUp(self):
        super().setUp()
        weekly = self.tmp / "weekly"
        weekly.mkdir()

        def write(name, rows):
            with open(weekly / name, "w", newline="") as fh:
                import csv
                w = csv.DictWriter(fh, fieldnames=sorted({k for r in rows for k in r}))
                w.writeheader()
                w.writerows(rows)
        write("advanced_usage_2026_weekly.csv",
              [usage_row(w, "GB", "Matthew Golden", "WR", snap_share=.8, tgt=6, rush_att=0, receptions=4)
               for w in (1, 2)])
        (weekly / "advanced_usage_2026_weekly.sources.json").write_text('{"generated_at": "2026-09-20T00:00:00Z"}')
        write("lines_2026.csv", sched({"GB": [1, 2]}))
        self.weekly = weekly
        for p in (patch.object(GR, "WEEKLY", weekly), patch.object(GR, "pool_keys", lambda: {"matthew golden"})):
            p.start()
            self.addCleanup(p.stop)
        G.append(entry(player="Matthew Golden", team="GB", position="WR", check="snap_share>=0.7 wk1-2",
                       claim="Matthew Golden plays 70% of snaps in weeks 1-2."), self.path)

    def run_main(self, *args):
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = GR.main(["--season", "2026", *args])
        return code, out.getvalue().strip().splitlines()

    def test_exit_codes_and_one_summary_line(self):
        code, lines = self.run_main()
        self.assertEqual(code, 0)
        self.assertTrue(lines[-1].startswith("grade_gems 2026: graded 1, open 0, settled 1, ungradable 0, errors 0;"))
        before = self.path.read_bytes()
        code, lines = self.run_main()
        self.assertEqual((code, self.path.read_bytes()), (0, before))       # idempotent
        self.assertIn("graded 0", lines[-1])
        self.assertEqual(self.run_main("--verify")[0], 0)
        (self.weekly / "lines_2026.csv").unlink()
        code, lines = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("missing schedule", lines[-1])

    def test_unknown_player_exits_2_and_stays_open(self):
        G.append(entry(player="Jammar Chaise", team="CIN", position="WR", check="games<=1 wk1-2",
                       claim="Jammar Chaise plays at most one game.",
                       permalink="https://www.reddit.com/r/x/comments/abc123/_/unk111/"), self.path)
        code, lines = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("errors 1", lines[-1])
        self.assertEqual({g["player"]: g["status"] for g in G.load(self.path)}["Jammar Chaise"], "open")


class Measurement(unittest.TestCase):
    def test_measure_counts_leave_one_out_and_precision_on_a_tiny_corpus(self):
        with tempfile.TemporaryDirectory() as d:
            corpus = pathlib.Path(d)
            posts = [{"id": "pst001", "title": "Packers camp notes", "selftext": "", "permalink": "/r/GreenBayPackers/comments/pst001/x/"}]
            comments = [
                {"id": "cmt001", "post_id": "pst001", "parent_id": "t3_pst001",
                 "body": "Matthew Golden is the boundary receiver and will play most snaps."},
                {"id": "cmt002", "post_id": "pst001", "parent_id": "t3_pst001",
                 "body": "Jayden Reed lines up in the slot for this offense, no doubt about it."},
                {"id": "cmt003", "post_id": "pst001", "parent_id": "t3_pst001",
                 "body": "Love this team so much, going to be a great season everybody!"}]
            (corpus / "posts.jsonl").write_text("".join(json.dumps(p) + "\n" for p in posts))
            (corpus / "comments.jsonl").write_text("".join(json.dumps(c) + "\n" for c in comments))
            (corpus / "claims.jsonl").write_text(json.dumps({"type": "role", "comment": "cmt002"}) + "\n" +
                                                 json.dumps({"type": "sentiment", "comment": "cmt003"}) + "\n")
            labels = corpus / "labels.json"
            labels.write_text(json.dumps({"definition": "test", "labels": {"cmt001": "gem-like", "cmt002": "not"}}))
            idx = G.NameIndex.from_rows(POOL_ROWS)
            res = M.measure(idx, corpus, labels, labelled=[("Matthew Golden", "cmt001"), ("Jayden Reed", "cmt002")],
                            alternates=[])
        self.assertEqual(res["comments_surviving"], 2)
        self.assertEqual(res["in_sample_recall"], "2/2")
        # "boundary" and "slot" are both alignment: neither gem owns the concept alone.
        self.assertEqual(res["leave_one_out_recall"], "2/2")
        # "boundary" and "slot" are different phrases, each owned by one gem: at the
        # phrase grain each gem loses its only rule and is missed.
        self.assertEqual(res["leave_one_phrase_out_recall"], "0/2")
        self.assertEqual(res["precision"]["gem_like"], 1)
        self.assertEqual(res["precision"]["n"], 2)
        self.assertEqual(res["distiller_cited_survival"]["role_or_injury_claim_comments"], "1/1")
        self.assertEqual(res["distiller_cited_survival"]["contrast_sentiment_or_market_only"], "0/1")

    def test_saved_measurement_carries_no_comment_text(self):
        res = json.loads((HERE / "prefilter_measurement.json").read_text())
        self.assertNotIn("_kept_ids", res)
        for row in res["labelled"]:
            self.assertLessEqual(set(row), {"player", "unit", "survives", "alternate", "concepts", "player_named",
                                            "concepts_only_this_gem", "survives_leave_one_out",
                                            "phrases_only_this_gem", "survives_leave_one_phrase_out"})
        labels = json.loads((HERE / "prefilter_precision_labels.json").read_text())
        self.assertTrue(set(labels["labels"].values()) <= {"gem-like", "not"})

    @unittest.skipUnless(os.environ.get("GEMS_CORPUS_TEST") and (HERE / "corpus" / "comments.jsonl").exists(),
                         "set GEMS_CORPUS_TEST=1 with the local corpus present")
    def test_corpus_measurement_reproduces_the_saved_numbers(self):
        res = M.measure()
        saved = json.loads((HERE / "prefilter_measurement.json").read_text())
        for k in ("leave_one_out_recall", "comments_surviving", "in_sample_recall"):
            self.assertEqual(res[k], saved[k], k)
        self.assertEqual(res["precision"], saved["precision"])


if __name__ == "__main__":
    unittest.main()
