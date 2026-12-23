"""The title study (research/reddit-summer) searched and matched traded men on the wrong team. Which titles
did it miss, and do its results move?

    recheck_titles.py batch     # local/recheck/new.tsv: the missed titles, masked, for a reader (reddit-summer/RUBRIC.md)
    recheck_titles.py test      # its main test, before and after, once local/recheck/labels.tsv exists

Changes nothing in research/reddit-summer/local."""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "reddit-summer"))
import analyse as A  # noqa: E402
import batches as B  # noqa: E402
import pairs as P  # noqa: E402

OUT = HERE / "local/recheck"


def new_rows():
    old = [json.loads(x) for x in open(HERE.parent / "reddit-summer/local/rows.jsonl", encoding="utf-8")]
    seen = {(r["pid"], r["key"]) for r in old}
    known = {(r["pid"], r["key"]) for x in open(HERE.parent / "reddit-summer/local/pairs.jsonl", encoding="utf-8") for r in [json.loads(x)]}
    ros, end = P.rosters(), {y: P.last_day(y) for y in P.YEARS}
    m, moved, rows, ids = {y: P.matcher(y, ros) for y in P.YEARS}, set(), [], set()
    price = json.loads((P.REPO / "engine/league-sim/data/summer_teams.json").read_text())
    for y in P.YEARS:
        for k, (n, *_r) in P.board(y).items():
            if len(price[str(y)].get(n, ())) > 1:
                moved.add((y, k))
        path = P.REPO / f"engine/league-sim/data/adp_standard_{y}.json"
        for r in json.loads(path.read_text()) if path.exists() else ():
            if r.get("team_later"):
                moved.add((y, P.board.__globals__["key"](r["name"])))
    for path in (P.REPO / "engine/reddit-scraper/corpus/summers.jsonl", HERE / "local/discuss.jsonl"):
        for x in open(path, encoding="utf-8"):
            p = json.loads(x)
            d = P.datetime.fromtimestamp(p["created_utc"], P.timezone.utc).date().isoformat()
            y = int(d[:4])
            if p["id"] in ids or y not in m or d > end[y] or p["subreddit"].lower() not in P.SUB_TEAM:
                continue
            ids.add(p["id"])
            hits = P.find(p["title"], p["subreddit"], m[y])
            for k, name, pos, tm, r in hits:
                if (y, k) in moved and (p["id"], k) not in known:
                    rows.append({"pid": p["id"], "year": y, "date": d, "sub": p["subreddit"], "key": k, "name": name, "pos": pos, "team": tm, "rank": r,
                                 "title": " ".join(p["title"].split()), "n_named": len(hits)})
    full, last = B.people()
    rows = [r for r in rows if not B.JUNK.search(r["title"]) and r["n_named"] <= 4 and not r["title"].rstrip().endswith("?") and "highlight" not in r["title"].lower()]
    out, recent = [], {}
    for r in sorted(old + rows, key=lambda r: (r["year"], r["key"], r["date"], r["pid"])):
        w, day = B.story(r["title"]), B.date.fromisoformat(r["date"]).toordinal()
        me = recent.setdefault((r["year"], r["key"]), [])
        if (r["pid"], r["key"]) not in seen:
            if any(day - d <= 3 and len(w & v) >= .5 * max(1, min(len(w), len(v))) for d, v in me):
                continue
            out.append(dict(r, masked=B.mask(r, full, last)))
        me.append((day, w))
    return out


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    if sys.argv[1] == "batch":
        R = new_rows()
        (OUT / "rows.json").write_text(json.dumps(R, ensure_ascii=False))
        (OUT / "new.tsv").write_text("".join(f"{i}\t{r['pos']}\t{r['masked']}\n" for i, r in enumerate(R)), encoding="utf-8")
        print(len(R), "missed titles,", len({(r["year"], r["key"]) for r in R}), "player-seasons", A.Counter(r["year"] for r in R))
    else:
        old, R = A.load(), json.loads((OUT / "rows.json").read_text())
        new = []
        for x in (OUT / "labels.tsv").read_text().splitlines():
            q = x.split("\t")
            if len(q) == 4 and q[1] in [*A.TYPES, "NONE"]:
                new.append(dict(R[int(q[0])], type=q[1], dir=int(q[2]), source=q[3]))
        print(len(new), "of", len(R), "new titles labelled")
        t = {}
        for name, rows in (("before", old), ("after", old + new)):
            o = A.outcomes(rows)
            t[name] = {k: A.effect(o, h, "p") for k, h in A.cells(rows).items() if k[0] != "NONE" and len(h) >= A.MIN}
        for k in sorted(t["after"], key=str):
            b, a = t["before"].get(k), t["after"][k]
            if a:
                print(f"{k[0]:9}{k[1]:+d}  " + (f"n={b['n']:4} {b['effect']:+.2f} ({b['lo']:+.2f}, {b['hi']:+.2f})" if b else "too few") + f"  ->  n={a['n']:4} {a['effect']:+.2f} ({a['lo']:+.2f}, {a['hi']:+.2f})")
