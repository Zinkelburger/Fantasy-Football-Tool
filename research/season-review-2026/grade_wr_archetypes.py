"""Section 2: backlog item B11, findings 08-10 WR archetypes out of sample.

B11: "bad-team WR1s should hit >=40%, fallen studs should bust >=50%."
The findings never wrote a 2026 list down (finding 08's correction says
the draft tool marks neither archetype), so the cohorts are rebuilt with
the exact flag rules of `engine/league-sim/scripts/wr_archetypes.py`
from inputs that were all fixed before kickoff:

  price      frozen draft-day FFC standard board (adp_ffc), the same
             12-team standard source the historical test used
  team-WR1   lowest ADP among same-team WRs on that board
  bad team   2025 regular-season win% <= .45 (nflverse pbp scores)
  fallen     positional finish <= 20 in 2024 and > 35 (or none) in 2025,
             finishes from simfl.build_pool exactly as the script does
  hit/bust   2026 positional finish by season total, top-24 / outside 45

The 2026 finish ranks every WR in ESPN's points pool on ESPN standard
points weeks 1..N. That is provisional until week 17.
"""
from __future__ import annotations

import csv
import sys
from collections import defaultdict

from common import (BOARD_CSV, LEAGUE_SIM, WEEKLY_CACHE, MissingData,
                    espn_weekly_points, fmt, fci, need, norm, rel, table, team,
                    wilson)

HIT, BUST = 24, 45
BAND = (36, 120)
PREDICTION = {"08": ("hit", 0.40), "09": ("bust", 0.50)}


def team_wins_2025():
    import polars as pl
    f = need(WEEKLY_CACHE / "pbp_2025.parquet")
    g = (pl.read_parquet(f, columns=["game_id", "season_type", "home_team", "away_team",
                                     "home_score", "away_score"])
         .filter(pl.col("season_type") == "REG").unique("game_id"))
    w = {}
    for r in g.iter_rows(named=True):
        if r["home_score"] is None:
            continue
        for t, mine, theirs in [(r["home_team"], r["home_score"], r["away_score"]),
                                (r["away_team"], r["away_score"], r["home_score"])]:
            a, b = w.get(t, (0, 0))
            w[t] = (a + (mine > theirs), b + 1)
    return {t: a / b for t, (a, b) in w.items()}, g.height


def wr_finishes(years):
    """year -> {norm name: positional finish}, as wr_archetypes.build()."""
    for y in years:
        for yy in (y, y - 1):
            need(LEAGUE_SIM / f"data/weekly_{yy}.parquet")
        need(LEAGUE_SIM / f"data/adp_{y}.json")
        need(LEAGUE_SIM / f"data/byes_{y}.json")
    sys.path.insert(0, str(LEAGUE_SIM))
    from simfl.config import DEFAULT_SCORING
    from simfl.pool import build_pool
    out = {}
    for y in years:
        wrs = [p for p in build_pool(y, DEFAULT_SCORING) if p.pos == "WR"]
        tot = {p.pid: sum(p.week_pts.values()) for p in wrs}
        ranked = sorted(wrs, key=lambda p: -tot[p.pid])
        fin = {}
        for i, p in enumerate(ranked):
            fin.setdefault(norm(p.name), i + 1)
        out[y] = fin
    return out


def rate_row(label, sel):
    n = len(sel)
    h = sum(r["finish"] <= HIT for r in sel)
    b = sum(r["finish"] > BUST for r in sel)
    return dict(label=label, n=n, hits=h, busts=b,
                hit=h / n if n else None, hit_ci=wilson(h, n),
                bust=b / n if n else None, bust_ci=wilson(b, n))


