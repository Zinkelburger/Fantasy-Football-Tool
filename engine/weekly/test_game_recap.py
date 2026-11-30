"""game_recap: QB entry, giveaway attribution and key-play tags. Offline, synthetic plays."""
import unittest

import polars as pl

import game_recap as gr

BASE = {"season_type": "REG", "week": 7, "game_id": "2026_07_TB_CAR", "home_team": "CAR", "away_team": "TB",
        "rush_attempt": 0, "qb_dropback": 0, "qb_scramble": 0, "pass_attempt": 0, "complete_pass": 0,
        "sack": 0, "interception": 0, "fumble_lost": 0, "touchdown": 0, "pass_touchdown": 0,
        "rush_touchdown": 0, "return_touchdown": 0, "punt_blocked": 0, "defensive_two_point_conv": 0,
        "safety": 0, "passing_yards": None, "rushing_yards": None, "receiving_yards": None,
        "passer_player_name": None, "rusher_player_name": None, "receiver_player_name": None,
        "td_team": None, "field_goal_result": None, "extra_point_result": None, "score_differential": 0,
        "total_home_score": 0, "total_away_score": 0, "time": "15:00", "desc": ""}


def play(pid, qtr, pos, dfn, **kw):
    return {**BASE, "play_id": pid, "qtr": qtr, "posteam": pos, "defteam": dfn, **kw}


PLAYS = pl.DataFrame([
    play(1, 1, "TB", "CAR", rush_attempt=1, rusher_player_name="B.Irving", rushing_yards=4, touchdown=1,
         rush_touchdown=1, td_team="TB", total_away_score=7, desc="B.Irving up the middle, TOUCHDOWN."),
    play(2, 1, "TB", "CAR", fumble_lost=1, total_away_score=7, desc="R.Dixon punts. 83-D.Moore MUFFS catch, RECOVERED by TB"),
    play(3, 2, "CAR", "TB", qb_dropback=1, pass_attempt=1, sack=1, fumble_lost=1, passer_player_name="B.Young",
         touchdown=1, return_touchdown=1, td_team="TB", score_differential=-7, total_away_score=14,
         desc="B.Young sacked. FUMBLES, C.Kancey for 32 yards, TOUCHDOWN."),
    play(4, 3, "CAR", "TB", qb_dropback=1, pass_attempt=1, passer_player_name="B.Young", interception=1,
         receiver_player_name="J.Coker", score_differential=-14, total_away_score=14,
         desc="B.Young pass INTERCEPTED. CAR-72-T.Moton was injured during the play."),
    play(5, 4, "CAR", "TB", qb_dropback=1, pass_attempt=1, complete_pass=1, passer_player_name="K.Pickett",
         passing_yards=20, receiving_yards=20, receiver_player_name="T.McMillan", score_differential=-37,
         time="09:32", total_away_score=43, total_home_score=6, desc="K.Pickett pass to T.McMillan for 20 yards"),
])


class Recap(unittest.TestCase):
    def setUp(self):
        self.r = gr.recap(PLAYS, "CAR", 7)

    def test_backup_qb_entry_and_score(self):
        qbs = {q["name"]: q for q in self.r["sides"]["CAR"]["qbs"]}
        self.assertEqual(qbs["K.Pickett"]["first_seen"], "Q4 09:32")
        self.assertEqual(qbs["K.Pickett"]["score_then"], -37)
        self.assertEqual(qbs["B.Young"]["sacks"], 1)
        self.assertIn("down 37", gr.text(self.r))

    def test_muff_charged_to_receiving_team_not_punter(self):
        self.assertEqual(self.r["sides"]["TB"]["fumbles_lost"], 0)
        self.assertEqual(self.r["sides"]["CAR"]["muffs_lost"], 1)
        self.assertEqual(self.r["sides"]["CAR"]["fumbles_lost"], 1)

    def test_key_play_tags(self):
        tags = [t for k in self.r["key_plays"] for t in k["tags"]]
        self.assertIn("TB defensive/return TD", tags)
        self.assertIn("muffed punt/kick", tags)
        self.assertIn("injury: CAR-72-T.Moton", tags)
        self.assertIn("CAR INT thrown", tags)

    def test_score_by_quarter_and_missing_game(self):
        self.assertEqual(self.r["score"]["away"], [7, 7, 0, 29])
        self.assertEqual(self.r["score"]["home_final"], 6)
        self.assertIsNone(gr.recap(PLAYS, "SF", 7))


if __name__ == "__main__":
    unittest.main()
