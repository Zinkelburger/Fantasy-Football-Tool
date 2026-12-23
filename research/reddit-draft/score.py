"""Step 5: did the files make better teams?   score.py"""
import json
import sys
from collections import defaultdict

import numpy as np

import sim

ARMS = ("board", "files", "names")


def plain(y, make, n=24):
    f = sim.L / f"drafts/{y}_{make.__name__}.json"
    if not f.exists():
        f.write_text(json.dumps([sim.play(y, make(), i % 12, i) for i in range(n)]))
    return {g["i"]: g for g in json.loads(f.read_text())}


def ci(d):
    d = np.array(d, float)
    b = np.random.default_rng(1).choice(d, (10000, len(d))).mean(1)
    return f"{d.mean():+.3f} ({np.quantile(b, .025):+.3f}, {np.quantile(b, .975):+.3f})"


def main():
    G = {}
    for y in (2025, 2026):
        for a in ARMS:
            G[y, a] = {g["i"]: g for g in (json.loads(f.read_text()) for f in sorted((sim.L / "drafts").glob(f"{y}_{a}_[0-9][0-9].json")))}
        G[y, "board order"], G[y, "family"] = plain(y, sim.BPA), plain(y, sim.Family)
    print(f"{'':20}{'drafts':>7}{'all-play':>10}{'wins':>7}{'points':>8}{'playoffs':>10}{'1st seed':>10}{'title':>7}")
    for y in (2025, 2026):
        for a in ("family", "board order", *ARMS):
            g = list(G[y, a].values())
            if g:
                m = lambda k: np.mean([x[k] for x in g])  # noqa: E731
                print(f"{y} {a:15}{len(g):7}{m('ap'):10.3f}{m('wins'):7.2f}{m('pf'):8.0f}{m('playoffs'):10.0%}{m('first'):10.0%}{(f'{m('title'):7.0%}' if y == 2025 else '      -')}")
    pair = lambda y, a, b, k: [G[y, a][i][k] - G[y, b][i][k] for i in G[y, a] if i in G[y, b]]  # noqa: E731
    print("\npaired by seat and random numbers (95% interval over drafts, not over seasons)")
    for a, b in (("files", "board"), ("files", "board order"), ("board", "board order"), ("names", "board"), ("files", "names")):
        for k in ("ap", "wins"):
            p = {y: pair(y, a, b, k) for y in (2025, 2026)}
            if p[2025] and p[2026]:
                print(f"  {a + ' - ' + b:26}{k:5} 2025 {ci(p[2025])}   2026 {ci(p[2026])}   both {ci(p[2025] + p[2026])}   better in {sum(d > 0 for q in p.values() for d in q)} of {sum(map(len, p.values()))}")
    if "picks" in sys.argv:
        for y in (2025, 2026):
            code, row = sim.ids(y)
            who = json.loads((sim.L / str(y) / "who.json").read_text())
            pts = {p.pid: sum(v for w, v in p.week_pts.items() if w <= 14) for p in sim.season(y)[0]}
            n = {a: defaultdict(float) for a in ("board", "files")}
            for a in n:
                for g in G[y, a].values():
                    for pid, name, pos, adp in g["picks"]:
                        if pid in code:
                            n[a][pid] += 1 / len(G[y, a])
            d = sorted(((n["files"][p] - n["board"][p], p) for p in set(n["files"]) | set(n["board"])), reverse=True)
            print(f"\n{y}: whom the files made it take more, and less (share of drafts; points weeks 1-14; * a reader could name him from the file)")
            for v, p in d[:14] + d[-14:]:
                r = row[code[p]]
                print(f"   {v:+.0%} {r['name']}{'*' if who[code[p]] else ''} {r['pos']} price {r['price']:.0f} points {pts[p]:.0f}")
            for lab, w in (("named", True), ("not named", False)):
                print(f"   points gained by the changed picks, men {lab}: {sum(v * pts[p] for v, p in d if who[code[p]] == w):+.0f} a team, from {sum(v for v, p in d if who[code[p]] == w):+.1f} men")


if __name__ == "__main__":
    main()
