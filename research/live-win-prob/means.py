"""Pregame mean: expected points for one player's game, from permitted inputs.

Options, compared by leaving one season out inside 2021-2024:
  rank       consensus rank mapped to the points players at that rank scored
  own        the player's own recent points, pulled toward the position
  rank+own   both
  full       both plus the team's implied total (opponent's for a D/ST)
  own+total  own points and implied total: no expert ranks, so it can be published
A fifth input, market props, has a slot in means_file.py and no history to test.

    nice .venv-league-sim/bin/python research/live-win-prob/means.py
"""
from pathlib import Path

import numpy as np
import polars as pl

C = Path(__file__).resolve().parent / "cache"
POS = ["QB", "RB", "WR", "TE", "K", "DST"]
MAXRK = {"QB": 32, "RB": 60, "WR": 75, "TE": 32, "K": 32, "DST": 32}   # deeper ranks count as this one
FIT = [2021, 2022, 2023, 2024]
OPTIONS = ["rank", "own", "rank+own", "full", "own+total"]
N0 = 3.0        # games of position average mixed into a player's own record


def features(p, pos, fmt, opt, base):
    """Design matrix; base is the position's average, used for thin records."""
    rk = np.minimum(p["rk"].fill_null(999).to_numpy().astype(float), MAXRK[pos])
    n = np.minimum(p["n_prior"].to_numpy(), 1 / 0.15)
    own = np.nan_to_num(p[f"own_{fmt}"].to_numpy().astype(float), nan=base)
    own = (n * own + N0 * base) / (n + N0)
    imp = (p["opp_imp"] if pos == "DST" else p["imp"]).fill_null(22.5).to_numpy()
    one, l = np.ones(len(p)), np.log(rk)
    X = {"rank": [one, l, l * l], "own": [one, own], "rank+own": [one, l, l * l, own],
         "full": [one, l, l * l, own, imp], "own+total": [one, own, imp]}[opt]
    return np.column_stack(X)


def fit(p, fmt, opt):
    """{pos: {base, beta, unranked}} by least squares on ranked players who played."""
    out = {}
    for pos in POS:
        d = p.filter((pl.col("pos") == pos) & (pl.col("rk") <= MAXRK[pos]))
        y = d[f"f_{fmt}"].to_numpy()
        base = float(y.mean())
        beta, *_ = np.linalg.lstsq(features(d, pos, fmt, opt, base), y, rcond=None)
        u = p.filter((pl.col("pos") == pos) & (pl.col("rk").is_null() | (pl.col("rk") > MAXRK[pos])))
        out[pos] = dict(base=base, beta=[float(b) for b in beta],
                        unranked=float(u[f"f_{fmt}"].mean()) if len(u) else 0.0)
    return out


def predict(p, par, fmt, opt):
    """Expected points for every row; unranked players get the unranked average."""
    m = np.full(len(p), np.nan)
    for pos in POS:
        i = np.flatnonzero((p["pos"] == pos).to_numpy())
        if len(i):
            d = p[i]
            v = features(d, pos, fmt, opt, par[pos]["base"]) @ np.array(par[pos]["beta"])
            thin = d["n_prior"].to_numpy() < 3 if opt in ("own", "own+total") else d["rk"].is_null().to_numpy()
            v = np.where(thin, par[pos]["unranked"], v)
            m[i] = v if pos == "DST" else np.maximum(v, 0.2)
    return m


def main():
    p = pl.read_parquet(C / "panel.parquet")
    top = {"QB": 20, "RB": 40, "WR": 45, "TE": 18, "K": 18, "DST": 18}
    for fmt in ("stdw", "std", "half", "ppr"):
        print(f"\n{fmt}: held-out RMSE on startable ranks, each 2021-24 season left out in turn")
        print("pos " + "".join(f"{o:>10}" for o in OPTIONS) + "   n     slope of actual on predicted (full)")
        sse = {o: 0.0 for o in OPTIONS}
        n = 0
        for pos in POS:
            row, sl = [], None
            for o in OPTIONS:
                pr, ac = [], []
                for y in FIT:
                    te = p.filter((pl.col("season") == y) & (pl.col("pos") == pos) & (pl.col("rk") <= top[pos]))
                    pr.append(predict(te, fit(p.filter(pl.col("season").is_in(FIT) & (pl.col("season") != y)), fmt, o), fmt, o))
                    ac.append(te[f"f_{fmt}"].to_numpy())
                pr, ac = np.concatenate(pr), np.concatenate(ac)
                sse[o] += float(((pr - ac) ** 2).sum())
                row.append(np.sqrt(((pr - ac) ** 2).mean()))
                if o == "full":
                    sl = np.polyfit(pr, ac, 1)[0]
            n += len(ac)
            print(f"{pos:4}" + "".join(f"{v:10.3f}" for v in row) + f"{len(ac):6}   {sl:.2f}")
        print("all " + "".join(f"{np.sqrt(sse[o] / n):10.3f}" for o in OPTIONS))


if __name__ == "__main__":
    main()
