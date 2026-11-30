#!/usr/bin/env python3
"""Save pregame forecasts for every open-air regular-season game, all season.

The forecast cache keeps 30 days, so without this there is no record of what
the forecast said when the line closed. Finding 26 measured weather from
observed game-day reports; testing whether the closing total under-prices a
*forecast* needs these snapshots. Fixed-roof games are skipped; retractable
roofs are saved with their roof type. Rows append to
data/weather/forecasts_<season>.csv (committed).

Which games are due is decided from the schedule, not the weekday: each
open-air game gets one forecast in each band before its kickoff (MILESTONES,
hours: <=48, <=24, <=6), whatever week, day or hour it is played. So the
Wednesday and Thursday games, Black Friday, Christmas, Saturday games and the
09:30 ET London games are caught like any Sunday game, and a run that GitHub
starts hours late or skips is made up by the next one.

    .venv-league-sim/bin/python engine/weather/archive.py              # whatever is due now
    .venv-league-sim/bin/python engine/weather/archive.py --dry-run    # list it, fetch nothing
    .venv-league-sim/bin/python engine/weather/archive.py --replay     # 2026 schedule replay

Run by .github/workflows/weather.yml every two hours, September to January.
Exit 1 when games were due and not one forecast could be saved, or a game
within 48 h has no venue in stadiums.json (it would be skipped silently).
"""
from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import weather as W  # noqa: E402

UTC = timezone.utc
OUT = W.ROOT / "data" / "weather"
FIXTURE = W.ROOT / "engine" / "weekly" / "schedule" / "testdata" / "schedule_2026.csv"
MILESTONES = (48.0, 24.0, 6.0)        # hours before kickoff; one row per band
FIELDS = ["season", "week", "game_id", "away", "home", "venue_id", "roof", "kickoff_utc",
          "retrieved_utc", "hours_before_kickoff", "source", "issued", "temp_lo", "temp_hi",
          "wind_max", "gust_max", "precip_pct_max", "precip_in", "flags"]


@dataclass(frozen=True)
class Game:
    season: int
    week: int
    game_id: str
    away: str
    home: str
    kickoff: datetime
    venue_id: str | None
    venue: dict | None

    @property
    def open_air(self) -> bool:
        return bool(self.venue) and self.venue.get("roof") != "fixed"


def games_from_rows(rows) -> list[Game]:
    out = []
    for g in rows:
        if (g.get("game_type") or "REG") != "REG" or not g.get("gameday"):
            continue
        kick = (datetime.fromisoformat(f"{g['gameday']}T{g.get('gametime') or '13:00'}")
                .replace(tzinfo=W.ET).astimezone(UTC))
        v = W.venue_for_game(g.get("stadium_id"), g.get("stadium"), g["home_team"])
        out.append(Game(int(g["season"]), int(g["week"]), g["game_id"], g["away_team"], g["home_team"], kick,
                        v[0] if v else None, v[1] if v else None))
    return sorted(out, key=lambda x: (x.kickoff, x.game_id))


def season_games(season: int) -> list[Game]:
    """Every regular-season game of the season (the cached nflverse schedule)."""
    import nfl_data
    return games_from_rows(nfl_data.schedules(season, refresh=True).to_dicts())


def band(hours_left: float) -> float | None:
    """The milestone band a game is in: the smallest milestone >= hours left."""
    inside = [m for m in MILESTONES if hours_left <= m]
    return min(inside) if inside else None


def due(games: list[Game], now: datetime, saved: dict[str, list[float]]) -> list[tuple[Game, float]]:
    """(game, band) for each open-air game that has not kicked off, is inside a
    band, and has no saved forecast in that band or closer to kickoff.
    `saved` maps game_id to the hours_before_kickoff of rows already saved."""
    out = []
    for g in games:
        if not g.open_air or g.kickoff <= now:
            continue
        left = (g.kickoff - now).total_seconds() / 3600
        b = band(left)
        if b is None:
            continue
        if any(h <= b for h in saved.get(g.game_id, [])):
            continue
        out.append((g, b))
    return out


def saved_hours(season: int) -> dict[str, list[float]]:
    path = OUT / f"forecasts_{season}.csv"
    out: dict[str, list[float]] = {}
    if not path.exists():
        return out
    with path.open(newline="") as f:
        for r in csv.DictReader(f):
            try:
                out.setdefault(r["game_id"], []).append(float(r["hours_before_kickoff"]))
            except (KeyError, ValueError):
                continue
    return out


