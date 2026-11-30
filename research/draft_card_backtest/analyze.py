"""Analysis of the gate backtest, exactly as PREREGISTRATION.md fixes it.

  .venv-league-sim/bin/python research/draft_card_backtest/analyze.py

Reads results/<room>/<year>/*.jsonl, writes out/summary.json (every
contrast, every room, every metric) and out/report.md (tables + the
mechanical verdict). VERDICT.md is written from report.md.
"""
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "engine" / "league-sim"))
from arms import ALL, ARMS, GATE_CLASS, GATE_NAMES  # noqa: E402
from rooms import DECISION_ROOMS, ROOM_YEARS        # noqa: E402

RES = HERE / "results"
OUT = HERE / "out"
METRICS = {"ap": ("all-play x1000", 1000.0), "title": ("titles, pp", 100.0),
           "wins": ("wins", 1.0), "pf": ("points for", 1.0)}
CLEAN, TUNED = range(2014, 2020), range(2020, 2026)


def load(res=RES):
    frames = []
    for room in ROOM_YEARS:
        for f in sorted((res / room).glob("*/*.jsonl")) if (res / room).exists() else []:
            d = pd.read_json(f, lines=True)
            d["room"] = room
            d["year"] = int(f.parent.name)
            frames.append(d)
    if not frames:
        raise SystemExit("no results yet")
    return pd.concat(frames, ignore_index=True)


# Student-t 0.975 quantiles by degrees of freedom (no scipy in the venv).
T975 = {1: 12.706205, 2: 4.302653, 3: 3.182446, 4: 2.776445, 5: 2.570582, 6: 2.446912,
        7: 2.364624, 8: 2.306004, 9: 2.262157, 10: 2.228139, 11: 2.200985, 12: 2.178813,
        13: 2.160369, 14: 2.144787, 15: 2.131450, 16: 2.119905, 17: 2.109816, 18: 2.100922,
        19: 2.093024, 20: 2.085963}


def t_interval(x):
    x = np.asarray(x, float)
    n = len(x)
    m = float(x.mean())
    if n < 2:
        return m, float("nan"), float("nan")
    se = float(x.std(ddof=1)) / math.sqrt(n)
    h = T975.get(n - 1, 1.96) * se
    return m, m - h, m + h


def _betacf(a, b, x):
    """Continued fraction for the regularized incomplete beta (Lentz)."""
    tiny, qab, qap, qam = 1e-300, a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        de = d * c
        h *= de
        if abs(de - 1.0) < 1e-12:
            break
    return h


def _ibeta(a, b, x):
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lb = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lb) * _betacf(a, b, x) / a
    return 1.0 - math.exp(lb) * _betacf(b, a, 1 - x) / b


def t_p_two_sided(t, df):
    """Two-sided p of a Student t statistic (no scipy in the venv)."""
    if not math.isfinite(t):
        return 0.0
    return _ibeta(df / 2.0, 0.5, df / (df + t * t))


def t_p(x):
    """Two-sided one-sample t-test p for mean(x) = 0; nan if x is constant."""
    x = np.asarray(x, float)
    n = len(x)
    sd = x.std(ddof=1) if n > 1 else 0.0
    if n < 2 or sd == 0:
        return float("nan")
    return t_p_two_sided(x.mean() / (sd / math.sqrt(n)), n - 1)


def holm(pvals):
    """Holm step-down adjusted p-values (dict key -> p), nan left out."""
    items = sorted(((p, k) for k, p in pvals.items() if p == p), key=lambda t: t[0])
    m, out, run = len(items), {}, 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def loso(season_means):
    """Leave-one-season-out: for each dropped season, the t interval of the
    rest. Returns (n intervals still excluding zero with the same sign,
    n, min mean, max mean)."""
    sm = dict(season_means)
    full = t_interval(list(sm.values()))
    sign = 1 if full[1] > 0 else -1 if full[2] < 0 else 0
    keep, means = 0, []
    for y in sm:
        m, lo, hi = t_interval([v for k, v in sm.items() if k != y])
        means.append(m)
        keep += (sign > 0 and lo > 0) or (sign < 0 and hi < 0)
    return keep, len(sm), min(means), max(means)


