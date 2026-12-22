"""Rebuild every player's fantasy score at each point of the game clock.

Input: nflverse play-by-play (2020 is only used as history for early 2021),
schedules, snap counts, archived consensus ranks. Output, all in cache/:
  panel.parquet   one row per player-game: ids, pregame inputs, and the score
                  after 0, 300, ... 3600 seconds and at the final whistle, for
                  each scoring format (s_<fmt> list columns, 14 values)

    nice .venv-league-sim/bin/python research/live-win-prob/prep.py [--fetch]
"""
import argparse
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parent
C = HERE / "cache"
WEEKLY = HERE.parents[1] / "engine" / "weekly" / "cache"
NOW = date.today()
SEASONS = list(range(2021, NOW.year + (NOW.month >= 8)))       # the study used 2021 to 2026
CLOCK = list(range(3600, -1, -300))          # seconds left at each checkpoint
FMTS = ["stdw", "std", "half", "ppr"]        # stdw = whole points per 25/10/10 yards
REC = {"stdw": 0.0, "std": 0.0, "half": 0.5, "ppr": 1.0}
# points allowed -> D/ST points: (max allowed, league with steep tiers, ESPN default)
PA_TIERS = [(0, 10, 5), (6, 7, 4), (13, 4, 3), (17, 1, 1), (21, 0, 0), (27, -1, 0),
            (34, -4, -1), (45, -7, -3), (99, -10, -5)]
COLS = ["game_id", "season", "week", "season_type", "home_team", "away_team", "posteam",
        "defteam", "qtr", "game_seconds_remaining", "play_type", "passer_player_id",
        "rusher_player_id", "receiver_player_id", "passing_yards", "rushing_yards",
        "receiving_yards", "pass_touchdown", "rush_touchdown", "complete_pass",
        "interception", "fumble_lost", "fumbled_1_player_id", "fumbled_1_team",
        "two_point_conv_result", "two_point_attempt", "kicker_player_id",
        "field_goal_result", "kick_distance", "extra_point_result", "sack", "safety",
        "punt_blocked", "touchdown", "td_team", "td_player_id", "total_home_score",
        "total_away_score", "home_wp", "vegas_home_wp", "return_touchdown", "play_id",
        "lateral_receiver_player_id", "lateral_receiving_yards",
        "lateral_rusher_player_id", "lateral_rushing_yards"]


def tier(pa, col):
    out = np.zeros(len(pa))
    done = np.zeros(len(pa), bool)
    for hi, own, espn in PA_TIERS:
        m = (~done) & (pa <= hi)
        out[m] = own if col == "own" else espn
        done |= m
    return out


def load(y):
    p = C / f"pbp_{y}.parquet"
    if not p.exists():
        p = WEEKLY / f"pbp_{y}.parquet"
    df = pl.read_parquet(p, columns=COLS).filter(pl.col("season_type") == "REG")
    # checkpoint index of the first snapshot that includes the play: a play is in
    # the snapshot at s seconds left if it started before s, by quarter at breaks
    g = pl.col("game_seconds_remaining")
    k = ((3600 - g) / 300).floor() + 1
    cap = pl.col("qtr") * 3                      # last play of Q1 at 0:00 belongs to Q1
    k = pl.when(pl.col("qtr") > 4).then(13).otherwise(pl.min_horizontal(k, cap)).cast(pl.Int32)
    return df.filter(g.is_not_null() | (pl.col("qtr") > 4)).with_columns(k.alias("k"))


