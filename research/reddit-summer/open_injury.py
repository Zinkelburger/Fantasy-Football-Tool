"""EXPLORATORY, suggested by the 2026 receiver cases: an injury still open at the end of August
against one that was closed. The newest OUT, HURT or BACK title decides. `python open_injury.py`"""
from datetime import date

from analyse import effect, load, outcomes, show
from pairs import last_day


def main():
    R = load()
    o, last = outcomes(R), {}
    for r in sorted(R, key=lambda r: r["date"]):
        if r["type"] in ("OUT", "HURT", "BACK"):
            last.setdefault((r["year"], r["key"]), []).append(r)
    end = {y: date.fromisoformat(last_day(y)) for y in range(2021, 2027)}
    ago = lambda k, r: (end[k[0]] - date.fromisoformat(r["date"])).days  # noqa: E731
    g = {
        "newest: OUT, last 14 days": lambda k, x: x[-1]["type"] == "OUT" and ago(k, x[-1]) <= 14,
        "newest: HURT, last 14 days": lambda k, x: x[-1]["type"] == "HURT" and ago(k, x[-1]) <= 14,
        "newest: BACK, last 14 days": lambda k, x: x[-1]["type"] == "BACK" and ago(k, x[-1]) <= 14,
        "newest: BACK, and an OUT before it": lambda k, x: x[-1]["type"] == "BACK" and any(r["type"] == "OUT" for r in x),
        "newest: BACK, never an OUT": lambda k, x: x[-1]["type"] == "BACK" and not any(r["type"] == "OUT" for r in x),
        "hurt 21+ days and still OUT or HURT": lambda k, x: x[-1]["type"] != "BACK" and ago(k, x[-1]) <= 14 and ago(k, x[0]) - ago(k, x[-1]) >= 21,
        "OUT only before August 1": lambda k, x: any(r["type"] == "OUT" for r in x) and all(r["date"][5:] < "08-01" for r in x if r["type"] == "OUT"),
    }
    rows = []
    for name, f in g.items():
        h = {k for k, x in last.items() if f(k, x)}
        for m in ("p", "miss4", "ppg"):
            e = effect(o, h, m)
            if e:
                rows.append(dict(group=name, outcome=m, **e))
    show("open and closed injuries", rows, "open_injury.csv")


if __name__ == "__main__":
    main()
