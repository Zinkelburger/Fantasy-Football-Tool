"""Cache the owner's league lineups and results, 2024 on, as anonymous rows.

Writes cache/league.parquet (gitignored). Teams become numbers local to a week,
no names are read, ESPN's projections are dropped on arrival. Prints counts only.

    nice .venv-league-sim/bin/python research/live-win-prob/fetch_league.py
"""
import sys
import time
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "engine" / "weekly"))
from espn_league import EspnError, League                    # noqa: E402

POS = {1: "QB", 2: "RB", 3: "WR", 4: "TE", 5: "K", 16: "DST"}
BENCH = {20, 21, 24}


def rows_for(season, week, lg):
    d = lg.get(["mMatchupScore", "mRoster", "mSettings"], f"&scoringPeriodId={week}")
    periods = d["settings"]["scheduleSettings"]["matchupPeriods"]
    mine = [int(p) for p, w in periods.items() if w == [week]]
    if len(mine) != 1:
        return []           # two-week matchups are not modelled
    side = {}
    for n, m in enumerate(d["schedule"]):
        if m.get("matchupPeriodId") != mine[0] or "home" not in m or "away" not in m:
            continue
        for h in ("home", "away"):
            by = m[h].get("pointsByScoringPeriod") or {}
            side[m[h]["teamId"]] = (n, h, by.get(str(week), m[h].get("totalPoints")))
    out = []
    for t in d["teams"]:
        if t["id"] not in side:
            continue
        n, h, total = side[t["id"]]
        for e in t.get("roster", {}).get("entries", []):
            if e["lineupSlotId"] in BENCH:
                continue
            p = e["playerPoolEntry"]["player"]
            pts = next((s.get("appliedTotal") for s in p.get("stats", [])
                        if s["statSourceId"] == 0 and s["statSplitTypeId"] == 1
                        and s["scoringPeriodId"] == week), None)
            out.append(dict(season=season, week=week, matchup=n, side=h, team_total=total,
                            espn_id=str(p["id"]), pos=POS.get(p["defaultPositionId"]),
                            espn_team=p.get("proTeamId"), slot=e["lineupSlotId"], pts=pts))
    return out


def main():
    rows = []
    for season in range(2024, 2027):
        try:
            lg = League(season)
            cur = lg.get(["mSettings"]).get("scoringPeriodId", 18)
            last = 17 if season < 2026 else min(17, cur - 1)
            for w in range(1, last + 1):
                rows += rows_for(season, w, lg)
                time.sleep(0.3)
        except EspnError as e:
            print(season, "not readable:", str(e)[:60])
    df = pl.DataFrame(rows, infer_schema_length=None)
    (HERE / "cache").mkdir(exist_ok=True)
    df.write_parquet(HERE / "cache" / "league.parquet")
    print(df.group_by("season").agg(pl.col("week").n_unique().alias("weeks"),
          pl.struct("week", "matchup").n_unique().alias("matchups"), pl.len().alias("starters")).sort("season"))


if __name__ == "__main__":
    main()
