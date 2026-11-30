"""The guard replay as a real, re-runnable test.

Two fixtures, same code path (replay.py):

* testdata/replay_synthetic.json -- an INVENTED season (testdata/make_synthetic.py)
  with the rule shapes the real season had: a clean week, a Thursday-only week,
  an official-Out starter with a bench fix, a Questionable starter with clean
  alternatives, a bye lookahead, bye starters with fixes, a week with no official
  reports, an Out starter with no cover (HOLE); and moves for a preseason
  draft-ranked producer, a re-drop, a kicker swap, a producer by points and a
  hole fill. Committed; runs in CI. Its verdicts are asserted below.

* testdata/private/replay_2026.json + replay_2026_expected.json -- the owner's
  real 2026 season (testdata/build_replay_2026.py). Gitignored: this repo is
  public and those files hold real lineups, moves, timestamps and the league
  draft. When absent the real-season tests SKIP and say so.

A rule change that moves any verdict fails here and has to be accepted on purpose.
"""
import json
import re
import unittest

import replay

SYN = replay.load(replay.SYNTHETIC)

# week: (verdict, hard [(code, name, fix player or hole)], soft codes, unknown count,
#        unchecked count (Thursday-only), lookahead [(slot, week)])
SYN_LINT = {
    1: ("PASS", [], [], 0, 0, []),
    2: ("PASS", [], [], 0, 6, []),
    3: ("FAIL", [("OFFICIAL_OUT", "Rory Birch", "Rex Dunmore")], ["BYE_LOOKAHEAD"], 0, 0, [("TE", 6)]),
    4: ("WARN", [], ["BYE_LOOKAHEAD", "Q_WITH_CLEAN_ALT"], 0, 0, [("TE", 6)]),
    5: ("WARN", [], ["BYE_LOOKAHEAD"], 0, 0, [("TE", 6)]),
    6: ("FAIL", [("BYE", "Reed Cedar", "Rex Dunmore"), ("BYE", "Tad Ivy", "Ted Oak")], [], 0, 0, []),
    7: ("UNVERIFIED", [], [], 8, 0, []),
    8: ("FAIL", [("OFFICIAL_OUT", "Tad Ivy", "TE")], [], 0, 0, []),
}
# (scoring week, add, hole, after-the-fact verdict, rules)
SYN_MOVES = [
    (1, "Drew Kemp", "no", "NEEDS-OVERRIDE", "G1_PRODUCER"),          # preseason: drafted WR2
    (2, "Lou Maple", "no", "NEEDS-OVERRIDE", "G3_REDROP"),
    (3, "Kai North", "no", "NEEDS-OVERRIDE", "G2_KICKER_HOLD"),
    (4, "Pat Quill", "no", "NEEDS-OVERRIDE", "G1_PRODUCER"),
    (6, "Ted Oak", "yes", "ALLOW", "no rule"),
]
MOVE_LINE = re.compile(r"wk\s*(\d+) \+(.*?) -(.*?): hole (\w+).*?would have said (\S+) \((.*)\)$")


def parse(lines):
    out = []
    for line in lines:
        m = MOVE_LINE.match(line)
        if not m:
            raise AssertionError(f"unparsed replay line: {line}")
        out.append((int(m[1]), m[2], m[4], m[5], m[6]))
    return out


class SyntheticSeason(unittest.TestCase):
    def test_each_week_verdict(self):
        self.assertEqual(sorted(int(w) for w in SYN["weeks"]), sorted(SYN_LINT))
        for w, (verdict, hard, soft, unknown, unchecked, ahead) in SYN_LINT.items():
            with self.subTest(week=w):
                r = replay.lint_week(SYN, w)
                self.assertEqual(r["verdict"], verdict)
                self.assertEqual(sorted((h["code"], h["name"], h["fix"].get("name") or h["fix"].get("hole"))
                                        for h in r["hard"]), hard)
                self.assertEqual(sorted({s["code"] for s in r["soft"]}), soft)
                self.assertEqual(len(r["unknown"]), unknown)
                self.assertEqual(len(r["unchecked"]), unchecked)
                self.assertEqual(sorted((s["slot"], s.get("week_ahead")) for s in r["soft"]
                                        if s["code"] == "BYE_LOOKAHEAD"), ahead)

    def test_thursday_only_week_says_so(self):
        r = replay.lint_week(SYN, 2)
        self.assertIn("Thursday's game(s) only", r["scope"])

    def test_every_move_graded(self):
        lines, churn = replay.grade_moves(SYN)
        self.assertEqual(parse(lines), SYN_MOVES)
        self.assertEqual((churn["adds_season"], churn["unknown_hole_adds"]), (4, 0))

    def test_week1_without_a_draft_cannot_rank(self):
        fx = json.loads(json.dumps(SYN))
        fx["draft"] = []
        lines, _ = replay.grade_moves(fx)
        self.assertIn("G1_UNVERIFIED", lines[0])          # no draft to read: cannot rank, not overridable

    def test_fixture_is_invented(self):
        self.assertGreaterEqual(SYN["season"], 2030)       # not a played season
        teams = {p["team"] for w in SYN["weeks"].values() for p in w["roster"]}
        self.assertTrue(teams <= {"AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH", "III"})


PRIVATE = replay.FIXTURE.exists() and replay.FIXTURE.with_name("replay_2026_expected.json").exists()
SKIP = (f"SKIPPED: real 2026 season replay -- {replay.FIXTURE} (gitignored real league data) is not here; "
        "build it with testdata/build_replay_2026.py from the saved ESPN reads")


@unittest.skipUnless(PRIVATE, SKIP)
class RealSeason2026(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = replay.load(replay.FIXTURE)
        cls.exp = json.loads(replay.FIXTURE.with_name("replay_2026_expected.json").read_text())

    def test_each_week_verdict(self):
        for w, (verdict, hard, soft, unknown, ahead) in self.exp["lint"].items():
            with self.subTest(week=w):
                r = replay.lint_week(self.fx, int(w))
                self.assertEqual(r["verdict"], verdict)
                self.assertEqual(sorted([h["code"], h["name"]] for h in r["hard"]), hard)
                self.assertEqual(sorted({s["code"] for s in r["soft"]}), soft)
                self.assertEqual(len(r["unknown"]), unknown)
                self.assertEqual(sorted([s["slot"], s.get("week_ahead")] for s in r["soft"]
                                        if s["code"] == "BYE_LOOKAHEAD"), ahead)

    def test_week10_fix_and_the_lookahead_a_week_earlier(self):
        e = self.exp["week10"]
        fixes = {h["name"]: h["fix"] for h in replay.lint_week(self.fx, 10)["hard"]}
        self.assertEqual(fixes[e["bye_fix"][0]]["name"], e["bye_fix"][1])
        self.assertEqual(fixes[e["hole"]]["hole"], "TE")
        ahead = [s for s in replay.lint_week(self.fx, e["lookahead_week"])["soft"] if s["code"] == "BYE_LOOKAHEAD"]
        self.assertIn(e["lookahead_text"], ahead[0]["evidence"]["value"])

    def test_every_move_graded(self):
        lines, churn = replay.grade_moves(self.fx)
        self.assertEqual([list(m) for m in parse(lines)], self.exp["moves"])
        self.assertEqual([churn["adds_season"], churn["unknown_hole_adds"]], self.exp["churn"])


if __name__ == "__main__":
    unittest.main()
