#!/usr/bin/env python3
"""Forensics of the 2026 draft and regular season (weeks 1-14). Read-only.

  .venv-league-sim/bin/python research/season-review-2026/draft_forensics/fetch_private.py RAW_DIR
  .venv-league-sim/bin/python research/season-review-2026/draft_forensics/forensics.py RAW_DIR [section ...]

RAW_DIR holds league data and must be OUTSIDE the repo (this repo is public).
Sections: season usage turns waits swaps builds (default: all). Teams are printed as final-rank
numbers only. Nothing is written; output goes to stdout.
"""
import json, sys, statistics as st
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import norm  # noqa: E402
REPO = HERE.parents[2]
RAW = Path(sys.argv[1]).resolve()
if REPO in RAW.parents: sys.exit("RAW_DIR must be outside the repo")
SECT = set(sys.argv[2:]) or {"season", "usage", "turns", "waits", "swaps", "builds"}
WEEKS = range(1, 15)
load = lambda p: json.loads(Path(p).read_text())
meta = load(RAW / "teams.json"); ME = meta["my"]
teams = [t["id"] for t in meta["teams"]]
rec = {t["id"]: t["record"] for t in meta["teams"]}
order = sorted(teams, key=lambda t: (-rec[t]["wins"], -rec[t]["pointsFor"]))
seed = {t: i + 1 for i, t in enumerate(order)}
ros = {w: {int(k): v for k, v in load(RAW / f"ros{w:02d}.json").items()} for w in WEEKS}
pts, info = defaultdict(dict), {}
for w in WEEKS:
    for p in load(RAW / f"pts{w:02d}.json"):
        info.setdefault(p["id"], p); pts[p["id"]][w] = p["espn_actual"]
    for r in ros[w].values():
        for p in r: info.setdefault(p["id"], p); pts[p["id"]].setdefault(w, p["espn_actual"])
draft = load(RAW / "draft.json")
owner_of = {d["player_id"]: d["team_id"] for d in draft}
pick_of = {d["player_id"]: d["overall"] for d in draft}
mine = [d["overall"] for d in draft if d["team_id"] == ME]
tot = lambda i: sum(v or 0 for v in pts[i].values())
P = lambda i, w: pts[i].get(w) or 0
sched = [m for m in load(RAW / "schedule.json") if m["period"] in WEEKS]
score = defaultdict(dict)
for m in sched:
    score[m["home_id"]][m["period"]] = m["home_pts"]; score[m["away_id"]][m["period"]] = m["away_pts"]
SKILL = ["QB", "RB", "WR", "TE", "FLEX"]
SLOT = {"RB/WR": "FLEX", "QB": "QB", "RB": "RB", "WR": "WR", "TE": "TE", "K": "K", "DST": "DST", "D/ST": "DST"}
starters = lambda t, w: [(SLOT[p["slot_name"]], p["id"]) for p in ros[w][t] if p["slot_name"] in SLOT]

def best_skill(ids, w):
    """Hindsight-best QB/2RB/2WR/TE/flex from ids."""
    by = defaultdict(list)
    for i in ids: by[info[i]["pos"]].append(P(i, w))
    for v in by.values(): v.sort(reverse=True)
    g = lambda pos, n: sum(max(x, 0) for x in by[pos][:n])
    flex = max(by["RB"][2:3] + by["WR"][2:3] + [0])
    return g("QB", 1) + g("RB", 2) + g("WR", 2) + g("TE", 1) + flex

