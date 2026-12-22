#!/usr/bin/env python3
"""Correct the pool's Team and Bye columns against Sleeper's live roster.

The pool comes from a FantasyPros overall-ADP export, which is a manual
download and therefore a snapshot. 2026's was taken 2026-08-10, before final
roster cuts, and by early September it was wrong in ways that matter:

  - Keenan Allen was still listed LAC after signing with Indianapolis. The
    corpus had already noticed — 76 of his 77 mentions in team subreddits
    landed in r/Colts — but the resolver scores candidates partly on team, so
    a stale team makes it worse at exactly the players in the news.
  - Six players carried no team at all, because they were free agents when the
    export was taken: Diggs, Ekeler, Tyreek Hill, Mattison, Kareem Hunt, Mixon.

Sleeper's player endpoint is public, needs no key, and carries team, position
and roster status for every NFL player. It cannot replace the ADP export —
it has no ADP and no notion of who is draftable — so this does not rebuild the
pool. It corrects the two columns the export gets stale on, and reports the
players Sleeper no longer has on an active roster, which is a decision for a
person rather than a script.

    python refresh_pool.py --dry-run     # report only
    python refresh_pool.py               # write combined_with_depth.csv

Before writing, the pool is checked against the resolver's invariants
(resolve_names.pool_invariant_violations); any violation prints the problems
and exits 2 without writing. Last, the list of other NFL players
(wordlist/nfl_names.txt.gz) is rebuilt for this pool by make_nfl_names.py.
"""

import argparse
import csv
import json
import pathlib
import re
import sys
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
POOL = HERE / "combined_with_depth.csv"
SLEEPER = "https://api.sleeper.app/v1/players/nfl"
SUFFIX = re.compile(r"\s+(?:Jr\.?|Sr\.?|II|III|IV|V)$", re.I)

# Sleeper, ESPN and FantasyPros abbreviate the same franchises differently.
# Every code goes through resolve_names.normalize_team, the one table the
# resolver's TEAM_WORDS, the registry and the pool share.
def same_team(a, b):
    import resolve_names as R
    return R.normalize_team(a) == R.normalize_team(b)


def key(name):
    return SUFFIX.sub("", str(name)).lower().replace("'", "").replace(".", "").strip()


def fetch():
    with urllib.request.urlopen(SLEEPER, timeout=120) as r:
        return json.loads(r.read())


def refuse_if_unsafe(rows):
    """Exit non-zero, writing nothing, if the pool breaks a resolver invariant
    (resolve_names.pool_invariant_violations). A team change cannot break a
    name rule, so a failure here means the file was already unsafe — a hand
    edit, a duplicate row — and a person has to look."""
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


def refresh_nfl_names():
    """Rebuild the list of other NFL players for the pool as it now stands
    (make_nfl_names.py), whether or not a team changed. It exits non-zero,
    leaving the old list and its warning, when nflverse cannot be read."""
    import make_nfl_names
    make_nfl_names.main([])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--season", type=int, help="default: data/ranks/SOURCES.json season")
    args = ap.parse_args(argv)
    # Same season source and same refusal as expand_pool.py: correcting teams
    # on last season's pool would make a stale pool look current.
    import expand_pool
    season = args.season or expand_pool.pool_season()
    _, meta = expand_pool.season_inputs(season, need_depth=False)
    print(f"season {season}: pool built for {meta['season']} from {meta.get('source')}")

    rows = list(csv.DictReader(POOL.open(encoding="utf-8")))
    live = {}
    for v in fetch().values():
        n = v.get("full_name")
        if not n or not v.get("position"):
            continue
        # Prefer a rostered entry when two players share a name.
        k = (key(n), v["position"])
        if k not in live or (v.get("team") and not live[k].get("team")):
            live[k] = v

    # Bye weeks are a property of the team, and the export already knows them
    # for every team that has a rostered player in the pool.
    import resolve_names as R
    byes = {R.normalize_team(r["Team"]): r["Bye"] for r in rows
            if R.normalize_team(r.get("Team"))
            and str(r.get("Bye", "")).strip() not in ("", "nan")}

    changed, filled, gone, unmatched = [], [], [], []
    for r in rows:
        name, pos = r["Player"], str(r.get("POS", ""))[:2].upper()
        if "DST" in name or pos.startswith("K") or pos == "DS":
            continue                       # Sleeper models kickers and
                                           # defenses differently
        v = live.get((key(name), pos))
        if v is None:
            unmatched.append(name)
            continue
        old = str(r.get("Team", "")).strip()
        new = R.normalize_team(v.get("team"))
        if not new:
            gone.append((name, old, v.get("status") or "no team"))
            continue
        if old in ("", "nan"):
            filled.append((name, new))
        elif same_team(old, new):
            continue                       # same franchise, different spelling
        else:
            changed.append((name, old, new))
        r["Team"] = new
        if byes.get(new):
            r["Bye"] = byes[new]

    print(f"{len(rows)} pool rows checked against {len(live)} Sleeper entries\n")
    if changed:
        print(f"team CHANGED ({len(changed)}):")
        for n, o, w in changed:
            print(f"   {n:26} {o:>4} -> {w}")
    if filled:
        print(f"\nteam FILLED IN ({len(filled)}):")
        for n, w in filled:
            print(f"   {n:26}      -> {w}")
    if gone:
        print(f"\nNOT ON A ROSTER per Sleeper ({len(gone)}) — decide by hand, "
              f"left untouched:")
        for n, o, s in gone:
            print(f"   {n:26} {o:>4}    {s}")
    if unmatched:
        print(f"\nno Sleeper match ({len(unmatched)}): {', '.join(unmatched[:12])}"
              + (" ..." if len(unmatched) > 12 else ""))

    if args.dry_run:
        print("\n--dry-run: nothing written.")
        return
    if not (changed or filled):
        print("\nno team to correct.")
        refresh_nfl_names()
        return
    refuse_if_unsafe(rows)
    with POOL.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\nwrote {POOL.name}: {len(changed)} corrected, {len(filled)} filled.")
    print("Delete corpus/index_cache.json so the ranking re-resolves with the "
          "new teams.")
    refresh_nfl_names()


if __name__ == "__main__":
    raise SystemExit(main())
