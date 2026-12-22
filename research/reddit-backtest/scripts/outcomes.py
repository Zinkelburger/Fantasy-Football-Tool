"""Outcome table: priced players, residual vs price-matched neighbours. Run only after labels are in."""
import json, math, sys, collections
import numpy as np, polars as pl
from common import *
C = REPO / "engine/weekly/cache"
TEAM = {"JAC": "JAX", "LAR": "LA", "WSH": "WAS"}

def stats(y):
    d = pl.read_parquet(C / f"player_stats_{y}.parquet").filter(pl.col("season_type") == "REG")
    g = lambda c: pl.col(c).fill_null(0)
    pts = (g("passing_yards") * .04 + g("passing_tds") * 4 - g("passing_interceptions") * 2 + (g("rushing_yards") + g("receiving_yards")) * .1
           + (g("rushing_tds") + g("receiving_tds") + g("special_teams_tds")) * 6 - g("fumbles_lost_total") * 2
           + (g("passing_2pt_conversions") + g("rushing_2pt_conversions") + g("receiving_2pt_conversions")) * 2)
    return d.with_columns(pts.alias("pts"), (g("carries") + g("targets")).alias("opp"))

def expected(rank, val, k=12):
    """leave-one-out local-linear on log rank, k nearest."""
    x = np.log(np.asarray(rank, float)); v = np.asarray(val, float); out = np.empty(len(x))
    for i in range(len(x)):
        d = np.abs(x - x[i]); d[i] = np.inf; j = np.argsort(d)[:min(k, len(x) - 1)]
        A = np.c_[np.ones(len(j)), x[j] - x[i]]; out[i] = np.linalg.lstsq(A, v[j], rcond=None)[0][0]
    return out

def table(price=None):
    rows = []
    for y in SRC:
        b = price(y) if price else board(y)
        d = stats(y); d = d.with_columns(pl.col("player_display_name").map_elements(key, return_dtype=pl.String).alias("k"))
        last = 12 if y == 2026 else 17
        off = d.filter(pl.col("position").is_in(["QB", "RB", "WR", "TE", "FB", "HB"]))
        # a priced player filed under a defensive position (Travis Hunter, CB) is matched by name
        off = pl.concat([off, d.filter(pl.col("k").is_in(list(set(b) - set(off["k"]))) & (pl.col("opp") > 0))])
        games = {(t, z): n for z in (4, 12, last) for t, n in d.filter(pl.col("week") <= z).group_by("team").agg(pl.col("week").n_unique()).rows()}
        def agg(a, z):
            t = off.filter(pl.col("week").is_between(a, z)).group_by("k").agg(pl.col("pts").sum(), pl.col("opp").sum(), pl.col("week").n_unique().alias("g"))
            return {r["k"]: r for r in t.to_dicts()}
        w4, w12, wl = agg(1, 4), agg(1, 12), agg(1, last)
        z = dict(pts=0, opp=0, g=0)
        for k, (n, p, t, r) in b.items():
            a, c, e = w4.get(k, z), w12.get(k, z), wl.get(k, z)
            tm = TEAM.get(t, t); g4, g12, gl = (games.get((tm, q), h) for q, h in ((4, 4), (12, 11), (last, 16 if last == 17 else 11)))
            rows.append(dict(year=y, key=k, name=n, pos=p, team=tm, rank=r, p12=c["pts"] / g12, p4=a["pts"] / g4, p17=e["pts"] / gl,
                             o12=c["opp"] / g12, o4=a["opp"] / g4, miss4=max(0, g4 - a["g"]), g12=c["g"]))
    d = pl.DataFrame(rows, infer_schema_length=None)
    out = []
    for (y, p), g in d.group_by(["year", "pos"], maintain_order=True):
        for m in ("p12", "p4", "p17", "o12", "o4", "miss4"):
            g = g.with_columns(pl.Series(f"r_{m}", g[m].to_numpy() - expected(g["rank"], g[m])))
        out.append(g)
    d = pl.concat(out); out = []
    for (p,), g in d.group_by(["pos"], maintain_order=True):
        x = np.log(g["rank"].to_numpy())
        for m in ("p12", "p4", "p17", "o12", "o4", "miss4"):
            r = g[f"r_{m}"].to_numpy(); co = np.polyfit(x, np.abs(r), 1)
            s = np.maximum(np.polyval(co, x) * 1.2533, np.abs(r).mean() * .4)
            g = g.with_columns(pl.Series(f"z_{m}", r / s))
        out.append(g)
    return pl.concat(out)
if __name__ == "__main__":
    d = table(); d.write_parquet(LOCAL / "outcomes.parquet")
    print(d.group_by("year").agg(pl.len(), (pl.col("g12") == 0).sum().alias("no games"), pl.col("z_p12").mean().alias("mean z"), pl.col("z_p12").std().alias("sd z")).sort("year"))
    print("no games:", d.filter(pl.col("g12") == 0).select("year", "name", "rank").sort("year", "rank").rows())
