"""Grade every blind-logged gem and the same check on 10 price-matched players."""
import collections, json, os, re, sys
import numpy as np
from common import *
sys.path.insert(0, str(LOCAL / "engine_snapshot"))
import csv, gems as G, grade_gems as GG
import common; common.MAX_RANK = 10_000
B = common.board(2026); price = {k: v for k, v in B.items()}
U = GG.Usage.load(2026, weekly=REPO / "data/weekly"); keys = GG.pool_keys(LOCAL / "engine_snapshot/combined_with_depth.csv")
Xs = {x["id"]: x for x in json.load(open(LOCAL / "gem_sample.json"))}
known = {json.loads(l)["comment_id"] for l in open(REPO / "data/gems/gems_2026.jsonl")}
rows, bad = [], collections.Counter()
for f in sorted((LOCAL / "labels").glob("gems[0-9][0-9].txt")):
    for l in open(f):
        w = [x.strip() for x in l.rstrip("\n").split("\t")]
        if len(w) < 7: bad["short line"] += bool(l.strip()); continue
        i, pl_, chk, d, ag, src = w[:6]
        if i not in Xs: bad["unknown id"] += 1; continue
        try: c = G.parse_check(chk)
        except Exception: c = None
        if not c or G.check_problems(c): bad["bad check"] += 1; continue
        k = key(pl_); pos = price[k][1] if k in price else None
        if not pos:
            r = U.rows.get(GG.name_key(pl_)); pos = next(iter(r.values()))["position"] if r else None
        if pos not in POS: bad["no position"] += 1; continue
        rows.append(dict(id=i, player=pl_, key=k, pos=pos, rank=price[k][3] if k in price else 400.0, check=c, dir=d, against=ag, source=src, t=Xs[i]["t"], known=i in known))
def g1(name, pos, c):
    r = GG.grade_one(dict(player=name, position=pos, check=c), U, keys, final=False); return r[0] if r else "open"
for r in rows:
    r["status"] = g1(r["player"], r["pos"], r["check"])
    near = sorted((abs(np.log(v[3]) - np.log(r["rank"])), k) for k, v in price.items() if v[1] == r["pos"] and k != r["key"])[:10]
    st = [g1(price[k][0], r["pos"], r["check"]) for _, k in near]; q = [s for s in st if s in ("right", "wrong")]
    r["base"] = q.count("right") / len(q) if q else None
    r["base_strict"] = st.count("right") / len(st)
json.dump(rows, open(LOCAL / "gems_graded.json", "w"), default=str)
print("read", len(Xs), "logged", len(rows), "dropped", dict(bad), "known hindsight gems in log", sum(r["known"] for r in rows))
print("status", collections.Counter(r["status"] for r in rows))
import polars as pl
Z = {r["key"]: r for r in pl.read_parquet(LOCAL / "outcomes.parquet").filter(pl.col("year") == 2026).to_dicts()}
rng = np.random.default_rng(7); out = []
def rep(name, sel):
    q = [r for r in rows if sel(r) and r["status"] in ("right", "wrong") and r["base"] is not None]
    if len(q) < 5: print(name, "n", len(q)); return
    ks = sorted({r["key"] for r in q}); by = collections.defaultdict(list)
    for r in q: by[r["key"]].append((r["status"] == "right", r["base"]))
    f = lambda smp: np.mean([[a, b] for k in smp for a, b in by[k]], axis=0)
    a, b = f(ks); bs = np.array([f(rng.choice(ks, len(ks))) for _ in range(3000)]); L = bs[:, 0] - bs[:, 1]
    zz = [int(r["dir"]) * Z[r["key"]]["z_p12"] for r in {(r["key"], r["dir"]): r for r in q}.values() if r["key"] in Z and r["dir"] in ("1", "-1")]
    zb = [np.mean(rng.choice(zz, len(zz))) for _ in range(3000)] if len(zz) > 4 else [np.nan]
    o = dict(group=name, gems=len(q), players=len(ks), hit=a, hit_lo=np.percentile(bs[:, 0], 2.5), hit_hi=np.percentile(bs[:, 0], 97.5), baseline=b, lift=a - b, lift_lo=np.percentile(L, 2.5), lift_hi=np.percentile(L, 97.5),
             mde=2.8 * L.std(), z_dir=np.mean(zz) if zz else np.nan, z_lo=np.percentile(zb, 2.5), z_hi=np.percentile(zb, 97.5), n_z=len(zz), small=len(ks) < 20)
    out.append({k: round(v, 3) if isinstance(v, float) else v for k, v in o.items()}); print(out[-1])
S = lambda r: True
rep("all logged", S); rep("against the market", lambda r: r["against"] in ("market", "both")); rep("against the room only", lambda r: r["against"] == "room")
rep("positive claim", lambda r: r["dir"] == "1"); rep("negative claim", lambda r: r["dir"] == "-1")
rep("rank > 100", lambda r: r["rank"] > 100); rep("rank <= 100", lambda r: r["rank"] <= 100)
for s in ("beat", "coach", "analyst", "team_sub_fan", "commenter"): rep("source " + s, lambda r: r["source"] == s)
rep("availability check", lambda r: r["check"]["metric"] in ("missed_games", "games")); rep("share/snap/touch check", lambda r: r["check"]["metric"] not in ("missed_games", "games") and "rank" not in r["check"]["metric"])
rep("rank-in-room check", lambda r: "rank" in r["check"]["metric"])
rep("last 7 days", lambda r: r["t"] >= DRAFT_UTC - 7 * 86400); rep("older", lambda r: r["t"] < DRAFT_UTC - 7 * 86400)
pl.DataFrame(out).write_csv(RESULTS / "gem_forward.csv")
json.dump(dict(read=len(Xs), logged=len(rows), dropped=dict(bad), status=dict(collections.Counter(r["status"] for r in rows))), open(RESULTS / "gem_counts.json", "w"), indent=1)
