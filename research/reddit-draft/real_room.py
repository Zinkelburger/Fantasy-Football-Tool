"""The real family draft of a season, played again with one seat changed (PLAN.md, last section).

    ../../.venv-league-sim/bin/python real_room.py board              # board order in every seat, 2020-2026
    ../../.venv-league-sim/bin/python real_room.py opus files 34      # Opus in 2026: 24 drafts over all seats, then 10 more in the owner's
    ../../.venv-league-sim/bin/python real_room.py score

League data is read from win-plan-2027's cache outside this public repo; drafts go to local/room/ (gitignored). Teams are seat numbers only.
"""
import concurrent.futures as cf
import functools
import json
import pathlib
import random
import sys

import numpy as np

import sim
from simfl.draft import run_draft
from simfl.models import PlayerSeason, Team
from simfl.season import play_season
from simfl.strategies import BPA
from simfl.waivers import PointsChaser, WaiverPolicy

CACHE, OUT = pathlib.Path.home() / ".cache/ff-win-plan-2027", sim.L / "room"
NICK = dict(zip("Cardinals Falcons Ravens Bills Panthers Bears Bengals Browns Cowboys Broncos Lions Packers Texans Colts Jaguars Chiefs Raiders Chargers Rams Dolphins Vikings Patriots Saints Giants Jets Eagles Steelers 49ers Seahawks Buccaneers Titans Commanders Washington Football".split(),
                "ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LV LAC LA MIA MIN NE NO NYG NYJ PHI PIT SF SEA TB TEN WAS WAS WAS".split()))


SAME = {"Kenneth Gainwell": "Kenny Gainwell", "William Fuller V": "Will Fuller", "Robby Anderson": "Robbie Chosen", "Robbie Anderson": "Robbie Chosen"}   # ESPN's name: nflverse's


@functools.lru_cache(None)
def real(y):
    """(pool, table, picks as [(seat, player)], owner's seat). A man without a stat line all season is kept as one who scores nothing."""
    import summer_outcomes as SO
    pool, table = sim.season(y)
    s, info = json.loads((CACHE / f"season_{y}.json").read_text()), {}
    for f in sorted(CACHE.glob(f"wk_{y}_*.json")):
        info.update({int(i): v for i, v in json.loads(f.read_text())["info"].items()})
    at = {(SO.key(p.name), p.pos): p for p in pool if p.pos != "DST"}
    dst = {p.name.split()[0]: p for p in pool if p.pos == "DST"}
    draft = sorted(s["draft"])
    seat = {t: k for k, (_, _, t) in enumerate(draft[:12])}
    extra, picks = [], []
    for o, i, t in draft:
        n, pos = info[i][:2]
        n = SAME.get(n, n)
        if n.endswith("D/ST"):
            p = dst.get(NICK[n.split()[-2]])
        else:
            p = at.get((SO.key(n), pos)) or at.get((SO.key(sim.D.ALIASES.get(sim.D.norm_name(n), n)), pos))
        if p is None:
            p = PlayerSeason(pid=f"none-{i}", name=n, pos=pos, team="", adp=None, adp_sd=20, rookie=False, bye=0, week_pts={}, draft_rank=900 + len(extra), pos_rank=200)
            extra.append(p)
        picks.append((seat[t], p))
    if extra:
        print(y, "no stat line:", [p.name for p in extra], file=sys.stderr)
        pool = pool + extra
        table = sim.ProjectionTable(pool)
    assert len({p.pid for _, p in picks}) == 192, y
    return pool, table, picks, next((seat[t["id"]] for t in s["teams"] if t["me"]), None)


class Real(BPA):
    """A family member: his real picks, and the best-priced man of the same position where the changed seat got in the way."""

    def __init__(self, y, seat):
        super().__init__()
        self.plan = [p for k, p in real(y)[2] if k == seat]
        self.when = {p.pid: o for o, (_, p) in enumerate(real(y)[2], 1)}

    def pick(self, state, team, rng):
        want = self.plan[len(team.roster)]
        free = [p for p in state.available if p.pos == want.pos]
        if any(p.pid == want.pid for p in free):
            fell = [p for p in free if self.when.get(p.pid, 999) < state.overall_pick and p.draft_rank < want.draft_rank]
            return fell[0] if fell else want
        return free[0]


def draft(y, seat=None, hero=None):
    """Rosters by seat, as pids in the order drafted."""
    pool, _, _, _ = real(y)
    who = [hero if k == seat else Real(y, k) for k in range(12)]
    teams = [Team(idx=k, name=str(k), strategy=s) for k, s in enumerate(who)]
    run_draft(pool, teams, sim.LEAGUE, random.Random(1))
    return [[p.pid for p in t.roster] for t in teams]


