"""Weekly player props from The Odds API: capped, off by default, private.

    python odds_props.py --week 16                     # dry run: prints the cost, no request
    python odds_props.py --week 16 --teams PHI,BUF     # only those teams' games
    python odds_props.py --week 16 --fetch             # spends credits (see below)
    python odds_props.py --week 16 --show              # points from the saved snapshots

A fetch needs all of: ODDS_PROPS_ENABLED=1, ODDS_API_KEY, --fetch, a cost under
--max-credits, room in this month's props budget (ODDS_PROPS_MONTHLY_CREDITS,
default 400 of the free plan's 500), and RESERVE credits left on the key for the
spreads and totals. Cost: one credit per market per game, US books. Credits are
booked in the ledger BEFORE each request, so a crash can only overcount.

Raw replies go to the gitignored cache. The Odds API's terms (docs/ODDS-SOURCES.md)
allow keeping them and publishing numbers derived from them, but not
republishing the feed: never commit them.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import polars as pl

import nfl_data
import prop_points
from common import CACHE, DATA, load_env, nfl_state, norm_team, week_key

BASE = "https://api.the-odds-api.com/v4/sports/americanfootball_nfl"
DIR = CACHE / "odds-props"
STANDARD = ("player_pass_yds", "player_pass_tds", "player_pass_interceptions", "player_rush_yds",
            "player_reception_yds", "player_anytime_td")
RECEPTIONS = "player_receptions"
MONTHLY = 400
RESERVE = 60
MIN_AGE = timedelta(hours=12)      # a newer snapshot of the same game is not bought again


class Refused(RuntimeError):
    """The request was not made; nothing was spent."""


def _get(path: str, key: str, **params) -> tuple[object, dict]:
    url = f"{BASE}/{path}?" + urllib.parse.urlencode({"apiKey": key, **params})
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.loads(r.read().decode()), {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Odds API HTTP {e.code}") from None
    except Exception as e:  # noqa: BLE001 - the URL carries the key: never echo it
        raise RuntimeError(f"Odds API failed ({type(e).__name__})") from None


@contextmanager
def _locked():
    """One fetch at a time on this machine: held from the first check to the last record."""
    DIR.mkdir(parents=True, exist_ok=True)
    with (DIR / "lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def _write(path, obj) -> None:
    """All of the file or none of it."""
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w") as f:
        f.write(json.dumps(obj, indent=1) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _ledger() -> dict[str, dict]:
    """{month: {spent, requests}}. No file means nothing spent; a file that
    cannot be read means unknown, and unknown spending stops a fetch."""
    p = DIR / "ledger.json"
    if not p.exists():
        return {}
    try:
        book = json.loads(p.read_text())
        ok = isinstance(book, dict) and all(
            type(m[k]) is int and m[k] >= 0 for m in book.values() for k in ("spent", "requests"))
    except (OSError, ValueError, KeyError, TypeError):
        ok = False
    if not ok:
        raise Refused(f"the credit ledger {p} cannot be read, so this month's spending is unknown; "
                      "check the account's usage and repair the file")
    return book


def _book(now: datetime, credits: int, requests: int = 0) -> None:
    """Add to this month's spending. Call with the lock held."""
    book = _ledger()
    month = book.setdefault(now.strftime("%Y-%m"), {"spent": 0, "requests": 0})
    month["spent"] += credits
    month["requests"] += requests
    _write(DIR / "ledger.json", book)


def _number(text) -> float | None:
    try:
        n = float(text)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) and n >= 0 else None


def spent_this_month(now: datetime | None = None) -> int:
    return _ledger().get((now or datetime.now(timezone.utc)).strftime("%Y-%m"), {}).get("spent", 0)


def setting(name: str, default: str = "") -> str:
    return os.environ.get(name) or load_env().get(name) or default


def week_games(season: int, week: int, teams: set[str] | None = None) -> set[tuple[str, str]]:
    s = nfl_data.schedules(season).filter((pl.col("game_type") == "REG") & (pl.col("week") == week))
    games = {(norm_team(g["away_team"]), norm_team(g["home_team"])) for g in s.iter_rows(named=True)}
    return {g for g in games if not teams or teams & set(g)}