def season():
    print("== final-rank rows; * = owner")
    bad = [(t, w) for t in teams for w in WEEKS if abs(sum(P(i, w) for _, i in starters(t, w)) - score[t][w]) > .01]
    print("team-weeks where summed starters != official score:", len(bad))
    # points by slot
    S = {t: defaultdict(float) for t in teams}; src = {t: defaultdict(float) for t in teams}
    D = {}
    for t in teams:
        for w in WEEKS:
            by = defaultdict(list)
            for s, i in starters(t, w):
                by[s].append(P(i, w)); src[t]["drafted" if owner_of.get(i) == t else "added"] += P(i, w)
                if s not in ("K", "DST"): src[t]["sk_drafted" if owner_of.get(i) == t else "sk_added"] += P(i, w)
            for s, v in by.items():
                v.sort(reverse=True)
                if s in ("RB", "WR"):
                    for k, x in enumerate(v): S[t][f"{s}{k+1}"] += x
                else: S[t][s] += v[0]
        dr = [i for i, o in owner_of.items() if o == t]
        actual = sum(P(i, w) for w in WEEKS for s, i in starters(t, w) if s not in ("K", "DST"))
        opt = sum(best_skill([p["id"] for p in ros[w][t]], w) for w in WEEKS)
        od = sum(best_skill(dr, w) for w in WEEKS)
        D[t] = dict(PF=sum(score[t].values()), draft=od, moves=opt - od, lineup=actual - opt, skill=actual, kdst=S[t]["K"] + S[t]["DST"])
    cols = ["QB", "RB1", "RB2", "WR1", "WR2", "FLEX", "TE", "DST", "K"]
    ref = {"owner": [ME], "league avg": teams, "seeds 1-3": order[:3], "seed 6": order[5:6]}
    print("\nPoints by slot, weeks 1-14 (RB1/WR1 = higher scorer that week)")
    print(f"{'':12}" + "".join(f"{c:>7}" for c in cols) + "   total")
    for n, ts in ref.items():
        v = [st.mean(S[t][c] for t in ts) for c in cols]; print(f"{n:12}" + "".join(f"{x:7.0f}" for x in v) + f"{sum(v):8.0f}")
    print(f"{'owner rank':12}" + "".join(f"{1+sum(S[t][c]>S[ME][c] for t in teams):7d}" for c in cols))
    print("\nPF = draft (hindsight-best skill lineup from own draftees) + moves (best from actual roster minus that) + lineup (actual minus best) + K/DST")
    ks = ["PF", "draft", "moves", "lineup", "kdst"]
    print(f"{'':12}" + "".join(f"{k:>8}" for k in ks))
    for t in order: print(f"{'#'+str(seed[t])+('*' if t==ME else ''):12}" + "".join(f"{D[t][k]:8.0f}" for k in ks) + f"   {rec[t]['wins']}-{rec[t]['losses']}")
    for n, ts in ref.items():
        print(f"owner - {n:11}" + "".join(f"{D[ME][k]-st.mean(D[t][k] for t in ts):8.0f}" for k in ks))
    print("owner ranks:", {k: 1 + sum(D[t][k] > D[ME][k] for t in teams) for k in ks})
    print("\nstarted points, drafted vs added (all / skill only)")
    for n, ts in ref.items(): print(f"{n:12}", {k: round(st.mean(src[t][k] for t in ts)) for k in ("drafted", "added", "sk_drafted", "sk_added")})
    print("\nAll-play: expected wins at own weekly scores vs actual")
    for t in order:
        e = sum(sum((score[t][w] > score[o][w]) + .5 * (score[t][w] == score[o][w]) for o in teams if o != t) for w in WEEKS)
        print(f"#{seed[t]}{'*' if t==ME else ' '} all-play {e:.1f}/154 = {e/11:.1f} wins; actual {rec[t]['wins']}; PF {rec[t]['pointsFor']:.0f}; PA {rec[t]['pointsAgainst']:.0f}")
    lossm = []; flip = 0
    for m in sched:
        if ME in (m["home_id"], m["away_id"]):
            w = m["period"]; o = m["away_id"] if m["home_id"] == ME else m["home_id"]; d = score[ME][w] - score[o][w]
            act = sum(P(i, w) for s, i in starters(ME, w) if s not in ("K", "DST")); up = best_skill([p["id"] for p in ros[w][ME]], w) - act
            oact = sum(P(i, w) for s, i in starters(o, w) if s not in ("K", "DST")); oup = best_skill([p["id"] for p in ros[w][o]], w) - oact
            if d < 0: lossm.append((round(-d), round(up), round(oup)))
    print("losses (margin, own hindsight bench gain, opponent's):", sorted(lossm))
    print("losses that a perfect skill lineup alone would have won:", sum(u > m for m, u, _ in lossm), "; with both sides perfect:", sum(u - o > m for m, u, o in lossm))
    # empty production from draftees
    print("\nTop-6-round picks: player-weeks with 0/bye/no score (max 84) and points")
    for t in order:
        ids = sorted((i for i, o in owner_of.items() if o == t), key=pick_of.get)[:6]
        z = sum(1 for i in ids for w in WEEKS if not pts[i].get(w)); print(f"#{seed[t]}{'*' if t==ME else ' '} blank weeks {z:3d}  points {sum(map(tot, ids)):.0f}  rounds 7-14 points {sum(tot(i) for i in sorted((i for i,o in owner_of.items() if o==t), key=pick_of.get)[6:14]):.0f}")

