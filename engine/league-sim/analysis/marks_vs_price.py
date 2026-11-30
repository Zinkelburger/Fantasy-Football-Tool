"""Do the buy/fade marks predict anything beyond draft price?

RESEARCH ONLY. This grades the marks that `findings_marks.py` produces;
neither file is a product input (the draft tool stopped showing marks
on 2026-11-30, see findings/42-marks-vs-price.md).

The test that should have come before the marks shipped. Findings 10
(WR age 29+), 16 (TD luck), 17 (WR targets vs PPG) and 18 (injury
label) each imply a rule you can run on one season's data. Finding 38
showed that none of their underlying features moves bust probability
once price is known. This script asks the same question of the marks
themselves, at the shape they were shipped in:

  For every drafted player (FFC/FantasyPros ADP board) 2018-2025, apply
  the exact mark rules from findings_marks.py to the prior season's
  stats (finding 10: draft-year age and board). Compare each marked
  player's standard-scoring season with same-position players drafted
  at the same price. A buy "works" if he beats them, a fade if he falls
  short.

Price baselines (two, so the answer does not hinge on one):
  nbr   mean points of same-year, same-position players within +-W ADP
        picks (W = 12, sensitivity 6 and 24), excluding the player and
        anyone carrying a mark from the same finding; >= 3 neighbours.
  curve leave-one-year-out price curve: per position, points ~
        1 + log(adp) + log(adp)^2 fit on the other seven seasons.

Finding 38's protocol (the bust framing): add each finding's mark
(+1 buy, -1 fade, 0 none) to the price-only logit (log ADP + position)
for `not_startable` and `bust_2x`, leave one year out, and bootstrap the
AUC change.

2026 is held out and graded separately on the marks the owner actually
saw (research/season-review-2026/marks_draftday_2026-09-06.csv, frozen
from commit 84bc6ab) against ESPN standard points for the weeks played.
2018-2025 seasons are also scored on weeks 1-11 only so the 2026 read
is comparable.

Honesty note: the rules' thresholds were chosen in findings 10/16/17/18
on 2017-2025 data, so 2018-2025 is in-sample for the rules but
out-of-sample for the price question (none of those findings compared
against price). 2026 is the only fully held-out season.

Run from engine/league-sim:
  ../../.venv-league-sim/bin/python analysis/marks_vs_price.py [--boot 2000]
Writes ../../research/marks-vs-price/results.json and prints the tables.
"""
import argparse
import json
import math
import re
import sys
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent.parent
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "analysis"))
sys.path.insert(0, str(ROOT / "scripts"))
import findings_marks as fm                                  # noqa: E402
import next_season_signal as nss                             # noqa: E402
from bust_model import fit_logit, predict, auc               # noqa: E402
from player_model import league_pts, weekly_raw              # noqa: E402
from round_profile import roster_ids, STARTER                # noqa: E402

YEARS = range(2018, 2026)
FINDINGS = (10, 16, 17, 18)
OUT = REPO / "research" / "marks-vs-price"
FROZEN = REPO / "research" / "season-review-2026"
CACHE26 = REPO / "engine" / "weekly" / "cache" / "espn_points"
_SUFFIX = re.compile(r"\s+(jr|sr|ii|iii|iv|v)\.?$")


def norm(name):
    n = name.lower().strip().replace(".", "").replace("'", "").replace("’", "")
    return re.sub(r"\s+", " ", _SUFFIX.sub("", n))


# ------------------------------------------------------------ panel
def season_points(year, weeks=None):
    w = weekly_raw(year)
    if weeks is not None:
        w = w[w.week.isin(weeks)]
    pts = league_pts(w, 0.0)
    g = pd.DataFrame({"pid": w.player_id, "pos": w.position, "pts": pts})
    return g.groupby("pid").pts.sum().to_dict()


def finishes(year):
    tot = season_points(year)
    w = weekly_raw(year)
    pos = w.groupby("player_id").position.first().to_dict()
    df = pd.DataFrame({"pid": list(tot), "pts": list(tot.values())})
    df["pos"] = df.pid.map(pos)
    df["fin"] = df.groupby("pos").pts.rank(ascending=False, method="first")
    return dict(zip(df.pid, df.fin))


