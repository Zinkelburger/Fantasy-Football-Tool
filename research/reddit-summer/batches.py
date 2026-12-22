"""Masked titles for the blind readers. `python batches.py N` writes N files local/batches/bNN.tsv."""
import json
import pathlib
import random
import re
import sys
from collections import defaultdict
from datetime import date

import pairs as P
import polars as pl

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(P.REPO / "engine/reddit-scraper"))
JUNK = re.compile(r"\bjersey|\bmadden|\bmock\b|\brate my|\bwho (?:do|should|would|wins)|\bshould i\b|\bdays? (?:until|away|till)|\btop 100\b|\bhappy birthday|"
                  r"\b(?:0\.5|half|full|\d+)[- ]?(?:team )?ppr\b.*\?|\btrade (?:advice|help|value)|\bkeeper|\bdynasty\b|\bwallpaper|\bautograph|\bgiveaway|\bNFT\b|\bon this day", re.I)
TEAMS = re.compile(r"#?\b(?:" + "|".join(sorted({w for n in P.SRC.TEAM_NAMES.values() for w in (n, n.split()[-1], " ".join(n.split()[:-1]))} |
                   {"Niners", "Bucs", "Pats", "Jags", "Phins", "Vikes", "Boys", "Football Team", "Commies"}, key=len, reverse=True)) + r")\b[’']?s?", re.I)
YEAR = re.compile(r"\b(?:20[12]\d|’?'?2[0-7](?= season))\b")


def people():
    """Every rostered player's full name, and per (year, team) the surnames, for hiding."""
    d = pl.read_parquet(HERE / "local/rosters.parquet").unique()
    names, last = defaultdict(set), defaultdict(set)
    for s, t, n, _ in d.iter_rows():
        if n:
            f = P.SUFFIX.sub("", n)
            names[s].add(f)
            w = f.split(" ", 1)[-1]
            if w.lower() not in P.WORDS and len(w) > 3:
                last[(s, P.CODE.get(t, t))].add(w)
    return {s: re.compile(r"\b(?:" + "|".join(re.escape(x) for x in sorted(v, key=len, reverse=True)) + r")\b(?:\s+(?:Jr|Sr|II|III)\b\.?)?[’']?s?", re.I) for s, v in names.items()}, \
        {k: re.compile(r"\b(?:" + "|".join(re.escape(x) for x in v) + r")\b") for k, v in last.items()}


def mask(r, full, last):
    n = P.SUFFIX.sub("", r["name"])
    first, sur = n.split(" ", 1)
    loose = lambda s: re.sub(r"[.'’`-]", lambda m: r"[.'’` -]?", re.escape(s).replace(r"\-", "-").replace("\\.", "."))  # noqa: E731
    t = re.sub(rf"\b{loose(n)}(?:\s+(?:Jr|Sr|II|III)\b\.?)?", "[P]", r["title"], flags=re.I)
    t = re.sub(rf"\b{loose(sur)}\b", "[P]", t) if sur.lower() not in P.WORDS or "[P]" not in t else re.sub(rf"\b{loose(sur)}\b", "[P]", t)
    t = re.sub(rf"\b{re.escape(first)}\b(?=\s+\[P\])\s+", "", t)
    if "[P]" in t:
        t = re.sub(rf"\b{re.escape(first)}\b", "[P]", t)
    t = full[r["year"]].sub("[Q]", t)
    k = (r["year"], r["team"])
    if k in last:
        t = last[k].sub("[Q]", t)
    return re.sub(r"\s+", " ", YEAR.sub("[Y]", TEAMS.sub("[T]", t))).strip()[:330]


def story(title):
    return set(re.findall(r"[a-z]{4,}", title.lower())) - {"with", "that", "from", "this", "have", "will", "been", "says", "said"}


def rows():
    """Pairs without obvious junk, one per story: titles sharing half their words within three days."""
    R = [json.loads(x) for x in open(HERE / "local/pairs.jsonl", encoding="utf-8")]
    full, last = people()
    old = lambda r: re.search(r"highlight|throwback|flashback", r["title"], re.I) and any(int(y) < r["year"] for y in re.findall(r"\b20[012]\d\b", r["title"]))  # noqa: E731
    R = [r for r in R if not JUNK.search(r["title"]) and r["n_named"] <= 4 and not r["title"].rstrip().endswith("?") and not old(r)]
    R.sort(key=lambda r: (r["year"], r["key"], r["date"], r["pid"]))
    out, recent = [], defaultdict(list)
    for r in R:
        w, me = story(r["title"]), recent[(r["year"], r["key"])]
        day = date.fromisoformat(r["date"]).toordinal()
        if any(day - d <= 3 and len(w & v) >= .5 * max(1, min(len(w), len(v))) for d, v in me):
            continue
        me.append((day, w))
        r["id"] = f"{r['pid']}-{r['key'].replace(' ', '_')}"
        r["masked"] = mask(r, full, last)
        out.append(r)
    return out


def main():
    n, R = int(sys.argv[1]), rows()
    ids = list(range(len(R)))
    random.Random(20261222).shuffle(ids)
    (HERE / "local/batches").mkdir(exist_ok=True)
    (HERE / "local/labels").mkdir(exist_ok=True)
    with open(HERE / "local/rows.jsonl", "w", encoding="utf-8") as f:
        for i, r in enumerate(R):
            f.write(json.dumps(dict(r, n=i), ensure_ascii=False) + "\n")
    for b in range(n):
        (HERE / f"local/batches/b{b:02}.tsv").write_text("".join(f"{i}\t{R[i]['pos']}\t{R[i]['masked']}\n" for i in ids[b::n]), encoding="utf-8")
    print(len(R), "rows in", n, "files of", len(ids[::n]))


if __name__ == "__main__":
    main()
