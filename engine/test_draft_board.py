"""The shared price chain and team resolver (engine/draft_board.py)."""
import json
import os
import tempfile
import unittest

import draft_board as db

HDR = "Rank,Player,Team,Bye,POS,ESPN_Rank,Sleeper_Rank,ADP\n"


def write_root(tmp, std, half=HDR, ppr=HDR, notes=None, fetched="2026-09-06T03:53:06+00:00"):
    os.makedirs(os.path.join(tmp, "data", "ranks"))
    os.makedirs(os.path.join(tmp, "data", "notes"))
    for fname, text in (("std_with_depth.csv", std), ("0.5_ppr_with_depth.csv", half),
                        ("ppr_with_depth.csv", ppr)):
        with open(os.path.join(tmp, "data", "ranks", fname), "w") as f:
            f.write(text)
    with open(os.path.join(tmp, "data", "ranks", "SOURCES.json"), "w") as f:
        json.dump({"fetched_at": fetched,
                   "formats": {"standard": {"teams": 12, "rounds": 15}}}, f)
    for name, text in (notes or {}).items():
        with open(os.path.join(tmp, "data", "notes", name + ".md"), "w") as f:
            f.write(text)


class PriceChainTests(unittest.TestCase):
    def row(self, **kw):
        base = dict(Rank="", Player="P", Team="NYG", Bye="8", POS="RB",
                    ESPN_Rank="", Sleeper_Rank="", ADP="")
        base.update(kw)
        return base

    def test_order_board_sleeper_espn_other_formats_none(self):
        idx = {"0.5PPR": {}, "PPR": {("p", "RB"): self.row(ADP="145.5", Rank="157")}}
        cases = [
            (self.row(ADP="79.8", Sleeper_Rank="60", ESPN_Rank="40"), (79.8, "board")),
            (self.row(Sleeper_ADP="171.4", Sleeper_Rank="190", ESPN_Rank="300"), (171.4, "sleeper")),
            (self.row(Sleeper_Rank="190", ESPN_Rank="300"), (190.0, "sleeper")),
            (self.row(Sleeper_Rank="1278", ESPN_Rank="317"), (317.0, "espn")),
            (self.row(), (145.5, "ffc_ppr")),
        ]
        for row, want in cases:
            with self.subTest(want=want):
                self.assertEqual(db.price_for("STD", row, idx), want)
        self.assertEqual(db.price_for("STD", self.row(Player="Q"), idx), (None, "none"))

    def test_other_format_order_is_nearest_first(self):
        idx = {"STD": {("p", "RB"): self.row(ADP="100")},
               "0.5PPR": {("p", "RB"): self.row(ADP="110")},
               "PPR": {("p", "RB"): self.row(ADP="120")}}
        self.assertEqual(db.price_for("STD", self.row(), idx), (110.0, "ffc_half"))
        self.assertEqual(db.price_for("0.5PPR", self.row(), idx), (120.0, "ffc_ppr"))
        self.assertEqual(db.price_for("PPR", self.row(), idx), (110.0, "ffc_half"))

    def test_round_and_label(self):
        self.assertEqual(db.draft_round(12.4), 1)
        self.assertEqual(db.draft_round(12.6), 2)
        self.assertEqual(db.draft_round(190), 16)
        self.assertEqual(db.draft_round(190, 10), 19)
        self.assertEqual(db.price_label(190.0, "sleeper"),
                         "no board ADP; priced by Sleeper 190 = round 16")
        self.assertEqual(db.price_label(79.8, "board"), "board ADP 79.8 (round 7)")


