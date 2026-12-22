"""Sportsbook player props -> market-implied fantasy points. Pure maths, no network.

Input: event-odds JSON from The Odds API (one event or a list), as saved by
odds_props.py. Output: what the books' prices imply for each player. It is a
market number, not a projection of ours, and it is never blended with one, nor
with any ESPN projection.

How a price becomes an average, per book, then the median across books:
  yards       the over/under pair is stripped of the book's margin, then the mean is
              solved from a skewed shape (rushing, receiving) or a symmetric one
              (passing). Spreads fitted in research/odds-backtests/prop_shapes.py.
  counts      receptions, passing touchdowns, interceptions: Poisson.
  touchdowns  P(scores at least once) -> expected touchdowns, Poisson. Books mostly
              post only the "Yes" side, so its margin cannot be read; ONE_SIDED_MARGIN is
              an ASSUMPTION and every row that used it says so.

Nothing is filled in. A stat no book priced is listed in `missing`, `points` is
None, and only `priced_points` (the sum of what was priced) is given.
"""
from __future__ import annotations

import math
from statistics import median

from injury_check import norm

LABEL = "market-implied from sportsbook props (The Odds API); not a projection"
MARKETS = {"player_pass_yds": "pass_yds", "player_pass_tds": "pass_tds",
           "player_pass_interceptions": "pass_interceptions", "player_rush_yds": "rush_yds",
           "player_reception_yds": "reception_yds", "player_receptions": "receptions",
           "player_anytime_td": "touchdowns"}
STANDARD = {"pass_yds": 0.04, "pass_tds": 4.0, "pass_interceptions": -2.0, "rush_yds": 0.1,
            "reception_yds": 0.1, "touchdowns": 6.0}
RECEPTION = {"std": 0.0, "half": 0.5, "ppr": 1.0}
NEEDED = {"QB": ("pass_yds", "pass_tds", "pass_interceptions", "rush_yds", "touchdowns"),
          "RB": ("rush_yds", "reception_yds", "touchdowns"),
          "WR": ("reception_yds", "touchdowns"), "TE": ("reception_yds", "touchdowns")}
NEVER_PRICED = ("fumbles lost", "two-point plays", "return touchdowns")
SKEW = {"rush_yds": (10.886, -0.856), "reception_yds": (10.829, -0.839)}   # (sd/mean)^2 = a * mean^b
PASS_SD = 72.8
MAX_LINE = 1000             # no weekly line is near this: anything above it is a feed error
MAX_CV2 = 2.5               # below about 6 yards the fitted spread is not supported
ONE_SIDED_MARGIN = 0.15     # assumed, unverified: replace once two-sided prices are on file
NOT_PLAYERS = ("d/st", "defense", "no touchdown", "no scorer", "any other")


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def probability(price: float) -> float:
    """American odds -> the price's raw probability, margin included."""
    if not _finite(price) or -100 < price < 100:
        raise ValueError(f"not American odds: {price}")
    return 100 / (price + 100) if price > 0 else -price / (-price + 100)


def _above(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2))


def _yards_above(stat: str, line: float, mean: float) -> float:
    if stat == "pass_yds":
        return _above((line - mean) / PASS_SD)
    a, b = SKEW[stat]
    k = 1 / min(MAX_CV2, a * mean ** b)
    return _above(3 * math.sqrt(k) * ((max(line, 0) / mean) ** (1 / 3) - 1 + 1 / (9 * k)))


def _count_over(line: float, mean: float) -> float:
    """P(over), given that the bet is not a push."""
    def pmf(n):
        return math.exp(n * math.log(mean) - mean - math.lgamma(n + 1))
    under = sum(pmf(n) for n in range(math.ceil(line)))
    push = pmf(int(line)) if float(line).is_integer() else 0.0
    return (1 - under - push) / (1 - push)


def mean_from_line(stat: str, line: float, over: float) -> float:
    """The mean at which P(over the line) equals `over` (margin already removed)."""
    if not 0 < over < 1 or line < 0:
        raise ValueError(f"bad quote: line {line}, over {over}")
    f = _count_over if stat not in ("pass_yds", *SKEW) else (lambda x, m: _yards_above(stat, x, m))
    lo, hi = 1e-3, 1500.0 if stat in ("pass_yds", *SKEW) else 60.0
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(line, mid) < over else (lo, mid)
    return (lo + hi) / 2


