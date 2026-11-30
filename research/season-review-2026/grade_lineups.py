"""Section 6: the owner's lineups against "start the higher-ECR player".

For every week with an ECR snapshot (`data/weekly/ecr_2026_wkNN.csv`,
fftiers/FantasyPros consensus, gitignored), rebuild the lineup that
starts the best-ranked rostered player at each slot from the final
roster in `engine/weekly/cache/season_log_2026.sqlite3` (lineup_final),
and compare point totals: actual starters, the ECR rule, and the
hindsight optimum from the same roster. Point totals only.

Privacy (public repo): the committed regrade keeps only aggregates (weeks
graded, total rule - actual, number of start/sit differences, starters
with no score). Per-week scores and start/bench names go to the third
return value, which regrade.py writes under output/local/ (gitignored).

Rule details (as the reviewer ran it): fixed slots take the best
positional ECR rank; the RB/WR flex takes the best FLX rank, falling
back to a positional rank under 20; a player missing from the
snapshot ranks last. The snapshot is shallow (startable players only).
"""
from __future__ import annotations

import csv
import sqlite3
from collections import defaultdict

from common import DATA_WEEKLY, WEEKLY_CACHE, MissingData, norm, table, team

BENCH = ("BE", "IR")
UNRANKED = 999.0


def load_lineups():
    db = WEEKLY_CACHE / "season_log_2026.sqlite3"
    if not db.exists():
        raise MissingData("engine/weekly/cache/season_log_2026.sqlite3")
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = c.execute("select week, slot, name, pos, team, pts from lineup_final "
                         "where season = 2026 order by week, player_id").fetchall()
    finally:
        c.close()
    by = defaultdict(list)
    for w, s, n, p, t, pts in rows:
        by[w].append(dict(slot=s, name=n, pos=p, team=t, pts=pts))
    return by


def bye_weeks():
    f = WEEKLY_CACHE / "schedules_2026.parquet"
    if not f.exists():
        return None
    import polars as pl
    s = pl.read_parquet(f).filter(pl.col("game_type") == "REG")
    weeks = set(s["week"].to_list())
    playing = defaultdict(set)
    for r in s.iter_rows(named=True):
        playing[r["week"]] |= {team(r["home_team"]), team(r["away_team"])}
    return {w: playing[w] for w in weeks}


def slots_of(players):
    order = ["QB", "RB", "WR", "RB/WR", "TE", "DST", "K"]
    s = [p["slot"] for p in players if p["slot"] not in BENCH]
    return sorted(s, key=lambda x: order.index(x) if x in order else len(order))


def eligible(slot, p):
    if slot == "RB/WR":
        return p["pos"] in ("RB", "WR")
    if slot in ("RB/WR/TE", "FLEX"):
        return p["pos"] in ("RB", "WR", "TE")
    return p["pos"] == slot


def fill(players, slots, key):
    used, out = set(), []
    flex_last = [s for s in slots if "/" not in s] + [s for s in slots if "/" in s]
    for s in flex_last:
        cands = [p for p in players if p["name"] not in used and eligible(s, p)]
        b = min(cands, key=lambda p: key(s, p)) if cands else None
        if b:
            used.add(b["name"])
        out.append((s, b))
    return out


def total(lu):
    return sum((p["pts"] or 0) for _, p in lu if p)


def load_ecr(w):
    f = DATA_WEEKLY / f"ecr_2026_wk{w:02d}.csv"
    if not f.exists():
        return None
    pos_rank, flx, dst = {}, {}, {}
    with f.open() as fh:
        for r in csv.DictReader(fh):
            rk = float(r["rank_ecr"])
            if r["pos"] == "FLX":
                flx[norm(r["name"])] = rk
            elif r["pos"] == "DST":
                if r.get("team"):
                    dst[team(r["team"])] = rk
                pos_rank[("DST", norm(r["name"]))] = rk
            else:
                pos_rank[(r["pos"], norm(r["name"]))] = rk
    return pos_rank, flx, dst


