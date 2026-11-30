#!/usr/bin/env python3
"""Refresh every draft board and market comparison from public feeds.

The main Rank is FFC's per-format, 12-team mock-draft ADP order; ADP stores
its actual average pick. ESPN/Sleeper comparison columns remain independent.
Players outside FFC's sample stay searchable with no main rank. Never retain
old ranks after a successful refresh. Reject incomplete/stale primary feeds
before writing any board. SOURCES.json records fetch time and sample windows.

Season rollover. The season asked for is the calendar year of today (a
draft happens in Aug/Sep of its season), never a year written in this
file. The board moves to that season only when FFC has a fresh, complete
sample for it: from January to the first mock drafts of the new season,
and after the draft when the sample goes stale, FFC has no fresh prices,
and the run writes nothing, prints which season the board stays on, and
exits 0 (the refresh workflow runs year-round and used to fail every run
from mid-September). A malformed answer (wrong format or teams, bad rows)
is still an error. On draft morning engine/draft_preflight.py F6 fails a
board older than 48 h, so a silent stale feed in August is still caught.
SOURCES.json `season` and adp_<season>.csv record the season used.

    python3 engine/update_ranks.py
    python3 webapp/build_data.py    # local dashboard
    python3 build_deploy.py         # assemble deployable site, no publication
"""
import csv
import math
from datetime import date, datetime, timezone
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RANKS = ROOT / "data" / "ranks"
MARKET = HERE / "league-sim" / "data" / "market"

TEAMS = 12
UA = {"User-Agent": "Mozilla/5.0 (foss.football rank refresh; github.com/Zinkelburger/Fantasy-Football-Tool)"}

# CSV file -> sleeper adp field. ESPN has one ADP (no per-format split);
# the same ESPN rank goes into all three files.
FORMATS = {
    "std_with_depth.csv":     "adp_std",
    "0.5_ppr_with_depth.csv": "adp_half_ppr",
    "ppr_with_depth.csv":     "adp_ppr",
}

FFC_FORMATS = {"std_with_depth.csv": "standard",
               "0.5_ppr_with_depth.csv": "half-ppr",
               "ppr_with_depth.csv": "ppr"}
POSITIONS = {"QB", "RB", "WR", "TE"}

SUFFIX_RE = re.compile(r"\s+(?:jr\.?|sr\.?|ii|iii|iv|v)$")
# One spelling for comparing team codes across feeds (as draft_board.py).
TEAM_ALIASES = {"LA": "LAR", "JAC": "JAX", "WSH": "WAS", "OAK": "LV", "SD": "LAC"}


def current_season(today=None) -> int:
    """Calendar year of `today` (default: today, UTC)."""
    return (today or datetime.now(timezone.utc).date()).year


class NotReady(ValueError):
    """FFC answered, but has no fresh, complete sample for this season yet
    (or any more): not an error, nothing to write."""


def board_season_on_disk():
    """(season, fetched_at) recorded in data/ranks/SOURCES.json, or (None, None)."""
    try:
        meta = json.loads((RANKS / "SOURCES.json").read_text())
    except (OSError, ValueError):
        return None, None
    s = meta.get("season")
    if not isinstance(s, int):
        s = int(str(meta.get("fetched_at", ""))[:4]) if str(meta.get("fetched_at", ""))[:4].isdigit() else None
    return s, meta.get("fetched_at")


def snapshot_path(season: int) -> Path:
    return MARKET / f"adp_{season}.csv"


def norm(name: str) -> str:
    n = name.lower().strip()
    n = n.replace(".", "").replace("'", "").replace("’", "")
    n = SUFFIX_RE.sub("", n)
    return re.sub(r"\s+", " ", n)


def get_json(url: str, headers: dict = None) -> object:
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def fetch_espn(season=None):
    """name -> overall order by ESPN ADP (not standard-only or room order)."""
    season = season or current_season()
    flt = json.dumps({"players": {"limit": 500,
                                  "sortAdp": {"sortPriority": 1, "sortAsc": True}}})
    url = (f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/"
           f"{season}/segments/0/leaguedefaults/3?view=kona_player_info")
    data = get_json(url, {"X-Fantasy-Filter": flt, "Accept": "application/json"})
    pairs = []
    for entry in data.get("players", []):
        p = entry.get("player") or {}
        name = p.get("fullName")
        adp = (p.get("ownership") or {}).get("averageDraftPosition")
        if name and adp and adp > 0:
            pairs.append((adp, norm(name)))
    pairs.sort()
    out = {}
    for i, (_, n) in enumerate(pairs, 1):
        out.setdefault(n, i)
    print(f"ESPN: {len(out)} players ranked by ADP")
    return out