def offence(df):
    """(game, player, k) sums of yards by type, receptions and other points."""
    n = lambda c: pl.col(c).fill_null(0)
    two = (pl.col("two_point_conv_result") == "success").fill_null(False).cast(pl.Float64) * 2
    key = ["game_id", "k"]

    def part(who, team="posteam", **kw):
        base = dict(py=0.0, ry=0.0, cy=0.0, rec=0.0, oth=0.0)
        base.update(kw)
        return (df.filter(pl.col(who).is_not_null())
                .select(*key, pl.col(who).alias("pid"), pl.col(team).alias("team"),
                        *[(v if isinstance(v, pl.Expr) else pl.lit(v)).cast(pl.Float64).alias(c)
                          for c, v in base.items()]))
    off = pl.col("play_type").is_in(["pass", "run", "qb_kneel", "qb_spike"])
    fg = pl.col("field_goal_result")
    kick = (pl.when(fg == "made").then(pl.when(pl.col("kick_distance") >= 50).then(5)
                                       .when(pl.col("kick_distance") >= 40).then(4).otherwise(3))
            .when(fg.is_in(["missed", "blocked"])).then(-1)
            .when(pl.col("extra_point_result") == "good").then(1).otherwise(0))
    ret_td = ((pl.col("touchdown") == 1) & (n("pass_touchdown") == 0) & (n("rush_touchdown") == 0)
              & pl.col("td_player_id").is_not_null()
              & (pl.col("play_type").is_in(["kickoff", "punt"])
                 | (off & (pl.col("td_team") == pl.col("posteam")))))
    parts = [
        part("passer_player_id", py=n("passing_yards"),
             oth=n("pass_touchdown") * 4 - n("interception") * 2 + two),
        part("rusher_player_id", ry=n("rushing_yards"), oth=n("rush_touchdown") * 6 + two),
        part("receiver_player_id", cy=n("receiving_yards"), rec=n("complete_pass"),
             oth=n("pass_touchdown") * 6 * pl.col("lateral_receiver_player_id").is_null() + two),
        part("lateral_receiver_player_id", cy=n("lateral_receiving_yards"), oth=n("pass_touchdown") * 6),
        part("lateral_rusher_player_id", ry=n("lateral_rushing_yards")),
        part("kicker_player_id", oth=kick),
    ]
    fum = df.filter(n("fumble_lost") == 1)
    parts.append(fum.filter(pl.col("fumbled_1_player_id").is_not_null()).select(
        *key, pl.col("fumbled_1_player_id").alias("pid"), pl.col("fumbled_1_team").alias("team"),
        *[pl.lit(0.0).alias(c) for c in ("py", "ry", "cy", "rec")], pl.lit(-2.0).alias("oth")))
    parts.append(df.filter(ret_td).select(
        *key, pl.col("td_player_id").alias("pid"), pl.col("td_team").alias("team"),
        *[pl.lit(0.0).alias(c) for c in ("py", "ry", "cy", "rec")], pl.lit(6.0).alias("oth")))
    return pl.concat(parts).group_by("game_id", "pid", "team", "k").agg(
        pl.col("py", "ry", "cy", "rec", "oth").sum())


def cube(ev, idx, cols, ncol=14):
    """Cumulative sums: rows x 14 checkpoints for each column."""
    out = {}
    r, k = ev[idx].to_numpy(), ev["k"].to_numpy()
    nrow = int(r.max()) + 1
    for c in cols:
        a = np.zeros((nrow, ncol))
        np.add.at(a, (r, np.clip(k, 0, ncol - 1)), ev[c].to_numpy())
        out[c] = np.cumsum(a, axis=1)
    return out


def players(df):
    ev = offence(df)
    ids = ev.group_by("game_id", "pid").agg(pl.col("team").first()).sort("game_id", "pid").with_row_index("r")
    ev = ev.drop("team").join(ids.drop("team"), on=["game_id", "pid"])
    q = cube(ev, "r", ["py", "ry", "cy", "rec", "oth"])
    s = {}
    for f in FMTS:
        if f == "stdw":        # ESPN counts whole 25s and 10s, toward zero when negative
            y = np.trunc(q["py"] / 25 + 1e-9) + np.trunc(q["ry"] / 10 + 1e-9) + np.trunc(q["cy"] / 10 + 1e-9)
        else:
            y = q["py"] / 25 + q["ry"] / 10 + q["cy"] / 10
        s[f] = y + q["oth"] + REC[f] * q["rec"]
    return ids.drop("r"), s