def sign_flip_p(x):
    """Exact two-sided randomization p for mean(x) = 0 over all 2^n sign
    patterns (n <= 16)."""
    x = np.asarray(x, float)
    n = len(x)
    if n == 0 or n > 16:
        return float("nan")
    obs = abs(x.mean())
    signs = np.array(list(itertools.product((1, -1), repeat=n)))
    means = np.abs((signs * x).mean(axis=1))
    return float((means >= obs - 1e-12).mean())


def paired(df, room, a, b, metric):
    """Per-sim paired difference a - b in one room: DataFrame(year, i, seat, d)."""
    s = df[(df.room == room) & (df.arm.isin([a, b]))]
    w = s.pivot_table(index=["year", "i", "seat"], columns="arm", values=metric, aggfunc="first")
    if a not in w or b not in w:
        return None
    w = w.dropna(subset=[a, b])
    return pd.DataFrame({"d": (w[a] - w[b]) * METRICS[metric][1]}).reset_index()


def contrast(df, room, a, b, metric):
    p = paired(df, room, a, b, metric)
    if p is None or p.empty:
        return None
    seasons = p.groupby("year").d.agg(["mean", "std", "count"])
    out = {"a": a, "b": b, "room": room, "metric": metric, "n_seasons": int(len(seasons)),
           "n_sims": int(len(p))}
    if len(seasons) >= 2:
        m, lo, hi = t_interval(seasons["mean"])
        out.update(mean=m, lo=lo, hi=hi, method="t over seasons",
                   won=int((seasons["mean"] > 0).sum()), lost=int((seasons["mean"] < 0).sum()),
                   p_signflip=sign_flip_p(seasons["mean"]),
                   season_means={int(y): float(v) for y, v in seasons["mean"].items()})
        # simulation noise vs season-to-season spread
        within_se = float(np.sqrt(np.mean((seasons["std"] ** 2) / seasons["count"])))
        between_sd = float(seasons["mean"].std(ddof=1))
        out.update(within_se=within_se, between_sd=between_sd)
        for tag, yrs in (("clean", CLEAN), ("tuned", TUNED)):
            sm = seasons["mean"][[y for y in seasons.index if y in yrs]]
            if len(sm) >= 2:
                mm, l2, h2 = t_interval(sm)
                out[tag] = {"mean": mm, "lo": l2, "hi": h2, "n": int(len(sm)),
                            "won": int((sm > 0).sum())}
    else:
        # one season: seat-clustered t (12 clusters)
        seat = p.groupby("seat").d.mean()
        m, lo, hi = t_interval(seat)
        out.update(mean=m, lo=lo, hi=hi, method="one season, t over 12 seat clusters",
                   season_means={int(y): float(v) for y, v in seasons["mean"].items()})
    # how often the two arms drafted differently
    s = df[(df.room == room) & (df.arm.isin([a, b]))].pivot_table(
        index=["year", "i"], columns="arm", values="draft", aggfunc="first")
    if a in s and b in s:
        out["differs"] = float((s[a] != s[b]).mean())
    return out


def sgn(c):
    if c is None or c.get("lo") is None or (isinstance(c.get("lo"), float) and math.isnan(c["lo"])):
        return "?"
    return "+" if c["lo"] > 0 else "-" if c["hi"] < 0 else "0"


def fmt(c, d=1):
    if c is None:
        return "n/a"
    if c.get("lo") is None or math.isnan(c.get("lo", float("nan"))):
        return f"{c['mean']:+.{d}f}"
    return f"{c['mean']:+.{d}f} [{c['lo']:+.{d}f}, {c['hi']:+.{d}f}]"


def verdict(prim, inter, titles, cls):
    """PREREGISTRATION.md decision rule. prim/inter/titles: {room: contrast}."""
    dec = [r for r in DECISION_ROOMS if prim.get(r)]
    ps = {r: sgn(prim[r]) for r in dec}
    if any(v == "-" for v in ps.values()):
        return "do not ship" if cls == "strategy" else (
            "costs points; ship only because the lineup needs it" if cls == "legality" else "do not ship")
    # rule 5: primary and interaction point opposite ways, one of them
    # wholly outside zero
    conflict = False
    for r in dec:
        i = inter.get(r)
        if not i:
            continue
        opposite = (prim[r]["mean"] > 0) != (i["mean"] > 0)
        if opposite and (ps[r] in "+-" or sgn(i) in "+-"):
            conflict = True
    title_bad = any(sgn(titles.get(r)) == "-" for r in dec)
    if cls in ("legality", "safety"):
        return "ship (" + cls + ")"
    if any(v == "+" for v in ps.values()) and not conflict and not title_bad:
        return "ship (evidence)"
    return "cannot tell (off)"