def fetch_sleeper(season=None):
    """Returns (ranks, meta):
    ranks: name -> {'adp_std': overall rank, 'adp_half_ppr': ..., 'adp_ppr': ...}
    meta:  name -> {'display', 'team', 'pos'}  (for snapshot rows not on our board)
    """
    season = season or current_season()
    pos = "".join(f"&position%5B%5D={p}" for p in ("QB", "RB", "WR", "TE"))
    url = (f"https://api.sleeper.com/projections/nfl/{season}"
           f"?season_type=regular{pos}&order_by=adp_std")
    data = get_json(url)
    # Collect raw ADP per format, then convert to overall rank 1..N.
    raw = {}  # field -> [(adp, name)]
    meta = {}
    for e in data:
        p = e.get("player") or {}
        st = e.get("stats") or {}
        name = f"{p.get('first_name', '')} {p.get('last_name', '')}".strip()
        if not name:
            continue
        n = norm(name)
        if any(st.get(f) for f in ("adp_std", "adp_half_ppr", "adp_ppr")) or p.get("team"):
            meta.setdefault(n, {"display": name, "team": p.get("team") or "",
                                "pos": p.get("position") or ""})
        for field in ("adp_std", "adp_half_ppr", "adp_ppr"):
            adp = st.get(field)
            if adp and 0 < adp < 999:
                raw.setdefault(field, []).append((adp, n))
    out = {}
    for field, pairs in raw.items():
        pairs.sort()
        for i, (adp, n) in enumerate(pairs, 1):
            out.setdefault(n, {}).setdefault(field, i)
            # The ADP value itself: the board's fallback price chain
            # (engine/draft_board.py) prefers it to the rank order.
            out[n].setdefault(f"{field}_value", round(float(adp), 1))
    print(f"Sleeper: {len(out)} players with ADP")
    return out, meta


def validate_ffc(data, fmt, today=None, season=None):
    """Reject partial, wrong-format/year, or stale responses before any writes.
    NotReady (a ValueError) = no fresh sample for `season`: another year's,
    stale, empty or too thin. Plain ValueError = a malformed answer."""
    today = today or date.today()
    season = season or current_season(today)
    meta = data.get("meta", {}) or {}
    expected = {"standard": "Non-PPR", "half-ppr": "Half-PPR", "ppr": "PPR"}[fmt]
    if data.get("status") != "Success":
        raise NotReady(f"FFC {fmt}: no {season} sample (status {data.get('status')!r})")
    if meta.get("type") != expected or meta.get("teams") != TEAMS:
        raise ValueError(f"FFC {fmt}: wrong format or league size: {meta}")
    try:
        end = date.fromisoformat(meta.get("end_date", ""))
        start = date.fromisoformat(meta.get("start_date", ""))
    except ValueError:
        raise NotReady(f"FFC {fmt}: no {season} sample dates: {meta}")
    if start > end:
        raise ValueError(f"FFC {fmt}: sample starts after it ends: {meta}")
    if end.year != season or not 0 <= (today - end).days <= 7 or meta.get("total_drafts", 0) <= 0:
        raise NotReady(f"FFC {fmt}: no fresh {season} sample (sample {start} to {end}, "
                       f"{meta.get('total_drafts', 0)} drafts, today {today})")
    players = data.get("players", [])
    seen = set()
    skill_count = 0
    for p in players:
        n = norm(p.get("name", ""))
        adp = float(p.get("adp", 0))
        if not n or n in seen or not math.isfinite(adp) or not 0 < adp < 999:
            raise ValueError(f"FFC {fmt}: invalid/duplicate player or ADP: {p}")
        seen.add(n)
        skill_count += p.get("position") in POSITIONS
    if skill_count < 100:
        raise NotReady(f"FFC {fmt}: only {skill_count} skill players in the {season} sample; refusing a partial board")
    return sorted(players, key=lambda p: (float(p["adp"]), norm(p["name"])))


def fetch_ffc(season=None, today=None, newer_than=None):
    """All three FFC formats for `season`, validated. An HTTP 4xx for a
    season newer than the board's (`newer_than`) means FFC has no data for
    it yet: NotReady, not an error."""
    season = season or current_season(today)
    out, samples, feeds = {}, {}, {}
    for fmt in FFC_FORMATS.values():
        url = f"https://fantasyfootballcalculator.com/api/v1/adp/{fmt}?teams={TEAMS}&year={season}"
        try:
            data = get_json(url)
        except urllib.error.HTTPError as e:
            if newer_than is not None and season > newer_than and 400 <= e.code < 500:
                raise NotReady(f"FFC {fmt}: HTTP {e.code} for {season}") from e
            raise
        feeds[fmt] = validate_ffc(data, fmt, today=today, season=season)
        samples[fmt] = {"url": url, **data["meta"]}
        for p in feeds[fmt]:
            out.setdefault(norm(p["name"]), {})[fmt] = p["adp"]
        print(f"FFC {fmt}: {len(feeds[fmt])} players; sample through {data['meta']['end_date']}")
    return out, samples, feeds


