"""Faithful Python ports of the two webapp decision rules, as league-sim
draft strategies.

  CurrentSuggest  webapp/app.js computePrediction() (2312-2409) as it is in
                  the working tree: on the clock, simulate the room to your
                  following pick with predictDraft(need) and the same
                  wouldDraft/backupOnly gates, price A (best now) and B
                  (best left at your following pick) on PICK_VALUE_FITS by
                  BOARD RANK, bench-weight 0.45, argmax of weighted wait
                  cost, ties by board rank. Never names K/DST.
  Card            the decision-card prototype (draft-tool spec item 1d): fixed slate,
                  score = V + W + T + M + H, TE dead zone, TE2/QB2 never
                  ranked, K forced only when picks left == unfilled K slots.

Both pick inside the simulator's shared legality layer
(DraftState.eligible_positions: POS_CAPS, K only in the last 2 rounds,
endgame forced fills), the same layer BPA and every published arm use. If
the rule's choice is not legal they take their next row; if nothing is
left they take the best legal player by board order (what a user does
when the panel names nobody, e.g. the last-round K).

Simulator stand-ins (stated in the report):
  - price / board = the season's historical FFC standard ADP (2025:
    FantasyPros); players off the board are priced by draft_rank (the
    sim's prior-season-points fallback) in place of Sleeper/ESPN.
  - the predictor's bots draft by ADP (the webapp's bots use ESPN rank).
  - the predictor's pool has no K (the webapp board carries no K/DST).
  - teams/handcuffs use the PRESEASON ADP-board team (the pool's own
    `team` is end-of-season, which would leak trades and releases).
"""
import json
import math
from pathlib import Path

from simfl.draft import DraftState
from simfl.strategies import DraftStrategy, DATA_DIR

HERE = Path(__file__).resolve().parent

# ---- webapp constants (app.js 345-385) --------------------------------
STARTER_SLOTS = {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "K": 1, "DST": 1}
ROSTER_CAPS = {"QB": 2, "RB": 6, "WR": 6, "TE": 2, "K": 1, "DST": 1}
FLEX_POSITIONS = ("RB", "WR")
PICK_VALUE_EXHAUSTED = 250
BENCH_WEIGHT = 0.45
WEBAPP_FITS = {  # app.js PICK_VALUE_FITS == pick_value_fits.json "pooled"
    "QB": [539.94, -72.38], "RB": [250.48, -37.89], "WR": [230.61, -32.35],
    "TE": [214.20, -30.58], "K": [336.93, -42.55]}
_ALL_FITS = json.loads((DATA_DIR / "pick_value_fits.json").read_text())


def fits_for(year: int, mode: str) -> dict:
    """mode 'webapp': the pooled 2020-25 curve the app ships (in-sample for
    2020-25 test seasons, out-of-sample for 2014-19). mode 'loso': the
    repo's leave-one-season-out curve for 2020-25; 2014-19 use the pooled
    curve, which never saw those seasons."""
    if mode == "loso" and str(year) in _ALL_FITS:
        return _ALL_FITS[str(year)]
    return WEBAPP_FITS


def E(fits, pos, slot):
    f = fits.get(pos)
    if not f:
        return 0.0
    x = min(max(slot or PICK_VALUE_EXHAUSTED, 1), PICK_VALUE_EXHAUSTED)
    return f[0] + f[1] * math.log(x)


def wait_cost(fits, pos, now_slot, later_slot):
    return max(0.0, E(fits, pos, now_slot) - E(fits, pos, later_slot))


def snake_team(pick, teams):
    rnd = math.ceil(pick / teams)
    idx = (pick - 1) % teams
    return idx + 1 if rnd % 2 == 1 else teams - idx


def next_pick_for_team(team, teams, picks_made):
    n = picks_made + 1
    while snake_team(n, teams) != team:
        n += 1
    return n


def would_draft(pos, have, rnd, rounds, must_fill):
    if have >= ROSTER_CAPS.get(pos, 6):
        return False
    if pos in ("K", "DST") and rounds - rnd > 2:
        return False
    if pos == "QB" and have >= 1 and rnd < 10:
        return False
    if pos == "TE" and have >= 1 and rnd < 12:
        return False
    if must_fill is not None and pos not in must_fill:
        return False
    return True


