"""Every drafted player is on the team he had at the draft, in every saved price file."""
import json
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from simfl.summer_teams import DATA_DIR, OUT, Rosters, canon  # noqa: E402

KNOWN = json.loads(OUT.read_text())


class Rule(unittest.TestCase):
    R = Rosters([(2030, 18, True, "MIN", "Al Mover", "RB"), (2031, 1, True, "NYJ", "Al Mover", "RB"),
                 (2031, 1, True, "CAR", "Traded Later", "RB"), (2031, 9, True, "SF", "Traded Later", "RB"),
                 (2031, 4, True, "PIT", "Sus Pended Jr.", "WR"), (2031, 6, True, "KC", "Sus Pended Jr.", "WR"),
                 (2031, 1, True, "PHI", "Kenneth Short", "RB"), (2031, 1, True, "LA", "Same Name", "WR"), (2031, 1, True, "BUF", "Same Name", "CB"),
                 (2031, 1, True, "LV", "Summer Trade", "WR")],
                [(2031, "2031-07-20", "GB", "Summer Trade"), (2031, "2031-10-20", "CAR", "Traded Later")])

    def test_the_rule(self):
        t = lambda n, p: self.R.teams(2031, n, p)  # noqa: E731
        self.assertEqual(t("Al Mover", "RB"), ["NYJ", "MIN"], "his June is in the old team's subreddit")
        self.assertEqual(t("Traded Later", "RB"), ["CAR"], "an October trade is not known at the draft")
        self.assertEqual(t("Sus Pended", "WR"), ["PIT"], "a man out in week 1 has the first team that lists him")
        self.assertEqual(t("Kenny Short", "RB"), ["PHI"])
        self.assertEqual(t("Same Name", "WR"), ["LAR"], "the drafted position decides")
        self.assertEqual(t("Summer Trade", "WR"), ["LV", "GB"])
        self.assertEqual(t("Nobody Here", "WR"), [])


class Files(unittest.TestCase):
    def test_every_price_file_has_the_draft_day_team(self):
        files = [f for f in DATA_DIR.glob("adp_*.json") if not f.name.endswith(".meta.json")]
        self.assertGreater(len(files), 20)
        for f in files:
            season = re.search(r"20\d\d", f.name)[0]
            rows = json.loads(f.read_text())
            wrong = [(r["name"], r["team"]) for r in rows if (t := KNOWN[season].get(r["name"])) and canon(r["team"]) != t[0]]
            self.assertEqual(wrong, [], f"{f.name}: run python -m simfl.summer_teams --season {season}")
            for club in {canon(r["team"]) for r in rows}:
                self.assertEqual(len({r["team"] for r in rows if canon(r["team"]) == club}), 1, f"{f.name} spells {club} two ways: team-mates would not meet")

    def test_men_known_to_have_moved(self):
        for season, name, teams in (("2022", "Christian McCaffrey", ["CAR"]), ("2023", "Dalvin Cook", ["NYJ", "MIN"]), ("2023", "DeAndre Hopkins", ["TEN", "ARI"]),
                                    ("2025", "Mike Evans", ["TB"]), ("2017", "Mike Evans", ["TB"]), ("2022", "Travis Kelce", ["KC"])):
            self.assertEqual(KNOWN[season][name], teams, (season, name))


if __name__ == "__main__":
    unittest.main()