def defences(df):
    n = lambda c: pl.col(c).fill_null(0)
    other = lambda t: pl.when(pl.col(t) == pl.col("home_team")).then(pl.col("away_team")).otherwise(pl.col("home_team"))
    blk = (n("punt_blocked") == 1) | (pl.col("field_goal_result") == "blocked").fill_null(False) \
        | (pl.col("extra_point_result") == "blocked").fill_null(False)
    offtd = (n("pass_touchdown") == 1) | (n("rush_touchdown") == 1)
    dtd = (n("touchdown") == 1) & ~offtd & pl.col("td_team").is_not_null() & (
        (pl.col("td_team") != pl.col("posteam")) | (pl.col("play_type") == "kickoff"))
    e = pl.concat([
        df.filter(pl.col("defteam").is_not_null()).select(
            "game_id", "k", pl.col("defteam").alias("team"),
            (n("sack") + 2 * n("interception") + 2 * n("safety") + 2 * blk.cast(pl.Float64)).cast(pl.Float64).alias("big")),
        df.filter((n("fumble_lost") == 1) & pl.col("fumbled_1_team").is_not_null()).select(
            "game_id", "k", other("fumbled_1_team").alias("team"), pl.lit(2.0).alias("big")),
        df.filter(dtd).select("game_id", "k", pl.col("td_team").alias("team"), pl.lit(6.0).alias("big")),
    ])
    # points the other side's defence scored do not count against this defence
    free = pl.concat([
        df.filter(dtd & (pl.col("td_team") != pl.col("posteam")) & pl.col("play_type").is_in(["pass", "run"]))
        .select("game_id", "k", other("td_team").alias("team"), pl.lit(6.0).alias("free")),
        df.filter(n("safety") == 1).select("game_id", "k", pl.col("posteam").alias("team"), pl.lit(2.0).alias("free"))])
    g = df.group_by("game_id").agg(pl.col("home_team").first(), pl.col("away_team").first())
    ids = pl.concat([g.select("game_id", pl.col("home_team").alias("team"), pl.lit(1).alias("home")),
                     g.select("game_id", pl.col("away_team").alias("team"), pl.lit(0).alias("home"))]
                    ).sort("game_id", "team").with_row_index("r")
    j = lambda x: x.join(ids.select("game_id", "team", "r"), on=["game_id", "team"])
    top = pl.DataFrame({"r": pl.Series([len(ids) - 1], dtype=pl.UInt32), "k": pl.Series([0], dtype=pl.Int32)})
    big = cube(pl.concat([j(e).select("r", "k", "big"), top.with_columns(pl.lit(0.0).alias("big"))]), "r", ["big"])["big"]
    fr = cube(pl.concat([j(free).select("r", "k", "free"), top.with_columns(pl.lit(0.0).alias("free"))]), "r", ["free"])["free"]
    # running score of the opponent
    sc = df.group_by("game_id", "k").agg(pl.col("total_home_score").max().alias("h"), pl.col("total_away_score").max().alias("a"))
    opp = np.zeros((len(ids), 14))
    for home, col in ((1, "a"), (0, "h")):
        t = sc.join(ids.filter(pl.col("home") == home).select("game_id", "r"), on="game_id").drop_nulls()
        opp[t["r"].to_numpy(), t["k"].to_numpy()] = t[col].to_numpy()
    opp = np.maximum.accumulate(opp, axis=1)
    pa = np.maximum(opp - fr, 0)
    s = {f: big + tier(pa.ravel(), "own" if f == "stdw" else "espn").reshape(pa.shape) for f in FMTS}
    return ids.drop("r"), s, opp


