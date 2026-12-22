"""Game-to-game spread of yards and counts, used by engine/weekly/prop_points.py
to turn an over/under line (a median) into a mean.

    nice .venv-league-sim/bin/python research/odds-backtests/prop_shapes.py

Player-seasons with 8+ games, weeks 1-17, 2017-2023. For yards, (sd/mean)^2 = a * mean^b
by least squares on logs. Checked on 2024-2025: if a book posted the true median
of the fitted shape, how far off would the mean be?
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import line_timing as lt

YARDS = {"pass_yds": ("passing_yards", 100, ("QB",)), "rush_yds": ("rushing_yards", 8, ("QB", "RB")),
         "reception_yds": ("receiving_yards", 8, ("RB", "WR", "TE"))}
COUNTS = {"receptions": ("receptions", 1, ("RB", "WR", "TE")), "pass_tds": ("passing_tds", .5, ("QB",)),
          "pass_interceptions": ("passing_interceptions", .3, ("QB",))}


def median_of(mean, a, b):
    """Wilson-Hilferty median of a gamma with this mean and spread."""
    k = 1 / (a * mean ** b)
    return mean * (1 - 1 / (9 * k)) ** 3


def main():
    w = pd.concat([pd.read_parquet(lt.STATS / f"weekly_{y}.parquet") for y in range(2017, 2026)])
    w = w[w.week <= lt.LAST_WEEK]
    out = {}
    for name, (col, floor, pos) in {**YARDS, **COUNTS}.items():
        x = w[w.position.isin(pos)]
        g = x.groupby(["season", "player_id"])[col].agg(["mean", "var", "median", "count"]).reset_index()
        g = g[(g["count"] >= 8) & (g["mean"] >= floor) & (g["var"] > 0)]
        tr, te = g[g.season <= 2023], g[g.season >= 2024]
        if name in YARDS:
            y = np.log(tr["var"] / tr["mean"] ** 2)
            b, a = np.polyfit(np.log(tr["mean"]), y, 1)
            a = float(np.exp(a))          # the typical spread; averaging the logs' spread in overstated the skew
            def gap(f):
                return {"actual": round(float((f["mean"] - f["median"]).mean()), 2),
                        "model": round(float((f["mean"] - median_of(f["mean"], a, b)).mean()), 2)}
            out[name] = {"a": round(a, 3), "b": round(float(b), 3), "player_seasons": len(tr),
                         "test_player_seasons": len(te), "typical_sd": round(float(np.sqrt(tr["var"]).median()), 1),
                         "mean_minus_median_2017_2023": gap(tr), "mean_minus_median_2024_2025": gap(te)}
        else:
            out[name] = {"variance_over_mean": round(float((tr["var"] / tr["mean"]).mean()), 3),
                         "player_seasons": len(tr)}
    print(json.dumps(out, indent=1))
    (Path(__file__).parent / "prop_shapes.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
