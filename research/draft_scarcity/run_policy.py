"""Part 2 runner: the draft_card_backtest harness (rooms, seeds, records)
with the arms of policy.py. Resumable. From the repo root:
  nice -n 10 .venv-league-sim/bin/python research/draft_scarcity/run_policy.py --jobs 6"""
import argparse
import multiprocessing as mp
import time

import data as D
import arms as base_arms
import policy
import run as base

base_arms.ARMS.update(policy.ARMS, **policy.EXTRA)
base.make_hero = policy.make_hero
SIMS = {"family": 192, "sharp": 96, "league": 96}


def main():
    from rooms import ROOM_YEARS
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--pilot", action="store_true", help="one block a room, wall time only")
    ap.add_argument("--extra", action="store_true", help="the exploratory arm (change 3) -> results_extra/")
    a = ap.parse_args()
    out = D.HERE / ("results_pilot" if a.pilot else "results_extra" if a.extra else "results")
    jobs = [(r, y, s, base.BLOCK, list(policy.EXTRA if a.extra else policy.ARMS), str(out))
            for r in SIMS for y in ROOM_YEARS[r] for s in range(0, SIMS[r], base.BLOCK)]
    if a.pilot:
        jobs = [next(j for j in jobs if j[0] == r and j[1] == 2023) for r in SIMS]
    jobs = [j for j in jobs if not (out / j[0] / str(j[1]) / f"{j[2]:04d}.jsonl").exists()]
    t0 = time.time()
    print(len(jobs), "blocks", flush=True)
    with mp.get_context("fork").Pool(a.jobs) as p:
        for i, (key, dt) in enumerate(p.imap_unordered(base.run_block, jobs), 1):
            if a.pilot or i % 10 == 0 or i == len(jobs):
                el = time.time() - t0
                print(f"{i}/{len(jobs)} {key} {dt:.0f}s elapsed {el/60:.1f}m eta {el/i*(len(jobs)-i)/60:.0f}m", flush=True)


if __name__ == "__main__":
    main()
