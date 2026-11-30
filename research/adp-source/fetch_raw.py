#!/usr/bin/env python3
"""Rebuild research/adp-source/raw/ locally from the public URLs in SOURCES.md.

raw/ is git-ignored: the FantasyPros pages are third-party HTML we should not
redistribute. The study itself runs from the small derived tables in
tables/ (written by build_tables.py from raw/), which are committed.

Generic client, no login, no cookies, nothing about the league in any request.
Downloads are untrusted data: build_tables.py only parses them as text.

Run:  .venv-league-sim/bin/python -I research/adp-source/fetch_raw.py
"""

import gzip
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
UA = "Mozilla/5.0 (research script)"

FFC = "https://fantasyfootballcalculator.com/api/v1/adp/standard?teams=12&year={y}"
WB = "https://web.archive.org/web/{ts}id_/https://www.fantasypros.com/nfl/adp/{page}"

# (local file, url). 2021 is not fetched: that season's ESPN record is a
# lineup-slot entry, not a draft (see README).
FILES = [(f"ffc_standard_{y}.json", FFC.format(y=y)) for y in (2020, 2022, 2023, 2024, 2025)]
FILES += [(f"fp_overall_{ts}.html", WB.format(ts=ts, page="overall.php")) for ts in (
    "20200906114829", "20220903144035", "20240812200250", "20240826231401", "20250824080300")]
FILES += [(f"fp_ppr_{ts}.html", WB.format(ts=ts, page="ppr-overall.php")) for ts in (
    "20200904085838", "20220831150312", "20230827180604", "20240819202637", "20250821032433")]


def main():
    RAW.mkdir(exist_ok=True)
    for name, url in FILES:
        dest = RAW / name
        if dest.exists():
            print(f"have  {name}")
            continue
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as r:
            body = r.read()
        if body[:2] == b"\x1f\x8b":          # some Wayback captures are stored gzipped
            body = gzip.decompress(body)
        dest.write_bytes(body)
        print(f"wrote {name} ({len(body)} bytes)")
        time.sleep(2)


if __name__ == "__main__":
    main()
