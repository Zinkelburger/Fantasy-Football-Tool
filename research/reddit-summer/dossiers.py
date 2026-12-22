"""Test 2 input: each 2026 player's summer up to the day before the draft, no result shown.

    python dossiers.py 8     # local/dossiers/d00.md ... , players shuffled over the files"""
import json
import pathlib
import random
import re
import sys
from datetime import date

import pairs as P
from batches import story
from summer_outcomes import board, key

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(P.REPO / "engine"))
END, CAP = "2026-09-05", 70


def items():
    from datetime import datetime, timezone
    out = []
    for x in open(P.REPO / "engine/reddit-scraper/corpus/summers.jsonl", encoding="utf-8"):
        p = json.loads(x)
        d = datetime.fromtimestamp(p["created_utc"], timezone.utc).date().isoformat()
        if "2026-06-01" <= d <= END:
            out.append((d, "r/" + p["subreddit"], p["subreddit"].lower(), p["title"], p["id"]))
    for x in open(HERE / "local/bluesky_2026.jsonl", encoding="utf-8"):
        p = json.loads(x)
        if p["created_at"][:10] <= END:
            t = re.sub(r"https?://\S+|\b(?:x|twitter)\.com/\S+|Original post", "", p["text"])
            out.append((p["created_at"][:10], p["handle"].split(".")[0], "", t, p["url"]))
    return sorted(out)


def timelines():
    import brief_feeds as F
    chart = F.depth_asof(P.REPO / "data/briefs/cache/2026/depth_2026.parquet", END)[1]
    slot = {key(r["name"]): r for r in chart}
    all_, junk = items(), re.compile(r"\[highlight\]|\bjersey|\bmadden|\brate my|\bmock\b|\bwho should|\bdays? until", re.I)
    out = {}
    for k, (n, pos, team, rank) in board(2026).items():
        team = P.CODE.get(team, team)
        me = slot.get(k)
        mates = [r["name"] for r in chart if P.CODE.get(r["team"], r["team"]) == team and r["pos"] == pos and key(r["name"]) != k][:5]
        sub = P.SRC.TEAM_SUBS.get(team, "").lower()
        names = [n, *mates]
        full = [re.compile(rf"\b{re.escape(P.norm(P.SUFFIX.sub('', m)))}\b", re.I) for m in names]
        last = [re.compile(rf"\b{re.escape(P.norm(P.SUFFIX.sub('', m)).split(' ', 1)[-1])}\b") for m in names]
        got, recent = [], []
        for d, src, s, t, i in all_:
            if junk.search(t):
                continue
            nt = P.norm(t)
            w = [j for j in range(len(names)) if full[j].search(nt) or (s and s == sub and last[j].search(nt))]
            if not w:
                continue
            words, o = story(t), date.fromisoformat(d).toordinal()
            if any(o - a <= 3 and len(words & b) >= .5 * max(1, min(len(words), len(b))) for a, b in recent):
                continue
            recent.append((o, words))
            got.append((0 in w, d, src, " ".join(t.split())[:300], i))
        his = [g for g in got if g[0]]
        rest = [g for g in got if not g[0]]
        room = max(12, CAP - len(his))
        keep = sorted((his[-CAP:] if len(his) > CAP else his) + rest[-room:], key=lambda g: g[1])
        out[k] = dict(name=n, pos=pos, team=team, rank=rank, slot=me and me["slot"], mates=mates, items=keep)
    return out


if __name__ == "__main__":
    n, T = int(sys.argv[1]), timelines()
    (HERE / "local/dossiers").mkdir(exist_ok=True)
    (HERE / "local/calls").mkdir(exist_ok=True)
    ks = sorted(T)
    random.Random(7).shuffle(ks)
    ref = {}
    for b in range(n):
        s = []
        for k in ks[b::n]:
            x = T[k]
            s.append(f"## {x['name']} ({x['pos']}, {x['team']}), drafted about {x['rank']:.0f}th overall; depth chart {x['pos']}{x['slot'] or '?'}; room: {', '.join(x['mates'])}")
            for j, (his, d, src, t, i) in enumerate(x["items"], 1):
                s.append(f"{j}. {d} {src}: {t}")
                ref[f"{k}|{j}"] = dict(date=d, src=src, id=i, title=t, his=his)
            s.append("")
        (HERE / f"local/dossiers/d{b:02}.md").write_text("\n".join(s), encoding="utf-8")
    (HERE / "local/dossier_refs.json").write_text(json.dumps(ref, ensure_ascii=False))
    c = [len(T[k]["items"]) for k in ks]
    print(len(ks), "players, items median", sorted(c)[len(c) // 2], "max", max(c), "none", sum(x == 0 for x in c), "chars", sum(len((HERE / f'local/dossiers/d{b:02}.md').read_text()) for b in range(n)))
