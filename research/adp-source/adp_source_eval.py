#!/usr/bin/env python3
"""Which ADP source best predicts where players go in the family league?

Scores FantasyFootballCalculator (FFC), ESPN, Sleeper and the FantasyPros
standard consensus (FP_AVG), plus simple blends, against the league's real
ESPN drafts 2020, 2022, 2023, 2024 and 2025. 2021 is excluded: its ESPN record
is a lineup-slot entry, not a draft (round 1 = 8 QBs + 4 RBs, round 9 = 9 Ks).

Inputs (all local):
  tables/*.csv            per-source ADP, built by build_tables.py from raw/
                          (raw/ is git-ignored; fetch_raw.py rebuilds it)
  engine/league-sim/data/espn/picks.parquet        the league's real picks
  engine/league-sim/data/espn/league_<year>.json   draft dates / teams
  data/draft_league.json (optional; local league file from draft_preflight.py)  which team is the owner's

Writes results/*.csv, results/tables.md, results/headline.json and renders
README.md from readme_template.md, so every number in the README comes from
this run. All bootstraps are seeded: two runs give byte-identical output.
Never prints a team id.

Run:  .venv-league-sim/bin/python -I research/adp-source/adp_source_eval.py
"""

import csv
import io
import json
import math
import re
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
TABLES = HERE / "tables"
OUT = HERE / "results"
ESPN = REPO / "engine" / "league-sim" / "data" / "espn"

YEARS = (2020, 2022, 2023, 2024, 2025)
SLEEPER_YEARS = (2022, 2024, 2025)
FPAVG_YEARS = (2020, 2022, 2024, 2025)
CLEAN_FFC_YEARS = (2020, 2023)   # FFC mock window closes before draft day
SKILL = ("QB", "RB", "WR", "TE")
N_PICKS = 192                    # 12 teams x 16 rounds
UNPRICED = 200.0                 # fallback ADP for a player a source does not price
WINDOW = 24                      # candidate window for availability calls (2 rounds)
BOOT = 2000
SEED = 20261130
BANDS = ((1, 4), (5, 8), (9, 12), (13, 16))

# ------------------------------------------------------------ names

_SUFFIX = re.compile(r"\b(jr|sr|ii|iii|iv|v)\b\.?$")
ALIASES = {
    "hollywood brown": "marquise brown", "joshua palmer": "josh palmer",
    "gabriel davis": "gabe davis", "mitchell trubisky": "mitch trubisky",
    "chigoziem okonkwo": "chig okonkwo", "nathaniel dell": "tank dell",
    "kenneth gainwell": "kenny gainwell", "william fuller": "will fuller",
    "michael badgley": "mike badgley", "eli mitchell": "elijah mitchell",
    "jeff wilson": "jeffery wilson", "scotty miller": "scott miller",
    "cameron ward": "cam ward", "pj walker": "phillip walker",
    "ken walker": "kenneth walker", "robby anderson": "robbie anderson",
    "robbie chosen": "robbie anderson", "ray ray mccloud": "rayray mccloud",
}
TEAMS = {  # abbr -> words that identify the club in D/ST names
    "ARI": ["cardinals", "arizona"], "ATL": ["falcons", "atlanta"],
    "BAL": ["ravens", "baltimore"], "BUF": ["bills", "buffalo"],
    "CAR": ["panthers", "carolina"], "CHI": ["bears", "chicago"],
    "CIN": ["bengals", "cincinnati"], "CLE": ["browns", "cleveland"],
    "DAL": ["cowboys", "dallas"], "DEN": ["broncos", "denver"],
    "DET": ["lions", "detroit"], "GB": ["packers", "green bay"],
    "HOU": ["texans", "houston"], "IND": ["colts", "indianapolis"],
    "JAX": ["jaguars", "jacksonville"], "KC": ["chiefs", "kansas city"],
    "LV": ["raiders", "las vegas", "oakland"], "LAC": ["chargers"],
    "LAR": ["rams"], "MIA": ["dolphins", "miami"],
    "MIN": ["vikings", "minnesota"], "NE": ["patriots", "new england"],
    "NO": ["saints", "new orleans"], "NYG": ["giants"], "NYJ": ["jets"],
    "PHI": ["eagles", "philadelphia"], "PIT": ["steelers", "pittsburgh"],
    "SF": ["49ers", "san francisco"], "SEA": ["seahawks", "seattle"],
    "TB": ["buccaneers", "tampa bay"], "TEN": ["titans", "tennessee"],
    "WAS": ["commanders", "football team", "redskins", "washington"],
}
ABBR_ALIAS = {"JAC": "JAX", "WSH": "WAS", "LA": "LAR", "OAK": "LV", "LVR": "LV"}


