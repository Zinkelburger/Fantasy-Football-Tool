"""Fetch the comments of a past summer's threads. Resumable; Reddit text stays in local/.

    ../../.venv-reddit-scraper/bin/python collect.py discuss            # finds r/fantasyfootball and r/DynastyFF discussion threads
    ../../.venv-reddit-scraper/bin/python collect.py threads 2022       # comments of every thread of that summer; about 70 minutes

Threads: `engine/reddit-scraper/corpus/summers.jsonl` (found by player name) and
local/discuss.jsonl (found by topic: sleepers, busts, camp risers). Only threads with
three comments or more. One request a thread gives up to 500 comments. Votes are saved
to test whether they mean anything; user names are not saved.
"""
import json
import pathlib
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
SCRAPER = HERE.parent.parent / "engine/reddit-scraper"
sys.path.insert(0, str(SCRAPER))
LOCAL = HERE / "local"
YEARS = range(2021, 2027)
TOPICS = """sleeper|sleepers|deep sleepers|late round|bust|busts|fade|avoid|breakout|league winner|undervalued|overvalued|value ADP|my guys|bold predictions|hot takes|
training camp|camp news|camp buzz|beat reporter|beat reporters|risers fallers|stock up stock down|preseason usage|preseason snaps|first team reps|depth chart|backfield|committee|
handcuff|handcuffs|rookie running backs|rookie wide receivers|target share|vacated targets|who are you targeting|who are you higher on|who are you avoiding|change my mind|convince me|
fan of|as a fan|team subreddit|local beat|offense preview|team preview|outlook|player a day|injury concerns|holdout|dead zone|zero RB|hero RB|tiers|rankings|draft strategy|draft guide|ADP""".replace("\n", "").split("|")

lock, local, count = threading.Lock(), threading.local(), {"ok": 0, "comments": 0, "failed": 0}


def reddit():
    if not hasattr(local, "r"):
        from dotenv import load_dotenv
        load_dotenv(SCRAPER / ".env")
        from RedditQuery import RedditQuery
        local.r = RedditQuery().reddit
        local.r.config.ratelimit_seconds = 600
    return local.r


def when(t):
    return datetime.fromtimestamp(t, timezone.utc)


def in_summer(t):
    d = when(t)
    return d.year in YEARS and (6, 1) <= (d.month, d.day) <= (9, 10)


def post(s, chars=None):
    return {"id": s.id, "subreddit": str(s.subreddit), "created_utc": s.created_utc, "title": s.title, "selftext": (s.selftext or "")[:chars],
            "url": s.url, "flair": s.link_flair_text or "", "num_comments": s.num_comments}


def tries(f, name):
    for n in range(4):
        try:
            return f()
        except Exception as e:  # noqa: BLE001 - retried, then counted and named
            err = type(e).__name__
            time.sleep(15 * (n + 1))
    with lock:
        count["failed"] += 1
        print(f"FAILED {name}: {err}", flush=True)
    return None


def discuss():
    out = LOCAL / "discuss.jsonl"
    seen = {json.loads(x)["id"] for x in out.open()} if out.exists() else set()
    seen |= {json.loads(x)["id"] for x in (SCRAPER / "corpus/summers.jsonl").open()}

    def one(q):
        sub, text, sort = q
        hits = tries(lambda: list(reddit().subreddit(sub).search(text, sort=sort, time_filter="all", limit=None)), q)
        with lock, out.open("a", encoding="utf-8") as f:
            for s in hits or ():
                if s.id not in seen and in_summer(s.created_utc):
                    seen.add(s.id)
                    count["ok"] += 1
                    f.write(json.dumps(post(s, 3000), ensure_ascii=False) + "\n")

    jobs = [(sub, f'title:"{t.strip()}"', sort) for sub in ("fantasyfootball", "DynastyFF") for t in TOPICS for sort in ("relevance", "comments")]
    jobs += [("fantasyfootball", f'{t.strip()} {y}', "relevance") for t in TOPICS for y in YEARS]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, jobs))
    print(len(jobs), "searches", count, "saved", len(seen))


