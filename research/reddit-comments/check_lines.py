"""Every label file holds exactly its own lines, once each, in order. python3 check_lines.py 2022 [eyes]"""
import pathlib
import sys
d = pathlib.Path(__file__).resolve().parent / f"local/{sys.argv[1]}/{sys.argv[2] if len(sys.argv) > 2 else 'lines'}"
bad = 0
for b in sorted(d.glob("b*.tsv")):
    want = [x.split("\t")[0] for x in b.read_text().splitlines()]
    r = d / b.name.replace("b", "r", 1)
    rows = [x.split("\t") for x in r.read_text().splitlines()] if r.exists() else []
    got = [x[0] for x in rows]
    s = "ok" if got == want else f"NOT RIGHT: {len(got)} of {len(want)}, foreign {len(set(got) - set(want))}, missing {len(set(want) - set(got))}, twice {len(got) - len(set(got))}"
    bad += s != "ok"
    print(b.name, s, "| fields", {len(x) for x in rows}, "| named", (d / r.name.replace("r", "k", 1).replace(".tsv", ".json")).exists())
print("all right" if not bad else f"{bad} files not finished or not right")
