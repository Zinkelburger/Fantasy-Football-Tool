"""Write reader batches to local/batches. No outcomes."""
import json, random, re, sys, os, bisect, collections
from common import *
random.seed(20260906)
B = LOCAL / "batches"; B.mkdir(exist_ok=True); (LOCAL / "labels").mkdir(exist_ok=True)
def dump(prefix, items, n):
    k = 0
    for i in range(0, len(items), n):
        with open(B / f"{prefix}{k:02d}.txt", "w") as f:
            for id_, t in items[i:i + n]: f.write(f"### {id_}\n{t}\n\n")
        k += 1
    print(prefix, len(items), "items", k, "files")
S = json.load(open(LOCAL / "notes_scored.json"))
dump("notes", [(x["id"], x["masked"][:5000]) for x in S], 48)
ids = []
for y in SRC:
    xs = [x for x in S if x["year"] == y]; ids += random.sample(xs, 50)
random.shuffle(ids); json.dump([x["id"] for x in ids], open(LOCAL / "ident_ids.json", "w"))
dump("ident", [(x["id"], x["masked"][:5000]) for x in ids], 50)
Q = json.load(open(LOCAL / "claims_scored.json"))
dump("claims", [(c["id"], " ".join(c["masked"].split())) for c in Q], 260)
# substance: 40 non-empty notes a year, up to 8 sentences
raw = json.load(open(LOCAL / "notes_raw.json")); sent = []
for y in SRC:
    for x in random.sample([r for r in raw if r["year"] == y and r["text"]], 40):
        parts = [" ".join(p.split()) for p in re.split(r"(?<=[.!?])[\"”)*]*\s+(?=[\"“*(A-Z])|\n+", x["text"])]
        parts = [p for p in parts if len(p) >= 15]
        for p in random.sample(parts, min(8, len(parts))): sent.append(dict(year=y, player=x["name"], s=p))
random.shuffle(sent)
for i, s in enumerate(sent): s["id"] = f"s{i:04d}"
json.dump(sent, open(LOCAL / "sentences.json", "w"))
dump("sent", [(s["id"], f"[about {s['player']}, preseason {s['year']}] {s['s'][:600]}") for s in sent], 240)