def norm_name(name):
    n = name.lower().strip()
    n = re.sub(r"[.'’\-]", "", n)
    n = re.sub(r"\s+", " ", n)
    n = _SUFFIX.sub("", n).strip()
    return ALIASES.get(n, n)


def dst_abbr(text, abbr=None):
    if abbr:
        a = ABBR_ALIAS.get(abbr.upper(), abbr.upper())
        if a in TEAMS:
            return a
    t = text.lower()
    for a, words in TEAMS.items():
        if any(w in t for w in words):
            return a
    return None


def key_for(name, pos, team=None):
    """Players match on name alone (ESPN and the ADP sites disagree on a few
    positions, e.g. N'Keal Harry TE/WR). D/ST match on club."""
    if pos in ("DST", "D/ST", "DEF"):
        a = dst_abbr(name, team or None)
        return f"DST:{a}" if a else None
    return norm_name(name)


# ------------------------------------------------------------ inputs

POS = {}  # (year, key) -> position, first source that names the player wins


def load_table(fname, year):
    adp, sd = {}, {}
    with open(TABLES / fname, newline="") as f:
        for r in csv.DictReader(f):
            k = key_for(r["name"], r["pos"], r["team"] if r["pos"] == "DST" else None)
            if not k or k in adp:
                continue
            adp[k] = float(r["adp"])
            if r["stdev"]:
                sd[k] = float(r["stdev"])
            POS.setdefault((year, k), r["pos"])
    return adp, sd


def build_sources():
    src, ffc_sd = {}, {}
    for y in YEARS:
        s = {}
        s["FFC"], ffc_sd[y] = load_table(f"ffc_{y}.csv", y)
        s["ESPN"], _ = load_table(f"espn_{y}.csv", y)
        for m, f in (("Sleeper", f"sleeper_{y}.csv"), ("FP_AVG", f"fp_avg_{y}.csv"),
                     ("Sleeper_after", f"sleeper_after_{y}.csv")):
            if (TABLES / f).exists():
                s[m], _ = load_table(f, y)
        add_blends(s)
        src[y] = s
    meta = {int(r["year"]): r for r in csv.DictReader(open(TABLES / "ffc_meta.csv"))}
    return src, ffc_sd, meta


def add_blends(s):
    main = [m for m in ("FFC", "ESPN", "Sleeper") if m in s]
    keys = sorted(set().union(*(s[m] for m in main)))
    s["mean(FFC,ESPN)"] = {}
    s["mean3"], s["median3"], s["min3"], s["FFC>Sleeper>ESPN"] = {}, {}, {}, {}
    for k in keys:
        vals = [s[m][k] for m in main if k in s[m]]
        fe = [s[m][k] for m in ("FFC", "ESPN") if k in s[m]]
        if fe:  # the average where both price him, whichever one does otherwise
            s["mean(FFC,ESPN)"][k] = float(np.mean(fe))
        s["mean3"][k] = float(np.mean(vals))
        s["median3"][k] = float(np.median(vals))
        s["min3"][k] = float(min(vals))
        for m in ("FFC", "Sleeper", "ESPN"):
            if m in s and k in s[m]:
                s["FFC>Sleeper>ESPN"][k] = s[m][k]
                break


def espn_picks():
    pk = pd.read_parquet(ESPN / "picks.parquet")
    for y in (2026,):
        if (ESPN / f"league_{y}.json").exists() and (ESPN / f"players_{y}.json").exists() \
                and y not in set(pk.year):
            pk = pd.concat([pk, league_picks(y)], ignore_index=True)
    pk["pos"] = pk["pos"].replace({"D/ST": "DST"})
    pk["key"] = [key_for(n, p) for n, p in zip(pk["player"], pk["pos"])]
    return pk


def league_picks(year):
    """Picks from league_<year>.json + players_<year>.json, for a season
    picks.parquet does not cover yet (2026 once exported with
    engine/league-sim/analysis/fetch_espn.py)."""
    pmap = {}
    for f in sorted(ESPN.glob("players_*.json")):
        pmap.update(json.loads(f.read_text()))
    lg = json.loads((ESPN / f"league_{year}.json").read_text())
    rows = []
    for p in lg["draftDetail"]["picks"]:
        info = pmap.get(str(p["playerId"]), {"name": f"id:{p['playerId']}", "pos": "?"})
        rows.append({"year": year, "overall": p["overallPickNumber"], "round": p["roundId"],
                     "team_id": p["teamId"], "player": info["name"], "pos": info["pos"]})
    return pd.DataFrame(rows)


