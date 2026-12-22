"""Unit tests. .venv-league-sim/bin/python -m unittest research/draft_scarcity/test_signals.py"""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import signals as S  # noqa: E402

FITS = {"QB": (540, -72), "RB": (250, -38), "WR": (230, -32), "TE": (214, -30)}
W = {p: S.value(FITS, p, 192) for p in FITS}
V = lambda p, s: (p, S.value(FITS, p, s))
FULL = [V("QB", 60), V("RB", 11), V("RB", 14), V("RB", 38), V("WR", 35), V("WR", 59), V("TE", 80)]


class Turns(unittest.TestCase):
    def test_slot_11(self):
        self.assertEqual(S.horizons(11, 11, 12, 16), (14, 2, 35, 22))
        self.assertEqual(S.horizons(14, 11, 12, 16), (35, 20, 35, 20))
        self.assertEqual(S.horizons(179, 11, 12, 16), (182, 2, 182, 2))     # no later pick
        self.assertEqual(S.horizons(182, 11, 12, 16), (None, 0, None, 0))

    def test_back_to_back(self):
        self.assertEqual(S.horizons(12, 12, 12, 16), (13, 0, 36, 22))
        self.assertEqual(S.horizons(6, 6, 12, 16), (19, 12, 19, 12))


class Gone(unittest.TestCase):
    def test_shape(self):
        p = lambda price, n=50, e=62: S.p_gone(price, n, e, (2, .25))
        self.assertEqual(p(60, 50, 50), 0)
        self.assertGreater(p(40), p(60))
        self.assertGreater(p(60), p(90))
        self.assertGreater(p(60, 50, 74), p(60))
        self.assertGreaterEqual(p(1, 180, 192), .99)                        # fell for ever

    def test_expect(self):
        self.assertAlmostEqual(S.expect_best([10, 4], [.5, .5], 0), 6)
        w, none = S.best_left([.2, .3, .9])
        self.assertAlmostEqual(sum(w) + none, 1)


class Lineup(unittest.TestCase):
    def gain(self, roster, x, **k):
        return S.lineup_value(roster + [x], W, **k) - S.lineup_value(roster, W, **k)

    def test_open_slot_is_value_over_floor(self):
        x = V("QB", 60)
        self.assertAlmostEqual(self.gain([], x), x[1] - W["QB"])

    def test_second_qb_adds_little(self):
        q = V("QB", 85)
        self.assertAlmostEqual(self.gain(FULL, q), .17 * (q[1] - W["QB"]))
        self.assertGreater(self.gain(FULL, V("RB", 85)), self.gain(FULL, q))

    def test_better_player_takes_the_slot(self):
        self.assertGreater(self.gain([V("QB", 100)], V("QB", 20)), S.value(FITS, "QB", 20) - S.value(FITS, "QB", 100) - 1e-9)

    def test_never_negative_and_order_free(self):
        for p in S.POSITIONS:
            for s in (1, 50, 150, 192, 250):
                self.assertGreaterEqual(self.gain(FULL, V(p, s)), -1e-9)
        self.assertAlmostEqual(S.lineup_value(FULL, W), S.lineup_value(FULL[::-1], W))

    def test_other_lineups(self):
        sf = [("RB", "WR"), ("QB", "RB", "WR", "TE")]
        self.assertEqual(S.groups(S.STARTERS, sf), [("QB", "RB", "WR", "TE")])
        self.assertGreater(self.gain(FULL, V("QB", 85), flex=sf), 40)       # superflex: QB2 starts
        two = dict(S.STARTERS, TE=2)
        x = V("TE", 90)
        self.assertAlmostEqual(self.gain(FULL, x, starters=two), x[1] - W["TE"])


class Lineup2(unittest.TestCase):
    L = staticmethod(lambda r, **k: S.lineup_value2(r, W, **k))

    def test_known(self):
        x = V("QB", 60)
        self.assertAlmostEqual(self.L([]), S.lineup_value([], W), places=2)
        self.assertAlmostEqual(self.L([x]) - self.L([]), x[1] - (1 - .17) * W["QB"], places=2)

    def test_a_spare_wr_does_not_cover_a_back(self):
        # two backs, five receivers: the next back is worth more than the next receiver
        r = [V("RB", 10), V("RB", 20)] + [V("WR", s) for s in (15, 30, 40, 55, 70)]
        g = lambda x: self.L(r + [x]) - self.L(r)
        self.assertGreater(g(("RB", 80.0)), 1.3 * g(("WR", 80.0)))

    def test_second_qb_small_and_monotone(self):
        q = V("QB", 85)
        self.assertLess(self.L(FULL + [q]) - self.L(FULL), 25)
        for p in S.POSITIONS:
            self.assertGreaterEqual(self.L(FULL + [V(p, 150)]), self.L(FULL) - 1e-6)

    def test_pair(self):
        by = {"QB": [("q1", 60, 60), ("q2", 85, 85)], "RB": [("r1", 61, 61), ("r2", 90, 90)]}
        p1, p2, now = S.pair_choice(by, ["QB", "RB"], 59, 62, 83, [], FITS, (2, .25), W)
        self.assertEqual({p1, p2}, {"QB", "RB"})
        self.assertIn(now, (p1, p2))
        self.assertEqual(S.pair_choice({}, [], 59, 62, 83, [], FITS, (2, .25), W), (None, None, None))


class Drop(unittest.TestCase):
    def d(self, roster, N=62, end=83, by=None):
        by = by or {"QB": [("q1", 60, 60), ("q2", 85, 85)], "RB": [("r1", 61, 61), ("r2", 70, 70)], "TE": []}
        return S.drop_offs(by, N, end, roster, FITS, (2, .25), W)

    def test_empty_position_and_roster(self):
        a, b = self.d([]), self.d([("QB", 40)])
        self.assertNotIn("TE", a)
        self.assertEqual(a["QB"]["drop"], b["QB"]["drop"])                  # (a) is roster-blind
        self.assertLess(b["QB"]["mine_drop"], .2 * a["QB"]["mine_drop"])
        self.assertAlmostEqual(a["RB"]["mine_drop"], b["RB"]["mine_drop"])

    def test_no_picks_between_costs_nothing(self):
        x = self.d([], 62, 62)
        self.assertEqual((x["QB"]["drop"], x["RB"]["mine_drop"]), (0, 0))


class Vectors(unittest.TestCase):
    def test_vectors(self):
        f = HERE / "test_vectors.json"
        if not f.exists():
            self.skipTest("no vectors yet")
        d = json.loads(f.read_text())
        for c in d["cases"]:
            got = S.drop_offs({p: [tuple(r) for r in v] for p, v in c["by_pos"].items()}, c["N"], c["end"],
                              [tuple(r) for r in c["roster"]], d["fits"], d["params"], d["floors"],
                              c["starters"], [tuple(x) for x in c["flex"]])
            for p, w in c["want"].items():
                for k in ("drop", "mine_now", "mine_drop"):
                    self.assertAlmostEqual(got[p][k], w[k], places=6)


if __name__ == "__main__":
    unittest.main()
