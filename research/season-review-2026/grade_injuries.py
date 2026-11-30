"""Section 4: finding 21, what a final injury designation is worth in 2026.

Finding 21 (2018-2025): Questionable plays 69% (QB 47%, RB 68%, TE 74%,
WR 75%); Doubtful 1%, Out 0.1%. Played-while-Questionable scores 0.83x
his own unlisted-week mean (QB 0.88, RB 0.90, WR 0.80, TE 0.76), against
a healthy-week leave-one-out median of 0.89.

This module repeats `engine/league-sim/analysis/injury_model.py` on 2026:
  - designation: `report_status` of the final game-week report
    (data/weekly/injuries_2026.csv, same rows as the gitignored
    engine/weekly/cache/injuries_2026.parquet)
  - played: the player has an nflverse weekly stats row
    (engine/weekly/cache/player_stats_2026.parquet), joined on gsis_id
  - points: simfl league scoring of that row (same as finding 21)
  - relevance: QB/RB/WR/TE with >=3 games and >=4 ppg in 2026 so far
  - baseline: mean points in unlisted played weeks (>=4 such weeks,
    base >=5)
A cross-check of play rate uses offensive snaps (snaps_2026.parquet).
ESPN's espn_actual is not usable as a played flag: it is 0, not null,
for a player who sat out.
"""
from __future__ import annotations

import statistics as st
import sys

from common import (DATA_WEEKLY, LEAGUE_SIM, WEEKLY_CACHE, MissingData, boot_ci,
                    espn_weekly_points, fci, fmt, norm, table, wilson)

POS = ("QB", "RB", "WR", "TE")
LISTED = ("Questionable", "Doubtful", "Out")
F21_PLAY = {"Questionable": 0.69, "Doubtful": 0.01, "Out": 0.001,
            "QB": 0.47, "RB": 0.68, "WR": 0.75, "TE": 0.74}
F21_RATIO = {"ALL": 0.83, "QB": 0.88, "RB": 0.90, "WR": 0.80, "TE": 0.76}


def load_reports():
    import polars as pl
    csv_f = DATA_WEEKLY / "injuries_2026.csv"
    pq_f = WEEKLY_CACHE / "injuries_2026.parquet"
    if csv_f.exists():
        df = pl.read_csv(csv_f, infer_schema_length=0)
        src = "data/weekly/injuries_2026.csv"
    elif pq_f.exists():
        df = pl.read_parquet(pq_f)
        src = "engine/weekly/cache/injuries_2026.parquet"
    else:
        raise MissingData("data/weekly/injuries_2026.csv and "
                          "engine/weekly/cache/injuries_2026.parquet")
    df = df.with_columns(pl.col("week").cast(pl.Int64))
    return df, src


def load_stats():
    import polars as pl
    f = WEEKLY_CACHE / "player_stats_2026.parquet"
    if not f.exists():
        raise MissingData("engine/weekly/cache/player_stats_2026.parquet")
    sys.path.insert(0, str(LEAGUE_SIM))
    from simfl.config import DEFAULT_SCORING
    from simfl.scoring import add_fantasy_points
    df = pl.read_parquet(f)
    if "season_type" in df.columns:
        df = df.filter(pl.col("season_type") == "REG")
    df = add_fantasy_points(df, DEFAULT_SCORING)
    return df.with_columns(pl.col("week").cast(pl.Int64))