def owner_team():
    """The owner's team id from data/draft_league.json (the local league file
    engine/draft_preflight.py writes from the ESPN league), checked
    against every season's team name. Never printed."""
    f = REPO / "data" / "draft_league.json"
    if not f.exists():
        return None
    tid = json.loads(f.read_text()).get("my_team_id")
    names = set()
    for y in YEARS:
        lg = json.loads((ESPN / f"league_{y}.json").read_text())
        names |= {t.get("name") for t in lg["teams"] if t["id"] == tid}
    return tid if len(names) == 1 else None


def board_2026():
    """Draft-day 2026 standard board (ranks commit b9f99f1, fetched
    2026-09-06 03:53 UTC; the league drafted 2026-09-06 13:30 UTC)."""
    try:
        txt = subprocess.run(["git", "-C", str(REPO), "show", "b9f99f1:data/ranks/std_with_depth.csv"],
                             capture_output=True, text=True, check=True).stdout
    except Exception:
        return None
    df = pd.DataFrame(list(csv.DictReader(io.StringIO(txt))))
    for c in ("ADP", "ESPN_Rank", "Sleeper_Rank"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


# ------------------------------------------------------------ metrics

def spearman(a, b):
    return float(pd.Series(a).rank().corr(pd.Series(b).rank()))


def sd_fit(ffc_sd, src):
    """Straight-line fit of FFC per-player stdev on ADP, pooled over the scored
    years; turns any source's ADP into a probability on one scale."""
    xs, ys = [], []
    for y in YEARS:
        for k, sd in ffc_sd[y].items():
            xs.append(src[y]["FFC"][k])
            ys.append(sd)
    b, a = np.polyfit(xs, ys, 1)
    return (lambda adp: np.maximum(0.5, a + b * np.asarray(adp, float))), (a, b)


_erf = np.vectorize(math.erf)


def phi(z):
    return 0.5 * (1.0 + _erf(np.asarray(z) / math.sqrt(2.0)))


def pick_rows(pk, src, years, sources, common, fallback):
    rows = []
    for y in years:
        d = pk[(pk.year == y) & pk.pos.isin(SKILL) & pk.key.notna()]
        for r in d.itertuples():
            vals = {m: src[y][m].get(r.key, np.nan) for m in sources}
            if common and any(np.isnan(v) for v in vals.values()):
                continue
            if fallback:
                vals = {m: (UNPRICED if np.isnan(v) else v) for m, v in vals.items()}
            rows.append({"year": y, "overall": r.overall, "round": r.round, **vals})
    return pd.DataFrame(rows)


def err_table(df, sources, label):
    out = []
    for bname, a, b in [("all", 1, 16)] + [(f"rd {a}-{b}", a, b) for a, b in BANDS]:
        d = df[df["round"].between(a, b)]
        if d.empty:
            continue
        for m in sources:
            e = d["overall"] - d[m]
            out.append({"set": label, "band": bname, "source": m, "n": len(d),
                        "mae": e.abs().mean(), "median_ae": e.abs().median(),
                        "bias_pick_minus_adp": e.mean(), "spearman": spearman(d["overall"], d[m])})
    return pd.DataFrame(out)


def boot_mae(df, a, b, rng, band=None):
    """MAE(a) - MAE(b); 95% bootstrap resampling players within each draft."""
    if band:
        df = df[df["round"].between(*band)]
    ea = (df["overall"] - df[a]).abs().to_numpy()
    eb = (df["overall"] - df[b]).abs().to_numpy()
    yrs = df["year"].to_numpy()
    groups = [np.flatnonzero(yrs == y) for y in sorted(set(yrs))]
    diffs = np.empty(BOOT)
    for i in range(BOOT):
        idx = np.concatenate([rng.choice(g, len(g)) for g in groups])
        diffs[i] = ea[idx].mean() - eb[idx].mean()
    return float(ea.mean() - eb.mean()), float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5)), len(df)


