"""Part 1a: is "gone by my next pick" calibrated? Writes out/calibration.json
and out/calibration.md.   .venv-league-sim/bin/python research/draft_scarcity/calibrate.py"""
import json
import math

import numpy as np

import data as D
from signals import CAPS, POSITIONS, SLATE, STARTERS, horizons, snake_team

T, R = 12, 16
OUT = D.HERE / "out"
RNG = np.random.default_rng(20261221)


def need_open(c, pos):
    if c.get(pos, 0) < STARTERS[pos]:
        return True
    return pos in ("RB", "WR") and c.get("RB", 0) + c.get("WR", 0) < 5


def would_draft(pos, have, rnd, must):            # app.js wouldDraft()
    if have >= CAPS[pos] or (pos == "QB" and have >= 1 and rnd < 10) or (pos == "TE" and have >= 1 and rnd < 12):
        return False
    return not must or pos in must


def simulate(order, pos, counts, N, end, slot):
    """app.js predictDraft('need') from pick N+1 to end-1; the picks of `slot`
    (only on the way to H) are skipped. Returns the set taken."""
    av, cs, gone = list(order), [dict(c) for c in counts], set()
    for n in range(N + 1, end):
        t = snake_team(n, T)
        if t == slot or not av:
            continue
        c, rnd = cs[t - 1], math.ceil(n / T)
        gaps = {p: STARTERS[p] - c.get(p, 0) for p in POSITIONS if c.get(p, 0) < STARTERS[p]}
        must = set(gaps) if sum(gaps.values()) > R - rnd else None
        i = next((i for i, x in enumerate(av) if would_draft(pos[x], c.get(pos[x], 0), rnd, must)), 0)
        x = av.pop(i)
        c[pos[x]] = c.get(pos[x], 0) + 1
        gone.add(x)
    return gone


def rows_for(year, d):
    pl, picks = d["players"], d["picks"]
    pos = {k: p["pos"] for k, p in pl.items()}
    board = sorted(pl, key=lambda k: (D.board_price(pl[k]), k))
    orders = {s: sorted(pl, key=lambda k: (D.room_price(pl[k], s), D.board_price(pl[k]), k))
              for s in ("ffc", "espn", "mean")}
    when = {k: i + 1 for i, (k, _) in enumerate(picks)}
    counts, rows = [{} for _ in range(T)], []
    for N in range(1, T * R + 1):
        slot = snake_team(N, T)
        key, kpos = picks[N - 1]
        F, kF, H, kH = horizons(N, slot, T, R)
        if F:
            av = [k for k in board if when.get(k, 999) >= N]
            avs = {s: [k for k in o if when.get(k, 999) >= N] for s, o in orders.items()}
            rank = {s: {k: i for i, k in enumerate(o)} for s, o in avs.items()}
            sims = {h: simulate(avs["espn"], pos, counts, N, e, slot) for h, e in (("F", F), ("H", H))}
            per = {}
            for x in av:
                p = pos[x]
                if per.get(p, 0) >= SLATE[p]:
                    continue
                per[p] = per.get(p, 0) + 1
                if x == key:
                    continue
                for h, e, k in (("F", F, kF), ("H", H, kH)):
                    if k == 0:
                        continue
                    w = when.get(x, 999)
                    if w < e and snake_team(w, T) == slot:
                        continue                         # my own pick on the way
                    opp = [n for n in range(N + 1, e) if snake_team(n, T) != slot]
                    need = sum(need_open(counts[snake_team(n, T) - 1], p) for n in opp) / k
                    r = dict(year=year, N=N, slot=slot, h=h, end=e, k=k, x=x, pos=p, y=float(w < e),
                             s0=float(x in sims[h]), need=need)
                    for s in ("ffc", "espn", "mean"):
                        r["q_" + s] = rank[s][x]
                        r["a_" + s] = D.room_price(pl[x], s)
                    rows.append(r)
        if kpos in POSITIONS:
            c = counts[slot - 1]
            c[kpos] = c.get(kpos, 0) + 1
    return rows


def logit_fit(X, y):
    w = np.zeros(X.shape[1])
    for _ in range(40):
        p = 1 / (1 + np.exp(-np.clip(X @ w, -35, 35)))
        H = (X * (p * (1 - p))[:, None]).T @ X + 1e-6 * np.eye(len(w))
        step = np.linalg.solve(H, X.T @ (y - p) - 1e-6 * w)
        w += step
        if abs(step).max() < 1e-9:
            break
    return w


