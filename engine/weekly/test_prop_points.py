"""Prop prices -> points, on made-up quotes only."""
import math
import unittest

import prop_points as pp


def book(key, **markets):
    return {"key": key, "markets": [{"key": k, "outcomes": v} for k, v in markets.items()]}


def ou(who, line, over=-110, under=-110):
    return [{"name": "Over", "description": who, "price": over, "point": line},
            {"name": "Under", "description": who, "price": under, "point": line}]


def yes(who, price, no=None):
    out = [{"name": "Yes", "description": who, "price": price}]
    return out + ([{"name": "No", "description": who, "price": no}] if no else [])


def event(*books):
    return {"id": "e1", "away_team": "Alpha Eagles", "home_team": "Beta Bills",
            "commence_time": "2030-10-06T17:00:00Z", "bookmakers": list(books)}


class MathTest(unittest.TestCase):
    def test_american_odds(self):
        self.assertAlmostEqual(pp.probability(-110), 0.5238, 4)
        self.assertAlmostEqual(pp.probability(150), 0.4)
        with self.assertRaises(ValueError):
            pp.probability(1.91)          # decimal odds must not slip through

    def test_poisson_line_recovers_its_mean(self):
        for mean in (0.6, 1.8, 5.2):
            for line in (0.5, 1.5, 2, 4.5):
                over = pp._count_over(line, mean)
                self.assertAlmostEqual(pp.mean_from_line("receptions", line, over), mean, 3)

    def test_yard_means(self):
        self.assertAlmostEqual(pp.mean_from_line("pass_yds", 240.5, 0.5), 240.5, 1)
        rush = pp.mean_from_line("rush_yds", 60.5, 0.5)
        self.assertTrue(62 < rush < 70, rush)                 # right-skewed: mean above the median
        self.assertGreater(pp.mean_from_line("rush_yds", 60.5, 0.55), rush)

    def test_more_yards_always_means_a_likelier_over(self):
        for stat in pp.SKEW:
            for line in (4.5, 20.5, 80.5):
                p = [pp._yards_above(stat, line, m) for m in range(2, 200, 3)]
                self.assertEqual(p, sorted(p))


