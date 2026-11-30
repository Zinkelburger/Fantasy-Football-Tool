"""Backtest engine/weekly/team_strength.py: implied team totals for weeks without a line.

Run from repo root: .venv-league-sim/bin/python research/defense_prediction/future_week_totals.py
Inputs: nfelo_games.csv (public, cached in engine/weekly/cache/future-week-totals/; --refresh
re-downloads) and the August prior engine/league-sim/data/market/implied_2026.csv.

For each season, target week w and horizon h, fit offence/defence effects on the
closing implied team totals of weeks <= w-h, take nfelo ratings entering week w-h+1
(what a Tuesday snapshot shows), and predict week w's closing implied totals.
Methods: naive (league mean), fit (lines fit alone), fit+nfelo (lines-fit game
total, nfelo margin; the engine's method) and, for 2026, the August season-average
prior. Score: mean absolute error in points per team-game.
"""
import argparse
import csv
import sys
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine" / "weekly"))
import team_strength as ts  # noqa: E402

CACHE = ROOT / "engine/weekly/cache/future-week-totals/nfelo_games.csv"
PRIOR = ROOT / "engine/league-sim/data/market/implied_2026.csv"
ALIAS = {"LAR": "LA", "STL": "LA", "OAK": "LV", "SD": "LAC", "JAC": "JAX", "WSH": "WAS"}
NICK = {"Cardinals": "ARI", "Falcons": "ATL", "Ravens": "BAL", "Bills": "BUF", "Panthers": "CAR",
        "Bears": "CHI", "Bengals": "CIN", "Browns": "CLE", "Cowboys": "DAL", "Broncos": "DEN",
        "Lions": "DET", "Packers": "GB", "Texans": "HOU", "Colts": "IND", "Jaguars": "JAX",
        "Chiefs": "KC", "Raiders": "LV", "Chargers": "LAC", "Rams": "LA", "Dolphins": "MIA",
        "Vikings": "MIN", "Patriots": "NE", "Saints": "NO", "Giants": "NYG", "Jets": "NYJ",
        "Eagles": "PHI", "Steelers": "PIT", "49ers": "SF", "Seahawks": "SEA", "Buccaneers": "TB",
        "Titans": "TEN", "Commanders": "WAS"}
HORIZONS = (1, 2, 3, 4, 6)


def games():
    out = []
    for r in csv.DictReader(CACHE.open()):
        y, w, a, h = r["game_id"].split("_")
        y, w = int(y), int(w)
        if y < 2018 or w > 18:
            continue
        try:
            sp, tot = float(r["home_line_close"]), float(r["total_line_close"])
        except ValueError:
            continue
        out.append({"y": y, "w": w, "home": ALIAS.get(h, h), "away": ALIAS.get(a, a),
                    "imp_h": (tot - sp) / 2, "imp_a": (tot + sp) / 2, "hfa": float(r["hfa_mod"] or 0),
                    "nh": float(r["starting_nfelo_home"]) + float(r["home_538_qb_adj"] or 0),
                    "na": float(r["starting_nfelo_away"]) + float(r["away_538_qb_adj"] or 0)})
    return out


def fit(train, cutoff):
    teams = sorted({g[t] for g in train for t in ("home", "away")})
    ix, n = {t: i for i, t in enumerate(teams)}, len(teams)
    X, y, wt = [], [], []
    for g in train:
        for t, o, home, imp in ((g["home"], g["away"], 1, g["imp_h"]), (g["away"], g["home"], 0, g["imp_a"])):
            x = np.zeros(2 * n + 2)
            x[0], x[1], x[2 + ix[t]], x[2 + n + ix[o]] = 1, home, 1, 1
            X.append(x), y.append(imp), wt.append(0.5 ** ((cutoff - g["w"]) / ts.HALF_LIFE))
    X, y, wt = np.array(X), np.array(y), np.array(wt)
    pen = np.eye(2 * n + 2) * ts.RIDGE
    pen[0, 0] = pen[1, 1] = 1e-6
    b = np.linalg.solve(X.T @ (X * wt[:, None]) + pen, X.T @ (wt * y))
    return lambda t, o, home: b[0] + b[1] * home + (b[2 + ix[t]] if t in ix else 0) + (b[2 + n + ix[o]] if o in ix else 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    if ap.parse_args().refresh or not CACHE.exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(ts.GAMES_URL, CACHE)
    prior = {NICK[r["team"].split()[-1]]: (float(r["imp_ppg"]), float(r["imp_opp_ppg"]))
             for r in csv.DictReader(PRIOR.open())}
    rows, err = games(), {}
    for y in sorted({g["y"] for g in rows}):
        season = [g for g in rows if g["y"] == y]
        for w in range(2, 19):
            target = [g for g in season if g["w"] == w]
            for h in HORIZONS:
                cut = w - h
                if not target or cut < 1:
                    continue
                f = fit([g for g in season if g["w"] <= cut], cut)
                rating = {}
                for g in season:
                    if g["w"] == cut + 1:
                        rating[g["home"]], rating[g["away"]] = g["nh"], g["na"]
                hfa = np.mean([g["hfa"] for g in season if g["w"] <= cut + 1])
                for g in target:
                    ph, pa = f(g["home"], g["away"], 1), f(g["away"], g["home"], 0)
                    m = {"naive": ((ph + pa) / 2, (ph + pa) / 2), "fit": (ph, pa)}
                    if g["home"] in rating and g["away"] in rating:
                        margin = (rating[g["home"]] - rating[g["away"]] + hfa) / ts.ELO_PER_POINT
                        m["fit+nfelo"] = ((ph + pa + margin) / 2, (ph + pa - margin) / 2)
                    if y == 2026:
                        p = prior
                        m["august prior"] = ((p[g["home"]][0] + p[g["away"]][1]) / 2,
                                             (p[g["away"]][0] + p[g["home"]][1]) / 2)
                    era = "2026" if y == 2026 else "2018-2025"
                    for k, (a, b) in m.items():
                        err.setdefault((era, h, k), []).extend([abs(a - g["imp_h"]), abs(b - g["imp_a"])])
    for era in ("2018-2025", "2026"):
        print(f"{era}: MAE vs closing implied team total (points)")
        for h in HORIZONS:
            cells = {k: v for (e, hh, k), v in err.items() if e == era and hh == h}
            if cells:
                n = max(len(v) for v in cells.values())
                print(f"  {h} wk ahead (n={n}): " + " | ".join(f"{k} {np.mean(v):.2f}" for k, v in sorted(cells.items())))


if __name__ == "__main__":
    main()
