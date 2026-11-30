"""Shared bits for the weekly engine: paths, season/week detection, team
abbreviations, scoring formats, and the .env loader.

Everything in engine/weekly/ is deterministic given its inputs. Network
fetches are isolated in nfl_data.py, espn_league.py, fantasypros.py and
fftiers.py; the rest is pure computation over what those wrote to disk.
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent                      # repo root
DATA = ROOT / "data" / "weekly"                # committed outputs (site inputs)
CACHE = HERE / "cache"                         # gitignored nflverse cache
MODEL = HERE / "model"                         # fitted coefficients (committed)
DATA.mkdir(parents=True, exist_ok=True)
CACHE.mkdir(parents=True, exist_ok=True)

# The three scoring formats the public site publishes. The family league
# (ESPN "Sumfun League") is standard, whole-point; ESPN projections come
# back in league scoring already, so the league-specific tools use those
# directly and only the opportunity model needs to know the format.
FORMATS = {"std": 0.0, "half": 0.5, "ppr": 1.0}

SKILL = ("QB", "RB", "WR", "TE")

# nflverse abbreviations -> full name, for the site. Rams are "LA" and
# Washington is "WAS" in nflverse; ESPN says LAR / WSH.
TEAMS = {
    "ARI": "Cardinals", "ATL": "Falcons", "BAL": "Ravens", "BUF": "Bills",
    "CAR": "Panthers", "CHI": "Bears", "CIN": "Bengals", "CLE": "Browns",
    "DAL": "Cowboys", "DEN": "Broncos", "DET": "Lions", "GB": "Packers",
    "HOU": "Texans", "IND": "Colts", "JAX": "Jaguars", "KC": "Chiefs",
    "LA": "Rams", "LAC": "Chargers", "LV": "Raiders", "MIA": "Dolphins",
    "MIN": "Vikings", "NE": "Patriots", "NO": "Saints", "NYG": "Giants",
    "NYJ": "Jets", "PHI": "Eagles", "PIT": "Steelers", "SEA": "Seahawks",
    "SF": "49ers", "TB": "Buccaneers", "TEN": "Titans", "WAS": "Commanders",
}
# Anything another source might call a team -> nflverse abbreviation.
TEAM_ALIASES = {"LAR": "LA", "WSH": "WAS", "JAC": "JAX", "OAK": "LV",
                "SD": "LAC", "STL": "LA", "GNB": "GB", "KAN": "KC",
                "NWE": "NE", "NOR": "NO", "SFO": "SF", "TAM": "TB"}

# ESPN proTeamId -> nflverse abbreviation.
ESPN_PRO_TEAMS = {
    1: "ATL", 2: "BUF", 3: "CHI", 4: "CIN", 5: "CLE", 6: "DAL", 7: "DEN",
    8: "DET", 9: "GB", 10: "TEN", 11: "IND", 12: "KC", 13: "LV", 14: "LA",
    15: "MIA", 16: "MIN", 17: "NE", 18: "NO", 19: "NYG", 20: "NYJ",
    21: "PHI", 22: "ARI", 23: "PIT", 24: "LAC", 25: "SF", 26: "SEA",
    27: "TB", 28: "WAS", 29: "CAR", 30: "JAX", 33: "BAL", 34: "HOU",
}
ESPN_POSITIONS = {1: "QB", 2: "RB", 3: "WR", 4: "TE", 5: "K", 16: "DST"}
# ESPN lineup slot ids. Eligibility comes from each player's own
# eligibleSlots list, so this is for labels only.
ESPN_SLOTS = {0: "QB", 1: "TQB", 2: "RB", 3: "RB/WR", 4: "WR", 5: "WR/TE",
              6: "TE", 7: "OP", 16: "DST", 17: "K", 20: "BE", 21: "IR",
              23: "FLEX"}
NON_STARTING_SLOTS = {20, 21}


def norm_team(t: str | None) -> str | None:
    if not t:
        return None
    t = t.upper()
    return TEAM_ALIASES.get(t, t)


def load_env() -> dict:
    """KEY=value lines from engine/weekly/.env, falling back to the
    league-sim .env (same ESPN_* names). Real environment wins."""
    env: dict[str, str] = {}
    for p in (ROOT / "engine" / "league-sim" / ".env", HERE / ".env"):
        if p.exists():
            for line in p.read_text().splitlines():
                line = line.strip()
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip().strip('"').strip("'")
    for k in list(env) + ["ESPN_LEAGUE_ID", "ESPN_TEAM_ID", "ESPN_S2",
                          "ESPN_SWID", "FANTASYPROS_API_KEY", "ODDS_API_KEY",
                          "BSKY_HANDLE", "BSKY_APP_PASSWORD"]:
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


def http_json(url: str, headers: dict | None = None, timeout: int = 30):
    # No browser User-Agent on purpose: ESPN's site API answers 403 to
    # a Mozilla string from a non-browser client but 200 to the plain
    # python-urllib default. Other hosts don't care.
    req = urllib.request.Request(url, headers=dict(headers or {}))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def http_text(url: str, headers: dict | None = None, timeout: int = 30) -> tuple[str, str | None]:
    """Body and Last-Modified, for plain-text feeds. The header is the
    only freshness signal some static buckets give us."""
    req = urllib.request.Request(url, headers=dict(headers or {}))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8-sig"), r.headers.get("Last-Modified")


def nfl_state() -> dict:
    """Current NFL season and week. Sleeper's state endpoint is public,
    tiny, and rolls the week over on Tuesday night like every fantasy
    site does. Cached to disk so an offline build still knows the week.
    """
    path = CACHE / "nfl_state.json"
    try:
        s = http_json("https://api.sleeper.app/v1/state/nfl", timeout=10)
        out = {"season": int(s["season"]), "week": int(s["week"]),
               "season_type": s.get("season_type", "regular"),
               "fetched": now_iso()}
        path.write_text(json.dumps(out))
        return out
    except Exception as e:  # noqa: BLE001 - offline fallback
        if path.exists():
            cached = json.loads(path.read_text())
            now = datetime.now(timezone.utc)
            cal = calendar_season(now)
            if int(cached.get("season", 0)) < cal:
                # A saved state from last season must never pass for this one.
                raise RuntimeError(f"cannot determine NFL week: Sleeper unreachable ({type(e).__name__}) and the "
                                   f"saved state is season {cached.get('season')}, but the calendar is in season "
                                   f"{cal}; pass --season/--week explicitly or retry online") from e
            try:
                age = (now - datetime.fromisoformat(str(cached.get("fetched")).replace("Z", "+00:00"))
                       ).total_seconds() / 3600
            except (TypeError, ValueError):
                age = None
            if in_season(now) and (age is None or age > NFL_STATE_MAX_AGE_H):
                # The week rolls over every Tuesday: an old saved week can be the wrong one.
                raise RuntimeError(f"cannot determine NFL week: Sleeper unreachable ({type(e).__name__}) and the "
                                   f"saved state is {'of unknown age' if age is None else f'{age:.0f} h old'} "
                                   f"(limit {NFL_STATE_MAX_AGE_H} h in season); pass --week explicitly") from e
            return {**cached, "source": "cache", "cache_age_hours": None if age is None else round(age, 1),
                    "note": f"NFL state from the saved cache ({'unknown age' if age is None else f'{age:.0f} h old'}): "
                            "Sleeper was unreachable"}
        raise RuntimeError(f"cannot determine NFL week: {e}") from e


NFL_STATE_MAX_AGE_H = 48     # in season, a saved week older than this is refused


def in_season(now: datetime | None = None) -> bool:
    """September through mid-February: the week number changes every Tuesday."""
    now = now or datetime.now(timezone.utc)
    return now.month >= 9 or now.month == 1 or (now.month == 2 and now.day <= 15)


def calendar_season(now: datetime | None = None) -> int:
    """The NFL season the calendar is in at least: September-December of year Y
    is season Y; January-August still counts as season Y-1 (playoffs, offseason)."""
    now = now or datetime.now(timezone.utc)
    return now.year if now.month >= 9 else now.year - 1


def current_season() -> int:
    """The season every default in engine/weekly uses: the same Sleeper state
    week_status reports (nfl_state). Never a literal year."""
    return int(nfl_state()["season"])


def season_shape_path(season: int) -> Path:
    return CACHE / f"league_season_{season}.json"


def save_season_shape(season: int, settings: dict) -> None:
    """Cache the league's schedule shape whenever league settings are read from
    ESPN (espn_league.League.settings): regular-season length, playoff teams and
    every matchup period's scoring weeks. No names, ids or cookies."""
    periods = {str(k): [int(w) for w in v] for k, v in (settings.get("matchup_periods") or {}).items()}
    out = {"season": season, "saved_at": now_iso(),
           "regular_season_weeks": settings.get("regular_season_weeks"),
           "playoff_teams": settings.get("playoff_teams"),
           "matchup_periods": periods}
    try:
        season_shape_path(season).write_text(json.dumps(out, indent=1))
    except OSError:
        pass


