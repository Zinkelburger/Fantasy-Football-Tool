"""position_room.py writes position_room_<season>*.csv for the board's
season, under the names webapp/build_data.py looks up.

    cd engine/league-sim && ../../.venv-league-sim/bin/python -m unittest analysis/test_position_room.py
"""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "webapp"))
import position_room as pr                                  # noqa: E402
import build_data as bd                                     # noqa: E402


class SeasonNames(unittest.TestCase):
    def test_season_comes_from_the_board(self):
        with tempfile.TemporaryDirectory() as d:
            ranks = Path(d) / "data" / "ranks"
            ranks.mkdir(parents=True)
            (ranks / "SOURCES.json").write_text(json.dumps({"season": 2027}))
            self.assertEqual(pr.board_season(d), 2027)
            (ranks / "SOURCES.json").write_text(
                json.dumps({"fetched_at": "2028-08-30T10:00:00+00:00"}))
            self.assertEqual(pr.board_season(d), 2028)

    def test_output_names_are_what_build_data_reads(self):
        fmt_of = {0.0: "STD", 0.5: "0.5PPR", 1.0: "PPR"}
        for _, ppr in pr.SCORINGS:
            want = os.path.basename(bd.ROOM_TEMPLATE[fmt_of[ppr]].format(season=2027))
            self.assertEqual(pr.output_name(2027, ppr), want)
        self.assertEqual(pr.output_name(2027, 0.0), "position_room_2027.csv")
        self.assertEqual(pr.output_name(2027, 1.0), "position_room_2027_ppr.csv")

    def test_missing_roster_falls_back_to_the_newest_earlier_season(self):
        import contextlib
        import io
        import pandas as pd
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            mkt = root / "engine" / "league-sim" / "data" / "market"
            mkt.mkdir(parents=True)
            pd.DataFrame({"gsis_id": ["00-1"], "position": ["WR"], "team": ["SF"],
                          "full_name": ["A Player"]}).to_parquet(mkt / "roster_2026.parquet")
            saved = pr.REPO, pr.MKT
            pr.REPO, pr.MKT = root, mkt
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    r = pr.roster(2027)
            finally:
                pr.REPO, pr.MKT = saved
        self.assertEqual(list(r.index), ["00-1"])
        self.assertIn("falling back", out.getvalue())

    def test_no_literal_season_in_code(self):
        src = (HERE / "position_room.py").read_text()
        code = re.sub(r'"""(.|\n)*?"""', "", src)
        code = "\n".join(l.split("#")[0] for l in code.splitlines())
        self.assertEqual(re.findall(r"\b20\d\d\b", code), [])


if __name__ == "__main__":
    unittest.main()
