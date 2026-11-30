"""Kickoff-keyed gate for the in-season lint (run by ff-inseason-gate.timer every 15 min).

    .venv-league-sim/bin/python engine/weekly/schedule/kickoff_gate.py lint [--dry-run]
    .venv-league-sim/bin/python engine/weekly/schedule/kickoff_gate.py tue  [--dry-run]
    .venv-league-sim/bin/python engine/weekly/schedule/kickoff_gate.py replay [--schedule CSV]

`lint` runs `inseason.py <phase> --week N` (the lint's existing entry point,
which logs to the season log and sends the notice) only when ALL hold:

  1. now is inside the fantasy season: the NFL regular season of the schedule
     file up to the league's last scoring week (cached league settings, else
     FF_LAST_SCORING_WEEK in engine/weekly/.env, else 17), first kickoff - 3 h
     .. last kickoff + 4 h. A lint verdict OFF means the same: nothing to do.
     Nothing fires in the off-season, the preseason, week 18 (by default), the
     playoffs or after the season rolls over;
  2. one of the owner's starters (any game, if the roster cannot be read)
     kicks off within the next 3 hours;
  3. that kickoff has no passing lint (PASS or WARN in the season log) since
     max(kickoff - 3 h, the last roster/status change the gate observed).
     A FAIL/UNVERIFIED/ERROR lint is retried after 45 minutes, not every tick.

A "roster/status change" is any change in the starters' slots, the roster's
players or their ESPN injury tags (inactives flip the tag). Official club
reports are re-read by every lint, and every kickoff window gets its own lint,
so a report posted between windows is covered by rule 3 either way.

Before each lint it saves the week's sources locally (weekly_sources: ECR with
a UTC-stamped archive copy, Subvertadown, First Down import), so the
consensus ranks in force at each decision are kept. A failed ECR snapshot
sends an urgent notice; it never blocks the lint.

ESPN is read only when some game is inside the 3-hour window. Off-window
ticks make at most two network calls a day (Sleeper's state, the nflverse
schedule). A failed one backs off: 24 h off season, 1-4 h in season (at most
8 failed calls per endpoint per day).

`tue` runs `inseason.py tue --week W` for the week W that ended before the
scheduled Tuesday 09:00 ET firing (never Sleeper's current week), only up to
the last scoring week, and skips a catch-up more than 12 hours late.
Read-only throughout: nothing here writes to ESPN.
Exit: the lint's code (0-3), 4 when the schedule cannot be read in season,
0 when nothing was due.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
WEEKLY = HERE.parent
REPO = WEEKLY.parent.parent
ET = ZoneInfo("America/New_York")
UTC = timezone.utc
WINDOW = timedelta(hours=3)
SEASON_TAIL = timedelta(hours=4)
RETRY_AFTER = timedelta(minutes=45)
TUE_LOOKBACK = timedelta(days=8)
TUE_MAX_LATE = timedelta(hours=12)   # a catch-up later than this skips the digest
SCHEDULE_MAX_AGE = timedelta(hours=24)
STATE_MAX_AGE = timedelta(hours=24)  # Sleeper season/week, re-read once a day
# A failed network read is never retried every tick. Off season (or after the
# last scoring week) a failure waits 24 h, so it costs no more calls a day than
# a success. In season retries start at 1 h and double up to 4 h: at most 8
# failed calls per endpoint per day.
NET_BACKOFF = timedelta(hours=1)
NET_BACKOFF_CAP = timedelta(hours=4)
OFFSEASON_BACKOFF = timedelta(hours=24)
# ESPN's standard league: a 14-week regular season and three one-week playoff
# rounds, so the last scoring week is NFL week 17. Override with
# FF_LAST_SCORING_WEEK=<n> in engine/weekly/.env.
DEFAULT_LAST_SCORING_WEEK = 17
PASSING = {"PASS", "WARN"}
OFF = "OFF"   # lint: the week is after the league's last scoring week (exit 0) - nothing to do
NON_STARTING_SLOTS = {20, 21}      # ESPN bench, IR (common.NON_STARTING_SLOTS)
GATE_SOURCES = ("ecr", "subvertadown", "firstdown")


# ------------------------------------------------------------------ schedule
@dataclass(frozen=True)
class Game:
    game_id: str
    week: int
    away: str
    home: str
    kickoff: datetime      # aware UTC


def kickoff_utc(gameday: str, gametime: str | None) -> datetime:
    """nflverse gametime is ET wall clock (09:30 London games included)."""
    return (datetime.fromisoformat(f"{gameday}T{gametime or '13:00'}").replace(tzinfo=ET).astimezone(UTC))


def games_from_rows(rows) -> list[Game]:
    """Regular-season games; a malformed row is skipped (and counted on stderr), never raised."""
    out, bad = [], 0
    for r in rows:
        try:
            if (r.get("game_type") or "REG") != "REG" or not r.get("gameday"):
                continue
            out.append(Game(str(r["game_id"]), int(r["week"]), str(r["away_team"]), str(r["home_team"]),
                            kickoff_utc(str(r["gameday"]), r.get("gametime") and str(r["gametime"]))))
        except Exception:  # noqa: BLE001 - one bad row must not stop the gate
            bad += 1
    if bad:
        _warn(f"schedule: skipped {bad} malformed row(s)")
    return sorted(out, key=lambda g: (g.kickoff, g.game_id))


def games_from_csv(path: Path) -> list[Game]:
    with Path(path).open(newline="") as f:
        return games_from_rows(csv.DictReader(f))


# ------------------------------------------------------------------ network, cached
# Off-window ticks must not touch the network: Sleeper's state and the
# nflverse schedule are each re-read at most once a day, and a failed read is
# retried after NET_BACKOFF, not on every 15-minute tick. ESPN is read only
# when a game is inside the 3-hour window.
def cache_dir() -> Path:
    sys.path.insert(0, str(WEEKLY))
    from common import CACHE
    return CACHE


def _net_path() -> Path:
    return cache_dir() / "kickoff_gate_net.json"


def _net_fallback_path() -> Path:
    """Where the back-off record goes when the cache copy cannot be written
    (a directory in its place, mode 000, a read-only cache): the per-user
    runtime dir, else the temp dir. Never inside the repo."""
    import os
    import tempfile
    base = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    tag = hashlib.sha256(str(cache_dir()).encode()).hexdigest()[:10]   # one per cache dir
    return Path(base) / f"ff-kickoff-gate-net-{os.getuid()}-{tag}.json"


def _read_net_file(p: Path) -> tuple[dict, bool]:
    """(records, usable). usable is False when the file is missing or unreadable."""
    try:
        d = json.loads(p.read_text())
    except FileNotFoundError:
        return {}, False
    except Exception:  # noqa: BLE001 - truncated, not JSON, a directory, mode 000
        _warn(f"{p.name} unreadable; treating it as empty")
        return {}, False
    if not isinstance(d, dict):
        _warn(f"{p.name} is not an object; treating it as empty")
        return {}, False
    return {k: v for k, v in d.items() if isinstance(v, dict)}, True


def _net_load() -> dict:
    """The failure/back-off record: {key: {ok_at, failed_at, fails, season}}.
    A fallback copy exists only while the cache copy cannot be written (every
    successful cache write deletes it), so when present it is the newer one and
    wins; otherwise the cache copy. Bad shapes are treated as empty, never raised."""
    fb, usable = _read_net_file(_net_fallback_path())
    if usable:
        return fb
    return _read_net_file(_net_path())[0]


def _net_save(d: dict) -> bool:
    """Write the record to the cache copy, else the fallback copy. False (said once)
    when neither can be written: callers then do not call the network."""
    text = json.dumps(d)
    for p in (_net_path(), _net_fallback_path()):
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        except OSError:
            continue
        if p == _net_path():
            try:
                _net_fallback_path().unlink(missing_ok=True)
            except OSError:
                pass
        else:
            _warn(f"{_net_path().name} cannot be written; keeping the back-off record in {p}")
        return True
    _warn("cannot write the network back-off record anywhere; making no network calls this run")
    return False


_WARNED: set[str] = set()


def _warn(msg: str) -> None:
    """One stderr line per malformed cache per run (a tick reads some files several times)."""
    if msg not in _WARNED:
        _WARNED.add(msg)
        print(msg, file=sys.stderr)


def _ts(v) -> datetime | None:
    """An aware datetime, or None for anything else (missing, malformed, or naive:
    a naive time cannot be compared with an aware one, so it is no evidence)."""
    if not isinstance(v, str) or not v:
        return None
    try:
        t = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


def _int(v) -> int | None:
    """int for an int or a digit string, else None (bools are not weeks; a
    digit string too long to convert is None, not an exception)."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, str) and v.strip().lstrip("-").isdigit():
        try:
            return int(v)
        except (ValueError, OverflowError):
            return None
    return None