def backup_only(pos, have):
    return have >= STARTER_SLOTS.get(pos, 0) and pos not in FLEX_POSITIONS


def predict_draft(avail, team_counts, start, end, teams, rounds):
    """app.js predictDraft(algo='need'). avail: [(pid, pos)] in bot order.
    Returns the set of pids the bots take in picks start..end."""
    avail = list(avail)
    counts = [dict(c) for c in team_counts]
    pool_pos = {p for _, p in avail}
    gone = set()
    n = start
    while n <= end and avail:
        team = snake_team(n, teams)
        c = counts[team - 1]
        rnd = math.ceil(n / teams)
        gaps, gap_count = set(), 0
        for pos, k in STARTER_SLOTS.items():
            if pos not in pool_pos:
                continue
            g = k - c.get(pos, 0)
            if g > 0:
                gaps.add(pos)
                gap_count += g
        must = gaps if gap_count > rounds - rnd else None
        i = next((j for j, (_, pos) in enumerate(avail)
                  if would_draft(pos, c.get(pos, 0), rnd, rounds, must)), 0)
        pid, pos = avail.pop(i)
        c[pos] = c.get(pos, 0) + 1
        gone.add(pid)
        n += 1
    return gone


def price_of(p):
    return p.adp if p.adp is not None else float(p.draft_rank)


def team_counts(state: DraftState):
    return [{pos: t.count_pos(pos) for pos in ("QB", "RB", "WR", "TE", "K")}
            for t in state.teams]


def bot_pool(state: DraftState, depth=170):
    """Predictor input: the board without K, in the bots' order (ADP)."""
    av = [p for p in state.available if p.pos != "K"][:depth]
    av.sort(key=lambda p: (price_of(p), p.draft_rank))
    return [(p.pid, p.pos) for p in av]


def fallback(state, team, elig):
    for p in state.available:           # board (draft_rank) order
        if p.pos in elig:
            return p
    return state.available[0]


class _Base(DraftStrategy):
    fits_mode = "loso"

    def bind_year(self, year):
        self.year = year
        self.fits = fits_for(year, self.fits_mode)


# ======================================================================
class CurrentSuggest(_Base):
    name = "current"
    label = "Webapp current suggestion"

    def __init__(self, fits_mode="loso", qb_floor=1):
        super().__init__()
        self.fits_mode = fits_mode
        self.qb_floor = qb_floor     # diagnostic only: no QB before this round

    def pick(self, state, team, rng):
        lg = state.league
        teams, rounds = lg.n_teams, lg.rounds
        N = state.overall_pick
        slot = team.idx + 1
        elig = state.eligible_positions(team)
        follow = next_pick_for_team(slot, teams, N)
        gone = predict_draft(bot_pool(state), team_counts(state), N + 1,
                             min(follow - 1, teams * rounds), teams, rounds)
        my = {pos: team.count_pos(pos) for pos in ("QB", "RB", "WR", "TE", "K")}
        rnd = math.ceil(N / teams)
        board = [p for p in state.available if p.pos != "K"]  # webapp board
        pool_pos = {p.pos for p in board}
        gaps, gap_count = set(), 0
        for pos, k in STARTER_SLOTS.items():
            if pos not in pool_pos:
                continue
            g = k - my.get(pos, 0)
            if g > 0:
                gaps.add(pos)
                gap_count += g
        must = gaps if gap_count > rounds - rnd else None
        flex_open = my["RB"] + my["WR"] < STARTER_SLOTS["RB"] + STARTER_SLOTS["WR"] + 1
        options = []
        for pos in ("QB", "RB", "WR", "TE"):
            A = next((p for p in board if p.pos == pos), None)
            if A is None:
                continue
            B = next((p for p in board if p.pos == pos and p.pid not in gone), None)
            cost = wait_cost(self.fits, pos, A.draft_rank, B.draft_rank if B else None)
            bench = not (pos in gaps or (flex_open and pos in FLEX_POSITIONS))
            w = cost * BENCH_WEIGHT if bench else cost
            if backup_only(pos, my.get(pos, 0)):
                continue
            if not would_draft(pos, my.get(pos, 0), rnd, rounds, must):
                continue
            if pos == "QB" and rnd < self.qb_floor:
                continue
            options.append((-w, A.draft_rank, A))
        options.sort(key=lambda t: (t[0], t[1]))
        for _, _, A in options:
            if A.pos in elig:
                return A
        return fallback(state, team, elig)


