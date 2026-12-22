"""2026 only: this repo's own saved Tuesday lines (read from git history) and the
saved expert D/ST ranks against results. Eight weeks: a description, not a test.

    nice .venv-league-sim/bin/python research/odds-backtests/this_season.py
"""
import io
import subprocess

import pandas as pd

import line_timing as lt

# First weekly build after each week's Monday game (commit, week).
SAVED = (("936d624", 2), ("6681a51", 3), ("591d1a9", 4), ("8a4f2c6", 5), ("4121e21", 6),
         ("f2410fd", 7), ("c5d0d52", 8), ("89b5ac7", 13))


def main():
    built = lt.build()
    for pos, sign, col in (("dst", -1, "imp_opp"), ("k", 1, "imp_own")):
        d = built[pos]["_games"]
        rows = []
        for commit, week in SAVED:
            text = subprocess.run(["git", "show", f"{commit}:data/weekly/lines_2026.csv"], cwd=lt.ROOT,
                                  capture_output=True, text=True, check=True).stdout
            s = pd.read_csv(io.StringIO(text)).query("week == @week")
            s = s.assign(s_saved=sign * s[col] + (lt.DOME * s.dome if pos == "k" else 0))[["team", "s_saved"]]
            w = d[(d.season == 2026) & (d.week == week)].merge(s, on="team")
            row = dict(week=week, n=len(w), saved=lt.spearman(w, "s_saved"), close=lt.spearman(w, "s_close"),
                       expert=float("nan"))
            p = lt.ROOT / f"data/weekly/ecr_2026_wk{week:02d}.csv"
            if pos == "dst" and p.exists():      # the kicker lists carry no team
                e = pd.read_csv(p)
                e = e[e.pos == "DST"].assign(team=lambda x: x.team.map(lt.norm), s_ecr=lambda x: -x.rank_ecr)
                x = w.merge(e[["team", "s_ecr"]], on="team")
                row |= dict(expert=lt.spearman(x, "s_ecr"), n_expert=len(x), line_same=lt.spearman(x, "s_saved"))
            rows.append(row)
        t = pd.DataFrame(rows).round(3)
        print(pos.upper(), t.to_string(index=False), t.mean(numeric_only=True).round(3).to_dict(), sep="\n")


if __name__ == "__main__":
    main()
