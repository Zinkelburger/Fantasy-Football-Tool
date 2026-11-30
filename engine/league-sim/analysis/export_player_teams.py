"""Export player -> team for the draft board's season, for the site build.

site/build_site.py needs a team for every board player (the per-player
offense readout), but it must stay stdlib-only — it runs as the
Cloudflare Pages build command — so it can't read the roster parquet.
This writes the fantasy-relevant slice as a small tracked CSV instead.
Re-run after refreshing the roster parquet (scripts/fetch_market_data.py).

Season: the board's season S (data/ranks/SOURCES.json via
engine/draft_board.py board_season, else the calendar year), as
analysis/position_room.py and webapp/build_data.py use. Reads
roster_<S>.parquet and writes player_teams_<S>.csv. If roster_<S> has
not been fetched yet it stops (exit 1) naming the missing file and
writes nothing: it never writes one season's file from another season's
roster, nor rewrites an older season's file.

Run:  venv/bin/python analysis/export_player_teams.py
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent.parent
MKT = ROOT / "data" / "market"
sys.path.insert(0, str(ROOT.parent))                    # engine/
import draft_board as dbd                               # noqa: E402


def board_season():
    s = dbd.board_season(dbd.load_rank_sources(str(REPO / "data" / "ranks")))
    return s or dbd.current_season()


def main(out_dir=MKT, season=None, mkt=MKT):
    season = season or board_season()
    src = Path(mkt) / f"roster_{season}.parquet"
    if not src.exists():
        raise SystemExit(
            f"ERROR: {src.name} missing in {Path(mkt)} (board season {season}). "
            "Run scripts/fetch_market_data.py once nflverse publishes the "
            f"{season} roster. Nothing written.")
    r = pd.read_parquet(src)[["full_name", "position", "team"]].dropna()
    r = r[r.position.isin(("QB", "RB", "WR", "TE"))] \
        .rename(columns={"full_name": "name", "position": "pos"}) \
        .drop_duplicates(subset=["name", "pos"]) \
        .sort_values(["pos", "name"])
    dst = Path(out_dir) / f"player_teams_{season}.csv"
    r.to_csv(dst, index=False)
    print(f"{len(r)} players -> {dst}")
    return dst


if __name__ == "__main__":
    main()
