#!/usr/bin/env python3
"""Where the points were: this league's regular seasons, 2018-2026. Read-only, prints and writes out/levers.json.

  nice .venv-league-sim/bin/python research/win-plan-2027/levers.py      # after fetch_private.py and fetch_public.py

PREREGISTRATION (written 2026-12-21 before any number below was computed; known beforehand: the 2026
post-mortem, TE -41 and K -40 against the average team, and finding 12's 2024-25 record).

Sample: weeks 1..13 (2018-20) or 1..14 (2021-26), every team. "Owner" = the owner's team that season.
Availability: a player is available to a team in week w if no OTHER team held him in week w. That counts
players nobody wanted plus the team's own, so no waiver race is assumed won. Closing lines are used; the
owner would act on slightly older ones. A policy may not see week-w results: a pick who sits scores 0.

Primary tests, policy points minus the points actually started in that slot, per season:
  P1 K    available kicker whose team has the highest implied total, among those who kicked in their
          team's latest game (week 1: who kicked in week 1).
  P2 DST  available defense facing the lowest opponent implied total.
  P3 TE   available TE, not Out/Doubtful, team playing, with most targets a game over his last 3 games
          this season. Week 1 keeps the actual starter.
  P4 ECR  QB, 2 RB, 2 WR, TE and RB/WR flex set by the last Tuesday-Saturday FantasyPros consensus from the
          team's own week-w roster, bye and Out/Doubtful excluded; needs an archived snapshot (2020 on).
          The archive is PPR and this league is standard, so P4 is a handicapped version of the rule.
League (the main evidence): mean of all 12 teams per season, 95% t interval with seasons as the unit.
AMENDED before any run: only 2024-26 can be attributed to the owner, so "owner" = 2024-26, three seasons, too few for a season-level interval. Owner
intervals use weeks as the unit (about 42) and are per season. Holm over
the four owner tests and, separately, over the four league tests.

Secondary, labelled as such: P3b TE by points a game over the last 4; P3c TE by implied total among those
with 4+ targets a game; P1b keep the drafted kicker is not testable here; P4b drops players who sat
(what a Sunday-morning check would add).
AMENDMENT 2, after a first run whose summed starters missed 1,096 of 1,476 official scores: ESPN returns only
final rosters before 2024, so everything that needs weekly rosters (P1-P4, S1, S2) is 2024-26, three
seasons and 504 team-weeks. That run is void. The amendment was written after reading only its S1-S4 lines; its P1-P4 lines were printed
by accident before the first valid run, and no rule or test was changed afterwards. S3 and S4 use official scores and stand on all nine seasons. League tests now use the league-average difference
per week as the unit (about 42 weeks), scaled to a 14-week season.
  S5 (added here, exploratory) carries K, DST and TE to 2018-26 with a proxy for availability: the 12
     (TE 14) best by season-to-date points a game count as owned, the policy picks among the rest, and the
     comparison is the mean score of the owned group. Weeks 2 on. Season is the unit.
  S6 (added after P1-S5 were read, declared before it was run; exploratory, 2018-26, all teams): Spearman with
     all-play inside each season, averaged over nine seasons, for nine things: RBs in rounds 1-4, first QB
     round, first TE round, first K round, first DST round, draft slot, pickups, and two that are outcomes, not
     choices: weeks without a game from the first six picks, and the same picks' points. Holm over the
     seven choices. Also points from rounds 1-3, 4-8 and 9-16: top three teams minus the other nine.
     And the level of S1's parts: what the average team's moves added.
  S1 decomposition of skill points into draft (hindsight-best lineup of own draftees), moves (best lineup of
     the real roster minus that) and lineup (actual minus best); plus K and DST. Share of the within-season
     variance of points-for = cov(part, PF)/var(PF); interval by resampling team-seasons. Top three teams by
     all-play minus the other nine, same parts.
  S2 dead starts: started players with no game played (bye, or no stats and no snaps). Cost = points of the
     best eligible bench player by season-to-date average who did play.
  S3 all-play expected wins, luck = actual - expected, wins per +10 points a season.
  S4 chance: (a) is the owner's mean all-play rank different from uniform (exact by simulation, two-sided);
     (b) is any manager effect present: between-manager variance of all-play against 20,000 shuffles of
     managers within season; (c) is the owner's season-to-season swing larger than other managers';
     (d) what the top two all-play teams did the next season (in the code before the first run).
"""
import json, math, random, statistics as st, sys
from collections import defaultdict
from pathlib import Path
import polars as pl
RAW = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / ".cache/ff-win-plan-2027")
HERE = Path(__file__).resolve().parent; OUT = HERE / "out"; OUT.mkdir(exist_ok=True)
YEARS = range(2018, 2027); RY = range(2024, 2027); random.seed(2027)
AL = {"LAR": "LA", "WSH": "WAS", "JAC": "JAX", "OAK": "LV", "SD": "LAC", "STL": "LA", "ARZ": "ARI", "BLT": "BAL", "CLV": "CLE", "HST": "HOU"}
T = lambda t: AL.get(t, t)
sys.path.insert(0, str(HERE.parents[1] / "engine/weekly"))
from common import ESPN_PRO_TEAMS  # noqa: E402
norm = lambda s: "".join(c for c in s.lower().replace(" jr.", "").replace(" sr.", "").replace(" iii", "").replace(" ii", "").replace(" iv", "") if c.isalpha())