def build_board(previous, players, espn, sleeper, slp_field,
                team_feeds=None, sleeper_meta=None, fetched=""):
    """One format's board. Rows FFC prices take FFC's team. A row outside
    FFC's sample used to keep the team of whatever board it came from
    (Najee Harris stayed "LAC" on draft day while the PPR feed, his note
    and every depth chart had him on the Giants); now its team comes from
    the freshest source fetched today: another format's FFC row (team and
    bye), else Sleeper (team), else it is carried with Team_Src
    "previous". Team_Src / Team_Asof record which, for the bundle and the
    preflight. `team_feeds` maps norm name -> {team, bye, pos, src}."""
    old = {norm(r["Player"]): r for r in previous}
    team_feeds = team_feeds or {}
    sleeper_meta = sleeper_meta or {}
    rows, seen = [], set()
    # Keep overall positions, including picks spent on K/DST, but only show
    # skill players. ADP remains the raw average pick, not an ordinal rank.
    for rank, p in enumerate(players, 1):
        if p["position"] not in POSITIONS:
            continue
        n = norm(p["name"])
        seen.add(n)
        prior = old.get(n, {})
        rows.append({"Rank": str(rank), "Player": prior.get("Player", p["name"]),
                     "Team": p.get("team") or "", "Bye": str(p.get("bye") or ""),
                     "POS": p["position"], "ADP": str(p["adp"]),
                     "Team_Src": "ffc", "Team_Asof": fetched})
    for n, row in old.items():
        if n in seen:
            continue
        row = {**row, "Rank": "", "ADP": ""}
        feed = team_feeds.get(n)
        meta = sleeper_meta.get(n)
        if feed and feed.get("team") and feed.get("pos") == row.get("POS"):
            row.update(Team=feed["team"], Bye=str(feed.get("bye") or ""),
                       Team_Src=feed.get("src", "ffc"), Team_Asof=fetched)
        elif meta and meta.get("team") and meta.get("pos") == row.get("POS"):
            if meta["team"] != row.get("Team"):
                row["Bye"] = ""          # the old team's bye is not his
            row.update(Team=meta["team"], Team_Src="sleeper", Team_Asof=fetched)
        else:
            row.update(Team_Src="previous", Team_Asof=row.get("Team_Asof", ""))
        rows.append(row)
    for row in rows:
        n = norm(row["Player"])
        # Absence is missing data, never permission to keep yesterday's value.
        row["ESPN_Rank"] = str(espn.get(n, ""))
        row["Sleeper_Rank"] = str(sleeper.get(n, {}).get(slp_field, ""))
        row["Sleeper_ADP"] = str(sleeper.get(n, {}).get(f"{slp_field}_value", ""))
    return rows


def team_disagreements(rows, sleeper_meta):
    """(player, board team, sleeper team) for every row whose same-day
    sources disagree; printed by update_csvs, never silently resolved."""
    out = []
    for r in rows:
        m = sleeper_meta.get(norm(r["Player"]))
        if (m and m.get("team") and m.get("pos") == r.get("POS")
                and r.get("Team") and m["team"] != r["Team"]
                and TEAM_ALIASES.get(m["team"], m["team"]) != TEAM_ALIASES.get(r["Team"], r["Team"])):
            out.append((r["Player"], r["Team"], r["Team_Src"], m["team"]))
    return out


def ffc_team_feeds(feeds):
    """norm name -> {team, bye, pos, src} from every FFC format's feed,
    standard first, so an unranked row can take today's team from
    another format's sample."""
    out = {}
    for fmt in ("standard", "half-ppr", "ppr"):
        for p in feeds.get(fmt, []):
            if p.get("team") and p.get("position") in POSITIONS:
                out.setdefault(norm(p["name"]), {
                    "team": p["team"], "bye": p.get("bye") or "", "pos": p["position"],
                    "src": {"standard": "ffc_std", "half-ppr": "ffc_half", "ppr": "ffc_ppr"}[fmt]})
    return out


