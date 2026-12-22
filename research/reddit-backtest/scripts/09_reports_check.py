"""Do the lines from engine/reddit-scraper/reports.py mean anything?

Takes each top-180 skill player's newest availability report before the draft
(posts to 2026-09-05) and counts the games he missed in weeks 1-4. Needs the
local corpus. Two limits: the rules were written while reading these same 2026
titles, and a team's bye in weeks 1-4 counts as a missed game in every group.

    .venv-league-sim/bin/python research/reddit-backtest/scripts/09_reports_check.py
"""
import csv
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "engine/reddit-scraper"))
import mcp_server as S
import reports as R

played = defaultdict(set)
with (ROOT / "data/weekly/advanced_usage_2026_weekly.csv").open() as f:
    for row in csv.DictReader(f):
        if int(row["week"]) <= 4:
            played[S.R._key(row["name"])].add(row["week"])
draft = datetime(2026, 9, 6, tzinfo=timezone.utc).timestamp()
merged = R.merge([r for p in S._read_jsonl(S.POSTS) if p["created_utc"] < draft for r in R.parse(p, S._title_names)])
groups = defaultdict(list)
for p in sorted(S.pool()[0], key=lambda p: p.player_adp)[:180]:
    if p.player_position[:2] in ("QB", "RB", "WR", "TE"):
        now = next((r for r in merged.get(p.player_name, []) if r["kind"] in R.AVAILABILITY), None)
        groups[now["kind"] if now else "nothing reported"].append((4 - len(played[S.R._key(p.player_name)]), p.player_name))
for kind, rows in sorted(groups.items()):
    print(f"{kind:17} n={len(rows):3}  games missed wk 1-4: {sum(m for m, _ in rows) / len(rows):.2f}  "
          f"missed one or more: {sum(m > 0 for m, _ in rows)}")