# ---------------------------------------------------------------- inputs
S = {y: json.loads((RAW / f"season_{y}.json").read_text()) for y in YEARS}
W = {y: range(1, min(S[y]["reg"], 14) + 1) for y in YEARS}
wk = {(y, w): json.loads((RAW / f"wk_{y}_{w:02d}.json").read_text()) for y in YEARS for w in W[y]}
for d in wk.values(): d["ros"] = {int(t): r for t, r in d["ros"].items()}; d["info"] = {int(i): v for i, v in d["info"].items()}
imp, play = {}, defaultdict(set)
for g in pl.read_parquet(RAW / "nfl_games.parquet").iter_rows(named=True):
    y, w, h, a = g["season"], g["week"], T(g["home_team"]), T(g["away_team"]); play[y, w] |= {h, a}
    if g["spread_line"] is not None and g["total_line"] is not None:
        imp[y, w, h] = (g["total_line"] + g["spread_line"]) / 2; imp[y, w, a] = (g["total_line"] - g["spread_line"]) / 2
        imp[y, w, h, "opp"], imp[y, w, a, "opp"] = imp[y, w, a], imp[y, w, h]
ids = pl.read_parquet(RAW / "ids.parquet")
e2g, f2e = {}, {}
for r in ids.iter_rows(named=True):
    e, g, f = r.get("espn_id"), r.get("gsis_id"), r.get("fantasypros_id")
    if e and str(e) not in ("NA", "None"):
        e = int(float(e))
        if g and g != "NA": e2g[e] = g
        if f and str(f) not in ("NA", "None"): f2e[str(int(float(f)))] = e
nm = {}; row = defaultdict(dict)   # gsis -> (y) -> week -> row
for r in pl.read_parquet(RAW / "nfl_week.parquet").iter_rows(named=True):
    if r["position"] is None or r["player_display_name"] is None: continue
    row[r["player_id"], r["season"]][r["week"]] = r; nm[norm(r["player_display_name"]), r["season"]] = r["player_id"]
snap = {(r["season"], r["week"], norm(r["player"])) for r in pl.read_parquet(RAW / "snaps.parquet").iter_rows(named=True) if (r["offense_snaps"] or 0) > 0}
out = {(r["season"], r["week"], r["gsis_id"]) for r in pl.read_parquet(RAW / "nfl_inj.parquet").iter_rows(named=True) if r["report_status"] in ("Out", "Doubtful")}

def gs(i, y):
    n = next((d["info"][i][0] for d in (wk[y, w] for w in W[y]) if i in d["info"]), "")
    g = e2g.get(i); return g if g and (g, y) in row else nm.get((norm(n), y))
GS = {}
def G(i, y):
    if (i, y) not in GS: GS[i, y] = gs(i, y)
    return GS[i, y]