MAX_FAILS = 32   # stored failure count is clamped to 0..MAX_FAILS; the back-off is capped long before


def _fails(v) -> int:
    """A stored failure count of any shape, size or sign, as 0..MAX_FAILS."""
    n = _int(v)
    return 0 if n is None else max(0, min(n, MAX_FAILS))


STATE_TRUST = timedelta(hours=36)   # a saved Sleeper state older than this is not evidence


def calendar_season(now: datetime) -> int:
    """The NFL season the calendar says: Jan-Feb belong to the previous year's season."""
    local = now.astimezone(ET)
    return local.year if local.month >= 3 else local.year - 1


def cached_state(now: datetime | None = None, same_season: bool = True) -> dict | None:
    """Sleeper's state as last saved (no network), only while it is evidence:
    fetched within STATE_TRUST of `now` (not in the future) and for the season
    the calendar says. A file without a `fetched` stamp is dated by its mtime.
    Anything else returns None, and callers fall back to the calendar."""
    p = cache_dir() / "nfl_state.json"
    st = load_state_file(p)
    if st is None or now is None:
        return st
    if st["fetched"] is None:                       # unstamped: dated by the file
        try:
            st["fetched"] = datetime.fromtimestamp(p.stat().st_mtime, UTC)
        except OSError:
            return None
    if st["fetched"] > now or now - st["fetched"] > STATE_TRUST:
        return None
    if same_season and st["season"] != calendar_season(now):
        return None
    return st


