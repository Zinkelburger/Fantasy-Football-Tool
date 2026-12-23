"""Step 1: every draftable player's summer on Reddit, names hidden, ready for a reader to turn into a file.

    ../../.venv-league-sim/bin/python summers.py 2026 20      # local/2026/s00.md ... s09.md and refs.json

Matching and name hiding are reddit-comments/units.py. Different here: everybody priced to pick 210 (that study stopped where its price
list did), more lines a player, and a share of the lines kept for the last ten days whatever they say.
"""
import csv
import json
import pathlib
import random
import re
import sys
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "reddit-comments"))
import units as U  # noqa: E402

REPO, L = HERE.parents[1], HERE / "local"
DEEP, POSTS, BEST, LATE, DRAWN = 210, 40, 60, 14, 8


def prices(y):
    """[(name, pos, team, price)] of the board the simulator drafts from."""
    if y == 2026:                                  # the draft-day board; market price where FFC has one
        rows = csv.DictReader((REPO / "research/season-review-2026/board_draftday_2026-09-06.csv").open(encoding="utf-8-sig"))
        return [(r["name"], r["pos"], r["team"], float(r["adp_ffc"] if re.fullmatch(r"[\d.]+", r["adp_ffc"]) else r["rank"])) for r in rows if r["rank"][:1].isdigit()]
    return [(r["name"], r["pos"], r["team"], float(r["adp"])) for r in json.loads((REPO / f"engine/league-sim/data/adp_{y}.json").read_text())]


def board(y):
    return {U.SO.key(n): (n, p, U.P.CODE.get(t, t), r) for n, p, t, r in prices(y) if p in U.SO.SKILL and r <= DEEP}


U.board = board


def choose(rows, rng):
    """The lines a reader sees: titles, the best by role words, the newest, and a few at random (marked, so what the rules miss shows)."""
    out, seen = [], []
    for u in sorted(rows, key=lambda u: (-u["score"], u["day"], u["id"])):
        w = set(re.findall(r"[a-z]{4,}", u["text"].lower()))
        if w and not any(len(w & v) >= .7 * min(len(w), len(v)) for v in seen):
            out.append(u)
            seen.append(w)
    post = [u for u in out if u["kind"] == "POST" and not U.JUNK.search(u["text"])]
    post = sorted(post, key=lambda u: (-U.score(u["text"]), u["day"]))[:POSTS]
    rest = [u for u in out if u["kind"] != "POST"]
    pick = [dict(u, why="best") for u in rest if u["score"] >= 3][:BEST]
    left = [u for u in rest if not any(u["text"] == q["text"] for q in pick)]
    new = [dict(u, why="late") for u in sorted(left, key=lambda u: (u["day"], u["score"]), reverse=True)[:LATE] if u["day"][5:] >= "08-25"]
    left = [u for u in left if not any(u["text"] == q["text"] for q in new)]
    drawn = [dict(u, why="drawn") for u in rng.sample(left, min(DRAWN, len(left)))]
    return sorted([dict(u, why="post") for u in post] + pick + new + drawn, key=lambda u: (u["day"], u["kind"] != "POST"))


def main():
    y, files = int(sys.argv[1]), int(sys.argv[2])
    N, saved, out = U.Names(y), L / f"units_{y}.json", L / str(y)
    if not saved.exists():
        got, n = U.collect(y)
        saved.write_text(json.dumps([got, n], ensure_ascii=False))
    got, n = json.loads(saved.read_text())
    out.mkdir(exist_ok=True)
    rng, refs, blocks = random.Random(y), {}, {}
    ks = sorted(N.board)
    rng.shuffle(ks)
    for i, k in enumerate(ks):
        name, pos, team, price = N.board[k]
        items, x = choose(got.get(k, ()), rng), N.rx[k]
        mates = [q for q in N.mates[(team, pos)] if q[0] != k]
        lines = [f"## {y % 100}-{i:03} | {pos} | drafted about {price:.0f}th overall | {len(mates)} other {pos}s on the team"]
        for j, u in enumerate(items, 1):
            text = N.hide(U.window(u["text"], re.compile(x["any"].pattern + "|" + x["sur"].pattern)), k)
            place = {"fantasyfootball": "fantasy", "DynastyFF": "fantasy", "nfl": "nfl"}.get(u["sub"], "team")
            about = "" if u["kind"] == "POST" else f" (on: {N.hide(u['title'], k)[:110]})"
            lines.append(f"{j}. {u['day'][5:]} {u['kind']} {place}{about}: {text}")
        blocks[k] = "\n".join(lines)
        refs[k] = dict(id=f"{y % 100}-{i:03}", name=name, pos=pos, team=team, price=price, found=len(got.get(k, ())), mates=[q[1] for q in mates], items=items)
    for b in range(files):
        (out / f"s{b:02}.md").write_text("\n\n".join(blocks[k] for k in ks[b::files]), encoding="utf-8")
    (out / "refs.json").write_text(json.dumps(refs, ensure_ascii=False))
    c = sorted(len(r["items"]) for r in refs.values())
    print(y, dict(n), "| players", len(ks), Counter(r["pos"] for r in refs.values()), "| lines a player: lowest", c[:5], "median", c[len(c) // 2], "| KB a file", sum(map(len, blocks.values())) // files // 1000,
          "| teams missing", [r["name"] for r in refs.values() if not r["mates"]][:9])


if __name__ == "__main__":
    main()