board = {norm(p["name"]): p for p in load(REPO / "webapp/fixtures/board_2026_std.json")["players"]}
num = lambda x: float(x) if x not in (None, "", "—") else None
def bd(i): return board.get(norm(info[i]["name"]), {})
adp = lambda i: num(bd(i).get("adp"))
espn = lambda i: num(bd(i).get("espn"))
def turns():
    pool = [i for i in info if bd(i) and info[i]["pos"] in ("QB", "RB", "WR", "TE") and bd(i)["pos"] == info[i]["pos"]]
    gone = lambda n: {i for i, k in pick_of.items() if k < n}
    f = lambda i: f"{info[i]['name']}[{bd(i).get('adp') or '-'}/{bd(i).get('espn') or '-'}|{tot(i):.0f}]"
    at = {k: i for i, k in pick_of.items()}
    rank = {}
    for pos in ("QB", "RB", "WR", "TE"):
        for k, i in enumerate(sorted((i for i in info if info[i]["pos"] == pos), key=lambda i: -tot(i)), 1): rank[i] = k
    print("\n== turns. name[FFC std ADP / ESPN ADP rank | HINDSIGHT pts wk1-14]")
    for k, n in enumerate(mine):
        nx = mine[k + 1] if k + 1 < len(mine) else 193
        pair = next((m for m in mine if m > n + 3), 193)
        cnt = defaultdict(int)
        for j in range(n + 1, pair):
            if j not in mine: cnt[info[at[j]]["pos"]] += 1
        i = at[n]
        print(f"\n-- pick {n}: {f(i)} {info[i]['pos']}{rank.get(i,'')} by points; next own {nx}, next after the pair {pair}; others took before {pair}: {dict(cnt)}")
        if n > 160: continue
        for pos in ("RB", "WR", "QB", "TE"):
            av = lambda m: sorted((q for q in pool if info[q]["pos"] == pos and q not in gone(m)), key=lambda q: adp(q) or bd(q).get("price") or 999)
            a, b = [q for q in av(n)], [q for q in av(pair)]
            ones = lambda L: sum(1 for q in L if (bd(q).get("room") or {}).get("rank") == 1 and (adp(q) or 999) < 170)
            print(f"  {pos}: now {', '.join(map(f, a[:5]))}\n      at {pair}: {', '.join(map(f, b[:3]))}   priced depth-chart No.1s left {ones(a)}->{ones(b)}")
    print("\n== points per pick vs same-position drafted peers (draft picks within +-12 overall)")
    for n in mine:
        i = at[n]; pos = info[i]["pos"]
        peers = [tot(j) for j, k in pick_of.items() if j != i and abs(k - n) <= 12 and info[j]["pos"] == pos]
        anyp = [tot(j) for j, k in pick_of.items() if j != i and abs(k - n) <= 12 and info[j]["pos"] in ("RB", "WR")]
        print(f"{n:4d} {info[i]['name']:22} {pos:3} pts {tot(i):4.0f} blanks {sum(1 for w in WEEKS if not pts[i].get(w)):2d} | same-pos median {st.median(peers) if peers else float('nan'):.0f} (n={len(peers)}) | RB/WR median {st.median(anyp) if anyp else float('nan'):.0f}")
    print("\n== hindsight points by position and draft round band (all 12 teams): median, count, share >= 100")
    for lo, hi in ((1, 24), (25, 48), (49, 72), (73, 96), (97, 132), (133, 168)):
        row = []
        for pos in ("QB", "RB", "WR", "TE"):
            v = [tot(i) for i, k in pick_of.items() if lo <= k <= hi and info[i]["pos"] == pos]
            row.append(f"{pos} {st.median(v):.0f} (n{len(v)}, {sum(x>=100 for x in v)} >=100)" if v else f"{pos} -")
        print(f"  picks {lo}-{hi}: " + " | ".join(row))