P = lambda i, y, w: (wk[y, w]["info"].get(i) or [0, 0, 0])[2] or 0
POS = {(i, y): v[1] for (y, w), d in wk.items() for i, v in d["info"].items()}
NAME = {(i, y): v[0] for (y, w), d in wk.items() for i, v in d["info"].items()}
def team_of(i, y, w):
    """Team that week from nflverse (latest row at or before w, else first after); DST from its ESPN id."""
    if i < 0: return T(ESPN_PRO_TEAMS.get(-16000 - i))
    r = row.get((G(i, y), y)) or {}; b = [k for k in r if k <= w]
    return T(r[max(b)]["team"]) if b else (T(r[min(r)]["team"]) if r else None)
def played(i, y, w):
    if i < 0: return team_of(i, y, w) in play[y, w]
    return w in (row.get((G(i, y), y)) or {}) or (y, w, norm(NAME.get((i, y), ""))) in snap or P(i, y, w) != 0
isout = lambda i, y, w: (y, w, G(i, y)) in out
ME = {y: next((t["id"] for t in S[y]["teams"] if t["me"]), None) for y in YEARS}
TEAMS = {y: [t["id"] for t in S[y]["teams"]] for y in YEARS}
SL = {"RB/WR": "FLEX", "D/ST": "DST"}
def starters(y, w, t): return [(SL.get(s, s), i) for i, s in wk[y, w]["ros"][t] if s not in ("BE", "IR")]
slotpts = lambda y, w, t, ss: sum(P(i, y, w) for s, i in starters(y, w, t) if s in ss)
score = {}
for y in YEARS:
    for p, h, hp, a, ap in S[y]["sched"]:
        if p in W[y] and h and a: score[y, p, h] = hp; score[y, p, a] = ap; score[y, p, h, "opp"] = a; score[y, p, a, "opp"] = h
bad = [(y, w, t) for y in RY for w in W[y] for t in TEAMS[y] if abs(sum(P(i, y, w) for _, i in starters(y, w, t)) - score[y, w, t]) > .05]

# ---------------------------------------------------------------- statistics
TQ = {3: 3.182, 2: 4.303, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306}
def tci(v):
    n = len(v); m = st.mean(v); s = st.stdev(v) / math.sqrt(n); q = TQ.get(n - 1, 2.02)
    return dict(mean=round(m, 1), lo=round(m - q * s, 1), hi=round(m + q * s, 1), n=n, t=round(m / s, 2), p=tp(m / s, n - 1), by=[round(x, 1) for x in v])
def tp(t, df):   # two-sided t p-value by Simpson integration
    c = math.gamma((df + 1) / 2) / math.sqrt(df * math.pi) / math.gamma(df / 2); f = lambda x: c * (1 + x * x / df) ** (-(df + 1) / 2)
    N = 2000; b = abs(t); h = b / N; a = h / 3 * (f(0) + f(b) + sum((4 if k % 2 else 2) * f(k * h) for k in range(1, N)))
    return round(max(0, 1 - 2 * a), 4)
def holm(d):
    r = {}; m = 0
    for k, (n, p) in enumerate(sorted(d.items(), key=lambda x: x[1])): m = max(m, min(1, p * (len(d) - k))); r[n] = round(m, 3)
    return r

# ---------------------------------------------------------------- policies P1-P3
def avail(y, w, t, pos):
    held = {i for u, r in wk[y, w]["ros"].items() if u != t for i, _ in r}
    return [i for i, v in wk[y, w]["info"].items() if v[1] == pos and i not in held]
def lastk(i, y, w, k, key):
    r = row.get((G(i, y), y)) or {}; ws = sorted(x for x in r if x < w)[-k:]
    return st.mean(key(r[x], x) for x in ws) if ws else None
teamgames = lambda y, tm: [w for w in range(1, 19) if tm in play[y, w]]
def pick_K(y, w, t):
    c = []
    for i in avail(y, w, t, "K"):
        r = row.get((G(i, y), y)) or {}; ks = [x for x in r if (r[x]["fg_att"] or 0) + (r[x]["pat_att"] or 0) > 0]
        b = [x for x in ks if x < w] if w > 1 else [x for x in ks if x == 1]
        if not b: continue
        x = max(b); tm = T(r[x]["team"])
        if w > 1 and x != max([g for g in teamgames(y, tm) if g < w], default=0): continue
        if (y, w, tm) in imp and not isout(i, y, w): c.append((imp[y, w, tm], -i, i))
    return max(c)[2] if c else None
