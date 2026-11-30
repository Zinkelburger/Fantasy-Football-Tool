#!/usr/bin/env python3
"""Build the resolver's player pool for a season from that season's
FantasyPros overall-ADP export, and record where it came from.

    python build_pool.py --dry-run            # season from data/ranks/SOURCES.json
    python build_pool.py --season 2027
    python build_pool.py --season 2027 --source path/to/export.csv

Writes combined_with_depth.csv and combined_with_depth.meta.json:

    {"season": <season>, "source": "FantasyPros_<season>_Overall_ADP_Rankings.csv",
     "source_sha256": "...", "built_at": "2027-08-14T...Z", "rows": 340}

expand_pool.py and refresh_pool.py refuse to touch a pool whose recorded
season is not the current one, and resolve_names.load_pool warns, so last
season's ADP, depth order and teams cannot carry into the next season
unnoticed. Run this once a season, after downloading the export, then
expand_pool.py (depth-chart players) and refresh_pool.py (live teams).

The parsing is build_player_csv.py's (deleted 2026-11-30), less its draft-board
outputs, which the draft tool now builds itself:

  - export format: Rank,"Player (Bye)",POS,Sleeper,RTSports,AVG,Real-Time;
    the player cell is "Jahmyr Gibbs   DET (6)", a free agent a bare name;
  - suffixes are stripped from names (the pool has always been suffix-free;
    the resolver reads true suffixes from the depth chart);
  - Depth (RB1, WR2...) is ADP order within (team, position);
  - Nickname is carried over from the previous pool by name.

Team codes go through resolve_names.normalize_team, and the result must pass
resolve_names.pool_invariant_violations before anything is written.
"""
import argparse
import csv
import datetime
import hashlib
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import resolve_names as R  # noqa: E402

POOL = R.POOL_CSV
META = R.POOL_META
FIELDS = ["Player", "Team", "Bye", "POS", "Average_ADP", "Depth", "Depth_Rank",
          "Nickname", "espn_id"]
SUFFIX_RE = re.compile(r"\s+(?:Jr\.?|Sr\.?|II|III|IV|V)$", re.IGNORECASE)
PLAYER_RE = re.compile(r"^(?P<name>.+?)\s{2,}(?P<team>[A-Z]{2,3})\s+\((?P<bye>\d+)\)$")


def clean_name(name):
    # Whitespace kept as exported: a defense's pool name is literally
    # "Houston Texans DST   (8)" and other tools key on that string.
    return SUFFIX_RE.sub("", str(name)).strip()


def parse_export(path):
    """Rows of the pool, ADP order, from a FantasyPros overall-ADP export."""
    with open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        player_col = next((c for c in reader.fieldnames or () if c.startswith("Player")), None)
        if not player_col or "AVG" not in (reader.fieldnames or ()) or "POS" not in reader.fieldnames:
            raise SystemExit(f"{path}: not a FantasyPros overall-ADP export "
                             f"(columns {reader.fieldnames})")
        raw = list(reader)
    rows = []
    for r in raw:
        try:
            adp = float(r.get("AVG") or "")
        except ValueError:
            continue
        cell = str(r[player_col])
        m = PLAYER_RE.match(str(r[player_col]).strip())
        if m:
            name, team, bye = clean_name(m.group("name")), R.normalize_team(m.group("team")), m.group("bye")
        else:
            name, team, bye = clean_name(cell), "", ""
        if not name:
            continue
        rows.append({"Player": name, "Team": team, "Bye": bye,
                     "POS": (r.get("POS") or "UNK").strip() or "UNK", "Average_ADP": adp})
    rows.sort(key=lambda x: x["Average_ADP"])
    seen = {}
    for x in rows:
        base = re.sub(r"\d+", "", x["POS"])
        if x["Team"]:
            seen[(x["Team"], base)] = seen.get((x["Team"], base), 0) + 1
            rank = seen[(x["Team"], base)]
        else:
            rank = 0
        x["Depth_Rank"] = rank
        x["Depth"] = f"{base}{rank}"
        x["Average_ADP"] = f"{x['Average_ADP']:g}"
    return rows


def carry_nicknames(rows, previous):
    """Nickname column from the previous pool, matched by suffix-free name."""
    nick = {}
    for r in previous:
        n = str(r.get("Nickname") or "").strip()
        if n and n.lower() != "nan":
            nick[clean_name(r["Player"]).lower()] = n
    for r in rows:
        r["Nickname"] = nick.get(r["Player"].lower(), "")
        r["espn_id"] = ""
    return sum(1 for r in rows if r["Nickname"])


def write_pool(rows, season, source, pool=None, meta=None, now=None):
    pool, meta = pathlib.Path(pool or POOL), pathlib.Path(meta or META)
    with pool.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    record = {
        "season": int(season),
        "source": pathlib.Path(source).name,
        "source_sha256": hashlib.sha256(pathlib.Path(source).read_bytes()).hexdigest(),
        "built_at": (now or datetime.datetime.now(datetime.timezone.utc)).isoformat(timespec="seconds"),
        "rows": len(rows),
        "built_by": "build_pool.py",
    }
    meta.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    return record


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--season", type=int, help="default: data/ranks/SOURCES.json season")
    ap.add_argument("--source", help=f"default: {R.ADP_TEMPLATE} beside this script")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    season = args.season or R.current_season()
    source = pathlib.Path(args.source) if args.source else HERE / R.ADP_TEMPLATE.format(season=season)
    if not source.exists():
        raise SystemExit(f"REFUSING: no {season} FantasyPros export at {source}; download the "
                         f"overall ADP export for {season} first")
    if args.source and str(season) not in source.name:
        print(f"WARNING: {source.name} does not name {season}; check it is that season's export",
              file=sys.stderr)
    rows = parse_export(source)
    previous = []
    if POOL.exists():
        with POOL.open(encoding="utf-8", newline="") as fh:
            previous = list(csv.DictReader(fh))
    carried = carry_nicknames(rows, previous)
    print(f"season {season}: {len(rows)} players from {source.name}; "
          f"{sum(1 for r in rows if not r['Team'])} free agents; {carried} nicknames carried over")
    problems = R.check_pool_rows(rows)
    if problems:
        print(f"REFUSING to write {POOL.name}: {len(problems)} resolver invariant violation(s):",
              file=sys.stderr)
        for p in problems[:40]:
            print(f"  - {p}", file=sys.stderr)
        raise SystemExit(2)
    if args.dry_run:
        print("--dry-run: nothing written.")
        return 0
    rec = write_pool(rows, season, source)
    print(f"wrote {POOL.name} ({rec['rows']} rows) and {META.name}; now run expand_pool.py "
          f"and refresh_pool.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
