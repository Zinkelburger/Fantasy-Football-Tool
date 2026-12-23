"""Step 3: are the files right, and which lines earned their place?   check_files.py 2025 2026

Health: out in week 1 = on a reserve or suspended list, or ruled out on the official report. Job: most carries plus targets (quarterbacks: most
throws) on his team at his position in weeks 1 and 2, among the men who have a file.
"""
import json
import sys
from collections import Counter, defaultdict

import nflreadpy as nfl
import polars as pl

import sim

K = lambda n: sim.D.norm_name(n)  # noqa: E731
CODE = {"JAC": "JAX", "LAR": "LA", "WSH": "WAS"}


def truth(y):
    f = sim.L / f"truth_{y}.json"
    if not f.exists():
        r = nfl.load_rosters_weekly([y]).filter((pl.col("game_type") == "REG") & (pl.col("week") <= 4)).select("week", "full_name", "position", "status", "gsis_id")
        j = nfl.load_injuries([y]).filter((pl.col("game_type") == "REG") & (pl.col("week") <= 4) & (pl.col("report_status") == "Out")).select("week", "gsis_id")
        out = {(w, g) for w, g in j.iter_rows()}
        miss = defaultdict(dict)
        for w, n, p, s, g in r.iter_rows():
            miss[f"{K(n)}|{p}"][w] = bool(s not in ("ACT", "INA", "DEV") or (w, g) in out)
        s = nfl.load_player_stats([y]).filter((pl.col("season_type") == "REG") & (pl.col("week") <= 2)).with_columns(
            n=pl.when(pl.col("position") == "QB").then(pl.col("attempts")).otherwise(pl.col("carries") + pl.col("targets")))
        work = {f"{K(n)}|{p}": [t, int(c or 0)] for n, p, t, c in s.group_by("player_display_name", "position").agg(pl.col("team").last(), pl.col("n").sum()).iter_rows()}
        f.write_text(json.dumps([miss, work]))
    return json.loads(f.read_text())


def files(y):
    return {q["id"]: q for f in sorted((sim.L / str(y)).glob("f[0-9][0-9].jsonl")) for q in map(json.loads, f.read_text().splitlines())}


def main():
    cited, shown, where, days = Counter(), Counter(), defaultdict(Counter), defaultdict(Counter)
    for y in map(int, sys.argv[1:]):
        miss, work = truth(y)
        F, row = files(y), sim.ids(y)[1]
        print(f"\n{y}: {len(F)} files | health {Counter(q['avail'] for q in F.values()).most_common()} | role {Counter(q['role'] for q in F.values()).most_common()} | trust {Counter(q['trust'] for q in F.values()).most_common()}")
        tab, wrong = defaultdict(Counter), []
        for c, q in F.items():
            m = miss.get(f"{K(row[c]['name'])}|{row[c]['pos']}")
            if not m:
                tab[q["avail"]]["no roster"] += 1
                continue
            n = sum(m.get(str(w), True) for w in (1, 2, 3, 4))
            tab[q["avail"]]["out w1" if m.get("1", True) else "in w1"] += 1
            tab[q["avail"]]["missed 1-3" if 0 < n < 4 else "missed all 4" if n == 4 else "missed none"] += 1
            if (q["avail"] in ("out_short", "out_long")) != bool(m.get("1", True)):
                wrong.append(f"{row[c]['name']} ({q['avail']}, {'out' if m.get('1', True) else 'played'})")
        for a in ("ready", "doubt", "out_short", "out_long", "unknown"):
            print(f"   health {a:10} {dict(tab[a])}")
        print("   health wrong:", "; ".join(wrong)[:900])
        by = defaultdict(list)
        for c, r in row.items():
            t, w = work.get(f"{K(r['name'])}|{r['pos']}", [None, 0])
            by[(r["team"], r["pos"])].append((r["price"], c, w))
        n, right_f, right_p, split = 0, 0, 0, []
        order = {"lead": 5, "lead_split": 4, "even_split": 3, "second": 2, "unknown": 1, "depth": 0}
        for (t, p), men in sorted(by.items()):
            if p not in ("RB", "QB", "TE") or len(men) < 2 or max(m[2] for m in men) == 0:
                continue
            real = max(men, key=lambda m: m[2])[1]
            price = min(men)[1]
            says = max(men, key=lambda m: (F[m[1]]["avail"] not in ("out_short", "out_long"), order[F[m[1]]["role"]], -m[0]))[1]
            n, right_f, right_p = n + 1, right_f + (says == real), right_p + (price == real)
            if says != price:
                split.append(f"{t} {p}: file {row[says]['name']}, price {row[price]['name']}, was {row[real]['name']}")
        print(f"   who got most work, {n} rooms with two or more priced men: files right {right_f}, price right {right_p}; they differ in {len(split)}")
        print("     " + "\n     ".join(split))
        for c, q in F.items():
            it = row[c]["items"]
            used = {int(k) for k in [*q["avail_src"], *q["role_src"], *q["room_src"], *q["case_src"], *(k for u in q["usage"] for k in u["src"])]}
            for i, u in enumerate(it, 1):
                g = {"fantasyfootball": "r/fantasyfootball", "DynastyFF": "r/DynastyFF", "nfl": "r/nfl"}.get(u["sub"], "team subreddits")
                for tally, key in ((shown, u["why"]), (where["shown"], (g, u["kind"])), (days["shown"], u["day"][5:7] + ("a" if int(u["day"][8:]) <= 15 else "b"))):
                    tally[key] += 1
                if i in used:
                    cited[u["why"]] += 1
                    where["cited"][(g, u["kind"])] += 1
                    days["cited"][u["day"][5:7] + ("a" if int(u["day"][8:]) <= 15 else "b")] += 1
    print("\nlines a file stands on, of the lines shown")
    for t, a, b in [("chosen as", cited, shown), ("from", where["cited"], where["shown"]), ("half-month", days["cited"], days["shown"])]:
        for k, v in sorted(b.items(), key=lambda kv: str(kv[0]) if t == "half-month" else -a[kv[0]] / kv[1]):
            print(f"   {t:10} {str(k):40} {a[k]:5} of {v:6} {a[k] / v:.0%}")


if __name__ == "__main__":
    main()
