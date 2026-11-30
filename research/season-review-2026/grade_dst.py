"""Section 5: finding 27, D/ST points against opponent implied total.

Finding 27: within-week Spearman of (lower opponent implied total) with
D/ST fantasy points is .304 over 4,089 defense-weeks (2018-2025).

Lines: `data/weekly/lines_2026.csv`. Rows with played == true carry the
nflverse schedule line, which nflverse records as the closing line;
those are the main test. Rows with played == false are pregame
snapshots taken whenever the file was last built (ESPN/DraftKings or
nflverse lookahead); they are reported separately and labelled.

Points: ESPN D/ST scores. `2026_wkNN_DST.json` is the dedicated file;
the `2026_wkNN_ALL.json` file carries the same 32 D/ST rows (identical
values in weeks 1-5) and covers weeks the DST file lacks or fetched
before kickoff (week 6's DST file is all null). Null = bye.
"""
from __future__ import annotations

import csv
import json
import statistics as st

from common import DATA_WEEKLY, boot_ci, espn_file, fmt, need, spearman, table, team

MIN_TEAMS = 6


def load_lines():
    lf = need(DATA_WEEKLY / "lines_2026.csv")
    closing, pregame = {}, {}
    with lf.open() as f:
        for r in csv.DictReader(f):
            if not r["imp_opp"]:
                continue
            w = int(r["week"])
            tgt = closing if r["played"].lower() == "true" else pregame
            tgt.setdefault(w, {})[team(r["team"])] = (float(r["imp_opp"]), r["provider"])
    return closing, pregame


def dst_points(w, source):
    """{team: pts} from the DST file ('dst'), or DST file then ALL ('best')."""
    out = {}
    f = espn_file(w, "DST")
    if f.exists():
        for x in json.loads(f.read_text()):
            if x["espn_actual"] is not None:
                out[team(x["team"])] = x["espn_actual"]
    if source == "best" and not out:
        fa = espn_file(w, "ALL")
        if fa.exists():
            for x in json.loads(fa.read_text()):
                if x["pos"] == "DST" and x["espn_actual"] is not None:
                    out[team(x["team"])] = x["espn_actual"]
    return out


def grade(lines, weeks, source):
    per_week, skipped = [], []
    for w in weeks:
        wl = lines.get(w)
        if not wl:
            continue
        pts = dst_points(w, source)
        xs, ys = [], []
        for t, (imp, _) in wl.items():
            if t in pts:
                xs.append(-imp)
                ys.append(pts[t])
        if len(xs) >= MIN_TEAMS:
            per_week.append(dict(week=w, n=len(xs), rho=spearman(xs, ys),
                                 provider=sorted({p for _, p in wl.values()})))
        else:
            skipped.append(w)
    rhos = [p["rho"] for p in per_week if p["rho"] is not None]
    return dict(per_week=per_week, skipped=skipped, weeks=len(rhos),
                team_weeks=sum(p["n"] for p in per_week),
                mean_rho=st.mean(rhos) if rhos else None,
                mean_ci=boot_ci(rhos, st.mean) if len(rhos) >= 3 else None)


def line(label, g):
    if g["mean_rho"] is None:
        return [label, 0, 0, "n/a", "n/a"]
    ci = g["mean_ci"]
    return [label, g["weeks"], g["team_weeks"], f"{g['mean_rho']:.3f}",
            f"[{ci[0]:.3f}, {ci[1]:.3f}]" if ci else "n/a"]


def run(through_week: int):
    closing, pregame = load_lines()
    weeks = list(range(1, through_week + 1))
    main = grade(closing, weeks, "best")
    reviewer = grade(closing, weeks, "dst")
    both = {**pregame, **closing}
    with_pre = grade(both, weeks, "best")
    pre_weeks = sorted(w for w in pregame if w <= through_week and w not in closing)
    no_line = [w for w in weeks if w not in closing and w not in pregame]
    md = [f"Main: closing lines (played rows, nflverse) × ESPN D/ST points (DST file, else "
          f"the D/ST rows of the ALL file). Spearman of −opp implied total with points, "
          f"within each week, averaged over weeks; interval = bootstrap over weeks. "
          f"Finding 27: .304."]
    md.append("")
    md.append(table(["Variant", "Weeks", "Team-weeks", "Mean within-week Spearman",
                     "95% CI"],
                    [line("**Main**: closing lines, DST file or ALL-file D/ST", main),
                     line("Reviewer's set: closing lines, DST files only", reviewer)]
                    + ([line("Main + pregame snapshots for weeks " + str(pre_weeks), with_pre)]
                       if pre_weeks else [])))
    md.append("\nPer week (main" + (" + pregame" if pre_weeks else "") + "):\n")
    md.append(table(["Week", "Line", "Team-weeks", "Spearman"],
                    [[p["week"], "+".join(p["provider"]) +
                      (" pregame" if p["week"] in pre_weeks else " closing"),
                      p["n"], fmt(p["rho"], 3)] for p in with_pre["per_week"]]))
    notes = []
    if reviewer["skipped"]:
        notes.append(f"the DST files give no scores for weeks {reviewer['skipped']} "
                     f"(week 6's file was fetched before kickoff and is all null; week 7+ "
                     f"files do not exist), which is why the reviewer's .346 covers weeks 1–5")
    if pre_weeks:
        provs = {w: sorted({p for _, p in pregame[w].values()}) for w in pre_weeks}
        notes.append(f"weeks {pre_weeks} have only pregame snapshot lines in the file "
                     f"({provs}; the file was last built before those games were played), "
                     f"so they sit outside the main closing-line number")
    if no_line:
        notes.append(f"weeks {no_line} have no line in lines_2026.csv: cannot grade")
    if notes:
        md.append("\nNotes: " + "; ".join(notes) + ".")
    data = dict(main=main, reviewer_dst_files_only=reviewer, with_pregame=with_pre,
                pregame_weeks=pre_weeks, weeks_without_lines=no_line)
    return "\n".join(md), data
