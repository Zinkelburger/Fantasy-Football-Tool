"""Expected points for one coming week, in the file site/live.js reads.

    nice .venv-league-sim/bin/python research/live-win-prob/prep.py --fetch
    nice .venv-league-sim/bin/python research/live-win-prob/means_file.py --season 2026 --week 16

Writes two files with the same shape:
  site/data/live-means.json      own recent points + implied team total. Free to publish.
  cache/live-means.json          the better one: adds expert consensus rank. Stays on
                                 this machine (gitignored), because the ranks are not
                                 ours to republish. live.js on localhost reads it first.

Market props: drop a CSV with columns name,pos,team,stdw,std,half,ppr at
cache/props_<season>_wk<NN>.csv and those players use it, labelled as market
props. Any source this repo may use can fill it; none does today, and the props
have no tested history here.
"""
import argparse
import csv
import json
import re
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl

import means
from prep import FMTS, ranks

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
C = HERE / "cache"
FIX = {"LA": "LAR", "WAS": "WSH", "JAC": "JAX"}
TO_NFLVERSE = {"LAR": "LA", "WSH": "WAS", "JAC": "JAX"}


def key(name, pos, team):
    """Same rule as keyOf() in site/live.js."""
    if pos == "DST":
        return f"{FIX.get(team, team)}|DST"
    n = re.sub(r"[^a-z ]", "", name.lower())
    return re.sub(r" (jr|sr|ii|iii|iv|v)$", "", n).replace(" ", "") + f"|{pos}"


def week_ranks(season, week):
    """{key: rank} and where it came from: the weekly tool's file, else the public archive."""
    f = ROOT / "data" / "weekly" / f"ecr_{season}_wk{week:02d}.csv"
    if f.exists():
        out = {}
        for r in csv.DictReader(open(f)):
            pos = {"DEF": "DST", "D/ST": "DST"}.get(r["pos"], r["pos"])
            if pos in means.POS:
                out[key(r["name"], pos, r["team"])] = int(r["rank_ecr"])
        return out, f"FantasyPros consensus rank ({f.name})"
    r = ranks().filter((pl.col("season") == season) & (pl.col("week") == week))
    return ({key(x["player"], x["pos"], x["fp_team"]): x["rk"] for x in r.iter_rows(named=True)},
            "FantasyPros consensus rank (dynastyprocess archive)") if len(r) else ({}, None)


def table(season, week):
    """One row per active player with a game in the week."""
    before = (pl.col("season") < season) | ((pl.col("season") == season) & (pl.col("week") < week))
    h = pl.read_parquet(C / "history.parquet").filter(before).sort("season", "week")
    last = h.filter(pl.col("season") == season)["week"].max() if len(h.filter(pl.col("season") == season)) else 0
    if last < week - 1:
        print(f"WARNING: results stop at week {last}; run prep.py --fetch")
    own = h.group_by("pid", maintain_order=True).agg(
        pl.len().alias("n_prior"), pl.col("pos").last(), pl.col("team").last(), pl.col("season").last().alias("s"), pl.col("week").last().alias("w"),
        *[pl.col(f"f_{f}").ewm_mean(alpha=.15, adjust=True).last().alias(f"own_{f}") for f in FMTS]).filter(pl.col("s") == season)
    s = pl.read_parquet(C / "schedules.parquet").filter((pl.col("season") == season) & (pl.col("week") == week))
    if not len(s):
        raise SystemExit(f"no schedule for {season} week {week}")
    if s["total_line"].null_count():
        print(f"WARNING: {s['total_line'].null_count()} games have no posted line; their players use an average total")
    t, d = pl.col("total_line") / 2, pl.col("spread_line") / 2
    side = pl.concat([s.select(pl.col("home_team").alias("team"), (t + d).alias("imp"), (t - d).alias("opp_imp")),
                      s.select(pl.col("away_team").alias("team"), (t - d).alias("imp"), (t + d).alias("opp_imp"))])
    names = pl.read_parquet(C / "players.parquet").select(pl.col("gsis_id").alias("pid"), pl.col("display_name").alias("name"),
                                                         pl.col("latest_team").alias("now"))
    own = own.join(names, on="pid", how="left").with_columns(
        pl.when(pl.col("pos") == "DST").then(pl.col("team")).otherwise(pl.coalesce("now", "team")).replace(TO_NFLVERSE).alias("team"),
        pl.coalesce("name", "team").alias("name"))
    return own.join(side, on="team", how="inner")


def build(season, week, opt, rk):
    t = table(season, week)
    keys = [key(r["name"], r["pos"], r["team"]) for r in t.iter_rows(named=True)]
    t = t.with_columns(pl.Series("rk", [rk.get(k) for k in keys], dtype=pl.Int64))
    panel = pl.read_parquet(C / "panel.parquet").filter(pl.col("season").is_in(means.FIT))
    use = np.ones(len(t), bool) if opt == "own+total" else t["rk"].is_not_null().to_numpy()
    use &= t["n_prior"].to_numpy() >= (3 if opt == "own+total" else 1)
    out = {k: {} for k, u in zip(keys, use) if u}
    for f in FMTS:
        m = means.predict(t, means.fit(panel, f, opt), f, opt)
        for k, u, v in zip(keys, use, m):
            if u:
                out[k][f] = round(float(v), 2)
    return dict(sorted(out.items()))


def props(season, week):
    f = C / f"props_{season}_wk{week:02d}.csv"
    if not f.exists():
        return {}
    return {key(r["name"], r["pos"], r["team"]): {x: float(r[x]) for x in FMTS if r.get(x)} for r in csv.DictReader(open(f))}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--season", type=int, required=True)
    ap.add_argument("--week", type=int, required=True)
    a = ap.parse_args()
    rk, src = week_ranks(a.season, a.week)
    pr = props(a.season, a.week)
    jobs = [("own+total", {}, "own recent points and betting total", ROOT / "site" / "data" / "live-means.json")]
    if rk:
        jobs.append(("full", rk, "expert consensus rank, own recent points and betting total", C / "live-means.json"))
    else:
        print(f"no consensus ranks for week {a.week}: only the rank-free file is written")
    for opt, ranks_, label, path in jobs:
        p = build(a.season, a.week, opt, ranks_)
        if pr and opt == "full":
            p.update(pr)
            label = "market props where posted, else " + label
        path.write_text(json.dumps(dict(season=a.season, week=a.week, source=label, built=date.today().isoformat(),
                                        players=p), separators=(",", ":")) + "\n")
        print(f"{path}: {len(p)} players, {label}")


if __name__ == "__main__":
    main()