def snapshots(season: int, week: int) -> dict[tuple[str, str], list[dict]]:
    """Every saved reply per game, newest first: {(away, home): [{retrieved_at, markets, event}]}."""
    out: dict[tuple, list] = {}
    for p in (DIR / week_key(season, week)).glob("*.json"):
        d = json.loads(p.read_text())
        out.setdefault((d["away"], d["home"]), []).append(d)
    for v in out.values():
        v.sort(key=lambda d: d["retrieved_at"], reverse=True)
    return out


def fetch(season: int, week: int, markets=STANDARD, teams: set[str] | None = None, max_credits: int = 100,
          get=_get, now: datetime | None = None) -> dict:
    """Buy each game's markets that have no snapshot under MIN_AGE old. Raises
    Refused before spending anything when a limit would be passed; stops at the
    first failed request. The lock covers every check, request and record."""
    now = now or datetime.now(timezone.utc)
    if setting("ODDS_PROPS_ENABLED") != "1":
        raise Refused("off: set ODDS_PROPS_ENABLED=1 to allow props requests")
    key = setting("ODDS_API_KEY")
    if not key:
        raise Refused("ODDS_API_KEY is not set")
    games = week_games(season, week, teams)
    with _locked():
        return _fetch(season, week, tuple(markets), games, max_credits, get, now, key)


def _fetch(season, week, markets, games, max_credits, get, now, key) -> dict:
    already = spent_this_month(now)                                      # refuses on a bad ledger
    events, head = get("events", key)                                    # free
    have = snapshots(season, week)
    todo, skipped, seen = [], [], set()
    for e in events:
        g = (nfl_data._team_from_full_name(e.get("away_team")), nfl_data._team_from_full_name(e.get("home_team")))
        if g not in games:
            continue
        seen.add(g)
        fresh = {m for d in have.get(g, []) for m in d["markets"]
                 if now - datetime.fromisoformat(d["retrieved_at"]) < MIN_AGE}
        need = [m for m in markets if m not in fresh]
        if datetime.fromisoformat(e["commence_time"].replace("Z", "+00:00")) <= now:
            skipped.append(f"{g[0]}@{g[1]}: already started")
        elif not need:
            skipped.append(f"{g[0]}@{g[1]}: these markets were saved in the last {MIN_AGE}")
        else:
            todo.append((g, e["id"], need))
    cost, budget = sum(len(n) for *_, n in todo), int(setting("ODDS_PROPS_MONTHLY_CREDITS", str(MONTHLY)))
    if todo:
        left = _number(head.get("x-requests-remaining"))
        if left is None:
            raise Refused("the API did not say how many credits are left")
        if cost > max_credits:
            raise Refused(f"{cost} credits is over this run's limit of {max_credits}")
        if left - cost < RESERVE:
            raise Refused(f"{cost} credits would leave under {RESERVE} of the {left:.0f} on the key")
        if already + cost > budget:
            raise Refused(f"{cost} credits would pass this month's props budget ({already} of {budget} used)")
    folder = DIR / week_key(season, week)
    folder.mkdir(parents=True, exist_ok=True)
    spent, saved, error = 0, 0, None
    for (away, home), event_id, need in todo:
        _book(now, len(need))                                            # before the request
        try:
            event, h = get(f"events/{urllib.parse.quote(event_id)}/odds", key, regions="us",
                           markets=",".join(need), oddsFormat="american")
        except RuntimeError as e:
            error = f"stopped at {away}@{home}: {e}"                     # may have been charged: stays booked
            break
        used = _number(h.get("x-requests-last"))
        credits = len(need) if used is None else math.ceil(used)
        stamp = f"{now.strftime('%Y%m%dT%H%M%S')}_{len(have.get((away, home), []))}"
        _write(folder / f"{stamp}_{away}_{home}.json",                   # paid for: saved before anything else
               {"retrieved_at": now.isoformat(timespec="seconds"), "away": away, "home": home, "markets": need,
                "credits": credits, "credits_estimated": used is None, "event": event})
        _book(now, credits - len(need), requests=1)                      # markets not posted are free
        spent += credits
        saved += 1
    return {"saved": saved, "credits": spent, "skipped": skipped, "error": error,
            "games_without_an_event": sorted(f"{a}@{h}" for a, h in games - seen)}


