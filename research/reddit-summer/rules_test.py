"""Do plain word rules do the reader's job? Written on 2021-23 titles, tested on 2024-26. `python rules_test.py`

EXPLORATORY: chosen after the primary results."""
import re
import sys

import polars as pl
from analyse import HERE, effect, load, outcomes, show

sys.path.insert(0, str(HERE.parents[1] / "engine/reddit-scraper"))
import reports as T  # noqa: E402


def out_rule(r):
    """reports.py's own OUT, for this player."""
    post = {"title": r["title"], "url": r["url"], "flair": r["flair"], "created_utc": 1.0, "id": r["pid"]}
    from datetime import datetime, timezone
    post["created_utc"] = datetime.fromisoformat(r["date"]).replace(tzinfo=timezone.utc).timestamp()
    return any(x["kind"] == "out" for x in T.parse(post, lambda t: {r["name"]} if re.search(re.escape(r["name"].split()[-1] if r["name"].split()[-1] not in ("Jr.", "Sr.", "II", "III") else r["name"].split()[-2]), t, re.I) else set()))


def camp_rule(r):
    return T.camp_play(r["title"])


def main():
    R = load()
    o = outcomes(R)
    for name, rule, truth in (("OUT", out_rule, lambda r: r["type"] == "OUT"),
                              ("CAMP PLAY", camp_rule, lambda r: r["type"] == "CAMPPLAY" and r["source"] == "reporter" and not re.search(r"highlight", r["title"], re.I))):
        rows = []
        for lab, ys in (("written on 2021-23", (2021, 2022, 2023)), ("tested on 2024-26", (2024, 2025, 2026)), ("all six", range(2021, 2027))):
            S = [r for r in R if r["year"] in ys]
            hit, t = {id(r) for r in S if rule(r)}, {id(r) for r in S if truth(r)}
            print(f"{name}, {lab}: rule {len(hit)}, reader {len(t)}, precision {len(hit & t) / max(1, len(hit)):.0%}, recall {len(hit & t) / max(1, len(t)):.0%}")
            oo = o.filter(pl.col("year").is_in(list(ys)))
            for who, ids in (("rule", hit), ("reader", t)):
                h = {(r["year"], r["key"]) for r in S if id(r) in ids}
                for m in ("p", "miss4"):
                    e = effect(oo, h, m)
                    if e:
                        rows.append(dict(kind=name, years=lab, by=who, outcome=m, **e))
        show(name + ": effect (p = points against price in SD, miss4 = games missed weeks 1-4)", rows, f"rule_{name.split()[0].lower()}.csv")


if __name__ == "__main__":
    main()