def X_of(c, s, need=False):
    cols = [np.ones(len(c["y"])), np.log((c["q_" + s] + 1) / (c["k"] + 1))]
    return np.stack(cols + ([c["need"]] if need else []), 1)


_sf = np.vectorize(lambda z: 0.5 * math.erfc(z / math.sqrt(2)))


def s2(c, s, th):
    a = np.minimum(c["a_" + s], 1000)
    sd = np.maximum(0.5, th[0] + th[1] * np.minimum(a, 250))
    top, bot = _sf((c["end"] - .5 - a) / sd), _sf((c["N"] - .5 - a) / sd)
    return np.clip(1 - top / np.maximum(bot, 1e-300), 0, 1)


def fit(name, c):
    kind, s = name.split("_")
    if kind == "S2":
        grid = [(x, z) for x in (1, 2, 4, 6, 8) for z in (.05, .1, .15, .2, .25, .3, .4)]
        return min(grid, key=lambda th: ((s2(c, s, th) - c["y"]) ** 2).mean())
    return logit_fit(X_of(c, s, kind == "S4"), c["y"])


def predict(name, th, c):
    kind, s = name.split("_")
    if kind == "S2":
        return s2(c, s, th)
    return 1 / (1 + np.exp(-np.clip(X_of(c, s, kind == "S4") @ th, -35, 35)))


MODELS = [f"{k}_{s}" for k in ("S2", "S3", "S4") for s in ("ffc", "espn", "mean")]


def cols(rows):
    return {k: np.array([r[k] for r in rows]) for k in rows[0]}


def sub(c, m):
    return {k: v[m] for k, v in c.items()}


def ci_drafts(d, year):
    ys = np.unique(year)
    s = np.array([d[year == y].sum() for y in ys])
    n = np.array([(year == y).sum() for y in ys])
    i = RNG.integers(0, len(ys), (4000, len(ys)))
    return [float(v) for v in np.percentile(s[i].sum(1) / n[i].sum(1), [2.5, 97.5])]


def ci_players(d, c):
    num, idx = np.zeros(2000), np.zeros(2000)
    for y in np.unique(c["year"]):
        m = c["year"] == y
        _, inv = np.unique(c["x"][m], return_inverse=True)
        s, n = np.bincount(inv, d[m]), np.bincount(inv)
        w = RNG.multinomial(len(s), np.ones(len(s)) / len(s), 2000)
        num += w @ s
        idx += w @ n
    return [float(v) for v in np.percentile(num / idx, [2.5, 97.5])]


