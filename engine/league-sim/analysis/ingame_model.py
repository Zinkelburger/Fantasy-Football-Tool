"""Fit the live win-probability model and export it for the browser.

For one player with s seconds left in his game:

  mean   = pregame mean x share of a game's points still to come at s, moved by
           the real game's score margin (a team that trails throws)
  draw   = the empirical spread of players whose expected points left were the
           same: zeros, skew and long tail included, not a bell curve
  D/ST   = change from the score shown now, looked up by clock and points
           allowed, because that score starts high and falls
  links  = measured correlation for every pair of positions, teammates and
           opponents, applied to the draws

Every number in data/market/ingame_params.json comes out of this script.
Finding 35 has the write-up; research/live-win-prob/ has the test.

    nice .venv-league-sim/bin/python engine/league-sim/analysis/ingame_model.py --fetch
    python3 site/build_site.py          # copies the parameters to site/data/ingame.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parents[3]
LWP = ROOT / "research" / "live-win-prob"
sys.path.insert(0, str(LWP))
import means                                                # noqa: E402

OUT = ROOT / "engine" / "league-sim" / "data" / "market" / "ingame_params.json"
FIT_YEARS = [2021, 2022, 2023, 2024]
POS = ["QB", "RB", "WR", "TE", "K", "DST"]
OFF = POS[:5]
FMTS = ["stdw", "std", "half", "ppr"]
SEC = np.arange(3600, -1, -300)              # checkpoint i has SEC[i] seconds left
Z = np.array([-2.5, -2, -1.5, -1.2, -.9, -.6, -.3, 0, .3, .6, .9, 1.2, 1.5, 1.8, 2.1, 2.5, 3.0])
MU = np.array([.15, .4, .8, 1.5, 2.5, 4, 6, 8.5, 12, 16.5])        # expected points left
BANDS = np.array([0, 6, 13, 17, 21, 27, 34])                      # opponent points now, upper edges
K_GRID = [.15, .25, .4, .6, .9, 1.4, 2, 3, 5, 8, 15, 40, 1e6]
ALL = dict(live=True, shape=True, corr=True, dst=True, margin=False, spread=1.0)


def phi(z):
    import math
    return np.array([0.5 * (1 + math.erf(v / math.sqrt(2))) for v in np.atleast_1d(z)])


PZ = phi(Z)
_g = np.linspace(-4, 4, 4001)
_w = np.exp(-_g ** 2 / 2)
_w /= _w.sum()
_nodes = np.array([np.interp(_g, Z, np.eye(len(Z))[j]) @ _w for j in range(len(Z))])   # mean of a node curve


def stack(p, col):
    return np.array(p[col].to_list(), dtype=float)


def arrays(p, fmt, m0):
    """Plain arrays for a slice of the panel."""
    s = stack(p, f"s_{fmt}")
    opp = np.array([o if o is not None else [0.0] * 14 for o in p["opp_sc"].to_list()], dtype=float)
    return dict(s=s, fin=s[:, 13], opp=opp, pos=p["pos"].to_numpy(), m0=m0,
                game=p["game_id"].to_numpy(), team=p["team"].to_numpy(),
                lead=stack(p, "lead") if "lead" in p.columns else np.zeros((len(p), 14)),
                rk=p["rk"].fill_null(999).to_numpy())


def usable(a):
    lim = np.array([means.MAXRK[x] for x in a["pos"]])
    return a["rk"] <= lim


# ----------------------------------------------------------------- fitting
def fit_format(a, flags):
    """a: arrays for the fitting seasons, already limited to ranked players."""
    out = dict(k={}, scale={}, mu={}, q={}, sd={}, margin={})
    # share of a game's points still to come, all offensive positions together
    off = np.isin(a["pos"], POS[:4])
    left = (a["fin"][off, None] - a["s"][off, :13]).sum(0) / a["fin"][off].sum()
    left[0] = 1.0
    out["left"] = left.tolist()
    for pos in OFF:
        i = a["pos"] == pos
        s, fin, m0 = a["s"][i, :12], a["fin"][i, None], a["m0"][i, None]
        s = np.where(np.arange(12) == 0, 0, s)
        y, G = fin - s, left[None, :12]
        best = None
        for k in (K_GRID if flags["live"] else [1e6]):
            x = G * (k * m0 + s) / (k + 1 - G)
            c = float((x * y).sum() / (x * x).sum())
            e = float(((y - c * x) ** 2).mean())
            if best is None or e < best[0] - 1e-9:
                best = (e, k, c)
        _, k, c = best
        out["k"][pos], out["scale"][pos] = k, c
        mu = np.maximum(c * G * (k * m0 + s) / (k + 1 - G), 0.02)
        if flags["margin"]:
            L = a["lead"][i, :12] * G / 10
            g = float((L * (y - mu)).sum() / (L * L).sum())
            out["margin"][pos] = g
            mu = np.maximum(mu + g * L, 0.02)
        mf, yf = mu.ravel(), y.ravel()
        edges = np.concatenate([[0], np.sqrt(MU[1:] * MU[:-1]), [1e9]])
        nodes, q, sd = [], [], []
        for j, M in enumerate(MU):
            r = (mf >= edges[j]) & (mf < edges[j + 1])
            if r.sum() < 400:
                if q:
                    break
                continue
            nodes.append(float(M))
            v = yf[r] * M / mf[r]
            c_ = np.quantile(v, PZ)
            c_[-1] = np.quantile(v, 0.9985)
            c_ = c_ - 0.0
            mean = c_ @ _nodes
            q.append((c_ * (M / mean)).round(3).tolist())
            sd.append(float(np.sqrt(((yf[r] - mf[r]) ** 2).mean())))
        out["mu"][pos], out["q"][pos], out["sd"][pos] = nodes, q, sd
    # D/ST
    i = a["pos"] == "DST"
    s, fin, m0, opp = a["s"][i], a["fin"][i], a["m0"][i], a["opp"][i]
    mbar = float(m0.mean())
    b0 = float(((m0 - mbar) * (fin - fin.mean())).sum() / ((m0 - mbar) ** 2).sum())
    res = fin - fin.mean() - b0 * (m0 - mbar)
    pre = np.quantile(res, PZ)
    pre -= pre @ _nodes
    D = dict(mbar=mbar, slope=b0, mean=float(fin.mean()), pre=pre.round(3).tolist(), sd=float(res.std()), cell=[])
    band = np.searchsorted(BANDS, opp)
    for t in range(1, 13):
        row = []
        g = left[t]
        dy = fin - s[:, t] - b0 * g * (m0 - mbar)
        for b in range(8):
            lo, hi = b, b
            r = band[:, t] == b
            while r.sum() < 60 and (lo > 0 or hi < 7):        # thin cell: borrow the next band
                lo, hi = max(0, lo - 1), min(7, hi + 1)
                r = (band[:, t] >= lo) & (band[:, t] <= hi)
            v = dy[r]
            row.append(np.quantile(v, PZ).round(3).tolist())
        D["cell"].append(row)
    out["dst"] = D
    # overtime: points in the extra period as a share of a normal game
    ot = off & (np.abs(a["fin"] - a["s"][:, 12]) > 0)
    games = np.isin(a["game"], np.unique(a["game"][ot]))
    r = off & games
    out["ot"] = float((a["fin"][r] - a["s"][r, 12]).sum() / a["m0"][r].sum())
    out["corr"] = correlations(a, out, flags) if flags["corr"] else {}
    return out


def state(a, t, par, flags):
    """Mean of points left (None for D/ST) at checkpoint index t (array per player)."""
    n = len(a["m0"])
    idx = np.arange(n)
    G = np.array(par["left"] + [0.0])[t]
    s = np.where(t == 0, 0.0, a["s"][idx, t])
    mu = np.zeros(n)
    for pos in OFF:
        i = a["pos"] == pos
        k = par.get("k", {}).get(pos, 1e6)
        rate = (k * a["m0"][i] + s[i]) / (k + 1 - G[i]) if k < 1e6 else a["m0"][i]
        mu[i] = par["scale"][pos] * G[i] * rate
        if flags["margin"]:
            mu[i] += par["margin"][pos] * a["lead"][idx, t][i] * G[i] / 10
    mu = np.where(t >= 12, 0.0, np.maximum(mu, 0.02))
    return s, mu, G


def curve(mu, nodes, table):
    """Node values for each expected-points-left, linear between table rows."""
    T = np.vstack([np.zeros(len(Z)), np.array(table)])
    M = np.concatenate([[0], nodes])
    j = np.clip(np.searchsorted(M, mu, side="right") - 1, 0, len(M) - 2)
    w = (mu - M[j]) / (M[j + 1] - M[j])
    c = (1 - np.minimum(w, 1))[:, None] * T[j] + np.minimum(w, 1)[:, None] * T[j + 1]
    return c * np.maximum(1, mu / M[-1])[:, None]


def curves(a, t, par, flags):
    """(score now, node curve of points still to come) for every player."""
    s, mu, G = state(a, t, par, flags)
    c = np.zeros((len(mu), len(Z)))
    for pos in OFF:
        i = np.flatnonzero((a["pos"] == pos) & (t < 12))
        if not len(i):
            continue
        if flags["shape"]:
            c[i] = curve(mu[i], par["mu"][pos], par["q"][pos])
        else:
            sd = np.interp(mu[i], np.concatenate([[0], par["mu"][pos]]), np.concatenate([[0], par["sd"][pos]]))
            c[i] = mu[i][:, None] + sd[:, None] * Z
    D = par["dst"]
    for n in np.flatnonzero((a["pos"] == "DST") & (t < 12)):
        dm = D["slope"] * (a["m0"][n] - D["mbar"])
        if t[n] == 0 or not flags["dst"]:
            g = 1.0 if t[n] == 0 else G[n]
            base = np.array(D["pre"]) if flags["shape"] else D["sd"] * Z
            c[n] = g * (D["mean"] + dm) + np.sqrt(g) * base
        else:
            b = int(np.searchsorted(BANDS, a["opp"][n, t[n]]))
            c[n] = np.array(D["cell"][t[n] - 1][b]) + G[n] * dm
            if not flags["shape"]:
                m = c[n] @ _nodes
                c[n] = m + Z * np.sqrt(((np.interp(_g, Z, c[n]) - m) ** 2) @ _w)
    if flags["spread"] != 1.0:
        m = (c @ _nodes)[:, None]
        c = m + flags["spread"] * (c - m)
    return s, c


def correlations(a, par, flags):
    """Pair correlations of the normal scores behind the draws, at kickoff."""
    t = np.zeros(len(a["m0"]), int)
    _, c = curves(a, t, par, {**flags, "margin": False, "spread": 1.0})
    y = a["fin"]
    rng = np.random.default_rng(1)
    z = np.zeros(len(y))
    for n in range(len(y)):         # invert the curve; ties spread at random across their range
        cc = c[n] + np.arange(len(Z)) * 1e-9
        lo, hi = np.interp([y[n] - .02, y[n] + .02], cc, Z)
        z[n] = lo + (hi - lo) * rng.random()
    out = {}
    df = pl.DataFrame(dict(game=a["game"], team=a["team"], pos=a["pos"], z=z, i=np.arange(len(z))))
    j = df.join(df, on="game", suffix="b").filter(pl.col("i") != pl.col("ib"))
    for x in range(6):
        for y_ in range(x, 6):
            for same in (True, False):
                f = j.filter((pl.col("pos") == POS[x]) & (pl.col("posb") == POS[y_])
                             & ((pl.col("team") == pl.col("teamb")) == same))
                if len(f) < 200:
                    continue
                r = float(np.corrcoef(f["z"].to_numpy(), f["zb"].to_numpy())[0, 1])
                if abs(r) > 2.5 / np.sqrt(len(f) / (2 if x == y_ else 1)):       # keep what is clear of zero
                    out[f"{POS[x]}-{POS[y_]}-{'own' if same else 'opp'}"] = round(r, 3)
    return out


def corr_matrix(pos, team, game, table):
    n = len(pos)
    R = np.eye(n)
    order = {p: i for i, p in enumerate(POS)}
    for i in range(n):
        for j in range(i + 1, n):
            if game[i] == game[j]:
                x, y = sorted((pos[i], pos[j]), key=order.get)
                R[i, j] = R[j, i] = table.get(f"{x}-{y}-{'own' if team[i] == team[j] else 'opp'}", 0.0)
    return R


def load_panel():
    p = pl.read_parquet(LWP / "cache" / "panel.parquet")
    own = p.filter(pl.col("pos") == "DST").select("game_id", pl.col("opp").alias("team"), pl.col("opp_sc").alias("mine"),
                                                  pl.col("team").alias("x"))
    p = p.join(own.select("game_id", "team", "mine"), on=["game_id", "team"], how="left")
    p = p.join(own.select("game_id", pl.col("x").alias("team"), pl.col("mine").alias("theirs")), on=["game_id", "team"], how="left")
    lead = np.array(p["mine"].to_list(), float) - np.array(p["theirs"].to_list(), float)
    return p.with_columns(pl.Series("lead", lead)).drop("mine", "theirs")


def fit(p, years, fmt, flags=ALL, opt="full"):
    tr = p.filter(pl.col("season").is_in(years))
    mp = means.fit(tr, fmt, opt)
    a = arrays(tr, fmt, means.predict(tr, mp, fmt, opt))
    u = usable(a)
    a = {k: v[u] for k, v in a.items()}
    return mp, fit_format(a, flags)


def rounded(x, n=4):
    if isinstance(x, float):
        return round(x, n)
    if isinstance(x, dict):
        return {k: rounded(v, n) for k, v in x.items()}
    if isinstance(x, list):
        return [rounded(v, n) for v in x]
    return x


def main():
    if "--fetch" in sys.argv[1:]:
        import prep
        prep.main(["--fetch"])
    p = load_panel()
    res = json.loads((LWP / "choice.json").read_text())
    flags = {**ALL, **res["flags"]}
    out = dict(version=2, z=Z.tolist(), zw=_nodes.round(6).tolist(), sec=SEC.tolist(), bands=BANDS.tolist(), formats={},
               means={}, display=res["display"],
               _meta=dict(fit_seasons=FIT_YEARS, test_seasons=[2025, 2026], parts=flags,
                          script="engine/league-sim/analysis/ingame_model.py", finding=35))
    for f in FMTS:
        mp, par = fit(p, FIT_YEARS, f, flags)
        par.pop("sd")
        if not flags["live"]:
            par.pop("k")                         # points so far did not help: see finding 35
        out["formats"][f] = rounded(par)
        out["means"][f] = {q: dict(unranked=round(v["unranked"], 2)) for q, v in mp.items()}
    OUT.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1000:.0f} KB)")


if __name__ == "__main__":
    main()