def build_panel():
    rows = []
    for year in YEARS:
        ids = roster_ids(year)
        full = season_points(year)
        early = season_points(year, range(1, 12))
        fin = finishes(year)
        for e in json.load(open(DATA / f"adp_{year}.json")):
            if e.get("pos") not in STARTER or not e.get("adp"):
                continue
            hit = ids.get(norm(e["name"]))
            if hit is None:
                continue
            pid, age = hit
            rows.append(dict(year=year, name=e["name"], pos=e["pos"],
                             adp=float(e["adp"]), pid=pid,
                             pts=full.get(pid, 0.0),
                             pts11=early.get(pid, 0.0),
                             fin=fin.get(pid)))
    df = pd.DataFrame(rows).drop_duplicates(["year", "pid"])
    df["pos_rank"] = df.groupby(["year", "pos"]).adp.rank(method="first")
    cut = df.pos.map(STARTER)
    df["not_startable"] = (df.fin.isna() | (df.fin > cut)).astype(float)
    df["bust_2x"] = (df.fin.isna() | (df.fin > 2 * df.pos_rank)).astype(float)
    return df


# ------------------------------------------------------------ marks
def historical_marks():
    """The exact findings_marks.py rules, replayed for draft years
    2018-2025 (stats from the prior season; finding 10 from the draft
    year's board and ages)."""
    adv, opp, inj = nss.load_or_fetch()
    ps = nss.build_player_seasons()
    m = nss.build_merged(ps, adv, opp)
    im = nss.build_injuries(ps, inj)
    out = []
    for year in list(YEARS) + [2026]:
        season = year - 1
        team = fm.season_teams(adv, season)
        mk = (fm.f16_td_luck(m, season, team) + fm.f17_targets(m, season, team)
              + fm.f18_injury_label(im, season, team))
        for r in mk:
            out.append(dict(year=year, pid=r["pid"], key=norm(r["name"]),
                            pos=r["pos"], finding=r["finding"], dir=r["dir"]))
        if year <= 2025:
            for r in fm.wr_age_marks(year):
                out.append(dict(year=year, pid=None, key=norm(r["name"]),
                                pos="WR", finding=10, dir=r["dir"]))
    return pd.DataFrame(out)


def attach(panel, marks):
    """(year, pid) -> list of (finding, dir); stat marks join on pid,
    finding 10 on name (it is read off the same board)."""
    key2pid = {(r.year, norm(r.name), r.pos): r.pid for r in panel.itertuples()}
    out = defaultdict(list)
    unmatched = defaultdict(int)
    for r in marks[marks.year <= 2025].itertuples():
        pid = r.pid if isinstance(r.pid, str) else key2pid.get(
            (r.year, r.key, r.pos))
        if pid is None or not ((panel.year == r.year) & (panel.pid == pid)).any():
            unmatched[(r.finding, r.dir)] += 1
            continue
        out[(r.year, pid)].append((r.finding, r.dir))
    return out, dict(unmatched)


# --------------------------------------------------------- baselines
def nbr_resid(df, marked_by, finding, col, W):
    """Residual vs same-position neighbours within +-W picks who carry no
    mark from `finding`. marked_by: set of (year, pid) marked by it."""
    res = {}
    for (year, pos), g in df.groupby(["year", "pos"]):
        adp = g.adp.values
        val = g[col].values
        pids = g.pid.values
        clean = np.array([(year, p) not in marked_by for p in pids])
        for i, p in enumerate(pids):
            sel = clean & (np.abs(adp - adp[i]) <= W)
            sel[i] = False
            if sel.sum() >= 3:
                res[(year, p)] = val[i] - val[sel].mean()
    return res


def curve_resid(df, col):
    """Leave-one-year-out quadratic-in-log-ADP price curve per position."""
    res = {}
    for pos, g in df.groupby("pos"):
        x = np.log(g.adp.values)
        X = np.column_stack([np.ones_like(x), x, x * x])
        y = g[col].values
        yrs = g.year.values
        for yr in np.unique(yrs):
            tr = yrs != yr
            b, *_ = np.linalg.lstsq(X[tr], y[tr], rcond=None)
            te = ~tr
            for p, r in zip(g.pid.values[te], y[te] - X[te] @ b):
                res[(yr, p)] = r
    return res


# ------------------------------------------------------------- stats
def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def binom_p(k, n, p0):
    """Two-sided exact binomial p of k hits in n against share p0."""
    if n == 0 or not (0 < p0 < 1):
        return float("nan")
    pmf = [math.comb(n, i) * p0 ** i * (1 - p0) ** (n - i)
           for i in range(n + 1)]
    return min(1.0, sum(q for q in pmf if q <= pmf[k] * (1 + 1e-9)))


def cluster_boot(vals, clusters, B, rng):
    """Mean of `vals` with a bootstrap that resamples players."""
    vals = np.asarray(vals, float)
    cl = np.asarray(clusters)
    uniq = np.unique(cl)
    idx = {u: np.where(cl == u)[0] for u in uniq}
    means = np.empty(B)
    for b in range(B):
        pick = rng.choice(uniq, len(uniq))
        ii = np.concatenate([idx[u] for u in pick])
        means[b] = vals[ii].mean()
    return np.percentile(means, [2.5, 97.5])


