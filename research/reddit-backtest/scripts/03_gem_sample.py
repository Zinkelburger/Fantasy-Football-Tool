"""Prefilter every pre-draft unit, draw 1,500 survivors at random. No outcomes."""
import collections, json, os, random, shutil, sys, time
from common import *
SNAP = LOCAL / "engine_snapshot"
if not SNAP.exists():
    SNAP.mkdir()
    for f in (REPO / "engine/reddit-scraper").iterdir():
        if f.suffix in (".py", ".csv", ".json"): shutil.copy(f, SNAP / f.name)
    shutil.copytree(REPO / "engine/reddit-scraper/wordlist", SNAP / "wordlist")
sys.path.insert(0, str(SNAP)); os.chdir(SNAP)
import gems as G
idx = G.NameIndex.from_csv(); t0 = time.time()
P = {p["id"]: p for p in jl(CORPUS / "posts.jsonl")}; C = jl(CORPUS / "comments.jsonl"); by = {c["id"]: c for c in C}
n = collections.Counter(); S = []
def when(c, p): return p["created_utc"] if c["created_utc"] == 1787000000.0 else c["created_utc"]
for c in C:
    p = P.get(c["post_id"]);
    if not p: n["no post"] += 1; continue
    if when(c, p) >= DRAFT_UTC or p["created_utc"] >= DRAFT_UTC: n["after draft"] += 1; continue
    n["units"] += 1
    par = by.get((c["parent_id"] or "")[3:]); par = par["body"] if par else ""
    ok, sig = G.keep(c["body"], G.subreddit_of(p["permalink"]), idx, parent=par, title=p["title"])
    if ok: S.append(dict(id=c["id"], post=p["id"], sub=G.subreddit_of(p["permalink"]), title=p["title"], parent=par[:500], text=c["body"], t=when(c, p), players=sig["players"], inferred=sig["players_inferred"], kind="comment"))
for p in P.values():
    if p["created_utc"] >= DRAFT_UTC: continue
    for k, para in enumerate([p["title"], *G.paragraphs(p["selftext"])]):
        n["units"] += 1
        ok, sig = G.keep(para, G.subreddit_of(p["permalink"]), idx, title=p["title"], is_title=k == 0)
        if ok: S.append(dict(id=f"{p['id']}-{k}", post=p["id"], sub=G.subreddit_of(p["permalink"]), title=p["title"], parent="", text=para, t=p["created_utc"], players=sig["players"], inferred=sig["players_inferred"], kind="post"))
n["survivors"] = len(S)
random.seed(20260906); X = random.sample(S, 1500)
json.dump(X, open(LOCAL / "gem_sample.json", "w")); json.dump(dict(n), open(RESULTS / "gem_sample_counts.json", "w"))
from collections import Counter
print(dict(n), Counter(x["kind"] for x in X), round(time.time() - t0), "s")
rows = [(x["id"], f"[r/{x['sub']}] THREAD: {x['title']}\nPLAYERS NAMED: {', '.join(x['players'])}\n" + (f"REPLYING TO: {' '.join(x['parent'].split())}\n" if x["parent"] else "") + "TEXT: " + " ".join(x["text"][:1500].split())) for x in X]
for k in range(12):
    with open(LOCAL / f"batches/gems{k:02d}.txt", "w") as f:
        for i, t in rows[k * 125:(k + 1) * 125]: f.write(f"### {i}\n{t}\n\n")
