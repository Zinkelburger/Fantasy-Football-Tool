"""Score the live model and its baselines on matchups. See PREREGISTRATION.md.

    nice .venv-league-sim/bin/python research/live-win-prob/evaluate.py choose   # 2021-24, leave one season out
    nice .venv-league-sim/bin/python research/live-win-prob/evaluate.py test     # 2025-26 and the real league
"""
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "engine" / "league-sim" / "analysis"))
import ingame_model as M                                    # noqa: E402
import means                                                # noqa: E402

C = HERE / "cache"
SLOTS = [("QB", 1), ("RB", 2), ("WR", 2), ("TE", 1), ("K", 1), ("DST", 1)]     # plus one RB/WR
LEAGUES, TEAMS, SIMS = 10, 12, 3000
OPT = "full"             # pregame mean, chosen in means.py
STAGES = ["pregame", "after Thu", "early half", "after early", "late half", "after late", "after SNF",
          "MNF half", "clock 25%", "clock 50%", "clock 75%"]


def window(p):
    """0 before Sunday, 1 Sunday early, 2 Sunday late, 3 Sunday night, 4 Monday or later."""
    h = p["gametime"].str.slice(0, 2).cast(pl.Int32).to_numpy()
    d = p["weekday"].to_numpy()
    w = np.where(h < 15, 1, np.where(h < 19, 2, 3))
    return np.where(d == "Sunday", w, np.where(np.isin(d, ["Monday", "Tuesday"]), 4, 0))


def clocks(win, st):
    """Checkpoint index (0 not started ... 12 or 13 done) for each player at a stage."""
    if st >= 8:
        return np.full(len(win), [3, 6, 9][st - 8])
    done = {0: -1, 1: 0, 2: 0, 3: 1, 4: 1, 5: 2, 6: 3, 7: 3}[st]
    half = {2: 1, 4: 2, 7: 4}.get(st, -9)
    return np.where(win <= done, 13, np.where(win == half, 6, 0))


