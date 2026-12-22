"""EXPLORATORY, written after the primary results: do the surviving kinds say one thing or several,
and does a simple rule hold in a year it was not fitted on? `python combine.py`"""
import numpy as np
import polars as pl
from analyse import HERE, load, outcomes
from collections import defaultdict


def flags(R):
    f = defaultdict(set)
    for r in R:
        k = (r["year"], r["key"])
        if r["type"] == "OUT":
            f[k].add("out")
        if r["type"] in ("HURT", "BACK"):
            f[k].add("hurt")
        if r["type"] == "CAMPPLAY" and r["source"] == "reporter":
            f[k].add("camp")
        if r["type"] == "JOB" and r["dir"] == 1:
            f[k].add("job")
        if r["type"] in ("PRAISE", "PLAN") and r["dir"] == 1:
            f[k].add("talk")
    return f


def ols(X, y, k):
    inv = np.linalg.pinv(X.T @ X)
    b = inv @ X.T @ y
    names, i = np.unique(k, return_inverse=True)
    S = np.zeros((len(names), X.shape[1]))
    np.add.at(S, i, (y - X @ b)[:, None] * X)
    return b, np.sqrt(np.diag(inv @ (S.T @ S) @ inv) * len(names) / (len(names) - 1))


def main():
    R = load()
    o, f = outcomes(R), flags(R)
    cols = ["out", "hurt", "camp", "job", "talk"]
    F = np.array([[c in f[(y, k)] for c in cols] for y, k in o.select("year", "key").iter_rows()], float)
    g = (o["year"].cast(pl.Utf8) + o["pos"]).to_numpy()
    D = (g[:, None] == np.unique(g)[None, :]).astype(float)
    n, key, yr = np.log1p(o["titles"].to_numpy())[:, None], o["key"].to_numpy(), o["year"].to_numpy()
    for m in ("p", "o4", "miss4", "ppg"):
        z = o[f"z_{m}"].to_numpy()
        ok = np.isfinite(z)
        b, se = ols(np.c_[F, n, D][ok], z[ok], key[ok])
        print(f"together, {m:6}", "  ".join(f"{c} {b[i]:+.2f} ({b[i] - 1.96 * se[i]:+.2f}, {b[i] + 1.96 * se[i]:+.2f})" for i, c in enumerate(cols)))
    # Four groups anybody can read off the reports.
    group = np.where(F[:, 0] > 0, "said to miss games", np.where(F[:, 1] > 0, "hurt or 'back'", np.where(F[:, 2] > 0, "healthy, camp plays", "healthy, no camp plays")))
    z, rp, miss = o["z_p"].to_numpy(), o["r_p"].to_numpy(), o["miss4"].to_numpy()
    top = o["rank"].to_numpy() <= 100
    out = []
    print("\ngroup: players, SD against price, points a team game against price, games missed wk 1-4, beat price; then rank 1-100 only, then SD by year")
    for q in ("healthy, camp plays", "healthy, no camp plays", "hurt or 'back'", "said to miss games"):
        w = group == q
        by = [round(float(z[w & (yr == y)].mean()), 2) for y in range(2021, 2027)]
        out.append(dict(group=q, n=int(w.sum()), sd=round(float(z[w].mean()), 3), points=round(float(rp[w].mean()), 2), missed=round(float(miss[w].mean()), 2), beat=round(float((z[w] > 0).mean()), 3),
                        n100=int((w & top).sum()), points100=round(float(rp[w & top].mean()), 2), **{str(y): v for y, v in zip(range(2021, 2027), by)}))
        print("  ", out[-1])
    pl.DataFrame(out).write_csv(HERE / "results/groups.csv")
    # Fit on five years, predict the sixth.
    pr = np.zeros(len(z))
    for y in range(2021, 2027):
        tr = yr != y
        b, _ = ols(np.c_[F[:, :4], n, np.ones(len(z))][tr], z[tr], key[tr])
        pr[~tr] = F[~tr, :4] @ b[:4]
        print(f"left-out {y}: correlation {np.corrcoef(pr[~tr], z[~tr])[0, 1]:+.2f}")
    rng = np.random.default_rng(1)
    i = rng.integers(0, len(z), (4000, len(z)))
    c = [np.corrcoef(pr[j], z[j])[0, 1] for j in i]
    print(f"all left-out years {np.corrcoef(pr, z)[0, 1]:+.3f} ({np.percentile(c, 2.5):+.3f}, {np.percentile(c, 97.5):+.3f})")
    # Same thing among players who did play at least four games: more than availability?
    ok = o["games"].to_numpy() >= 4
    print(f"players with 4+ games only: {np.corrcoef(pr[ok], z[ok])[0, 1]:+.3f}")


if __name__ == "__main__":
    main()
