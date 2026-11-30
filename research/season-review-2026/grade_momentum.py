"""Section 3: finding 15 (late-season momentum is a myth), in-season analogue.

Finding 15: last-3-weeks PPG adds nothing to next season once you know
full-season PPG (partial r +0.044, CI [-0.03, +0.11], n=1,009).

In-season analogue on 2026: at anchor week t, does last-3 PPG (weeks
t-2..t) predict next-3 PPG (t+1..t+3) beyond season-to-date PPG
(weeks 1..t)? Primary design uses one anchor, t = N-3, so each player
contributes one row. A pooled design over every anchor t = 6..N-3 is
reported as a sensitivity with a player-clustered bootstrap.

Eligibility mirrors finding 15: rosterable at the anchor (top QB24 /
RB50 / WR60 / TE24 by season-to-date points), >=4 games to date, >=2
games in each 3-week window (ceil(3/2)). Points: ESPN standard. A null
espn_actual is a bye; ESPN scores a player who sat out as 0, so a zero
counts as a game only where the nflverse stats/snaps caches show he
played (weeks they cover). Outside those weeks the primary run treats a
zero as no game. The sensitivity drops the correction entirely (ESPN
only, every zero a game), the naive design.
"""
from __future__ import annotations

import random

from common import (BOOTS, SEED, MissingData, espn_weekly_points, fci, fmt, game_points,
                    partial_r, pearson, play_evidence, table)

POS = ("QB", "RB", "WR", "TE")
ROSTERABLE = {"QB": 24, "RB": 50, "WR": 60, "TE": 24}
MIN_TO_DATE, MIN_WINDOW = 4, 2


def ppg(wk, weeks):
    v = [wk[w] for w in weeks if wk.get(w) is not None]
    return (sum(v) / len(v), len(v)) if v else (None, 0)


def rows_at(pts, t):
    out = []
    cand = []
    for k, wk in pts.items():
        if k[1] not in POS:
            continue
        tot = sum(wk[w] for w in range(1, t + 1) if wk.get(w) is not None)
        cand.append((k, tot))
    keep = set()
    for pos, top in ROSTERABLE.items():
        ps = sorted((c for c in cand if c[0][1] == pos), key=lambda c: (-c[1], c[0]))[:top]
        keep |= {c[0] for c in ps}
    for k in sorted(keep):  # sorted: set order depends on PYTHONHASHSEED
        wk = pts[k]
        std, g = ppg(wk, range(1, t + 1))
        l3, g3 = ppg(wk, range(t - 2, t + 1))
        n3, gn = ppg(wk, range(t + 1, t + 4))
        if g >= MIN_TO_DATE and g3 >= MIN_WINDOW and gn >= MIN_WINDOW:
            out.append(dict(key=k, pos=k[1], t=t, std=std, last3=l3, next3=n3))
    return out


def zscore_within_pos(rows):
    """Standardize std/last3/next3 within position so positions pool."""
    out = []
    for pos in POS:
        sel = [r for r in rows if r["pos"] == pos]
        if len(sel) < 3:
            continue
        z = {}
        for c in ("std", "last3", "next3"):
            v = [r[c] for r in sel]
            m = sum(v) / len(v)
            sd = (sum((x - m) ** 2 for x in v) / (len(v) - 1)) ** 0.5 or 1.0
            z[c] = [(x - m) / sd for x in v]
        for i, r in enumerate(sel):
            out.append(dict(r, std=z["std"][i], last3=z["last3"][i], next3=z["next3"][i]))
    return out


