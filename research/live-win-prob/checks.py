"""Follow-up checks on the held-out matchups. Run evaluate.py test first.

    checks.py why       what made the old number overconfident
    checks.py js        the shipped site/live.js on the same states
    checks.py other     other scoring formats, and expected points without expert ranks
    checks.py nfl       nflverse win probability and closing lines, same weeks, as a yardstick
"""
import json
import sys

import numpy as np
import polars as pl

import evaluate as E
from evaluate import C, HERE, M, means


def summary(name, p, y, wk):
    lo, hi = E.boot(wk, lambda w: E.slope(p, y, w), 300)
    fav = np.maximum(p, 1 - p)
    won = np.where(p >= .5, y, 1 - y)
    top = (fav >= .8) & (fav < .9)
    row = dict(name=name, n=len(p), log_loss=round(float(E.ll(p, y).mean()), 4), brier=round(float(((p - y) ** 2).mean()), 4),
               slope=[round(float(v), 3) for v in (E.slope(p, y), lo, hi)],
               called_80s=[round(float(fav[top].mean()), 3), round(float(won[top].mean()), 3), int(top.sum())])
    print(row, flush=True)
    return row


def save(key, val):
    f = HERE / "results.json"
    d = json.loads(f.read_text())
    d[key] = val
    f.write_text(json.dumps(d, indent=1) + "\n")


def why():
    """The old model without its shrink, one ingredient changed at a time."""
    p = M.load_panel()
    e = E.old_projection(p, "stdw")
    co = {}
    for q in M.POS:
        i = ((p["pos"] == q) & (p["season"] <= 2024) & (p["rk"] <= means.MAXRK[q])).fill_null(False).to_numpy()
        b, a = np.polyfit(e[i], p["f_stdw"].to_numpy()[i], 1)
        co[q] = (round(float(a), 2), round(float(b), 2))
    print("a point of recent average is worth this many points next game:", {q: v[1] for q, v in co.items()})
    par = M.fit(p, M.FIT_YEARS, "stdw", M.ALL)
    src = C / "states_why0.jsonl"
    weeks = E.synthetic(p, [2025, 2026])
    d = E.states(p, weeks, "stdw", lambda y: par, src)
    want = [0, 8, 9, 10]
    d = d.filter(pl.col("stage").is_in(want))
    wk = (d["season"] * 100 + d["week"]).to_numpy()
    old, oldpar = E.old_files()
    js = HERE.parents[1] / "site" / "live.js"
    st = [k for w in weeks for k in range(11)]                # every stage has live matchups in every week
    lines = [json.loads(x) for x in open(src)]
    assert len(lines) == len(st)
    lines = [x for x, k in zip(lines, st) if k in want]
    rows = []

    def go(name, col="m0", drop=(), kind="old"):
        f, y = C / "states_why.jsonl", []
        with open(f, "w") as o:
            for x in lines:
                pos, fin = x["players"]["pos"], x["players"]["fin"]
                x["players"]["ewreg"] = [co[q][0] + co[q][1] * v for q, v in zip(pos, x["players"]["ewma"])]
                pairs = [[[i for i in s if pos[i] not in drop] for s in m] for m in x["pairs"]]
                for m in pairs:
                    k = sum(fin[i] for i in m[0]) - sum(fin[i] for i in m[1])
                    y.append(.5 if k == 0 else float(k > 0))
                o.write(json.dumps({**x, "pairs": pairs}) + "\n")
        q = E.node(old if kind == "old" else js, oldpar if kind == "old" else M.OUT, f, kind, 1000, col)
        y = np.array(y)
        for nm, k in (("before kickoff", (d["stage"] == 0).to_numpy()), ("during games", (d["stage"] > 0).to_numpy())):
            rows.append(summary(f"{name}, {nm}", q[k], y[k], wk[k]))

    go("old, recent average at face value", "ewma")
    go("old, that average pulled to its real worth", "ewreg")
    go("old, rank-based expected points")
    go("old, rank-based, no D/ST in the lineups", drop=("DST",))
    go("new", kind="new")
    go("new, no D/ST in the lineups", drop=("DST",), kind="new")
    save("why", dict(worth_of_a_point={q: v[1] for q, v in co.items()}, rows=rows))


def js():
    for name, sims in (("league", 10000), ("synthetic", 2000)):
        d = pl.read_parquet(C / f"test_{name}.parquet")
        q = E.node(HERE.parents[1] / "site" / "live.js", M.OUT, C / f"states_{name}.jsonl", "new", sims)
        dif = np.abs(q - d["model"].to_numpy())
        print(name, "mean and largest gap between live.js and Python:", dif.mean().round(4), dif.max().round(4))
        save(f"js_{name}", dict(summary(f"site/live.js, {name}", q, d["y"].to_numpy(), (d["season"] * 100 + d["week"]).to_numpy()),
                                mean_gap=round(float(dif.mean()), 4), max_gap=round(float(dif.max()), 4)))


def other():
    p = M.load_panel()
    flags = {**M.ALL, **json.loads((HERE / "choice.json").read_text())["flags"]}
    weeks = E.synthetic(p, [2025, 2026])
    rows = []
    for fmt, opt in (("stdw", "own+total"), ("std", "full"), ("half", "full"), ("ppr", "full")):
        par = M.fit(p, M.FIT_YEARS, fmt, flags)
        mp = means.fit(p.filter(pl.col("season") <= 2024), fmt, opt)
        E.OPT = opt
        d = E.run(p, weeks, fmt, lambda y: (mp, par[1]), flags)
        rows.append(summary(f"{fmt}, {opt}", d["p"].to_numpy(), d["y"].to_numpy(), (d["season"] * 100 + d["week"]).to_numpy()))
    E.OPT = "full"
    save("other", rows)


def nfl():
    rows = []
    fr = []
    for y in (2025, 2026):
        f = C / f"pbp_{y}.parquet"
        f = f if f.exists() else E.HERE.parents[1] / "engine" / "weekly" / "cache" / f"pbp_{y}.parquet"
        fr.append(pl.read_parquet(f, columns=["game_id", "season", "week", "season_type", "game_seconds_remaining", "play_id", "vegas_home_wp", "result", "spread_line", "qtr"]))
    d = pl.concat(fr).filter((pl.col("season_type") == "REG") & (pl.col("week") <= 17) & pl.col("vegas_home_wp").is_not_null())
    for nm, s in (("pregame (closing line)", 3600), ("25% played", 2700), ("halftime", 1800), ("75% played", 900)):
        g = d.filter(pl.col("game_seconds_remaining") <= s).sort("play_id").group_by("game_id", maintain_order=True).first()
        y = np.where(g["result"].to_numpy() == 0, .5, (g["result"].to_numpy() > 0).astype(float))
        rows.append(summary("NFL game winner, nflverse, " + nm, g["vegas_home_wp"].to_numpy(), y, (g["season"] * 100 + g["week"]).to_numpy()))
    save("nfl", rows)


if __name__ == "__main__":
    {"why": why, "js": js, "other": other, "nfl": nfl}[sys.argv[1]]()
