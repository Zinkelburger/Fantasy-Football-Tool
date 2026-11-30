"""Gate backtest runner (PREREGISTRATION.md). From the repo root:

  .venv-league-sim/bin/python research/draft_card_backtest/run.py --jobs 8

One job = one room, one season, one block of sims; it runs EVERY arm on
the same seeds in one process (so arms pair exactly) and writes
results/<room>/<year>/<first sim>.jsonl when the block is done.
Resumable: finished blocks are skipped. --rooms / --arms / --years
narrow a run (a narrowed run writes to the same files only if it covers
every arm, so partial-arm runs go to results_partial/).
"""
import argparse
import json
import multiprocessing as mp
import os
import random
import sys
import time
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
LS = HERE.parents[1] / "engine" / "league-sim"
sys.path.insert(0, str(LS))
sys.path.insert(0, str(HERE))

SEED = 2027
BLOCK = 24                     # sims per job (two per seat)
N_SIMS = {"family": 480, "sharp": 240, "league": 240,
          "espn": 960, "sleeper": 960, "espn_sharp": 240, "sleeper_sharp": 240}
POS1 = {"QB": "Q", "RB": "R", "WR": "W", "TE": "T", "K": "K", "DST": "D"}


def seed_for(year, i):
    return (SEED, year, i).__hash__() & 0x7FFFFFFF


def make_hero(spec):
    kind, cfg = spec
    if kind == "old_bpa":
        from simfl.strategies import BPA
        return BPA()
    from card_port import CardHero
    return CardHero(cfg)


def _outcome(res, seat, picks_by_team, by_pid):
    t = res.teams[seat]
    return dict(ap=round(t.all_play_pct, 5), wins=t.wins + 0.5 * t.ties,
                pf=round(t.points_for, 1), po=int(t in res.playoff_seeds),
                title=int(t is res.champion), finish=res.standings.index(t) + 1)


def run_block(job):
    room, year, start, n, arms, outdir = job[:6]
    no_prefill = len(job) > 6 and job[6]
    out = Path(outdir) / room / str(year) / f"{start:04d}.jsonl"
    if out.exists():
        return job[:3], None
    from simfl.config import OWNER_LEAGUE, OWNER_LEAGUE_NO_PREFILL
    LG = OWNER_LEAGUE_NO_PREFILL if no_prefill else OWNER_LEAGUE
    from simfl.draft import run_draft
    from simfl.lineup import lineup_holes
    from simfl.models import Team
    from simfl.montecarlo import get_pool
    from simfl.season import play_season
    from rooms import DETERMINISTIC, make_bot
    from arms import ARMS, BOARD_ARMS
    ARMS = dict(ARMS, **BOARD_ARMS)
    pool, table = get_pool(year, with_dst=True)
    by_pid = table.by_pid
    t0 = time.time()
    heroes = {a: make_hero(ARMS[a]) for a in arms}
    for h in heroes.values():
        h.bind_year(year)
    bots = [make_bot(room) for _ in range(LG.n_teams)]
    for b in bots:
        b.bind_year(year)
    det = room in DETERMINISTIC
    draft_cache = {}
    lines = []
    for i in range(start, start + n):
        seat = i % LG.n_teams
        seasons = {}
        for arm in arms:
            rng = random.Random(seed_for(year, i))
            strats = list(bots)
            strats[seat] = heroes[arm]
            teams = [Team(idx=k, name=str(k), strategy=s) for k, s in enumerate(strats)]
            dkey = (arm, seat)
            if det and dkey in draft_cache:
                for k, pid in draft_cache[dkey]:
                    teams[k].roster.append(by_pid[pid])
                    teams[k].drafted_round[pid] = len(teams[k].roster)
            else:
                log = run_draft(pool, teams, LG, rng)
                if det:
                    draft_cache[dkey] = [(t.idx, p.pid) for _, t, p in log]
            hero = teams[seat]
            picks = sorted(hero.drafted_round.items(), key=lambda kv: kv[1])
            seq = "".join(POS1[by_pid[pid].pos] for pid, _ in picks)
            first = lambda pos: next((r for pid, r in picks if by_pid[pid].pos == pos), 99)
            holes1 = len(lineup_holes(hero, 1, LG))
            key = tuple(p.pid for t in teams for p in t.roster)
            if key not in seasons:
                res = play_season(pool, teams, LG, table, rng)
                seasons[key] = _outcome(res, seat, None, by_pid)
            rec = dict(arm=arm, i=i, seat=seat + 1, **seasons[key], seq=seq,
                       qb1=first("QB"), te1=first("TE"), k1=first("K"), d1=first("DST"),
                       h1=holes1, draft=zlib.crc32("|".join(key).encode()))
            lines.append(json.dumps(rec, separators=(",", ":")))
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n")
    os.replace(tmp, out)
    return job[:3], time.time() - t0