def builds():
    print("\n== builds: position by round")
    pos = lambda i: info[i]["pos"]
    X = {}
    for t in order:
        ids = sorted((i for i, o in owner_of.items() if o == t), key=pick_of.get); s = [pos(i) for i in ids]
        X[t] = dict(PF=rec[t]["pointsFor"], wins=rec[t]["wins"], rb6=s[:6].count("RB"), wr6=s[:6].count("WR"), rb10=s[:10].count("RB"), rb16=s.count("RB"), wr16=s.count("WR"),
                    qb=s.index("QB") + 1 if "QB" in s else 17, te=s.index("TE") + 1 if "TE" in s else 17, k=s.index("K") + 1 if "K" in s else 17, d=s.index("DST") + 1 if "DST" in s else 17,
                    rbpts=sum(tot(i) for i in ids if pos(i) == "RB"), wrpts=sum(tot(i) for i in ids if pos(i) == "WR"), early=sum(tot(i) for i in ids[:6]))
        print(f"#{seed[t]:2d}{'*' if t==ME else ' '} PF {rec[t]['pointsFor']:.0f}  {' '.join(f'{x:3}' for x in s)}  RB pts {X[t]['rbpts']:.0f} WR pts {X[t]['wrpts']:.0f}")
    def rk(v):
        o = sorted(v); return [st.mean(k for k, y in enumerate(o) if y == x) for x in v]
    for k in ("rb6", "wr6", "rb10", "rb16", "wr16", "qb", "te", "k", "d", "rbpts", "wrpts", "early"):
        a, b = rk([X[t][k] for t in teams]), rk([X[t]["PF"] for t in teams])
        print(f"  Spearman({k}, PF) = {st.correlation(a, b):+.2f}  owner {X[ME][k]:.0f}  league median {st.median(X[t][k] for t in teams):.1f}")

ALTS = {11: ["CeeDee Lamb", "Saquon Barkley", "Chase Brown"], 14: ["Chase Brown", "CeeDee Lamb", "Drake London", "Kyren Williams"],
        35: ["Tee Higgins", "Travis Etienne Jr.", "D'Andre Swift", "Joe Burrow", "Colston Loveland"],
        38: ["Jameson Williams", "Travis Etienne Jr.", "D'Andre Swift", "Joe Burrow", "Colston Loveland"],
        59: ["Joe Burrow", "Josh Jacobs", "Christian Watson", "Tyler Warren"], 62: ["Joe Burrow", "DJ Moore", "Josh Jacobs", "Tyler Warren"],
        83: ["Matthew Stafford", "Chuba Hubbard", "Michael Wilson", "Tucker Kraft"],
        86: ["Matthew Stafford", "Michael Wilson", "Chuba Hubbard", "Jonathon Brooks", "Tucker Kraft", "George Kittle"],
        107: ["Aaron Jones Sr.", "Jayden Reed", "Matthew Stafford"], 110: ["Aaron Jones Sr.", "Zach Charbonnet", "Jakobi Meyers"],
        131: ["Isiah Pacheco", "Braelon Allen", "Josh Downs", "Hunter Henry"], 134: ["Braelon Allen", "Wan'Dale Robinson"],
        155: ["Braelon Allen", "Jerry Jeudy"], 158: ["Braelon Allen", "Rashod Bateman"]}
