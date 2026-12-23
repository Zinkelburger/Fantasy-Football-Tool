"""Where a player sits in his own team's position room on the draft board.

Is he his team's WR1, how far back is the next one, and did his team
spend a real pick at his position this year? All of it is knowable on
draft day: preseason ADP + that season's roster + that year's draft.

This is **description, not prediction**. The room order is read off ADP,
so it is not a disagreement with the market — finding 25 measured the
room features adding nothing on top of ADP as a ranking input. What it
is good for is telling a drafter who a player has to beat out, which the
ADP number alone does not say.

It lives in its own file because it outlived the projection model it was
born in: that model is retired (see archive/season-projection-model/),
but the room readout still ships in the draft tool's player note.

Season: the board's season S (data/ranks/SOURCES.json `season`, else the
year of its fetched_at; engine/draft_board.py board_season), the same
season webapp/build_data.py stamps on the bundle and looks the room files
up by. Never a year written in this file. Teams and prices for S come
from engine/draft_board.py (the board's freshest-dated team and its price
chain), so the rooms — and the depth lines built on them — follow the
same team the draft tool shows, not the weeks-old roster snapshot.
Earlier seasons (player_model.py's history) use that season's roster and
the sim pool's ADP.

Usage: position_room.py      (writes the three per-format CSVs)
Output: data/market/position_room_<S>{,_half,_ppr}.csv
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from simfl.pool import build_pool                       # noqa: E402
from simfl.config import DEFAULT_SCORING                # noqa: E402
from simfl.data import norm_name                        # noqa: E402
from simfl.summer_teams import OUT as SUMMER            # noqa: E402
sys.path.insert(0, str(ROOT.parent))                    # engine/
import draft_board as dbd                               # noqa: E402

DATA = ROOT / "data"
MKT = DATA / "market"
REPO = ROOT.parent.parent
POSITIONS = ("QB", "RB", "WR", "TE")

MISS_ADP = 250.0      # off the draft board entirely
GAP_CAP = 200.0       # cap on ADP gaps so one outlier can't dominate
# PFR draft-table codes -> nflverse roster codes
PFR2NFL = {"GNB": "GB", "KAN": "KC", "LAR": "LA", "LVR": "LV",
           "NOR": "NO", "NWE": "NE", "SFO": "SF", "TAM": "TB"}
_FMT = {0.0: "std", 0.5: "half", 1.0: "ppr"}
_BOARD_FMT = {0.0: "STD", 0.5: "0.5PPR", 1.0: "PPR"}
ROOM_COLS = ("room_rank", "room_ahead", "room_ahead_gap", "room_behind",
             "room_behind_gap", "rook_pick", "rook_name")

SCORINGS = (("standard", 0.0), ("half PPR", 0.5), ("full PPR", 1.0))


def board_season(root=None):
    """The draft board's season (SOURCES.json), or None."""
    ranks = Path(root or REPO) / "data" / "ranks"
    return dbd.board_season(dbd.load_rank_sources(str(ranks)))


def output_name(season, ppr):
    """position_room_<season>{,_half,_ppr}.csv, the names build_data.py
    looks up (ROOM_TEMPLATE) from the bundle's season."""
    return f"position_room_{season}{dbd.FORMAT_SUFFIX[_BOARD_FMT[ppr]]}.csv"


def roster(year):
    """gsis_id -> team / position / name for one season's skill players.
    A season whose roster has not been fetched yet (scripts/
    fetch_market_data.py) falls back to the newest earlier one with a
    WARNING, as webapp/build_data.py does; the board's teams still win
    for every board player (board_members)."""
    rel, used, warn = dbd.season_file(
        str(REPO), str((MKT / "roster_{season}.parquet").relative_to(REPO)), year)
    if warn:
        print(f"WARNING: {warn}")
    r = pd.read_parquet(REPO / rel)
    r = r[r.position.isin(POSITIONS)].dropna(subset=["gsis_id"])
    r = r.drop_duplicates("gsis_id", keep="last")
    return r.set_index("gsis_id")[["team", "position", "full_name"]]


