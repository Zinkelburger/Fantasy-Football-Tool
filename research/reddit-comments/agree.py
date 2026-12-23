"""Do a file's labels belong to its text? For each block of 50 lines: how often a plain word test (injury words <-> an
injury label, camp plays, NONE) agrees with the label, against the same labels moved to the next block. python3 agree.py 2022"""
import pathlib, re, sys
d = pathlib.Path(__file__).resolve().parent / f"local/{sys.argv[1]}/lines"
INJ = re.compile(r"injur|\bhurt|hamstring|\bknee|ankle|\bPUP\b|\bIR\b|surgery|practic(?:e|ing) (?:today|yesterday)|limp|groin|concussion|return(?:s|ed|ing)? to practice|suspen|healthy|torn|\bACL|carted", re.I)
H = {"OUT", "HURT", "BACK"}
low = []
for b in sorted(d.glob("b*.tsv")):
    t = [x.split("\t", 3)[3] for x in b.read_text().splitlines()]
    r = [x.split("\t") for x in (d / b.name.replace("b", "r", 1)).read_text().splitlines()]
    w, l = [bool(INJ.search(x.split(") ", 1)[-1])) or bool(INJ.search(x)) for x in t], [x[1] in H for x in r]
    out = []
    for i in range(0, len(t), 50):
        idx = range(i, min(i + 50, len(t)))
        hit = [w[j] for j in idx if l[j]]
        out.append(f"{sum(hit)}/{len(hit)}")
        if len(hit) >= 3 and sum(hit) / len(hit) < .6:
            low.append((b.name, i, sum(hit), len(hit)))
    tot = [w[j] for j in range(len(t)) if l[j]]
    sh = [w[(j + 137) % len(t)] for j in range(len(t)) if l[j]]
    print(b.name, "injury labels on a line with injury words:", " ".join(out), f"| all {sum(tot)/len(tot):.0%}, labels moved {sum(sh)/len(sh):.0%}")
print("blocks to look at:", low or "none")
