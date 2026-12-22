"""Tuesday lines, Sunday lines and early forecasts for D/ST and kickers.

Design: PREREGISTRATION.md. Results: line_timing.json and README.md.
Run from the repo root (about a minute):
    nice .venv-league-sim/bin/python research/odds-backtests/line_timing.py

Inputs sit in the gitignored engine/weekly/cache/odds-backtests/ (see README.md
for their public addresses). Only aggregates are written here.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "engine" / "weekly"), str(ROOT / "research" / "defense_prediction")]
import future_week_totals as fwt  # noqa: E402  the forecast's own backtest fit
import team_strength as ts  # noqa: E402

IN = ROOT / "engine/weekly/cache/odds-backtests"
STATS = ROOT / "engine/league-sim/data"
SEASONS = range(2013, 2027)
FULL = (2024, 2025, 2026)
LAST_WEEK = 17
POOL_OUT = 12
DOME = 0.7
ALIAS = {**fwt.ALIAS, "LAR": "LA"}
PA_TIERS = [(0, 5), (6, 4), (13, 3), (17, 1), (21, 0), (27, -1), (34, -3), (45, -5), (999, -6)]


def norm(t):
    return ALIAS.get(t, t)


def pa_points(pa):
    return next(p for top, p in PA_TIERS if pa <= top)


# ---------------------------------------------------------------- inputs

def team_games():
    """One row per team-game with every version of its implied totals."""
    g = pd.read_parquet(IN / "games.parquet")
    g = g[(g.game_type == "REG") & g.season.isin(SEASONS) & g.home_score.notna()]
    g = g.assign(home_team=g.home_team.map(norm), away_team=g.away_team.map(norm))
    n = pd.read_csv(IN / "nfelo_games.csv")
    k = n.game_id.str.split("_", expand=True)
    n = n.assign(season=k[0].astype(int), week=k[1].astype(int), away_team=k[2].map(norm),
                 home_team=k[3].map(norm))
    m = g.merge(n, on=["season", "week", "home_team", "away_team"], how="left", validate="1:1",
                suffixes=("", "_n"))
    rows = []
    for r in m.itertuples():
        dome = r.roof in ("dome", "closed")
        open_total = r.total_line_open if r.season in FULL else r.total_line_close
        for home in (True, False):
            s = 1 if home else -1          # nfelo's line is negative for a home favourite
            row = dict(season=r.season, week=r.week, dome=dome, home=home,
                       team=r.home_team if home else r.away_team,
                       opp=r.away_team if home else r.home_team,
                       pa=r.away_score if home else r.home_score)
            for name, spread, total in (("close", r.home_line_close, r.total_line_close),
                                        ("tue", r.home_line_open, open_total)):
                row[f"own_{name}"] = (total - s * spread) / 2
                row[f"opp_{name}"] = (total + s * spread) / 2
            rows.append(row)
    return pd.DataFrame(rows), m


def dst_points():
    t = pd.concat([pd.read_parquet(IN / f"team_{y}.parquet") for y in (2012, *SEASONS)])
    t = t[t.season_type == "REG"].fillna(0)
    pts = (t.def_sacks + 2 * (t.def_interceptions + t.fumble_recovery_opp + t.def_safeties
                              + t.def_punt_blocks + t.def_pat_blocks + t.def_fg_blocks)
           + 6 * (t.def_tds + t.special_teams_tds))
    return pd.DataFrame({"season": t.season, "week": t.week, "team": t.team.map(norm), "raw": pts})


def kicker_points():
    out = []
    for y in SEASONS:
        w = pd.read_parquet(IN / "k_2026.parquet" if y == 2026 else STATS / f"weekly_{y}.parquet")
        if "season_type" in w:
            w = w[w.season_type == "REG"]
        w = w[w.position == "K"].fillna(0)
        p = (3 * (w.fg_made_0_19 + w.fg_made_20_29 + w.fg_made_30_39) + 4 * w.fg_made_40_49
             + 5 * (w.fg_made_50_59 + w.fg_made_60_) + w.pat_made)
        out.append(pd.DataFrame({"season": y, "week": w.week, "team": w.team.map(norm), "k_pts": p}))
    return pd.concat(out).groupby(["season", "week", "team"], as_index=False).k_pts.sum()


def forecasts(m):
    """{(season, week, home, k): (home, away)} from what was known on the
    Tuesday k weeks before the game's own week."""
    out = {}
    m = m[m.total_line_close.notna()]
    for y, s in m.groupby("season"):
        games = [dict(w=r.week, home=r.home_team, away=r.away_team,
                      imp_h=(r.total_line_close - r.home_line_close) / 2,
                      imp_a=(r.total_line_close + r.home_line_close) / 2, hfa=r.hfa_mod or 0,
                      nh=r.starting_nfelo_home + (r.home_538_qb_adj or 0),
                      na=r.starting_nfelo_away + (r.away_538_qb_adj or 0)) for r in s.itertuples()]
        fits, rating = {}, {}
        for w in range(1, LAST_WEEK + 1):
            if w > 1:
                fits[w] = fwt.fit([g for g in games if g["w"] < w], w - 1)
            rating[w] = dict(rating.get(w - 1, {}))
            for g in games:
                if g["w"] == w:
                    rating[w][g["home"]], rating[w][g["away"]] = g["nh"], g["na"]
        for g in games:
            for k in (1, 2, 3):
                d = g["w"] - k             # the decision week: results through d-1 are known
                if d < 2 or g["w"] > LAST_WEEK:
                    continue
                h, a = fits[d](g["home"], g["away"], 1), fits[d](g["away"], g["home"], 0)
                r = rating[d]
                if g["home"] in r and g["away"] in r:
                    hfa = np.mean([x["hfa"] for x in games if x["w"] < d])
                    margin = (r[g["home"]] - r[g["away"]] + hfa) / ts.ELO_PER_POINT
                    h, a = (h + a + margin) / 2, (h + a - margin) / 2
                out[(y, g["w"], g["home"], k)] = (h, a)
    return out


