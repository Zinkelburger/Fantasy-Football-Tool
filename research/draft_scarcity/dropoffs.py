"""Part 1b: do predicted drop-offs match realised ones? Also the curve by
slot band and signal (b). Writes out/dropoffs.json and .md."""
import json

import numpy as np

import data as D
from calibrate import need_open
from signals import CURVE_MAX, POSITIONS, best_left, drop_offs, expect_best, horizons, p_gone, snake_team, value

T, R = 12, 16
OUT = D.HERE / "out"
RNG = np.random.default_rng(7)
GRADE = {"QB": 12, "RB": 30, "WR": 30, "TE": 12}


def slope(x, y):
    b, a = np.polyfit(x, y, 1)
    return float(b)


def boot(rows, f, key="year", n=2000):
    """f(rows as columns) with a bootstrap over seasons."""
    ys = sorted({r[key] for r in rows})
    by = {y: {k: np.array([r[k] for r in rows if r[key] == y]) for k in rows[0]} for y in ys}
    cat = lambda pick: {k: np.concatenate([by[y][k] for y in pick]) for k in rows[0]}
    full = f(cat(ys))
    bs = [f(cat([ys[i] for i in RNG.integers(0, len(ys), len(ys))])) for _ in range(n)]
    lo, hi = np.percentile(bs, [2.5, 97.5])
    return dict(est=float(full), lo=float(lo), hi=float(hi), n=len(rows), seasons=len(ys))


def real_rows():
    from simfl.data import norm_name
    cal = json.loads((OUT / "calibration.json").read_text())
    rows = []
    for y, d in D.drafts().items():
        pl, picks, f = d["players"], d["picks"], D.fits(y)
        params = cal["H"][cal["H"]["chosen"]]["params"]        # 2 numbers on 8,000 calls; same in every fold bar one step of the grid
        w = D.floors(f)
        board = sorted(pl, key=lambda k: (D.board_price(pl[k]), k))
        pr = {p: {k: i + 1 for i, k in enumerate([k for k in board if pl[k]["pos"] == p])} for p in POSITIONS}
        pts = {k: D.season_points(y).get(norm_name(k), 0.0) for k in pl}
        when = {k: i + 1 for i, (k, _) in enumerate(picks)}
        counts, mine = [{} for _ in range(T)], [[] for _ in range(T)]
        for N in range(1, T * R + 1):
            s = snake_team(N, T)
            F, _, H, kH = horizons(N, s, T, R)
            if H and kH:
                by = {p: [] for p in POSITIONS}
                for k in board:
                    if when.get(k, 999) >= N:
                        by[pl[k]["pos"]].append((k, D.board_price(pl[k]), D.room_price(pl[k])))
                roster = [(pl[k]["pos"], D.board_price(pl[k])) for k in mine[s - 1]]
                dr = drop_offs(by, N, H, roster, f, params, w)
                top = min((v[0] for v in by.values() if v), key=lambda t: t[1])[0]
                later = {n for n in range(N, H) if snake_team(n, T) == s}
                opp = [n for n in range(N + 1, H) if snake_team(n, T) != s]
                for p in POSITIONS:
                    if len(by[p]) < 2:
                        continue
                    # still there for me at H: undrafted, taken later, or taken by me on the way
                    left = [k for k, _, _ in by[p] if when.get(k, 999) >= H or when[k] in later]
                    A, B = by[p][0][0], left[0] if left else None
                    vB = value(f, p, D.board_price(pl[B])) if B else value(f, p, CURVE_MAX)
                    grade = sum(1 for k, _, _ in by[p] if pr[p][k] <= GRADE[p])
                    needers = len({snake_team(n, T) for n in opp if need_open(counts[snake_team(n, T) - 1], p)})
                    rows.append(dict(year=y, N=N, pos=p, pred=dr[p]["drop"], mine=dr[p]["mine_drop"],
                                     curve=value(f, p, D.board_price(pl[A])) - vB,
                                     real=pts[A] - (pts[B] if B else 0.0), top=float(A == top),
                                     short=float(needers - grade), grade=grade, needers=needers))
            k, kp = picks[N - 1]
            if kp in POSITIONS:
                counts[s - 1][kp] = counts[s - 1].get(kp, 0) + 1
                if k in pl:
                    mine[s - 1].append(k)
    return rows


