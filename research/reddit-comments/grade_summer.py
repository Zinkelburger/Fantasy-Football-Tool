"""S: does a reader's call on a whole summer beat the price?  grade_summer.py 2026 haiku_a haiku_b

The call is the mean of the readers. Also: each reader alone, how often they agree, and the lean of the lines they picked.
"""
import sys

import numpy as np

import grade as G


def main():
    y, readers = int(sys.argv[1]), sys.argv[2:]
    by = [{r["key"]: r for r in G.load(y, a)} for a in readers]
    ks = [k for k in by[0] if all(k in b for b in by)]
    rows = [dict(by[0][k], call=float(np.mean([b[k]["call"] for b in by])), known=any(b[k]["known"] for b in by),
                 sure=float(np.mean([b[k]["call"] * (b[k]["sure"] or 1) for b in by])), items=[i for b in by for i in b[k]["items"]]) for k in ks]
    print(f"{len(rows)} players read by all; same call {np.mean([len({b[k]['call'] for b in by}) == 1 for k in ks]):.0%}, "
          f"opposite calls {np.mean([{1, -1} <= {b[k]['call'] for b in by} for k in ks]):.0%}")
    call = lambda q: q["call"]  # noqa: E731
    G.line("S all players", G.slope(rows, call), G.right(rows))
    G.line("S weeks 1-4 use", G.slope(rows, call, "use"))
    for a, b in zip(readers, by):
        G.line(f"{a} alone", G.slope(list(b.values()), call), G.right(list(b.values())))
    G.line("call times how sure (1-3)", G.slope(rows, lambda q: q["sure"]))
    for name, sub in (("price 1-100", [q for q in rows if q["rank"] <= 100]), ("after 100", [q for q in rows if q["rank"] > 100]),
                      ("name known", [q for q in rows if q["known"]]), ("name not known", [q for q in rows if not q["known"]]),
                      *((p, [q for q in rows if q["pos"] == p]) for p in ("QB", "RB", "WR", "TE"))):
        G.line(name, G.slope(sub, call), G.right(sub))
    G.line("lean of the lines they picked", G.slope(rows, G.net(lambda i: True)))
    for lab, f in (("both better", lambda c: c == 1), ("one better", lambda c: 0 < c < 1), ("nothing", lambda c: c == 0), ("one worse", lambda c: -1 < c < 0), ("both worse", lambda c: c == -1)):
        z = np.array([q["z"] for q in rows if f(q["call"])])
        if len(z):
            print(f"    {lab:12} {len(z):4} players, beat price {np.mean(z > 0):.0%}, mean {z.mean():+.2f} SD")


if __name__ == "__main__":
    main()