def pick_D(y, w, t):
    c = [(imp[y, w, team_of(i, y, w), "opp"], i) for i in avail(y, w, t, "DST") if (y, w, team_of(i, y, w), "opp") in imp]
    return min(c)[1] if c else None
def pick_TE(y, w, t, how):
    if w == 1: return next((i for s, i in starters(y, w, t) if s == "TE"), None)
    c = []
    for i in avail(y, w, t, "TE"):
        tm = team_of(i, y, w)
        if tm not in play[y, w] or isout(i, y, w): continue
        tg = lastk(i, y, w, 3, lambda r, x: r["targets"] or 0)
        if tg is None: continue
        if how == "targets": c.append((tg, i))
        elif how == "points": c.append((lastk(i, y, w, 4, lambda r, x: P(i, y, x)), i))
        elif tg >= 4 and (y, w, tm) in imp: c.append((imp[y, w, tm], i))
    return max(c)[1] if c else next((i for s, i in starters(y, w, t) if s == "TE"), None)
POL = {"P1 K": ("K", pick_K), "P2 DST": ("DST", pick_D), "P3 TE targets": ("TE", lambda *a: pick_TE(*a, "targets")),
       "P3b TE points": ("TE", lambda *a: pick_TE(*a, "points")), "P3c TE implied": ("TE", lambda *a: pick_TE(*a, "implied"))}

# ---------------------------------------------------------------- P4 expert consensus
import datetime as dt
gd = defaultdict(list)
for r in pl.read_parquet(RAW / "nfl_games.parquet").iter_rows(named=True): gd[r["season"], r["week"]].append(r["gameday"])
sunday = {k: min((d for d in map(dt.date.fromisoformat, v) if d.weekday() == 6), default=None) for k, v in gd.items()}
PAGES = {"/nfl/rankings/qb.php": "QB", "/nfl/rankings/ppr-rb.php": "RB", "/nfl/rankings/ppr-wr.php": "WR", "/nfl/rankings/ppr-te.php": "TE", "/nfl/rankings/ppr-superflex.php": "OP"}
fp = pl.scan_parquet(RAW / "fpecr.parquet").filter(pl.col("fp_page").is_in(list(PAGES)) & pl.col("page_type").str.starts_with("weekly")).select("fp_page", "player", "id", "ecr", "scrape_date").collect()
scr = sorted(set(fp["scrape_date"])); bydate = defaultdict(list)
for r in fp.iter_rows(named=True): bydate[r["scrape_date"]].append(r)
ECR = {}
for (y, w) in [k for k in wk if k[0] in RY]:
    s = sunday.get((y, w)); c = [d for d in scr if s and s - dt.timedelta(5) <= dt.date.fromisoformat(d) < s]
    if not c: continue
    m = {}; byname = {(norm(v[0]), v[1]): i for i, v in wk[y, w]["info"].items()}
    for r in bydate[c[-1]]:
        pg = PAGES[r["fp_page"]]; i = f2e.get(str(r["id"]))
        if i is None or (i, y) not in POS: i = next((byname[norm(r["player"]), q] for q in ([pg] if pg != "OP" else ["RB", "WR"]) if (norm(r["player"]), q) in byname), None)
        if i is not None: m[i, "OP" if pg == "OP" else "POS"] = r["ecr"]
    ECR[y, w] = m
def ecr_lineup(y, w, t, known_inactive=False):
    m = ECR[y, w]; act = {i for _, i in starters(y, w, t)}
    R = [i for i, _ in wk[y, w]["ros"][t] if POS.get((i, y)) in ("QB", "RB", "WR", "TE")]
    R = [i for i in R if team_of(i, y, w) in play[y, w] and not isout(i, y, w) and (not known_inactive or played(i, y, w))]
    k = lambda i, q: (m.get((i, q), 999), i not in act, i)
    use = []
    for pos, n in (("QB", 1), ("RB", 2), ("WR", 2), ("TE", 1)): use += sorted((i for i in R if POS[i, y] == pos), key=lambda i: k(i, "POS"))[:n]
    use += sorted((i for i in R if POS[i, y] in ("RB", "WR") and i not in use), key=lambda i: k(i, "OP"))[:1]
    return use