def seeded(key):
    """An RNG seeded from a label, so every interval reproduces exactly
    whatever order the groups run in (and whatever PYTHONHASHSEED is)."""
    return np.random.default_rng(zlib.crc32(key.encode()))


Z80 = 1.96 + 0.8416     # two-sided 5% test, 80% power


def summarize(items, B, key, ref_share):
    """items: list of (year, pid, signed_resid) where signed_resid > 0
    means the mark went the marked way. `key` seeds the bootstrap.

    mde_players: the smallest true mean signed effect this group could
    detect with 80% power at the 5% level, using the number of distinct
    players (the bootstrap resamples players) — conservative;
    mde_rows uses every row."""
    if not items:
        return None
    items = sorted(items, key=lambda x: (x[0], str(x[1])))
    v = np.array([x[2] for x in items])
    cl = [x[1] for x in items]
    k = int((v > 0).sum())
    lo, hi = cluster_boot(v, cl, B, seeded(key))
    sd = float(v.std(ddof=1)) if len(v) > 1 else float("nan")
    npl = len(set(cl))
    yrs = defaultdict(list)
    for y, _, s in items:
        yrs[y].append(s)
    signs = {int(y): round(float(np.mean(s)), 1) for y, s in sorted(yrs.items())}
    return dict(n=len(v), players=len(set(cl)), hits=k,
                hit_share=round(k / len(v), 3),
                hit_ci=[round(c, 3) for c in wilson(k, len(v))],
                ref_share=round(ref_share, 3),
                p_vs_ref=round(binom_p(k, len(v), ref_share), 4),
                mean=round(float(v.mean()), 1),
                mean_ci=[round(float(lo), 1), round(float(hi), 1)],
                median=round(float(np.median(v)), 1),
                sd=round(sd, 1),
                mde_players=round(Z80 * sd / math.sqrt(npl), 1),
                mde_rows=round(Z80 * sd / math.sqrt(len(v)), 1),
                years_right=sum(1 for s in signs.values() if s > 0),
                years=len(signs), per_year_mean=signs)


GROUPS = [  # (label, finding, dir, positions or None)
    ("10 fade (WR 29+)", 10, "fade", None),
    ("16 buy (all)", 16, "buy", None),
    ("16 fade (all)", 16, "fade", None),
    ("16 buy WR/TE", 16, "buy", ("WR", "TE")),
    ("16 fade WR/TE", 16, "fade", ("WR", "TE")),
    ("16 buy RB/QB", 16, "buy", ("RB", "QB")),
    ("16 fade RB/QB", 16, "fade", ("RB", "QB")),
    ("17 buy (WR)", 17, "buy", None),
    ("17 fade (WR)", 17, "fade", None),
    ("18 buy (QB/WR)", 18, "buy", None),
    ("18 watch TE (implied fade)", 18, "watch", ("TE",)),
    ("18 watch RB (implied fade)", 18, "watch", ("RB",)),
    ("16 pooled (buy + fade)", 16, "both", None),
    ("17 pooled (buy + fade)", 17, "both", None),
]


def grade_groups(df, mk, col, spec, W, B, tag):
    """Directional residual per group, plus the unmarked reference share
    (how often an unmarked player beats / trails his own baseline).
    d == "both" pools a finding's buys (+resid) and fades (-resid); its
    reference is the count-weighted mix of the buy and fade references."""
    out = {}
    for label, f, d, poss in GROUPS:
        marked_by = {k for k, v in mk.items() if any(x[0] == f for x in v)}
        res = (nbr_resid(df, marked_by, f, col, W) if spec == "nbr"
               else curve_resid(df, col))
        unm = [res[k] for k in sorted(res, key=str) if k not in marked_by
               and (poss is None or df_pos[k] in poss)]
        up = float(np.mean([r > 0 for r in unm])) if unm else float("nan")
        down = float(np.mean([r < 0 for r in unm])) if unm else float("nan")
        dirs = ("buy", "fade") if d == "both" else (d,)
        items, nb = [], 0
        for k in sorted(mk, key=str):
            if k not in res:
                continue
            if poss is not None and df_pos[k] not in poss:
                continue
            for (ff, dd) in mk[k]:
                if ff == f and dd in dirs:
                    sgn = 1 if dd == "buy" else -1
                    nb += dd == "buy"
                    items.append((k[0], k[1], sgn * res[k]))
        if d == "both":
            ref = (nb * up + (len(items) - nb) * down) / len(items) if items else float("nan")
        else:
            ref = up if d == "buy" else down
        out[label] = summarize(items, B, f"{tag}|{label}", ref)
    return out