def load_state_file(p: Path) -> dict | None:
    """nfl_state.json parsed strictly: {season: int, week: int, season_type: str,
    fetched: aware datetime | None}. Anything else is "no state": one stderr
    line, None, never an exception."""
    try:
        raw = json.loads(p.read_text())
    except FileNotFoundError:
        return None
    except Exception:  # noqa: BLE001 - truncated, not JSON, unreadable
        _warn("nfl_state.json unreadable; using the calendar")
        return None
    if not isinstance(raw, dict):
        _warn("nfl_state.json is not an object; using the calendar")
        return None
    season, week, stype = _int(raw.get("season")), _int(raw.get("week")), raw.get("season_type")
    if season is None or not 1990 < season < 2200 or week is None or not 0 <= week <= 25 \
            or (stype is not None and stype not in ("pre", "regular", "post", "off")):
        _warn("nfl_state.json has malformed fields; using the calendar")
        return None
    if raw.get("fetched") is not None and _ts(raw.get("fetched")) is None:
        _warn("nfl_state.json has an unusable fetched time; using the calendar")
        return None
    return {"season": season, "week": week, "season_type": stype, "fetched": _ts(raw.get("fetched"))}


def season_under_way(now: datetime) -> bool:
    """A fantasy week is being played: a fresh saved Sleeper state says regular
    season and a week up to the last scoring week. Without one (none saved,
    older than 36 h, or another season), the calendar: September to December.
    No network."""
    st = cached_state(now)
    if st and st.get("season_type"):
        if st["season_type"] != "regular":
            return False
        last, _ = last_scoring_week(st["season"])
        return st["week"] <= last
    return now.month in (9, 10, 11, 12)


def failure_backoff(now: datetime, fails: int) -> timedelta:
    if not season_under_way(now):
        return OFFSEASON_BACKOFF
    # Cap the exponent before multiplying: 2 ** 35 hours overflows timedelta.
    steps = min(max(_fails(fails) - 1, 0), 8)
    return min(NET_BACKOFF * (2 ** steps), NET_BACKOFF_CAP)


def net_due(key: str, now: datetime, max_age: timedelta, ok_hint: datetime | None = None) -> bool:
    """True when `key` was not refreshed within max_age and is not inside the
    back-off after a failure (failure_backoff: 24 h off season, 1-4 h in season)."""
    rec = _net_load().get(key) or {}
    # A time after `now` (a --now test run, a clock change) is ignored, not trusted.
    oks = [t for t in (_ts(rec.get("ok_at")), ok_hint) if t and t <= now]
    if oks and now - max(oks) < max_age:
        return False
    failed = _ts(rec.get("failed_at"))
    if failed and failed <= now and (not oks or failed > max(oks)):
        return now - failed >= failure_backoff(now, max(_fails(rec.get("fails")), 1))
    return True


def net_mark(key: str, now: datetime, ok: bool, **extra) -> bool:
    """Record a success or a failure. Returns False when it could not be written."""
    d = _net_load()
    rec = d.setdefault(key, {})
    rec["ok_at" if ok else "failed_at"] = now.isoformat()
    rec["fails"] = 0 if ok else min(_fails(rec.get("fails")) + 1, MAX_FAILS)
    rec.update(extra)
    return _net_save(d)


