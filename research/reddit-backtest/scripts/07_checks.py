"""Post-registration checks: name joins, draft-week price, availability flag detail, reader agreement."""
import collections, json, sys
import numpy as np, polars as pl
from common import *
import importlib; F = importlib.import_module("04_forward"); from outcomes import table
f = pl.col
D = pl.read_parquet(LOCAL / "joined.parquet"); O = pl.read_parquet(LOCAL / "outcomes.parquet")
print("priced players with no game wk1-12:", [(r["year"], r["name"], int(r["rank"]), r["g12"]) for r in O.filter(f("g12") == 0).sort("year", "rank").to_dicts()])
def ffc(y):
    if y < 2026:
        a = json.load(open(REPO / f"engine/league-sim/data/adp_standard_{y}.json")); return {key(x["name"]): (x["name"], x["pos"], x["team"], x["adp"]) for x in a if x["pos"] in POS}
    b = {}
    for r in csv.DictReader(open(REPO / "research/season-review-2026/board_draftday_2026-09-06.csv", encoding="utf-8-sig")):
        if r["pos"] in POS and r["adp_ffc"]: b[key(r["name"])] = (r["name"], r["pos"], r["team"], float(r["adp_ffc"]))
    return b
A = table(ffc); N = D.select("year", "key", "stance", "role", "specific", "avail", "source", "against", "rule_z")
E = A.join(N, on=["year", "key"]); T = []
print("FFC-price sample", E.height, dict(E.group_by("year").len().sort("year").rows()))
F.run("FFC price: stance pooled", E, "stance", rows=T)
for y in SRC: F.run(f"FFC price: stance {y}", E.filter(f("year") == y), "stance", rows=T)
F.run("FFC price: role", E, "role", rows=T); F.run("FFC price: role -> usage wk1-4", E.filter(f("pos") != "QB"), "role", "z_o4", rows=T)
F.run("FFC price: availability", E, "avail", rows=T); F.run("FFC price: availability -> missed wk1-4", E, "avail", "r_miss4", rows=T)
# availability effect once he is on the field: points per game played vs matched
W = D.with_columns((f("p12") * 11 / f("g12").clip(1, 99)).alias("ppgp")).filter(f("g12") >= 4)
F.run("availability -> wk1-12 points, players with 4+ games", W, "avail", rows=T)
F.run("availability -> raw pts/g", D, "avail", "r_p12", rows=T)
F.run("stance, no availability doubt", D.filter(f("avail") == 0), "stance", rows=T)
F.run("role -> usage, no availability doubt", D.filter((f("avail") == 0) & (f("pos") != "QB")), "role", "z_o4", rows=T)
F.run("role -> raw opportunities/g wk1-4", D.filter(f("pos") != "QB"), "role", "r_o4", rows=T)
F.run("negative stance vs rest", D.with_columns((f("stance") == -1).cast(pl.Int8).alias("neg")), "neg", rows=T)
F.run("positive stance vs rest", D.with_columns((f("stance") == 1).cast(pl.Int8).alias("p")), "p", rows=T)
for r in T: print(f"{r['test'][:52]:52} {r['outcome']:7} n={r['n']:4} +{r['up']}/0:{r['zero']}/-{r['down']}  b={r['b']:+.3f} [{r['lo']:+.3f},{r['hi']:+.3f}] p={r['p']:.4f} mde={r['mde']:.2f}")
pl.DataFrame(T).with_columns(pl.col(pl.Float64).round(3)).write_csv(RESULTS / "checks.csv")
q = D.filter(f("avail") == 1); print("availability flag: missed 2+ of first 4:", q.group_by("year").agg(pl.len(), (f("miss4") >= 2).mean().round(2).alias("flagged")).sort("year").rows(),
  "unflagged:", D.filter(f("avail") == 0).group_by("year").agg(pl.len(), (f("miss4") >= 2).mean().round(2)).sort("year").rows())
print("flag source:", q["source"].value_counts().rows())
C = json.load(open(LOCAL / "claims_scored.json")); fl = set(q.filter(f("year") == 2026)["key"])
print("2026 injury claims on flagged players by basis", collections.Counter(c["basis"] for c in C if c["type"] == "injury" and c["key"] in fl))
long = set(D.filter((f("year") == 2026) & (f("avail") == 1) & (f("miss4") >= 2))["key"]); print("2026 flagged and missed 2+:", len(long), "with a beat/official/analyst injury claim:", len({c["key"] for c in C if c["type"] == "injury" and c["key"] in long and c["basis"] in ("beat_report", "team_official", "analyst")}))
def kap(a, b):
    a, b = list(a), list(b); po = np.mean([x == y for x, y in zip(a, b)]); pe = sum(a.count(c) * b.count(c) for c in set(a)) / len(a) ** 2; return round(po, 2), round((po - pe) / (1 - pe), 2)
def rd(d, name): return {l.split("\t")[0]: l.rstrip("\n").split("\t")[1:] for l in open(LOCAL / d / name) if "\t" in l}
for n in ("notes01.txt", "notes06.txt", "claims05.txt"):
    if (LOCAL / "labels2" / n).exists():
        a, b = rd("labels", n), rd("labels2", n); ks = [k for k in a if k in b]
        for j, c in enumerate(["stance", "role", "specific", "avail"] if n[0] == "n" else ["dir", "specific"]): print("agreement", n, c, kap([a[k][j] for k in ks], [b[k][j] for k in ks]))
if (LOCAL / "labels2/gems04.txt").exists():
    a, b = rd("labels", "gems04.txt"), rd("labels2", "gems04.txt"); print("gems04 logged", len(a), len(b), "both", len(set(a) & set(b)), "same direction", sum(a[k][2] == b[k][2] for k in set(a) & set(b)))