def stats(rows, pooled=False):
    if pooled:
        rows = zscore_within_pos(rows)
    if len(rows) < 6:
        return dict(n=len(rows))
    y = [r["next3"] for r in rows]
    s = [r["std"] for r in rows]
    l3 = [r["last3"] for r in rows]
    pr = partial_r(y, l3, s)
    # player-clustered bootstrap
    by = {}
    for r in rows:
        by.setdefault(r["key"], []).append(r)
    keys = sorted(by)
    rng = random.Random(SEED)
    draws = []
    for _ in range(BOOTS // 2):
        smp = [r for k in (rng.choice(keys) for _ in keys) for r in by[k]]
        v = partial_r([r["next3"] for r in smp], [r["last3"] for r in smp],
                      [r["std"] for r in smp])
        if v is not None:
            draws.append(v)
    draws.sort()
    ci = (draws[int(.025 * len(draws))], draws[int(.975 * len(draws)) - 1]) if draws else None
    return dict(n=len(rows), players=len(keys), r_std=pearson(s, y), r_last3=pearson(l3, y),
                partial_last3=pr, partial_ci=ci,
                partial_std_given_last3=partial_r(y, s, l3))


def run(through_week: int):
    N = through_week
    t0 = N - 3
    if t0 < 6:
        raise MissingData(f"need N ≥ 9 for a 3-week holdout after ≥6 weeks (N={N})")
    raw, _, missing = espn_weekly_points(range(1, N + 1))
    if not raw:
        raise MissingData("engine/weekly/cache/espn_points/2026_wk01_ALL.json")
    ev = play_evidence()

    def games(evidence, zero_is_game):
        return {k: {w: game_points(k[0], w, v, evidence, zero_is_game) for w, v in wk.items()}
                for k, wk in raw.items()}

    pts = games(ev, False)
    primary = rows_at(pts, t0)
    # Zero player-weeks: how many the nflverse evidence settles either way.
    zeros = [(k[0], w) for k, wk in raw.items() if k[1] in POS
             for w, v in wk.items() if v == 0]
    covered = [z for z in zeros if z[1] in ev[1]]
    z_played = sum(z in ev[0] for z in covered)
    zero_counts = dict(zero_player_weeks=len(zeros), in_covered_weeks=len(covered),
                       played=z_played, did_not_play=len(covered) - z_played,
                       uncovered=len(zeros) - len(covered))
    # Sensitivity: ESPN alone (no nflverse correction), every zero a game. This is
    # what a naive ESPN-only analysis does; it shows whether the correction matters.
    espn_only = stats(rows_at(games((set(), set()), True), t0), pooled=True)
    pooled_rows = [r for t in range(6, t0 + 1) for r in rows_at(pts, t)]
    res = {"primary": {}, "all_anchors": {}}
    trs = []
    for label, sel_fn in [("pooled (z within pos)", None)] + [(p, p) for p in POS]:
        for design, rows in (("primary", primary), ("all_anchors", pooled_rows)):
            if sel_fn is None:
                s = stats(rows, pooled=True)
            else:
                s = stats([r for r in rows if r["pos"] == sel_fn])
            res[design][label] = s
        a, b = res["primary"][label], res["all_anchors"][label]
        trs.append([label, a["n"], fmt(a.get("r_std"), 3), fmt(a.get("r_last3"), 3),
                    f"{fmt(a.get('partial_last3'), 3)} {fci(a.get('partial_ci'), 3)}",
                    f"{b['n']} rows / {b.get('players', 0)} pl.",
                    f"{fmt(b.get('partial_last3'), 3)} {fci(b.get('partial_ci'), 3)}"])
    md = [f"Primary: anchor week {t0}; season-to-date = weeks 1–{t0}, last-3 = weeks "
          f"{t0 - 2}–{t0}, next-3 = weeks {t0 + 1}–{N}. All-anchors sensitivity: anchors "
          f"6–{t0} pooled (overlapping windows; CI resamples players). Bootstrap: "
          f"{BOOTS // 2} player-clustered draws. ESPN standard points."]
    ev_weeks = sorted(ev[1])
    zc = zero_counts
    md.append(f"Games: null = bye; a zero counts as a game only with nflverse stats/snaps "
              f"evidence (covers weeks {ev_weeks or 'none'}); outside those weeks a zero is "
              f"treated as did-not-play. QB/RB/WR/TE zero player-weeks in ESPN's pool: "
              f"{zc['zero_player_weeks']}; in covered weeks {zc['in_covered_weeks']} "
              f"({zc['played']} played, {zc['did_not_play']} did not play); uncovered "
              f"{zc['uncovered']}.")
    if missing:
        md.append(f"Missing ESPN weeks: {missing}.")
    md.append("")
    md.append(table(["Group", "n", "r(to-date, next3)", "r(last3, next3)",
                     "partial r(last3 | to-date) [95%]", "All anchors n",
                     "All anchors partial [95%]"], trs))
    md.append(f"\nSensitivity, ESPN only with no nflverse correction (every zero a game, "
              f"so sat-out weeks count as 0-point games; pooled, primary anchor): n="
              f"{espn_only['n']}, partial {fmt(espn_only.get('partial_last3'), 3)} "
              f"{fci(espn_only.get('partial_ci'), 3)}.")
    md.append("\nFinding 15's season-level number: partial r +0.044 [−0.03, +0.11], n=1,009 "
              "(next season, not next three weeks). A three-week holdout is a much noisier "
              "outcome, so wide intervals are expected.")
    md.append("\nSeason-level test (stub, not runnable yet): last-4-weeks PPG of 2026 "
              "(weeks 14–17) against full-season 2026 PPG as predictors of 2027 PPG. Needs "
              "week 17 final and the full 2027 season, so it first runs in January 2028. "
              "See `season_level_stub()`.")
    data = dict(anchor=t0, through_week=N, missing_weeks=missing, results=res,
                play_evidence_weeks=ev_weeks, zero_weeks=zero_counts,
                sensitivity_espn_only=espn_only,
                season_level=season_level_stub())
    return "\n".join(md), data


def season_level_stub():
    return dict(status="not yet possible",
                needs=["2026 weeks 14-17 ESPN points (week 17 final)",
                       "2027 season ESPN points"],
                design="partial r(last-4 PPG 2026, PPG 2027 | full-season PPG 2026), "
                       "rosterable players, >=8 games 2026, >=6 games 2027, as finding 15")
