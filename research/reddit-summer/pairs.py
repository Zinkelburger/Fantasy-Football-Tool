"""(post, player) rows from the backfilled titles, with the names hidden for the readers.

    python pairs.py     # local/pairs.jsonl (everything), prints counts

In a team's subreddit a surname is enough when nobody else on that team's roster
has it and it is not also an English word; elsewhere the full name is needed."""
import csv
import json
import pathlib
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

import polars as pl

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path[:0] = [str(HERE), str(REPO / "engine/reddit-scraper")]
import backfill  # noqa: E402
import sources as SRC  # noqa: E402
from summer_outcomes import YEARS, board  # noqa: E402

WORDS = set("london love price likely downs hunt cook swift chase fields ford young hill rice white brown green hall moss "
            "penny gay carr washington dell lamb judge pitts bell waller kirk mims pierce lock dallas bigsby ray means strange still wright reed coleman davis johnson jones "
            "williams smith wilson harris jackson allen moore thomas taylor robinson".split())
SUB_TEAM = {v.lower(): k for k, v in SRC.TEAM_SUBS.items()}
CODE = {"JAX": "JAC", "LA": "LAR", "WSH": "WAS", "OAK": "LV"}
SUFFIX = re.compile(r"\s+(?:Jr\.?|Sr\.?|II|III|IV|V)$")
norm = lambda s: re.sub(r"[.'’`]", "", s).replace("-", " ")  # noqa: E731


def last_day(y, games=REPO / "engine/league-sim/data/market/games.csv"):
    first = min(r["gameday"] for r in csv.DictReader(games.open()) if r["season"] == str(y) and r["game_type"] == "REG")
    return min(date(y, 9, 5), date.fromisoformat(first) - timedelta(days=1)).isoformat()


def rosters():
    path = HERE / "local/rosters.parquet"
    if not path.exists():
        import nflreadpy as nfl
        nfl.load_rosters(list(YEARS)).select("season", "team", "full_name", "position").write_parquet(path)
    out = defaultdict(Counter)
    for s, t, n, _ in pl.read_parquet(path).unique().iter_rows():
        if n:
            out[(s, CODE.get(t, t))][norm(SUFFIX.sub("", n)).split(" ", 1)[-1].lower()] += 1
    return out


def matcher(y, namesakes):
    rows = []
    for k, (n, pos, t, r) in board(y).items():
        t, full = CODE.get(t, t), norm(SUFFIX.sub("", n))
        first, last = full.split(" ", 1)
        fx = re.compile(rf"\b{re.escape(full)}\b(?:\s+(?:Jr|Sr|II|III)\b)?", re.I)
        alone = namesakes[(y, t)][last.lower()] <= 1 and last.lower() not in WORDS
        lx = re.compile(rf"(?<![A-Za-z])(?:([A-Z][\w]*)\s+)?({re.escape(last)}|{re.escape(last.upper())})\b(?:\s+(?:Jr|Sr|II|III)\b)?") if alone else None
        rows.append((k, n, pos, backfill.teams(y, n, t), r, fx, lx, first))
    return rows


# A capitalised word before a surname that is not somebody else's first name.
LEADIN = set("qb rb wr te rookie cb s coach hc oc the and with for on that as when if vs but why how is has will while after over like by to from in of at new no year star veteran".split())


def find(title, sub, rows):
    t, team, out = norm(title), SUB_TEAM.get(sub.lower()), []
    for k, n, pos, tm, r, fx, lx, first in rows:
        m = fx.search(t)
        if not m and lx and team in tm:
            for h in lx.finditer(t):
                before = h.group(1)
                if not before or before.lower() in LEADIN or before.lower() == first.lower() or before.isupper():
                    m = h
                    break
                if re.search(rf"\b{re.escape(before)}\b", " ".join(SRC.TEAM_NAMES.values())):
                    m = h
                    break
        if m:
            out.append((k, n, pos, tm[0], r))
    return out


def main():
    ros, rows, seen = rosters(), [], set()
    m = {y: matcher(y, ros) for y in YEARS}
    end = {y: last_day(y) for y in YEARS}
    n = Counter()
    for line in open(REPO / "engine/reddit-scraper/corpus/summers.jsonl", encoding="utf-8"):
        p = json.loads(line)
        d = datetime.fromtimestamp(p["created_utc"], timezone.utc).date().isoformat()
        y = int(d[:4])
        n["posts"] += 1
        if p["id"] in seen or y not in m or d > end[y]:
            n["outside"] += 1
            continue
        seen.add(p["id"])
        hits = find(p["title"], p["subreddit"], m[y])
        n["named"] += bool(hits)
        for k, name, pos, tm, r in hits:
            rows.append({"pid": p["id"], "year": y, "date": d, "sub": p["subreddit"], "key": k, "name": name, "pos": pos, "team": tm,
                         "rank": r, "title": " ".join(p["title"].split()), "url": p["url"], "flair": p["flair"], "n_named": len(hits),
                         "selftext": p["selftext"][:600]})
    with open(HERE / "local/pairs.jsonl", "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    print(dict(n), "pairs", len(rows))
    for y in YEARS:
        z = [r for r in rows if r["year"] == y]
        print(y, "to", end[y], "pairs", len(z), "players", len({r["key"] for r in z}), "of", len(board(y)), Counter(r["date"][5:7] for r in z))
    return rows


if __name__ == "__main__":
    main()