def net_begin(key: str, now: datetime) -> bool:
    """Record the attempt as a failure BEFORE calling (a success then resets it), so
    a crash or kill mid-call still backs off. False: the attempt cannot be recorded,
    so the caller must not call (fail closed: never more calls than the cap)."""
    return net_mark(key, now, False)


def fetch_nfl_state() -> dict:
    """Network: Sleeper's state, saved where common.nfl_state() keeps it. Raises on failure
    (common.nfl_state() falls back silently, which would hide a dead endpoint)."""
    sys.path.insert(0, str(WEEKLY))
    from common import http_json, now_iso
    st = http_json("https://api.sleeper.app/v1/state/nfl", timeout=10)
    out = {"season": int(st["season"]), "week": int(st["week"]),
           "season_type": st.get("season_type", "regular"), "fetched": now_iso()}
    (cache_dir() / "nfl_state.json").write_text(json.dumps(out))
    return out


def current_season(now: datetime) -> int:
    """Season from Sleeper, read at most once a day (cached state otherwise)."""
    cached = load_state_file(cache_dir() / "nfl_state.json")
    if net_due("state", now, STATE_MAX_AGE, ok_hint=(cached or {}).get("fetched")) and net_begin("state", now):
        try:
            st = fetch_nfl_state()
            net_mark("state", now, True, season=int(st["season"]))
            return int(st["season"])
        except Exception as e:  # noqa: BLE001 - already recorded as a failure by net_begin
            print(f"Sleeper state read failed ({type(e).__name__}); backing off (README: network)", file=sys.stderr)
    # A state read within 36 h names the season even across the calendar's
    # March boundary (Sleeper rolls over when it rolls over); older: the calendar.
    fresh = cached_state(now, same_season=False)
    if fresh:
        return fresh["season"]
    rec = _net_load().get("state") or {}
    ok, season = _ts(rec.get("ok_at")), _int(rec.get("season"))
    if season and 1990 < season < 2200 and ok and ok <= now and now - ok <= STATE_TRUST:
        return season
    return calendar_season(now)      # no fresh state: the calendar, never a stale season


def refresh_schedule(season: int) -> None:
    """Network: refresh the nflverse schedule cache."""
    sys.path.insert(0, str(WEEKLY))
    import nfl_data
    nfl_data.schedules(season, refresh=True)


def schedule_path(season: int) -> Path:
    return cache_dir() / f"schedules_{season}.parquet"


def read_schedule(season: int) -> list[Game]:
    p = schedule_path(season)
    if not p.exists():
        return []
    try:
        import polars as pl
        rows = pl.read_parquet(p).to_dicts()
    except Exception as e:  # noqa: BLE001 - a corrupt cache is the same as none
        _warn(f"schedule cache {p.name} unreadable ({type(e).__name__}); treating it as missing")
        return []
    return games_from_rows(rows)


def load_games(season: int, now: datetime) -> list[Game]:
    """The cached nflverse schedule, refreshed at most once a day (flexed
    games and the late-season Saturday games move kickoffs); a failed refresh
    backs off for NET_BACKOFF and the cached copy is used."""
    p = schedule_path(season)
    try:
        mtime = datetime.fromtimestamp(p.stat().st_mtime, UTC) if p.exists() else None
    except OSError:
        mtime = None
    key = f"schedule_{season}"
    if net_due(key, now, SCHEDULE_MAX_AGE, ok_hint=mtime) and net_begin(key, now):
        try:
            refresh_schedule(season)
            net_mark(key, now, True)
        except Exception as e:  # noqa: BLE001 - an older copy still has most kickoffs
            print(f"schedule refresh failed ({type(e).__name__}); using the cached copy, "
                  "backing off (README: network)", file=sys.stderr)
    return read_schedule(season)


SRC_LEAGUE = "league settings cached from ESPN (common.last_scoring_week)"
SRC_ENV = "FF_LAST_SCORING_WEEK in engine/weekly/.env"
SRC_DEFAULT = "default 17 (ESPN standard: 14-week regular season + 3 playoff weeks)"


def cached_league_last_week(season: int | None) -> int | None:
    """common.last_scoring_week: reads engine/weekly/cache/league_season_<season>.json,
    written whenever league settings are read from ESPN. No network call."""
    if season is None:
        return None
    sys.path.insert(0, str(WEEKLY))
    try:
        import common
        v = common.last_scoring_week(season)
    except Exception:  # noqa: BLE001 - an unreadable cache is the same as none
        _warn(f"league_season_{season}.json unreadable; using the .env value or the default")
        return None
    v = _int(v)
    return v if v and 1 <= v <= 18 else None


