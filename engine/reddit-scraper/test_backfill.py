"""backfill.py: which searches are made, and which are made again."""
import contextlib
import io
import json
import pathlib
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone
from unittest import mock

import backfill as B


class Searches(unittest.TestCase):
    def test_every_team_and_every_player_with_his_suffix_off(self):
        board = [("Kenneth Walker III", "RB", "KC"), ("Amon-Ra St. Brown", "WR", "DET"), ("Marvin Harrison Jr.", "WR", "ARI")]
        with mock.patch.object(B, "board", return_value=board), mock.patch.object(B, "teams", side_effect=lambda s, n, t: [t]):
            got = B.searches([2031])
        subs = {s for s, _ in got}
        self.assertTrue(set(B.SRC.TEAM_SUBS.values()) <= subs, "all 32 team subreddits, not only the drafted ones")
        self.assertEqual(len(B.SRC.TEAM_SUBS), 32)
        self.assertIn((B.SRC.TEAM_SUBS["KC"], 'title:"Walker"'), got)
        self.assertIn((B.SRC.TEAM_SUBS["DET"], 'title:"St. Brown"'), got)
        self.assertIn(("fantasyfootball", 'title:"Marvin Harrison"'), got)

    def test_the_board_uses_our_team_codes(self):
        for season in (2021, 2025):
            teams = {t for _, _, t in B.board(season)}
            self.assertGreaterEqual(len(teams & set(B.SRC.TEAM_SUBS)), 32, season)

    def test_a_man_is_searched_on_every_team_he_had_that_summer(self):
        """The 2022 price file came with SF for McCaffrey; until October he was a Panther. Cook was
        a Viking until June 2023 and a Jet from August."""
        self.assertEqual({n: t for n, _, t in B.board(2022)}["Christian McCaffrey"], "CAR")
        self.assertEqual(B.teams(2022, "Christian McCaffrey", "SF"), ["CAR"])
        self.assertEqual(B.teams(2023, "Dalvin Cook", ""), ["NYJ", "MIN"])
        self.assertEqual(B.teams(2022, "Nobody At All", "KC"), ["KC"])
        got = B.searches([2023])
        self.assertIn((B.SRC.TEAM_SUBS["NYJ"], 'title:"Cook"'), got)
        self.assertIn((B.SRC.TEAM_SUBS["MIN"], 'title:"Cook"'), got)
        with self.assertRaises(SystemExit):
            B.teams(2031, "Dalvin Cook", "NYJ")

    def test_a_search_made_before_the_summer_was_over_is_made_again(self):
        lines = ["nfl\ta new\t250", "nfl\tb new\t10\t2031-08-01", "nfl\tc new\t10\t2031-08-02", "nfl\td new\t10\t2031-10-01", "nfl\tcut off"]
        day = lambda m, d: datetime(2031, m, d, tzinfo=timezone.utc)  # noqa: E731
        names = lambda seasons, today: sorted(q[0] for _, q in B.already(lines, seasons, today))  # noqa: E731
        self.assertEqual(names(range(2031, 2032), day(8, 2)), ["c", "d"], "yesterday's search would hide today's posts")
        self.assertEqual(names(range(2031, 2032), day(12, 2)), ["d"], "and an August search would hide September in December")
        self.assertEqual(names(range(2021, 2031), day(8, 2)), ["b", "c", "d"], "older summers do not change")
        self.assertEqual(names(range(2021, 2027), day(8, 2)), ["a", "b", "c", "d"])
        self.assertEqual(B.already(lines, range(2021, 2027), day(8, 2))[("nfl", "a new")], 250)

    def test_another_seasons_board_is_never_used(self):
        """data/ranks fetched in January still holds last season: its dates name the new year."""
        real = B.pathlib.Path.read_text
        fake = lambda p, *a, **k: json.dumps({"season": 2030, "fetched_at": "2031-01-05"}) if p.name == "SOURCES.json" else real(p, *a, **k)  # noqa: E731
        with mock.patch.object(B.pathlib.Path, "read_text", fake), self.assertRaisesRegex(SystemExit, "no board for 2031"):
            B.board(2031)