def season(y, rosters, policy=WaiverPolicy, n=60):
    """All-play, wins, points and playoffs of every seat, over n schedules, the same waiver rule for all."""
    pool, table, _, _ = real(y)
    by, got = {p.pid: p for p in pool}, []
    for r in range(n):
        ts = []
        for k, ros in enumerate(rosters):
            s = BPA()
            s.waiver_policy = policy(.6) if policy is PointsChaser else policy()
            ts.append(Team(idx=k, name=str(k), strategy=s, roster=[by[p] for p in ros], drafted_round={p: i + 1 for i, p in enumerate(ros)}))
        res = play_season(pool, ts, sim.LEAGUE, table, random.Random(1000 + r))
        got.append([(t.all_play_pct, t.wins + .5 * t.ties, t.points_for, t in res.playoff_seeds) for t in ts])
    return np.array(got, float).mean(0)


def board_year(y):
    base = season(y, draft(y))
    return y, [(base[k].tolist(), season(y, draft(y, k, BPA()))[k].tolist()) for k in range(12)]


def board_all():
    out = {}
    with cf.ProcessPoolExecutor(4) as ex:
        got = list(ex.map(board_year, range(2020, 2027)))
    for y, g in got:
        out[y] = g
        d = [b[0] - a[0] for a, b in out[y]]
        print(y, f"board order minus the real person, all-play {np.mean(d):+.3f}, better in {sum(x > 0 for x in d)} of 12 seats; wins {np.mean([b[1] - a[1] for a, b in out[y]]):+.2f}", flush=True)
    (OUT / "board.json").write_text(json.dumps(out))


def one(job):
    from draft import Opus
    arm, i = job
    me = real(2026)[3]
    seat = i % 12 if i < 24 else me
    f = OUT / f"{arm}_{i:02}.json"
    if f.exists():
        return f"{f.name} done before"
    why = ""
    for _ in range(3):
        hero = None
        try:
            hero = Opus(2026, arm)
            ros = draft(2026, seat, hero)
            f.write_text(json.dumps(dict(arm=arm, i=i, seat=seat, rosters=ros, log=hero.log, wrong=hero.wrong), ensure_ascii=False))
            return f"{f.name} seat {seat + 1}"
        except (RuntimeError, OSError, ValueError) as e:
            why = f"{type(e).__name__} {e}"
        finally:
            if hero:
                try:
                    hero.talk.close()
                except Exception:  # noqa: BLE001
                    hero.talk.p.kill()
    return f"{f.name} FAILED {why}"


def ci(d):
    d = np.array(d, float)
    b = np.random.default_rng(1).choice(d, (10000, len(d))).mean(1)
    return f"{d.mean():+.3f} ({np.quantile(b, .025):+.3f}, {np.quantile(b, .975):+.3f}), better in {sum(d > 0)} of {len(d)}"


def _job(j):
    ros, pol, k = j
    return season(2026, ros, pol, 30)[k if k is not None else slice(None)]


def score():
    _, _, _, me = real(2026)
    runs = [json.loads(f.read_text()) for a in ("board", "files", "names") for f in sorted(OUT.glob(f"{a}_[0-9][0-9].json"))]
    plain, swap = draft(2026), [draft(2026, k, BPA()) for k in range(12)]
    ex = cf.ProcessPoolExecutor(8)
    for pol in (WaiverPolicy, PointsChaser):
        print(f"\n== 2026, everybody on {pol.__name__}")
        jobs = [(plain, pol, None)] + [(swap[k], pol, k) for k in range(12)] + [(g["rosters"], pol, g["seat"]) for g in runs]
        base, *rest = ex.map(_job, jobs)
        G = {"real": {k: [base[k]] for k in range(12)}, "board order": {k: [rest[k]] for k in range(12)}, **{a: {k: [] for k in range(12)} for a in ("board", "files", "names")}}
        for g, x in zip(runs, rest[12:]):
            G[g["arm"]][g["seat"]].append(x)
        M = {a: np.array([np.mean(G[a][k], 0) for k in range(12)]) for a in G if all(G[a][k] for k in range(12))}
        for a, m in M.items():
            print(f"{a:12} all seats: all-play {m[:, 0].mean():.3f} wins {m[:, 1].mean():.1f} points {m[:, 2].mean():.0f} playoffs {m[:, 3].mean():.0%}   | owner's seat: "
                  + "all-play {:.3f} wins {:.1f} points {:.0f} playoffs {:.0%}".format(*m[me]) + f"  spread {min(x[0] for x in G[a][me]):.3f}-{max(x[0] for x in G[a][me]):.3f} n={len(G[a][me])}")
        for a, b in (("board order", "real"), ("board", "real"), ("files", "real"), ("names", "real"), ("files", "board"), ("files", "board order"), ("names", "board")):
            if a in M and b in M:
                print(f"   {a + ' - ' + b:26} {ci(M[a][:, 0] - M[b][:, 0])}")
        print("   by seat, real / board order / files:", "  ".join(f"{k + 1}{'*' if k == me else ''} {M['real'][k, 0]:.2f}/{M['board order'][k, 0]:.2f}/{M['files'][k, 0]:.2f}" for k in range(12)) if "files" in M else "")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    if sys.argv[1] == "board":
        board_all()
    elif sys.argv[1] == "opus":
        real(2026), sim.ids(2026)
        with cf.ThreadPoolExecutor(6) as ex:
            for x in ex.map(one, [(sys.argv[2], i) for i in range(int(sys.argv[3]))]):
                print(x, flush=True)
    else:
        score()
