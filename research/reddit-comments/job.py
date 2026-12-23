"""R5: does "somebody says he has the job" beat the price, and does it say more than the free depth chart?

    ../../.venv-league-sim/bin/python job.py 2024        # one season; several are pooled

Clean lines only (the reader did not know who it was). Chart = listed first at his position on his team's week 1
depth chart (nflverse; from 2025 its last chart before the opener).
"""
import sys

import numpy as np
import polars as pl

import grade_lines as L
from grade import SAME, slope, line
from units import LOCAL

OPENER = {2025: "2025-09-04", 2026: "2026-09-09"}


def chart(y):
    """{name key: 1 if listed first, else 0} for week 1."""
    f = LOCAL / f"depth_{y}.parquet"
    if not f.exists():
        import nflreadpy
        d = nflreadpy.load_depth_charts(y)
        if "dt" in d.columns:
            if y not in OPENER:
                raise SystemExit(f"{y}: add the date of the opener to OPENER")
            d = d.filter(pl.col("dt") < OPENER[y])
            d = d.filter(pl.col("dt") == pl.col("dt").max().over("team")).filter(pl.col("pos_abb").is_in(["QB", "RB", "WR", "TE"]))
            d = d.select(name="player_name", pos="pos_abb", rank=pl.col("pos_rank").cast(int))
        else:
            d = d.filter((pl.col("week") == 1) & (pl.col("game_type") == "REG") & (pl.col("formation") == "Offense") & pl.col("position").is_in(["QB", "RB", "WR", "TE"]))
            d = d.select(name="full_name", pos="position", rank=pl.col("depth_team").cast(int))
        if d.height < 200:
            raise SystemExit(f"{y}: only {d.height} rows of depth chart")
        d.write_parquet(f)
    out = {}
    for r in pl.read_parquet(f).iter_rows(named=True):
        k = SAME(r["name"])
        out[k] = max(out.get(k, 0), int(r["rank"] == 1))
    return out


def ols(rows, cols):
    """[(slope, lo, hi)] for each column, year-by-position held fixed, errors clustered by player."""
    g = np.array([f"{q['year']}{q['pos']}" for q in rows])
    X = np.c_[np.array([[c(q) for c in cols] for q in rows], float), (g[:, None] == np.unique(g)[None, :]).astype(float)]
    y, k = np.array([q["z"] for q in rows], float), np.array([q["key"] for q in rows])
    inv = np.linalg.pinv(X.T @ X)
    b = inv @ X.T @ y
    names, i = np.unique(k, return_inverse=True)
    S = np.zeros((len(names), X.shape[1]))
    np.add.at(S, i, (y - X @ b)[:, None] * X)
    c = len(names) / (len(names) - 1) * (len(y) - 1) / (len(y) - X.shape[1])
    se = np.sqrt(np.diag(inv @ S.T @ S @ inv) * c)
    return [(b[j], b[j] - 1.96 * se[j], b[j] + 1.96 * se[j]) for j in range(len(cols))]


def main():
    years, what = [int(a) for a in sys.argv[1:] if a.isdigit()], next((a for a in sys.argv[1:] if not a.isdigit()), "lines")
    rows = [r for y in years for r in L.load(y, what != "haiku", what)]    # Haiku cannot know the season: every line counts
    ch = {y: chart(y) for y in years}
    said = L.lean(lambda i: i["type"] == "JOB")
    first = lambda q: ch[q["year"]].get(SAME(q["name"]), 0)  # noqa: E731
    talk = lambda q: np.log1p(sum(i["type"] != "NONE" for i in q["lines"]))  # noqa: E731
    price = lambda q: np.log(q["rank"])  # noqa: E731
    print(f"on the week 1 chart: {sum(SAME(q['name']) in ch[q['year']] for q in rows)} of {len(rows)}")
    for lab, R in (("all", rows), ("drafted after 100", [q for q in rows if q["rank"] > 100])):
        print(lab)
        line("R5 said to have the job", slope(R, said))
        line("listed first on the chart", slope(R, first))
        for name, cols in (("talk and price held fixed", [said, talk, price]), ("chart held fixed: said, chart", [said, first]), ("all held fixed: said, chart", [said, first, talk, price])):
            print(f"  {name:46}" + "; ".join(f"{b:+.2f} ({lo:+.2f}, {hi:+.2f})" for b, lo, hi in ols(R, cols)[:2 if "chart" in name else 1]))
        for a in (1, 0):
            for b in (1, 0):
                z = [q["z"] for q in R if (said(q) > 0) == a and first(q) == b]
                if z:
                    print(f"    {'said    ' if a else 'not said'} {'first on chart    ' if b else 'not first on chart'} beat price {np.mean(np.array(z) > 0):.0%} of {len(z)}")


if __name__ == "__main__":
    main()
