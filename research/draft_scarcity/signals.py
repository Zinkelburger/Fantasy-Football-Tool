"""Pure functions behind the positional-scarcity signal. SPEC.md describes
the same functions for webapp/app.js; test_signals.py and test_vectors.json
pin them. No I/O here."""
import math
from functools import lru_cache

SLATE = {"RB": 3, "WR": 3, "QB": 2, "TE": 2}
POSITIONS = ("QB", "RB", "WR", "TE")
STARTERS = {"QB": 1, "RB": 2, "WR": 2, "TE": 1}
FLEX = [("RB", "WR")]                     # one entry per flex slot: who may fill it
CAPS = {"QB": 2, "RB": 6, "WR": 6, "TE": 2}
# share of 18 weeks a drafted player is out: (games missed + bye) / 18, finding 37
MISS = {"QB": .170, "RB": .198, "WR": .182, "TE": .207}
CURVE_MAX = 250


# ------------------------------------------------------------ snake turns
def snake_team(pick, teams):
    r, i = divmod(pick - 1, teams)
    return i + 1 if r % 2 == 0 else teams - i


def horizons(N, slot, teams, rounds):
    """(F, kF, H, kH): my next pick and the opponent picks before it; my first
    later pick with at least teams/2 opponent picks before it. H = F if there
    is none; (None, 0, None, 0) at my last pick."""
    F = H = None
    kF = kH = k = 0
    for n in range(N + 1, teams * rounds + 1):
        if snake_team(n, teams) != slot:
            k += 1
            continue
        if F is None:
            F, kF = n, k
        if k >= teams / 2:
            H, kH = n, k
            break
    if H is None:
        H, kH = F, kF
    return F, kF, H, kH


# ------------------------------------------------------------ value by slot
def value(fits, pos, slot):
    a, b = fits[pos]
    return a + b * math.log(min(max(slot, 1.0), CURVE_MAX))


# ------------------------------------------------------------ who gets taken
def p_gone(price, N, end, params):
    """Chance an available player is taken before pick `end`, given he is still
    there at pick N: his pick ~ Normal(price, sd = c + d x price)."""
    c, d = params
    sd = max(0.5, c + d * min(price, CURVE_MAX))
    sf = lambda n: 0.5 * math.erfc((n - 0.5 - price) / sd / math.sqrt(2))
    here = sf(N)
    return 1.0 if here < 1e-300 else min(1.0, max(0.0, 1 - sf(end) / here))


# Display model: p_gone recalibrated on the league's drafts of 2020 and 2022-25
# (recal.py, offset only). RB/WR go faster than their ADP says here.
SPREAD = (2.0, 0.25)
RECAL = dict(a=-0.561, b=0.922, rbwr=0.941)


def p_gone_shown(pos, price, N, end, params=SPREAD, recal=RECAL):
    if end <= N + 1:
        return 0.0
    p = min(.995, max(.005, p_gone(price, N, end, params)))
    z = recal["a"] + recal["b"] * math.log(p / (1 - p)) + (recal["rbwr"] if pos in ("RB", "WR") else 0.0)
    return 1 / (1 + math.exp(-z))


def likely_left(names, ps):
    """The first player in board order with at least an even chance that he or
    someone ahead of him is still there; None if the position may be empty."""
    none = 1.0
    for x, p in zip(names, ps):
        none *= p
        if none <= 0.5:
            return x
    return None


def best_left(ps):
    """ps = P(gone) in board order at one position. Returns the chance that
    each is the best one left, and the chance that all are gone."""
    out, none = [], 1.0
    for p in ps:
        out.append(none * (1 - p))
        none *= p
    return out, none


def expect_best(vals, ps, floor):
    w, none = best_left(ps)
    return sum(a * b for a, b in zip(w, vals)) + none * floor


# ------------------------------------------------------------ my lineup
@lru_cache(None)
def binom_ge(n, m, k):
    return sum(math.comb(n, j) * m ** j * (1 - m) ** (n - j) for j in range(k, n + 1))


def groups(starters, flex):
    """Positions joined by a flex slot share backups: connected components."""
    gs = [{p} for p in POSITIONS if starters.get(p, 0) or any(p in f for f in flex)]
    for f in flex:
        hit = [g for g in gs if g & set(f)]
        gs = [g for g in gs if not g & set(f)] + [set().union(*hit)] if hit else gs
    return [tuple(p for p in POSITIONS if p in g) for g in gs]