# ======================================================================
class Card(_Base):
    name = "card"
    label = "Proposed decision card"

    DEFAULTS = dict(
        fits_mode="loso",
        value_cap=40.0, value_mult=1.0,
        wait_mult=1.0,
        qb_start=4, qb_late=10, qb_mid_pts=5.0, qb_late_pts=10.0,
        te_zone=(5, 9),          # None disables the dead-zone gate
        mark_scale=1.0, mark_cap=3.0, use_marks=True,
        cuff_pts=2.0, reach_picks=12,
        bench_weight=BENCH_WEIGHT,
        kforce=True,
        slate=True,              # False: every available QB/RB/WR/TE is scored
        qb_floor=1,              # diagnostic only (not in the proposal)
    )
    MARK_PTS = {10: -3, 16: 2, 17: 2, 18: 0, 13: 0}   # prototype RULES.markPts

    def __init__(self, **kw):
        super().__init__()
        bad = set(kw) - set(self.DEFAULTS)
        if bad:
            raise ValueError(f"unknown Card params {bad}")
        self.cfg = {**self.DEFAULTS, **kw}
        self.fits_mode = self.cfg["fits_mode"]
        self.diag = []           # per-pick diagnostics (gate firings)

    # -- per season, pregame inputs only --------------------------------
    def bind_year(self, year):
        super().bind_year(year)
        from simfl.montecarlo import get_pool
        from simfl.data import load_adp
        pool, _ = get_pool(year)
        # preseason team from the ADP board (pool.team is end-of-season)
        adp = load_adp(year)
        by_key = {(e["pos"], float(e["adp"])): e.get("team", "") for e in adp}
        self.pre_team = {}
        for p in pool:
            if p.adp is not None:
                self.pre_team[p.pid] = by_key.get((p.pos, float(p.adp)), "")
        rooms = {}
        for p in sorted((q for q in pool if q.adp is not None and q.pos == "RB"),
                        key=lambda q: (q.adp, q.name)):
            t = self.pre_team.get(p.pid)
            if t:
                rooms.setdefault(t, []).append(p.pid)
        self.cuff_of_starter = {}
        for pids in rooms.values():
            for a, b in zip(pids, pids[1:]):
                self.cuff_of_starter[a] = b
        # marks: findings_marks.py replayed (export_marks.py), 2018-2025 only
        self.marks = {}
        if self.cfg["use_marks"]:
            import csv
            from simfl.data import norm_name
            name_pos = {(norm_name(p.name), p.pos): p.pid for p in pool}
            pids = {p.pid for p in pool}
            with open(HERE / "out" / "marks_hist_full.csv", newline="") as f:
                for r in csv.DictReader(f):
                    if int(r["year"]) != year:
                        continue
                    pid = r["pid"] if r["pid"] in pids else name_pos.get(
                        (norm_name(r["name"]), r["pos"]))
                    if pid:
                        self.marks.setdefault(pid, []).append(
                            (int(r["finding"]), r["dir"]))

    def _M(self, pid):
        tot = 0.0
        for f, d in self.marks.get(pid, ()):
            sgn = -1 if d == "fade" else 1 if d == "buy" else 0
            tot += sgn * abs(self.MARK_PTS.get(f, 0))
        tot *= self.cfg["mark_scale"]
        cap = self.cfg["mark_cap"]
        if cap is not None:
            tot = max(-cap, min(cap, tot))
        return tot

    def _qb_timing(self, rnd):
        c = self.cfg
        if rnd < c["qb_start"]:
            return 0.0
        return c["qb_mid_pts"] if rnd < c["qb_late"] else c["qb_late_pts"]

    def pick(self, state, team, rng):
        c = self.cfg
        lg = state.league
        teams, rounds = lg.n_teams, lg.rounds
        N = state.overall_pick
        slot = team.idx + 1
        rnd = math.ceil(N / teams)
        elig = state.eligible_positions(team)
        last_pick = teams * rounds
        follow = next_pick_for_team(slot, teams, N)
        my = {pos: team.count_pos(pos) for pos in ("QB", "RB", "WR", "TE", "K")}

        # K forcing: picks left (incl. this one) == unfilled K slots
        my_left = sum(1 for n in range(N, last_pick + 1) if snake_team(n, teams) == slot)
        k_need = 1 if my["K"] == 0 else 0
        if c["kforce"] and k_need and my_left <= k_need and "K" in elig:
            ks = sorted((p for p in state.available if p.pos == "K"),
                        key=lambda p: (price_of(p), p.name))
            if ks:
                return ks[0]

        avail = sorted((p for p in state.available if p.pos != "K"),
                       key=lambda p: (price_of(p), p.name))
        gone = set()
        if follow <= last_pick:
            gone = predict_draft(bot_pool(state), team_counts(state), N + 1,
                                 follow - 1, teams, rounds)
        flex_open = my["RB"] + my["WR"] < STARTER_SLOTS["RB"] + STARTER_SLOTS["WR"] + 1
        bw = c["bench_weight"]
        wait = {}
        for pos in ("QB", "RB", "WR", "TE"):
            A = next((p for p in avail if p.pos == pos), None)
            if A is None:
                continue
            B = next((p for p in avail if p.pos == pos and p.pid not in gone), None)
            bench = my[pos] >= STARTER_SLOTS[pos] and not (flex_open and pos in FLEX_POSITIONS)
            cost = wait_cost(self.fits, pos, price_of(A), price_of(B) if B else None)
            wait[pos] = (A.pid, cost * bw if bench else cost)

        my_rbs = [p.pid for p in team.roster if p.pos == "RB"]
        cuff_for = {}
        for s in my_rbs:
            b = self.cuff_of_starter.get(s)
            if b:
                cuff_for[b] = s

        # slate
        if c["slate"]:
            quota = {"RB": 4, "WR": 4,
                     "QB": (1 if rnd >= 11 else 0) if my["QB"] else 2,
                     "TE": 0 if my["TE"] else 2}
            slate, cnt = {}, {}
            for p in avail:
                if cnt.get(p.pos, 0) >= quota.get(p.pos, 0):
                    continue
                cnt[p.pos] = cnt.get(p.pos, 0) + 1
                slate[p.pid] = p
            extra = 0
            for p in avail:
                if extra >= 4:
                    break
                if p.pos not in ("RB", "WR") or p.pid in slate:
                    continue
                slate[p.pid] = p
                extra += 1
            avail_ids = {p.pid: p for p in avail}
            for b in cuff_for:
                if b in avail_ids:
                    slate[b] = avail_ids[b]
            rows_in = list(slate.values())
        else:
            rows_in = avail[:60]

        rows = []
        dz_blocked_top = False
        for p in rows_in:
            startable = my[p.pos] < STARTER_SLOTS[p.pos] or (flex_open and p.pos in FLEX_POSITIONS)
            pr = price_of(p)
            v = E(self.fits, p.pos, pr) - E(self.fits, p.pos, N)
            v = max(-c["value_cap"], min(c["value_cap"], v)) * c["value_mult"]
            V = v * (1.0 if startable else bw)
            W = wait[p.pos][1] * c["wait_mult"] if p.pos in wait and wait[p.pos][0] == p.pid else 0.0
            T = self._qb_timing(rnd) if (p.pos == "QB" and my["QB"] == 0) else 0.0
            dz = c["te_zone"]
            in_dead = p.pos == "TE" and dz is not None and dz[0] <= rnd <= dz[1]
            M = self._M(p.pid) if c["use_marks"] else 0.0
            reach = N - pr < -c["reach_picks"]
            H = c["cuff_pts"] if (p.pid in cuff_for and not reach) else 0.0
            eligible = not (in_dead and pr < N) and not (p.pos == "TE" and my["TE"]) \
                and not (p.pos == "QB" and my["QB"]) \
                and not (p.pos == "QB" and rnd < c["qb_floor"])
            score = V + W + T + M + H
            rows.append((eligible, score, pr, p.name, p, in_dead and pr < N))
        rows.sort(key=lambda r: (-(r[1] if r[0] else -1e9), r[2], r[3]))
        for eligible, score, pr, nm, p, _ in rows:
            if eligible and p.pos in elig:
                return p
        return fallback(state, team, elig)


def make_card(**kw):
    return lambda: Card(**kw)