def rostered(pos, prior):
    """The first 12 at the position in each season's ADP; short lists are
    filled by last season's points per game."""
    out = {}
    for y in SEASONS:
        players = json.loads((IN / f"ffc_{y}.json").read_text())["players"]
        names = [norm(p["team"]) for p in sorted(players, key=lambda p: p["adp"]) if p["position"] == pos]
        names = list(dict.fromkeys(names))[:POOL_OUT]
        fill = prior[prior.season == y - 1].groupby("team").pts.mean().sort_values(ascending=False).index
        out[y] = (names + [t for t in fill if t not in names])[:POOL_OUT]
    return out


# ---------------------------------------------------------------- scoring

def pick(w, col, skip=0, excluded=()):
    """Mean points of the best option by `col` (higher is better), after the
    first `skip` are gone. Exact ties share the average."""
    w = w[~w.team.isin(excluded)].dropna(subset=[col])
    if len(w) <= skip:
        return np.nan
    v = w[col].round(6).to_numpy()
    target = np.sort(v)[::-1][skip]
    return float(w.pts.to_numpy()[v == target].mean())


def gone(w, n):
    """Teams the rivals took: the best n by Tuesday's line."""
    return list(w.sort_values(["s_tue", "team"], ascending=[False, True]).team[:n])


def spearman(w, col):
    x = w.dropna(subset=[col])
    return x[col].rank().corr(x.pts.rank()) if len(x) >= 10 and x[col].nunique() > 1 else np.nan


def week_table(df, out12):
    rows = []
    for (y, wk), w in df.groupby(["season", "week"]):
        free = w[~w.team.isin(out12[y])]
        row = dict(season=y, week=wk)
        for c in ("close", "tue", "f1", "f2", "f3"):
            row[f"rho_{c}"] = spearman(w, f"s_{c}")
            row[f"stream_{c}"] = pick(free, f"s_{c}")
        row["hold"] = w[w.team.isin(out12[y])].pts.mean()
        row["hold_first3"] = w[w.team.isin(out12[y][:3])].pts.mean()
        row["free_average"] = free.pts.mean()
        for n in (1, 3):
            taken = gone(free, n)
            row[f"tue_after{n}"] = pick(free, "s_tue", excluded=taken)
            row[f"sun_after{n}"] = pick(free, "s_close", excluded=taken)
        rows.append(row)
    return pd.DataFrame(rows)


def summary(t, value, seed=0, draws=4000):
    x = t.assign(v=value).dropna(subset=["v"])
    by = x.groupby("season").v
    rng = np.random.default_rng(seed)
    n = len(x)
    boot = sum(rng.choice(v.to_numpy(), (draws, len(v))).sum(1) for _, v in by) / n
    lo, hi = np.percentile(boot, [2.5, 97.5])
    means = by.mean()
    if len(means) >= 10:
        half = 1.96 * (1 + 2.4 / (2 * (len(means) - 1))) * means.std(ddof=1) / np.sqrt(len(means))
        if 2 * half > hi - lo:
            lo, hi = means.mean() - half, means.mean() + half
    mean = float(x.v.mean())
    agree = float((np.sign(means) == np.sign(mean)).mean())
    return {"mean": round(mean, 3), "low": round(float(lo), 3), "high": round(float(hi), 3),
            "weeks": n, "seasons_agree": f"{round(agree * len(means))}/{len(means)}",
            "claimed": bool((lo > 0 or hi < 0) and agree >= 2 / 3),
            "by_season": {int(k): round(float(v), 3) for k, v in means.items()}}