def forecast_row(g: Game, now: datetime) -> dict | None:
    v, k = g.venue, g.kickoff
    src, issued, hrs = W.hours(v["lat"], v["lon"], k, k + timedelta(hours=W.GAME_HOURS),
                               W.is_us(v["tz"]), refresh=True)
    if not hrs:
        return None
    s = W.summarise(hrs)
    return {
        "season": g.season, "week": g.week, "game_id": g.game_id, "away": g.away, "home": g.home,
        "venue_id": g.venue_id, "roof": v["roof"],
        "kickoff_utc": k.isoformat(timespec="minutes"),
        "retrieved_utc": now.isoformat(timespec="minutes"),
        "hours_before_kickoff": round((k - now).total_seconds() / 3600, 1),
        "source": src.split(";")[0], "issued": issued or "",
        **{f: s[f] for f in ("temp_lo", "temp_hi", "wind_max", "gust_max", "precip_pct_max", "precip_in")},
        "flags": "; ".join(s["flags"]),
    }


def snapshot(season: int, now: datetime | None = None, games: list[Game] | None = None,
             fetch=forecast_row) -> tuple[list[dict], list[tuple[Game, float]], list[str]]:
    """(rows saved, what was due, errors). One venue failing is not fatal."""
    now = now or datetime.now(UTC)
    games = season_games(season) if games is None else games
    todo = due(games, now, saved_hours(season))
    rows, errors = [], []
    for g in games:
        if g.venue is None and now < g.kickoff <= now + timedelta(hours=max(MILESTONES)):
            errors.append(f"{g.away}@{g.home}: no venue in stadiums.json for {g.game_id}; add it")
    for g, _ in todo:
        try:
            r = fetch(g, now)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{g.away}@{g.home}: {type(e).__name__}: {str(e)[:120]}")
            continue
        if r:
            rows.append(r)
        else:
            errors.append(f"{g.away}@{g.home}: no forecast hours")
    return rows, todo, errors


def append(rows: list[dict], season: int) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"forecasts_{season}.csv"
    new = not path.exists()
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        if new:
            w.writeheader()
        w.writerows(rows)
    return path


# ------------------------------------------------------------------ replay
def replay(games: list[Game], start: datetime, end: datetime, every=timedelta(hours=2),
           delay=lambda i: timedelta(0), skip=lambda i: False) -> dict:
    """Simulate the workflow: run i is scheduled at start + i*every, starts
    `delay(i)` late (GitHub queues scheduled runs) or not at all (`skip`).
    Every due forecast succeeds. Returns {game_id: [hours before kickoff]}."""
    saved: dict[str, list[float]] = {}
    i, t, runs = 0, start, 0
    while t <= end:
        if not skip(i):
            now = t + delay(i)
            runs += 1
            for g, _ in due(games, now, saved):
                saved.setdefault(g.game_id, []).append(round((g.kickoff - now).total_seconds() / 3600, 1))
        i += 1
        t = start + i * every
    return {"saved": saved, "runs": runs}


def replay_report(games: list[Game]) -> tuple[int, list[str]]:
    season = games[0].season
    start = datetime(season, 9, 1, 0, 23, tzinfo=UTC)
    end = datetime(season + 1, 1, 31, tzinfo=UTC)
    lines, bad = [], 0
    open_air = [g for g in games if g.open_air]
    scenarios = {
        "on time": {},
        "GitHub delay 0-3 h, every 6th run dropped": {"delay": lambda i: timedelta(minutes=(i * 37) % 181),
                                                      "skip": lambda i: i % 6 == 5},
    }
    for name, kw in scenarios.items():
        r = replay(games, start, end, **kw)
        none = [g.game_id for g in open_air if not r["saved"].get(g.game_id)]
        no24 = [g.game_id for g in open_air if not any(h <= 24 for h in r["saved"].get(g.game_id, []))]
        rows = sum(len(v) for v in r["saved"].values())
        bad += len(none) + len(no24)
        lines.append(f"{name}: {r['runs']} runs, {rows} rows for {len(open_air)} open-air games; "
                     f"{len(none)} games with no forecast, {len(no24)} with none in the last 24 h")
    return bad, lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--season", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--replay", action="store_true", help="replay the 2026 schedule fixture; no network")
    a = ap.parse_args(argv)
    if a.replay:
        with FIXTURE.open(newline="") as f:
            games = games_from_rows(csv.DictReader(f))
        bad, lines = replay_report(games)
        print("\n".join(lines))
        return 1 if bad else 0
    season = a.season or W.current_week()[0]
    now = datetime.now(UTC)
    if a.dry_run:
        for g, b in due(season_games(season), now, saved_hours(season)):
            print(f"due: {g.game_id} (band <= {b:g} h, kickoff {g.kickoff:%Y-%m-%d %H:%MZ})")
        return 0
    rows, todo, errors = snapshot(season, now)
    for e in errors:
        print(e, file=sys.stderr)
    if rows:
        print(f"{len(rows)} forecasts -> {append(rows, season)}")
    elif todo:
        print(f"{len(todo)} games were due and no forecast could be saved", file=sys.stderr)
        return 1
    else:
        print(f"nothing due: no open-air {season} regular-season game is inside a {MILESTONES} h band "
              "without a saved forecast")
    return 1 if any("no venue" in e for e in errors) else 0


if __name__ == "__main__":
    sys.exit(main())
