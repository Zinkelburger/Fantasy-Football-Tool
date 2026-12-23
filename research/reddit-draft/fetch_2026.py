"""The simulator's inputs for the unfinished 2026 season, kept here so nothing in engine/ can mistake them for a season.

    ../../.venv-league-sim/bin/python fetch_2026.py
"""
import json
import pathlib
import sys

import nflreadpy as nfl
import polars as pl

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "engine/league-sim"))
from simfl import data as D  # noqa: E402

L = HERE / "local"
Y = 2026


def main():
    sched = nfl.load_schedules([Y])
    st = D.season_status(Y, sched)
    reg = sched.filter(pl.col("game_type") == "REG")
    full = [w for w in range(1, 19) if reg.filter((pl.col("week") == w) & pl.col("result").is_null()).height == 0]
    last = max(w for w in full if set(range(1, w + 1)) <= set(full))
    d = nfl.load_player_stats([Y]).filter((pl.col("season_type") == "REG") & (pl.col("week") <= last))
    touch = sum(pl.col(c).fill_null(0) for c in ("carries", "targets", "attempts", "receptions"))
    d = d.filter(pl.col("position").is_in(list(D.POSITIONS)) | (touch > 0)).select([c for c in D.KEEP_COLS if c in d.columns])
    d.write_parquet(L / "weekly_2026.parquet")
    teams = set(reg["home_team"])
    byes = {t: next(w for w in range(1, 19) if reg.filter((pl.col("week") == w) & ((pl.col("home_team") == t) | (pl.col("away_team") == t))).height == 0) for t in teams}
    (L / "byes_2026.json").write_text(json.dumps(byes))
    nfl.load_injuries([Y]).write_parquet(L / "injuries_2026.parquet")
    nfl.load_ff_opportunity([Y]).write_parquet(L / "opportunity_2026.parquet")
    sched.write_parquet(L / "games_2026.parquet")
    adp = D._fetch_ffc(Y, "standard")
    (L / "ffc_2026.json").write_text(json.dumps(adp, indent=1))
    print(st, "| weeks used 1 -", last, "| stats weeks", sorted(d["week"].unique()), "| rows", d.height, "| byes", len(byes), "| FFC", len(adp), adp[:3])


main()
