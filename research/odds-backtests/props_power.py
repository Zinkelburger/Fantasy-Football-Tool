"""How much data a "preseason props beat ADP" test needs.

    nice .venv-league-sim/bin/python research/odds-backtests/props_power.py

No prop lines are used: there is no legitimately available multi-season set.
The noise is measured on real drafts: season points against ADP, 2013-2025,
standard scoring. Last season's points stand in for "a second signal" to see how
much such a signal's value moves between seasons. The test being sized is the
partial rank correlation of a second signal with season points, given ADP,
within position, pooled over positions.
"""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

import line_timing as lt

Z = 1.96 + 0.8416          # two-sided 5%, 80% power
POS = ("QB", "RB", "WR", "TE")
PLAYERS = (40, 80, 120)
EFFECTS = (0.05, 0.10, 0.15, 0.20)


def clean(n):
    n = n.lower().replace(".", "").replace("'", "").replace("-", " ")
    return " ".join(w for w in n.split() if w not in ("jr", "sr", "ii", "iii", "iv", "v"))


def season_points(y):
    w = pd.read_parquet(lt.STATS / f"weekly_{y}.parquet").fillna(0)
    w = w[w.week <= lt.LAST_WEEK]
    p = (w.passing_yards / 25 + 4 * w.passing_tds - 2 * w.passing_interceptions
         + (w.rushing_yards + w.receiving_yards) / 10
         + 6 * (w.rushing_tds + w.receiving_tds + w.special_teams_tds) - 2 * w.fumbles_lost_total
         + 2 * (w.passing_2pt_conversions + w.rushing_2pt_conversions + w.receiving_2pt_conversions))
    return w.assign(p=p, key=w.player_display_name.map(clean)).groupby(["key", "position"]).p.sum()


def panel():
    pts = {y: season_points(y) for y in range(2013, 2026)}
    rows = []
    for y in range(2014, 2026):
        for a in json.loads((lt.IN / f"ffc_{y}.json").read_text())["players"]:
            if a["position"] in POS:
                k = (clean(a["name"]), a["position"])
                rows.append(dict(season=y, pos=k[1], adp=a["adp"], pts=pts[y].get(k, 0.0),
                                 last=pts[y - 1].get(k, np.nan)))
    return pd.DataFrame(rows)


def residual(g, col):
    x = np.column_stack([np.ones(len(g)), g.adp.rank()])
    r = g[col].rank().to_numpy()
    return r - x @ np.linalg.lstsq(x, r, rcond=None)[0]


def main():
    d = panel()
    d["log_adp"] = np.log(d.adp)
    sd = {}
    for pos, g in d.groupby("pos"):
        x = np.column_stack([np.ones(len(g)), g.log_adp, g.log_adp ** 2])
        sd[pos] = float((g.pts - x @ np.linalg.lstsq(x, g.pts, rcond=None)[0]).std())
    # Season-to-season movement of a second signal's partial rank correlation.
    v = d.dropna(subset=["last"])
    rs, ns = [], []
    for _, s in v.groupby("season"):
        a, b = [], []
        for _, g in s.groupby("pos"):
            if len(g) >= 8:
                a.append(residual(g, "last") / len(g)), b.append(residual(g, "pts") / len(g))
        a, b = np.concatenate(a), np.concatenate(b)
        rs.append(np.corrcoef(a, b)[0, 1]), ns.append(len(a))
    rs, ns = np.array(rs), np.array(ns)
    sampling = np.mean(1 / (ns - 6))
    tau2 = max(0.0, rs.var(ddof=1) - sampling)
    need = {}
    for r in EFFECTS:
        z = math.atanh(r)
        for n in PLAYERS:
            # variance of the mean over S seasons = (tau2 + 1/(n-6)) / S
            s = (Z / z) ** 2 * (tau2 + 1 / (n - 6))
            need[f"r={r:.2f}, {n} players a season"] = math.ceil(s)
    out = {"drafted_player_seasons": len(d), "seasons": int(d.season.nunique()),
           "players_a_season": round(len(d) / d.season.nunique(), 1),
           "no_stat_line_counted_as_zero": int((d.pts == 0).sum()),
           "points_sd_after_adp": {k: round(x, 1) for k, x in sd.items()},
           "stand_in_partial_r": {"mean": round(float(rs.mean()), 3),
                                  "by_season": [round(float(x), 3) for x in rs],
                                  "season_sd_beyond_sampling": round(math.sqrt(tau2), 3)},
           "seasons_needed_80pct_power": need,
           "pair_win_rate_at_r": {f"{r:.2f}": round(0.5 + math.asin(r) / math.pi, 3) for r in EFFECTS},
           "detectable_r": {f"{s} seasons x {n}": round(math.tanh(Z * math.sqrt((tau2 + 1 / (n - 6)) / s)), 3)
                            for s in (1, 2, 3, 5) for n in PLAYERS}}
    print(json.dumps(out, indent=1))
    (Path(__file__).parent / "props_power.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