def robustness_section(S, V, df):
    """Multiplicity (Holm over every primary contrast in the decision
    rooms), leave-one-season-out for intervals that exclude zero, and how
    much the rooms share their seasons."""
    pv, rows = {}, {}
    for g, v in V.items():
        for r in DECISION_ROOMS:
            c = v["primary"].get(r)
            if not c or "season_means" not in c:
                continue
            p = t_p(list(c["season_means"].values()))
            c["p_t"] = p
            pv[(g, r)] = p
            rows[(g, r)] = c
    adj = holm(pv)
    out = ["## Multiplicity and robustness (primary contrasts, decision rooms)", "",
           f"Family: {len(adj)} primary contrasts with a defined p (gate alone − plain, all-play, "
           f"decision rooms; contrasts that are identically zero have no p). Under the null about "
           f"{0.025 * len(adj):.1f} intervals would sit wholly above zero by chance. Holm adjusts the "
           "two-sided t p-values over the whole family.", "",
           "| Gate | Room | mean [95% t] | raw p | Holm p | LOSO: drops still excluding 0 | LOSO mean range |",
           "|---|---|---|---|---|---|---|"]
    S["holm"] = {}
    for (g, r), c in sorted(rows.items(), key=lambda kv: pv[kv[0]] if pv[kv[0]] == pv[kv[0]] else 9):
        lo_note = "-"
        if c["lo"] > 0 or c["hi"] < 0:
            k, n, mn, mx = loso(c["season_means"])
            lo_note = f"{k}/{n}"
            rng = f"{mn:+.1f} to {mx:+.1f}"
        else:
            rng = "-"
        pr = pv[(g, r)]
        ha = adj.get((g, r), float("nan"))
        S["holm"][f"{g}|{r}"] = {"p": pr, "holm": ha, "loso": lo_note}
        out.append(f"| {g} | {r} | {fmt(c)} | {pr:.3f} | {ha:.3f} | {lo_note} | {rng} |"
                   if pr == pr else f"| {g} | {r} | {fmt(c)} | n/a | n/a | {lo_note} | {rng} |")
    surv = [f"{g} ({r})" for (g, r), a in adj.items() if a < 0.05]
    out += ["", "Surviving Holm at 0.05: " + (", ".join(surv) if surv else "none") + ".", ""]
    S["holm_survivors"] = surv
    # rooms share seasons: correlation of season means across rooms
    pairs = {("family", "sharp"): [], ("family", "league"): [], ("sharp", "league"): []}
    for g, v in V.items():
        pm = v["primary"]
        for (a, b) in pairs:
            if pm.get(a) and pm.get(b) and "season_means" in pm[a] and "season_means" in pm[b]:
                for y in set(pm[a]["season_means"]) & set(pm[b]["season_means"]):
                    pairs[(a, b)].append((pm[a]["season_means"][y], pm[b]["season_means"][y]))
    out += ["Rooms share their seasons: correlation of per-season gate effects across rooms "
            "(all primary contrasts pooled):", ""]
    S["room_corr"] = {}
    for (a, b), xs in pairs.items():
        if len(xs) > 3:
            x, y = np.array(xs).T
            rr = float(np.corrcoef(x, y)[0, 1]) if x.std() and y.std() else float("nan")
            S["room_corr"][f"{a}-{b}"] = rr
            out.append(f"- {a} vs {b}: r = {rr:.2f} over {len(xs)} gate-seasons")
    out.append("")
    return out


def board_verdict(cs):
    """PREREGISTRATION.md change 2: switch only if wholly above zero in one
    room and wholly below in none."""
    sg = [sgn(c) for c in cs.values() if c]
    if "-" in sg:
        return "do not switch"
    if "+" in sg:
        return "switch"
    return "cannot tell (keep FFC)"