def board_rows():
    """2014-2025, the room drafts exactly in ADP order."""
    rows = []
    for y in D.SEASONS:
        f, b = D.fits(y), D.adp_board(y)
        for gap in (12, 22):
            for i in range(0, min(168, len(b) - gap), 1):
                for p in POSITIONS:
                    now = next((t for t in b[i:] if t[1] == p), None)
                    later = next((t for t in b[i + gap:] if t[1] == p), None)
                    if now and later:
                        rows.append(dict(year=y, gap=gap, i=i, pos=p, real=now[3] - later[3],
                                         pred=value(f, p, now[2]) - value(f, p, later[2])))
    return rows


def main():
    rr, br = real_rows(), board_rows()
    S = {}
    sl = lambda y: (lambda c: slope(c["pred"], c[y]))
    S["i_curve_slope"] = boot(rr, sl("curve"))
    S["ii_points_slope"] = boot(rr, sl("real"))
    S["iii_board_slope"] = boot(br, sl("real"))
    means = lambda rows, k: {p: [round(float(np.mean([r[c] for r in rows if r["pos"] == p])), 1) for c in ("pred", k)] for p in POSITIONS}
    S["mean_pred_vs_curve"], S["mean_pred_vs_points"], S["mean_board"] = means(rr, "curve"), means(rr, "real"), means(br, "real")
    for p in POSITIONS:
        S[f"i_{p}"] = boot([r for r in rr if r["pos"] == p], sl("curve"), n=500)
        S[f"iii_{p}"] = boot([r for r in br if r["pos"] == p], sl("real"), n=500)
    S["i_rounds"] = {f"{a}-{b}": boot([r for r in rr if a <= (r["N"] + 11) // 12 <= b], sl("curve"), n=500) for a, b in ((1, 4), (5, 8), (9, 15))}
    # the position the signal ranks first against the board-order pick's position
    turns = {}
    for r in rr:
        turns.setdefault((r["year"], r["N"]), []).append(r)
    for key in ("pred", "mine"):
        t = []
        for (y, N), v in turns.items():
            a, b = max(v, key=lambda r: r[key]), max(v, key=lambda r: r["top"])
            if b["top"]:
                t.append(dict(year=y, d=a["real"] - b["real"], c=a["curve"] - b["curve"], diff=float(a is not b)))
        S[f"first_{key}_points"] = boot(t, lambda c: c["d"].mean())
        S[f"first_{key}_curve"] = boot(t, lambda c: c["c"].mean())
        S[f"first_{key}_differs"] = float(np.mean([x["diff"] for x in t]))

    def partial(c):
        X = np.stack([np.ones(len(c["pred"])), c["pred"], c["short"]], 1)
        return np.linalg.lstsq(X, c["real"], rcond=None)[0][2]
    S["b_short_on_points"] = boot(rr, partial)
    S["b_short_on_curve"] = boot(rr, lambda c: np.linalg.lstsq(np.stack([np.ones(len(c["pred"])), c["pred"], c["short"]], 1), c["curve"], rcond=None)[0][2])
    # the curve itself, season left out
    band = {}
    for p in POSITIONS:
        for lo, hi in ((1, 24), (25, 48), (49, 96), (97, 144), (145, 200)):
            z = [(value(D.fits(y), p, a), v, y) for y in D.SEASONS for _, q, a, v in D.adp_board(y) if q == p and lo <= a < hi + 1]
            if z:
                band[f"{p} {lo}-{hi}"] = [len(z), round(float(np.mean([t[0] for t in z])), 1), round(float(np.mean([t[1] for t in z])), 1)]
    S["curve_bands"] = band
    S["fits_all"] = {p: [round(v, 2) for v in D.fits()[p]] for p in POSITIONS}
    S["floors"] = {p: round(v, 1) for p, v in D.floors(D.fits()).items()}
    (OUT / "dropoffs.json").write_text(json.dumps(S, indent=1))
    g = lambda e: f"{e['est']:+.2f} [{e['lo']:+.2f}, {e['hi']:+.2f}] (n={e['n']}, {e['seasons']} seasons)"
    md = ["# Part 1b: drop-offs (generated by dropoffs.py)", "", "Bootstrap over seasons.", ""]
    md += [f"- {k}: " + (g(v) if isinstance(v, dict) and "est" in v else json.dumps(v)) for k, v in S.items() if k not in ("curve_bands", "i_rounds")]
    md += [f"- i_rounds {k}: {g(v)}" for k, v in S["i_rounds"].items()]
    md += ["", "| position, slots | players | curve (season left out) | actual mean points |", "|---|---|---|---|"] + [f"| {k} | {a} | {b} | {c} |" for k, (a, b, c) in band.items()]
    (OUT / "dropoffs.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