def adp_by_pid(year, ppr=0.0):
    """gsis_id -> preseason ADP for `year`.

    Past years come from the sim pool (the FFC board). The upcoming
    season has no stat lines yet, so the pool can't be built — it comes
    from the ADP snapshot engine/update_ranks.py writes, matched on
    name + position."""
    snap = MKT / f"adp_{year}.csv"
    if not snap.exists():
        # The pool needs that season's stat lines. Building it without a
        # local copy would make simfl fetch them over the network (and
        # for the upcoming season there are none), so stop and say why.
        if year >= (board_season() or year + 1) or not (DATA / f"weekly_{year}.parquet").exists():
            sys.exit(f"ERROR: no ADP for {year}: {snap.relative_to(ROOT)} is missing "
                     f"(engine/update_ranks.py writes it for the board season)"
                     + ("" if (DATA / f"weekly_{year}.parquet").exists() else
                        f" and data/weekly_{year}.parquet is not cached")
                     + ". Nothing written.")
        return {p.pid: p.adp for p in build_pool(year, DEFAULT_SCORING)
                if p.adp is not None}
    idx = {}
    for pid, r in roster(year).iterrows():
        if pd.notna(r.full_name):
            idx.setdefault((r.position, norm_name(r.full_name)), pid)
    fmt = _FMT[ppr]
    out = {}
    with open(snap, newline="") as f:
        for row in csv.DictReader(f):
            pid = idx.get((row["pos"], norm_name(row["player"])))
            if pid is None:
                continue
            for col in (f"ffc_{fmt}", f"sleeper_{fmt}"):
                try:
                    out[pid] = float(row[col])
                    break
                except (KeyError, TypeError, ValueError):
                    continue
    return out


def rookie_capital(year):
    """(team, position) -> (overall pick, name) for the earliest pick a
    team spent at that position in the `year` draft."""
    d = pd.read_parquet(MKT / "draft_picks.parquet")
    d = d[d.season == year]
    if d.empty:
        sys.exit(f"ERROR: data/market/draft_picks.parquet has no {year} NFL "
                 "draft rows, so rookie draft capital would silently be zero. "
                 "Refresh it with scripts/fetch_market_data.py. Nothing written.")
    out = {}
    for r in d.itertuples():
        k = (PFR2NFL.get(r.team, r.team), r.position)
        if k not in out or r.pick < out[k][0]:
            out[k] = (float(r.pick), r.pfr_player_name)
    return out


def board_members(year, ppr, ros, adp, root=None):
    """Room members for the upcoming draft: team and price for every
    roster player, with the draft board winning where it knows him.

    The roster parquet is a preseason snapshot (weeks older than the
    board on draft day), so a board player's team comes from
    engine/draft_board.py's freshest-dated-source resolver and his price
    from the board's price chain — the same team and price the draft
    tool shows. A board player missing from the roster (a late signing)
    still joins his room, under a 'board:' id. Returns
    (team, price, name) dicts keyed by id."""
    fmt = _BOARD_FMT[ppr]
    # Keyed again by this file's norm_name: the board's keeps hyphens, so
    # Jaxon Smith-Njigba would miss his roster row and join the room twice.
    resolved = {(norm_name(b["name"]), pos): b for (_, pos), b in
                dbd.resolve_boards(str(root or REPO))["formats"].get(fmt, {}).items()}
    out = {}
    seen = set()
    for pid, r in ros.iterrows():
        key = (norm_name(r.full_name) if pd.notna(r.full_name) else "", r.position)
        b = resolved.get(key)
        team = dbd.norm_team(r.team)
        price = adp.get(pid, MISS_ADP)
        if b is not None and key not in seen:      # first roster id wins, as in adp_by_pid
            seen.add(key)
            team = b["team"] or team
            if b["price"] is not None:
                price = b["price"]
        out[pid] = {"team": team, "price": price, "name": r.full_name,
                    "pos": r.position}
    for key, b in resolved.items():
        if key not in seen and b["team"] and key[1] in POSITIONS:
            out[f"board:{key[0]}:{key[1]}"] = {
                "team": b["team"], "pos": key[1], "name": b["name"],
                "price": b["price"] if b["price"] is not None else MISS_ADP}
    return out


