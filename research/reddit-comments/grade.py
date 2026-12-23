"""Join a season's readings to results.

    ../../.venv-league-sim/bin/python grade.py 2022          # one season
    ../../.venv-league-sim/bin/python grade.py 2023 2024 2025 2026   # pooled

Reads local/<year>/<reader>/r*.jsonl (reader = opus unless READER is set) and k*.json, the players it named
afterwards (right surname = recognised). Effects: least squares on year-by-position, errors clustered by player.
"""
import json
import math
import os
import pathlib
import sys
from collections import Counter, defaultdict

import numpy as np
import polars as pl

HERE = pathlib.Path(__file__).resolve().parent
OUT = pl.read_parquet(HERE.parent / "reddit-summer/local/outcomes.parquet")
READER = os.environ.get("READER", "opus")
sys.path.insert(0, str(HERE.parent / "reddit-backtest/scripts"))
from common import key as SAME  # noqa: E402
GROUND = {"COUNT", "TASK"}


def load(y, reader=READER):
    d = HERE / f"local/{y}"
    refs = json.loads((d / "refs.json").read_text())
    key = {r["id"]: k for k, r in refs.items()}
    known, said = set(), 0
    for f in (d / reader).glob("k*.json"):
        for i, name in json.loads(f.read_text()).items():
            said += 1
            if i in key and SAME(str(name)).split()[-1:] == SAME(refs[key[i]]["name"]).split()[-1:]:
                known.add(i)
    rows, bad = {}, 0
    for f in sorted((d / reader).glob("r*.jsonl")):
        for x in f.read_text().splitlines():
            if not x.strip():
                continue
            try:
                r = json.loads(x)
                k = key[r["id"]]
                r["call"] = int(r["call"])
                items = [dict(i, u=refs[k]["items"][int(i["n"]) - 1]) for i in r.get("items", ()) if 1 <= int(i["n"]) <= len(refs[k]["items"])]
                rows[k] = dict(r, items=items, known=r["id"] in known)
            except (KeyError, ValueError, TypeError):
                bad += 1
    o = {r["key"]: r for r in OUT.filter(pl.col("year") == y).iter_rows(named=True)}
    res = [dict(year=y, key=k, name=refs[k]["name"], pos=refs[k]["pos"], rank=refs[k]["rank"], z=o[k]["z_p"], use=o[k]["z_o4"], miss=o[k]["miss4"], games=o[k]["games"], **{q: r.get(q) for q in ("call", "sure", "summary", "reason", "items", "known")})
           for k, r in rows.items() if k in o]
    first = {p: min(r["rank"] for r in o.values() if r["pos"] == p) for p in ("QB", "RB", "WR", "TE")}
    res = [r for r in res if r["rank"] > first[r["pos"]]]      # nobody dearer to compare him with
    print(f"{y} {reader}: {len(res)} of {len(refs)} players read, {bad} bad lines, {len(known)} recognised ({said} guessed)")
    return res


def slope(rows, x, m="z"):
    """Slope of the outcome on x(row), year-by-position held fixed."""
    r = [q for q in rows if q[m] is not None and np.isfinite(q[m])]
    v = np.array([x(q) for q in r], float)
    if len(r) < 12 or len(set(v)) < 2 or min(np.sum(v == c) for c in [np.median(v)]) == len(v) or np.sum(v != np.median(v)) < 5:
        return None
    g = np.array([f"{q['year']}{q['pos']}" for q in r])
    X = np.c_[v, (g[:, None] == np.unique(g)[None, :]).astype(float)]
    y, k = np.array([q[m] for q in r], float), np.array([q["key"] for q in r])
    inv = np.linalg.pinv(X.T @ X)
    b = inv @ X.T @ y
    u = (y - X @ b)[:, None] * X
    names, i = np.unique(k, return_inverse=True)
    S = np.zeros((len(names), X.shape[1]))
    np.add.at(S, i, u)
    c = len(names) / (len(names) - 1) * (len(y) - 1) / max(1, len(y) - X.shape[1])
    se = math.sqrt(max(1e-12, (inv @ (S.T @ S) @ inv)[0, 0] * c))
    return dict(n=int(np.sum(v != 0)), b=b[0], lo=b[0] - 1.96 * se, hi=b[0] + 1.96 * se, p=math.erfc(abs(b[0] / se) / math.sqrt(2)))