class ImpliedTest(unittest.TestCase):
    def test_complete_running_back_all_formats(self):
        e = event(book("a", player_rush_yds=ou("Al Back", 60.5), player_reception_yds=ou("Al Back", 20.5),
                       player_receptions=ou("Al Back", 2.5), player_anytime_td=yes("Al Back", 100, -120)))
        r = pp.implied(e, {"Al Back": "RB"})[0]
        s = r["stats"]
        p = 0.5 / (0.5 + 120 / 220)
        self.assertAlmostEqual(s["touchdowns"]["mean"], -math.log(1 - p), 2)
        want = 0.1 * (s["rush_yds"]["mean"] + s["reception_yds"]["mean"]) + 6 * s["touchdowns"]["mean"]
        self.assertAlmostEqual(r["points"]["std"], want, 1)
        self.assertAlmostEqual(r["points"]["ppr"] - r["points"]["std"], s["receptions"]["mean"], delta=0.11)
        self.assertEqual((r["missing"], r["notes"]), ([], []))

    def test_missing_stat_is_listed_and_no_total_is_given(self):
        e = event(book("a", player_pass_yds=ou("Cy Passer", 250.5), player_pass_tds=ou("Cy Passer", 1.5)))
        r = pp.implied(e, {"Cy Passer": "QB"})[0]
        self.assertEqual(r["points"], {"std": None, "half": None, "ppr": None})
        self.assertEqual(r["missing"], ["pass_interceptions", "rush_yds", "touchdowns"])
        self.assertGreater(r["priced_points"], 10)

    def test_standard_total_does_not_need_receptions(self):
        e = event(book("a", player_reception_yds=ou("Wy Out", 55.5), player_anytime_td=yes("Wy Out", 180)))
        r = pp.implied(e, {"Wy Out": "WR"})[0]
        self.assertIsNotNone(r["points"]["std"])
        self.assertIsNone(r["points"]["half"])
        self.assertIn("receptions (half and full PPR only)", r["missing"])
        self.assertTrue(any("assumed 15% margin" in n for n in r["notes"]))

    def test_unknown_position_gets_no_total(self):
        r = pp.implied(event(book("a", player_rush_yds=ou("Who", 30.5))))[0]
        self.assertIsNone(r["points"]["std"])
        self.assertIn("position unknown: no total given", r["notes"])

    def test_two_sided_touchdown_price_beats_one_sided(self):
        e = event(book("a", player_anytime_td=yes("X", -200)), book("b", player_anytime_td=yes("X", 100, -120)))
        s = pp.implied(e, {"X": "WR"})[0]
        self.assertEqual(s["stats"]["touchdowns"]["books"], 1)
        self.assertFalse(any("one side" in n for n in s["notes"]))

    def test_one_sided_yards_are_skipped_and_reported(self):
        e = event(book("a", player_rush_yds=ou("X", 40.5)[:1]))
        r = pp.implied(e, {"X": "RB"})[0]
        self.assertEqual(r["stats"], {})
        self.assertEqual(r["skipped"], ["a rush_yds: no matching over and under"])

    def test_median_across_books_and_defenses_left_out(self):
        e = event(*(book(k, player_pass_yds=ou("Q", x)) for k, x in (("a", 240.5), ("b", 242.5), ("c", 290.5))),
                  book("d", player_anytime_td=yes("Beta Bills D/ST", 400) + yes("No Touchdown Scorer", 5000)))
        rows = pp.implied(e, {"Q": "QB"})
        self.assertEqual([r["player"] for r in rows], ["Q"])
        self.assertAlmostEqual(rows[0]["stats"]["pass_yds"]["mean"], 242.5, 1)
        self.assertEqual(rows[0]["stats"]["pass_yds"]["books"], 3)

    def test_a_malformed_quote_is_skipped_and_reported(self):
        for price in ("abc", 0, 1.91, float("nan"), [1], None):
            with self.subTest(price):
                bad = ou("X", 40.5, over=price)
                e = event(book("a", player_rush_yds=bad), book("b", player_rush_yds=ou("X", 50.5)),
                          book("c", player_rush_yds=ou("Y", 20.5)))
                rows = {r["player"]: r for r in pp.implied(e)}
                self.assertEqual(rows["X"]["stats"]["rush_yds"]["books"], 1)
                self.assertIn("Y", rows)
                self.assertTrue(any("a rush_yds: malformed" in x for x in rows["X"]["skipped"]), rows["X"]["skipped"])

    def test_malformed_lines_are_skipped_and_reported(self):
        for line in ("x", -3, float("inf"), 1e12, [1]):
            with self.subTest(line):
                r = pp.implied(event(book("a", player_receptions=ou("X", line))))[0]
                self.assertEqual(r["stats"], {})
                self.assertTrue(any("malformed" in x for x in r["skipped"]))

    def test_one_player_under_two_spellings(self):
        e = event(book("a", player_reception_yds=ou("A.J. Brown", 70.5)),
                  book("b", player_reception_yds=ou("AJ Brown", 72.5), player_anytime_td=yes("AJ Brown", 120)),
                  book("c", player_reception_yds=ou("Kenneth Walker III", 9.5)),
                  book("d", player_reception_yds=ou("Kenneth Walker", 9.5)))
        rows = pp.implied(e, {"A.J. Brown": "WR"})
        self.assertEqual(sorted(r["player"] for r in rows), ["A.J. Brown", "Kenneth Walker III"])
        brown = next(r for r in rows if r["player"] == "A.J. Brown")
        self.assertEqual((brown["position"], brown["stats"]["reception_yds"]["books"]), ("WR", 2))
        self.assertIsNotNone(brown["points"]["std"])

    def test_label_says_market(self):
        r = pp.implied(event(book("a", player_rush_yds=ou("X", 40.5))))[0]
        self.assertIn("not a projection", r["source"])
        self.assertIn("fumbles lost", r["never_priced"])


if __name__ == "__main__":
    unittest.main()
