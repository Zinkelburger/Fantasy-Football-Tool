"""Historical replay of the webapp's player marks (findings 10/16/17/18),
built by importing engine/league-sim/analysis/findings_marks.py UNCHANGED
and calling its own all_marks(season) for stats seasons 2017-2024, i.e.
draft years 2018-2025. Every input is from the season BEFORE the draft
(stats) or the draft-year roster file (birth dates), so no outcome leaks.
The rules' thresholds were chosen by the owner on 2017-25 data, so the
marks term is in-sample as a RULE CHOICE for those years (stated in report).

f33/f14/f13 marks are band marks; the card prototype gives them 0 points
(RULES.markPts has no 33/14 key; 13 is 0), so they are not exported.

Output: out/marks_hist_full.csv  (year, pid, name, pos, finding, dir)
Run from engine/league-sim with the league-sim venv.
"""
import sys
from pathlib import Path

import pandas as pd

LS = Path(__file__).resolve().parents[2] / "engine" / "league-sim"
sys.path.insert(0, str(LS / "analysis"))
sys.path.insert(0, str(LS / "scripts"))
import findings_marks as fm            # noqa: E402
import next_season_signal as nss       # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "marks_hist_full.csv"


def main():
    adv, opp, inj = nss.load_or_fetch()
    ps = nss.build_player_seasons()
    m = nss.build_merged(ps, adv, opp)
    im = nss.build_injuries(ps, inj)
    rows = []
    for season in range(2017, 2025):
        for mk in fm.all_marks(ps, m, im, adv, season):
            rows.append(dict(year=season + 1, pid=mk.get("pid") or "",
                             name=mk["name"], pos=mk["pos"],
                             finding=mk["finding"], dir=mk["dir"]))
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    print(df.groupby(["year", "finding", "dir"]).size().unstack([1, 2]).fillna(0).astype(int))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