def run(through_week: int):
    import polars as pl
    rep, src = load_reports()
    stats = load_stats()
    rep_weeks = sorted(set(rep["week"].to_list()))
    stat_weeks = sorted(set(stats["week"].to_list()))
    last = min(through_week, max(stat_weeks))
    graded = [w for w in rep_weeks if w <= last and w in stat_weeks]
    ungraded = [w for w in range(1, through_week + 1) if w not in graded]
    wk = (stats.filter(pl.col("position").is_in(POS), pl.col("week") <= last)
          .select("player_id", "player_display_name", "position", "team", "week", "fpts"))
    rel = (wk.group_by("player_id").agg(pl.len().alias("g"), pl.col("fpts").mean().alias("ppg"))
           .filter(pl.col("g") >= 3, pl.col("ppg") >= 4.0).select("player_id"))
    wk = wk.join(rel, on="player_id", how="inner")
    r = (rep.filter(pl.col("week").is_in(graded))
         .select(pl.col("gsis_id").alias("player_id"), "week",
                 pl.col("position").alias("pos_rep"), pl.col("full_name"),
                 "report_status", "team"))
    full = (wk.join(r.drop("team"), on=["player_id", "week"], how="full", coalesce=True)
            .with_columns(pl.coalesce("position", "pos_rep").alias("position"))
            .join(rel, on="player_id", how="inner"))
    full = full.sort("player_id", "week")
    listed = full.filter(pl.col("report_status").is_in(LISTED)).with_columns(
        pl.col("fpts").is_not_null().alias("played"))

    play = {}
    trs = []
    for status in LISTED:
        d = listed.filter(pl.col("report_status") == status)
        n, k = d.height, int(d["played"].sum())
        play[status] = dict(n=n, played=k, rate=k / n if n else None, wilson=wilson(k, n))
        trs.append([status, "all", n, k, f"{fmt(k / n if n else None, pct=True)} "
                    f"{fci(wilson(k, n), pct=True)}", f"{F21_PLAY[status]:.1%}"])
    q = listed.filter(pl.col("report_status") == "Questionable")
    for pos in POS:
        d = q.filter(pl.col("position") == pos)
        n, k = d.height, int(d["played"].sum())
        play[f"Questionable|{pos}"] = dict(n=n, played=k, rate=k / n if n else None,
                                           wilson=wilson(k, n))
        trs.append(["Questionable", pos, n, k, f"{fmt(k / n if n else None, pct=True)} "
                    f"{fci(wilson(k, n), pct=True)}", f"{F21_PLAY[pos]:.0%}"])

    # Cross-checks on the same listed rows: offensive snaps (name + week),
    # and ESPN's espn_actual, which is 0 rather than null for a player
    # who sat, so it cannot mark a did-not-play.
    snaps_f = WEEKLY_CACHE / "snaps_2026.parquet"
    snap_set = None
    if snaps_f.exists():
        sn = (pl.read_parquet(snaps_f, columns=["player", "week", "offense_snaps"])
              .filter(pl.col("offense_snaps") > 0).drop_nulls())
        snap_set = {(norm(n), int(w)) for n, w, _ in sn.iter_rows()}
    espn_pts, _, _ = espn_weekly_points(graded)
    cross, espn_x = {}, {}
    for status in LISTED:
        d = listed.filter(pl.col("report_status") == status)
        n = k = en = ek = 0
        for row in d.iter_rows(named=True):
            nm = row["player_display_name"] or row["full_name"]
            if not nm:
                continue
            if snap_set is not None:
                n += 1
                k += (norm(nm), row["week"]) in snap_set
            wkp = espn_pts.get((norm(nm), row["position"]), {})
            if row["week"] in wkp:
                en += 1
                ek += wkp[row["week"]] is not None
        cross[status] = dict(n=n, played=k, rate=k / n if n else None, wilson=wilson(k, n))
        espn_x[status] = dict(n=en, non_null=ek)

    # Strength: points when played vs own unlisted-week mean
    unl = full.filter(pl.col("fpts").is_not_null(),
                      ~pl.col("report_status").is_in(LISTED).fill_null(False))
    base = (unl.group_by("player_id").agg(pl.col("fpts").mean().alias("base"),
                                          pl.len().alias("nb"))
            .filter(pl.col("nb") >= 4, pl.col("base") >= 5.0))
    ctrl = (unl.join(base, on="player_id", how="inner")
            .with_columns(((pl.col("base") * pl.col("nb") - pl.col("fpts"))
                           / (pl.col("nb") - 1)).alias("loo"))
            .with_columns((pl.col("fpts") / pl.col("loo")).alias("ratio")))
    pq = (full.filter(pl.col("fpts").is_not_null(), pl.col("report_status") == "Questionable")
          .join(base, on="player_id", how="inner")
          .with_columns((pl.col("fpts") / pl.col("base")).alias("ratio"))
          .sort("player_id", "week"))  # polars join/group order is not stable
    strength = {"healthy_control": dict(n=ctrl.height,
                                        median=ctrl["ratio"].median() if ctrl.height else None)}
    srows = []
    for pos in ("ALL",) + POS:
        d = pq if pos == "ALL" else pq.filter(pl.col("position") == pos)
        v = d["ratio"].to_list()
        s = dict(n=len(v), median=st.median(v) if v else None,
                 mean=st.mean(v) if v else None, mean_ci=boot_ci(v, st.mean),
                 median_ci=boot_ci(v, st.median),
                 pooled=(sum(d["fpts"]) / sum(d["base"])) if v else None)
        strength[pos] = s
        srows.append([pos, s["n"], f"{s['median']:.2f}" if v else "n/a",
                      f"{s['mean']:.2f} " + (f"[{s['mean_ci'][0]:.2f}, {s['mean_ci'][1]:.2f}]"
                                             if s["mean_ci"] else "") if v else "n/a",
                      f"{F21_RATIO[pos]:.2f}"])
    md = [f"Weeks graded: {graded} (injury reports from `{src}` cover weeks {rep_weeks}; "
          f"nflverse weekly stats cover weeks {stat_weeks})."
          + (f" Cannot grade weeks {ungraded}: no stats rows and/or no reports for them "
             f"in the local caches." if ungraded else "") + " "
          f"Sample: QB/RB/WR/TE with ≥3 games and ≥4 ppg (simfl standard scoring) in "
          f"weeks 1–{last}, as finding 21."]
    md.append("")
    md.append(table(["Status", "Pos", "n listed", "Played", "Play rate [Wilson]",
                     "Finding 21"], trs))
    if snap_set is not None:
        md.append("\nSnaps cross-check (same listed rows, played = offensive snaps > 0 in "
                  "engine/weekly/cache/snaps_2026.parquet, name + week join): " + "; ".join(
                      f"{s} {c['played']}/{c['n']} {fci(c['wilson'], pct=True)}"
                      for s, c in cross.items()) + ".")
    else:
        md.append("\nSnaps cross-check skipped: engine/weekly/cache/snaps_2026.parquet missing.")
    md.append("ESPN cannot serve as the played flag: it has a non-null espn_actual for "
              + "; ".join(f"{e['non_null']}/{e['n']} {s}" for s, e in espn_x.items())
              + " rows in its pool (a sat-out player scores 0, not null).")
    hc = strength["healthy_control"]
    md.append(f"\n**Strength when a Questionable player plays** (points ÷ his own mean in "
              f"unlisted played weeks; healthy-week leave-one-out control median "
              f"{hc['median']:.2f}, n={hc['n']}; finding 21's control was 0.89)\n"
              if hc["median"] is not None else "\n**Strength**: no healthy baselines.\n")
    md.append(table(["Pos", "n", "Median ratio", "Mean ratio [boot 95%]", "Finding 21 mean"],
                    srows))
    md.append("\nPosition cells under ~20 are anecdotes; the 2026 sample is a fraction of "
              "finding 21's eight seasons.")
    data = dict(report_source=src, weeks_graded=graded, weeks_ungraded=ungraded,
                play=play, snaps_crosscheck=cross, espn_non_null=espn_x,
                strength=strength)
    return "\n".join(md), data
