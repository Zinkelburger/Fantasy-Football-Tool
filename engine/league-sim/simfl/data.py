"""Data acquisition and caching.

Sources:
- ADP 2020-2024: FantasyFootballCalculator API (12-team standard),
  which includes per-player pick stdev from real drafts.
- ADP 2025: FantasyPros standard consensus ADP, recovered from a
  Wayback Machine snapshot dated 2025-09-03 (FFC purged its 2025 data).
  Stdev is imputed from a linear fit of stdev-vs-ADP on the FFC years.
- Weekly stats & player metadata: nflreadpy (nflverse).

Everything is cached under league-sim/data/. Loaders read the cache only
and never download (MissingData names the file and the fetch command);
`python -m simfl fetch --season Y`, fetch_all() and fetch=True are the
only paths to the network, every fetched file gets a `.meta.json` sidecar with
its retrieval time, and an unfinished season is cached as
weekly_<year>.partial.parquet, never read as a season.
"""

import json
import re
import urllib.request
from pathlib import Path

import polars as pl

from .config import POSITIONS, ScoringConfig
from .scoring import STAT_COLS, add_fantasy_points

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

FFC_URL = "https://fantasyfootballcalculator.com/api/v1/adp/{fmt}?teams=12&year={year}"
FP_2025_WAYBACK = ("http://web.archive.org/web/20250903050817/"
                   "https://www.fantasypros.com/nfl/adp/overall.php")

# Points-per-reception -> the draft board real drafters used in that
# format. A PPR season simulated off a standard board measures the wrong
# thing: half the story of PPR is that the room itself reprices
# receivers, so the board has to move with the scoring.
ADP_FORMATS = {0.0: "standard", 0.5: "half-ppr", 1.0: "ppr"}

_SUFFIXES = re.compile(r"\b(jr|sr|ii|iii|iv|v)\b\.?$")

# ADP-site name -> nflverse name (applied post-normalization).
ALIASES = {
    "hollywood brown": "marquise brown",
    "joshua palmer": "josh palmer",
    "michael badgley": "mike badgley",
    "kenneth gainwell": "kenny gainwell",
}


def norm_name(name: str) -> str:
    n = name.lower().strip()
    n = re.sub(r"[.'\-]", "", n)
    n = _SUFFIXES.sub("", n).strip()
    return ALIASES.get(n, n)


def _get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "league-sim/0.1"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", errors="replace")


# ---------------------------------------------------------------- ADP

def _fetch_ffc(year: int, fmt: str = "standard") -> list[dict]:
    raw = json.loads(_get(FFC_URL.format(year=year, fmt=fmt)))
    out = []
    for p in raw["players"]:
        pos = {"PK": "K"}.get(p["position"], p["position"])
        if pos not in POSITIONS:
            continue  # drops DEF
        out.append({
            "name": p["name"], "pos": pos, "team": p["team"],
            "adp": float(p["adp"]), "stdev": float(p["stdev"]),
            "source": f"ffc-{fmt}",
        })
    return out


def _fetch_fp_2025() -> list[dict]:
    """Parse the archived FantasyPros standard-ADP table (top ~330)."""
    html = _get(FP_2025_WAYBACK)
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S)
    out = []
    for row in rows:
        m = re.search(r'fp-player-name="([^"]+)"', row)
        if not m:
            continue
        name = m.group(1)
        tds = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        # Layout: rank | player | POS# | per-source ADPs ... | AVG
        posm = None
        for td in tds:
            posm = posm or re.fullmatch(r"([A-Z]{1,3})\d+", td.strip())
        if not posm:
            continue
        pos = {"DST": None, "PK": "K"}.get(posm.group(1), posm.group(1))
        if pos not in POSITIONS:
            continue
        team_m = re.search(r"<small>([A-Z]{2,3})</small>", row)
        # Layout ends: ... | AVG | rank-change badge. AVG is tds[-2]; fall
        # back to the last decimal-looking cell if the layout shifts.
        avg = None
        for td in [tds[-2]] + tds[::-1]:
            txt = re.sub(r"<[^>]+>", "", td).strip()
            if re.fullmatch(r"\d+(\.\d+)?", txt):
                avg = float(txt)
                break
        if avg is None:
            continue
        out.append({
            "name": name, "pos": pos,
            "team": team_m.group(1) if team_m else "",
            "adp": avg, "stdev": None, "source": "fantasypros-wayback",
        })
    out.sort(key=lambda p: p["adp"])
    return out


