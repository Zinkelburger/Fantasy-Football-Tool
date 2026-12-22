"""nflverse loaders with a local parquet cache, plus the free odds feed.

Every function returns a polars DataFrame and writes what it fetched to
engine/weekly/cache/ so the compute steps can run offline. The current
season is refreshed on every call with refresh=True (the default in
build_week.py); past seasons are fetched once.
"""
from __future__ import annotations

import json
from pathlib import Path

import polars as pl

from common import CACHE, TEAMS


def _cached(name: str, loader, refresh: bool) -> pl.DataFrame:
    path = CACHE / f"{name}.parquet"
    if path.exists() and not refresh:
        return pl.read_parquet(path)
    df = loader()
    df.write_parquet(path)
    return df


def pbp(season: int, refresh: bool = False) -> pl.DataFrame:
    import nflreadpy as nfl
    return _cached(f"pbp_{season}", lambda: nfl.load_pbp([season]), refresh)


def player_stats(season: int, refresh: bool = False) -> pl.DataFrame:
    import nflreadpy as nfl
    return _cached(f"player_stats_{season}",
                   lambda: nfl.load_player_stats([season], summary_level="week"),
                   refresh)


def schedules(season: int, refresh: bool = False) -> pl.DataFrame:
    import nflreadpy as nfl
    return _cached(f"schedules_{season}", lambda: nfl.load_schedules([season]),
                   refresh)


def injuries(season: int, refresh: bool = False) -> pl.DataFrame:
    import nflreadpy as nfl
    return _cached(f"injuries_{season}", lambda: nfl.load_injuries([season]),
                   refresh)


def depth_charts(season: int, refresh: bool = False) -> pl.DataFrame:
    import nflreadpy as nfl
    return _cached(f"depth_{season}", lambda: nfl.load_depth_charts([season]),
                   refresh)


def players(refresh: bool = False) -> pl.DataFrame:
    """The id crosswalk: gsis_id <-> espn_id, with position and team."""
    import nflreadpy as nfl
    return _cached("players", lambda: nfl.load_players().select(
        ["gsis_id", "espn_id", "display_name", "position", "latest_team",
         "status"]), refresh)


ODDS_API = "https://api.the-odds-api.com/v4/sports/americanfootball_nfl/odds"


def _team_from_full_name(full: str) -> str | None:
    """'Philadelphia Eagles' -> 'PHI' by nickname, the only part every
    source spells the same way."""
    nick = (full or "").split()[-1].lower() if full else ""
    return next((abbr for abbr, n in TEAMS.items() if n.lower() == nick), None)


def odds_api_lines(api_key: str) -> tuple[list[dict], dict]:
    """Every upcoming game's consensus line from The Odds API: the median
    home spread and total across US books. Two credits per call on the
    free tier, so callers cache it. Errors never include the URL (it
    carries the key). The feed also holds games in progress, with in-play
    lines: callers drop them by kickoff. One row per game:
      {away, home, kickoff, spread_home, total, provider, books}
    spread_home is the home margin (positive = home favoured), matching
    nflverse spread_line, so the same implied-total arithmetic applies.
    """
    import statistics
    import urllib.error
    import urllib.parse
    import urllib.request
    q = urllib.parse.urlencode({"apiKey": api_key, "regions": "us",
                                "markets": "spreads,totals", "oddsFormat": "american"})
    try:
        with urllib.request.urlopen(f"{ODDS_API}?{q}", timeout=30) as r:
            events = json.loads(r.read().decode())
            quota = {"requests_remaining": r.headers.get("x-requests-remaining"),
                     "requests_used": r.headers.get("x-requests-used")}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Odds API HTTP {e.code}") from None
    except Exception as e:  # noqa: BLE001 - never echo the keyed URL
        raise RuntimeError(f"Odds API failed ({type(e).__name__})") from None
    out = []
    for e in events:
        home, away = _team_from_full_name(e.get("home_team")), _team_from_full_name(e.get("away_team"))
        if not home or not away:
            continue
        spreads, totals = [], []
        for b in e.get("bookmakers", []):
            for m in b.get("markets", []):
                if m["key"] == "spreads":
                    pt = next((o.get("point") for o in m["outcomes"] if o["name"] == e["home_team"]), None)
                    if pt is not None:
                        spreads.append(-float(pt))      # home -3.5 -> home margin +3.5
                elif m["key"] == "totals" and m["outcomes"]:
                    if m["outcomes"][0].get("point") is not None:
                        totals.append(float(m["outcomes"][0]["point"]))
        out.append({"away": away, "home": home, "kickoff": e.get("commence_time"),
                    "spread_home": statistics.median(spreads) if spreads else None,
                    "total": statistics.median(totals) if totals else None,
                    "provider": "Odds API median", "books": len(e.get("bookmakers", []))})
    return out, quota


def write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, indent=1, sort_keys=True))