def jobs_for(rooms, years_filter, arms, outdir, nscale=1.0, no_prefill=False):
    from rooms import ROOM_YEARS
    jobs = []
    for room in rooms:
        n_total = int(N_SIMS[room] * nscale)
        for year in ROOM_YEARS[room]:
            if years_filter and year not in years_filter:
                continue
            for start in range(0, n_total, BLOCK):
                n = min(BLOCK, n_total - start)
                if not (Path(outdir) / room / str(year) / f"{start:04d}.jsonl").exists():
                    jobs.append((room, year, start, n, arms, str(outdir), no_prefill))
    return jobs


def main():
    from arms import ARMS
    from rooms import ROOM_YEARS
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--rooms", default=",".join(ROOM_YEARS))
    ap.add_argument("--arms", default="")
    ap.add_argument("--years", default="")
    ap.add_argument("--scale", type=float, default=1.0, help="fraction of the registered sims")
    ap.add_argument("--no-prefill", action="store_true",
                    help="the superseded simulator: no free-agent fill before week 1 "
                         "(writes under <outdir>_noprefill)")
    ap.add_argument("--out", default="", help="override the output directory name")
    ap.add_argument("--set", default="gates", choices=["gates", "board"],
                    help="gates: the preregistered gate arms -> results/; board: the "
                         "board-price addition (2020-2025) -> results_board/")
    a = ap.parse_args()
    if a.set == "board":
        from arms import BOARD_ARMS, BOARD_ROOMS, BOARD_YEARS
        arms = list(BOARD_ARMS)
        outdir = HERE / "results_board"
        years = set(BOARD_YEARS)
        rooms = list(BOARD_ROOMS) if a.rooms == ",".join(ROOM_YEARS) else a.rooms.split(",")
    else:
        arms = a.arms.split(",") if a.arms else list(ARMS)
        outdir = HERE / ("results" if not a.arms else "results_partial")
        years = {int(y) for y in a.years.split(",")} if a.years else set()
        rooms = a.rooms.split(",")
    # family first (the slowest, noisy draft), one-season rooms last
    if a.no_prefill:
        outdir = outdir.with_name(outdir.name + "_noprefill")
    if a.out:
        outdir = HERE / a.out
    jobs = jobs_for(rooms, years, arms, outdir, a.scale, a.no_prefill)
    print(f"{len(jobs)} blocks x {len(arms)} arms, {a.jobs} workers -> {outdir}", flush=True)
    t0 = time.time()
    done = 0
    with mp.Pool(a.jobs, maxtasksperchild=50) as p:
        for key, dt in p.imap_unordered(run_block, jobs):
            done += 1
            if dt is not None and (done % 10 == 0 or done == len(jobs)):
                el = time.time() - t0
                print(f"  {done}/{len(jobs)} {key} {dt:.0f}s  elapsed {el/60:.1f}m "
                      f"eta {el/done*(len(jobs)-done)/60:.0f}m", flush=True)


if __name__ == "__main__":
    main()
