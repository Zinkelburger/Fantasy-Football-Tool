"""One reader's file is whole: every player of dNN.md once, in order, fields valid. python3 check_summer.py 2026 haiku_a 03"""
import json
import pathlib
import re
import sys

y, reader, nn = sys.argv[1:]
d = pathlib.Path(__file__).resolve().parent / f"local/{y}"
text = (d / f"d{nn}.md").read_text()
want = re.findall(rf"^## ({int(y) % 100}-\d{{3}}) \|", text, re.M)
size = {b.split(" ", 2)[1]: len(re.findall(r"^\d+\. ", b, re.M)) for b in re.split(r"(?m)^(?=## )", text) if b.strip()}
f, bad, got = d / reader / f"r{nn}.jsonl", [], []
for i, x in enumerate(f.read_text().splitlines() if f.exists() else [], 1):
    try:
        r = json.loads(x)
        got.append(r["id"])
        if r["call"] not in (-1, 0, 1) or r["sure"] not in (1, 2, 3) or not r["summary"]:
            bad.append(f"line {i}: call, sure or summary")
        bad += [f"line {i}: no line {q['n']} for {r['id']}" for q in r["items"] if not 1 <= int(q["n"]) <= size.get(r["id"], 0)]
    except (ValueError, KeyError, TypeError) as e:
        bad.append(f"line {i}: {type(e).__name__} {e}")
if got != want:
    bad.append(f"players: {len(got)} of {len(want)}, missing {[w for w in want if w not in got][:9]}, in order {got == [w for w in want if w in got]}")
print("ok" if not bad else "NOT RIGHT\n" + "\n".join(bad[:15]))
