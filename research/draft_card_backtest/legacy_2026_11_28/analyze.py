"""Paired comparison of backtest arms. Seasons are the independent unit:
every interval is a percentile bootstrap over seasons (resample the 12
season means with replacement, 10,000 draws, fixed RNG seed 1).

  .venv-league-sim/bin/python research/draft_card_backtest/analyze.py > research/draft_card_backtest/out/report.txt
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE / "results"
OUT = HERE / "out"
METRICS = [("ap", 1000, "all-play x1000"), ("pf", 1, "PF (season pts)"),
           ("opt", 1, "drafted-roster optimal pts"), ("po", 100, "playoff %"),
           ("title", 100, "title %")]
B = 10000


def load():
    rows = []
    for f in sorted(RES.glob("*.jsonl")):
        rows += [json.loads(x) for x in f.read_text().splitlines() if x]
    return pd.DataFrame(rows)


def boot(per_year: pd.Series, rng):
    v = per_year.to_numpy()
    if len(v) == 0:
        return np.nan, np.nan, np.nan
    idx = rng.integers(0, len(v), size=(B, len(v)))
    m = v[idx].mean(axis=1)
    return v.mean(), np.percentile(m, 2.5), np.percentile(m, 97.5)


def paired(df, arm, base, years=None, seat=None, metric="ap", scale=1000):
    a = df[df.arm == arm]
    b = df[df.arm == base]
    if years is not None:
        a, b = a[a.year.isin(years)], b[b.year.isin(years)]
    if seat is not None:
        a, b = a[a.seat == seat], b[b.seat == seat]
    m = a.merge(b, on=["year", "i"], suffixes=("", "_b"))
    if m.empty:
        return None
    m["d"] = (m[metric] - m[metric + "_b"]) * scale
    py = m.groupby("year").d.mean()
    rng = np.random.default_rng(1)
    mean, lo, hi = boot(py, rng)
    se_sim = m.d.std(ddof=1) / np.sqrt(len(m))
    return dict(mean=mean, lo=lo, hi=hi, won=int((py > 0).sum()), lost=int((py < 0).sum()),
                n_years=len(py), n=len(m), se_sim=se_sim, per_year=py.round(2).to_dict())


def level(df, arm, metric, scale, years=None, seat=None):
    a = df[df.arm == arm]
    if years is not None:
        a = a[a.year.isin(years)]
    if seat is not None:
        a = a[a.seat == seat]
    py = a.groupby("year")[metric].mean() * scale
    return boot(py, np.random.default_rng(1))


def fmt(r, prec=1):
    if r is None:
        return "n/a"
    return (f"{r['mean']:+.{prec}f} [{r['lo']:+.{prec}f}, {r['hi']:+.{prec}f}] "
            f"won {r['won']}/{r['n_years']}")


ALLY = list(range(2014, 2026))
OOS = list(range(2014, 2020))
INS = list(range(2020, 2026))
MARKY = list(range(2018, 2026))


def section(title):
    print("\n" + "=" * 78 + "\n" + title + "\n" + "=" * 78)


def main():
    df = load()
    arms = sorted(df.arm.unique())
    summary = {}
    section("N per arm (sims) and seasons")
    for a in arms:
        d = df[df.arm == a]
        print(f"  {a:14s} n={len(d):6d} seasons={d.year.nunique()} per-season={len(d)//max(d.year.nunique(),1)}")

    main_arms = [a for a in ("bpa", "current", "current_web", "card", "card_web") if a in arms]
    section("1. LEVELS, pooled 2014-2025 (bootstrap over seasons) and slot 11")
    for seat, lab in ((None, "all slots"), (11, "slot 11")):
        print(f"\n-- {lab}")
        print(f"  {'arm':12s} " + "  ".join(f"{m[2]:>30s}" for m in METRICS))
        for a in main_arms:
            cells = []
            for m, s, _ in METRICS:
                v, lo, hi = level(df, a, m, s, seat=seat)
                cells.append(f"{v:8.1f} [{lo:7.1f},{hi:7.1f}]")
            print(f"  {a:12s} " + "  ".join(f"{c:>30s}" for c in cells))

    section("2. PAIRED DIFFERENCES (row minus column arm), mean [95% season-bootstrap] seasons won")
    pairs = [("current", "bpa"), ("card", "bpa"), ("card", "current"),
             ("current_web", "bpa"), ("card_web", "bpa"), ("card_web", "current_web")]
    for yrs, ylab in ((ALLY, "2014-2025 (12 seasons)"), (OOS, "2014-2019 (out-of-sample for findings & fits)"),
                      (INS, "2020-2025 (seasons the findings were built on)")):
        for seat, slab in ((None, "all slots"), (11, "slot 11")):
            print(f"\n-- {ylab}, {slab}")
            for a, b in pairs:
                if a not in arms or b not in arms:
                    continue
                line = []
                for m, s, _ in METRICS:
                    r = paired(df, a, b, yrs, seat, m, s)
                    line.append(f"{m}: {fmt(r)}")
                    summary[f"{a}-{b}|{ylab[:9]}|{slab}|{m}"] = r
                print(f"  {a:>11s} - {b:<11s} " + " | ".join(line))

    section("2b. per-season all-play x1000 differences (all slots)")
    for a, b in pairs[:3]:
        if a in arms and b in arms:
            r = paired(df, a, b, ALLY, None, "ap", 1000)
            print(f"  {a} - {b}: " + ", ".join(f"{y}:{v:+.1f}" for y, v in r["per_year"].items()))
            print(f"      sim-level se of pooled mean: {r['se_sim']:.2f}")

    section("3. POSITIONAL TIMING produced (means over all sims)")
    tcols = ["qb1", "te1", "rb8", "wr8", "nqb", "nte", "val"]
    show = [a for a in arms if not a.startswith("g_")]
    print(f"  {'arm':14s} " + " ".join(f"{c:>6s}" for c in tcols) + "   (val = mean pick-ADP; + = got value)")
    for a in show:
        d = df[df.arm == a]
        print(f"  {a:14s} " + " ".join(f"{d[c].mean():6.2f}" for c in tcols))
    print("\n  first-QB round distribution (share of drafts)")
    for a in [x for x in ("bpa", "current", "card", "card_noT", "lq_bpa", "lq_card", "lq_card_noT") if x in arms]:
        d = df[df.arm == a].qb1.clip(upper=13)
        vc = d.value_counts(normalize=True).sort_index()
        print(f"  {a:14s} " + " ".join(f"r{int(k)}:{v*100:4.1f}" for k, v in vc.items()))
    print("\n  first-TE round distribution")
    for a in [x for x in ("bpa", "bpa_tegate", "current", "card", "card_noTE") if x in arms]:
        d = df[df.arm == a].te1.clip(upper=13)
        vc = d.value_counts(normalize=True).sort_index()
        print(f"  {a:14s} " + " ".join(f"r{int(k)}:{v*100:4.1f}" for k, v in vc.items()))

    section("4. ABLATIONS: card minus ablated arm (positive = the term HELPS), all-play x1000 / PF / opt / title%")
    abl = {"QB timing T": "card_noT", "TE dead zone": "card_noTE", "marks M": "card_noM",
           "handcuff H": "card_noH", "wait cost W": "card_noW", "K forcing": "card_noK",
           "value V": "card_noV", "T+TE+M+H together": "card_bare"}
    for lab, ab in abl.items():
        if ab not in arms:
            continue
        yrs = MARKY if ab == "card_noM" else ALLY
        res = {m: paired(df, "card", ab, yrs, None, m, s) for m, s, _ in METRICS}
        same = (df[df.arm == "card"].set_index(["year", "i"]).seq
                == df[df.arm == ab].set_index(["year", "i"]).seq).mean()
        print(f"  {lab:20s} ap {fmt(res['ap'])} | pf {fmt(res['pf'])} | opt {fmt(res['opt'])} | "
              f"title {fmt(res['title'])} | identical drafts(pos seq) {same*100:.0f}%"
              + ("  [2018-25 only]" if ab == "card_noM" else ""))
    if "bpa_tegate" in arms:
        res = {m: paired(df, "bpa_tegate", "bpa", ALLY, None, m, s) for m, s, _ in METRICS}
        print(f"  {'BPA+TE gate - BPA':20s} ap {fmt(res['ap'])} | pf {fmt(res['pf'])} | opt {fmt(res['opt'])} | title {fmt(res['title'])}")
        for yrs, lab in ((OOS, "2014-19"), (INS, "2020-25")):
            r = paired(df, "bpa_tegate", "bpa", yrs, None, "ap", 1000)
            print(f"      {lab}: ap {fmt(r)}")

    section("5. SENSITIVITY: grid arm minus default card (all-play x1000, PF, title%), 2014-2025")
    for a in [x for x in arms if x.startswith("g_")]:
        yrs = MARKY if a.startswith("g_m_") else ALLY
        r1 = paired(df, a, "card", yrs, None, "ap", 1000)
        r2 = paired(df, a, "card", yrs, None, "pf", 1)
        r3 = paired(df, a, "card", yrs, None, "title", 100)
        r4 = paired(df, a, "bpa", yrs, None, "ap", 1000)
        print(f"  {a:12s} vs card: ap {fmt(r1)} | pf {fmt(r2)} | title {fmt(r3)} || vs bpa ap {fmt(r4)}")

    section("6. ROOMS: late-QB room (bots let QBs slide) and sharp room (ADP bots)")
    for pre in ("lq_", "sh_"):
        base = pre + "bpa"
        for a in [x for x in arms if x.startswith(pre) and x != base]:
            res = {m: paired(df, a, base, ALLY, None, m, s) for m, s, _ in METRICS}
            print(f"  {a:14s} - {base}: ap {fmt(res['ap'])} | pf {fmt(res['pf'])} | title {fmt(res['title'])}")
        if pre == "lq_":
            for a, b in (("lq_card", "lq_card_noT"), ("lq_card_qbx2", "lq_card"), ("lq_qb_r5", "lq_qb_r10"), ("lq_card", "lq_current")):
                if a in arms and b in arms:
                    res = {m: paired(df, a, b, ALLY, None, m, s) for m, s, _ in METRICS}
                    print(f"  {a:14s} - {b}: ap {fmt(res['ap'])} | pf {fmt(res['pf'])} | title {fmt(res['title'])}")
        if pre == "sh_":
            if "sh_card" in arms and "sh_current" in arms:
                res = {m: paired(df, "sh_card", "sh_current", ALLY, None, m, s) for m, s, _ in METRICS}
                print(f"  sh_card - sh_current: ap {fmt(res['ap'])} | pf {fmt(res['pf'])} | title {fmt(res['title'])}")

    section("7. CONTEXT ARMS: simfl's own pick_value drafter; rules with no QB before round 4")
    for a, b in (("x_pick_value", "bpa"), ("x_card_qb4", "card"), ("x_card_qb4", "bpa"),
                 ("x_current_qb4", "current"), ("x_current_qb4", "bpa")):
        if a not in arms:
            continue
        for yrs, lab in ((ALLY, "2014-25"), (OOS, "2014-19"), (INS, "2020-25")):
            res = {m: paired(df, a, b, yrs, None, m, s) for m, s, _ in METRICS}
            print(f"  {a:14s} - {b:8s} {lab}: ap {fmt(res['ap'])} | pf {fmt(res['pf'])} | title {fmt(res['title'])}")
        r = paired(df, a, b, ALLY, 11, "ap", 1000)
        print(f"  {'':14s}   slot 11 2014-25: ap {fmt(r)}")

    OUT.mkdir(exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=float))


if __name__ == "__main__":
    main()