def last_scoring_week(season: int) -> int | None:
    """The league's last scoring week (playoffs included) from the cached settings
    (league_season_<season>.json), or None when no settings were cached for that
    season. One function for every caller (lint, Tuesday digest, the kickoff gate)."""
    try:
        d = json.loads(season_shape_path(season).read_text())
    except (OSError, ValueError):
        return None
    if int(d.get("season") or 0) != int(season):
        return None
    weeks = [int(w) for ws in (d.get("matchup_periods") or {}).values() for w in ws]
    return max(weeks) if weeks else None


def fit_note(fit_seasons, season: int, what: str) -> str | None:
    """'<what> fit through 2025 ...' when the newest fit season is more than one
    behind the season being scored (a 2026 fit scoring 2026 or 2027 is fine;
    a 2025 fit scoring 2027 is not). None when current."""
    if not fit_seasons:
        return f"{what}: fit seasons unknown; refit (engine/weekly/README.md, offseason checklist)"
    newest = max(int(s) for s in fit_seasons)
    if newest < int(season) - 1:
        return (f"{what} fit through {newest}, {int(season) - 1 - newest} season(s) behind the {season} data it "
                "scores; refit before trusting it (engine/weekly/README.md, offseason checklist)")
    return None


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def week_key(season: int, week: int) -> str:
    return f"{season}_wk{week:02d}"
