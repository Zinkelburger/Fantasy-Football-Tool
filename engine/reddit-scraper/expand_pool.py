#!/usr/bin/env python3
"""Add every player on the current ESPN depth charts to the resolver's pool.

The pool is a FantasyPros draft export: 337 players who were draftable in
August. By week 8 the players a weekly question is about are often not in it
— Jonah Coleman and Omar Cooper were, Kendrick Bourne and Bam Knight were not
— and a player outside the pool gets no surname or nickname search terms in
research_brief and no team for the resolver's context scoring.

data/weekly/depth_<season>.csv is the ESPN depth-chart snapshot the weekly build
already saves (QB/RB/WR/TE with team and depth rank). Every player on it who
is not already in the pool is appended with:

    Average_ADP  999      never drafted; ADP tie-breaks keep favouring the
                          draftable player who shares the surname
    POS          <pos>99  position with a sentinel positional rank
    Depth        <pos><rank>, Depth_Rank <rank>   from the snapshot
    Bye          the team's bye as the pool already records it
    espn_id      kept for later identity work; blank on the original rows

Players already in the pool are matched by the same suffix/punctuation-blind
key refresh_pool.py uses ("Marvin Harrison Jr." is "Marvin Harrison"). Rows
are only ever added here; teams are corrected by refresh_pool.py afterwards.

Before writing, the would-be pool is checked against the resolver's
invariants (resolve_names.pool_invariant_violations); any violation prints
the problems and exits 2 without writing.

    python expand_pool.py --dry-run
    python expand_pool.py
"""
import argparse
import csv
import pathlib
import re
import sys
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import resolve_names as R  # noqa: E402  (stdlib-only at import)

POOL = R.POOL_CSV
META = R.POOL_META
ROOT = R.ROOT
SOURCES = R.SOURCES
DEPTH_TEMPLATE = R.DEPTH_TEMPLATE
ADP_TEMPLATE = R.ADP_TEMPLATE
DEPTH = None      # tests may pin a file; otherwise derived from the season
SUFFIX = re.compile(r"\s+(?:Jr\.?|Sr\.?|II|III|IV|V)$", re.I)
POSITIONS = ("QB", "RB", "WR", "TE", "K")


def pool_season(sources=None):
    """The current season (resolve_names.current_season: data/ranks/SOURCES.json)."""
    return R.current_season(sources or SOURCES)


def season_inputs(season, need_depth=True):
    """(depth snapshot, recorded pool provenance) for a season.

    Refuses (SystemExit) rather than fall back to last year's files when the
    season's depth snapshot is missing (only if need_depth), or when the pool
    was not built for this season: combined_with_depth.meta.json must record
    `season` == season, which only build_pool.py writes. A FantasyPros file
    for the season merely existing is not enough; the pool has to be rebuilt
    from it."""
    depth = ROOT / DEPTH_TEMPLATE.format(season=season)
    meta = R.read_pool_meta(META)
    problems = []
    if need_depth and not depth.exists():
        problems.append(f"no {season} depth snapshot at {depth.relative_to(ROOT)}; "
                        f"run the weekly build for {season} first")
    if meta.get("season") != season:
        what = (f"was built for {meta['season']} from {meta.get('source')}" if meta.get("season")
                else f"has no provenance record ({META.name})")
        problems.append(f"{POOL.name} {what}, not {season}: download "
                        f"{ADP_TEMPLATE.format(season=season)} and run "
                        f"build_pool.py --season {season} first")
    if problems:
        raise SystemExit("REFUSING: " + "; ".join(problems))
    return depth, meta


def key(name):
    return SUFFIX.sub("", str(name)).lower().replace("'", "").replace(".", "").strip()


def expand(pool_rows, depth_rows):
    """Return (new_rows, skipped) without touching disk."""
    have = {key(r["Player"]) for r in pool_rows}
    byes = {R.normalize_team(r["Team"]): r["Bye"] for r in pool_rows
            if R.normalize_team(r.get("Team"))
            and str(r.get("Bye", "")).strip() not in ("", "nan")}
    fields = list(pool_rows[0].keys())
    new, skipped = [], Counter()
    for d in depth_rows:
        name = " ".join(str(d.get("player_name", "")).split())
        pos = str(d.get("pos_abb", "")).upper()
        if not name:
            skipped["blank name"] += 1
            continue
        if pos not in POSITIONS:
            skipped[f"position {pos or '?'}"] += 1
            continue
        k = key(name)
        if k in have:
            skipped["already in pool"] += 1
            continue
        have.add(k)
        rank = str(d.get("pos_rank", "")).strip() or "9"
        row = {f: "" for f in fields}
        team = R.normalize_team(d.get("team"))      # ESPN writes JAX, LA
        row.update({"Player": name, "Team": team, "Bye": byes.get(team, ""),
                    "POS": f"{pos}99", "Average_ADP": "999", "Depth": f"{pos}{rank}",
                    "Depth_Rank": rank, "Nickname": ""})
        if "espn_id" in row:
            row["espn_id"] = d.get("espn_id", "")
        new.append(row)
    return new, skipped


def refuse_if_unsafe(rows):
    """Exit non-zero, writing nothing, if the pool would break a resolver
    invariant (resolve_names.pool_invariant_violations): a duplicate full
    name, a full name or nickname that no longer resolves to its owner, a
    non_players.json entry that is now a pool player, or a curated first name
    that a newcomer shares. Each needs a person, not a script."""
    import resolve_names
    problems = resolve_names.check_pool_rows(rows)
    if problems:
        print(f"REFUSING to write {POOL.name}: {len(problems)} resolver invariant "
              f"violation(s):", file=sys.stderr)
        for p in problems[:40]:
            print(f"  - {p}", file=sys.stderr)
        if len(problems) > 40:
            print(f"  ... and {len(problems) - 40} more", file=sys.stderr)
        raise SystemExit(2)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--season", type=int, help="default: data/ranks/SOURCES.json season")
    args = ap.parse_args(argv)
    season = args.season or pool_season()
    depth_path, meta = season_inputs(season, need_depth=DEPTH is None)
    if DEPTH is not None:
        depth_path = pathlib.Path(DEPTH)
        if not depth_path.exists():
            raise SystemExit(f"no depth snapshot at {depth_path}")
    print(f"season {season}: depth {depth_path.name}, pool built for {meta['season']} "
          f"from {meta.get('source')}")
    pool_rows = list(csv.DictReader(POOL.open(encoding="utf-8", newline="")))
    depth_rows = list(csv.DictReader(depth_path.open(encoding="utf-8", newline="")))
    fields = list(pool_rows[0].keys())
    if "espn_id" not in fields:
        fields.append("espn_id")
        for r in pool_rows:
            r["espn_id"] = ""
    new, skipped = expand(pool_rows, depth_rows)
    print(f"{len(pool_rows)} pool rows, {len(depth_rows)} depth rows -> {len(new)} to add; "
          + ", ".join(f"{v} {k}" for k, v in sorted(skipped.items())))
    if new:
        print("  " + ", ".join(f"{r['Player']} ({r['Team']} {r['Depth']})" for r in new[:8])
              + (" ..." if len(new) > 8 else ""))
    if args.dry_run or not new:
        print("--dry-run: nothing written." if args.dry_run else "nothing to write.")
        return 0
    refuse_if_unsafe(pool_rows + new)
    with POOL.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(pool_rows + new)
    print(f"wrote {POOL.name}: {len(pool_rows) + len(new)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