def report(t):
    c = {}
    eras = {"2024-2026 full Tuesday line": t[t.season.isin(FULL)],
            "2013-2023 opening spread, closing total": t[~t.season.isin(FULL)], "2013-2026": t}
    for era, e in eras.items():
        same = e.dropna(subset=["rho_f3"])
        r = {f"rho {k}": summary(e, e[f"rho_{k}"]) for k in ("close", "tue", "f1", "f2", "f3")}
        r["rho close minus tue"] = summary(e, e.rho_close - e.rho_tue)
        for k in ("f1", "f2", "f3"):
            r[f"rho tue minus {k}"] = summary(e, e.rho_tue - e[f"rho_{k}"])
        for k in ("hold", "hold_first3", "free_average", "stream_tue", "stream_close",
                  "stream_f1", "stream_f2", "stream_f3"):
            r[f"points {k}"] = summary(e, e[k])
        r["stream_tue minus hold"] = summary(e, e.stream_tue - e.hold)
        r["stream_tue minus hold_first3"] = summary(e, e.stream_tue - e.hold_first3)
        r["sunday minus tuesday, same pool"] = summary(e, e.stream_close - e.stream_tue)
        for n in (1, 3):
            r[f"sunday after {n} taken minus tuesday first"] = summary(e, e[f"sun_after{n}"] - e.stream_tue)
            r[f"sunday minus tuesday, both after {n} taken"] = summary(e, e[f"sun_after{n}"] - e[f"tue_after{n}"])
        for k in (1, 2, 3):
            r[f"stash {k} wk early minus tuesday first"] = summary(e, e[f"stream_f{k}"] - e.stream_tue)
            r[f"stash {k} wk early minus hold"] = summary(e, e[f"stream_f{k}"] - e.hold)
            for n in (1, 3):
                r[f"stash {k} wk early minus tuesday after {n} taken"] = summary(
                    e, e[f"stream_f{k}"] - e[f"tue_after{n}"])
        r["weeks with a 3-week forecast"] = len(same)
        c[era] = r
    return c


def build():
    tg, merged = team_games()
    dst = dst_points()
    fc = forecasts(merged)
    out = {}
    for pos, code in (("dst", "DEF"), ("k", "PK")):
        if pos == "dst":
            d = tg.merge(dst, on=["season", "week", "team"], how="left", validate="1:1")
            d["pts"] = d.raw + d.pa.map(pa_points)
            prior = pd.concat([d, dst[dst.season == 2012].assign(pts=lambda x: x.raw)])
        else:
            d = tg.merge(kicker_points(), on=["season", "week", "team"], how="left", validate="1:1")
            d["pts"] = d.k_pts               # a team with no kicker row is left out, not zero
            prior = d
        side = "opp" if pos == "dst" else "own"
        sign = -1 if pos == "dst" else 1
        bonus = 0 if pos == "dst" else DOME * d.dome
        for c in ("close", "tue"):
            d[f"s_{c}"] = sign * d[f"{side}_{c}"] + bonus
        for k in (1, 2, 3):
            vals = []
            for r in d.itertuples():
                f = fc.get((r.season, r.week, r.team if r.home else r.opp, k))
                vals.append(np.nan if f is None else f[0 if (side == "own") == r.home else 1])
            d[f"s_f{k}"] = sign * np.array(vals) + bonus
        missing = int(d.pts.isna().sum())
        d = d[(d.week <= LAST_WEEK) & d.pts.notna()]
        t = week_table(d, rostered(code, prior))
        out[pos] = {"team_games": len(d), "team_games_without_points": missing,
                    "results": report(t)}
        out[pos]["_weeks"] = t
        out[pos]["_games"] = d
    return out


def main():
    out = build()
    for pos, o in out.items():
        for era, r in o["results"].items():
            print(f"\n{pos.upper()}  {era}")
            for k, v in r.items():
                if isinstance(v, dict):
                    print(f"  {k:48s}{v['mean']:7.3f}  [{v['low']:6.3f}, {v['high']:6.3f}]"
                          f"  n={v['weeks']:3d}  {v['seasons_agree']}{'  CLAIMED' if v['claimed'] else ''}")
        o.pop("_weeks"), o.pop("_games")
    (Path(__file__).parent / "line_timing.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
