"""Substance shares by year from the sentence labels, with agreement against 90 hand labels."""
import collections, csv, json
import numpy as np
from common import *
S = {x["id"]: x for x in json.load(open(LOCAL / "sentences.json"))}; L = {}
for f in sorted((LOCAL / "labels").glob("sent*.txt")):
    for l in open(f):
        w = l.split()
        if len(w) >= 3: L[w[0]] = (w[1], int(w[2]))
rng = np.random.default_rng(1); out = []
for y in (*SRC, "all"):
    q = [(S[i]["player"], str(S[i]["year"]), *L[i]) for i in L if y == "all" or S[i]["year"] == y]; n = len(q)
    by = collections.defaultdict(list)
    for p, yy, c, fr in q: by[p + yy].append((c, fr))
    ks = list(by)
    def ci(fn):
        b = [np.mean([fn(*t) for k in rng.choice(ks, len(ks)) for t in by[k]]) for _ in range(1000)]; return f"{np.mean([fn(c, fr) for _, _, c, fr in q]):.0%} ({np.percentile(b, 2.5):.0%}-{np.percentile(b, 97.5):.0%})"
    out.append(dict(year=y, notes=len(ks), sentences=n, role_injury_fact=ci(lambda c, f: c == "R"), role_fact_not_in_free_feed=ci(lambda c, f: c == "R" and not f), past_stat=ci(lambda c, f: c == "S"),
                    price=ci(lambda c, f: c == "P"), reasoned_mechanism=ci(lambda c, f: c == "M"), opinion=ci(lambda c, f: c == "O"), filler=ci(lambda c, f: c == "F"),
                    new_and_specific=ci(lambda c, f: c == "M" or (c == "R" and not f))))
for r in out: print(r)
with open(RESULTS / "substance.csv", "w") as f: w = csv.DictWriter(f, out[0]); w.writeheader(); w.writerows(out)
M = json.load(open(LOCAL / "mycheck_labels.json")); a = [(M[i][0], L[i][0]) for i in M if i in L]
po = np.mean([x == y for x, y in a]); m1, m2 = collections.Counter(x for x, _ in a), collections.Counter(y for _, y in a); pe = sum(m1[c] * m2[c] for c in m1) / len(a) ** 2
print("agreement", round(po, 2), "kappa", round((po - pe) / (1 - pe), 2), "mine", m1, "reader", m2, "R agree", sum(x == y == "R" for x, y in a))
g = lambda c: c in "OF"
print("substantive-vs-not agreement", np.mean([g(x) == g(y) for x, y in a]))
for y in SRC:
    n = notes(y); b = {k: body(t) for k, t in n.items()}; e = sum(not t for t in b.values()); w = [len(t.split()) for t in b.values() if t]
    print(y, "files", len(n), "empty", e, "median words", np.median(w))