def run(through_week: int):
    by = load_lineups()
    byes = bye_weeks()
    weeks = [w for w in sorted(by) if w <= through_week]
    if not weeks:
        raise MissingData("lineup_final has no 2026 weeks ≤ through-week")
    per_week, no_snap, dnp = [], [], []
    season_act = season_opt = 0.0
    for w in weeks:
        pl = by[w]
        slots = slots_of(pl)
        starters = [p for p in pl if p["slot"] not in BENCH]
        act = total([(p["slot"], p) for p in starters])
        opt = total(fill(pl, slots, lambda s, p: -(p["pts"] if p["pts"] is not None else -99)))
        season_act += act
        season_opt += opt
        for p in starters:
            if p["pts"] is None:
                on_bye = None if byes is None or w not in byes else team(p["team"]) not in byes[w]
                dnp.append(dict(week=w, name=p["name"], pos=p["pos"], team=p["team"],
                                on_bye=on_bye))
        row = dict(week=w, actual=act, optimum=opt, actual_minus_optimum=act - opt)
        ecr = load_ecr(w)
        if ecr is None:
            no_snap.append(w)
            per_week.append(row)
            continue
        pos_rank, flx, dst = ecr

        def key(s, p, pos_rank=pos_rank, flx=flx, dst=dst):
            nm = norm(p["name"])
            if "/" in s:
                if nm in flx:
                    return flx[nm]
                pr = pos_rank.get((p["pos"], nm))
                return pr if pr is not None and pr < 20 else UNRANKED
            if p["pos"] == "DST":
                return dst.get(team(p["team"]), pos_rank.get(("DST", nm), UNRANKED))
            return pos_rank.get((p["pos"], nm), UNRANKED)

        lu = fill(pl, slots, key)
        rule = total(lu)
        actset = {p["name"] for p in starters}
        ruleset = {p["name"] for _, p in lu if p}
        row.update(rule=rule, rule_minus_actual=rule - act, rule_minus_optimum=rule - opt,
                   started_not_rule=sorted(actset - ruleset),
                   rule_not_started=sorted(ruleset - actset))
        per_week.append(row)
    graded = [r for r in per_week if "rule" in r]
    ga = sum(r["actual"] for r in graded)
    gr = sum(r["rule"] for r in graded)
    go = sum(r["optimum"] for r in graded)
    n_diff = sum(len(r["started_not_rule"]) for r in graded)
    n_diff_weeks = sum(bool(r["started_not_rule"]) for r in graded)
    n_bye = sum(bool(d["on_bye"]) for d in dnp)
    public = dict(weeks=weeks, weeks_graded=[r["week"] for r in graded],
                  weeks_without_snapshot=no_snap,
                  rule_minus_actual_total=gr - ga,
                  start_sit_differences=n_diff, weeks_with_a_difference=n_diff_weeks,
                  starters_no_score=len(dnp), starters_no_score_on_bye=n_bye)
    md = [f"Owner lineups from `lineup_final`, weeks 1–{through_week}. Aggregates only: "
          f"per-week scores and start/bench names are written to the local-only file "
          f"(`output/local/`, gitignored), not to this committed report."]
    md.append("")
    md.append(table(["Measure", "Value"], [
        ["Weeks graded (ECR snapshot saved)", f"{len(graded)}: {public['weeks_graded']}"],
        ["Weeks that cannot be graded (no snapshot)", f"{len(no_snap)}: {no_snap}"],
        ["ECR rule − actual, total points over graded weeks", f"{gr - ga:+.0f}"],
        ["Start/sit differences (rule vs actual starters)",
         f"{n_diff} across {n_diff_weeks} of {len(graded)} weeks"],
        ["Starters with no score, weeks 1–" + str(through_week),
         f"{len(dnp)} ({n_bye} on bye)"]]))
    md.append("\nPoint totals only; a point gap is not a win probability.")
    # local-only detail
    trs = []
    for r in per_week:
        if "rule" in r:
            trs.append([r["week"], f"{r['actual']:.0f}", f"{r['rule']:.0f}",
                        f"{r['optimum']:.0f}", f"{r['rule_minus_actual']:+.0f}",
                        ", ".join(r["started_not_rule"]) or "—",
                        ", ".join(r["rule_not_started"]) or "—"])
        else:
            trs.append([r["week"], f"{r['actual']:.0f}", "no snapshot", f"{r['optimum']:.0f}",
                        "—", "—", "—"])
    lmd = [f"# Lineups vs the ECR rule, weeks 1–{through_week} (LOCAL ONLY, do not commit)",
           "", table(["Week", "Actual", "ECR rule", "Hindsight optimum", "Rule − actual",
                      "Started, rule benched", "Rule started, benched"], trs)]
    if graded:
        lmd.append(f"\nGraded weeks: actual {ga:.0f}, rule {gr:.0f} ({gr - ga:+.0f}), optimum "
                   f"{go:.0f}. All weeks: actual {season_act:.0f}, optimum {season_opt:.0f}.")
    if dnp:
        lmd.append("\nStarters with no score: " + "; ".join(
            f"wk{d['week']} {d['name']} ({d['team']}"
            + (", on bye" if d["on_bye"] else ", not on bye" if d["on_bye"] is False
               else ", bye unknown") + ")" for d in dnp) + ".")
    if byes is None:
        lmd.append("Bye check skipped: engine/weekly/cache/schedules_2026.parquet missing.")
    local = dict(md="\n".join(lmd) + "\n",
                 data=dict(per_week=per_week, starters_no_score=dnp,
                           snapshot_weeks_totals=dict(actual=ga, rule=gr, optimum=go),
                           all_weeks_totals=dict(actual=season_act, optimum=season_opt)))
    return "\n".join(md), public, local
