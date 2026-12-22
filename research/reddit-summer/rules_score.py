"""How often a reports.py line agrees with the reader's label. `python rules_score.py [--show ROLE]`

The "rules against the reader" table of README.md. Every drafted player a title is
labelled for is a name the rules may see, as in real use. Local labels are needed."""
import argparse
import collections
import pathlib
import re
import sys
from datetime import datetime, timezone

from analyse import load

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "engine/reddit-scraper"))
import reports as T  # noqa: E402

LINES = {"OUT or HURT": (("out", "hurt"), ("OUT", "HURT")), "BACK": (("back",), ("BACK",)),
         "ROLE": (("role",), ("JOB", "SHARE", "PLAN"))}
YEARS = {"rules written on 2021-23": (2021, 2022, 2023), "2024-26": (2024, 2025, 2026)}


def lines(rows):
    """{(post, player): (row, the rules' report or None)}"""
    posts, out = collections.defaultdict(list), {}
    for r in rows:
        posts[r["pid"]].append(r)
    for pid, rs in posts.items():
        rx = {r["name"]: re.compile(rf"\b{re.escape(T._surname(r['name']))}\b", re.I) for r in rs}
        ts = datetime.fromisoformat(rs[0]["date"]).replace(tzinfo=timezone.utc).timestamp()
        post = {"id": pid, "title": rs[0]["title"], "url": rs[0]["url"], "flair": rs[0]["flair"], "created_utc": ts}
        got = {x["player"]: x for x in T.parse(post, lambda t: {n for n, x in rx.items() if x.search(t)})}
        out.update({(pid, r["name"]): (r, got.get(r["name"])) for r in rs})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--show", choices=[*LINES], help="print this line's disagreements")
    a = ap.parse_args()
    for years, ys in YEARS.items():
        got = lines([r for r in load() if r["year"] in ys]).values()
        for name, (kinds, types) in LINES.items():
            made = [(r, x) for r, x in got if x and x["kind"] in kinds]
            true = sum(r["type"] in types for r, _ in got)
            hit = sum(r["type"] in types for r, _ in made)
            print(f"{years:26} {name:12} lines {len(made):5}  right {hit / len(made):.0%}  found {hit / true:.0%} of {true}")
            if a.show == name:
                for r, x in made:
                    if r["type"] not in types:
                        print("   ", r["type"], r["name"], "|", x["what"], "|", r["title"][:170])


if __name__ == "__main__":
    main()
