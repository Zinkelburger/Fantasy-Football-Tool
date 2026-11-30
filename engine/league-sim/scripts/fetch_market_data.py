"""Fetch the market/roster data used by analysis/player_model.py.

Sources (all public nflverse releases, github.com/nflverse/nflverse-data):
- contracts: OverTheCap contract data incl. per-season cap hits
- draft_picks: draft capital (round/overall) per player
- combine: measurables
- roster_{year}: seasonal rosters (age, experience, team)

Files land in data/market/. Rosters run from 2017 through the latest
season: the later of the draft board's season (data/ranks/SOURCES.json
via engine/draft_board.py board_season, as webapp/build_data.py and
analysis/position_room.py use) and the calendar year. Never a year
written in this file.

Refresh rules:
- "living" files are re-downloaded every run: contracts, draft_picks,
  combine, games.csv, qb_elos.csv and the two newest rosters (they keep
  changing through a season and the following spring);
- older rosters are frozen and skipped when present (`--all` refetches
  them too);
- each download goes to a .part file and replaces the old file only when
  complete, so a failed download never truncates a good file;
- the script exits 1 if any download failed, except a roster for a
  season after the board's that nflverse has not published yet (that is
  reported as "not yet published").

  scripts/fetch_market_data.py [--all] [--list]
"""
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent.parent
sys.path.insert(0, str(ROOT.parent))                    # engine/
import draft_board as dbd                               # noqa: E402

BASE = "https://github.com/nflverse/nflverse-data/releases/download"
OUT = ROOT / "data" / "market"
FIRST_ROSTER = 2017


def latest_season():
    """Board season (SOURCES.json) or the calendar year, whichever is later."""
    board = dbd.board_season(dbd.load_rank_sources(str(REPO / "data" / "ranks")))
    return max(board or 0, dbd.current_season())

FILES = [
    ("contracts/historical_contracts.parquet", "historical_contracts.parquet"),
    ("draft_picks/draft_picks.parquet", "draft_picks.parquet"),
    ("combine/combine.parquet", "combine.parquet"),
] + [(f"rosters/roster_{y}.parquet", f"roster_{y}.parquet")
     for y in range(FIRST_ROSTER, latest_season() + 1)]

# full-URL extras: game results + Vegas lines (Lee Sharpe/nflverse) and
# nfelo's QB Elo (greerreNFL/nfeloqb)
EXTRAS = [
    ("https://github.com/nflverse/nfldata/raw/master/data/games.csv",
     "games.csv"),
    ("https://raw.githubusercontent.com/greerreNFL/nfeloqb/main/qb_elos.csv",
     "qb_elos.csv"),
]


def is_living(name, latest):
    if not name.startswith("roster_"):
        return True
    return int(name[7:11]) >= latest - 1


def is_optional(name):
    """A roster for a season later than the board's may not exist yet."""
    if not name.startswith("roster_"):
        return False
    board = dbd.board_season(dbd.load_rank_sources(str(REPO / "data" / "ranks")))
    return board is not None and int(name[7:11]) > board


def plan(refetch_all=False, out=None):
    """[(url, dst, action)] with action 'fetch' or 'have'."""
    out = Path(out or OUT)
    latest = latest_season()
    rows = []
    for url, name in [(f"{BASE}/{rel}", name) for rel, name in FILES] + EXTRAS:
        dst = out / name
        act = "fetch" if (refetch_all or not dst.exists()
                          or is_living(name, latest)) else "have"
        rows.append((url, dst, act))
    return rows


def main(argv=None, out=None, retrieve=None):
    argv = sys.argv[1:] if argv is None else argv
    retrieve = retrieve or urllib.request.urlretrieve
    out = Path(out or OUT)
    out.mkdir(parents=True, exist_ok=True)
    failed = []
    for url, dst, act in plan("--all" in argv, out):
        if act == "have" or "--list" in argv:
            print(f"{act:7s} {dst.name}")
            continue
        part = dst.with_name(dst.name + ".part")
        try:
            retrieve(url, part)
            part.replace(dst)
            print(f"fetched {dst.name} ({dst.stat().st_size // 1024} KB)")
        except Exception as e:              # noqa: BLE001 - report every failure
            part.unlink(missing_ok=True)
            if is_optional(dst.name) and not dst.exists():
                print(f"not yet published {dst.name}: {e}")
                continue
            kept = " (kept the existing file)" if dst.exists() else ""
            print(f"FAILED  {dst.name}: {e}{kept}", file=sys.stderr)
            failed.append(dst.name)
    if failed:
        print(f"ERROR: {len(failed)} download(s) failed: {', '.join(failed)}",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