def swaps():
    """HINDSIGHT. One pick swapped, everything else kept: change in the hindsight-best
    skill lineup, and losses that change if that gain is added to the real score."""
    at = {k: i for i, k in pick_of.items()}; byn = {norm(info[i]["name"]): i for i in info}
    opp = {}
    for m in sched:
        if ME in (m["home_id"], m["away_id"]): opp[m["period"]] = m["away_id"] if m["home_id"] == ME else m["home_id"]
    print("\n== swaps (HINDSIGHT): alternative, change in best-lineup points over 14 weeks, losses overturned")
    for n, names in ALTS.items():
        out = []
        for a in names:
            new, old, g, fl = byn[norm(a)], at[n], 0, 0
            if new in pick_of and pick_of[new] < n: continue
            for w in WEEKS:
                R = [p["id"] for p in ros[w][ME]]
                d = best_skill([x for x in R if x not in (old, new)] + [new], w) - best_skill(R, w); g += d
                fl += score[ME][w] < score[opp[w]][w] < score[ME][w] + d
            out.append(f"{a} {g:+.0f} ({fl})")
        print(f"{n:4d} {info[at[n]]['name']:20} -> " + "; ".join(out))

def waits():
    """The 84bc6ab tool's own points-per-slot curve, but with the picks the room really made."""
    import math
    fits = {"QB": (539.94, -72.38), "RB": (250.48, -37.89), "WR": (230.61, -32.35), "TE": (214.2, -30.58)}
    E = lambda pos, r: fits[pos][0] + fits[pos][1] * math.log(min(max(r, 1), 250))
    gone = lambda m: {norm(info[i]["name"]) for i, k in pick_of.items() if k < m}
    best = lambda pos, m: min((num(p["rank"]) for k, p in board.items() if p["pos"] == pos and num(p["rank"]) and k not in gone(m)), default=250)
    print("\n== wait cost with the room's real picks: to next own pick -> to the pick after the snake pair")
    for k, n in enumerate(mine[:14]):
        nx, pr = mine[k + 1], next((m for m in mine if m > n + 3), 193)
        print(f"{n:4d} " + "  ".join(f"{pos} {E(pos,best(pos,n))-E(pos,best(pos,nx)):3.0f} -> {E(pos,best(pos,n))-E(pos,best(pos,pr)):3.0f}" for pos in ("RB", "WR", "QB", "TE")))

def usage():
    print("\n== started points by position and source; lineup calls against a no-hindsight rule")
    X = {t: defaultdict(float) for t in teams}
    for t in teams:
        for w in WEEKS:
            for _, i in starters(t, w): X[t][info[i]["pos"], "drafted" if owner_of.get(i) == t else "added"] += P(i, w)
    for pos in ("QB", "RB", "WR", "TE", "K", "DST"):
        print(f"{pos:4}" + "  ".join(f"{s} {X[ME][pos, s]:4.0f} (league avg {st.mean(X[t][pos, s] for t in teams):4.0f})" for s in ("drafted", "added")))
    def rule(t, w):
        by = defaultdict(list); m = lambda i: st.mean([pts[i][x] for x in range(1, w) if pts[i].get(x) is not None] or [0])
        for i in sorted((p["id"] for p in ros[w][t] if pts[p["id"]].get(w) is not None), key=lambda i: -m(i)): by[info[i]["pos"]].append(i)
        s = by["QB"][:1] + by["RB"][:2] + by["WR"][:2] + by["TE"][:1]
        return sum(P(i, w) for i in s + sorted(by["RB"][2:3] + by["WR"][2:3], key=lambda i: -m(i))[:1])
    act = lambda t, w: sum(P(i, w) for s, i in starters(t, w) if s not in ("K", "DST"))
    d = {t: sum(act(t, w) - rule(t, w) for w in WEEKS if w > 1) for t in teams}
    print(f"actual minus 'start the best season-to-date average', weeks 2-14: owner {d[ME]:+.0f}, league avg {st.mean(d.values()):+.0f}, owner rank {1+sum(v > d[ME] for v in d.values())}")
    late = [i for i, o in owner_of.items() if o == ME and info[i]["pos"] == "WR"]; late = sorted(late, key=pick_of.get)[3:]
    print(f"owner's WR4-WR{3+len(late)}: scored {sum(map(tot, late)):.0f}, started points {sum(P(i, w) for w in WEEKS for _, i in starters(ME, w) if i in late):.0f}")
    print("RBs the room took between the owner's 3rd and 4th RB:", sum(1 for i, k in pick_of.items() if 38 < k < 131 and info[i]["pos"] == "RB"))

for name in ("season", "usage", "turns", "waits", "swaps", "builds"):
    if name in SECT: globals()[name]()