def last_scoring_week(season: int | None = None, env: dict | None = None,
                      cached: int | None | bool = False) -> tuple[int, str]:
    """(last fantasy scoring week, where it came from), in this order: the league
    settings cached from ESPN, FF_LAST_SCORING_WEEK in engine/weekly/.env, the
    default 17. `cached` overrides the cache read (tests); False means read it."""
    v = cached_league_last_week(season) if cached is False else cached
    if v:
        return int(v), SRC_LEAGUE
    if env is None:
        sys.path.insert(0, str(WEEKLY))
        try:
            from common import load_env
            env = load_env()
        except Exception:  # noqa: BLE001
            env = {}
    raw = (env or {}).get("FF_LAST_SCORING_WEEK")
    if raw:
        try:
            v = int(raw)
            if 1 <= v <= 18:
                return v, SRC_ENV
        except ValueError:
            pass
        print(f"FF_LAST_SCORING_WEEK={raw!r} is not a week 1-18; using {DEFAULT_LAST_SCORING_WEEK}", file=sys.stderr)
    return DEFAULT_LAST_SCORING_WEEK, SRC_DEFAULT


def fantasy_games(games: list[Game], last_week: int) -> list[Game]:
    """Only the weeks the fantasy league scores: nothing fires after its final week."""
    return [g for g in games if g.week <= last_week]


def season_bounds(games: list[Game]) -> tuple[datetime, datetime] | None:
    if not games:
        return None
    return games[0].kickoff - WINDOW, games[-1].kickoff + SEASON_TAIL


def in_regular_season(now: datetime, games: list[Game]) -> bool:
    b = season_bounds(games)
    return bool(b and b[0] <= now <= b[1])


def phase_for(kickoff: datetime) -> str:
    """inseason.py phase: Sunday -> sun, Monday -> mon, any other day -> thu
    (Wednesday, Thursday, Friday and Saturday games)."""
    wd = kickoff.astimezone(ET).weekday()
    return {6: "sun", 0: "mon"}.get(wd, "thu")


# ------------------------------------------------------------------ decision
@dataclass
class Decision:
    run: bool
    reason: str
    week: int | None = None
    phase: str | None = None
    kickoffs: list = field(default_factory=list)


def decide(now: datetime, games: list[Game], starter_teams: set | None,
           lints: list[tuple[datetime, str]], last_change: datetime | None) -> Decision:
    """Pure: should the lint run now? `lints` are (time, verdict) of live lint
    runs; `starter_teams` None means unknown (every game counts)."""
    if not in_regular_season(now, games):
        return Decision(False, "outside the regular season")
    upcoming = [g for g in games if now < g.kickoff <= now + WINDOW
                and (starter_teams is None or g.home in starter_teams or g.away in starter_teams)]
    if not upcoming:
        return Decision(False, "no starter kicks off within 3 hours")
    if any(v == OFF for _, v in lints):
        return Decision(False, "the lint reports this week is after the last scoring week (OFF): nothing to do")
    need = []
    for g in upcoming:
        since = g.kickoff - WINDOW
        if last_change and last_change > since:
            since = last_change
        if not any(ts >= since and v in PASSING for ts, v in lints):
            need.append((g, since))
    if not need:
        return Decision(False, "a passing lint already covers every starter kicking off within 3 hours")
    g, since = min(need, key=lambda t: t[0].kickoff)
    tries = [ts for ts, v in lints if ts >= since and v not in PASSING]
    if tries and now - max(tries) < RETRY_AFTER:
        return Decision(False, f"last lint did not pass at {max(tries):%H:%MZ}; retrying after 45 minutes",
                        g.week, phase_for(g.kickoff), [x.kickoff for x, _ in need])
    return Decision(True, f"starter kickoff {g.kickoff.astimezone(ET):%a %H:%M} ET without a passing lint since "
                          f"{since.astimezone(ET):%a %H:%M} ET", g.week, phase_for(g.kickoff),
                    [x.kickoff for x, _ in need])