def deal(p, season, week, rng):
    """Random legal lineups from the week's consensus ranks: [league*team, 9] row numbers in p."""
    rows = {}
    rk = p["rk"].fill_null(999).to_numpy().astype(float)
    pos = p["pos"].to_numpy()
    for q in M.POS:
        i = np.flatnonzero((pos == q) & (rk < 900))
        rows[q] = i[np.argsort(rk[i])]
    out = []
    for _ in range(LEAGUES):
        t = [[] for _ in range(TEAMS)]
        spare = []
        for q, n in SLOTS:
            i = rows[q]
            r = np.arange(len(i))
            pick = i[np.argsort(r + rng.normal(0, 2 + .25 * r))]
            for slot in range(n):
                for k, x in enumerate(rng.permutation(pick[slot * TEAMS:(slot + 1) * TEAMS])):
                    t[k].append(x)
            if q in ("RB", "WR"):
                spare.append(pick[n * TEAMS:n * TEAMS + TEAMS // 2])
        for k, x in enumerate(rng.permutation(np.concatenate(spare))[:TEAMS]):
            t[k].append(x)
        out += t
    return out


def synthetic(p, years, seed=7):
    """[(season, week, row numbers of that week in p, lineups)]"""
    out = []
    s, w, rk = p["season"].to_numpy(), p["week"].to_numpy(), p["rk"].is_not_null().to_numpy()
    for y in years:
        for k in range(1, 18):
            i = np.flatnonzero((s == y) & (w == k))
            if len(i) == 0 or rk[i].sum() < 200 or (y == 2026 and k > 14):
                continue
            L = deal(p[i], y, k, np.random.default_rng([seed, y, k]))
            out.append((y, k, i, L))
    return out


def simulate(a, t, L, par, flags, seed, sims=SIMS, whole=True):
    """Scores now and simulated finals for every lineup (rows of a)."""
    s, c = M.curves(a, t, par, flags)
    n = len(s)
    rng = np.random.default_rng(seed)
    z = rng.standard_normal((sims, n))
    if flags["corr"]:
        used = np.unique(np.concatenate([np.array(x, int) for x in L]))
        live = used[t[used] < 12]
        for g in np.unique(a["game"][live]):
            i = live[a["game"][live] == g]
            R = M.corr_matrix(a["pos"][i], a["team"][i], a["game"][i], par["corr"])
            w, V = np.linalg.eigh(R)
            z[:, i] = z[:, i] @ (V * np.sqrt(np.maximum(w, 1e-6))).T
    r = np.zeros((sims, n))
    for i in np.flatnonzero(t < 12):
        r[:, i] = np.interp(z[:, i], M.Z, c[i])
    if whole and flags["shape"]:
        r = np.round(r)
    A = np.zeros((n, len(L)))
    for j, x in enumerate(L):
        A[x, j] = 1
    return s @ A, r @ A, A


def outcomes(a, L, half=True):
    f = np.array([a["fin"][x].sum() for x in L])
    d = f[0::2] - f[1::2]
    return np.where(np.abs(d) < 1e-6, .5, (d > 0).astype(float))


def win(now, rest):
    d = (now + rest)[:, 0::2] - (now + rest)[:, 1::2]
    return ((d > 1e-6) + .5 * (np.abs(d) <= 1e-6)).mean(0)


def run(p, weeks, fmt, par_for, flags, stages=range(11)):
    """Long frame of predictions. par_for(season) -> (mean params, model params)."""
    out = []
    W = window(p)
    for (y, k, i, L) in weeks:
        mp, par = par_for(y)
        sub = p[i]
        a = M.arrays(sub, fmt, means.predict(sub, mp, fmt, OPT))
        res = outcomes(a, L)
        for st in stages:
            t = clocks(W[i], st)
            live = np.array([(t[x] < 12).any() for x in L])
            ok = live[0::2] | live[1::2]
            if not ok.any():
                continue
            now, rest, _ = simulate(a, t, L, par, flags, [y, k, st], whole=fmt == "stdw")
            pr = win(now, rest)
            for m in np.flatnonzero(ok):
                out.append((y, k, st, int(m), float(pr[m]), float(res[m])))
    return pl.DataFrame(out, schema=["season", "week", "stage", "m", "p", "y"], orient="row")


# ----------------------------------------------------------------- scoring
def ll(p, y):
    p = np.clip(p, .001, .999)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def slope(p, y, w=None):
    """Logistic slope of result on log-odds, no intercept (sides are arbitrary)."""
    p = np.clip(p, .001, .999)
    x = np.log(p / (1 - p))
    w = np.ones(len(x)) if w is None else w
    b = 1.0
    for _ in range(30):
        q = 1 / (1 + np.exp(-b * x))
        step = (w * x * (y - q)).sum() / (w * x * x * q * (1 - q)).sum()
        b += step
        if abs(step) < 1e-8:
            break
    return b


def reliability(p, y, edges=np.arange(.5, 1.001, .05)):
    """Favourite's side only, so each matchup appears once."""
    q, r = np.maximum(p, 1 - p), np.where(p >= .5, y, 1 - y)
    b = np.clip(np.digitize(q, edges) - 1, 0, len(edges) - 2)
    return [(float(edges[k]), int((b == k).sum()), float(q[b == k].mean()), float(r[b == k].mean()))
            for k in range(len(edges) - 1) if (b == k).any()]


def boot(week_id, fn, n=2000, seed=3):
    """95% interval of fn(weights) resampling whole weeks."""
    u, inv = np.unique(week_id, return_inverse=True)
    rng = np.random.default_rng(seed)
    v = [fn(np.bincount(rng.integers(0, len(u), len(u)), minlength=len(u))[inv].astype(float)) for _ in range(n)]
    return np.percentile(v, [2.5, 97.5])


# ----------------------------------------------------------------- choosing
def choose():
    p = M.load_panel()
    weeks = synthetic(p, M.FIT_YEARS)
    print(f"{len(weeks)} weeks, {len(weeks) * LEAGUES * TEAMS // 2} matchups a stage")
    cache = {}

    def score(flags):
        def par_for(y):
            key = (y, json.dumps(flags, sort_keys=True))
            if key not in cache:
                cache[key] = M.fit(p, [s for s in M.FIT_YEARS if s != y], "stdw", flags)
            return cache[key]
        d = run(p, weeks, "stdw", par_for, flags)
        l = ll(d["p"].to_numpy(), d["y"].to_numpy())
        by = [float(l[(d["season"] == y).to_numpy()].mean()) for y in M.FIT_YEARS]
        return float(l.mean()), by, slope(d["p"].to_numpy(), d["y"].to_numpy()), d

    cur = dict(live=False, shape=False, corr=False, dst=False, margin=False, spread=1.0)
    best = score(cur)
    log = [("base", best[0], best[1], best[2], True)]
    print(f"{'base':22}{best[0]:.5f}  slope {best[2]:.3f}", flush=True)
    for name, ch in [("live points", dict(live=True)), ("empirical shape", dict(shape=True)),
                     ("correlations", dict(corr=True)), ("falling D/ST", dict(dst=True)),
                     ("score margin", dict(margin=True)), ("spread 1.05", dict(spread=1.05)),
                     ("spread 1.10", dict(spread=1.10)), ("spread 0.95", dict(spread=.95))]:
        s = score({**cur, **ch})
        better = sum(x < y for x, y in zip(s[1], best[1]))
        keep = s[0] < best[0] and better >= 3 and ch.get("spread", 1) >= 1     # narrower was not registered
        print(f"{name:22}{s[0]:.5f}  change {s[0] - best[0]:+.5f}  better in {better}/4 seasons  slope {s[2]:.3f}  "
              f"{'KEEP' if keep else 'drop'}", flush=True)
        log.append((name, s[0], s[1], s[2], keep))
        if keep:
            cur, best = {**cur, **ch}, s
    d = best[3]
    P, Y, S = d["p"].to_numpy(), d["y"].to_numpy(), d["season"].to_numpy()
    for k in (.95, .9, .87):
        l = ll(.5 + k * (P - .5), Y)
        by = [float(l[S == y].mean()) for y in M.FIT_YEARS]
        print(f"shrink {k}: {l.mean():.5f}  change {l.mean() - best[0]:+.5f}  better in {sum(x < y for x, y in zip(by, best[1]))}/4")
    d.write_parquet(C / "choose.parquet")
    (HERE / "choice.json").write_text(json.dumps(dict(flags=cur, display=[.01, .99], log=[
        dict(part=n, log_loss=round(a, 5), by_season=[round(v, 5) for v in b], slope=round(c, 3), kept=k)
        for n, a, b, c, k in log]), indent=1) + "\n")


# ----------------------------------------------------------------- testing
OLD = "f1d2bbe"          # commit holding the live.js this replaces
STDW = "stdw"


def states(p, weeks, fmt, par_for, path):
    """Write every (week, stage) state for the JavaScript runs; return the matching keys."""
    W = window(p)
    ew = old_projection(p, fmt)
    keys = []
    with open(path, "w") as f:
        for (y, k, i, L) in weeks:
            mp, _ = par_for(y)
            sub = p[i]
            a = M.arrays(sub, fmt, means.predict(sub, mp, fmt, OPT))
            res = outcomes(a, L) if not isinstance(L, dict) else L["y"]
            LL = L["L"] if isinstance(L, dict) else L
            used = np.unique(np.concatenate([np.array(x, int) for x in LL]))
            at = {int(u): n for n, u in enumerate(used)}
            for st in range(11):
                t = clocks(W[i], st)
                live = np.array([(t[x] < 12).any() for x in LL])
                ms = np.flatnonzero(live[0::2] | live[1::2])
                if not len(ms):
                    continue
                n = np.arange(len(t))
                now = np.where(t == 0, 0, a["s"][n, t])[used]
                pl_ = dict(pos=a["pos"][used].tolist(), team=a["team"][used].tolist(), game=a["game"][used].tolist(),
                           sec=[int(max(0, 3600 - 300 * v)) for v in t[used]], started=[bool(v > 0) for v in t[used]],
                           scored=now.round(4).tolist(), opp=a["opp"][n, t][used].tolist(),
                           lead=np.where(t == 0, 0, a["lead"][n, t])[used].tolist(),
                           fin=a["fin"][used].tolist(), m0=a["m0"][used].round(4).tolist(), ewma=ew[i][used].round(4).tolist())
                f.write(json.dumps(dict(fmt=fmt, players=pl_, pairs=[
                    [[at[int(x)] for x in LL[2 * m]], [at[int(x)] for x in LL[2 * m + 1]]] for m in ms])) + "\n")
                keys += [(y, k, st, int(m), float(res[m])) for m in ms]
    return pl.DataFrame(keys, schema=["season", "week", "stage", "m", "y"], orient="row")


def old_projection(p, fmt):
    """What finding 35 was validated on: this season's trailing average, taken at face value."""
    d = p.with_row_index("r").sort("season", "week").with_columns(
        pl.col(f"f_{fmt}").shift(1).ewm_mean(alpha=.35, ignore_nulls=True).over("pid", "season").alias("e"))
    m = d.group_by("pos").agg(pl.col(f"f_{fmt}").filter(pl.col("rk") < 25).mean().alias("b"))
    return d.join(m, on="pos").with_columns(pl.coalesce("e", "b")).sort("r")["e"].to_numpy()


def node(js, par, path, kind, sims, col="m0"):
    import subprocess
    r = subprocess.run(["nice", "node", str(HERE / "run_js.cjs"), str(js), str(par), str(path), kind, str(sims), col],
                       capture_output=True, text=True, check=True)
    return np.concatenate([np.array(json.loads(x), float) for x in r.stdout.splitlines()])


def old_files():
    import subprocess
    out = []
    for f in ("site/live.js", "site/data/ingame.json"):
        q = C / ("old_" + f.split("/")[-1])
        q.write_text(subprocess.run(["git", "show", f"{OLD}:{f}"], capture_output=True, text=True, check=True, cwd=HERE).stdout)
        out.append(q)
    return out


def simple(p, weeks, fmt, par_for):
    """Inputs for the score-only and normal baselines at every stage."""
    W = window(p)
    out = []
    for (y, k, i, L) in weeks:
        mp, _ = par_for(y)
        sub = p[i]
        a = M.arrays(sub, fmt, means.predict(sub, mp, fmt, OPT))
        LL, res = (L["L"], L["y"]) if isinstance(L, dict) else (L, outcomes(a, L))
        n = np.arange(len(sub))
        for st in range(11):
            t = clocks(W[i], st)
            x = np.maximum(0, 1 - t / 12)
            s = np.where(t == 0, 0, a["s"][n, t])
            sd2 = np.array([SDPOS[q] for q in a["pos"]]) ** 2 * x
            f = lambda v: np.array([v[r].sum() for r in LL])
            now, left, mu, var = f(s), f(x), f(a["m0"] * x), f(sd2)
            for m in range(len(LL) // 2):
                if left[2 * m] + left[2 * m + 1] > 0:
                    j = 2 * m
                    out.append((y, k, st, m, now[j] - now[j + 1], left[j] - left[j + 1], left[j] + left[j + 1],
                                mu[j] - mu[j + 1], var[j] + var[j + 1], float(res[m])))
    return pl.DataFrame(out, schema=["season", "week", "stage", "m", "lead", "dleft", "left", "dmu", "var", "y"], orient="row")


SDPOS = {}


def set_sd(p):
    for q in M.POS:
        SDPOS[q] = float(p.filter((pl.col("season") <= 2024) & (pl.col("pos") == q) & (pl.col("rk") <= means.MAXRK[q]))["f_stdw"].std())


def score_only(d, th):
    c, s = th
    return M.phi(((d["lead"] + c * d["dleft"]) / (s * np.sqrt(d["left"]))).to_numpy())


def fit_score_only(d):
    best = (9e9, None)
    y = d["y"].to_numpy()
    for c in np.arange(4, 12.1, .5):
        for s in np.arange(4, 14.1, .5):
            v = ll(score_only(d, (c, s)), y).mean()
            best = min(best, (v, (float(c), float(s))))
    return best[1]


def real_weeks(p, years=(2024, 2025, 2026)):
    """The owner's league: actual starters, official result. Starters who never took a snap score nothing."""
    T = {1: "ATL", 2: "BUF", 3: "CHI", 4: "CIN", 5: "CLE", 6: "DAL", 7: "DEN", 8: "DET", 9: "GB", 10: "TEN", 11: "IND",
         12: "KC", 13: "LV", 14: "LA", 15: "MIA", 16: "MIN", 17: "NE", 18: "NO", 19: "NYG", 20: "NYJ", 21: "PHI", 22: "ARI",
         23: "PIT", 24: "LAC", 25: "SF", 26: "SEA", 27: "TB", 28: "WAS", 29: "CAR", 30: "JAX", 33: "BAL", 34: "HOU"}
    ids = pl.read_parquet(C / "players.parquet").select(pl.col("espn_id").cast(pl.Utf8), pl.col("gsis_id").alias("g")).drop_nulls().unique("espn_id")
    g = pl.read_parquet(C / "league.parquet").join(ids, on="espn_id", how="left").with_columns(
        pl.when(pl.col("pos") == "DST").then(pl.col("espn_team").replace_strict(T, default=None, return_dtype=pl.Utf8))
        .otherwise(pl.col("g")).alias("pid"))
    s, w, pid = p["season"].to_numpy(), p["week"].to_numpy(), p["pid"].to_numpy()
    out = []
    for (y, k), d in sorted(g.group_by("season", "week"), key=lambda v: v[0]):
        i = np.flatnonzero((s == y) & (w == k))
        at = {v: n for n, v in enumerate(pid[i])}
        L, res = [], []
        for m in sorted(d["matchup"].unique().to_list()):
            tot = []
            for h in ("home", "away"):
                e = d.filter((pl.col("matchup") == m) & (pl.col("side") == h))
                L.append([at[v] for v in e["pid"].to_list() if v in at])
                tot.append(e["team_total"][0])
            res.append(.5 if tot[0] == tot[1] else float(tot[0] > tot[1]))
        if L and y in years:
            out.append((y, k, i, dict(L=L, y=np.array(res))))
    return out


def run_real(p, weeks, fmt, par_for, flags):
    W = window(p)
    out = []
    for (y, k, i, L) in weeks:
        mp, par = par_for(y)
        sub = p[i]
        a = M.arrays(sub, fmt, means.predict(sub, mp, fmt, OPT))
        for st in range(11):
            t = clocks(W[i], st)
            live = np.array([bool((t[x] < 12).any()) for x in L["L"]])
            ok = live[0::2] | live[1::2]
            if ok.any():
                now, rest, _ = simulate(a, t, L["L"], par, flags, [y, k, st])
                pr = win(now, rest)
                out += [(y, k, st, int(m), float(pr[m]), float(L["y"][m])) for m in np.flatnonzero(ok)]
    return pl.DataFrame(out, schema=["season", "week", "stage", "m", "p", "y"], orient="row")


def report(d, cols, base="model"):
    """Table by stage and pooled: log loss and paired differences with week-clustered intervals."""
    y = d["y"].to_numpy()
    wk = (d["season"] * 100 + d["week"]).to_numpy()
    st = d["stage"].to_numpy()
    out = []
    for s in [-1] + list(range(11)):
        i = np.ones(len(y), bool) if s < 0 else st == s
        row = dict(stage="all" if s < 0 else STAGES[s], n=int(i.sum()), weeks=len(np.unique(wk[i])))
        for c in cols:
            p = np.clip(d[c].to_numpy()[i], .001, .999)
            L, B = ll(p, y[i]), (p - y[i]) ** 2
            row[c] = dict(log_loss=round(float(L.mean()), 4), brier=round(float(B.mean()), 4))
            if c != base:
                q = np.clip(d[base].to_numpy()[i], .001, .999)
                for nm, dd in (("d_log_loss", ll(q, y[i]) - L), ("d_brier", (q - y[i]) ** 2 - B)):
                    lo, hi = boot(wk[i], lambda w: (w * dd).sum() / w.sum(), 1000)
                    row[c][nm] = [round(float(dd.mean()), 4), round(float(lo), 4), round(float(hi), 4)]
            if s < 0 or c in (base, "old live.js"):
                if p.std() > 1e-6:
                    lo, hi = boot(wk[i], lambda w: slope(p, y[i], w), 300)
                    row[c]["slope"] = [round(float(slope(p, y[i])), 3), round(float(lo), 3), round(float(hi), 3)]
        out.append(row)
    return out


def show(rows, cols):
    print(f"{'stage':12}{'n':>6}" + "".join(f"{c:>18}" for c in cols))
    for r in rows:
        print(f"{r['stage']:12}{r['n']:>6}" + "".join(f"{r[c]['log_loss']:>9.4f}{r[c]['brier']:>9.4f}" for c in cols))
        if r["stage"] == "all":
            for c in cols:
                print("   ", c, {k: v for k, v in r[c].items() if k not in ("log_loss", "brier")})


def test():
    ch = json.loads((HERE / "choice.json").read_text())
    flags = {**M.ALL, **ch["flags"]}
    p = M.load_panel()
    set_sd(p)
    full = M.fit(p, M.FIT_YEARS, STDW, flags)
    no24 = M.fit(p, [2021, 2022, 2023], STDW, flags)
    par_for = lambda y: no24 if y == 2024 else full
    old_js, old_par = old_files()
    th = fit_score_only(simple(p, synthetic(p, M.FIT_YEARS), STDW, lambda y: full))
    print("score-only: points per player left", th[0], "sd per player left", th[1], flush=True)
    res = dict(score_only=th, normal_sd={k: round(v, 2) for k, v in SDPOS.items()})
    cols = ["model", "coin flip", "score only", "normal", "old live.js", "old, no shrink"]
    for name, weeks, runner in (("synthetic", synthetic(p, [2025, 2026]), run), ("league", real_weeks(p), run_real)):
        d = runner(p, weeks, STDW, par_for, flags).rename({"p": "model"})
        b = simple(p, weeks, STDW, par_for)
        assert d.select("season", "week", "stage", "m").equals(b.select("season", "week", "stage", "m"))
        b = b.with_columns(pl.Series("score only", score_only(b, th)),
                           pl.Series("normal", M.phi(((b["lead"] + b["dmu"]) / b["var"].sqrt()).to_numpy())))
        path = C / f"states_{name}.jsonl"
        keys = states(p, weeks, STDW, par_for, path)
        assert keys.select("season", "week", "stage", "m").equals(d.select("season", "week", "stage", "m"))
        raw = node(old_js, old_par, path, "old", 2000 if name == "synthetic" else 10000)
        d = d.with_columns(pl.lit(.5).alias("coin flip"), b["score only"], b["normal"],
                           pl.Series("old live.js", .5 + .87 * (raw - .5)), pl.Series("old, no shrink", raw))
        d.write_parquet(C / f"test_{name}.parquet")
        print(f"\n{name}: {len(weeks)} weeks, {d.select('season', 'week', 'm').n_unique()} matchups", flush=True)
        rows = report(d, cols)
        show(rows, cols)
        res[name] = dict(rows=rows, reliability={c: [[round(v, 4) for v in r] for r in reliability(d[c].to_numpy(), d["y"].to_numpy())]
                                                for c in ("model", "normal", "old live.js", "old, no shrink")})
        if name == "league":
            for y in (2024, 2025, 2026):
                e = d.filter(pl.col("season") == y)
                print(y, e.select("week", "m").n_unique(), {c: round(float(ll(e[c].to_numpy(), e["y"].to_numpy()).mean()), 4) for c in cols})
    (HERE / "results.json").write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    {"choose": choose, "test": test}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: print(__doc__))()
