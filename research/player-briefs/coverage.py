#!/usr/bin/env python3
"""What the owner sees about a player: draft day 2026, today, and with briefs.

    .venv-league-sim/bin/python research/player-briefs/coverage.py

Draft day is commit 84bc6ab's bundle (read with `git show`); today is
webapp/data/players-data.js. Both are measured on the draft-day board: its
200 cheapest prices, the rows on the card at his 16 turns, and his picks."""
import json
import pathlib
import re
import statistics
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]


def bundle(text):
    i = text.index("window.FF_DATA = ") + 17
    return json.loads(text[i:text.rindex(";")])


def key(n):
    return re.sub(r"[^a-z]", "", re.sub(r"\s+(?:Jr\.?|Sr\.?|II|III|IV|V)$", "", n).lower())


def main():
    old = bundle(subprocess.run(["git", "-C", str(REPO), "show", "84bc6ab:webapp/data/players-data.js"], capture_output=True,
                                text=True, check=True).stdout)
    new = bundle((REPO / "webapp/data/players-data.js").read_text(encoding="utf-8"))
    briefs = json.loads((REPO / "data/briefs/briefs_2026.json").read_text(encoding="utf-8"))["byName"]
    board = [p for p in json.loads((REPO / "webapp/fixtures/board_2026_std.json").read_text())["players"] if p.get("price")]
    cards = json.loads((HERE / "inputs/cards_2026.json").read_text())
    names = {p["name"] for p in board}
    groups = {"top 200": [p["name"] for p in sorted(board, key=lambda p: (p["price"], p["name"]))[:200]],
              "on his cards": sorted({n for t in cards for n in t["card"]}),
              "his picks": [t["took"] for t in cards if t["took"] in names]}
    onotes = {key(k): v for k, v in old["notes"].items()}
    ostd = {key(p["name"]): p for p in old["formats"]["STD"]}
    nstd = {key(p["name"]): p for p in new["formats"]["STD"]}
    ngems = {key(k) for k in (new.get("gems") or {}).get("byName", {})}
    print(f"notes: draft day {len(onotes)}, median {statistics.median(len(v.split()) for v in onotes.values()):.0f} words; today {len(new['notes'])}")
    for g, ns in groups.items():
        k = [key(n) for n in ns]
        has = lambda what: sum(any(f["k"] == what for f in briefs[n]["facts"]) for n in ns if n in briefs)
        print(f"\n{g} (n={len(ns)})")
        print(f"  draft day: note {sum(x in onotes for x in k)}, mark {sum(key(m) in k for m in old['fmarks'])}, "
              f"room line {sum(bool(ostd.get(x, {}).get('room')) for x in k)}, 2025 points {sum('ppg25' in ostd.get(x, {}) for x in k)}")
        print(f"  today:     note {sum(x in {key(m) for m in new['notes']} for x in k)}, gem {sum(x in ngems for x in k)} (all logged 2026-11-30), "
              f"room line {sum(bool(nstd.get(x, {}).get('room')) for x in k)}, 2025 points {sum('ppgPrev' in nstd.get(x, {}) for x in k)}, "
              f"dated news or injury 0")
        print(f"  briefs:    any {sum(n in briefs for n in ns)}, " + ", ".join(f"{w} {has(w)}" for w in ("role", "changed", "room", "report", "status", "gem"))
              + f", question {sum('question' in briefs[n] for n in ns if n in briefs)}")
    rows = [(t["pick"], n) for t in cards for n in t["card"]]
    out = [(p, n) for p, n in rows if briefs[n].get("out")]
    print(f"\ncard rows naming a player already on IR, PUP, waived injured or exempt: {len(out)} of {len(rows)}, at {len({p for p, _ in out})} of {len(cards)} turns")


if __name__ == "__main__":
    main()