SK = ("QB", "RB", "WR", "TE", "FLEX")

# ---------------------------------------------------------------- run the primary tests
D = defaultdict(lambda: defaultdict(float)); WD = defaultdict(dict); N4 = defaultdict(int); changed = defaultdict(int)
if bad: sys.exit(f"{len(bad)} team-weeks do not sum to the official score")
for (y, w) in [k for k in wk if k[0] in RY]:
    for t in TEAMS[y]:
        for n, (s, f) in POL.items():
            i = f(y, w, t); x = (P(i, y, w) if i is not None else 0) - slotpts(y, w, t, (s,)); D[n][y, t] += x; WD[n][y, w, t] = x
        if (y, w) in ECR:
            a = slotpts(y, w, t, SK); N4[y, t] += 1
            for n, k in (("P4 ECR", False), ("P4b ECR, inactives known", True)):
                u = ecr_lineup(y, w, t, k); x = sum(P(i, y, w) for i in u) - a; D[n][y, t] += x; WD[n][y, w, t] = x
            changed[y, t] += len(set(ecr_lineup(y, w, t)) - {i for _, i in starters(y, w, t)})
for n in ("P4 ECR", "P4b ECR, inactives known"):   # scale to a full regular season
    for k in list(D[n]): D[n][k] *= len(W[k[0]]) / N4[k]
res = {"score mismatches": len(bad), "team-weeks": sum(len(W[y]) * 12 for y in RY), "ecr weeks": {y: sum((y, w) in ECR for w in W[y]) for y in RY}}
res["policy"] = {}
for n in D:
    ys = [y for y in YEARS if any((y, t) in D[n] for t in TEAMS[y])]
    o = tci([v * 14 for (y, w, t), v in WD[n].items() if ME[y] == t]); o["unit"] = "weeks"; o["by"] = {y: round(D[n][y, ME[y]], 1) for y in ys if ME[y]}
    res["policy"][n] = {"owner": o, "league": tci([14 * st.mean(WD[n][y, w, t] for t in TEAMS[y]) for y, w in sorted({k[:2] for k in WD[n]})])}
    res["policy"][n]["league"].update(unit="weeks", by={y: round(st.mean(D[n][y, t] for t in TEAMS[y]), 1) for y in ys})
prim = ("P1 K", "P2 DST", "P3 TE targets", "P4 ECR")
for who in ("owner", "league"):
    for n, p in holm({n: res["policy"][n][who]["p"] for n in prim}).items(): res["policy"][n][who]["holm"] = p
res["ecr swaps per week"] = {"owner": round(sum(changed[y, ME[y]] for y in YEARS if ME[y]) / max(1, sum(N4[y, ME[y]] for y in YEARS if ME[y])), 2), "league": round(sum(changed.values()) / sum(N4.values()), 2)}

# ---------------------------------------------------------------- S3 all-play and luck
ap, luck, wins = {}, {}, {}
def allplay(y, t, add=0): return sum(sum((score[y, w, t] + add > score[y, w, o]) + .5 * (score[y, w, t] + add == score[y, w, o]) for o in TEAMS[y] if o != t) / 11 for w in W[y])
for y in YEARS:
    for t in TEAMS[y]:
        ap[y, t] = allplay(y, t); wins[y, t] = sum((score[y, w, t] > score[y, w, score[y, w, t, "opp"]]) + .5 * (score[y, w, t] == score[y, w, score[y, w, t, "opp"]]) for w in W[y]); luck[y, t] = wins[y, t] - ap[y, t]
pf = {(y, t): sum(score[y, w, t] for w in W[y]) for y in YEARS for t in TEAMS[y]}
res["wins per +10 pts a season"] = round(st.mean(allplay(y, t, 20 / len(W[y])) - allplay(y, t, -20 / len(W[y])) for y in YEARS for t in TEAMS[y]) / 4, 3)
res["luck sd wins"] = round(st.pstdev(luck.values()), 2); res["allplay sd wins"] = round(math.sqrt(st.mean((ap[y, t] - len(W[y]) / 2) ** 2 for y, t in ap)), 2)