class TeamResolverTests(unittest.TestCase):
    def test_note_header(self):
        h = db.parse_note_header("**Najee Harris** (NYG, RB, bye 8) — board rank 245 · as of 2026-09-04\n")
        self.assertEqual(h, {"team": "NYG", "pos": "RB", "bye": "8", "asof": "2026-09-04"})
        self.assertEqual(db.parse_note_header("**X** (LA, WR, bye 6) — unranked on the board "
                                              "· as of 2026-09-04")["team"], "LAR")
        self.assertIsNone(db.parse_note_header("no header here"))

    def test_draft_day_najee(self):
        """Unranked STD row carried LAC; the PPR feed (same fetch) and the note said NYG."""
        with tempfile.TemporaryDirectory() as tmp:
            write_root(tmp, HDR + ",Najee Harris,LAC,7,RB,,190,\n",
                       ppr=HDR + "157,Najee Harris,NYG,8,RB,,191,145.5\n",
                       notes={"Najee Harris": "**Najee Harris** (NYG, RB, bye 8) — board rank 245 · as of 2026-09-04\n"})
            r = db.resolve_boards(tmp)["formats"]["STD"][("najee harris", "RB")]
        self.assertEqual((r["price"], r["price_src"]), (190.0, "sleeper"))
        self.assertEqual((r["team"], r["bye"], r["team_src"], r["team_asof"]),
                         ("NYG", "8", "ffc_ppr", "2026-09-06"))
        self.assertEqual(r["conflict"], [{"src": "carried", "team": "LAC", "asof": None}])

    def test_another_seasons_depth_chart_is_not_a_team_source(self):
        """2027 board before depth_2027.csv exists: depth_2026.csv (dated inside
        the cutoff) must not hand the board last December's teams."""
        with tempfile.TemporaryDirectory() as tmp:
            write_root(tmp, HDR + ",Najee Harris,LAC,7,RB,,190,\n",
                       fetched="2027-08-30T03:53:06+00:00")
            os.makedirs(os.path.join(tmp, "data", "weekly"))
            with open(os.path.join(tmp, "data", "weekly", "depth_2026.csv"), "w") as f:
                f.write("dt,team,player_name,pos_abb\n2026-12-20,KC,Najee Harris,RB\n")
            res = db.resolve_boards(tmp)
        r = res["formats"]["STD"][("najee harris", "RB")]
        self.assertEqual(r["team"], "LAC")
        self.assertFalse(res["depth_used"])
        self.assertTrue(any("no depth-chart teams used" in w for w in res["warnings"]))

    def test_freshest_dated_wins_and_cutoff_hides_in_season_sources(self):
        cands = [{"src": "ffc", "team": "IND", "bye": "11", "asof": "2026-09-06"},
                 {"src": "note", "team": "IND", "bye": "11", "asof": "2026-09-04"},
                 {"src": "depth", "team": "KC", "bye": "", "asof": "2026-10-28"}]
        self.assertEqual(db.resolve_team(cands)["team"], "KC")
        r = db.resolve_team(cands, asof_max="2026-09-13")
        self.assertEqual((r["team"], r["src"], r["conflict"]), ("IND", "ffc", []))

    def test_same_day_market_feed_beats_note_and_ranked_team_is_kept(self):
        cands = [{"src": "note", "team": "CLE", "bye": "", "asof": "2026-09-06"},
                 {"src": "ffc", "team": "MIN", "bye": "6", "asof": "2026-09-06"}]
        r = db.resolve_team(cands)
        self.assertEqual((r["team"], r["src"]), ("MIN", "ffc"))
        self.assertEqual(r["conflict"], [{"src": "note", "team": "CLE", "asof": "2026-09-06"}])

    def test_team_codes_compare_in_one_spelling(self):
        self.assertEqual(db.norm_team("LA"), "LAR")
        self.assertEqual(db.norm_team("jac"), "JAX")
        cands = [{"src": "ffc", "team": db.norm_team("LAR"), "bye": "", "asof": "2026-09-06"},
                 {"src": "note", "team": db.norm_team("LA"), "bye": "", "asof": "2026-09-04"}]
        self.assertEqual(db.resolve_team(cands)["conflict"], [])

    def test_cutoff_defaults_to_board_fetch_plus_window(self):
        self.assertEqual(db.team_cutoff("2026-09-11T14:40:13+00:00"), "2026-09-18")
        self.assertIsNone(db.team_cutoff("2026-09-11T14:40:13+00:00", "none"))
        self.assertEqual(db.team_cutoff("2026-09-11", "2026-12-01"), "2026-12-01")


if __name__ == "__main__":
    unittest.main()