df_pos = {}


def auc_test(df, mk, target, B, _unused=None):
    """Finding 38's protocol: price-only logit vs price + one finding's
    mark score, leave one year out, paired bootstrap on AUC."""
    y = df[target].values
    la = np.log(df.adp.values)
    base = [np.ones(len(df)), (la - la.mean()) / la.std()]
    base += [(df.pos == p).astype(float).values for p in ("RB", "WR", "TE")]
    X1 = np.column_stack(base)
    keys = list(zip(df.year, df.pid))
    out = {}
    for f in FINDINGS:
        score = np.array([sum((1 if d == "buy" else -1 if d == "fade" else 0)
                              for ff, d in mk.get(k, []) if ff == f)
                          for k in keys], float)
        if (score != 0).sum() < 10:
            continue
        X2 = np.column_stack([X1, score])
        p1 = np.full(len(df), np.nan)
        p2 = np.full(len(df), np.nan)
        for yr in YEARS:
            te = (df.year == yr).values
            p1[te] = predict(X1[te], fit_logit(X1[~te], y[~te]))
            p2[te] = predict(X2[te], fit_logit(X2[~te], y[~te]))
        obs = auc(y, p2) - auc(y, p1)
        diffs = []
        n = len(y)
        rng = seeded(f"auc|{target}|{f}")
        for _ in range(B):
            i = rng.integers(0, n, n)
            diffs.append(auc(y[i], p2[i]) - auc(y[i], p1[i]))
        lo, hi = np.nanpercentile(diffs, [2.5, 97.5])
        out[f] = dict(n=int(n), marked=int((score != 0).sum()),
                      base_auc=round(float(auc(y, p1)), 4),
                      delta_auc=round(float(obs), 4),
                      ci=[round(float(lo), 4), round(float(hi), 4)])
    return out


# --------------------------------------------------------------- 2026
def grade_2026(B, _unused=None, W=12, last_week=None):
    """The held-out season: frozen draft-day marks, FFC board ADP, ESPN
    standard points for the weeks in the local cache."""
    board_p = FROZEN / "board_draftday_2026-09-06.csv"
    marks_p = FROZEN / "marks_draftday_2026-09-06.csv"
    if not board_p.exists() or not CACHE26.exists():
        return {"error": "missing frozen board or ESPN points cache"}
    weeks = sorted(int(p.name[7:9]) for p in CACHE26.glob("2026_wk*_ALL.json"))
    if last_week:
        weeks = [w for w in weeks if w <= last_week]
    pts = defaultdict(float)
    for w in weeks:
        for x in json.load(open(CACHE26 / f"2026_wk{w:02d}_ALL.json")):
            if x.get("espn_actual") is not None:
                pts[(norm(x["name"]), x["pos"])] += x["espn_actual"]
    b = pd.read_csv(board_p)
    b = b[b.pos.isin(STARTER) & b.adp_ffc.notna()].copy()
    b["year"] = 2026
    b["pid"] = [norm(n) for n in b.name]
    b["adp"] = b.adp_ffc.astype(float)
    b["pts"] = [pts.get((k, p), 0.0) for k, p in zip(b.pid, b.pos)]
    mk = defaultdict(list)
    for r in pd.read_csv(marks_p).itertuples():
        mk[(2026, norm(r.name))].append((int(r.finding), r.dir))
    global df_pos
    saved = df_pos
    df_pos = {(2026, p): pos for p, pos in zip(b.pid, b.pos)}
    res = {"weeks": weeks, "board_rows": len(b),
           "groups": grade_groups(b, {k: v for k, v in mk.items()
                                      if k[1] in set(b.pid)},
                                  "pts", "nbr", W, B, "2026")}
    # pooled: every buy / every fade from findings 10/16/17/18
    for d in ("buy", "fade"):
        items = []
        for f in FINDINGS:
            marked_by = {k for k, v in mk.items() if any(x[0] == f for x in v)}
            r = nbr_resid(b, marked_by, f, "pts", W)
            for k in sorted(mk, key=str):
                if k in r and (f, d) in mk[k]:
                    items.append((2026, k[1], (1 if d == "buy" else -1) * r[k]))
        res[f"pooled_{d}"] = summarize(items, B, f"2026|pooled_{d}", float("nan"))
    df_pos = saved
    return res


