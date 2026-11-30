"""Backtest harness: one hero vs 11 calibrated Family bots (finding 32's
setup), hero rotated through all 12 seats (seat = i % 12), identical seed
sequence for every arm (rng = Random(hash((SEED, year, i)) & 0x7FFFFFFF),
exactly simfl.montecarlo.hero_experiment), so arms pair sim-for-sim.

Per sim it writes one JSON line: league outcomes + draft-shape metrics +
the hindsight-optimal weekly lineup of the DRAFTED roster (weeks 1-14,
no waivers) as a pure draft-quality number.

  .venv-league-sim/bin/python research/draft_card_backtest/run.py --set main   (from the repo root)
  (sets: main, ablate, grid, rooms, all; --jobs N; resumable)
"""
import argparse
import json
import math
import multiprocessing as mp
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
LS = HERE.parents[1] / "engine" / "league-sim"
sys.path.insert(0, str(LS))
sys.path.insert(0, str(HERE))

RES = HERE / "results"
SEED = 0
YEARS = list(range(2014, 2026))
N_MAIN, N_GRID = 480, 240


# ----------------------------------------------------------- arm registry
def _arms():
    """name -> (hero spec, villain spec, n per season)."""
    A = {}
    main = {
        "bpa": ("bpa", {}),
        "current": ("current", {"fits_mode": "loso"}),
        "current_web": ("current", {"fits_mode": "webapp"}),
        "card": ("card", {}),
        "card_web": ("card", {"fits_mode": "webapp"}),
    }
    for k, v in main.items():
        A[k] = (v, ("family", {}), N_MAIN)
    ablate = {
        "card_noT": {"qb_mid_pts": 0.0, "qb_late_pts": 0.0},
        "card_noTE": {"te_zone": None},
        "card_noM": {"use_marks": False},
        "card_noH": {"cuff_pts": 0.0},
        "card_noW": {"wait_mult": 0.0},
        "card_noK": {"kforce": False},
        "card_noV": {"value_mult": 0.0},
        "card_bare": {"qb_mid_pts": 0.0, "qb_late_pts": 0.0, "te_zone": None,
                      "use_marks": False, "cuff_pts": 0.0},
    }
    for k, kw in ablate.items():
        A[k] = (("card", kw), ("family", {}), N_MAIN)
    A["bpa_tegate"] = (("bpa_tegate", {}), ("family", {}), N_MAIN)
    grid = {
        "g_qb_x0.5": {"qb_mid_pts": 2.5, "qb_late_pts": 5.0},
        "g_qb_x1.5": {"qb_mid_pts": 7.5, "qb_late_pts": 15.0},
        "g_qb_x2": {"qb_mid_pts": 10.0, "qb_late_pts": 20.0},
        "g_qb_x3": {"qb_mid_pts": 15.0, "qb_late_pts": 30.0},
        "g_qb_mid4": {"qb_mid_pts": 4.0},
        "g_qb_mid6": {"qb_mid_pts": 6.0},
        "g_qb_from5": {"qb_start": 5},
        "g_qb_from6": {"qb_start": 6},
        "g_te_5_8": {"te_zone": (5, 8)},
        "g_te_6_9": {"te_zone": (6, 9)},
        "g_te_5_10": {"te_zone": (5, 10)},
        "g_te_4_9": {"te_zone": (4, 9)},
        "g_m_x2": {"mark_scale": 2.0, "mark_cap": 6.0},
        "g_m_x3": {"mark_scale": 3.0, "mark_cap": 9.0},
        "g_m_cap2": {"mark_cap": 2.0},
        "g_m_cap4": {"mark_cap": 4.0},
        "g_h_1": {"cuff_pts": 1.0},
        "g_h_3": {"cuff_pts": 3.0},
        "g_h_10": {"cuff_pts": 10.0},
        "g_w_x0.5": {"wait_mult": 0.5},
        "g_w_x1.5": {"wait_mult": 1.5},
        "g_w_x2": {"wait_mult": 2.0},
        "g_vcap20": {"value_cap": 20.0},
        "g_vcap80": {"value_cap": 80.0},
        "g_bw0.3": {"bench_weight": 0.3},
        "g_bw0.6": {"bench_weight": 0.6},
    }
    for k, kw in grid.items():
        A[k] = (("card", kw), ("family", {}), N_GRID)
    # late-QB room: bots let QBs slide (calibrated in calibrate_room.py)
    lateqb = ("family", {"pos_bias": {"QB": 1.70, "RB": 1.05, "TE": 1.02}})
    for k, h in {"bpa": ("bpa", {}), "current": ("current", {}),
                 "card": ("card", {}),
                 "card_noT": ("card", {"qb_mid_pts": 0.0, "qb_late_pts": 0.0}),
                 "card_qbx2": ("card", {"qb_mid_pts": 10.0, "qb_late_pts": 20.0}),
                 "qb_r5": ("qb_r5", {}), "qb_r10": ("qb_r10", {})}.items():
        A["lq_" + k] = (h, lateqb, N_GRID)
    # sharp room: 11 ADP-order bots (finding 03's stress test)
    for k, h in {"bpa": ("bpa", {}), "current": ("current", {}),
                 "card": ("card", {})}.items():
        A["sh_" + k] = (h, ("bpa", {}), N_GRID)
    # context: the simulator's own published wait-cost drafter, and a
    # diagnostic card that may not take a QB before round 4
    A["x_pick_value"] = (("pick_value", {}), ("family", {}), N_MAIN)
    A["x_card_qb4"] = (("card", {"qb_floor": 4}), ("family", {}), N_MAIN)
    A["x_current_qb4"] = (("current", {"qb_floor": 4}), ("family", {}), N_MAIN)
    return A