def windows(games: list[Game], week: int, starter_teams: set | None = None) -> dict[str, int]:
    """Lint windows the gate opens for a week, by phase: one per distinct
    kickoff time with a starter. The Tuesday digest can compare the season
    log against this instead of a fixed thu 1 / sun 2 / mon 1."""
    kicks = {g.kickoff for g in games if g.week == week
             and (starter_teams is None or g.home in starter_teams or g.away in starter_teams)}
    out: dict[str, int] = {}
    for k in kicks:
        out[phase_for(k)] = out.get(phase_for(k), 0) + 1
    return out


def intended_tuesday(now: datetime) -> datetime:
    """The Tuesday 09:00 ET firing this run belongs to (the latest one <= now)."""
    local = now.astimezone(ET)
    days = (local.weekday() - 1) % 7                       # Tuesday is weekday 1
    fire = datetime(local.year, local.month, local.day, 9, tzinfo=ET) - timedelta(days=days)
    if fire > local:
        fire -= timedelta(days=7)
    return fire.astimezone(UTC)


def digest_week(fire: datetime, games: list[Game]) -> int | None:
    """The NFL week that ended on the Monday before `fire`: the latest
    regular-season week with a game in the 8 days before the firing."""
    weeks = [g.week for g in games if fire - TUE_LOOKBACK <= g.kickoff < fire]
    return max(weeks) if weeks else None


# ------------------------------------------------------------------ live inputs
def state_path(season: int) -> Path:
    sys.path.insert(0, str(WEEKLY))
    from common import CACHE
    return CACHE / f"kickoff_gate_{season}.json"


def observe(season: int, fingerprint: str | None, now: datetime, path: Path | None = None) -> datetime | None:
    """Record the roster/status fingerprint; return when the current one was
    first seen (the last change). Unknown fingerprint keeps the old time."""
    path = path or state_path(season)
    try:
        st = json.loads(path.read_text())
    except FileNotFoundError:
        st = {}
    except Exception:  # noqa: BLE001 - truncated: start over (one extra lint at most)
        _warn(f"{path.name} unreadable; treating the roster as changed now")
        st = {}
    if not isinstance(st, dict) or (st and (not isinstance(st.get("fingerprint"), str) or _ts(st.get("since")) is None)):
        if st:
            _warn(f"{path.name} malformed; treating the roster as changed now")
        st = {}
    if fingerprint is None:
        return _ts(st.get("since"))
    if st.get("fingerprint") != fingerprint:
        st = {"fingerprint": fingerprint, "since": now.isoformat()}
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(st))
        except OSError:
            # Unknown change time, not "changed now": "now" would void every
            # earlier lint and re-lint every tick. Window start rules instead.
            _warn(f"{path.name} cannot be written; roster changes are not tracked this run")
            return None
    return _ts(st["since"])


def fingerprint(roster: list[dict]) -> str:
    """Hash of (player, slot, ESPN tag) for the whole roster. A hash, so the
    state file in the cache holds no roster detail."""
    key = sorted((str(p.get("id")), str(p.get("slot")), str(p.get("injury") or p.get("espn_tag") or "ACTIVE"))
                 for p in roster)
    return hashlib.sha256(json.dumps(key).encode()).hexdigest()[:16]


def roster_inputs(season: int, week: int) -> tuple[set | None, str | None]:
    """(starter teams, fingerprint) from one ESPN read; (None, None) on failure."""
    sys.path.insert(0, str(WEEKLY))
    try:
        import espn_league
        from common import norm_team
        roster = espn_league.League(season).my_roster(week)
    except Exception as e:  # noqa: BLE001 - the lint itself will report the ESPN error
        print(f"ESPN roster read failed ({type(e).__name__}); treating every game as a starter's", file=sys.stderr)
        return None, None
    teams = {norm_team(p.get("team")) for p in roster
             if p.get("slot") not in NON_STARTING_SLOTS and p.get("slot") is not None and p.get("team")}
    return teams, fingerprint(roster)


def logged_lints(season: int, week: int) -> list[tuple[datetime, str]]:
    """Live lint runs for the week from the season log (manual MCP lints count)."""
    sys.path.insert(0, str(WEEKLY))
    import season_log
    p = season_log.db_path(season)
    if not p.exists():
        return []
    try:
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        try:
            rows = con.execute("SELECT ts, verdict FROM runs WHERE season=? AND week=? AND source='live'",
                               (season, week)).fetchall()
        finally:
            con.close()
    except sqlite3.Error as e:   # unreadable log: no lint counts, so the gate lints (the safe side)
        _warn(f"season log unreadable ({type(e).__name__}); counting no lints")
        return []
    return [(t, str(v)) for t, v in ((_ts(ts), v) for ts, v in rows) if t]