def board_section(S):
    res = HERE / "results_board"
    if not res.exists() or not any(res.glob("*/*/*.jsonl")):
        return ["## Board price (addition 2): no results yet", ""]
    df = load(res)
    rooms = [r for r in ("family", "sharp", "league") if (df.room == r).any()]
    n = {r: df[df.room == r].year.nunique() for r in rooms}
    out = ["## Board price: FFC vs ESPN vs mean(FFC, ESPN), 2020-2025 (addition 2)", "",
           "Seasons per room: " + ", ".join(f"{r} {n[r]}" for r in rooms) +
           ". t intervals over seasons (5 df at n = 6). All seasons are in the tuned window.", "",
           "| Contrast | " + " | ".join(rooms) + " | titles pp | verdict |", "|---|" + "---|" * len(rooms) + "---|---|"]
    S["board"] = {}
    for a, b in (("bd_espn", "bd_ffc"), ("bd_mean", "bd_ffc"), ("bd_mean", "bd_espn"),
                 ("bdS_espn", "bdS_ffc"), ("bdS_mean", "bdS_ffc"),
                 ("bd_ffc", "plain"), ("bdS_ffc", "shipped"), ("bdS_ffc", "bd_ffc")):
        cs = {r: contrast(df, r, a, b, "ap") for r in rooms}
        ts = {r: contrast(df, r, a, b, "title") for r in rooms}
        v = board_verdict(cs) if b in ("bd_ffc", "bdS_ffc") and a.endswith(("espn", "mean")) else "context"
        S["board"][f"{a}-{b}"] = {"ap": cs, "title": ts, "verdict": v}
        S["contrasts"] += [c for c in cs.values() if c]
        out.append(f"| {a} − {b} | " + " | ".join(
            fmt(cs[r]) + (f" ({cs[r]['differs']:.0%})" if cs[r] and "differs" in cs[r] else "") for r in rooms) +
            " | " + "; ".join(f"{r} {fmt(ts[r])}" for r in rooms if ts[r]) + f" | {v} |")
    out.append("")
    return out


def rec_section(S, main_df):
    """The VERDICT's recommended switch set (fill + caps + unpriced), run
    after the results into results_partial/ with plain and shipped repeated;
    also checks the rerun reproduces the main run's sims exactly."""
    res = HERE / "results_partial"
    if not res.exists() or not any(res.glob("*/*/*.jsonl")):
        return []
    df = load(res)
    rooms = [r for r in ("family", "sharp", "league") if (df.room == r).any()]
    out = ["## Recommended set (fill + caps + unpriced), run after the results", "",
           "| Contrast | " + " | ".join(rooms) + " | titles pp | wins |", "|---|" + "---|" * len(rooms) + "---|---|"]
    for a, b in (("rec_FCU", "plain"), ("rec_FCU", "shipped"), ("rec_FCU", "only_F")):
        cs = {r: contrast(df, r, a, b, "ap") for r in rooms}
        ts = {r: contrast(df, r, a, b, "title") for r in rooms}
        ws = {r: contrast(df, r, a, b, "wins") for r in rooms}
        S.setdefault("recommended", {})[f"{a}-{b}"] = {"ap": cs, "title": ts, "wins": ws}
        out.append(f"| {a} − {b} | " + " | ".join(fmt(cs[r]) for r in rooms) + " | " +
                   "; ".join(f"{r} {fmt(ts[r])}" for r in rooms if ts[r]) + " | " +
                   "; ".join(f"{r} {fmt(ws[r], 2)}" for r in rooms if ws[r]) + " |")
    key = ["room", "year", "i", "arm"]
    m = main_df[main_df.arm.isin(["plain", "shipped", "only_F"])].set_index(key)[["ap", "draft"]]
    r = df[df.arm.isin(["plain", "shipped", "only_F"])].set_index(key)[["ap", "draft"]]
    j = m.join(r, rsuffix="_rerun", how="inner")
    same = int(((j.ap == j.ap_rerun) & (j.draft == j.draft_rerun)).sum())
    out += ["", f"Reproducibility: {same} of {len(j)} plain/shipped/only_F sims identical to the main run.", ""]
    S["rerun_identical"] = [same, int(len(j))]
    return out