def ranks():
    """Consensus rank per player-week from the last archived page before Sunday's games end."""
    r = pl.read_parquet(C / "fpecr.parquet").filter(pl.col("ecr_type") == "wp")
    r = r.with_columns(pl.col("pos").str.replace("DEF", "DST"), pl.col("scrape_date").str.to_date().alias("d"))
    r = r.filter(pl.col("pos").is_in(["QB", "RB", "WR", "TE", "K", "DST"]))
    s = pl.read_parquet(C / "schedules.parquet").filter((pl.col("game_type") == "REG") & (pl.col("week") <= 17))
    wk = s.group_by("season", "week").agg(pl.col("gameday").str.to_date().max().alias("b"))
    out = []
    dates = r["d"].unique().sort()
    for w in wk.iter_rows(named=True):
        # the week's page: on or before the Saturday, no older than the Tuesday
        c = dates.filter((dates <= w["b"] - timedelta(days=1))
                         & (dates >= w["b"] - timedelta(days=6)))
        if len(c) == 0:
            continue
        x = r.filter(pl.col("d") == c.max()).unique(subset=["pos", "id"])
        out.append(x.select(pl.lit(w["season"]).alias("season"), pl.lit(w["week"]).alias("week"), "pos",
                            pl.col("id").cast(pl.Utf8).alias("fp_id"), "player", pl.col("team").alias("fp_team"),
                            "ecr", pl.col("sd").alias("ecr_sd")))
    out = pl.concat(out).with_columns(pl.col("ecr").rank("ordinal").over("season", "week", "pos").alias("rk"))
    ids = (pl.read_parquet(C / "ids.parquet").select(pl.col("fantasypros_id").cast(pl.Utf8).alias("fp_id"),
           pl.col("gsis_id").alias("pid")).drop_nulls().unique("fp_id"))
    fix = {"JAC": "JAX", "LAR": "LA", "WSH": "WAS"}
    out = out.join(ids, on="fp_id", how="left").with_columns(pl.col("fp_team").replace(fix))
    # the id table lags on new kickers: exact name and position, only if one player has them
    clean = lambda c: pl.col(c).str.to_lowercase().str.replace_all(r"[^a-z ]", "").str.replace(r" (jr|sr|ii|iii|iv)$", "")
    nm = (pl.read_parquet(C / "players.parquet").filter(pl.col("last_season") >= 2021)
          .select(clean("display_name").alias("nm"), pl.col("position").alias("pos"), pl.col("gsis_id").alias("pid2"))
          .drop_nulls().unique(["nm", "pos"], keep="none"))
    out = out.with_columns(clean("player").alias("nm")).join(nm, on=["nm", "pos"], how="left")
    out = out.with_columns(pl.coalesce("pid", "pid2").alias("pid")).drop("nm", "pid2")
    return out.with_columns(pl.when(pl.col("pos") == "DST").then(pl.col("fp_team")).otherwise(pl.col("pid")).alias("pid"))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true", help="download first")
    if ap.parse_args(argv).fetch:
        import nflreadpy as nfl
        C.mkdir(exist_ok=True)
        for y in [2020] + SEASONS:          # past seasons once, the current one every time
            if y == SEASONS[-1] or not ((C / f"pbp_{y}.parquet").exists() or (WEEKLY / f"pbp_{y}.parquet").exists()):
                nfl.load_pbp([y]).write_parquet(C / f"pbp_{y}.parquet")
        nfl.load_schedules([2020] + SEASONS).write_parquet(C / "schedules.parquet")
        nfl.load_snap_counts(SEASONS).write_parquet(C / "snaps.parquet")
        nfl.load_ff_playerids().write_parquet(C / "ids.parquet")
        nfl.load_ff_rankings("all").write_parquet(C / "fpecr.parquet")
        nfl.load_players().write_parquet(C / "players.parquet")

    pos = (pl.read_parquet(C / "players.parquet").select(pl.col("gsis_id").alias("pid"), pl.col("position").alias("pos"),
                                                         pl.col("espn_id").cast(pl.Utf8), pl.col("pfr_id"))
           .drop_nulls("pid").unique("pid"))
    pos = pos.with_columns(pl.col("pos").replace({"FB": "RB", "HB": "RB"}))
    frames = []
    for y in [2020] + SEASONS:
        df = load(y)
        ids, s = players(df)
        a = ids.join(pos.select("pid", "pos"), on="pid", how="left")
        a = a.with_columns(*[pl.Series(f"s_{f}", s[f]) for f in FMTS], pl.lit(None).cast(pl.List(pl.Float64)).alias("opp_sc"))
        d, sd, opp = defences(df)
        d = d.select("game_id", pl.col("team").alias("pid"), "team", pl.lit("DST").alias("pos")).with_columns(
            *[pl.Series(f"s_{f}", sd[f]) for f in FMTS], pl.Series("opp_sc", opp))
        L = pl.List(pl.Float64)
        cast = [pl.col(f"s_{f}").cast(L) for f in FMTS] + [pl.col("opp_sc").cast(L)]
        frames.append(pl.concat([a.with_columns(cast), d.with_columns(cast)], how="diagonal"))
        print(y, len(a), len(d), flush=True)
    p = pl.concat(frames).filter(pl.col("pos").is_in(["QB", "RB", "WR", "TE", "K", "DST"]))

    s = pl.read_parquet(C / "schedules.parquet").filter(pl.col("game_type") == "REG")
    side = pl.concat([s.select("game_id", pl.col("home_team").alias("team"), pl.col("away_team").alias("opp"),
                               (pl.col("total_line") / 2 + pl.col("spread_line") / 2).alias("imp"),
                               (pl.col("total_line") / 2 - pl.col("spread_line") / 2).alias("opp_imp"), pl.lit(1).alias("home")),
                      s.select("game_id", pl.col("away_team").alias("team"), pl.col("home_team").alias("opp"),
                               (pl.col("total_line") / 2 - pl.col("spread_line") / 2).alias("imp"),
                               (pl.col("total_line") / 2 + pl.col("spread_line") / 2).alias("opp_imp"), pl.lit(0).alias("home"))])
    games = s.select("game_id", "season", "week", "gameday", "weekday", "gametime", "overtime").join(side, on="game_id")

    # everyone who took a snap, so a zero is a zero and not a missing row
    sn = pl.read_parquet(C / "snaps.parquet").filter((pl.col("offense_snaps") + pl.col("st_snaps")) > 0)
    sn = sn.join(pos.select("pfr_id", "pid", "pos").drop_nulls().unique("pfr_id"), left_on="pfr_player_id", right_on="pfr_id")
    sn = sn.filter(pl.col("pos").is_in(["QB", "RB", "WR", "TE", "K"])).select("game_id", "pid", "team", "pos")
    miss = sn.unique(["game_id", "pid"]).join(p.select("game_id", "pid"), on=["game_id", "pid"], how="anti")
    zero = [0.0] * 14
    miss = miss.with_columns(*[pl.Series(f"s_{f}", [zero] * len(miss)) for f in FMTS])
    p = pl.concat([p, miss.select("game_id", "pid", "team", "pos", *[f"s_{f}" for f in FMTS])], how="diagonal_relaxed")
    p = p.join(games, on=["game_id", "team"], how="inner")

    # own recent points: decayed mean of earlier games, any season, and how many
    p = p.sort("season", "week")
    for f in FMTS:
        fin = pl.col(f"s_{f}").list.last()
        p = p.with_columns(fin.alias(f"f_{f}"))
        p = p.with_columns(pl.col(f"f_{f}").shift(1).ewm_mean(alpha=0.15, adjust=True, ignore_nulls=True).over("pid").alias(f"own_{f}"))
    p = p.with_columns(pl.int_range(pl.len()).over("pid").alias("n_prior"))
    p.select("season", "week", "pid", "pos", "team", *[f"f_{f}" for f in FMTS]).write_parquet(C / "history.parquet")
    p = p.filter((pl.col("season") >= 2021) & (pl.col("week") <= 17))
    p = p.join(ranks().select("season", "week", "pos", "pid", "rk", "ecr", "ecr_sd").drop_nulls("pid").unique(["season", "week", "pid"]),
               on=["season", "week", "pid", "pos"], how="left")
    p.write_parquet(C / "panel.parquet")
    print(p.group_by("season").agg(pl.len(), pl.col("rk").is_not_null().sum().alias("ranked")).sort("season"))


if __name__ == "__main__":
    main()