def main():
    OUT.mkdir(exist_ok=True)
    rows = [r for y, d in D.drafts().items() for r in rows_for(y, d)]
    hold = rows_for(2026, D.draft_2026())
    S, md = {}, ["# Part 1a: gone by my next pick (generated by calibrate.py)", ""]
    for h in ("H", "F"):
        c, c26 = cols([r for r in rows if r["h"] == h]), cols([r for r in hold if r["h"] == h])
        P, P26 = {}, {}
        for nm in MODELS:
            P[nm] = np.zeros(len(c["y"]))
            for y in D.DRAFTS:
                m = c["year"] == y
                P[nm][m] = predict(nm, fit(nm, sub(c, ~m)), sub(c, m))
            P26[nm] = predict(nm, fit(nm, c), c26)
        base = np.zeros(len(c["y"]))
        for y in D.DRAFTS:
            base[c["year"] == y] = c["y"][c["year"] != y].mean()
        P["base rate"], P26["base rate"] = base, np.full(len(c26["y"]), c["y"].mean())
        for z, cc in ((P, c), (P26, c26)):
            z["S0 card sim"], z["S1 ADP yes/no"] = cc["s0"], (cc["a_ffc"] < cc["end"]).astype(float)
        md += [f"## Horizon {h}: {len(c['y'])} calls in five drafts, {len(c26['y'])} in 2026; "
               f"{c['y'].mean():.0%} / {c26['y'].mean():.0%} were gone", "",
               "| model | Brier (LODO) | − S1 [drafts] | − S1 [players] | log loss | hard accuracy | 2026 Brier | 2026 accuracy |",
               "|---|---|---|---|---|---|---|---|"]
        S[h] = {}
        ref = (P["S1 ADP yes/no"] - c["y"]) ** 2
        for nm in ["base rate", "S0 card sim", "S1 ADP yes/no"] + MODELS:
            p, p2 = P[nm], P26[nm]
            b = (p - c["y"]) ** 2
            q = np.clip(p, 1e-3, 1 - 1e-3)
            ll = float(-(c["y"] * np.log(q) + (1 - c["y"]) * np.log(1 - q)).mean())
            e = dict(brier=float(b.mean()), diff=float((b - ref).mean()), ci_drafts=ci_drafts(b - ref, c["year"]),
                     ci_players=ci_players(b - ref, c), ci_base=ci_drafts(b - (base - c["y"]) ** 2, c["year"]),
                     ci_s0=ci_drafts(b - (c["s0"] - c["y"]) ** 2, c["year"]), logloss=ll, acc=float(((p > .5) == (c["y"] > .5)).mean()),
                     brier26=float(((p2 - c26["y"]) ** 2).mean()), acc26=float(((p2 > .5) == (c26["y"] > .5)).mean()),
                     by_draft={int(y): float(b[c["year"] == y].mean()) for y in D.DRAFTS})
            bins = np.minimum((p * 10).astype(int), 9)
            bins26 = np.minimum((p2 * 10).astype(int), 9)
            e["rel"] = [[i, int((bins == i).sum()), float(p[bins == i].mean()), float(c["y"][bins == i].mean())]
                        for i in range(10) if (bins == i).any()]
            e["rel26"] = [[i, int((bins26 == i).sum()), float(p2[bins26 == i].mean()), float(c26["y"][bins26 == i].mean())]
                          for i in range(10) if (bins26 == i).any()]
            if nm in MODELS:
                e["params"] = [float(v) for v in fit(nm, c)]
            S[h][nm] = e
            md.append(f"| {nm} | {e['brier']:.3f} | {e['diff']:+.3f} [{e['ci_drafts'][0]:+.3f}, {e['ci_drafts'][1]:+.3f}] | "
                      f"[{e['ci_players'][0]:+.3f}, {e['ci_players'][1]:+.3f}] | {ll:.3f} | {e['acc']:.1%} | {e['brier26']:.3f} | {e['acc26']:.1%} |")
        best = min(S[h][m]["brier"] for m in MODELS)
        rank = {"S2": 0, "S3": 1, "S4": 2}
        ok = [m for m in MODELS if S[h][m]["brier"] <= best + .002]
        ch = min(ok, key=lambda m: (rank[m[:2]], S[h][m]["brier"]))
        S[h]["chosen"] = ch
        md += ["", f"Chosen (simplest within 0.002 of the best): **{ch}**, parameters on all five drafts "
               + ", ".join(f"{v:.3f}" for v in S[h][ch]["params"]) + "; by draft "
               + ", ".join(f"{y} {v:.3f}" for y, v in S[h][ch]["by_draft"].items()), "",
               "| said | n | mean said | was gone | 2026 n | 2026 said | 2026 was gone |", "|---|---|---|---|---|---|---|"]
        r26 = {r[0]: r for r in S[h][ch]["rel26"]}
        for i, n, a, b in S[h][ch]["rel"]:
            t = r26.get(i)
            md.append(f"| {i*10}-{i*10+10}% | {n} | {a:.0%} | {b:.0%} | " + (f"{t[1]} | {t[2]:.0%} | {t[3]:.0%} |" if t else "0 | | |"))
        md.append("")
        pp = {}
        for p in POSITIONS:
            m, m2 = c["pos"] == p, c26["pos"] == p
            pp[p] = [float(P[ch][m].mean()), float(c["y"][m].mean()), float(((P[ch][m] - c["y"][m]) ** 2).mean()),
                     float(P26[ch][m2].mean()), float(c26["y"][m2].mean())]
        md += ["By position (said / was gone / Brier; 2026 said / gone): " + "; ".join(
            f"{p} {v[0]:.0%} / {v[1]:.0%} / {v[2]:.3f}; {v[3]:.0%} / {v[4]:.0%}" for p, v in pp.items()), ""]
        S[h]["by_pos"] = pp
    # the chosen kind refitted on FFC prices, for the simulated rooms
    kind = S["H"]["chosen"][:2] + "_ffc"
    c = cols([r for r in rows if r["h"] == "H"])
    S["policy_params"] = {"all": [float(v) for v in fit(kind, c)]}
    for y in D.DRAFTS:
        S["policy_params"][str(y)] = [float(v) for v in fit(kind, sub(c, c["year"] != y))]
    (OUT / "calibration.json").write_text(json.dumps(S, indent=1))
    (OUT / "calibration.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    print("off the 2026 board:", D.draft_2026()["off_board"])


if __name__ == "__main__":
    main()