# ---------------------------------------------------------------- S1 decomposition, S2 dead starts
def best(idl, y, w):
    by = defaultdict(list)
    for i in idl: by[POS.get((i, y))].append(max(P(i, y, w), 0))
    for v in by.values(): v.sort(reverse=True)
    return sum(sum(by[p][:n]) for p, n in (("QB", 1), ("RB", 2), ("WR", 2), ("TE", 1))) + max(by["RB"][2:3] + by["WR"][2:3] + [0])
parts = {}; dead = defaultdict(lambda: [0, 0, 0.0])
for y in RY:
    for t in TEAMS[y]:
        dr = [i for _, i, o in S[y]["draft"] if o == t]; a = r = o = 0
        for w in W[y]:
            o += best(dr, y, w); r += best([i for i, _ in wk[y, w]["ros"][t]], y, w); a += slotpts(y, w, t, SK)
            st_ = starters(y, w, t); need = defaultdict(int); use = {i for _, i in st_}
            for s, i in st_:
                if played(i, y, w): continue
                bye = team_of(i, y, w) not in play[y, w]; dead[y, t][0 if bye else 1] += 1
                el = {"FLEX": ("RB", "WR")}.get(s, (s,))
                c = [(st.mean([P(j, y, x) for x in W[y] if x < w and played(j, y, x)] or [0]), j) for j, sl in wk[y, w]["ros"][t] if j not in use and POS.get((j, y)) in el and played(j, y, w)]
                if c: j = max(c)[1]; use.add(j); dead[y, t][2] += P(j, y, w)
            dead[y, t][0] += 0; dead[y, t][1] += max(0, 9 - len(st_))   # an empty slot counts as dead too
        parts[y, t] = dict(draft=o, moves=r - o, lineup=a - r, K=sum(slotpts(y, w, t, ("K",)) for w in W[y]), DST=sum(slotpts(y, w, t, ("DST",)) for w in W[y]), TE=sum(slotpts(y, w, t, ("TE",)) for w in W[y]))
KS = ("draft", "moves", "lineup", "K", "DST"); dm = {}
for y in RY:
    for k in KS + ("TE", "PF"):
        g = {t: (pf[y, t] if k == "PF" else parts[y, t][k]) for t in TEAMS[y]}; m = st.mean(g.values())
        for t in g: dm[y, t, k] = g[t] - m
TS = [(y, t) for y in RY for t in TEAMS[y]]
def shares(ts):
    v = sum(dm[y, t, "PF"] ** 2 for y, t in ts); return {k: sum(dm[y, t, k] * dm[y, t, "PF"] for y, t in ts) / v for k in KS}
boot = [shares([random.choice(TS) for _ in TS]) for _ in range(4000)]
q = lambda v, a: sorted(v)[int(a * (len(v) - 1))]
top9 = {y: sorted(TEAMS[y], key=lambda t: -ap[y, t])[:3] for y in YEARS}
top = {y: sorted(TEAMS[y], key=lambda t: -ap[y, t])[:3] for y in RY}
res["parts"] = {k: {"share of PF variance": [round(x, 2) for x in (shares(TS)[k], q([b[k] for b in boot], .025), q([b[k] for b in boot], .975))],
    "sd pts": round(math.sqrt(st.mean(dm[y, t, k] ** 2 for y in RY for t in TEAMS[y])), 0),
    "top3 minus rest": tci([st.mean(dm[y, t, k] for t in top[y]) - st.mean(dm[y, t, k] for t in TEAMS[y] if t not in top[y]) for y in RY]),
    "owner minus average": tci([dm[y, ME[y], k] for y in RY if ME[y]])} for k in KS}
res["TE slot owner minus average"] = tci([dm[y, ME[y], "TE"] for y in RY if ME[y]])
acq = {(y, t["id"]): t["acq"] or 0 for y in YEARS for t in S[y]["teams"]}
def spear(a, b):
    rk = lambda v: [st.mean(k for k, z in enumerate(sorted(v)) if z == x) for x in v]; return st.correlation(rk(a), rk(b))
