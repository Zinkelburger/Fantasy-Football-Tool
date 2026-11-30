"""Team D/ST "players" for leagues that start one (config.OWNER_LEAGUE).

No play-by-play is stored locally for 2014-2025, so a D/ST week is the
ESPN standard points-allowed tier from the final score
(data/market/games.csv) plus a flat SACK_TO_CONST for sacks, turnovers
and return scores. That keeps the slot's average and its week-to-week
points-allowed swing; it drops the sack/turnover noise. Good enough for
what the draft backtest needs (who holds a D/ST, and when it was
drafted); not a D/ST model (finding 27 / analysis/dst_model.py is that).

Leak-free draft inputs: a D/ST's draft order and prior_ppg come from the
PREVIOUS season's points; the week-1 implied total of its opponent
(week1_opp_implied) is the closing line, a pregame number.
"""

from functools import lru_cache
from pathlib import Path

from .models import PlayerSeason

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
GAMES = DATA_DIR / "market" / "games.csv"

# ESPN default points-allowed tiers (same table as analysis/dst_model.py).
PA_TIERS = [(0, 0, 5), (1, 6, 4), (7, 13, 3), (14, 17, 1), (18, 21, 0),
            (22, 27, -1), (28, 34, -3), (35, 45, -5), (46, 999, -6)]
SACK_TO_CONST = 6.0
# Relocations: the franchise keeps its D/ST history.
FRANCHISE = {"OAK": "LV", "SD": "LAC", "STL": "LA"}


def pa_points(pa: float) -> int:
    pa = int(pa)
    for lo, hi, pts in PA_TIERS:
        if lo <= pa <= hi:
            return pts
    return 0


@lru_cache(maxsize=None)
def _games():
    import csv
    out = {}
    with open(GAMES, newline="") as f:
        for r in csv.DictReader(f):
            if r["game_type"] != "REG" or not r["home_score"]:
                continue
            out.setdefault(int(r["season"]), []).append(r)
    return out


def season_weeks(year: int) -> dict[str, dict[int, float]]:
    """team -> {week: D/ST points} for one regular season."""
    out: dict[str, dict[int, float]] = {}
    for r in _games().get(year, []):
        w = int(r["week"])
        hs, as_ = float(r["home_score"]), float(r["away_score"])
        out.setdefault(r["home_team"], {})[w] = pa_points(as_) + SACK_TO_CONST
        out.setdefault(r["away_team"], {})[w] = pa_points(hs) + SACK_TO_CONST
    return out


def week1_opp_implied(year: int) -> dict[str, float]:
    """team -> implied points of its week-1 OPPONENT (closing line;
    nflverse spread_line > 0 means the home team is favoured)."""
    out = {}
    for r in _games().get(year, []):
        if int(r["week"]) != 1 or not r["total_line"] or not r["spread_line"]:
            continue
        tot, spr = float(r["total_line"]), float(r["spread_line"])
        home_imp, away_imp = (tot + spr) / 2, (tot - spr) / 2
        out[r["home_team"]] = away_imp
        out[r["away_team"]] = home_imp
    return out


def dst_players(year: int, byes: dict[str, int]) -> list[PlayerSeason]:
    """One D/ST per team, ordered by last season's D/ST points per game."""
    cur = season_weeks(year)
    prev = season_weeks(year - 1)
    prev_ppg = {}
    for t, wk in prev.items():
        prev_ppg[FRANCHISE.get(t, t)] = sum(wk.values()) / max(len(wk), 1)
    mean_prev = sum(prev_ppg.values()) / max(len(prev_ppg), 1)
    out = []
    for t in sorted(cur):
        out.append(PlayerSeason(
            pid=f"dst:{t}", name=f"{t} D/ST", pos="DST", team=t, adp=None,
            adp_sd=3.0, rookie=False, bye=byes.get(t, 0), week_pts=cur[t],
            prior_ppg=prev_ppg.get(FRANCHISE.get(t, t), mean_prev)))
    out.sort(key=lambda p: (-p.prior_ppg, p.team))
    return out
