"""The 2026 case files suggested four things to look for in a backfield. They were written
knowing 2026, so the test is 2021-2025; 2026 is printed beside it. `python lessons_test.py`

Fixed before running (2026-12-22). Pairs: two drafted backs of one team, A priced above B.
Named = a reporter or coach said it.
  1  A, when a named report gives B the job (JOB +1)                      expected: below price
  2  B, the same report                                                   expected: above price
  3  A, when a named report calls it shared or names a rival (SHARE, RIVAL) expected: nothing
  4  A, no named JOB +1 for anybody                                       comparison
  5  B, when A is hurt 21+ days and still open (long_injury.py)           expected: above price
  6  A, line 1 and himself hurt or out in the last 14 days                expected: well below
"""
from collections import defaultdict

import polars as pl
from analyse import effect, load, outcomes, show
from long_injury import by_reader, long


def main():
    R = load()
    o = outcomes(R)
    G = by_reader(R)
    named = defaultdict(set)
    for r in R:
        if r["source"] in ("reporter", "coach"):
            named[(r["year"], r["key"])].add((r["type"], r["dir"]))
    rooms = defaultdict(list)
    for r in o.filter(pl.col("pos") == "RB").sort("rank").iter_rows(named=True):
        rooms[(r["year"], r["team"])].append((r["year"], r["key"]))
    got = defaultdict(set)
    for room in rooms.values():
        for i, a in enumerate(room):
            below = room[i + 1:]
            if not below:
                continue
            up = [b for b in below if ("JOB", 1) in named[b]]
            if up:
                got["1 dearer back, cheaper one given the job"].add(a)
                got["2 cheaper back given the job"].update(up)
                if G.get(a) and G[a][-1][1] != "BACK" and G[a][-1][0] <= 14:
                    got["6 line 1 and hurt in the last 14 days"].add(a)
            elif ("JOB", 1) not in named[a]:
                got["4 dearer back, nobody given the job"].add(a)
            if any(t in ("SHARE", "RIVAL") for t, _ in named[a]):
                got["3 dearer back, shared or a rival named"].add(a)
            if a in G and long(G[a]):
                got["5 cheaper back, dearer one hurt and open"].update(below)
    rb = o.filter(pl.col("pos") == "RB")
    rows = []
    for name in sorted(got):
        for when, yrs in (("2021-2025", range(2021, 2026)), ("2026", [2026])):
            e = effect(rb.filter(pl.col("year").is_in(list(yrs))), {x for x in got[name] if x[0] in yrs}, "p")
            if e:
                rows.append(dict(group=name, seasons=when, **e))
    show("BACKFIELD LESSONS", rows, "lessons.csv")


if __name__ == "__main__":
    main()
