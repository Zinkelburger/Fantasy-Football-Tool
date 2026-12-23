"""Which kinds of line told something the price did not?

    ../../.venv-league-sim/bin/python grade_lines.py 2022               # one season
    ../../.venv-league-sim/bin/python grade_lines.py 2022 2023 ...      # pooled
    ... --clean      leaves out every line whose reader knew the player
    ... --eyes       the wider eyewitness set alone; --both: with the first set
    ... --placebo    how often the same table cries wolf when results are dealt out at random

A kind's effect: slope of points against price (SD) on the lean of a player's lines of that kind (+1, 0, -1),
year-by-position held fixed, errors clustered by player.
"""
import json
import sys

import numpy as np
import polars as pl

import grade as G
from units import LOCAL, SO

TYPES = "OUT HURT BACK HOLDOUT JOB SHARE PLAN RIVAL QBTEAM CAMPPLAY PRAISE PRICE NONE".split()
HOW, WHO = "COUNT TASK SEEN TOLD ARGUED BARE".split(), "there reporter club analyst fan".split()


def load(y, clean=False, what="lines"):
    """[player rows], each with his labelled lines."""
    d = LOCAL / str(y) / what
    L, bad, named, right = json.loads((d / "rows.json").read_text()), 0, 0, set()
    refs = json.loads((LOCAL / str(y) / "refs.json").read_text())
    for f in sorted(d.glob("r*.tsv")):
        for x in f.read_text().splitlines():
            q = x.strip().split("\t")
            if len(q) != 6 or q[1] not in TYPES or q[2] not in ("1", "0", "-1", "+1") or q[3] not in HOW or q[4] not in WHO or int(q[0]) >= len(L):
                bad += bool(x.strip())
                continue
            L[int(q[0])].update(type=q[1], dir=int(q[2]), how=q[3], who=q[4], worth=q[5] == "1")
    for f in d.glob("k*.json"):
        for i, name in json.loads(f.read_text()).items():
            named += 1
            if G.SAME(str(name)).split()[-1:] == G.SAME(refs[L[int(i)]["key"]]["name"]).split()[-1:]:
                right.add(int(i))
    got = [i for i, r in enumerate(L) if "type" in r]
    worth = [i for i in got if L[i]["worth"]]
    print(f"{y}: {len(got)} of {len(L)} lines labelled, {bad} bad; {len(worth)} worth reading; player named for {named}, rightly for {len(right)} "
          f"({len(right) / max(1, len(got)):.0%} of all, {sum(i in right for i in worth) / max(1, len(worth)):.0%} of those worth reading)")
    by = {}
    for i in got:
        if not (clean and i in right):
            by.setdefault(L[i]["key"], []).append(L[i])
    o = [r for r in G.OUT.filter(pl.col("year") == y).iter_rows(named=True)]
    first = {p: min(r["rank"] for r in o if r["pos"] == p) for p in SO.SKILL}
    return [dict(year=y, key=r["key"], name=r["name"], pos=r["pos"], rank=r["rank"], z=r["z_p"], use=r["z_o4"], miss=r["miss4"], lines=by.get(r["key"], []))
            for r in o if r["rank"] > first[r["pos"]]]


def lean(f):
    return lambda q: float(np.sign(sum(i["dir"] for i in q["lines"] if i["type"] != "NONE" and f(i))))


ground = lambda i: i["how"] in ("COUNT", "TASK")  # noqa: E731
KINDS = {"everything": lambda i: True, "worth reading": lambda i: i["worth"], "not worth reading": lambda i: not i["worth"],
         "H1 counted or named task": ground, "seen, argued or bare": lambda i: i["how"] in ("SEEN", "ARGUED", "BARE"),
         **{f"how {h}": (lambda i, h=h: i["how"] == h) for h in HOW}, **{f"who {h}": (lambda i, h=h: i["who"] == h) for h in WHO},
         **{f"type {t}": (lambda i, t=t: i["type"] == t) for t in TYPES if t != "NONE"},
         "job, share or plan, counted or task": lambda i: i["type"] in ("JOB", "SHARE", "PLAN") and ground(i),
         "job, share or plan, any other ground": lambda i: i["type"] in ("JOB", "SHARE", "PLAN") and not ground(i),
         "comments": lambda i: i["kind"] == "COMMENT", "titles": lambda i: i["kind"] == "POST", "post bodies": lambda i: i["kind"] == "BODY",
         "comments worth reading": lambda i: i["kind"] == "COMMENT" and i["worth"], "titles worth reading": lambda i: i["kind"] == "POST" and i["worth"],
         "comments, over 10 votes": lambda i: i["kind"] == "COMMENT" and i["up"] > 10, "comments, 3 votes or fewer": lambda i: i["kind"] == "COMMENT" and i["up"] <= 3,
         "team subreddit": lambda i: i["place"] == "team", "fantasy subreddit": lambda i: i["place"] == "fantasy", "r/nfl": lambda i: i["place"] == "nfl",
         "team subreddit comments": lambda i: i["place"] == "team" and i["kind"] == "COMMENT",
         "Aug 15 or later": lambda i: i["day"][5:] >= "08-15", "June and July": lambda i: i["day"][5:] < "08-01"}


def bh(ps, q=.10):
    s = sorted(ps)
    return max((p for i, p in enumerate(s, 1) if p <= q * i / len(s)), default=0)


def table(rows, show=True):
    res = {k: (G.slope(rows, lean(f)), G.slope(rows, lean(f), "use") if show else None) for k, f in KINDS.items()}
    cut = bh([e["p"] for e, _ in res.values() if e])
    if show:
        for k, (e, u) in res.items():
            G.line(k, e, ("* " if e and e["p"] <= cut else "  ") + (f"| weeks 1-4 use {u['b']:+.2f} p={u['p']:.3f}" if u else ""))
    return res, cut


def main():
    years, clean = [int(a) for a in sys.argv[1:] if a.isdigit()], "--clean" in sys.argv
    rows = [r for y in years for r in load(y, clean, "eyes" if "--eyes" in sys.argv and "--both" not in sys.argv else "lines")]
    if "--both" in sys.argv:
        more = {(r["year"], r["key"]): r["lines"] for y in years for r in load(y, clean, "eyes")}
        rows = [dict(r, lines=r["lines"] + more[(r["year"], r["key"])]) for r in rows]
    if "--placebo" in sys.argv:
        rng, hit, n = np.random.default_rng(1), 0, 0
        for _ in range(60):
            for y in years:
                for p in SO.SKILL:
                    g = [r for r in rows if r["year"] == y and r["pos"] == p]
                    for r, i in zip(g, rng.permutation(len(g))):
                        r["fake"] = g[i]["z"]
            fake = [dict(r, z=r["fake"]) for r in rows]
            e = [x for x, _ in table(fake, False)[0].values() if x]
            hit, n = hit + sum(x["p"] < .05 for x in e), n + len(e)
        print(f"results dealt at random: {hit / n:.1%} of cells below p=.05 (should be 5%)")
        return
    table(rows)


if __name__ == "__main__":
    main()
