"""Six seasons of drafted players: points against price. `python summer_outcomes.py` writes local/outcomes.parquet."""
import csv
import json
import pathlib
import sys

import numpy as np
import polars as pl

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "research/reddit-backtest/scripts"))
from common import key  # noqa: E402
from outcomes import expected  # noqa: E402

YEARS = range(2021, 2027)
SKILL = ("QB", "RB", "WR", "TE")
LAST = {2026: 15}


def board(y):
    """{key: (name, pos, team, overall price rank)}"""
    if y == 2026:
        rows = [(r["name"], r["pos"], r["team"], float(r["rank"])) for r in csv.DictReader((REPO / "research/season-review-2026/board_draftday_2026-09-06.csv").open(encoding="utf-8-sig"))
                if r["rank"].replace(".", "").isdigit()]
        rows = [r for r in rows if r[3] <= 200]
    else:
        rows = [(r["name"], r["pos"], r["team"], r["adp"]) for r in json.loads((REPO / f"engine/league-sim/data/adp_standard_{y}.json").read_text())]
    return {key(n): (n, p, t, r) for n, p, t, r in rows if p in SKILL}


def stats():
    path = HERE / "local/stats.parquet"
    if not path.exists():
        import nflreadpy as nfl
        nfl.load_player_stats(list(YEARS), summary_level="week").filter(pl.col("season_type") == "REG").write_parquet(path)
    d = pl.read_parquet(path)
    g = lambda c: pl.col(c).fill_null(0)  # noqa: E731
    pts = (g("passing_yards") * .04 + g("passing_tds") * 4 - g("passing_interceptions") * 2 + (g("rushing_yards") + g("receiving_yards")) * .1
           + (g("rushing_tds") + g("receiving_tds") + g("special_teams_tds")) * 6 - g("fumbles_lost_total") * 2
           + (g("passing_2pt_conversions") + g("rushing_2pt_conversions") + g("receiving_2pt_conversions")) * 2)
    return d.with_columns(pts=pts, opp=g("carries") + g("targets"),
                          k=pl.col("player_display_name").map_elements(key, return_dtype=pl.String))


def table():
    s, out = stats(), []
    for y in YEARS:
        d, last = s.filter(pl.col("season") == y), LAST.get(y, 17)
        assert d["week"].max() >= last, (y, d["week"].max())
        rows = []
        for k, (n, p, t, r) in board(y).items():
            m = d.filter((pl.col("k") == k) & (pl.col("position").is_in([*SKILL, "FB"]) | (pl.col("opp") > 0)))
            if m["player_id"].n_unique() > 1:           # two men of one name: the drafted position decides
                m = m.filter(pl.col("position") == p)
            a, e = m.filter(pl.col("week") <= last), m.filter(pl.col("week") <= 4)
            g = a["week"].n_unique()
            rows.append(dict(year=y, key=k, name=n, pos=p, team=t, rank=r, games=g, p=a["pts"].sum() / (last - 1),
                             ppg=a["pts"].sum() / g if g >= 4 else None, o4=e["opp"].sum() / 4, miss4=4 - e["week"].n_unique()))
        out.append(pl.DataFrame(rows, infer_schema_length=None))
    d = pl.concat(out)
    res = []
    for _, g in d.group_by(["year", "pos"], maintain_order=True):
        for m in ("p", "ppg", "o4", "miss4"):
            ok = g[m].is_not_null().to_numpy()
            v = np.full(len(g), np.nan)
            v[ok] = g[m].to_numpy()[ok].astype(float) - expected(g["rank"].to_numpy()[ok], g[m].to_numpy()[ok].astype(float))
            g = g.with_columns(pl.Series(f"r_{m}", v))
        res.append(g)
    d, res = pl.concat(res), []
    for _, g in d.group_by(["pos"], maintain_order=True):   # residuals are bigger for expensive players: scale by price
        x = np.log(g["rank"].to_numpy())
        for m in ("p", "ppg", "o4", "miss4"):
            r = g[f"r_{m}"].to_numpy()
            ok = np.isfinite(r)
            sd = np.maximum(np.polyval(np.polyfit(x[ok], np.abs(r[ok]), 1), x) * 1.2533, np.nanmean(np.abs(r)) * .4)
            g = g.with_columns(pl.Series(f"z_{m}", r / sd))
        res.append(g)
    return pl.concat(res)


if __name__ == "__main__":
    d = table()
    d.write_parquet(HERE / "local/outcomes.parquet")
    print(d.group_by("year").agg(pl.len(), pl.col("z_p").mean().round(3).alias("mean"), pl.col("z_p").std().round(3).alias("sd"),
                                 (pl.col("games") == 0).sum().alias("no games")).sort("year"))
    print(d.filter((pl.col("games") == 0)).select("year", "name", "rank").sort("year", "rank").rows())