def run_inseason(args: list[str]) -> int:
    cmd = [sys.executable, str(WEEKLY / "inseason.py"), *args]
    return subprocess.run(cmd, cwd=REPO, timeout=14 * 60).returncode


def snapshot_sources(season: int, week: int) -> None:
    sys.path.insert(0, str(WEEKLY))
    import notify
    import weekly_sources
    statuses = weekly_sources.snapshot(season, week, local=True, sources=GATE_SOURCES)
    for line in weekly_sources.summary_lines(statuses):
        print(f"  {line}")
    bad = weekly_sources.required_failures(statuses)
    if bad:
        notify.send(f"FF week {week}: ECR snapshot NOT saved",
                    "; ".join(f"{s['source']}: {s.get('error')}" for s in bad), urgent=True,
                    public_body="The consensus-rank snapshot for this week failed. Check the local journal.")


# ------------------------------------------------------------------ commands
def cmd_lint(now: datetime, dry_run: bool) -> int:
    season = current_season(now)
    games = load_games(season, now)
    if not games:
        # Only an error while a fantasy week is being played; after the last
        # scoring week or with no season under way, nothing is due anyway.
        if season_under_way(now):
            print(f"no {season} regular-season schedule could be read while the season is under way",
                  file=sys.stderr)
            return 4
        print(f"no {season} schedule and no fantasy season under way: nothing to do")
        return 0
    last, src = last_scoring_week(season)
    print(f"last scoring week {last} ({src})")
    games = fantasy_games(games, last)
    if not in_regular_season(now, games):
        print(f"outside the fantasy season (NFL regular season weeks 1-{last}): nothing to do")
        return 0
    soon = [g for g in games if now < g.kickoff <= now + WINDOW]
    if not soon:
        print("no game kicks off within 3 hours")
        return 0
    week = soon[0].week
    teams, fp = roster_inputs(season, week)
    last_change = observe(season, fp, now)
    d = decide(now, games, teams, logged_lints(season, week), last_change)
    print(("RUN: " if d.run else "skip: ") + d.reason)
    if not d.run or dry_run:
        return 0
    snapshot_sources(season, d.week)
    return run_inseason([d.phase, "--week", str(d.week)])


def cmd_tue(now: datetime, dry_run: bool) -> int:
    """The digest is about the week that ended before the scheduled Tuesday
    09:00 ET firing, passed explicitly: a catch-up run after Sleeper rolls the
    week over must not report on the new week. More than TUE_MAX_LATE late: skip."""
    fire = intended_tuesday(now)
    late = now - fire
    season = current_season(now)
    games = load_games(season, now)
    week = digest_week(fire, games)
    if week is None:
        print("no regular-season game in the 8 days before Tuesday: no Tuesday digest")
        return 0
    last, src = last_scoring_week(season)
    print(f"last scoring week {last} ({src})")
    if week > last:
        print(f"week {week} is after the fantasy season's last scoring week {last} ({src}): no Tuesday digest")
        return 0
    if late > TUE_MAX_LATE:
        print(f"skip: catch-up run {late.total_seconds() / 3600:.1f} h after the Tuesday 09:00 ET digest "
              f"(limit {TUE_MAX_LATE.total_seconds() / 3600:.0f} h). Run it by hand if still useful: "
              f"inseason.py tue --week {week}")
        return 0
    print(f"RUN: Tuesday digest for week {week} (scheduled {fire.astimezone(ET):%a %Y-%m-%d %H:%M} ET)")
    return 0 if dry_run else run_inseason(["tue", "--week", str(week)])


# ------------------------------------------------------------------ replay
def ticks(start: datetime, end: datetime, tick: timedelta, asleep=()) -> list[datetime]:
    """Timer firings: every `tick`, none while asleep, and one on each wake
    (systemd fires an elapsed OnCalendar timer on resume; Persistent=true does
    the same after a power-off)."""
    out, t = [], start
    while t <= end:
        if not any(a <= t < b for a, b in asleep):
            out.append(t)
        t += tick
    out += [b for a, b in asleep if start <= b <= end]
    return sorted(set(out))


