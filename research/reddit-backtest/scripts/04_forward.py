"""Join blind labels to outcomes; every preregistered slope with interval and detectable effect."""
import collections, json, sys
import numpy as np, polars as pl
from common import *
from rule_stance import score
from outcomes import table, TEAM
rng = np.random.default_rng(2026); BOOT = 4000
def labels(prefix, cols):
    out = {}
    for f in sorted((LOCAL / "labels").glob(f"{prefix}[0-9][0-9].txt")):
        for l in open(f):
            w = l.rstrip("\n").split("\t")
            if len(w) >= len(cols) + 1: out[w[0].strip()] = dict(zip(cols, [x.strip() for x in w[1:]]))
    return out
I = lambda s: int(float(s))
def slope(x, z, g, cl, w=None):
    """OLS slope of z on x within groups g, bootstrap clustered on cl."""
    x, z = np.asarray(x, float), np.asarray(z, float); g = np.unique(g, return_inverse=True)[1]; cl = np.unique(cl, return_inverse=True)[1]
    G = g.max() + 1; nc = cl.max() + 1
    def fit(w):
        s = np.bincount(g, w, G); s[s == 0] = 1
        xd = x - (np.bincount(g, w * x, G) / s)[g]; zd = z - (np.bincount(g, w * z, G) / s)[g]
        d = (w * xd * xd).sum(); return (w * xd * zd).sum() / d if d > 1e-9 else np.nan
    b = fit(np.ones(len(x)))
    B = np.array([fit(np.bincount(rng.integers(0, nc, nc), minlength=nc)[cl].astype(float)) for _ in range(BOOT)])
    B = B[np.isfinite(B)]; se = B.std(); lo, hi = np.percentile(B, [2.5, 97.5])
    p = 2 * min((B <= 0).mean(), (B >= 0).mean()); p = max(p, 1 / BOOT)
    return dict(n=len(x), b=b, lo=lo, hi=hi, p=p, mde=2.8 * se)
def run(name, d, x, out="z_p12", rows=None, by=("year", "pos")):
    if d.height < 10 or d[x].n_unique() < 2: print(name, "too small", d.height); return
    v = d[x].to_numpy(); up, dn = int((v > 0).sum()), int((v < 0).sum()); zero = int((v == 0).sum())
    small = min(sorted([c for c in (up, dn, zero)])[1:]) < 20
    g = (d["year"].cast(pl.String) + d["pos"]).to_numpy() if "year" in by else d["pos"].to_numpy()
    r = dict(test=name, outcome=out, up=up, zero=zero, down=dn, **slope(v, d[out].to_numpy(), g, d["key"].to_numpy()), small=small)
    (rows if rows is not None else R).append(r); return r