def boot_mae_drafts(df, a, b, rng, band=None):
    """Same difference, resampling whole drafts (the coarser, more honest unit
    when there are only a few drafts)."""
    if band:
        df = df[df["round"].between(*band)]
    yrs = sorted(set(df.year))
    per = {y: ((df[df.year == y]["overall"] - df[df.year == y][a]).abs().to_numpy(),
               (df[df.year == y]["overall"] - df[df.year == y][b]).abs().to_numpy()) for y in yrs}
    diffs = np.empty(BOOT)
    for i in range(BOOT):
        ch = rng.choice(len(yrs), len(yrs))
        ea = np.concatenate([per[yrs[j]][0] for j in ch])
        eb = np.concatenate([per[yrs[j]][1] for j in ch])
        diffs[i] = ea.mean() - eb.mean()
    est = (df["overall"] - df[a]).abs().mean() - (df["overall"] - df[b]).abs().mean()
    return float(est), float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5)), len(df)


def availability(pk, src, years, sources, slots_fn, sdf, common):
    """Long frame, one row per (draft, slot s, candidate player): y = 1 if the
    player was still undrafted when s came up; per source a hard call
    (ADP >= s - 0.5) and a probability 1 - Phi((s - 0.5 - ADP)/sd(ADP)).
    Candidates are the same for every source: within WINDOW picks of s by any
    source's ADP or by the actual pick, and not taken more than WINDOW picks
    before s."""
    parts = []
    for y in years:
        d = pk[(pk.year == y) & pk.pos.isin(SKILL) & pk.key.notna()]
        actual = dict(zip(d.key, d.overall))
        pool = set(actual)
        for m in sources:
            pool |= {k for k in src[y][m] if POS.get((y, k)) in SKILL}
        if common:
            pool = {k for k in pool if all(k in src[y][m] for m in sources)}
        pool = sorted(pool)
        A = np.array([actual.get(k, 10_000) for k in pool], float)
        Vf = {m: np.array([src[y][m].get(k, UNPRICED) for k in pool], float) for m in sources}
        espn_v = np.array([src[y]["ESPN"].get(k, UNPRICED) for k in pool], float)
        ceiling = max(src[y]["FFC"].values())
        near_any = np.stack([Vf[m] for m in sources] + [A])
        for s in slots_fn(y):
            idx = np.flatnonzero((np.abs(near_any - s) <= WINDOW).any(axis=0) & (A >= s - WINDOW))
            if idx.size == 0:
                continue
            rec = {"year": y, "slot": s, "round": (s - 1) // 12 + 1, "pid": idx,
                   "y": (A[idx] >= s).astype(float),
                   "drafted": (A[idx] < 10_000),
                   "espn_within_ffc_ceiling": espn_v[idx] <= ceiling}
            for m in sources:
                v = Vf[m][idx]
                rec[f"pred_{m}"] = (v >= s - 0.5).astype(float)
                rec[f"prob_{m}"] = 1.0 - phi((s - 0.5 - v) / sdf(v))
            parts.append(pd.DataFrame(rec))
    return pd.concat(parts, ignore_index=True)


def avail_table(A, sources, label):
    out = []
    for m in sources:
        out.append({"set": label, "source": m, "slots": A.groupby(["year", "slot"]).ngroups,
                    "pairs": len(A), "share_available": A.y.mean(),
                    "accuracy": (A[f"pred_{m}"] == A.y).mean(),
                    "brier": ((A[f"prob_{m}"] - A.y) ** 2).mean()})
    return pd.DataFrame(out)


def boot_avail(A, a, b, rng, metric="brier"):
    """a - b, bootstrap resampling PLAYERS within each draft (one player sits
    in many neighbouring slots, so slot pairs are not independent)."""
    if metric == "brier":
        ea, eb = (A[f"prob_{a}"] - A.y) ** 2, (A[f"prob_{b}"] - A.y) ** 2
    else:
        ea, eb = (A[f"pred_{a}"] == A.y).astype(float), (A[f"pred_{b}"] == A.y).astype(float)
    g = pd.DataFrame({"yr": A.year, "pid": A.pid, "a": ea, "b": eb, "n": 1.0}).groupby(["yr", "pid"]).sum()
    sa, sb, n = g["a"].to_numpy(), g["b"].to_numpy(), g["n"].to_numpy()
    gy = g.index.get_level_values("yr").to_numpy()
    groups = [np.flatnonzero(gy == v) for v in sorted(set(gy))]
    diffs = np.empty(BOOT)
    for i in range(BOOT):
        idx = np.concatenate([rng.choice(gr, len(gr)) for gr in groups])
        diffs[i] = (sa[idx].sum() - sb[idx].sum()) / n[idx].sum()
    return float((sa.sum() - sb.sum()) / n.sum()), float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5)), len(A)


# ------------------------------------------------------------ report helpers

