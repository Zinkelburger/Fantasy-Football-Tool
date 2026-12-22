"""Shared paths, note loading (from the pre-season commits) and name keys."""
import csv, json, pathlib, re, subprocess, unicodedata
HERE = pathlib.Path(__file__).resolve().parent.parent
REPO = HERE.parent.parent
LOCAL, RESULTS = HERE / "local", HERE / "results"
SRC = {2024: ("666ae8e", "analysis"), 2025: ("8fd13c2", "go/analysis"), 2026: ("672b4ee", "data/notes")}
CORPUS = REPO / "engine/reddit-scraper/corpus"
DRAFT_UTC = 1788701400  # 2026-09-06 13:30 UTC
POS = ("QB", "RB", "WR", "TE")
MAX_RANK = 225
ALIAS = {"tank dell": "nathaniel dell", "josh palmer": "joshua palmer", "gabe davis": "gabriel davis",
         "hollywood brown": "marquise brown", "marquise hollywood brown": "marquise brown",
         "cameron ward": "cam ward", "chig okonkwo": "chigoziem okonkwo", "cam skattebo": "cameron skattebo",
         "kenneth walker": "ken walker", "bam knight": "zonovan knight"}

def key(name):
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[.'’`]", "", s).replace("-", " ")
    s = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", "", s)
    s = " ".join(s.split())
    return ALIAS.get(s, s)

def git(*a):
    return subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, check=True).stdout

def notes(year):
    c, d = SRC[year]
    out = {}
    for f in git("ls-tree", "-r", "-z", "--name-only", c, d).decode().split("\0"):
        if f.endswith(".md"):
            out[f.rsplit("/", 1)[1][:-3]] = git("show", f"{c}:{f}").decode("utf-8", "replace")
    return out

def body(text):
    """Text without the generated stub header; '' for an empty stub."""
    t = re.sub(r"(?m)^#+ .*$|^\*\*(Team|Position):\*\*.*$", "", text)
    return t.strip()

def board(year):
    """{key: (name, pos, team, rank)} for priced QB/RB/WR/TE, rank <= MAX_RANK."""
    if year == 2024:
        rows = csv.DictReader(open(REPO / "archive/2024/ADR.csv", encoding="utf-8-sig"))
        it = [(r["Name"], r["Pos"], r["Team"], r["ADP"]) for r in rows]
    elif year == 2025:
        rows = csv.DictReader(open(REPO / "archive/2025/go/std_with_depth.csv", encoding="utf-8-sig"))
        it = [(r["Player"], r["POS"], r["Team"], r["Rank"]) for r in rows]
    else:
        rows = csv.DictReader(open(REPO / "research/season-review-2026/board_draftday_2026-09-06.csv", encoding="utf-8-sig"))
        it = [(r["name"], r["pos"], r["team"], r["rank"]) for r in rows]
    out = {}
    for n, p, t, r in it:
        p = re.sub(r"\d", "", p or "")
        try: r = float(r)
        except ValueError: continue
        if p in POS and r <= MAX_RANK: out[key(n)] = (n, p, t, r)
    return out

def jl(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