# --------------------------------------------------------------- main
def fmt_row(label, s):
    if s is None:
        return f"| {label} | 0 | | | | | | |"
    return (f"| {label} | {s['n']} ({s['players']}) | {s['hits']} "
            f"({s['hit_share']:.0%}) [{s['hit_ci'][0]:.0%}, "
            f"{s['hit_ci'][1]:.0%}] | {s['ref_share']:.0%} "
            f"(p {s['p_vs_ref']:.3f}) | "
            f"{s['mean']:+.1f} [{s['mean_ci'][0]:+.1f}, {s['mean_ci'][1]:+.1f}]"
            f" | {s['median']:+.1f} | {s['sd']:.0f} / {s['mde_players']:.0f}"
            f" | {s['years_right']}/{s['years']} |")


HDR = ("| Group | n (players) | went marked way [95% CI] | unmarked ref | "
       "mean signed pts [95% CI] | median | SD / MDE80 | years right |\n"
       "|---|---|---|---|---|---|---|---|")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--boot", type=int, default=2000)
    ap.add_argument("--last-week-2026", type=int, default=None)
    args = ap.parse_args()
    rng = None          # every interval is seeded from its own label

    panel = build_panel()
    global df_pos
    df_pos = {(r.year, r.pid): r.pos for r in panel.itertuples()}
    marks = historical_marks()
    mk, unmatched = attach(panel, marks)
    counts = defaultdict(int)
    for v in mk.values():
        for f, d in v:
            counts[f"{f} {d}"] += 1
    print(f"panel: {len(panel)} drafted player-seasons 2018-2025; "
          f"marked on panel: {dict(sorted(counts.items()))}")
    print(f"marks on players with no ADP that year (not gradable): {unmatched}")

    results = {"panel_n": len(panel), "mark_counts": dict(counts),
               "unmatched": {f"{k[0]} {k[1]}": v for k, v in unmatched.items()}}
    for spec, col, W, tag in [("nbr", "pts", 12, "nbr12_full"),
                              ("nbr", "pts", 6, "nbr6_full"),
                              ("nbr", "pts", 24, "nbr24_full"),
                              ("curve", "pts", None, "curve_full"),
                              ("nbr", "pts11", 12, "nbr12_wk1-11")]:
        g = grade_groups(panel, mk, col, spec, W, args.boot, tag)
        results[tag] = g
        print(f"\n### 2018-2025, baseline {tag} (signed: + = marked way)\n")
        print(HDR)
        for label, *_ in GROUPS:
            print(fmt_row(label, g[label]))

    print("\n### Finding 38 protocol: price-only logit + mark score, LOYO\n")
    results["auc"] = {}
    for target in ("not_startable", "bust_2x"):
        a = auc_test(panel, mk, target, args.boot, rng)
        results["auc"][target] = a
        for f, s in a.items():
            print(f"  {target:13} finding {f}: base AUC {s['base_auc']:.3f}, "
                  f"+mark {s['delta_auc']:+.4f} [{s['ci'][0]:+.4f}, "
                  f"{s['ci'][1]:+.4f}]  (n={s['n']}, marked {s['marked']})")

    # sanity: the 2025-stat rules reproduce the frozen draft-day marks
    m26 = marks[marks.year == 2026]
    froz = pd.read_csv(FROZEN / "marks_draftday_2026-09-06.csv")
    froz = froz[froz.finding.isin([16, 17, 18])]
    a = {(norm(n), int(f), d) for n, f, d in zip(froz.name, froz.finding, froz.dir)}
    b = {(k, int(f), d) for k, f, d in zip(m26.key, m26.finding, m26.dir)}
    results["frozen_check"] = dict(frozen=len(a), regenerated=len(b),
                                   both=len(a & b))
    print(f"\nfrozen draft-day 16/17/18 marks {len(a)}, regenerated from 2025 "
          f"stats {len(b)}, identical {len(a & b)}")

    r26 = grade_2026(args.boot, rng, last_week=args.last_week_2026)
    results["holdout_2026"] = r26
    if "groups" in r26:
        print(f"\n### 2026 held out: frozen draft-day marks, ESPN std points "
              f"weeks {r26['weeks'][0]}-{r26['weeks'][-1]}, +-12 neighbours\n")
        print(HDR)
        for label, *_ in GROUPS:
            print(fmt_row(label, r26["groups"][label]))
        for d in ("buy", "fade"):
            print(fmt_row(f"pooled {d} (10/16/17/18)", r26[f"pooled_{d}"]))

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(results, indent=1,
                                                 default=str))
    print(f"\nwrote {(OUT / 'results.json').relative_to(REPO)}")


if __name__ == "__main__":
    main()
