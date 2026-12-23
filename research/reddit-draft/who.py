"""Can Opus 5.6 say who a man is from his file alone? One question a season, asked of a model that sees only the files, positions and prices.
   python3 who.py 2025   -> local/<year>/who.json {id: true if named rightly}"""
import json
import re
import sys

import sim
from draft import note
from write_files import ask

y = int(sys.argv[1])
row = sim.ids(y)[1]
F = {q["id"]: q for f in sorted((sim.L / str(y)).glob("f[0-9][0-9].jsonl")) for q in map(json.loads, f.read_text().splitlines())}
ids, got = sorted(F, key=lambda c: row[c]["price"]), {}
for part in range(0, len(ids), 70):
    text = "\n".join(f"{c} | {row[c]['pos']} | price {row[c]['price']:.0f}{'' if not row[c].get('rookie') else ' rookie'} | " + note(F[c], lambda i: f"M{i}") for c in ids[part:part + 70])
    a = ask(f"These are NFL players in summer {y}, names hidden, with their average fantasy draft position that year (standard scoring). Use everything you know to say who each one is. "
            'Name every one, best guess when unsure. Answer with one JSON object only: {"25-000": "Full Name", ...}\n\n' + text)
    got |= json.loads(re.search(r"\{.*\}", a, re.S)[0])
K = sim.D.norm_name
ok = {c: K(got.get(c, "")) == K(row[c]["name"]) for c in ids}
(sim.L / str(y) / "who.json").write_text(json.dumps(ok))
for a, b in ((0, 50), (50, 100), (100, 150), (150, 999)):
    s = [ok[c] for c in ids if a < row[c]["price"] <= b]
    print(y, f"price {a}-{b}: named {sum(s)} of {len(s)}")
