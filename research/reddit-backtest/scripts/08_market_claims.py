"""Post-registration: does the one surviving 2026 claim type (market) hold on other prices and without availability doubts?"""
import collections, importlib, json, numpy as np, polars as pl
from common import *
F = importlib.import_module("04_forward"); from outcomes import table
CL = F.labels("claims", ["dir", "specific"]); s = collections.defaultdict(lambda: collections.defaultdict(int))
for c in json.load(open(LOCAL / "claims_scored.json")): s[c["type"]][c["key"]] += F.I(CL[c["id"]]["dir"])
rows = list(csv.DictReader(open(REPO / "research/season-review-2026/board_draftday_2026-09-06.csv", encoding="utf-8-sig")))
def pr(col):
    b = {key(r["name"]): (r["name"], r["pos"], r["team"], float(r[col])) for r in rows if r["pos"] in POS and re.fullmatch(r"[0-9.]+", r[col] or "") and float(r[col]) <= MAX_RANK}
    return lambda y: b if y == 2026 else board(y)
J = pl.read_parquet(LOCAL / "joined.parquet").filter(pl.col("year") == 2026).select("key", "avail"); T = []
for col in ("rank", "adp_ffc", "adp_espn", "adp_sleeper"):
    O = table(pr(col)).filter(pl.col("year") == 2026)
    for t in ("market", "role", "sentiment"):
        n = O.join(pl.DataFrame(dict(key=list(s[t]), net=[int(np.sign(v)) for v in s[t].values()])), on="key")
        F.run(f"{t} claims, price={col}", n, "net", rows=T)
        if col == "rank": F.run(f"{t} claims, no availability doubt", n.join(J.filter(pl.col("avail") == 0), on="key"), "net", rows=T)
for r in T: print(f"{r['test']:44} n={r['n']} +{r['up']}/0:{r['zero']}/-{r['down']} b={r['b']:+.3f} [{r['lo']:+.3f},{r['hi']:+.3f}] p={r['p']:.3f}")
pl.DataFrame(T).with_columns(pl.col(pl.Float64).round(3)).write_csv(RESULTS / "market_claims_check.csv")