def moved():
    """Men who changed teams: search every team they had that summer, where the first collection
    looked only in the price file's team (engine/league-sim/simfl/summer_teams.py)."""
    import backfill
    out, log = LOCAL / "discuss.jsonl", LOCAL / "moved_done.txt"
    seen = {json.loads(x)["id"] for p in (out, SCRAPER / "corpus/summers.jsonl") for x in p.open()}
    done = {tuple(x.split("\t")[:2]) for x in backfill.DONE.read_text().splitlines()} | {tuple(x.split("\t")) for x in (log.read_text().splitlines() if log.exists() else ())}
    jobs = sorted({q for y in YEARS for q in backfill.searches([y]) if q[0] in backfill.SRC.TEAM_SUBS.values()} - {(s, q.rsplit(" ", 1)[0]) for s, q in done} - done)
    print(len(jobs), "searches", flush=True)

    def one(q):
        hits = tries(lambda: list(reddit().subreddit(q[0]).search(q[1], sort="new", time_filter="all", limit=None)), q)
        if hits is None:
            return
        if len(hits) >= backfill.FULL:
            hits += tries(lambda: list(reddit().subreddit(q[0]).search(q[1], sort="relevance", time_filter="all", limit=None)), q) or []
        with lock, out.open("a", encoding="utf-8") as f, log.open("a") as d:
            for s in hits:
                if s.id not in seen and in_summer(s.created_utc):
                    seen.add(s.id)
                    count["ok"] += 1
                    f.write(json.dumps(post(s, 3000), ensure_ascii=False) + "\n")
            d.write("\t".join(q) + "\n")

    with ThreadPoolExecutor(3) as ex:
        list(ex.map(one, jobs))
    print("moved players:", len(jobs), "searched", count)


def threads(y):
    out, done = LOCAL / f"threads_{y}.jsonl", LOCAL / f"done_{y}.txt"
    if out.exists():                              # a run killed while writing leaves half a line
        raw = out.read_bytes()
        if raw and not raw.endswith(b"\n"):
            out.write_bytes(raw[:raw.rfind(b"\n") + 1])
    have = set(done.read_text().split()) if done.exists() else set()
    keep = LOCAL / f"keep_{y}.txt"                # written by keep.py; without it, every thread
    keep = set(keep.read_text().split()) if keep.exists() else None
    todo = {}
    for path in (SCRAPER / "corpus/summers.jsonl", LOCAL / "discuss.jsonl"):
        for x in path.open(encoding="utf-8") if path.exists() else ():
            p = json.loads(x)
            if when(p["created_utc"]).year == y and p["num_comments"] >= 3 and p["id"] not in have and (keep is None or p["id"] in keep):
                todo[p["id"]] = p
    rank = {"fantasyfootball": 0, "DynastyFF": 1, "nfl": 3}
    todo = sorted(todo.values(), key=lambda p: rank.get(p["subreddit"], 2))
    print(y, len(todo), "threads to read,", len(have), "read before", flush=True)

    def one(p):
        def get():
            s = reddit().submission(id=p["id"])
            s.comment_sort, s.comment_limit = "old", 500
            s.comments.replace_more(limit=0 if p["subreddit"] == "nfl" else 2, threshold=20)
            return post(s), [{"id": c.id, "parent": c.parent_id, "t": c.created_utc, "score": c.score, "body": c.body,
                              "op": bool(c.is_submitter)} for c in s.comments.list()]
        got = tries(get, p["id"])
        if got is None:
            return
        with lock, out.open("a", encoding="utf-8") as f, done.open("a") as d:
            f.write(json.dumps({**got[0], "comments": got[1]}, ensure_ascii=False) + "\n")
            f.flush()
            d.write(p["id"] + "\n")
            count["ok"] += 1
            count["comments"] += len(got[1])
            if count["ok"] % 200 == 0:
                print(f"{y}: {count}", flush=True)

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, todo))
    print(f"{y}: {'done' if not count['failed'] else 'NOT COMPLETE, run it again'} {count}", flush=True)


if __name__ == "__main__":
    LOCAL.mkdir(exist_ok=True)
    if sys.argv[1] in ("discuss", "moved"):
        globals()[sys.argv[1]]()
    else:
        for year in sys.argv[2:]:
            count.update(ok=0, comments=0, failed=0)
            threads(int(year))
