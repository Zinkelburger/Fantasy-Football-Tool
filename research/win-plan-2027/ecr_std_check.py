#!/usr/bin/env python3
"""Sensitivity for levers.py P4 (added after P4 was read): does the PPR archive hide a gain that standard-scoring
consensus would show? Same rule, same 2026 weeks, all 12 teams, with the local standard snapshots
(data/weekly/ecr_2026_wkNN.csv, gitignored) in place of the archive. Run after the fetchers."""
import csv, statistics as st, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.argv = sys.argv[:1]
g = {"__file__": str(HERE / "levers.py"), "__name__": "levers"}
exec(compile((HERE / "levers.py").read_text().split("# ---------------------------------------------------------------- run the primary tests")[0], "levers.py", "exec"), g)
E, norm, std = g["ECR"], g["norm"], {}
for f in sorted((HERE.parents[1] / "data/weekly").glob("ecr_2026_wk??.csv")):
    w = int(f.stem[-2:])
    if (2026, w) not in E: continue
    by = {(norm(v[0]), v[1]): i for i, v in g["wk"][2026, w]["info"].items()}; m = {}
    for r in csv.DictReader(f.open()):
        fixed = r["pos"] in ("QB", "RB", "WR", "TE")
        for p in [r["pos"]] if fixed else ["RB", "WR"] if r["pos"] in ("FLX", "FLEX") else []:
            if (norm(r["name"]), p) in by: m[by[norm(r["name"]), p], "POS" if fixed else "OP"] = float(r["rank_ecr"])
    std[w] = m
me = g["ME"][2026]; diff = {}
for k in ("PPR archive", "standard"):
    rows = []
    for w, m in std.items():
        keep = E[2026, w]; E[2026, w] = m if k == "standard" else keep
        rows.append({t: sum(g["P"](i, 2026, w) for i in g["ecr_lineup"](2026, w, t)) - g["slotpts"](2026, w, t, g["SK"]) for t in g["TEAMS"][2026]}); E[2026, w] = keep
    v = [st.mean(r.values()) for r in rows]; se = st.stdev(v) / len(v) ** .5
    print(f"{k}: weeks {list(std)}; league mean per 14 weeks {14*st.mean(v):+.1f} (se {14*se:.1f}); owner over these weeks {sum(r[me] for r in rows):+.0f}")