def _impute_stdev(players: list[dict], ffc_years: list[list[dict]]) -> None:
    """Fill missing stdev using a linear fit of stdev vs ADP on FFC data."""
    xs, ys = [], []
    for yr in ffc_years:
        for p in yr:
            xs.append(p["adp"])
            ys.append(p["stdev"])
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    a = my - b * mx
    for p in players:
        if p["stdev"] is None:
            p["stdev"] = round(max(0.5, a + b * p["adp"]), 2)


# ------------------------------------------------------- cache policy
#
# Loaders never download. A missing cache stops with MissingData naming
# the file and the one command that fetches it; only fetch=True (or
# `python -m simfl fetch`) touches the network. Every fetched file gets a
# sidecar `<file>.meta.json` with the retrieval time, source and, for a
# season of weekly stats, whether the season was complete. A season the
# schedule says is not finished is written as `weekly_<year>.partial.parquet`
# and is never read as a season (load_weekly refuses it unless the caller
# passes allow_partial=True). Files cached before this policy have no
# sidecar; `audit_cache()` checks them against data/market/games.csv.

FETCH_CMD = ".venv-league-sim/bin/python -m simfl fetch --season {year}"


class MissingData(FileNotFoundError):
    """A cached input is absent and loaders do not fetch."""


class IncompleteSeason(RuntimeError):
    """The season's regular season is not over; its stats are partial."""


def _meta_path(cache: Path) -> Path:
    return cache.with_name(cache.name + ".meta.json")


