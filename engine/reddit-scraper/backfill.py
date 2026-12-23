#!/usr/bin/env python3
"""Rebuild past summers' post titles after the fact, one search per drafted player.

    ../../.venv-reddit-scraper/bin/python backfill.py --seasons 2021-2026      # resumable; about 50 minutes a season

Why: a sweep only sees what is on a subreddit's front pages now ("top of the
month", at most 1,000 posts), so a summer nobody swept looked lost. Reddit's
search is not dated like that: a player's surname in his team's subreddit
returns up to 250 posts from any year. This asks for every drafted player of
every season, keeps posts from June 1 to the draft, and saves title, body,
link and flair. No comments (they need the thread: `fetch_thread`) and no votes.

Output: corpus/summers.jsonl, local only. corpus/summers_done.txt lists the
searches already made, with how many posts each returned: 200 or more means
Reddit cut the list, and the TERMS searches then follow for that player. A search
made before that summer was over is made again on any later day.
"""
import argparse
import csv
import json
import pathlib
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
import sources as SRC  # noqa: E402

OUT, DONE = HERE / "corpus" / "summers.jsonl", HERE / "corpus" / "summers_done.txt"
TEAMS = REPO / "engine/league-sim/data/summer_teams.json"
SKILL = ("QB", "RB", "WR", "TE")
FULL = 200
TERMS = ("camp", "practice", "preseason", "starter", "depth chart", "injury", "coach", "reps")
TEAM_TERMS = ("training camp", "depth chart", "first team", "preseason", "practice report", "OTAs", "beat reporter", "running back", "receiver")
FIRST, LAST = (6, 1), (9, 10)
CODES = {"JAX": "JAC", "LA": "LAR", "WSH": "WAS", "OAK": "LV"}


def board(season):
    """[(name, pos, team)] drafted that season: the saved August prices, or the live board."""
    adp = REPO / f"engine/league-sim/data/adp_standard_{season}.json"
    saved = sorted((REPO / f"research/season-review-{season}").glob("board_draftday_*.csv"))
    if adp.exists():
        rows = [(r["name"], r["pos"], r["team"]) for r in json.loads(adp.read_text())]
    elif saved:
        rows = [(r["name"], r["pos"], r["team"]) for r in csv.DictReader(saved[0].open(encoding="utf-8-sig"))]
    else:
        src = json.loads((REPO / "data/ranks/SOURCES.json").read_text())
        if src.get("season") != season:
            sys.exit(f"ERROR: no board for {season}: data/ranks is {src.get('season')}'s. Run engine/update_ranks.py first.")
        rows = [(r["Player"], re.sub(r"\d", "", r["POS"]), r["Team"]) for r in csv.DictReader((REPO / "data/ranks/std_with_depth.csv").open(encoding="utf-8-sig"))]
    return [(n, p, CODES.get(t, t)) for n, p, t in rows if p in SKILL]


def teams(season, name, team):
    """Every team he was on that summer: the one he was drafted on and, when he moved, the one before
    it, whose subreddit has his June (simfl/summer_teams.py, from rosters and trades)."""
    known = json.loads(TEAMS.read_text())
    if str(season) not in known:
        sys.exit(f"ERROR: no summer teams for {season}. From engine/league-sim run: python -m simfl.summer_teams --season {season}")
    return known[str(season)].get(name) or [team]


def bare(name):
    return re.sub(r"\s+(?:Jr\.?|Sr\.?|II|III|IV|V)$", "", name.strip())


def searches(seasons):
    """Ordered, unique (subreddit, query, follow-up base)."""
    out = {}
    for s in seasons:
        for name, _, team in board(s):
            n = bare(name)
            for t in teams(s, name, team):
                if t in SRC.TEAM_SUBS:
                    out[(SRC.TEAM_SUBS[t], f'title:"{n.split(" ", 1)[-1]}"')] = True
            out[("fantasyfootball", f'title:"{n}"')] = True
            out[("nfl", f'title:"{n}"')] = True
    for sub in SRC.TEAM_SUBS.values():
        for t in TEAM_TERMS:
            out[(sub, f'title:"{t}"')] = False
    return out


