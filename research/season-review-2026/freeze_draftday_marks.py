"""Freeze the buy/fade marks the owner actually saw on 2026 draft day.

The working-tree `engine/league-sim/data/market/findings_marks_2026.csv`
was regenerated on 2026-11-26 (it flips finding 33 marks), so it is not
a pre-season record. The marks the draft tool showed are the `fmarks`
object inside `webapp/data/players-data.js` at commit 84bc6ab
(2026-09-06 00:32 EDT, "Fix draft-day state and streaming bugs"), the
last build before the league draft. This script reads that blob with
`git show` (read-only) and writes two files next to itself:

  marks_draftday_2026-09-06.csv   one row per (player, finding, dir)
  board_draftday_2026-09-06.csv   every STD board row: name, pos, team,
                                  FFC adp, ESPN adp, Sleeper adp, rank

Both are committed outputs; rerunning must reproduce them byte for byte.

Run from the repo root:
  .venv-league-sim/bin/python research/season-review-2026/freeze_draftday_marks.py
"""
import csv
import json
import subprocess
from pathlib import Path

COMMIT = "84bc6abd1dab07c01219b6e8c062829f4fb46056"
BLOB = "webapp/data/players-data.js"
HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
TAG = "2026-09-06"


def load():
    js = subprocess.run(["git", "show", f"{COMMIT}:{BLOB}"], cwd=REPO,
                        check=True, capture_output=True, text=True).stdout
    return json.loads(js[js.index("{"):js.rindex("}") + 1])


def main():
    d = load()
    board = d["formats"]["STD"]
    by_name = {}
    for r in board:
        by_name.setdefault(r["name"], r)
    rows = []
    for name, marks in d["fmarks"].items():
        b = by_name.get(name, {})
        for m in marks:
            rows.append(dict(name=name, pos=b.get("pos", ""),
                             team=b.get("team", ""), adp_ffc=b.get("adp", ""),
                             finding=m["f"], dir=m["dir"], note=m["note"]))
    rows.sort(key=lambda r: (int(r["finding"]), r["dir"], r["name"]))
    out = HERE / f"marks_draftday_{TAG}.csv"
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    bout = HERE / f"board_draftday_{TAG}.csv"
    cols = ["name", "pos", "team", "rank", "adp", "espn", "sleeper", "bye"]
    with bout.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "pos", "team", "rank", "adp_ffc", "adp_espn",
                    "adp_sleeper", "bye"])
        for r in board:
            w.writerow([r.get(c, "") for c in cols])
    print(f"source: {COMMIT[:7]}:{BLOB} generatedAt {d['generatedAt']}")
    print(f"{out.name}: {len(rows)} marks on {len(d['fmarks'])} players")
    print(f"{bout.name}: {len(board)} STD board rows")


if __name__ == "__main__":
    main()
