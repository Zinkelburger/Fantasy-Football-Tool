#!/usr/bin/env python3
"""Cache public NFL data for levers.py: nflverse 2018-2026 and the dynastyprocess archive of weekly
FantasyPros consensus ranks (third-party: keep it in the cache, do not commit it).
  nice .venv-league-sim/bin/python research/win-plan-2027/fetch_public.py [CACHE_DIR]"""
import sys, urllib.request
from pathlib import Path
import nflreadpy as n, polars as pl
O = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / ".cache/ff-win-plan-2027"); O.mkdir(parents=True, exist_ok=True)
Y = list(range(2018, 2027)); REG = pl.col("season_type") == "REG"; G = pl.col("game_type") == "REG"
n.load_player_stats(Y).filter(REG).select("player_id", "player_display_name", "position", "season", "week", "team", "targets", "fg_att", "pat_att").write_parquet(O / "nfl_week.parquet")
n.load_schedules(Y).filter(G).select("season", "week", "gameday", "home_team", "away_team", "spread_line", "total_line").write_parquet(O / "nfl_games.parquet")
n.load_injuries(Y).select("season", "week", "gsis_id", "report_status").write_parquet(O / "nfl_inj.parquet")
n.load_ff_playerids().select("gsis_id", "espn_id", "fantasypros_id").write_parquet(O / "ids.parquet")
n.load_snap_counts(Y).filter(G).select("season", "week", "player", "offense_snaps").write_parquet(O / "snaps.parquet")
f = O / "fpecr.parquet"
if not f.exists(): urllib.request.urlretrieve("https://github.com/dynastyprocess/data/raw/master/files/db_fpecr.parquet", f)
print("cached in", O)
