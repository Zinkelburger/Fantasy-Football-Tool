"""Test vectors for the app port: random and hand-made states through
signals.py, including other lineups. Writes test_vectors.json."""
import json
import random

import data as D
from signals import (FLEX, POSITIONS, RECAL, SPREAD, STARTERS, best_left, horizons, likely_left, p_gone, p_gone_shown, drop_offs)

LINEUPS = {"owner": (STARTERS, FLEX), "superflex": (STARTERS, [("RB", "WR"), ("QB", "RB", "WR", "TE")]),
           "two TE, TE flex": (dict(STARTERS, TE=2), [("RB", "WR", "TE")]), "no flex": (STARTERS, [])}


def main():
    rng = random.Random(2027)
    f = {p: [round(v, 2) for v in D.fits()[p]] for p in POSITIONS}
    w = {p: round(D.floors(f)[p], 4) for p in POSITIONS}
    out = dict(about="Expected output of research/draft_scarcity/signals.py; a port must match to 1e-6. by_pos rows: [name, board price, room price].",
               fits=f, params=list(SPREAD), recal=RECAL, floors=w, horizons=[], gone=[], cases=[])
    for N, s, t, r in [(11, 11, 12, 16), (14, 11, 12, 16), (12, 12, 12, 16), (13, 12, 12, 16), (1, 1, 12, 16), (6, 6, 12, 16), (179, 11, 12, 16),
                       (182, 11, 12, 16), (4, 4, 10, 15), (8, 8, 8, 14)]:
        out["horizons"].append(dict(N=N, slot=s, teams=t, rounds=r, want=horizons(N, s, t, r)))
    for pos, a, N, e in [("RB", 60, 59, 62), ("RB", 60, 59, 83), ("QB", 60, 59, 83), ("TE", 5, 100, 120), ("WR", 200, 11, 35), ("WR", 30, 30, 31), ("QB", 1, 180, 192)]:
        out["gone"].append(dict(pos=pos, price=a, N=N, end=e, raw=p_gone(a, N, e, SPREAD), shown=p_gone_shown(pos, a, N, e)))
    for i in range(24):
        name = list(LINEUPS)[i % 4]
        st, fx = LINEUPS[name]
        N = rng.randrange(1, 170)
        by = {}
        for p in POSITIONS:
            n = rng.choice([0, 1, 4, 14])
            by[p] = [[f"{p}{j}", a, round(max(1, a + rng.gauss(0, 12)), 1)] for j, a in enumerate(sorted(round(rng.uniform(max(1, N - 30), N + 90), 1) for _ in range(n)))]
        roster = [[rng.choice(POSITIONS), round(rng.uniform(1, max(2, N)), 1)] for _ in range(N // 12)]
        end = N + rng.randrange(7, 24)
        got = drop_offs({p: [tuple(r) for r in v] for p, v in by.items()}, N, end, [tuple(r) for r in roster], f, SPREAD, w, st, fx)
        ps = {p: [p_gone_shown(p, r[2], N, end) for r in v] for p, v in by.items()}
        out["cases"].append(dict(lineup=name, starters=st, flex=[list(x) for x in fx], N=N, end=end, by_pos=by, roster=roster,
                                 want={p: {k: v[k] for k in ("now", "drop", "mine_now", "mine_drop")} for p, v in got.items()},
                                 likely_left={p: likely_left([r[0] for r in by[p]], ps[p]) for p in by},
                                 expected_left={p: sum(1 - x for x in ps[p]) for p in by}))
    (D.HERE / "test_vectors.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