def update_csvs(espn, sleeper, feeds, samples, sleeper_meta=None, season=None):
    season = season or current_season()
    boards = {}
    fetched = datetime.now(timezone.utc).date().isoformat()
    team_feeds = ffc_team_feeds(feeds)
    for fname, slp_field in FORMATS.items():
        with open(RANKS / fname, newline="", encoding="utf-8") as f:
            previous = list(csv.DictReader(f))
        boards[fname] = build_board(previous, feeds[FFC_FORMATS[fname]], espn, sleeper,
                                    slp_field, team_feeds, sleeper_meta, fetched)
    for player, team, src, slp in team_disagreements(boards["std_with_depth.csv"],
                                                     sleeper_meta or {}):
        print(f"TEAM DISAGREEMENT: {player}: board {team} ({src}) vs Sleeper {slp}")
    # All primary feeds and all board transformations have succeeded.
    for fname, rows in boards.items():
        path = RANKS / fname
        temporary = path.with_suffix(".csv.tmp")
        with temporary.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["Rank", "Player", "Team", "Bye", "POS",
                                             "ESPN_Rank", "Sleeper_Rank", "ADP",
                                             "Sleeper_ADP", "Team_Src", "Team_Asof"],
                               lineterminator="\n", extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        temporary.replace(path)
        print(f"{fname}: {sum(bool(r['Rank']) for r in rows)} ranked; "
              f"{sum(not r['Rank'] for r in rows)} without current FFC ADP")
    metadata = {
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "season": season, "board_source": "Fantasy Football Calculator",
        "board_kind": "12-team mock-draft ADP", "formats": samples,
        "espn": "Overall ADP order; not standard-only and not draft-room order",
        "sleeper": "Per-format ADP order; values of 999 are excluded",
        "missing": "Blank ranks/ADP mean outside the current source sample",
        "team": ("Team_Src says where each row's team came from: ffc (this "
                 "format's sample), ffc_std/ffc_half/ffc_ppr (another format's "
                 "sample, same fetch), sleeper (same fetch), previous (carried "
                 "from the last board; Team_Asof is when that was current)"),
    }
    (RANKS / "SOURCES.json").write_text(json.dumps(metadata, indent=2) + "\n")


def write_snapshot(espn, sleeper, sleeper_meta, ffc, season=None):
    """One tracked CSV joining all sources: our STD board players first, then
    any other player inside Sleeper's top-300 STD ADP (so the site's
    model-vs-market join covers deep QB/TE the 225-player board omits)."""
    with open(RANKS / "std_with_depth.csv", newline="", encoding="utf-8") as f:
        board = list(csv.DictReader(f))
    rows = [(row["Player"], row["Team"], row["POS"], norm(row["Player"]))
            for row in board]
    on_board = {r[3] for r in rows}
    extras = [(m["display"], m["team"], m["pos"], n)
              for n, m in sleeper_meta.items()
              if n not in on_board and sleeper.get(n, {}).get("adp_std", 9999) <= 300]
    extras.sort(key=lambda r: sleeper[r[3]]["adp_std"])
    snapshot = snapshot_path(season or current_season())
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    with open(snapshot, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["player", "team", "pos", "espn",
                    "sleeper_std", "sleeper_half", "sleeper_ppr",
                    "ffc_std", "ffc_half", "ffc_ppr"])
        for display, team, pos, n in rows + extras:
            s, c = sleeper.get(n, {}), ffc.get(n, {})
            w.writerow([
                display, team, pos, espn.get(n, ""),
                s.get("adp_std", ""), s.get("adp_half_ppr", ""), s.get("adp_ppr", ""),
                c.get("standard", ""), c.get("half-ppr", ""), c.get("ppr", ""),
            ])
    print(f"wrote {snapshot.relative_to(ROOT)} "
          f"({len(rows)} board + {len(extras)} extra players)")


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--season", type=int, help="season to fetch (default: calendar year of today)")
    ap.add_argument("--today", help=argparse.SUPPRESS)          # tests: YYYY-MM-DD
    args = ap.parse_args([] if argv is None else argv)
    today = date.fromisoformat(args.today) if args.today else datetime.now(timezone.utc).date()
    season = args.season or current_season(today)
    on_disk, fetched_at = board_season_on_disk()
    print(f"asking FFC for season {season} (calendar year of {today}); the board on disk is "
          f"season {on_disk} (fetched {fetched_at})")
    try:
        ffc, samples, feeds = fetch_ffc(season, today, on_disk)
    except NotReady as e:
        print(f"NO FRESH PRICES: {e}\nNothing written: the board stays on season {on_disk} "
              f"(fetched {fetched_at}). It moves to {season} once FFC has a fresh {season} sample.")
        return 0
    espn = fetch_espn(season)
    sleeper, sleeper_meta = fetch_sleeper(season)
    if not espn and not sleeper:
        sys.exit("ERROR: both ESPN and Sleeper fetches failed; nothing updated")
    update_csvs(espn, sleeper, feeds, samples, sleeper_meta, season)
    write_snapshot(espn, sleeper, sleeper_meta, ffc, season)
    print(f"board season {season}" + (f" (rolled over from {on_disk})" if on_disk and on_disk != season else ""))
    print("\nNext: python3 build_deploy.py  (then commit + push to redeploy)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