def main():
    df = load()
    OUT.mkdir(exist_ok=True)
    rooms = [r for r in ROOM_YEARS if (df.room == r).any()]
    S = {"rooms": {}, "contrasts": []}
    for r in rooms:
        d = df[df.room == r]
        S["rooms"][r] = {"years": sorted(int(y) for y in d.year.unique()),
                         "sims_per_season": int(d[d.arm == "plain"].groupby("year").size().median())}

    def C(a, b, metric="ap", room=None):
        res = {}
        for r in ([room] if room else rooms):
            c = contrast(df, r, a, b, metric)
            if c:
                res[r] = c
                S["contrasts"].append(c)
        return res

    arms = [a for a in ARMS if (df.arm == a).any()]
    gates = list(ALL) + ["BQ", "BT"]
    gname = dict(GATE_NAMES, BQ="no backup QB first (QB switch alone)", BT="no backup TE first (TE switch alone)")
    gclass = dict(GATE_CLASS, BQ="strategy", BT="strategy")
    lines = ["# Gate backtest report (generated by analyze.py)", ""]
    lines.append("Rooms: " + ", ".join(f"{r} {S['rooms'][r]['years'][0]}-{S['rooms'][r]['years'][-1]} "
                                       f"({S['rooms'][r]['sims_per_season']} sims/season)" for r in rooms))
    lines.append("")
    lines.append("Intervals: 95% Student-t over season means (decision rooms); one-season rooms: t over "
                 "12 seat clusters. All-play x1000 unless marked. `differs` = share of sims where the two "
                 "arms' drafts differ.")
    lines.append("")

    # ---- verdict table
    V = {}
    lines += ["## Verdict (mechanical, PREREGISTRATION.md rule)", "",
              "| Gate | Class | " + " | ".join(f"{r}: only − plain" for r in rooms) + " | interaction (all − all_minus) in decision rooms | titles pp (decision rooms) | verdict |",
              "|---|---|" + "---|" * len(rooms) + "---|---|---|"]
    for g in gates:
        a = f"only_{g}"
        if a not in arms:
            continue
        prim = C(a, "plain")
        tit = C(a, "plain", "title")
        inter = {}
        if g in ALL and f"all_minus_{g}" in arms:
            inter = C("all", f"all_minus_{g}")
        elif g in ("BQ", "BT") and "all_minus_B" in arms:
            alt = "all_BQ_only" if g == "BQ" else "all_BT_only"
            if alt in arms:
                inter = C(alt, "all_minus_B")
        v = verdict(prim, inter, tit, gclass[g])
        V[g] = {"verdict": v, "class": gclass[g], "primary": prim, "interaction": inter, "titles": tit}
        cells = [f"{fmt(prim.get(r))}{' ('+format(prim[r]['differs'],'.0%')+' differ)' if prim.get(r) and 'differs' in prim[r] else ''}" for r in rooms]
        ic = "; ".join(f"{r} {fmt(inter.get(r))}" for r in DECISION_ROOMS if inter.get(r))
        tc = "; ".join(f"{r} {fmt(tit.get(r))}" for r in DECISION_ROOMS if tit.get(r))
        lines.append(f"| {g}: {gname[g]} | {gclass[g]} | " + " | ".join(cells) + f" | {ic} | {tc} | **{v}** |")
    lines.append("")

    # ---- headline arms vs plain
    lines += ["## Every arm against plain board order (all-play x1000)", "",
              "| Arm | " + " | ".join(rooms) + " |", "|---|" + "---|" * len(rooms)]
    for a in arms:
        if a == "plain":
            continue
        res = C(a, "plain")
        lines.append(f"| {a} | " + " | ".join(
            fmt(res.get(r)) + (f" ({res[r]['differs']:.0%})" if res.get(r) and "differs" in res[r] else "")
            for r in rooms) + " |")
    lines.append("")
    lines += ["## Titles (pp) and wins against plain", "",
              "| Arm | " + " | ".join(f"{r} titles" for r in rooms) + " | " + " | ".join(f"{r} wins" for r in DECISION_ROOMS if r in rooms) + " |",
              "|---|" + "---|" * (len(rooms) + len([r for r in DECISION_ROOMS if r in rooms]))]
    for a in arms:
        if a == "plain":
            continue
        t = C(a, "plain", "title")
        w = C(a, "plain", "wins")
        lines.append(f"| {a} | " + " | ".join(fmt(t.get(r)) for r in rooms) + " | " +
                     " | ".join(fmt(w.get(r), 2) for r in DECISION_ROOMS if r in rooms) + " |")
    lines.append("")

    # ---- windows
    lines += ["## Clean 2014-19 vs tuned 2020-25 (all-play x1000, family and sharp)", "",
              "| Arm − plain | family 2014-19 | family 2020-25 | sharp 2014-19 | sharp 2020-25 |", "|---|---|---|---|---|"]
    for a in ["shipped", "all", "old_bpa"] + [f"only_{g}" for g in gates]:
        if a not in arms:
            continue
        cells = []
        for r in ("family", "sharp"):
            c = contrast(df, r, a, "plain", "ap") if r in rooms else None
            for tag in ("clean", "tuned"):
                x = (c or {}).get(tag)
                cells.append(f"{x['mean']:+.1f} [{x['lo']:+.1f}, {x['hi']:+.1f}] ({x['won']}/{x['n']})" if x else "n/a")
        lines.append(f"| {a} | " + " | ".join(cells) + " |")
    lines.append("")

    # ---- parameter sweeps vs the shipped value (inside `all`)
    lines += ["## Parameters inside `all` (alternative − all, all-play x1000; titles pp)", "",
              "| Alternative | " + " | ".join(rooms) + " | titles (decision rooms) |", "|---|" + "---|" * len(rooms) + "---|"]
    alts = [a for a in arms if a.startswith(("all_qfloor", "all_qdead", "all_B_", "all_F_", "all_K_", "all_tdead", "all_BQ", "all_BT"))]
    alts += [a for a in ("all_minus_Q", "all_minus_D", "all_minus_B", "all_minus_F") if a in arms]
    for a in alts:
        res = C(a, "all")
        t = C(a, "all", "title")
        lines.append(f"| {a} | " + " | ".join(fmt(res.get(r)) for r in rooms) + " | " +
                     "; ".join(f"{r} {fmt(t.get(r))}" for r in DECISION_ROOMS if t.get(r)) + " |")
    lines.append("")

    # ---- simulation noise
    lines += ["## Simulation noise against season-to-season spread (shipped − plain, all-play x1000)", "",
              "| Room | sims/season | within-season SE of a season mean | between-season SD | noise share of season variance |",
              "|---|---|---|---|---|"]
    for r in rooms:
        c = contrast(df, r, "shipped", "plain", "ap")
        if c and "within_se" in c:
            share = c["within_se"] ** 2 / max(c["between_sd"] ** 2, 1e-9)
            lines.append(f"| {r} | {S['rooms'][r]['sims_per_season']} | {c['within_se']:.2f} | {c['between_sd']:.2f} | {share:.0%} |")
    lines.append("")

    # ---- draft shape
    lines += ["## What each arm drafts (family room, all seasons)", "",
              "| Arm | first QB round | QBs | first TE round | TEs | K drafted | D/ST drafted | week-1 empty slots |",
              "|---|---|---|---|---|---|---|---|"]
    fam = df[df.room == ("family" if "family" in rooms else rooms[0])]
    for a in arms:
        d = fam[fam.arm == a]
        if d.empty:
            continue
        nq = d.seq.str.count("Q").mean()
        nt = d.seq.str.count("T").mean()
        lines.append(f"| {a} | {d.qb1[d.qb1 < 99].mean():.1f} | {nq:.2f} | {d.te1[d.te1 < 99].mean():.1f} | {nt:.2f} | "
                     f"{(d.k1 < 99).mean():.0%} | {(d.d1 < 99).mean():.0%} | {d.h1.mean():.2f} |")
    lines.append("")
    S["verdict"] = {g: {"verdict": v["verdict"], "class": v["class"]} for g, v in V.items()}
    lines += robustness_section(S, V, df)
    lines += board_section(S)
    lines += rec_section(S, df)
    (OUT / "summary.json").write_text(json.dumps(S, indent=1, default=float))
    (OUT / "report.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
