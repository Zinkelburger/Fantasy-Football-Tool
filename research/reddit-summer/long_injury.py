"""EXPLORATORY: 'hurt three weeks and nobody has said he is back', by reader and by word rules. `python long_injury.py`"""
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timezone

import numpy as np
import polars as pl
from analyse import HERE, effect, load, outcomes, show
from pairs import last_day

sys.path.insert(0, str(HERE.parents[1] / "engine/reddit-scraper"))
import reports as T  # noqa: E402

END = {y: date.fromisoformat(last_day(y)) for y in range(2021, 2027)}


def by_rule():
    """Newest-last [(days before the end, OUT/HURT/BACK)] per player from reports.py on every matched title."""
    import json
    got, SHIPPED = defaultdict(list), defaultdict(list)
    for x in open(HERE / "local/pairs.jsonl", encoding="utf-8"):
        r = json.loads(x)
        sur = re.sub(r"\s+(?:Jr\.?|Sr\.?|II|III|IV)$", "", r["name"]).split(" ", 1)[-1]
        post = {"title": r["title"], "url": r["url"], "flair": r["flair"], "id": r["pid"], "created_utc": datetime.fromisoformat(r["date"]).replace(tzinfo=timezone.utc).timestamp()}
        for h in T.parse(post, lambda t: {r["name"]} if re.search(rf"\b{re.escape(sur)}\b", t, re.I) else set()):  # noqa: B023
            SHIPPED[(r["year"], r["key"])].append(h)
            if h["kind"] in ("out", "hurt", "back"):
                got[(r["year"], r["key"])].append(((END[r["year"]] - date.fromisoformat(r["date"])).days, h["kind"].upper()))
    shipped = {k for k, v in SHIPPED.items() if T.open_injury(v, datetime(k[0], END[k[0]].month, END[k[0]].day, 23, 59, tzinfo=timezone.utc).timestamp())}
    return {k: sorted(v, reverse=True) for k, v in got.items()}, shipped


def by_reader(R):
    got = defaultdict(list)
    for r in R:
        if r["type"] in ("OUT", "HURT", "BACK"):
            got[(r["year"], r["key"])].append(((END[r["year"]] - date.fromisoformat(r["date"])).days, r["type"]))
    return {k: sorted(v, reverse=True) for k, v in got.items()}


def unbroken(x):
    """The reports after the last one that he was back."""
    return x[max((n for n, (_, t) in enumerate(x) if t == "BACK"), default=-1) + 1:]


def long(x, fresh=14, span=21):
    x = unbroken(x)
    return bool(x) and x[-1][0] <= fresh and x[0][0] - x[-1][0] >= span


def reopened(x):
    """Three weeks of reports, still open, but reported back at some point."""
    return x[-1][1] != "BACK" and x[-1][0] <= 14 and x[0][0] - x[-1][0] >= 21 and not long(x)


def main():
    R = load()
    o = outcomes(R)
    rule, shipped = by_rule()
    rows, val = [], {(r["year"], r["key"]): r for r in o.iter_rows(named=True)}
    for who, g in (("reader", by_reader(R)), ("rule", rule)):
        h = {k for k, x in g.items() if long(x) and k in val}
        sets = {"all": h, "newest is HURT": {k for k in h if g[k][-1][1] == "HURT"}, "newest is OUT": {k for k in h if g[k][-1][1] == "OUT"},
                "short: under 21 days, still open": {k for k, x in g.items() if x[-1][1] != "BACK" and x[-1][0] <= 14 and not long(x)},
                "back in between, then hurt again": {k for k, x in g.items() if reopened(x)},
                "rank 1-100": {k for k in h if val.get(k, {}).get("rank", 999) <= 100}, "span 14 days": {k for k, x in g.items() if long(x, 14, 14)}, "span 28 days": {k for k, x in g.items() if long(x, 14, 28)},
                **{str(y): {k for k in h if k[0] == y} for y in range(2021, 2027)}}
        if who == "rule":
            sets["reports.open_injury, as shipped"] = shipped
            sets["as shipped, 2021-2025"] = {k for k in shipped if k[0] < 2026}
        for n, s in sets.items():
            e = effect(o, s, "p")
            if e:
                q = [val[k] for k in s if k in val]
                rows.append(dict(by=who, group=n, **e, points=round(float(np.mean([v["r_p"] for v in q])), 2), missed=round(float(np.mean([v["miss4"] for v in q])), 2)))
        print(who, len(h), "2026:", sorted(f"{val[k]['name']} {val[k]['z_p']:+.1f}" for k in h if k[0] == 2026))
    show("hurt 21+ days, newest report within 14 days, nobody says he is back", rows, "long_injury.csv")
    for r in rows:
        print(f"   {r['by']:7}{r['group']:34} points a game against price {r['points']:+.2f}, games missed weeks 1-4 {r['missed']:.2f}")


if __name__ == "__main__":
    main()
