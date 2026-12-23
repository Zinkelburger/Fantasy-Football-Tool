"""One player's summer with names shown, for case studies.

    ../../.venv-league-sim/bin/python case.py 2022 "Jamaal Williams" [--match regex] [--max 120]

Every post, body and comment about him, best first by role words, then in date order. `votes` are Reddit's."""
import argparse
import json
import re

import units as U

a = argparse.ArgumentParser()
a.add_argument("year", type=int), a.add_argument("name"), a.add_argument("--match"), a.add_argument("--max", type=int, default=120)
a = a.parse_args()
units = json.loads((U.LOCAL / f"units_{a.year}.json").read_text())[0]
k = U.SO.key(a.name)
name, pos, team, rank = U.board(a.year)[k]
rows, seen = [], set()
for u in sorted(units.get(k, ()), key=lambda u: -u["score"]):
    t = " ".join(u["text"].split())
    if t.lower()[:80] in seen or (a.match and not re.search(a.match, t, re.I)):
        continue
    seen.add(t.lower()[:80])
    rows.append(u)
print(f"{name} {pos} {team}, drafted about {rank:.0f}th; {len(rows)} texts, showing {min(len(rows), a.max)}")
for u in sorted(rows[:a.max], key=lambda u: u["day"]):
    print(f"{u['day']} r/{u['sub']} {u['kind']} {u['id']}{'' if u['up'] is None else ' votes ' + str(u['up'])}{' (on: ' + u['title'][:90] + ')' if u['title'] else ''}: {' '.join(u['text'].split())[:700]}")