if __name__ == "__main__":
    R, Y, X = [], [], []
    O = table(); O.write_parquet(LOCAL / "outcomes.parquet")
    S = json.load(open(LOCAL / "notes_scored.json")); L = labels("notes", ["stance", "role", "specific", "avail", "source", "against"])
    miss = [s["id"] for s in S if s["id"] not in L]; print("notes", len(S), "unlabelled", len(miss))
    N = pl.DataFrame([dict(year=s["year"], key=s["key"], id=s["id"], rule=score(s["masked"]), **{k: I(L[s["id"]][k]) for k in ("stance", "role", "specific", "avail", "against")},
                           source=L[s["id"]]["source"].lower()) for s in S if s["id"] in L])
    N = N.with_columns(((pl.col("rule") - pl.col("rule").mean().over("year")) / pl.col("rule").std().over("year")).alias("rule_z"))
    D = O.join(N, on=["year", "key"]); print("joined", D.height)
    D.write_parquet(LOCAL / "joined.parquet")
    f = pl.col
    print(D.group_by("year").agg(pl.len(), f("stance").mean(), (f("stance") == 1).mean().alias("up"), (f("stance") == -1).mean().alias("down"), pl.corr("stance", "rule").alias("r rule"),
                                 pl.corr("stance", "rank", method="spearman").alias("rho rank")).sort("year"))
    run("PRIMARY stance pooled", D, "stance")
    for y in SRC: run(f"stance {y}", D.filter(f("year") == y), "stance", rows=Y); run(f"rule {y}", D.filter(f("year") == y), "rule_z", rows=Y)
    run("S1 rule score (per SD)", D, "rule_z"); run("S2 role direction", D, "role"); run("S3 role, specific", D.filter((f("specific") == 1)), "role")
    run("S4 availability doubt", D, "avail"); run("S5 availability -> games missed wk1-4", D, "avail", "miss4" if 0 else "r_miss4")
    ob = f("source").is_in(["official", "beat"])
    run("S6 stance, official/beat", D.filter(ob), "stance"); run("S7 stance, fan/none", D.filter(f("source").is_in(["fan", "none"])), "stance")
    run("S8 stance, rank > 100", D.filter(f("rank") > 100), "stance"); run("S9 stance, rank <= 100", D.filter(f("rank") <= 100), "stance")
    run("S10 stance, disagrees with cost", D.filter(f("against") == 1), "stance")
    sk = f("pos") != "QB"
    run("S11 role -> usage wk1-4", D.filter(sk), "role", "z_o4")
    # claims
    Q = json.load(open(LOCAL / "claims_scored.json")); CL = labels("claims", ["dir", "specific"]); print("claims", len(Q), "labelled", sum(c["id"] in CL for c in Q))
    Q = [dict(c, d=I(CL[c["id"]]["dir"]), sp=I(CL[c["id"]]["specific"])) for c in Q if c["id"] in CL]
    O26 = O.filter(f("year") == 2026)
    def net(sel):
        s = collections.defaultdict(int)
        for c in Q:
            if sel(c): s[c["key"]] += c["d"]
        return O26.join(pl.DataFrame(dict(key=list(s), net=[int(np.sign(v)) for v in s.values()])), on="key") if s else O26.head(0)
    role = net(lambda c: c["type"] == "role")
    run("S12 2026 role claims", role, "net"); run("S13 2026 injury claims", net(lambda c: c["type"] == "injury"), "net")
    run("S14 2026 sentiment claims", net(lambda c: c["type"] == "sentiment"), "net"); run("S15 2026 market claims", net(lambda c: c["type"] == "market"), "net")
    T = lambda *b: net(lambda c: c["type"] == "role" and c["basis"] in b)
    run("S16 role, beat/official", T("beat_report", "team_official"), "net"); run("S17 role, analyst", T("analyst"), "net"); run("S18 role, fans", T("single_commenter", "consensus"), "net")
    run("S19 role, last 7 days", net(lambda c: c["type"] == "role" and c["date"] >= "2026-08-29"), "net"); run("S20 role, older", net(lambda c: c["type"] == "role" and c["date"] < "2026-08-29"), "net")
    run("S21 role -> usage wk1-4", role.filter(sk), "net", "z_o4")
    # free depth chart of the same date
    dc = pl.read_parquet(REPO / "engine/weekly/cache/depth_2026.parquet").filter(f("pos_abb").is_in(list(POS)))
    ds = [x for x in dc["dt"].unique().sort().to_list() if x[:10] <= "2026-09-06"]; print("depth chart snapshot", ds[-1] if ds else None)
    if ds:
        dc = dc.filter(f("dt") == ds[-1]).with_columns(f("player_name").map_elements(key, return_dtype=pl.String).alias("key")).group_by("key").agg(f("pos_rank").min().alias("depth"))
        E = O26.join(dc, on="key", how="left").with_columns(f("rank").rank("ordinal").over(["team", "pos"]).alias("ord"))
        E = E.with_columns(pl.when(f("depth").is_null()).then(-1).otherwise((f("ord").cast(pl.Float64) - f("depth")).clip(-1, 1)).alias("dc"))
        run("X free depth chart vs price (all priced 2026)", E, "dc", rows=X); run("X free depth chart -> usage wk1-4", E.filter(sk), "dc", "z_o4", rows=X)
        J = role.select("key", "net").join(E, on="key")
        gd = J["pos"].to_numpy(); a = J["dc"].to_numpy().astype(float); z = J["z_p12"].to_numpy().copy(); n = J["net"].to_numpy().astype(float)
        dm = lambda v: v - np.array([v[gd == q].mean() for q in gd]); A = dm(a); Zr = dm(z); Nn = dm(n); k = (A * Nn).sum() / (A * A).sum(); k2 = (A * Zr).sum() / (A * A).sum()
        r = dict(test="S22 role net of depth chart", outcome="z_p12", up=int((n > 0).sum()), zero=int((n == 0).sum()), down=int((n < 0).sum()), **slope(Nn - k * A, Zr - k2 * A, gd, J["key"].to_numpy()), small=False); R.append(r)
        print("agreement of role direction with depth-vs-price sign:", J.group_by("net").agg(pl.len(), f("dc").mean()).sort("net").rows())
    # BH over S tests that are not too small
    s = sorted([r for r in R if r["test"].startswith("S") and not r["small"]], key=lambda r: r["p"]); kmax = 0
    for i, r in enumerate(s, 1):
        if r["p"] <= .10 * i / len(s): kmax = i
    for i, r in enumerate(s, 1): r["bh"] = i <= kmax
    # extras: identity-excluded, early/late windows, points
    G = {}
    raw = {x["id"]: x for x in S}
    hit = set(); IDL = labels("ident", ["guess", "conf"])
    c = collections.Counter(); h = collections.Counter()
    for i, v in IDL.items():
        y = raw[i]["year"]; c[y] += 1
        ok = key(v["guess"]) == raw[i]["key"]; h[y] += ok
        if ok: hit.add(i)
    print("identity guessed:", {y: f"{h[y]}/{c[y]}" for y in SRC})
    chk = D.filter(f("id").is_in(list(IDL)))
    run("X stance, identity-checked notes NOT named", chk.filter(~f("id").is_in(list(hit))), "stance", rows=X); run("X stance, identity-checked notes named", chk.filter(f("id").is_in(list(hit))), "stance", rows=X)
    for o in ("z_p4", "z_p17"): run(f"X stance {o}", D if o == "z_p4" else D.filter(f("year") < 2026), "stance", o, rows=X)
    run("X stance, raw points per game", D, "stance", "r_p12", rows=X)
    run("X stance 2024+2025", D.filter(f("year") < 2026), "stance", rows=X)
    for y in SRC:
        run(f"X role {y}", D.filter(f("year") == y), "role", rows=X); run(f"X avail {y}", D.filter(f("year") == y), "avail", rows=X)
        run(f"X avail->missed {y}", D.filter(f("year") == y), "avail", "r_miss4", rows=X)
    for nm, tab in (("primary_secondary", R), ("by_year", Y), ("extra", X)):
        t = pl.DataFrame(tab); t.with_columns(pl.col(pl.Float64).round(3)).write_csv(RESULTS / f"forward_{nm}.csv")
        print("\n" + nm)
        for r in tab: print(f"{r['test'][:46]:46} {r['outcome']:7} n={r['n']:4} +{r['up']}/0:{r['zero']}/-{r['down']}  b={r['b']:+.3f} [{r['lo']:+.3f},{r['hi']:+.3f}] p={r['p']:.4f} mde={r['mde']:.2f}{' SMALL' if r['small'] else ''}{' BH' if r.get('bh') else ''}")
    g = D.group_by(["year", "stance"]).agg(pl.len(), f("z_p12").mean().round(3), f("r_p12").mean().round(2).alias("pts/g vs matched"), (f("r_p12") > 0).mean().round(2).alias("beat")).sort(["year", "stance"])
    g.write_csv(RESULTS / "stance_groups.csv"); print(g)