def replay(games: list[Game], start: datetime, end: datetime, *, tick=timedelta(minutes=15),
           runtime=timedelta(minutes=3), starter_teams: set | None = None, verdict=lambda now: "PASS",
           changes: list[datetime] = (), last_week: int | None = None, asleep=(),
           lint_last_week: int | None = None) -> dict:
    """Simulate the 15-minute timer from start to end. Every lint run takes
    `runtime` and returns verdict(now). Returns the runs and every game that
    had no passing lint in the 3 hours before its kickoff (after any change).
    `last_week` drops the weeks after the fantasy season; `asleep` is a list of
    (from, to) intervals with no ticks and a firing on wake. A game that kicks
    off while the machine sleeps cannot be linted: it is listed in
    `slept_through`, not in `missed`. `lint_last_week` is the lint's own view of
    the last scoring week: a lint for a later week returns OFF (nothing to do),
    and that week's games are listed in `off`, not in `missed`."""
    all_games = games
    if last_week is not None:
        games = fantasy_games(games, last_week)
    lints: list[tuple[datetime, str, int]] = []
    runs = []
    changes = sorted(changes)
    for t in ticks(start, end, tick, asleep):
        last_change = max((c for c in changes if c <= t), default=None)
        soon = [g for g in games if t < g.kickoff <= t + WINDOW]
        wk = soon[0].week if soon else None
        d = decide(t, games, starter_teams, [(ts, v) for ts, v, w in lints if w == wk], last_change)
        if d.run:
            done = t + runtime
            v = OFF if lint_last_week is not None and d.week > lint_last_week else verdict(t)
            lints.append((done, v, d.week))
            runs.append((t, d.week, d.phase, v))
    counted = [g for g in games if start <= g.kickoff <= end
               and (starter_teams is None or g.home in starter_teams or g.away in starter_teams)]
    slept = [g for g in counted if any(a <= g.kickoff < b + runtime for a, b in asleep)]
    off_weeks = {w for _, v, w in lints if v == OFF}
    off = [g for g in counted if g.week in off_weeks]
    missed = []
    for g in counted:
        if g in slept or g in off:
            continue
        since = g.kickoff - WINDOW
        prior = max((c for c in changes if c < g.kickoff), default=None)
        if prior and prior > since:
            since = prior
        if not any(since <= ts < g.kickoff and v in PASSING and w == g.week for ts, v, w in lints):
            missed.append(g)
    b = season_bounds(games)
    outside = [r for r in runs if not (b[0] <= r[0] <= b[1])]
    after = [r for r in runs if last_week is not None and r[1] > last_week]
    return {"runs": runs, "missed": missed, "outside": outside, "games": len(counted),
            "lints": [(ts, v) for ts, v, _ in lints], "off": off,
            "slept_through": slept, "after_last_week": after,
            "dropped_games": len(all_games) - len(games)}


def cmd_replay(path: Path) -> int:
    games = games_from_csv(path)
    season = games[0].kickoff.year
    start = datetime(season, 7, 1, tzinfo=ET).astimezone(UTC)
    end = datetime(season + 1, 3, 1, tzinfo=ET).astimezone(UTC)
    last, src = last_scoring_week(season)
    r = replay(games, start, end, last_week=last)
    by_day: dict[str, int] = {}
    for g in games:
        k = g.kickoff.astimezone(ET)
        key = "09:30 international" if k.strftime("%H:%M") == "09:30" else k.strftime("%A")
        by_day[key] = by_day.get(key, 0) + 1
    print(f"{len(games)} regular-season games ({', '.join(f'{k} {v}' for k, v in sorted(by_day.items()))})")
    print(f"ticks every 15 min {start:%Y-%m-%d} .. {end:%Y-%m-%d}: {len(r['runs'])} lint runs, "
          f"{len(r['missed'])} games without a passing lint in the prior 3 h, "
          f"{len(r['outside'])} runs outside the regular season, {len(r['after_last_week'])} after the last "
          f"scoring week {last} ({src}; {r['dropped_games']} later games not linted)")
    for g in r["missed"]:
        print(f"  MISSED {g.game_id} {g.kickoff.astimezone(ET):%a %Y-%m-%d %H:%M} ET")
    return 1 if r["missed"] or r["outside"] or r["after_last_week"] else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["lint", "tue", "replay"])
    ap.add_argument("--dry-run", action="store_true", help="decide and print, run nothing")
    ap.add_argument("--now", help="ISO time to decide for (testing)")
    ap.add_argument("--schedule", default=str(HERE / "testdata" / "schedule_2026.csv"), help="replay: schedule CSV")
    a = ap.parse_args(argv)
    now = datetime.fromisoformat(a.now).astimezone(UTC) if a.now else datetime.now(UTC)
    if a.cmd == "replay":
        return cmd_replay(Path(a.schedule))
    return cmd_lint(now, a.dry_run) if a.cmd == "lint" else cmd_tue(now, a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