def already(lines, seasons, today):
    """{(subreddit, "query sort"): posts it returned} not worth asking again: made today,
    or after the last of these summers was over. One made in mid-August knows nothing of
    late August, in August or in December. A line without a date is from 2026-12-22."""
    over = f"{max(seasons)}-{LAST[0]:02d}-{LAST[1]:02d}"
    rows = [x.split("\t") for x in lines if x.count("\t") >= 2]
    day = lambda r: r[3] if len(r) > 3 else "2026-12-22"  # noqa: E731
    return {(r[0], r[1]): int(r[2]) for r in rows if day(r) > over or day(r) == f"{today:%Y-%m-%d}"}


def saved_ids(path):
    """The posts already saved. A run killed while writing leaves half a line: it is
    cut off, and its search was not marked done, so the post comes again."""
    if not path.exists():
        return set()
    raw = path.read_bytes()
    if raw and not raw.endswith(b"\n"):
        raw = raw[:raw.rfind(b"\n") + 1]
        path.write_bytes(raw)
    return {json.loads(x)["id"] for x in raw.decode("utf-8").split("\n") if x}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seasons", required=True, help="2026 or 2021-2026")
    ap.add_argument("--threads", type=int, default=3)
    ap.add_argument("--minutes", type=float, default=600)
    a = ap.parse_args()
    lo, _, hi = a.seasons.partition("-")
    seasons = range(int(lo), int(hi or lo) + 1)
    today = datetime.now(timezone.utc)
    done = already(DONE.read_text().splitlines() if DONE.exists() else [], seasons, today)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    seen = saved_ids(OUT)
    lock, local, stop = threading.Lock(), threading.local(), time.time() + a.minutes * 60
    count = {"q": 0, "new": 0, "failed": 0, "left": 0}

    def reddit():
        if not hasattr(local, "r"):
            from RedditQuery import RedditQuery
            local.r = RedditQuery().reddit
            local.r.config.ratelimit_seconds = 600
        return local.r

    def one(sub, query, sort="new"):
        """How many posts the search returned, now or in an earlier run; None when it failed or time is up."""
        if (sub, f"{query} {sort}") in done:
            return done[(sub, f"{query} {sort}")]
        if time.time() > stop:
            with lock:
                count["left"] += 1
            return None
        for attempt in range(4):
            try:
                hits = list(reddit().subreddit(sub).search(query, sort=sort, time_filter="all", limit=None))
                break
            except Exception as e:  # noqa: BLE001 - retried, then counted and named, never "no posts"
                err = f"{type(e).__name__}"
                time.sleep(20 * (attempt + 1))
        else:
            with lock:
                count["failed"] += 1
                print(f"FAILED r/{sub} {query}: {err}", flush=True)
            return None
        with lock, OUT.open("a", encoding="utf-8") as f, DONE.open("a") as d:
            for s in hits:
                t = datetime.fromtimestamp(s.created_utc, timezone.utc)
                if s.id in seen or t.year not in seasons or not FIRST <= (t.month, t.day) <= LAST:
                    continue
                seen.add(s.id)
                count["new"] += 1
                f.write(json.dumps({"id": s.id, "subreddit": str(s.subreddit), "created_utc": s.created_utc, "title": s.title,
                                    "selftext": (s.selftext or "")[:3000], "url": s.url, "flair": s.link_flair_text or "",
                                    "num_comments": s.num_comments}, ensure_ascii=False) + "\n")
            d.write(f"{sub}\t{query} {sort}\t{len(hits)}\t{today:%Y-%m-%d}\n")
            count["q"] += 1
            if count["q"] % 50 == 0:
                print(f"{count['q']} searches, {count['new']} summer posts, {count['failed']} failed", flush=True)
        return len(hits)

    def job(item):
        (sub, query), player = item
        n = one(sub, query)
        if player and n and n >= FULL:          # cut off at the newest 250: ask again in ways that reach older summers
            one(sub, query, "relevance")
            for t in TERMS:
                one(sub, f'{query} {t}', "relevance")

    with ThreadPoolExecutor(a.threads) as ex:
        list(ex.map(job, searches(seasons).items()))
    whole = not (count["failed"] or count["left"])
    print(f"{'done' if whole else 'NOT COMPLETE, run it again'}: {count['q']} searches, {count['new']} new summer posts, {count['failed']} failed, "
          f"{count['left']} not reached; {len(seen)} saved in {OUT.name}")
    return 0 if whole else 1


if __name__ == "__main__":
    sys.exit(main())