def lineup_value(roster, floors, starters=STARTERS, flex=FLEX, miss=MISS):
    """roster: [(pos, points)]. Starters at full value, an empty slot at the
    floor, the k-th backup at P(at least k starters out) x (value - floor)."""
    total = 0.0
    for g in groups(starters, flex):
        mine = sorted(((v, p) for p, v in roster if p in g), reverse=True)
        n, used = 0, set()
        for pos in g:
            s = starters.get(pos, 0)
            n += s
            got = [i for i, (v, p) in enumerate(mine) if p == pos][:s]
            used.update(got)
            total += sum(max(mine[i][0], floors[pos]) for i in got) + (s - len(got)) * floors[pos]
        # narrowest flex first, so a wide flex takes what is left
        for f in sorted((f for f in flex if set(f) & set(g)), key=len):
            n += 1
            i = next((i for i, (v, p) in enumerate(mine) if i not in used and p in f), None)
            fl = max(floors[p] for p in f if p in floors)
            if i is None:
                total += fl
            else:
                used.add(i)
                total += max(mine[i][0], fl)
        m = sum(miss[p] for p in g) / len(g)
        k = 0
        for i, (v, p) in enumerate(mine):
            if i in used:
                continue
            k += 1
            if k > n:
                break
            total += binom_ge(n, m, k) * max(0.0, v - floors[p])
    return total


@lru_cache(200000)
def _lineup2(roster, floors, starters, flex, miss):
    floors, starters, miss = dict(floors), dict(starters), dict(miss)
    total = 0.0
    for g in groups(starters, flex):
        slots = [(p,) for p in g for _ in range(starters.get(p, 0))]
        slots += sorted((f for f in flex if set(f) & set(g)), key=len)
        fl = [max(floors[p] for p in s if p in floors) for s in slots]
        # the players who can matter: starters + flexes + 2 deep at each position
        mine = []
        for p in g:
            can = sum(1 for s in slots if p in s)
            mine += [(v / (1 - miss[p]), p) for v in sorted((v for q, v in roster if q == p), reverse=True)[:can + 2]]
        mine.sort(reverse=True)

        def rec(i, open_slots, prob):
            """Best lineup over who is in: players in value order, each takes the
            narrowest open slot he fits if he beats its floor."""
            if i == len(mine) or not open_slots:
                return prob * sum(fl[j] for j in open_slots)
            v, p = mine[i]
            m = miss[p]
            out = rec(i + 1, open_slots, prob * m)
            j = next((j for j in open_slots if p in slots[j] and v > fl[j]), None)
            if j is None:
                return out + rec(i + 1, open_slots, prob * (1 - m))
            return out + prob * (1 - m) * v + rec(i + 1, tuple(x for x in open_slots if x != j), prob * (1 - m))
        total += rec(0, tuple(range(len(slots))), 1.0)
    return total


def lineup_value2(roster, floors, starters=STARTERS, flex=FLEX, miss=MISS):
    """Signal (c2): the expected best lineup when each player is out with
    chance m independently; absences are enumerated, so a WR never covers an
    RB slot. Every value is a season total: v / (1 - m) while he is in."""
    fz = lambda d: tuple(sorted(d.items()))
    return _lineup2(tuple(sorted((p, round(v, 3)) for p, v in roster)), fz(floors), fz(starters),
                    tuple(tuple(f) for f in flex), fz(miss))


def drop_offs(by_pos, N, end, roster, fits, params, floors, starters=STARTERS,
              flex=FLEX, miss=MISS, depth=12, lineup=lineup_value):
    """by_pos: {pos: [(name, board price, room price)]}, available, board order.
    roster: [(pos, board price)]. end: the horizon pick.
    Returns {pos: dict(now, drop, mine_now, mine_drop, p)}."""
    base = [(p, value(fits, p, s)) for p, s in roster]
    L0 = lineup(base, floors, starters, flex, miss)
    out = {}
    for pos, rows in by_pos.items():
        rows = rows[:depth]
        if not rows:
            continue
        ps = [p_gone(r, N, end, params) for _, _, r in rows]
        vals = [value(fits, pos, s) for _, s, _ in rows]
        gains = [lineup(base + [(pos, v)], floors, starters, flex, miss) - L0 for v in vals]
        out[pos] = dict(now=rows[0][0], p=ps,
                        drop=max(0.0, vals[0] - expect_best(vals, ps, value(fits, pos, CURVE_MAX))),
                        mine_now=gains[0],
                        mine_drop=max(0.0, gains[0] - expect_best(gains, ps, 0.0)))
    return out


def pair_choice(by_pos, allowed, N, F, H, roster, fits, params, floors, **k):
    """Two picks close together: the position losing most by H, then the one
    losing most given the first; returns (first, second, take_now)."""
    a = drop_offs(by_pos, N, H, roster, fits, params, floors, **k)
    pick = lambda d, by, ok: max((p for p in ok if p in d), key=lambda p: (d[p]["mine_drop"], -by[p][0][1]), default=None)
    p1 = pick(a, by_pos, allowed)
    if p1 is None:
        return None, None, None
    by2 = dict(by_pos)
    by2[p1] = by_pos[p1][1:]
    b = drop_offs(by2, N, H, roster + [(p1, by_pos[p1][0][1])], fits, params, floors, **k)
    p2 = pick(b, by2, allowed)
    if p2 is None or p2 == p1:
        return p1, p2, p1
    risk = lambda p: p_gone(by_pos[p][0][2], N, F, params)
    return p1, p2, (p1 if risk(p1) >= risk(p2) else p2)
