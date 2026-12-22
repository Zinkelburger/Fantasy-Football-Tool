"""One player's summer of 2026: every title and wire post that names him or a teammate at his position,
and whether our scraper had it.

    ../../.venv-league-sim/bin/python case.py "Chuba Hubbard" [--comments 40]

Marks: HAD = in the corpus we drafted with; REPORTED = reports.py makes a line of it; MISSED = never collected."""
import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone

import pairs as P
import polars as pl
from summer_outcomes import key

CORPUS = P.REPO / "engine/reddit-scraper/corpus"


def day(ts):
    return datetime.fromtimestamp(ts, timezone.utc).date().isoformat()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("player")
    ap.add_argument("--comments", type=int, default=0, help="also N saved comments that name him, oldest first")
    ap.add_argument("--match", default="", help="regex a comment must also contain")
    a = ap.parse_args()
    import mcp_server as S
    import reports as T
    sys.path.insert(0, str(P.REPO / "engine"))
    import brief_feeds as F
    chart = F.depth_asof(P.REPO / "data/briefs/cache/2026/depth_2026.parquet", "2026-09-05")[1]
    him = next(r for r in chart if key(r["name"]) == key(a.player))
    me, pos, team = him["name"], him["pos"], P.CODE.get(him["team"], him["team"])
    mates = [f"{r['name']}" for r in chart if r["team"] == him["team"] and r["pos"] == pos and r is not him][:7]
    names = [me, *mates]
    print(f"{me} {pos} {team}; depth chart slot {him['slot']}; same room: {', '.join(mates)}")
    o = pl.read_parquet(P.HERE / "local/outcomes.parquet").filter((pl.col("year") == 2026) & (pl.col("key") == key(a.player)))
    for r in o.iter_rows(named=True):
        print(f"price rank {r['rank']:.0f}; games {r['games']}; {r['p']:.1f} points per team game, {r['z_p']:+.1f} SD against price")
    sub, full = P.SRC.TEAM_SUBS[team].lower(), {n: re.compile(rf"\b{re.escape(P.norm(P.SUFFIX.sub('', n)))}\b", re.I) for n in names}
    last = {n: re.compile(rf"\b{re.escape(P.norm(P.SUFFIX.sub('', n)).split(' ', 1)[-1])}\b") for n in names}
    who = lambda t, s: [n for n in names if full[n].search(P.norm(t)) or (s == sub and last[n].search(P.norm(t)))]  # noqa: E731
    had = {p["id"] for p in S._read_jsonl(CORPUS / "posts.jsonl")}
    seen, rows = set(), []
    for f in ("summers.jsonl", "posts.jsonl"):
        for x in open(CORPUS / f, encoding="utf-8"):
            p = json.loads(x)
            d, s = day(p["created_utc"]), (p.get("subreddit") or p.get("permalink", "//?/").split("/")[2]).lower()
            if p["id"] in seen or not "2026-06-01" <= d <= "2026-09-05":
                continue
            w = who(p["title"], s)
            if w:
                seen.add(p["id"])
                rep = [T.line(r) for r in T.parse(p, S._title_names) if key(r["player"]) in {key(n) for n in w}]
                rows.append((d, "HAD" if p["id"] in had else "MISSED", s, p["id"], "*" if me in w else " ", p["title"], (p.get("selftext") or "")[:300], rep))
    for x in open(P.HERE / "local/bluesky_2026.jsonl", encoding="utf-8"):
        p = json.loads(x)
        w = [n for n in names if full[n].search(P.norm(p["text"]))]
        if w and p["created_at"][:10] <= "2026-09-05":
            rows.append((p["created_at"][:10], "WIRE", p["handle"].split(".")[0], "-", "*" if me in w else " ", p["text"], "", []))
    for d, h, s, i, star, t, body, rep in sorted(rows):
        print(f"{d} {h:6} {star} {s} {i} | {' '.join(t.split())[:330]}" + (f"  || {' '.join(body.split())[:220]}" if body and star == "*" else "") + (f"  >> REPORTED: {rep[0]}" if rep else ""))
    if a.comments:
        title = {p["id"]: p["title"] for p in S._read_jsonl(CORPUS / "posts.jsonl")}
        out = []
        for x in open(CORPUS / "comments.jsonl", encoding="utf-8"):
            c = json.loads(x)
            if last[me].search(c["body"]) and day(c["created_utc"]) <= "2026-09-05" and (not a.match or re.search(a.match, c["body"], re.I)) and len(c["body"]) > 60:
                out.append((day(c["created_utc"]), c["post_id"], c["id"], " ".join(c["body"].split())[:600]))
        print(f"\nCOMMENTS naming him: {len(out)}, showing {min(len(out), a.comments)}")
        step = max(1, len(out) // a.comments)
        for d, pid, cid, b in sorted(out)[::step][:a.comments]:
            print(f"  {d} {cid} [{title.get(pid, '')[:70]}] {b}")


if __name__ == "__main__":
    main()