ARMS = _arms()
SETS = {
    "main": [a for a in ARMS if a in ("bpa", "current", "current_web", "card", "card_web")],
    "ablate": [a for a in ARMS if a.startswith("card_no") or a in ("card_bare", "bpa_tegate")],
    "grid": [a for a in ARMS if a.startswith("g_")],
    "rooms": [a for a in ARMS if a.startswith(("lq_", "sh_"))],
    "extra": [a for a in ARMS if a.startswith("x_")],
}
SETS["all"] = SETS["main"] + SETS["ablate"] + SETS["grid"] + SETS["rooms"] + SETS["extra"]


def make_strategy(spec):
    name, kw = spec
    from simfl.strategies import make, BPA
    import rules
    if name == "current":
        return rules.CurrentSuggest(**kw)
    if name == "card":
        return rules.Card(**kw)
    if name == "bpa_tegate":
        class BPATEGate(BPA):
            """BPA + the card's TE gate: no TE in rounds 5-9 unless the
            pick is at or past his price."""
            name = "bpa_tegate"

            def banned(self, p, rnd, team, state):
                if p.pos == "TE" and 5 <= rnd <= 9 and rules.price_of(p) < state.overall_pick:
                    return True
                return super().banned(p, rnd, team, state)
        return BPATEGate()
    return make(name, **kw)


# --------------------------------------------------------------- metrics
STARTERS = {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "K": 1}


def optimal_drafted_points(roster, weeks=range(1, 15)):
    tot = 0.0
    for w in weeks:
        by = {}
        for p in roster:
            if p.played(w):
                by.setdefault(p.pos, []).append(p.points(w))
        for v in by.values():
            v.sort(reverse=True)
        left = []
        for pos, k in STARTERS.items():
            v = by.get(pos, [])
            tot += sum(v[:k])
            if pos in ("RB", "WR"):
                left += v[k:]
        tot += max(left) if left else 0.0
    return tot


def snake_pick(rnd, seat, n=12):
    return (rnd - 1) * n + (seat + 1 if rnd % 2 == 1 else n - seat)


def cell(job):
    arm, year = job
    out = RES / f"{arm}__{year}.jsonl"
    if out.exists():
        return arm, year, None
    from simfl.config import DEFAULT_LEAGUE as LG
    from simfl.montecarlo import get_pool
    from simfl.season import run_season
    hero_spec, vill_spec, n = ARMS[arm]
    pool, table = get_pool(year)
    by_pid = table.by_pid
    t0 = time.time()
    lines = []
    for i in range(n):
        rng = random.Random((SEED, year, i).__hash__() & 0x7FFFFFFF)
        seat = i % LG.n_teams
        strats = [make_strategy(vill_spec) for _ in range(LG.n_teams)]
        strats[seat] = make_strategy(hero_spec)
        for s in strats:
            s.bind_year(year)
        res = run_season(pool, strats, LG, table, rng)
        t = res.teams[seat]
        picks = sorted(t.drafted_round.items(), key=lambda kv: kv[1])
        roster = [by_pid[pid] for pid, _ in picks]
        seq = [by_pid[pid].pos for pid, _ in picks]
        first = lambda pos: next((r for pid, r in picks if by_pid[pid].pos == pos), 99)
        reach = []
        for pid, r in picks:
            p = by_pid[pid]
            if p.adp is not None:
                reach.append(snake_pick(r, seat) - p.adp)
        lines.append(json.dumps(dict(
            arm=arm, year=year, i=i, seat=seat + 1,
            wins=t.wins + 0.5 * t.ties, pf=round(t.points_for, 1),
            ap=round(t.all_play_pct, 5), po=int(t in res.playoff_seeds),
            title=int(t is res.champion),
            finish=res.standings.index(t) + 1,
            opt=round(optimal_drafted_points(roster), 1),
            qb1=first("QB"), te1=first("TE"),
            rb8=sum(1 for pid, r in picks if r <= 8 and by_pid[pid].pos == "RB"),
            wr8=sum(1 for pid, r in picks if r <= 8 and by_pid[pid].pos == "WR"),
            nqb=seq.count("QB"), nte=seq.count("TE"), nk=seq.count("K"),
            val=round(sum(reach) / max(len(reach), 1), 2),
            seq="".join({"QB": "Q", "RB": "R", "WR": "W", "TE": "T", "K": "K"}[x] for x in seq),
        )))
    out.write_text("\n".join(lines) + "\n")
    return arm, year, time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="main")
    ap.add_argument("--arms", default="")
    ap.add_argument("--jobs", type=int, default=20)
    a = ap.parse_args()
    RES.mkdir(exist_ok=True)
    arms = a.arms.split(",") if a.arms else SETS[a.set]
    jobs = [(arm, y) for arm in arms for y in YEARS
            if not (RES / f"{arm}__{y}.jsonl").exists()]
    print(f"{len(jobs)} cells, {a.jobs} workers", flush=True)
    with mp.Pool(a.jobs) as p:
        for arm, year, dt in p.imap_unordered(cell, jobs):
            print(f"  {arm:14s} {year} {dt and round(dt)}s", flush=True)


if __name__ == "__main__":
    main()
