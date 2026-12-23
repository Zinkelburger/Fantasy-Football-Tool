"""Which threads can say something about a drafted player: local/keep_<year>.txt, read by collect.py."""
import json
import re
import sys

import units as U

CAMP = re.compile(r"camp\b|practi[cs]e|preseason|depth chart|observ|takeaway|notebook|\breport|first[- ]team|\breps\b|snap|starter|roster|53|\bota|minicamp|scrimmage|\brb|running back|backfield|receiver|\bwr|tight end|\bte\b|offense|rookie|injur|news|notes|stock|impress|stand ?out|coordinator|play ?call", re.I)
for y in map(int, sys.argv[1:]):
    N, keep, n = U.Names(y), [], 0
    for path in (U.CORPUS, U.LOCAL / "discuss.jsonl"):
        for x in path.open(encoding="utf-8"):
            p = json.loads(x)
            if U.datetime.fromtimestamp(p["created_utc"], U.timezone.utc).year != y or p["num_comments"] < 3:
                continue
            n += 1
            t, fan = p["title"], p["subreddit"] in ("fantasyfootball", "DynastyFF")
            named = bool(N.who(t, p["subreddit"]))
            if not U.JUNK.search(t) and "highlight" not in t.lower() and (fan or (named and p["num_comments"] >= 5) or CAMP.search(t) and p["subreddit"] != "nfl" and p["num_comments"] >= 8):
                keep.append(p["id"])
    (U.LOCAL / f"keep_{y}.txt").write_text("\n".join(keep))
    print(y, len(keep), "of", n)