def run(through_week: int):
    need(BOARD_CSV)
    weeks = list(range(1, through_week + 1))
    pts, names, missing = espn_weekly_points(weeks)
    if not pts:
        raise MissingData("engine/weekly/cache/espn_points/2026_wk01_ALL.json")
    # 2026 finish: rank every WR in the ESPN pool by season total.
    tot26 = {k: sum(v for v in wk.values() if v is not None)
             for k, wk in pts.items() if k[1] == "WR"}
    ordered = sorted(tot26, key=lambda k: -tot26[k])
    fin26 = {k[0]: i + 1 for i, k in enumerate(ordered)}

    wins, ngames = team_wins_2025()
    fins = wr_finishes([2024, 2025])

    board = []
    with BOARD_CSV.open() as f:
        for r in csv.DictReader(f):
            if r["pos"] != "WR":
                continue
            try:
                adp = float(r["adp_ffc"])
            except (TypeError, ValueError):
                continue
            board.append(dict(name=r["name"], team=team(r["team"]), adp=adp))
    board.sort(key=lambda r: r["adp"])
    wr1 = {}
    for r in board:
        if r["team"] and r["team"] != "FA" and r["team"] not in wr1:
            wr1[r["team"]] = r["name"]
    rows = []
    unmatched = []
    for r in board:
        k = norm(r["name"])
        two, last = fins[2024].get(k), fins[2025].get(k)
        f26 = fin26.get(k)
        if f26 is None:
            unmatched.append(r["name"])
            f26 = len(fin26) + 1  # not in ESPN's pool: below every pool WR
        rows.append(dict(
            name=r["name"], team=r["team"], adp_ffc=r["adp"], finish_2026=f26,
            pts_2026=tot26.get((k, "WR"), 0.0),
            finish_2025=last, finish_2024=two,
            team_wr1=wr1.get(r["team"]) == r["name"],
            team_win_2025=wins.get(r["team"]),
            bad_team=wins.get(r["team"], 0.5) <= 0.45,
            fallen=two is not None and two <= 20 and (last is None or last > 35)))
    for r in rows:
        r["finish"] = r["finish_2026"]
    flags = {"08": lambda r: r["team_wr1"] and r["bad_team"],
             "09": lambda r: r["fallen"]}
    labels = {"08": "08 team-WR1 on a 2025 losing team (win% ≤ .45)",
              "09": "09 fallen former stud (≤WR20 in 2024, >WR35 or none in 2025)"}
    results = {}
    md = [f"**Provisional: weeks 1–{through_week} of 17.** Finish = rank among "
          f"{len(fin26)} WRs in ESPN's points pool on summed ESPN standard points. Cohorts "
          f"rebuilt from the frozen draft-day board with `wr_archetypes.py`'s flag rules "
          f"(2025 win% from {ngames} nflverse regular-season games; 2024/2025 finishes from "
          f"`simfl.build_pool`). The findings never wrote a 2026 list, so these lists are a "
          f"deterministic reconstruction, not a recovered record. Two known differences from "
          f"the script: team is the draft-day board team (the script uses nflverse's latest "
          f"team), and 2026 points are ESPN's, not simfl's."]
    if missing:
        md.append(f"Missing ESPN weeks: {missing}.")
    trows = []
    for key, flag in flags.items():
        res = {}
        for bname, band in (("ADP 36–120", BAND), ("whole board", (0, 999))):
            sel = [r for r in rows if band[0] <= r["adp_ffc"] <= band[1]]
            a = rate_row("flagged", [r for r in sel if flag(r)])
            p = rate_row("peers (neither flag)",
                         [r for r in sel if not flags["08"](r) and not flags["09"](r)])
            res[bname] = dict(flagged=a, peers=p)
            what, thr = PREDICTION[key]
            val = a[what]
            verdict = ("n/a" if val is None else
                       ("meets" if val >= thr else "below") + f" the ≥{thr:.0%} {what} call")
            trows.append([labels[key], bname, a["n"],
                          f"{a['hits']} ({fmt(a['hit'], pct=True)} {fci(a['hit_ci'], pct=True)})",
                          f"{a['busts']} ({fmt(a['bust'], pct=True)} {fci(a['bust_ci'], pct=True)})",
                          f"{p['n']}: {fmt(p['hit'], pct=True)} / {fmt(p['bust'], pct=True)}",
                          verdict])
        res["players"] = sorted(
            ({k: r[k] for k in ("name", "team", "adp_ffc", "team_win_2025",
                                "finish_2024", "finish_2025", "finish_2026", "pts_2026")}
             for r in rows if flag(r)), key=lambda r: r["adp_ffc"])
        results[key] = res
    md.append("")
    md.append(table(["Archetype", "Band", "n", "Top-24 [Wilson]", "Bust >WR45 [Wilson]",
                     "Peers n: hit / bust", "Against B11"], trows))
    md.append("\nPredictions were made for the mid-round band (finding 08: 43% hit, n=47; "
              "finding 09: 53% bust, n=17); the whole-board row is for context. Both "
              "findings were already corrected to 'price, not edge' on 2026-08-06.")
    for key in flags:
        pl_ = results[key]["players"]
        md.append(f"\n{labels[key]}, all prices ({len(pl_)}): " + "; ".join(
            f"{p['name']} ({p['team']}, ADP {p['adp_ffc']:.0f}, 2026 WR{p['finish_2026']})"
            for p in pl_))
    if unmatched:
        md.append(f"\nBoard WRs not in ESPN's pool (ranked below every pool WR): "
                  f"{', '.join(unmatched)}.")
    md.append("\nFinding 10 (WR 29+) is graded through its draft-day fade marks in section 1.")
    data = dict(weeks=weeks, provisional=through_week < 17, missing_weeks=missing,
                pool_wrs=len(fin26), results=results, unmatched=unmatched)
    return "\n".join(md), data
