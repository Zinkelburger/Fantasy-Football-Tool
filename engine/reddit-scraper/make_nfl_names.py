#!/usr/bin/env python3
"""Write wordlist/nfl_names.txt.gz: full names of NFL players, past and
present, who are not in the pool (resolve_names.NFL_NAMES).

    python make_nfl_names.py --dry-run
    python make_nfl_names.py              # refresh_pool.py runs this for you

"Jake Andrews makes the roster" is then not Mark Andrews. The source is
nflverse's players table, less every pool player under the scraper's own name
rules, so it is rebuilt after the pool. wordlist/nfl_names.meta.json records
the pool season it was built for; resolve_names.pool_status warns, and every
ff-reddit tool repeats it, when that is not the pool's season. A failed
download, a short table or an unrecorded pool season exits without writing.
"""
import argparse
import csv
import datetime
import gzip
import hashlib
import io
import json
import pathlib
import sys
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import resolve_names as R  # noqa: E402

URL = "https://github.com/nflverse/nflverse-data/releases/download/players/players.csv"
MIN_NAMES = 15000               # the 2026 table gives 24,525; far fewer is a broken download


def fetch(url=URL):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def names_from(rows, season):
    """Two-word names of nobody in the pool, from nflverse player rows. Refuses
    a table without the season's players (its rookies would be missing)."""
    import mcp_server as M
    newest = max((int(r["last_season"]) for r in rows if (r.get("last_season") or "").isdigit()), default=0)
    if newest < int(season):
        raise SystemExit(f"REFUSING: the players table ends in {newest or 'no season'}, the pool is {season}")
    pool = R.load_pool(warn=False)[1]
    last = {R._tok(p.player_name)[-1] for v in pool.values() for p in v if R._tok(p.player_name)}
    short = {str(x).lower() for g in M._FIRST_NAME_GROUPS for x in g}
    out = set()
    for r in rows:
        name = (r.get("display_name") or "").strip()
        k = [x for x in R._tok(name.replace(".", "")) if x not in R.SUFFIX_TOKENS]
        if len(k) != 2 or " ".join(k) in pool:
            continue
        if k[1] in last and k[0] in short and M._canon_name(name):
            continue                # "Josh Palmer" is the pool's Joshua Palmer
        out.add(" ".join(k))
    return sorted(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    season = R.read_pool_meta().get("season")
    if not season:
        raise SystemExit(f"REFUSING: {R.POOL_META.name} records no season; run build_pool.py first")
    raw = fetch()
    names = names_from(list(csv.DictReader(io.StringIO(raw.decode("utf-8")))), season)
    if len(names) < MIN_NAMES:
        raise SystemExit(f"REFUSING: only {len(names)} names from {URL}, expected {MIN_NAMES} or more")
    print(f"{len(names)} NFL names outside the {season} pool")
    if args.dry_run:
        print("--dry-run: nothing written.")
        return 0
    R.NFL_NAMES_FILE.write_bytes(gzip.compress("\n".join(names).encode(), 9, mtime=0))
    R.NFL_NAMES_META.write_text(json.dumps({
        "season": int(season), "source": URL, "source_sha256": hashlib.sha256(raw).hexdigest(),
        "built_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "names": len(names), "built_by": "make_nfl_names.py"}, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {R.NFL_NAMES_FILE.name} and {R.NFL_NAMES_META.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