rho = lambda f, ys=YEARS: tci([spear([f(y, t) for t in TEAMS[y]], [ap[y, t] for t in TEAMS[y]]) * 100 for y in ys])
res["spearman x100 with all-play"] = {"pickups": rho(lambda y, t: acq[y, t]), "dead starts": rho(lambda y, t: sum(dead[y, t][:2]), RY), "luck (for scale)": rho(lambda y, t: luck[y, t])}
res["pickups"] = {"owner": [acq[y, ME[y]] for y in RY if ME[y]], "league mean": [round(st.mean(acq[y, t] for t in TEAMS[y])) for y in YEARS]}
res["dead starts"] = {"owner bye/dnp/bench pts": [[round(x) for x in dead[y, ME[y]]] for y in RY if ME[y]], "league bye/dnp/bench pts per team": [[round(st.mean(dead[y, t][k] for t in TEAMS[y]), 1) for k in range(3)] for y in RY]}
res["trades per season"] = [sum(t["trades"] or 0 for t in S[y]["teams"]) / 2 for y in YEARS]

# ---------------------------------------------------------------- S5 proxy for K, DST, TE, 2018-26
prox = defaultdict(lambda: defaultdict(list))
for (y, w) in wk:
    if w == 1: continue
    for pos, n in (("K", 12), ("DST", 12), ("TE", 14)):
        ppg = {}
        for i in {i for x in W[y] if x < w for i, v in wk[y, x]["info"].items() if v[1] == pos}:
            v = [P(i, y, x) for x in W[y] if x < w and played(i, y, x)]
            if v and team_of(i, y, w) in play[y, w] and not isout(i, y, w) and (pos == "DST" or max([x for x in (row.get((G(i, y), y)) or {}) if x < w], default=0) >= w - 2): ppg[i] = (st.mean(v), i)
        o = sorted(ppg, key=ppg.get, reverse=True); own_, free = o[:n], o[n:]
        tm = lambda i: team_of(i, y, w)
        if pos == "TE": key = lambda i: (lastk(i, y, w, 3, lambda r, x: r["targets"] or 0) or 0, i)
        elif pos == "K": key = lambda i: (imp.get((y, w, tm(i)), -1), i)
        else: key = lambda i: (-imp.get((y, w, tm(i), "opp"), 99), i)
        if free: prox[pos][y].append(P(max(free, key=key), y, w) - st.mean(P(i, y, w) for i in own_)); prox[pos + " best-matchup owned"][y].append(P(max(own_, key=key), y, w) - st.mean(P(i, y, w) for i in own_))
res["S5 proxy, streamer minus mean owned starter, per 14 weeks"] = {k: tci([14 * st.mean(v[y]) for y in YEARS]) for k, v in prox.items()}

# ---------------------------------------------------------------- S6 what top teams did
F, RD = {}, {}
for y in YEARS:
    for t in TEAMS[y]:
        dr = [i for _, i, o in sorted(S[y]["draft"]) if o == t]; ps = [POS.get((i, y)) for i in dr]; first = lambda p: ps.index(p) + 1 if p in ps else 17
        tot = lambda i: sum(P(i, y, w) for w in W[y])
        F[y, t] = {"RBs in rounds 1-4": ps[:4].count("RB"), "first QB round": first("QB"), "first TE round": first("TE"), "first K round": first("K"), "first DST round": first("DST"),
                   "draft slot": [o for _, _, o in sorted(S[y]["draft"])[:12]].index(t) + 1, "pickups": acq[y, t],
                   "OUTCOME missed weeks, first six picks": sum(not played(i, y, w) for i in dr[:6] for w in W[y]), "OUTCOME points, first six picks": sum(map(tot, dr[:6]))}
        RD[y, t] = [sum(map(tot, dr[a:b])) for a, b in ((0, 3), (3, 8), (8, 16))]
res["S6 spearman x100 with all-play"] = {k: rho(lambda y, t: F[y, t][k]) for k in F[2018, TEAMS[2018][0]]}
ch = {k: v["p"] for k, v in res["S6 spearman x100 with all-play"].items() if not k.startswith("OUTCOME")}
for k, p in holm(ch).items(): res["S6 spearman x100 with all-play"][k]["holm"] = p
res["S6 top3 minus rest, points by round"] = {n: tci([st.mean(RD[y, t][k] for t in top9[y]) - st.mean(RD[y, t][k] for t in TEAMS[y] if t not in top9[y]) for y in YEARS]) for k, n in enumerate(("1-3", "4-8", "9-16"))}
res["S6 owner missed weeks, first six picks"] = [[F[y, ME[y]]["OUTCOME missed weeks, first six picks"], round(st.mean(F[y, t]["OUTCOME missed weeks, first six picks"] for t in TEAMS[y]), 1)] for y in RY]
res["S6 owner points by round minus average"] = {y: [round(RD[y, ME[y]][k] - st.mean(RD[y, t][k] for t in TEAMS[y])) for k in range(3)] for y in RY}
res["S6 level of parts, league mean per season"] = {k: round(st.mean(parts[y, t][k] for y, t in parts)) for k in KS}