def positions(season: int, names: set[str]) -> dict[str, str]:
    """Positions from this season's usage file; a name held by two positions is left out."""
    from injury_check import norm
    p = DATA / f"opportunity_{season}.csv"
    if not p.exists():
        return {}
    by: dict[str, set] = {}
    for r in pl.read_csv(p, columns=["name", "pos"]).iter_rows(named=True):
        by.setdefault(norm(r["name"]), set()).add(r["pos"])
    return {n: next(iter(by[norm(n)])) for n in names if len(by.get(norm(n), ())) == 1}


def table(season: int, week: int) -> list[dict]:
    """One row per player, each market from its newest snapshot. `retrieved_at` is
    the oldest snapshot used for that game, so a row is never older than it says."""
    events, times = [], {}
    for snaps in snapshots(season, week).values():
        done: set[str] = set()
        for d in snaps:
            take = set(d["markets"]) - done
            if not take:
                continue
            done |= take
            e = d["event"]
            events.append({**e, "bookmakers": [{**b, "markets": [m for m in b.get("markets", []) if m.get("key") in take]}
                                               for b in e.get("bookmakers", [])]})
            times[e.get("id")] = d["retrieved_at"]                       # newest first: the last is the oldest
    pos = positions(season, {r["player"] for r in prop_points.implied(events)})
    return [{**r, "retrieved_at": times.get(r["event_id"])} for r in prop_points.implied(events, pos)]


def main() -> int:
    ap = argparse.ArgumentParser(description="Capped weekly player props (The Odds API).")
    ap.add_argument("--season", type=int)
    ap.add_argument("--week", type=int)
    ap.add_argument("--teams", help="comma-separated: only these teams' games")
    ap.add_argument("--receptions", action="store_true", help="add receptions (half and full PPR)")
    ap.add_argument("--max-credits", type=int, default=100)
    ap.add_argument("--fetch", action="store_true", help="spend credits")
    ap.add_argument("--show", action="store_true", help="points from saved snapshots")
    a = ap.parse_args()
    if a.season is None or a.week is None:
        st = nfl_state()
        a.season, a.week = a.season or st["season"], a.week or st["week"]
    teams = {norm_team(t.strip().upper()) for t in a.teams.split(",")} if a.teams else None
    markets = STANDARD + ((RECEPTIONS,) if a.receptions else ())
    if a.show:
        rows = table(a.season, a.week)
        print(f"{prop_points.LABEL}\n{len(rows)} players, {a.season} week {a.week}")
        for r in rows:
            pts = r["points"]["std"]
            print(f"{r['player']:26s}{r['position'] or '?':3s} "
                  f"{f'{pts:5.1f}' if pts is not None else f'({r['priced_points']:.1f} priced)'}"
                  f"  {'missing: ' + ', '.join(r['missing']) if r['missing'] else ''}  {r['retrieved_at']}")
        return 0
    games = week_games(a.season, a.week, teams)
    budget = int(setting("ODDS_PROPS_MONTHLY_CREDITS", str(MONTHLY)))
    try:
        used = f"{spent_this_month()} of {budget} used"
    except Refused as e:
        used = str(e)
    print(f"{a.season} week {a.week}: {len(games)} games x {len(markets)} markets = at most "
          f"{len(games) * len(markets)} credits. Props budget this month: {used}.")
    if not a.fetch:
        print("Dry run: no request made. Add --fetch to spend.")
        return 0
    try:
        r = fetch(a.season, a.week, markets, teams, a.max_credits)
    except RuntimeError as e:
        print(f"Nothing spent: {e}", file=sys.stderr)
        return 1
    print(json.dumps(r, indent=1))
    return 1 if r["error"] else 0


if __name__ == "__main__":
    sys.exit(main())