def md(df, cols, fmt=None):
    fmt = fmt or {}
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in df[cols].itertuples(index=False):
        cells = []
        for c, v in zip(cols, r):
            if isinstance(v, (float, np.floating)):
                cells.append("" if np.isnan(v) else format(v, fmt.get(c, ".1f")))
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def ci(t, d=1):
    est, lo, hi = t[:3]
    return f"{est:+.{d}f} [{lo:+.{d}f}, {hi:+.{d}f}]"


def main():
    OUT.mkdir(exist_ok=True)
    rng = np.random.default_rng(SEED)
    src, ffc_sd, meta = build_sources()
    pk = espn_picks()
    sdf, (sa, sb) = sd_fit(ffc_sd, src)
    tid = owner_team()
    V = {"sd_a": f"{sa:.2f}", "sd_b": f"{sb:.3f}", "boot": BOOT, "unpriced": f"{UNPRICED:.0f}",
         "window": WINDOW}
    T = []

    # ---- why 2021 is out
    p21 = pk[pk.year == 2021]
    r1 = p21[p21["round"] == 1].pos.value_counts().to_dict()
    r9 = p21[p21["round"] == 9].pos.value_counts().to_dict()
    V["r1_2021"] = ", ".join(f"{v} {k}" for k, v in sorted(r1.items(), key=lambda kv: -kv[1]))
    V["r9_2021"] = ", ".join(f"{v} {k}" for k, v in sorted(r9.items(), key=lambda kv: -kv[1]))
    T.append(f"## 2021 excluded\n\nRound 1 of the 2021 ESPN record: {V['r1_2021']}. Round 9: {V['r9_2021']}.\n")

    # ---- dates
    lines = ["| year | draft (UTC) | FFC mock window | FFC drafts |", "|---|---|---|---|"]
    for y in YEARS:
        lg = json.loads((ESPN / f"league_{y}.json").read_text())
        dt = pd.Timestamp(lg["settings"]["draftSettings"]["date"], unit="ms").strftime("%Y-%m-%d %H:%M")
        m = meta[y]
        lines.append(f"| {y} | {dt} | {m['start_date']} to {m['end_date']} | {m['total_drafts']} |")
    V["dates_table"] = "\n".join(lines)
    T.append("## Draft dates and FFC windows\n\n" + V["dates_table"] + "\n")

    # ---- coverage
    cov = []
    for y in YEARS:
        dd = pk[(pk.year == y) & pk.key.notna() & pk.pos.isin(SKILL)]
        for m in ("FFC", "ESPN", "Sleeper", "FP_AVG"):
            if m not in src[y]:
                continue
            row = {"year": y, "source": m, "drafted": len(dd),
                   "priced_in_source": sum(1 for k in src[y][m] if POS.get((y, k)) in SKILL)}
            for a, b in BANDS:
                db = dd[dd["round"].between(a, b)]
                row[f"cov rd {a}-{b}"] = db.key.map(lambda k: k in src[y][m]).mean()
            row["cov all"] = dd.key.map(lambda k: k in src[y][m]).mean()
            cov.append(row)
    cov = pd.DataFrame(cov)
    cov.to_csv(OUT / "coverage.csv", index=False)
    covcols = ["year", "source", "drafted", "priced_in_source", "cov rd 1-4", "cov rd 5-8",
               "cov rd 9-12", "cov rd 13-16", "cov all"]
    V["coverage_table"] = md(cov, covcols, {c: ".0%" for c in covcols if c.startswith("cov")})
    T.append("## Coverage (drafted QB/RB/WR/TE)\n\n" + V["coverage_table"] + "\n")
    um = []
    for y in YEARS:
        for r in pk[(pk.year == y) & pk.pos.isin(SKILL)].itertuples():
            if not any(r.key in src[y][m] for m in ("FFC", "ESPN", "Sleeper", "FP_AVG") if m in src[y]):
                um.append({"year": y, "overall": r.overall, "player": r.player, "pos": r.pos})
    um = pd.DataFrame(um)
    um.to_csv(OUT / "drafted_unpriced_everywhere.csv", index=False)
    V["n_unpriced_everywhere"] = len(um)

    # ---- Part 1: pick-position error
    designs = [
        ("A", "FFC vs ESPN, 5 drafts", YEARS, ["FFC", "ESPN", "mean(FFC,ESPN)"]),
        ("Aclean", "FFC vs ESPN, the 2 drafts whose FFC window closed before draft day (2020, 2023)",
         CLEAN_FFC_YEARS, ["FFC", "ESPN", "mean(FFC,ESPN)"]),
        ("B", "with Sleeper, 3 drafts (2022, 2024, 2025)", SLEEPER_YEARS,
         ["FFC", "ESPN", "Sleeper", "mean(FFC,ESPN)", "mean3", "median3", "min3", "FFC>Sleeper>ESPN"]),
        ("C", "with FantasyPros consensus, 4 drafts (2020, 2022, 2024, 2025)", FPAVG_YEARS,
         ["FFC", "ESPN", "FP_AVG", "mean(FFC,ESPN)"]),
    ]
    all_err, all_boot = [], []
    T.append("## Part 1: pick-position error (drafted QB/RB/WR/TE)\n")
    for code, label, yrs, srcs in designs:
        for common, setname in ((True, "common"), (False, "fallback")):
            df = pick_rows(pk, src, yrs, srcs, common, not common)
            et = err_table(df, srcs, f"{code} {setname}")
            all_err.append(et)
            wide = et.pivot_table(index=["band", "n"], columns="source", values="mae", sort=False).reset_index()
            tab = md(wide, ["band", "n"] + srcs)
            T.append(f"### {code}: {label} | {setname} set\n\nMAE, picks:\n\n{tab}\n")
            V[f"{code}_{setname}_mae_table"] = tab
            sp = et[et.band == "all"]
            T.append(md(sp, ["source", "median_ae", "bias_pick_minus_adp", "spearman"], {"spearman": ".3f"}) + "\n")
            for m in srcs:
                r = sp[sp.source == m].iloc[0]
                V[f"{code}_{setname}_bias_{m}"] = f"{r.bias_pick_minus_adp:+.1f}"
            # per-draft MAE, all rounds
            py = []
            for y in yrs:
                dy = df[df.year == y]
                py.append({"year": y, "n": len(dy), **{m: (dy.overall - dy[m]).abs().mean() for m in srcs}})
            py = pd.DataFrame(py)
            V[f"{code}_{setname}_perdraft"] = md(py, ["year", "n"] + srcs)
            T.append("Per draft:\n\n" + V[f"{code}_{setname}_perdraft"] + "\n")
            singles = [m for m in srcs if m in ("FFC", "ESPN", "Sleeper", "FP_AVG")]
            V[f"{code}_{setname}_wins_mean"] = int(sum(py["mean(FFC,ESPN)"] < py[singles].min(axis=1)))
            V[f"{code}_{setname}_ndrafts"] = len(py)
            # bootstraps
            rows = []
            comps = [(m, "FFC") for m in srcs if m != "FFC"]
            comps += [("mean(FFC,ESPN)", "ESPN")]
            if "mean3" in srcs:
                comps += [("mean3", "mean(FFC,ESPN)"), ("Sleeper", "ESPN")]
            if "FP_AVG" in srcs:
                comps += [("FP_AVG", "ESPN")]
            for a, b in comps:
                for band, bl in ((None, "all"), ((9, 12), "rd 9-12"), ((13, 16), "rd 13-16")):
                    t = boot_mae(df, a, b, rng, band)
                    rows.append({"set": f"{code} {setname}", "a": a, "b": b, "band": bl, "n": t[3],
                                 "diff": t[0], "lo": t[1], "hi": t[2], "unit": "players"})
                    V[f"{code}_{setname}_{a}-{b}_{bl}"] = ci(t)
                    V[f"{code}_{setname}_n_{bl}"] = t[3]
            for a, b in ((("mean(FFC,ESPN)", "FFC"), ("mean(FFC,ESPN)", "ESPN"), ("ESPN", "FFC"))
                         if len(yrs) >= 4 else ()):   # a draft-level bootstrap needs more than 2-3 drafts
                for band, bl in ((None, "all"), ((13, 16), "rd 13-16")):
                    t = boot_mae_drafts(df, a, b, rng, band)
                    rows.append({"set": f"{code} {setname}", "a": a, "b": b, "band": bl, "n": t[3],
                                 "diff": t[0], "lo": t[1], "hi": t[2], "unit": "drafts"})
                    V[f"{code}_{setname}_{a}-{b}_{bl}_drafts"] = ci(t)
            bt = pd.DataFrame(rows)
            all_boot.append(bt)
            T.append("Differences a - b (negative = a better), 95% CI:\n\n"
                     + md(bt, ["a", "b", "band", "n", "unit", "diff", "lo", "hi"]) + "\n")
            # per-draft rd 13-16 sign: mean vs ESPN
            if code == "A":
                d13 = df[df["round"] >= 13]
                s13 = [(y, (d13[d13.year == y].overall - d13[d13.year == y]["mean(FFC,ESPN)"]).abs().mean()
                        - (d13[d13.year == y].overall - d13[d13.year == y]["ESPN"]).abs().mean(),
                        int((d13.year == y).sum())) for y in yrs]
                V[f"A_{setname}_rd13_mean_vs_espn_perdraft"] = "; ".join(f"{y} {d:+.1f} (n={n})" for y, d, n in s13)
                V[f"A_{setname}_rd13_mean_beats_espn"] = sum(1 for _, d, _ in s13 if d < 0)
    pd.concat(all_err).to_csv(OUT / "pick_error.csv", index=False)
    pd.concat(all_boot).to_csv(OUT / "pick_error_bootstrap.csv", index=False)
    # headline MAEs
    pe = pd.concat(all_err)
    for code in ("A", "Aclean", "B", "C"):
        for setname in ("common", "fallback"):
            for band in ("all", "rd 13-16", "rd 9-12"):
                sub = pe[(pe.set == f"{code} {setname}") & (pe.band == band)]
                for r in sub.itertuples():
                    V[f"{code}_{setname}_{band}_mae_{r.source}"] = f"{r.mae:.1f}"

    # 2024 sensitivity: Sleeper captured after the draft
    df = pick_rows(pk, src, [2024], ["Sleeper", "Sleeper_after", "FFC", "ESPN"], True, False)
    V["sleeper_after_line"] = ", ".join(f"{m} {(df.overall - df[m]).abs().mean():.1f}"
                                        for m in ["Sleeper", "Sleeper_after", "FFC", "ESPN"]) + f" (n={len(df)})"
    T.append("2024 Sleeper captured 08-12 vs 08-26 (after the draft), MAE: " + V["sleeper_after_line"] + "\n")

    # ---- tail calibration
    cal = []
    for m in ("FFC", "ESPN", "Sleeper", "FP_AVG"):
        for lo, hi in ((1, 120), (121, 144), (145, 168), (169, 192), (193, 999)):
            n = drafted = 0
            for y in YEARS:
                if m not in src[y]:
                    continue
                d = pk[(pk.year == y) & pk.key.notna()]
                actual = set(d.key)
                for k, v in src[y][m].items():
                    if POS.get((y, k)) in SKILL and lo <= round(v) <= hi:
                        n += 1
                        drafted += k in actual
            if n:
                cal.append({"source": m, "source ADP": f"{lo}-{hi if hi < 999 else '+'}",
                            "players": n, "share drafted": drafted / n})
    cal = pd.DataFrame(cal)
    cal.to_csv(OUT / "tail_calibration.csv", index=False)
    wide = cal.assign(cell=[f"{s:.0%} ({n})" for s, n in zip(cal["share drafted"], cal.players)]) \
        .pivot(index="source ADP", columns="source", values="cell").reindex(
            ["1-120", "121-144", "145-168", "169-192", "193-+"]).fillna("").reset_index()
    V["calibration_table"] = md(wide, ["source ADP", "FFC", "ESPN", "Sleeper", "FP_AVG"])
    T.append("## Tail calibration: share drafted (players)\n\n" + V["calibration_table"] + "\n")
    for r in cal.itertuples():
        V[f"cal_{r.source}_{r._2}"] = f"{r._4:.0%}"

    # ---- Part 2: still there at pick s
    T.append("## Part 2: still there at pick s (QB/RB/WR/TE)\n")
    seat_sets = [("all", lambda y: range(1, N_PICKS + 1))]
    if tid is not None:
        own = {y: sorted(pk[(pk.year == y) & (pk.team_id == tid)].overall.tolist()) for y in sorted(set(pk.year))}
        seat_sets.append(("own", lambda y: own[y]))
    V["have_owner"] = tid is not None
    av_rows, av_boot = [], []
    av_designs = [("A", YEARS, ["FFC", "ESPN", "mean(FFC,ESPN)"]),
                  ("B", SLEEPER_YEARS, ["FFC", "ESPN", "Sleeper", "mean(FFC,ESPN)", "mean3"])]
    for code, yrs, srcs in av_designs:
        for seats, fn in seat_sets:
            for common, setname in ((True, "common"), (False, "fallback")):
                A = availability(pk, src, yrs, srcs, fn, sdf, common)
                subsets = [("all rounds", A), ("rd 13-16", A[A["round"] >= 13])]
                late = A[A["round"] >= 13]
                if seats == "all" and code == "A":
                    subsets += [("rd 13-16, drafted players", late[late.drafted]),
                                ("rd 13-16, never-drafted players", late[~late.drafted]),
                                ("rd 13-16, ESPN ADP within FFC's ceiling", late[late.espn_within_ffc_ceiling])]
                rows = []
                for sname, S in subsets:
                    t = avail_table(S, srcs, f"{code} {seats} {setname} {sname}")
                    t["subset"] = sname
                    rows.append(t)
                    for r in t.itertuples():
                        V[f"av_{code}_{seats}_{setname}_{sname}_{r.source}_brier"] = f"{r.brier:.3f}"
                        V[f"av_{code}_{seats}_{setname}_{sname}_{r.source}_acc"] = f"{r.accuracy:.0%}"
                        V[f"av_{code}_{seats}_{setname}_{sname}_pairs"] = f"{r.pairs:,}"
                        V[f"av_{code}_{seats}_{setname}_{sname}_slots"] = r.slots
                        V[f"av_{code}_{seats}_{setname}_{sname}_share"] = f"{r.share_available:.0%}"
                    comps = [(m, "FFC") for m in srcs if m != "FFC"] + [("ESPN", "mean(FFC,ESPN)")]
                    if "mean3" in srcs:
                        comps += [("mean3", "mean(FFC,ESPN)")]
                    for a, b in comps:
                        tb = boot_avail(S, a, b, rng, "brier")
                        av_boot.append({"set": f"{code} {seats} {setname}", "subset": sname, "a": a, "b": b,
                                        "pairs": tb[3], "brier_diff": tb[0], "lo": tb[1], "hi": tb[2]})
                        V[f"avb_{code}_{seats}_{setname}_{sname}_{a}-{b}"] = ci(tb, 3)
                    # per-draft Brier differences ESPN - mean
                    per = []
                    for y in yrs:
                        Sy = S[S.year == y]
                        if len(Sy):
                            per.append((y, ((Sy["prob_ESPN"] - Sy.y) ** 2).mean()
                                        - ((Sy["prob_mean(FFC,ESPN)"] - Sy.y) ** 2).mean()))
                    V[f"avper_{code}_{seats}_{setname}_{sname}"] = "; ".join(f"{y} {d:+.3f}" for y, d in per)
                    V[f"avperwins_{code}_{seats}_{setname}_{sname}"] = sum(1 for _, d in per if d < 0)
                tab = pd.concat(rows)
                av_rows.append(tab)
                T.append(f"### {code} | {seats} seats | {setname} set\n\n"
                         + md(tab, ["subset", "source", "slots", "pairs", "share_available", "accuracy", "brier"],
                              {"share_available": ".2f", "accuracy": ".3f", "brier": ".4f"}) + "\n")
    pd.concat(av_rows).to_csv(OUT / "availability.csv", index=False)
    avb = pd.DataFrame(av_boot)
    avb.to_csv(OUT / "availability_bootstrap.csv", index=False)
    T.append("### Brier differences a - b (negative = a better), 95% CI, players resampled within draft\n\n"
             + md(avb, ["set", "subset", "a", "b", "pairs", "brier_diff", "lo", "hi"],
                  {"brier_diff": ".4f", "lo": ".4f", "hi": ".4f"}) + "\n")

    # ---- 2026 board
    b = board_2026()
    if b is not None:
        bb = b[b.ADP.notna()]
        ge, gs = (bb.ADP - bb.ESPN_Rank).abs(), (bb.ADP - bb.Sleeper_Rank).abs()
        V.update({"b26_rows": len(b), "b26_ffc": int(b.ADP.notna().sum()), "b26_maxffc": f"{bb.ADP.max():.1f}",
                  "b26_gap_e": int((ge > 36).sum()), "b26_gap_s": int((gs > 36).sum()),
                  "b26_gap_any": int(((ge > 36) | (gs > 36)).sum()),
                  "b26_espn_only": int((b.ADP.isna() & b.ESPN_Rank.notna()).sum())})
        T.append(f"## 2026 board\n\n{json.dumps({k: v for k, v in V.items() if k.startswith('b26')})}\n")
    V["league_2026"] = "present" if (ESPN / "league_2026.json").exists() else "absent"

    (OUT / "tables.md").write_text("\n".join(T) + "\n")
    (OUT / "headline.json").write_text(json.dumps(V, indent=1, sort_keys=True, default=str) + "\n")
    tmpl = HERE / "readme_template.md"
    if tmpl.exists():
        (HERE / "README.md").write_text(re.sub(r"<<(.+?)>>", lambda m: str(V[m.group(1)]), tmpl.read_text()))
    print(f"wrote {OUT} and README.md")


if __name__ == "__main__":
    main()