def _write_meta(cache: Path, **info) -> None:
    import datetime as dt
    info = {"file": cache.name,
            "retrieved_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            **info}
    _meta_path(cache).write_text(json.dumps(info, indent=1, sort_keys=True))


def read_meta(cache: Path) -> dict | None:
    m = _meta_path(cache)
    return json.loads(m.read_text()) if m.exists() else None


def _missing(cache: Path, year, what: str) -> MissingData:
    cmd = FETCH_CMD.format(year=year if year is not None else "<year>")
    return MissingData(
        f"{what}: {cache} is not cached, and simfl loaders never download. "
        f"Fetch it explicitly with:\n    (cd engine/league-sim && {cmd})")


def load_adp(year: int, fmt: str | None = None, fetch: bool = False) -> list[dict]:
    """The preseason draft board for one season.

    `fmt` is None for the historical default: FantasyFootballCalculator
    standard, except 2025, which comes from an archived FantasyPros
    board (~330 players deep, where FFC's 2025 standard is only ~150).
    Every published standard-scoring finding rests on that board, so it
    stays the default.

    Pass an explicit FFC format ("standard", "half-ppr", "ppr") to get a
    board straight from FFC. The format sweep uses those for all three
    arms, because comparing formats needs one board source across them —
    a deeper board in one arm changes what the late rounds even see.

    Reads the cache only; fetch=True downloads it (and replaces it).
    """
    cache = DATA_DIR / (f"adp_{year}.json" if fmt is None else f"adp_{fmt}_{year}.json")
    if not fetch:
        if cache.exists():
            return json.loads(cache.read_text())
        raise _missing(cache, year, f"ADP board {fmt or 'default'} {year}")
    if fmt is None and year == 2025:
        players = _fetch_fp_2025()
        ffc = [load_adp(y) for y in range(2020, 2025)]
        _impute_stdev(players, ffc)
        source = FP_2025_WAYBACK
    else:
        players = _fetch_ffc(year, fmt or "standard")
        source = FFC_URL.format(year=year, fmt=fmt or "standard")
    cache.write_text(json.dumps(players, indent=1))
    _write_meta(cache, source=source, players=len(players))
    print(f"{cache.name}: the teams are today's, not {year}'s. Run: python -m simfl.summer_teams --season {year}")
    return players


# ------------------------------------------------------- weekly stats

KEEP_COLS = ["player_id", "player_display_name", "position", "team",
             "season", "week"] + STAT_COLS


def weekly_cache(year: int, partial: bool = False) -> Path:
    return DATA_DIR / (f"weekly_{year}.partial.parquet" if partial else f"weekly_{year}.parquet")


def season_status(year: int, sched: pl.DataFrame) -> dict:
    """From an nflverse schedule: regular-season weeks, and whether every
    regular-season game has a final score."""
    reg = sched.filter(pl.col("game_type") == "REG")
    weeks = sorted(reg["week"].unique().to_list())
    scored = reg.filter(pl.col("result").is_not_null()) if "result" in reg.columns else reg.filter(
        pl.col("home_score").is_not_null())
    done = sorted(scored["week"].unique().to_list())
    complete = reg.height > 0 and scored.height == reg.height
    return {"expected_weeks": weeks[-1] if weeks else 0, "games": reg.height,
            "games_final": scored.height, "complete": complete,
            "last_week_played": done[-1] if done else 0}


def load_weekly(year: int, sc: ScoringConfig, fetch: bool = False,
                allow_partial: bool = False) -> pl.DataFrame:
    """Regular-season weekly rows with an 'fpts' column, from the cache.

    A missing season raises MissingData (loaders never download). A season
    cached before it finished lives in weekly_<year>.partial.parquet and is
    read only with allow_partial=True. fetch=True downloads the season and
    writes it under the full name only if the schedule says every
    regular-season game is final; otherwise it writes the .partial file and
    raises IncompleteSeason unless allow_partial."""
    full, part = weekly_cache(year), weekly_cache(year, partial=True)
    if fetch:
        df = _fetch_weekly(year, allow_partial=allow_partial)
        return add_fantasy_points(df, sc)
    if full.exists():
        meta = read_meta(full)
        if meta is not None and meta.get("complete") is False:
            raise IncompleteSeason(f"{full} is marked incomplete in {_meta_path(full).name}; "
                                   "refusing to read it as a season")
        return add_fantasy_points(pl.read_parquet(full), sc)
    if part.exists():
        if allow_partial:
            return add_fantasy_points(pl.read_parquet(part), sc)
        meta = read_meta(part) or {}
        raise IncompleteSeason(
            f"only a partial {year} season is cached ({part}, through week "
            f"{meta.get('last_week_played', '?')} of {meta.get('expected_weeks', '?')}, retrieved "
            f"{meta.get('retrieved_utc', '?')}); it is never read as a season. Pass "
            f"allow_partial=True to use it knowingly, or refetch after the season ends.")
    raise _missing(full, year, f"weekly stats {year}")


def _fetch_weekly(year: int, allow_partial: bool = False) -> pl.DataFrame:
    import nflreadpy as nfl
    sched = nfl.load_schedules([year])
    status = season_status(year, sched)
    df = nfl.load_player_stats([year])
    df = df.filter(pl.col("season_type") == "REG")
    # Keep offense positions, plus anyone with offensive touches —
    # two-way players (e.g. Travis Hunter, listed as CB) draft as WRs.
    df = df.filter(
        pl.col("position").is_in(list(POSITIONS))
        | (pl.col("carries").fill_null(0) + pl.col("targets").fill_null(0)
           + pl.col("attempts").fill_null(0) + pl.col("receptions").fill_null(0) > 0))
    df = df.select([c for c in KEEP_COLS if c in df.columns])
    stat_weeks = df["week"].max() if df.height else 0
    complete = status["complete"] and stat_weeks == status["expected_weeks"]
    cache = weekly_cache(year, partial=not complete)
    df.write_parquet(cache)
    _write_meta(cache, source="nflreadpy.load_player_stats (nflverse)", complete=complete,
                stat_weeks=int(stat_weeks or 0), **{k: v for k, v in status.items() if k != "complete"})
    if not complete:                 # an earlier full-season file is left untouched
        if not allow_partial:
            raise IncompleteSeason(f"{year} is not over (stats through week {stat_weeks} of "
                                   f"{status['expected_weeks']}); wrote {cache} only")
    return df


def load_schedule_byes(year: int, fetch: bool = False) -> dict[str, int]:
    """team -> bye week (regular season). Cache only; fetch=True downloads."""
    cache = DATA_DIR / f"byes_{year}.json"
    if not fetch:
        if cache.exists():
            return json.loads(cache.read_text())
        raise _missing(cache, year, f"bye weeks {year}")
    import nflreadpy as nfl
    sched = nfl.load_schedules([year]).filter(pl.col("game_type") == "REG")
    weeks = sched.select("week").unique().to_series().to_list()
    teams = set(sched["home_team"].to_list()) | set(sched["away_team"].to_list())
    playing = {w: set() for w in weeks}
    for r in sched.iter_rows(named=True):
        playing[r["week"]].update([r["home_team"], r["away_team"]])
    byes = {}
    for t in teams:
        off = [w for w in sorted(weeks) if t not in playing[w]]
        byes[t] = off[0] if off else 0
    cache.write_text(json.dumps(byes))
    _write_meta(cache, source="nflreadpy.load_schedules (nflverse)", teams=len(byes))
    return byes


def load_injury_reports(year: int) -> dict[str, dict[int, str]]:
    """gsis player_id -> {week: Friday game status} for one season,
    statuses Questionable/Doubtful/Out only. Real report data, so the
    sim's managers read the same news the family did."""
    inj = (pl.read_parquet(DATA_DIR / "injuries_2017_2025.parquet")
           .filter(pl.col("season") == year,
                   pl.col("report_status").is_in(["Questionable", "Doubtful", "Out"]))
           .select("gsis_id", pl.col("week").cast(pl.Int64), "report_status"))
    out: dict[str, dict[int, str]] = {}
    for r in inj.iter_rows(named=True):
        if r["gsis_id"]:
            out.setdefault(r["gsis_id"], {})[r["week"]] = r["report_status"]
    return out


def load_expected_points(year: int, ppr: float = 0.0) -> dict[str, dict[int, float]]:
    """gsis player_id -> {week: expected points} from nflverse
    ff_opportunity, rescored under league rules (pass 1/25 + 4TD − 2INT,
    rush/rec 1/10 + 6TD, 2pt = 2). Opportunity-based: what the week's
    usage was worth, before the TD/long-play dice landed.

    `ppr` adds the reception term. It has to be here and not only in
    scoring.py: expected points drive the lineup and waiver projections,
    and in a PPR league a 90-catch possession receiver's usage is worth
    far more than the standard-scored version of the same week says."""
    df = (pl.read_parquet(DATA_DIR / "ff_opportunity_2017_2025.parquet")
          .filter(pl.col("season") == str(year),
                  pl.col("position").is_in(["QB", "RB", "WR", "TE"])))
    ep = (pl.col("pass_yards_gained_exp") / 25
          + pl.col("pass_touchdown_exp") * 4
          + pl.col("pass_interception_exp") * -2
          + pl.col("rush_yards_gained_exp") / 10
          + pl.col("rush_touchdown_exp") * 6
          + pl.col("rec_yards_gained_exp") / 10
          + pl.col("rec_touchdown_exp") * 6
          + pl.col("receptions_exp").fill_null(0.0) * ppr
          + (pl.col("pass_two_point_conv_exp") + pl.col("rec_two_point_conv_exp")
             + pl.col("rush_two_point_conv_exp")) * 2)
    df = df.with_columns(ep.fill_null(0.0).alias("ep"))
    out: dict[str, dict[int, float]] = {}
    for pid, week, val in df.select("player_id", "week", "ep").iter_rows():
        if pid:
            out.setdefault(pid, {})[int(week)] = val
    return out


def load_rookie_years(fetch: bool = False) -> dict[str, int]:
    """gsis player_id -> entry year. Cache only; fetch=True downloads."""
    cache = DATA_DIR / "rookie_years.json"
    if not fetch:
        if cache.exists():
            return json.loads(cache.read_text())
        raise _missing(cache, None, "rookie years")
    import nflreadpy as nfl
    players = nfl.load_players()
    col = next(c for c in ("entry_year", "rookie_year", "draft_year")
               if c in players.columns)
    out = {r["gsis_id"]: r[col]
           for r in players.select(["gsis_id", col]).drop_nulls().iter_rows(named=True)}
    cache.write_text(json.dumps(out))
    _write_meta(cache, source="nflreadpy.load_players (nflverse)", players=len(out))
    return out


def fetch_all(years: list[int], sc: ScoringConfig, refresh: bool = False,
              allow_partial: bool = False) -> None:
    """The ONLY bulk download: fetch what is missing (or everything with
    refresh=True) for these seasons. A season still in progress is written
    as weekly_<year>.partial.parquet and raises unless allow_partial."""
    def need(path):
        return refresh or not path.exists()
    for y in years:
        if need(DATA_DIR / f"adp_{y}.json"):
            load_adp(y, fetch=True)
        for yy in (y - 1, y):           # previous season: fallback draft ranks
            if need(weekly_cache(yy)):
                _fetch_weekly(yy, allow_partial=allow_partial)
        if need(DATA_DIR / f"byes_{y}.json"):
            load_schedule_byes(y, fetch=True)
    if need(DATA_DIR / "rookie_years.json"):
        load_rookie_years(fetch=True)


def audit_cache(games_csv: Path | None = None) -> list[dict]:
    """Every cached weekly season: is it complete by the schedule in
    data/market/games.csv (regular-season weeks, teams playing each week),
    and when was it retrieved (sidecar, else file mtime, marked as such)?"""
    import csv
    import datetime as dt
    games_csv = games_csv or DATA_DIR / "market" / "games.csv"
    sched: dict[int, dict[int, set]] = {}
    if games_csv.exists():
        with open(games_csv, newline="") as f:
            for r in csv.DictReader(f):
                if r["game_type"] == "REG":
                    sched.setdefault(int(r["season"]), {}).setdefault(int(r["week"]), set()).update(
                        [r["home_team"], r["away_team"]])
    out = []
    for path in sorted(DATA_DIR.glob("weekly_*.parquet")):
        partial = path.name.endswith(".partial.parquet")
        year = int(path.name.split("_")[1].split(".")[0])
        df = pl.read_parquet(path, columns=["week", "team"])
        weeks = sorted(df["week"].unique().to_list())
        exp = sched.get(year)
        short = []
        if exp:
            have = {w: set(df.filter(pl.col("week") == w)["team"].unique().to_list()) for w in weeks}
            short = [w for w, teams in exp.items() if len(have.get(w, ())) < len(teams) - 1]
        meta = read_meta(path)
        retrieved = (meta or {}).get("retrieved_utc") or (
            dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc).isoformat(timespec="seconds")
            + " (file mtime; no sidecar)")
        out.append({"file": path.name, "year": year, "named_partial": partial,
                    "weeks": f"{weeks[0]}-{weeks[-1]}" if weeks else "none",
                    "expected_last_week": max(exp) if exp else None,
                    "short_weeks": sorted(short), "complete": bool(exp) and not short and not partial,
                    "schedule_known": bool(exp), "retrieved": retrieved})
    return out