# ---------------------------------------------------------------- S4 chance
own = [y for y in YEARS if ME[y]]; frac = lambda y, t: ap[y, t] / len(W[y])
rank = {y: 1 + sum(ap[y, t] > ap[y, ME[y]] for t in TEAMS[y]) for y in own}
res["owner"] = [dict(season=y, wins=wins[y, ME[y]], games=len(W[y]), allplay_wins=round(ap[y, ME[y]], 1), luck=round(luck[y, ME[y]], 1), allplay_rank=rank[y], pf_rank=1 + sum(pf[y, t] > pf[y, ME[y]] for t in TEAMS[y])) for y in own]
m = st.mean(rank.values()); sims = [st.mean(random.randint(1, 12) for _ in own) for _ in range(100000)]
res["chance a: owner mean all-play rank"] = dict(mean=round(m, 2), null=6.5, p=round(sum(abs(s - 6.5) >= abs(m - 6.5) - 1e-9 for s in sims) / len(sims), 4))
for ys, l_ in ((own, "all"),):
    v = [frac(y, ME[y]) for y in ys]; res[f"owner all-play fraction, {l_}"] = [round(st.mean(v), 3), round(st.stdev(v), 3)]
mg = defaultdict(dict)
for y in YEARS:
    for t in S[y]["teams"]:
        if t["mgr"]: mg[t["mgr"]][y] = frac(y, t["id"])
def between(lab):
    d = defaultdict(list)
    for (y, m_), v in lab.items(): d[m_].append(v)
    return sum(len(v) * (st.mean(v) - .5) ** 2 for v in d.values())
lab = {(y, m_): v for m_, d in mg.items() for y, v in d.items()}; obs = between(lab); hit = 0; R = 20000
for _ in range(R):
    s = {}
    for y in YEARS:
        ks = [k for k in lab if k[0] == y]; vs = [lab[k] for k in ks]; random.shuffle(vs); s.update(zip(ks, vs))
    hit += between(s) >= obs - 1e-12
pairs = [(d[y], d[y + 1]) for d in mg.values() for y in d if y + 1 in d]
sw = {m_: st.mean(abs(d[y] - d[y + 1]) for y in d if y + 1 in d) for m_, d in mg.items() if sum(y + 1 in d for y in d) >= 2}
mem = next((t["mgr"] for t in S[2026]["teams"] if t["me"]), None)
res["chance b: manager effect"] = dict(managers=len(mg), p=hit / R, year_to_year_r=round(st.correlation(*zip(*pairs)), 2), pairs=len(pairs))
mean_rank = sorted(((st.mean(d.values()), m_) for m_, d in mg.items() if len(d) >= 3), reverse=True)
res["owner among long-serving managers"] = [1 + [m_ for _, m_ in mean_rank].index(mem) if mem in dict((b, a) for a, b in mean_rank) else None, len(mean_rank)]
nxt = [(round(d[y], 3), round(d[y + 1], 3)) for y in YEARS for m_, d in mg.items() if y in d and y + 1 in d and sum(lab[y, k] > d[y] for k in mg if (y, k) in lab) < 2]
res["chance d: next season of top-two all-play teams"] = dict(n=len(nxt), mean_next=round(st.mean(b for _, b in nxt), 3), mean_now=round(st.mean(a for a, _ in nxt), 3), below_half_next=sum(b < .5 for _, b in nxt), next_values=sorted(b for _, b in nxt))
res["chance c: owner swing"] = dict(owner=round(sw.get(mem, float("nan")), 3), others=[round(x, 3) for x in sorted(v for k, v in sw.items() if k != mem)])
(OUT / "levers.json").write_text(json.dumps(res, indent=1))
print(json.dumps(res, indent=1))