def room_standing(year, ppr=0.0, root=None):
    """id -> his standing in his own team's position room."""
    ros = roster(year)
    adp = adp_by_pid(year, ppr)
    rook = {(dbd.norm_team(t), p): v for (t, p), v in rookie_capital(year).items()}
    if year == board_season(root):      # the upcoming draft: the board's teams
        members = board_members(year, ppr, ros, adp, root)
    else:
        # a season's roster file has the team he ended it with; drafted men get their draft-day team
        then = {norm_name(n): t[0] for n, t in json.loads(SUMMER.read_text()).get(str(year), {}).items()}
        members = {pid: {"team": dbd.norm_team(then.get(norm_name(r.full_name), r.team)), "pos": r.position, "name": r.full_name,
                         "price": adp.get(pid, MISS_ADP)}
                   for pid, r in ros.iterrows()}
    name = {pid: m["name"] for pid, m in members.items()}

    rooms = {}
    for pid, m in members.items():
        rooms.setdefault((m["team"], m["pos"]), []).append((m["price"], pid))

    out = {}
    for (team, pos), mates in rooms.items():
        mates.sort()
        rp, rn = rook.get((team, pos), (300.0, ""))
        for i, (own, pid) in enumerate(mates):
            ahead = mates[i - 1] if i else None
            behind = mates[i + 1] if i + 1 < len(mates) else None
            drafted = own < MISS_ADP
            has_behind = behind is not None and behind[0] < MISS_ADP
            out[pid] = dict(
                room_rank=i + 1,
                room_ahead=name.get(ahead[1], "") if ahead else "",
                room_ahead_gap=(round(min(GAP_CAP, own - ahead[0]))
                                if ahead and drafted else ""),
                room_behind=name.get(behind[1], "") if has_behind else "",
                room_behind_gap=(round(min(GAP_CAP, behind[0] - own))
                                 if has_behind and drafted else ""),
                rook_pick=int(rp) if rp < 300 else "",
                rook_name=rn if rp < 300 else "",
                # ln of the earliest pick spent at his position; the one
                # depth-chart read that is NOT taken off the ADP board.
                tm_rook_pick=float(np.log(rp)),
            )
    return out


def main():
    season = board_season()
    if not season:
        sys.exit("ERROR: no season: data/ranks/SOURCES.json has neither `season` "
                 "nor fetched_at (run engine/update_ranks.py)")
    ros = roster(season)
    for label, ppr in SCORINGS:
        members = board_members(season, ppr, ros, adp_by_pid(season, ppr))
        rooms = room_standing(season, ppr)
        dst = MKT / output_name(season, ppr)
        with open(dst, "w", newline="") as f:
            w = csv.writer(f)
            # board_sha256 ties the file to the board it was priced from
            # (build_data.py and the preflight compare it to the board).
            sha = dbd.sha256_file(REPO / "data" / "ranks" / dbd.FORMATS[_BOARD_FMT[ppr]])
            w.writerow(["name", "pos", "team", *ROOM_COLS, "board_sha256"])
            n = 0
            for pid, m in members.items():
                d = rooms.get(pid)
                if d is None or pd.isna(m["name"]):
                    continue
                w.writerow([m["name"], m["pos"], m["team"],
                            *(d[c] for c in ROOM_COLS), sha])
                n += 1
        print(f"{label:9s} {n:4d} players -> {dst.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