def line(name, e, extra=""):
    print(f"  {name:46}" + (f"n={e['n']:4} {e['b']:+.2f} ({e['lo']:+.2f}, {e['hi']:+.2f}) p={e['p']:.3f} {extra}" if e else "too few"))


def right(rows):
    c = [q for q in rows if q["call"] and q["z"] is not None]
    return f"right {np.mean([q['call'] * q['z'] > 0 for q in c]):.0%} of {len(c)}" if c else ""


def net(f):
    """+1, 0 or -1: which way his items of one kind lean."""
    return lambda q: np.sign(sum(int(i.get("dir") or 0) for i in q["items"] if f(i)))


def main(rows):
    print("\nTHE CALL (SD against price per step)")
    for name, sub in (("all", rows), ("not recognised", [q for q in rows if not q["known"]]), ("recognised", [q for q in rows if q["known"]]),
                      ("not recognised, drafted after 100", [q for q in rows if not q["known"] and q["rank"] > 100]), ("not recognised, sure 2-3 or no call", [q for q in rows if not q["known"] and (q["call"] == 0 or (q["sure"] or 1) >= 2)])):
        line(name, slope(sub, lambda q: q["call"]), right(sub))
    line("not recognised: opportunity, weeks 1-4", slope([q for q in rows if not q["known"]], lambda q: q["call"], "use"))
    for p in ("QB", "RB", "WR", "TE"):
        line(f"all {p}", slope([q for q in rows if q["pos"] == p], lambda q: q["call"]), right([q for q in rows if q["pos"] == p]))
    I = [(q, i) for q in rows for i in q["items"]]
    print("\nKINDS OF ITEM (lean of his items of that kind)", len(I), "items", Counter(i.get("type") for _, i in I).most_common())
    kinds = {"counted or named task (H1)": lambda i: i.get("how") in GROUND, "praise, argument, bare": lambda i: i.get("how") in ("SEEN", "ARGUED", "BARE")}
    kinds |= {f"how {h}": (lambda i, h=h: i.get("how") == h) for h in ("COUNT", "TASK", "SEEN", "TOLD", "ARGUED", "BARE")}
    kinds |= {f"who {h}": (lambda i, h=h: i.get("who") == h) for h in ("there", "reporter", "club", "analyst", "fan")}
    kinds |= {f"type {h}": (lambda i, h=h: i.get("type") == h) for h in ("OUT", "HURT", "BACK", "HOLDOUT", "JOB", "SHARE", "PLAN", "RIVAL", "QBTEAM", "CAMPPLAY", "PRAISE", "PRICE")}
    kinds |= {"against price or room": lambda i: i.get("against") == 1, "only in comments": lambda i: i["u"]["kind"] == "COMMENT", "in a title": lambda i: i["u"]["kind"] == "POST", "in a post body": lambda i: i["u"]["kind"] == "BODY",
              "comment, 3 votes or fewer": lambda i: i["u"]["kind"] == "COMMENT" and (i["u"]["up"] or 0) <= 3, "comment, over 10 votes": lambda i: i["u"]["kind"] == "COMMENT" and (i["u"]["up"] or 0) > 10,
              "from the team's subreddit": lambda i: i["u"]["sub"] not in ("fantasyfootball", "DynastyFF", "nfl"), "from a fantasy subreddit": lambda i: i["u"]["sub"] in ("fantasyfootball", "DynastyFF"),
              "Aug 15 or later": lambda i: i["u"]["day"][5:] >= "08-15", "before Aug 15": lambda i: i["u"]["day"][5:] < "08-15", "drawn at random, not by word rules": lambda i: i["u"].get("drawn")}
    res = [(k, slope(rows, net(f)), slope(rows, net(f), "use")) for k, f in kinds.items()]
    ps = sorted(e["p"] for _, e, _ in res if e)
    cut = max((p for i, p in enumerate(ps, 1) if p <= .10 * i / len(ps)), default=0)
    for k, e, u in res:
        line(k, e, ("* " if e and e["p"] <= cut else "  ") + (f"| weeks 1-4 use {u['b']:+.2f} p={u['p']:.3f}" if u else ""))
    return res


if __name__ == "__main__":
    main([r for y in sys.argv[1:] for r in load(int(y))])