def _quotes(events: list[dict]):
    """(event, player, stat, book, {side: {line: price}}, [malformed quotes])"""
    for e in events:
        for b in e.get("bookmakers", []):
            for m in b.get("markets", []):
                stat = MARKETS.get(m.get("key"))
                if not stat:
                    continue
                players: dict[str, dict] = {}
                for o in m.get("outcomes", []):
                    who = (o.get("description") or "").strip()
                    if not who or any(x in who.lower() for x in NOT_PLAYERS):
                        continue
                    sides, bad = players.setdefault(who, ({}, []))
                    side, price, line = o.get("name"), o.get("price"), o.get("point")
                    try:
                        probability(price)
                        if line is not None and not (_finite(line) and 0 <= line <= MAX_LINE):
                            raise ValueError
                    except ValueError:
                        bad.append(f"malformed {side} quote (line {line!r}, price {price!r})")
                    else:
                        sides.setdefault(side, {})[line] = price
                for who, (sides, bad) in players.items():
                    yield e, who, stat, b.get("key"), sides, bad


def _book_mean(stat: str, sides: dict) -> tuple[float | None, str | None]:
    """(mean, note). None when the book's quote cannot be read safely."""
    if stat == "touchdowns":
        yes, no = sides.get("Yes"), sides.get("No")
        if not yes:
            return None, "no Yes price"
        p = probability(next(iter(yes.values())))
        if no:
            q = probability(next(iter(no.values())))
            return -math.log(1 - p / (p + q)), None
        return -math.log(1 - p / (1 + ONE_SIDED_MARGIN)), "one-sided"
    over, under = sides.get("Over", {}), sides.get("Under", {})
    both = [x for x in over if x in under and x is not None]
    if not both:
        return None, "no matching over and under"
    pairs = [(x, probability(over[x]), probability(under[x])) for x in both]
    line, p, q = min(pairs, key=lambda t: abs(t[1] - t[2]))     # the book's main line
    return mean_from_line(stat, float(line), p / (p + q)), None


def implied(events: dict | list[dict], positions: dict[str, str] | None = None,
            scoring: dict[str, float] | None = None) -> list[dict]:
    """One row per player, best priced first. `positions` ({name: QB|RB|WR|TE})
    decides which stats a total needs; without it no total is called complete.
    `scoring` overrides the STANDARD per-unit points."""
    weights = {**STANDARD, **(scoring or {})}
    found: dict[tuple, dict] = {}
    where = {norm(n): p for n, p in (positions or {}).items()}
    for e, who, stat, book, sides, bad in _quotes([events] if isinstance(events, dict) else events):
        # Books spell names differently (A.J. / AJ, with or without III): one player, first spelling shown.
        row = found.setdefault((e.get("id"), norm(who)), {"name": who, "event": e, "stats": {}, "skipped": []})
        row["skipped"] += [f"{book} {stat}: {b}" for b in bad]
        try:
            mean, note = _book_mean(stat, sides)
        except (ValueError, OverflowError, ZeroDivisionError):
            mean, note = None, "price could not be converted"
        if mean is None:
            row["skipped"].append(f"{book} {stat}: {note}")
        else:
            row["stats"].setdefault(stat, []).append((mean, note))
    out = []
    for (_, key), row in found.items():
        stats, notes = {}, []
        for stat, vals in row["stats"].items():
            two_sided = [v for v in vals if v[1] is None]
            use = two_sided or vals
            stats[stat] = {"mean": round(median(v[0] for v in use), 2), "books": len(use)}
            if not two_sided:
                notes.append(f"touchdowns: only one side quoted, assumed {ONE_SIDED_MARGIN:.0%} margin")
        pos = where.get(key)
        priced = sum(stats[s]["mean"] * w for s, w in weights.items() if s in stats)
        catches = stats.get("receptions", {}).get("mean")
        need = NEEDED.get(pos)
        missing = sorted(set(need or STANDARD) - set(stats))
        points = {}
        for fmt, per in RECEPTION.items():
            ok = need is not None and not missing and (per == 0 or pos == "QB" or catches is not None)
            points[fmt] = round(priced + per * (catches or 0), 1) if ok else None
        if pos and pos != "QB" and catches is None:
            missing.append("receptions (half and full PPR only)")
        if pos in ("WR", "TE") and "rush_yds" not in stats:
            notes.append("no rushing line: rushing yards not counted")
        if need is None:
            notes.append("position unknown: no total given")
        e = row["event"]
        out.append({"player": row["name"], "event_id": e.get("id"), "position": pos, "away": e.get("away_team"), "home": e.get("home_team"),
                    "kickoff": e.get("commence_time"), "points": points, "priced_points": round(priced, 1),
                    "stats": stats, "missing": missing, "never_priced": list(NEVER_PRICED),
                    "notes": notes, "skipped": row["skipped"], "source": LABEL})
    return sorted(out, key=lambda r: (r["points"]["std"] is None, -(r["points"]["std"] or r["priced_points"]),
                                      r["player"]))