class Runs(unittest.TestCase):
    """main() against a fake Reddit: what is saved, what is asked again, and what it says."""

    def run_it(self, folder, answer, *args):
        asked = []

        def search(sub, query, sort):
            asked.append((sub, query, sort))
            return answer(sub, query, sort)

        class Fake:
            reddit = types.SimpleNamespace(config=types.SimpleNamespace(), subreddit=lambda sub: types.SimpleNamespace(
                search=lambda q, sort, time_filter, limit: search(sub, q, sort)))
        out, d = io.StringIO(), pathlib.Path(folder)
        with mock.patch.multiple(B, OUT=d / "corpus/s.jsonl", DONE=d / "corpus/done.txt", TEAM_TERMS=(), TERMS=("camp", "reps"), board=lambda s: [("Al Bee Jr.", "RB", "GB")]), \
                mock.patch.dict(sys.modules, RedditQuery=types.SimpleNamespace(RedditQuery=Fake)), mock.patch.object(B.time, "sleep"), \
                mock.patch.object(sys, "argv", ["backfill.py", "--seasons", "2021", *args]), contextlib.redirect_stdout(out):
            code = B.main()
        saved = [json.loads(x) for x in (d / "corpus/s.jsonl").read_text().split("\n") if x] if (d / "corpus/s.jsonl").exists() else []
        return code, asked, saved, out.getvalue()

    @staticmethod
    def post(i, day):
        return types.SimpleNamespace(id=i, created_utc=datetime.fromisoformat(day + "T12:00:00+00:00").timestamp(), title=f"one\u2028{i}", selftext=None,
                                     url="u", link_flair_text=None, num_comments=0, subreddit="GreenBayPackers")

    def test_only_the_summer_is_saved_and_each_post_once(self):
        posts = [self.post("june", "2021-06-01"), self.post("may", "2021-05-31"), self.post("oct", "2021-10-01"), self.post("old", "2019-08-01")]
        with tempfile.TemporaryDirectory() as d:
            code, asked, saved, text = self.run_it(d, lambda *a: posts)
            self.assertEqual((code, len(asked), [p["id"] for p in saved]), (0, 3, ["june"]))
            self.assertTrue(text.startswith("done"))
            self.assertEqual(self.run_it(d, lambda *a: posts)[1:3], ([], saved), "a second run asks nothing and keeps everything")

    def test_what_failed_is_asked_again_with_its_follow_ups(self):
        """A full list leads to more searches. One that failed must not be lost because the first is done."""
        team = B.SRC.TEAM_SUBS["GB"]
        full = lambda sub: [self.post(f"p{n}", "2021-08-01") for n in range(B.FULL)] if sub == team else []  # noqa: E731

        def broken(sub, query, sort):
            if query.endswith("camp"):
                raise OSError("down")
            return full(sub)
        with tempfile.TemporaryDirectory() as d:
            code, _, _, text = self.run_it(d, broken)
            self.assertEqual((code, "NOT COMPLETE" in text), (1, True))
            code, asked, _, _ = self.run_it(d, lambda sub, *a: full(sub))
            self.assertEqual((code, asked), (0, [(team, 'title:"Bee" camp', "relevance")]))

    def test_time_running_out_is_not_done(self):
        with tempfile.TemporaryDirectory() as d:
            code, asked, _, text = self.run_it(d, lambda *a: [], "--minutes", "-1")
            self.assertEqual((code, asked), (1, []))
            self.assertIn("NOT COMPLETE", text)
            self.assertIn("3 not reached", text)

    def test_a_run_killed_while_writing_does_not_break_the_next(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "s.jsonl"
            path.write_bytes(b'{"id": "a", "title": "x\xe2\x80\xa8y"}\n{"id": "b", "ti')
            self.assertEqual(B.saved_ids(path), {"a"})
            self.assertTrue(path.read_bytes().endswith(b"}\n"))
            self.assertEqual(B.saved_ids(path.with_name("none")), set())


if __name__ == "__main__":
    unittest.main()
