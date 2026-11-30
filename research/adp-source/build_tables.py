#!/usr/bin/env python3
"""Parse raw/ (see fetch_raw.py) into the small per-source tables in tables/.

One CSV per source and draft year, holding only what the study uses:
name, pos, team, adp, stdev (FFC only), source, captured, url.

Run:  .venv-league-sim/bin/python -I research/adp-source/build_tables.py
"""

import csv
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
TABLES = HERE / "tables"

FFC_URL = "https://fantasyfootballcalculator.com/api/v1/adp/standard?teams=12&year={y}"
WB = "https://web.archive.org/web/{ts}/https://www.fantasypros.com/nfl/adp/{page}"

# Snapshot per draft: the last Wayback capture before the draft.
FP_STD = {2020: "20200906114829", 2022: "20220903144035",
          2024: "20240812200250", 2025: "20250824080300"}   # none exists for 2023
FP_STD_AFTER = {2024: "20240826231401"}                      # 1.4 days AFTER the 2024 draft
FP_PPR = {2020: "20200904085838", 2022: "20220831150312", 2023: "20230827180604",
          2024: "20240819202637", 2025: "20250821032433"}
FFC_YEARS = (2020, 2022, 2023, 2024, 2025)

FIELDS = ["name", "pos", "team", "adp", "stdev", "source", "captured", "url"]


def _pos(p):
    return {"PK": "K", "DEF": "DST", "D/ST": "DST"}.get(p, p)


def parse_fp(path):
    """FantasyPros ADP table -> {column label: [(name, pos, team, adp)]}."""
    html = path.read_text(encoding="utf-8", errors="replace")
    heads = [re.sub(r"<[^>]+>", "", h).strip()
             for h in re.findall(r"<th[^>]*>(.*?)</th>", html, re.S)]
    heads = heads[:heads.index("AVG") + 1]
    cols = {h: [] for h in heads[3:]}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        if "player-label" not in row:
            continue
        tds = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if len(tds) < len(heads):
            continue
        m = re.search(r'fp-player-name="([^"]+)"', tds[1])
        pm = re.fullmatch(r"([A-Z]+)\d*", re.sub(r"<[^>]+>", "", tds[2]).strip())
        if not m or not pm:
            continue
        name, pos = m.group(1), _pos(pm.group(1))
        team_m = re.search(r"<small>([A-Z]{2,3})</small>", tds[1])
        team = team_m.group(1) if team_m else ""
        href = re.search(r'href="/nfl/teams/([a-z\-]+)-defense', tds[1])
        if pos == "DST" and href:          # e.g. "Kansas City Chiefs kansas city"
            name = name + " " + href.group(1).replace("-", " ")
        for i, h in enumerate(heads[3:], start=3):
            txt = re.sub(r"<[^>]+>", " ", tds[i]).replace("&nbsp;", " ").split()
            if txt and re.fullmatch(r"\d+(\.\d+)?", txt[0]):
                cols[h].append((name, pos, team, float(txt[0])))
    return cols


def write(fname, rows):
    with open(TABLES / fname, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def fp_rows(entries, source, ts, page):
    cap = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]} {ts[8:10]}:{ts[10:12]} UTC"
    url = WB.format(ts=ts, page=page)
    seen, out = set(), []
    for name, pos, team, adp in entries:
        if (name, pos) in seen:
            continue
        seen.add((name, pos))
        out.append({"name": name, "pos": pos, "team": team, "adp": adp, "stdev": "",
                    "source": source, "captured": cap, "url": url})
    return out


def main():
    TABLES.mkdir(exist_ok=True)
    meta = []
    for y in FFC_YEARS:
        raw = json.loads((RAW / f"ffc_standard_{y}.json").read_text())
        m = raw["meta"]
        cap = f"mock window {m['start_date']} to {m['end_date']}"
        write(f"ffc_{y}.csv", [{"name": p["name"], "pos": _pos(p["position"]), "team": p.get("team", ""),
                                 "adp": float(p["adp"]), "stdev": float(p["stdev"]), "source": "FFC",
                                 "captured": cap, "url": FFC_URL.format(y=y)} for p in raw["players"]])
        meta.append({"year": y, "start_date": m["start_date"], "end_date": m["end_date"],
                     "total_drafts": m["total_drafts"], "retrieved": "2026-11-30"})
    with open(TABLES / "ffc_meta.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(meta[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(meta)
    for y, ts in FP_PPR.items():
        c = parse_fp(RAW / f"fp_ppr_{ts}.html")
        write(f"espn_{y}.csv", fp_rows(c["ESPN"], "ESPN (FantasyPros PPR page)", ts, "ppr-overall.php"))
    for y, ts in FP_STD.items():
        c = parse_fp(RAW / f"fp_overall_{ts}.html")
        write(f"fp_avg_{y}.csv", fp_rows(c["AVG"], "FantasyPros standard AVG", ts, "overall.php"))
        if c.get("Sleeper"):
            write(f"sleeper_{y}.csv", fp_rows(c["Sleeper"], "Sleeper (FantasyPros standard page)", ts, "overall.php"))
    for y, ts in FP_STD_AFTER.items():
        c = parse_fp(RAW / f"fp_overall_{ts}.html")
        write(f"sleeper_after_{y}.csv", fp_rows(c["Sleeper"], "Sleeper (FantasyPros standard page)", ts, "overall.php"))
    print(f"wrote {len(list(TABLES.glob('*.csv')))} tables to {TABLES}")


if __name__ == "__main__":
    main()
