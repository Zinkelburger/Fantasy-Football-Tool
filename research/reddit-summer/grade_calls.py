"""Test 2: the blind reader's calls on 2026 against points and price. `python grade_calls.py`"""
import json
import pathlib
from collections import Counter

import numpy as np
import polars as pl
from summer_outcomes import key

HERE = pathlib.Path(__file__).resolve().parent
RNG = np.random.default_rng(20261222)


def slope(c, z):
    c, z = np.asarray(c, float), np.asarray(z, float)
    if len(c) < 8 or c.std() == 0:
        return None
    b = np.polyfit(c, z, 1)[0]
    i = RNG.integers(0, len(c), (4000, len(c)))
    x, y = c[i], z[i]
    xm, ym = x.mean(1, keepdims=True), y.mean(1, keepdims=True)
    with np.errstate(divide="ignore", invalid="ignore"):
        bs = ((x - xm) * (y - ym)).sum(1) / ((x - xm) ** 2).sum(1)
    return b, *np.nanpercentile(bs, [2.5, 97.5])


def main():
    o = {r["key"]: r for r in pl.read_parquet(HERE / "local/outcomes.parquet").filter(pl.col("year") == 2026).iter_rows(named=True)}
    ref = json.loads((HERE / "local/dossier_refs.json").read_text())
    had = {json.loads(x)["id"] for x in open(HERE.parents[1] / "engine/reddit-scraper/corpus/posts.jsonl", encoding="utf-8")}
    R, bad = [], []
    for f in sorted((HERE / "local/calls").glob("d*.tsv")):
        for x in f.read_text().splitlines():
            p = x.split("\t")
            k = key(p[0])
            if len(p) < 6 or k not in o or p[1] not in ("1", "0", "-1"):
                bad.append(x[:80])
                continue
            t = ref.get(f"{k}|{p[3].strip()}") if p[3].strip() != "0" else None
            R.append(dict(o[k], call=int(p[1]), sure=int(p[2]), type=p[4], reason=p[5], item=t, had=bool(t) and t["id"] in had))
    print(len(R), "players,", len(bad), "bad lines", bad[:3], "calls", dict(Counter(r["call"] for r in R)))
    out = []

    def show(name, S, m="z_p"):
        S = [r for r in S if np.isfinite(r[m])]
        s = slope([r["call"] for r in S], [r[m] for r in S])
        c = [r for r in S if r["call"]]
        if s and c:
            right = np.mean([(r[m] > 0) == (r["call"] > 0) for r in c])
            print(f"  {name:40} n={len(S):3} calls={len(c):3} slope {s[0]:+.2f} ({s[1]:+.2f}, {s[2]:+.2f})  calls right {right:.0%}")
            out.append(dict(cut=name, n=len(S), calls=len(c), slope=round(s[0], 3), lo=round(s[1], 3), hi=round(s[2], 3), right=round(float(right), 3)))
    print("PRIMARY")
    show("all", R)
    print("SECONDARY")
    show("sureness 3 against no call", [r for r in R if r["sure"] == 3 or not r["call"]])
    show("opportunity, weeks 1-4", R, "z_o4")
    show("points per game played", R, "z_ppg")
    show("up calls against none", [r for r in R if r["call"] >= 0])
    show("down calls against none", [r for r in R if r["call"] <= 0])
    show("rests on something we had", [r for r in R if r["had"] or not r["call"]])
    show("rests on something we did not have", [r for r in R if not r["had"] or not r["call"]])
    for t in sorted({r["type"] for r in R if r["call"]}):
        show("type " + t, [r for r in R if r["type"] == t or not r["call"]])
    for p in ("QB", "RB", "WR", "TE"):
        show(p, [r for r in R if r["pos"] == p])
    pl.DataFrame(out).write_csv(HERE / "results/blind_calls.csv")
    json.dump([{k: r[k] for k in ("name", "pos", "rank", "call", "sure", "type", "reason", "item", "had", "z_p", "z_o4", "games")} for r in R], open(HERE / "local/calls_graded.json", "w"), indent=0)


if __name__ == "__main__":
    main()
