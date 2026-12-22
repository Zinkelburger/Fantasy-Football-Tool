"""The preregistered test: outcome of players with a kind of report against players without.

    python analyse.py            # reads local/labels/*.tsv, writes results/*.csv
"""
import json
import math
import pathlib
from collections import Counter, defaultdict

import numpy as np
import polars as pl

HERE = pathlib.Path(__file__).resolve().parent
TYPES = "OUT HURT BACK HOLDOUT PAID MOVED JOB SHARE PLAN PRAISE CAMPPLAY RIVAL QBTEAM OPINION".split()
MIN = 25


def load():
    rows = {}
    for x in open(HERE / "local/rows.jsonl", encoding="utf-8"):
        r = json.loads(x)
        rows[r["n"]] = r
    bad = 0
    for f in sorted((HERE / "local/labels").glob("*.tsv")):
        for x in f.read_text().splitlines():
            p = x.strip().split("\t")
            if len(p) != 4 or not p[0].isdigit() or p[1] not in [*TYPES, "NONE"] or p[2] not in ("1", "0", "-1", "+1"):
                bad += bool(x.strip())
                continue
            rows[int(p[0])].update(type=p[1], dir=int(p[2]), source=p[3])
    got = [r for r in rows.values() if "type" in r]
    print(f"{len(got)} of {len(rows)} titles labelled, {bad} bad lines")
    return got


def effect(o, has, m):
    """Difference in z_<m> between player-seasons with the report and those without:
    least squares with a term for each year-position and one for how many titles name
    him, standard error clustered by player."""
    d = o.filter(pl.col(f"z_{m}").is_finite())
    h = np.array([(y, k) in has for y, k in d.select("year", "key").iter_rows()], float)
    if h.sum() < 5 or h.sum() > len(h) - 5:
        return None
    g = (d["year"].cast(pl.Utf8) + d["pos"]).to_numpy()
    X = np.c_[h, np.log1p(d["titles"].to_numpy()), (g[:, None] == np.unique(g)[None, :]).astype(float)]
    y, k = d[f"z_{m}"].to_numpy(), d["key"].to_numpy()
    inv = np.linalg.pinv(X.T @ X)
    beta = inv @ X.T @ y
    u = (y - X @ beta)[:, None] * X
    names, i = np.unique(k, return_inverse=True)
    S = np.zeros((len(names), X.shape[1]))
    np.add.at(S, i, u)
    c = len(names) / (len(names) - 1) * (len(y) - 1) / (len(y) - X.shape[1])
    se = float(np.sqrt((inv @ (S.T @ S) @ inv)[0, 0] * c))
    e = float(beta[0])
    return dict(n=int(h.sum()), players=len(set(k[h > 0])), effect=e, lo=e - 1.96 * se, hi=e + 1.96 * se, p=math.erfc(abs(e / se) / math.sqrt(2)),
                right=float((y[h > 0] > 0).mean()))


def outcomes(rows):
    n = Counter((r["year"], r["key"]) for r in rows)
    o = pl.read_parquet(HERE / "local/outcomes.parquet")
    return o.with_columns(titles=pl.Series([n[(y, k)] for y, k in o.select("year", "key").iter_rows()]))


def cells(rows):
    out = defaultdict(set)
    for r in rows:
        out[(r["type"], r["dir"])].add((r["year"], r["key"]))
    return out


def bh(rows, q=.10):
    r = sorted(rows, key=lambda x: x["p"])
    last = max((i for i, x in enumerate(r, 1) if x["p"] <= q * i / len(r)), default=0)
    for i, x in enumerate(r, 1):
        x["survives"] = i <= last
    return r


def show(title, rows, path=None):
    print("\n" + title)
    for r in rows:
        head = " ".join(str(r[k]) for k in r if k not in ("n", "players", "effect", "lo", "hi", "p", "right", "survives"))
        print(f"  {head:44} n={r['n']:4} {r['effect']:+.2f} ({r['lo']:+.2f}, {r['hi']:+.2f}) p={r['p']:.3f} beat price {r['right']:.0%}{' *' if r.get('survives') else ''}")
    if path and rows:
        pl.DataFrame(rows).with_columns(pl.col(pl.Float64).round(4)).write_csv(HERE / "results" / path)


def main():
    R = load()
    o = outcomes(R)
    print("types:", dict(sorted(((t, sum(r["type"] == t for r in R)) for t in [*TYPES, "NONE"]), key=lambda x: -x[1])))
    prim = [dict(type=t, dir=d, **e) for (t, d), h in sorted(cells(R).items()) if t != "NONE" and len(h) >= MIN for e in [effect(o, h, "p")] if e]
    show("PRIMARY: points against price (SD)", bh(prim), "primary.csv")
    keep = [(r["type"], r["dir"]) for r in prim]
    for m, what in (("o4", "touches + targets, weeks 1-4"), ("ppg", "points per game played"), ("miss4", "games missed, weeks 1-4")):
        show(f"SECONDARY {what}", bh([dict(type=t, dir=d, **e) for t, d in keep for e in [effect(o, cells(R)[(t, d)], m)] if e]), f"secondary_{m}.csv")
    rank = {(r["year"], r["key"]): r["rank"] for r in o.iter_rows(named=True)}
    late = lambda r: (r["date"][5:] >= "08-15")  # noqa: E731
    cuts = {"source: coach": lambda r: r["source"] == "coach", "source: reporter": lambda r: r["source"] == "reporter", "source: player": lambda r: r["source"] == "player",
            "source: analyst or fan": lambda r: r["source"] in ("analyst", "fan"), "last 21 days": late, "before that": lambda r: not late(r),
            "rank over 100": lambda r: rank.get((r["year"], r["key"]), 0) > 100, "rank 1-100": lambda r: rank.get((r["year"], r["key"]), 999) <= 100}
    sub = []
    for name, f in cuts.items():
        c = cells([r for r in R if f(r)])
        sub += [dict(type=t, dir=d, cut=name, **e) for t, d in keep if len(c[(t, d)]) >= 15 for e in [effect(o, c[(t, d)], "p")] if e]
    show("SECONDARY cuts", sub, "cuts.csv")
    n = defaultdict(int)
    for r in R:
        n[(r["type"], r["dir"], r["year"], r["key"])] += 1
    rep = []
    for t, d in keep:
        for lab, ok in (("one report", lambda v: v == 1), ("two or more", lambda v: v >= 2)):
            h = {(y, k) for (a, b, y, k), v in n.items() if (a, b) == (t, d) and ok(v)}
            e = effect(o, h, "p") if len(h) >= 15 else None
            if e:
                rep.append(dict(type=t, dir=d, cut=lab, **e))
    show("SECONDARY one against several", rep, "repeats.csv")
    yr = [dict(type=t, dir=d, year=y, **e) for t, d in keep for y in range(2021, 2027) for h in [{x for x in cells(R)[(t, d)] if x[0] == y}] if len(h) >= 8 for e in [effect(o, h, "p")] if e]
    show("BY YEAR", yr, "by_year.csv")


if __name__ == "__main__":
    main()
