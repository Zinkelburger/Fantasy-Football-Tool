#!/usr/bin/env python3
"""Before/after measurement of resolve_names.py over the saved corpus. Read-only.

Two steps, each its own process so two copies of the module never share state:

    # 1. dump every mention one resolver makes (run once per resolver)
    python measure.py dump  --resolver DIR  --out OLD.jsonl
    python measure.py dump  --resolver ../..  --out NEW.jsonl
    # (add --shard I/N to split the work across N processes, then cat the parts)

    # 2. compare the two dumps; prints the table and writes the diff sample
    python measure.py compare OLD.jsonl NEW.jsonl --sample sample.txt

DIR is a directory holding a resolve_names.py (plus its non_players.json,
alias_overrides.json and combined_with_depth.csv). The dump scans, the way
mcp_server.py does:

    title     each corpus post title, thread_title = the title
    body      each post selftext,     thread_title = the title
    comment   each of the 151,400 comments, thread_title = its post's title
    rtitle    each research-cache title (corpus/research.sqlite3 discovery
              entries, 1,068), thread_title = the title

A mention is "confident" when its tier is not review/ambiguous/default (the
split mcp_server._names_in uses) and "uncertain" otherwise. DST rows are left
out of every count.

"Full-name mentions dropped" uses the CURRENT pool (combined_with_depth.csv in
the repo) for both runs: a (unit, player) pair where the player's full name
appears in the text (suffix-blind, punctuation-blind) but the resolver neither
reports him confidently nor lists him as an uncertain candidate. URLs are
removed before the plain match: a slug like ".../a_post_about_justin_jefferson/"
is not a mention.
"""
import argparse
import collections
import csv
import importlib
import json
import pathlib
import random
import re
import sqlite3
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
SCRAPER = HERE.parents[1]
CORPUS = SCRAPER / "corpus"
UNCERTAIN = ("review", "ambiguous", "default")


def _load(resolver_dir):
    sys.path.insert(0, str(resolver_dir))
    sys.path.insert(1, str(SCRAPER))          # FootballPlayer.py
    R = importlib.import_module("resolve_names")
    return R


def research_titles():
    db = sqlite3.connect(f"file:{CORPUS / 'research.sqlite3'}?mode=ro", uri=True)
    posts = {}
    for k, d in db.execute("select key, data from cache"):
        if "discovery" in k:
            for p in json.loads(d).get("posts", []):
                posts[p["id"]] = p
    return posts


def dump(args):
    R = _load(pathlib.Path(args.resolver).resolve())
    pool_csv = pathlib.Path(args.resolver).resolve() / "combined_with_depth.csv"
    players, aliases, keys, cap, defaults, firsts = R.load_pool(str(pool_csv))
    dst = {p.player_name for p in players if str(p.player_depth or "").startswith("DST")}

    def scan(text, title):
        out = []
        for m in R.scan(text or "", aliases, keys, thread_title=title, cap_required=cap,
                        defaults=defaults, first_names=firsts):
            if m.player.player_name in dst:
                continue
            out.append([m.player.player_name, m.alias, m.raw, m.tier, m.sent_idx,
                        m.word_idx, [c.player_name for c in m.candidates if c.player_name not in dst],
                        m.sentence[:240]])
        return out

    posts = [json.loads(l) for l in open(CORPUS / "posts.jsonl", encoding="utf-8")]
    title_of = {p["id"]: p.get("title", "") for p in posts}
    t0 = time.time()
    shard, nshards = (int(x) for x in args.shard.split("/"))
    with open(args.out, "w", encoding="utf-8") as out:
        def emit(kind, uid, pid, text, title):
            out.write(json.dumps({"kind": kind, "id": uid, "post": pid,
                                  "m": scan(text, title)}) + "\n")
        if shard == 0:
            for p in posts:
                emit("title", p["id"], p["id"], p.get("title", ""), p.get("title", ""))
                emit("body", p["id"], p["id"], p.get("selftext", "") or "", p.get("title", ""))
            for pid, p in research_titles().items():
                emit("rtitle", pid, pid, p["title"], p["title"])
        n = 0
        with open(CORPUS / "comments.jsonl", encoding="utf-8") as fh:
            for k, line in enumerate(fh):
                if k % nshards != shard:
                    continue
                c = json.loads(line)
                emit("comment", c["id"], c.get("post_id"), c.get("body") or "",
                     title_of.get(c.get("post_id"), ""))
                n += 1
                if args.limit and n >= args.limit:
                    break
                if n % 25000 == 0:
                    print(n, round(time.time() - t0), file=sys.stderr, flush=True)
    print("done", n, "comments", round(time.time() - t0), "s", file=sys.stderr)


# ------------------------------------------------------------------ compare

SUF = re.compile(r"\s+(jr|sr|ii|iii|iv|v)\.?$", re.I)


def fnorm(s):
    s = s.lower().replace("’", "'")
    s = re.sub(r"'s\b", "", s)
    s = re.sub(r"['.\-]", "", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def full_name_matcher():
    rows = list(csv.DictReader(open(SCRAPER / "combined_with_depth.csv", encoding="utf-8")))
    by = collections.defaultdict(list)
    for r in rows:
        if str(r.get("Depth", "")).startswith("DST"):
            continue
        by[fnorm(SUF.sub("", r["Player"]))].append(r["Player"])
    rx = re.compile(r"\b(" + "|".join(sorted(map(re.escape, by), key=len, reverse=True)) + r")\b")
    url = re.compile(r"\(?https?://\S+|\bwww\.\S+|\br/\w+/comments/\S+")
    return lambda text: {n for m in rx.finditer(fnorm(url.sub(" ", text))) for n in by[m.group(1)]}


def _sets(rec):
    conf, unc = set(), set()
    for name, alias, raw, tier, *_rest in rec["m"]:
        if tier in UNCERTAIN:
            unc.update(_rest[2])
        else:
            conf.add(name)
    return conf, unc - conf


def compare(args):
    full = full_name_matcher()
    texts = {}
    posts = [json.loads(l) for l in open(CORPUS / "posts.jsonl", encoding="utf-8")]
    for p in posts:
        texts["title", p["id"]] = p.get("title", "")
        texts["body", p["id"]] = p.get("selftext", "") or ""
    for pid, p in research_titles().items():
        texts["rtitle", pid] = p["title"]
    with open(CORPUS / "comments.jsonl", encoding="utf-8") as fh:
        for line in fh:
            c = json.loads(line)
            texts["comment", c["id"]] = c.get("body") or ""

    def load(path):
        return {(r["kind"], r["id"]): r for r in map(json.loads, open(path, encoding="utf-8"))}
    old, new = load(args.old), load(args.new)
    stats = {"old": collections.Counter(), "new": collections.Counter()}
    diffs = []
    for key, text in texts.items():
        kind = key[0]
        fn = full(text)
        for label, run in (("old", old), ("new", new)):
            rec = run.get(key)
            if rec is None:
                continue
            conf, unc = _sets(rec)
            s = stats[label]
            s[kind, "mentions"] += sum(1 for m in rec["m"] if m[3] not in UNCERTAIN)
            s[kind, "uncertain"] += sum(1 for m in rec["m"] if m[3] in UNCERTAIN)
            s[kind, "pairs"] += len(conf)
            s[kind, "units_with"] += bool(conf)
            s[kind, "fullname_pairs"] += len(fn)
            s[kind, "fullname_dropped"] += len(fn - conf - unc)
            s[kind, "fullname_uncertain"] += len((fn - conf) & unc)
            if label == "new" and kind in ("comment", "rtitle") and key in old:
                oc, _ = _sets(old[key])
                for n in conf - oc:
                    diffs.append(("added", key, n))
                for n in oc - conf:
                    diffs.append(("removed", key, n))
    rows = [("comment", "Comment mentions found (confident)", "mentions"),
            ("comment", "Comment (comment, player) pairs, confident", "pairs"),
            ("comment", "Comments with at least one player", "units_with"),
            ("comment", "Comment mentions marked uncertain", "uncertain"),
            ("comment", "Full-name pairs in comments", "fullname_pairs"),
            ("comment", "  dropped (not reported at all)", "fullname_dropped"),
            ("comment", "  reported only as uncertain", "fullname_uncertain"),
            ("body", "Post-body full-name pairs dropped", "fullname_dropped"),
            ("title", "Corpus-title full-name pairs dropped", "fullname_dropped"),
            ("rtitle", "Research-title (title, player) pairs, confident", "pairs"),
            ("rtitle", "Research-title full-name pairs dropped", "fullname_dropped")]
    out = ["| Measure | Old | New |", "|---|---:|---:|"]
    for kind, label, k in rows:
        out.append(f"| {label} | {stats['old'][kind, k]:,} | {stats['new'][kind, k]:,} |")
    table = "\n".join(out)
    print(table)
    print(f"\ncomment pairs added {sum(1 for d in diffs if d[0]=='added' and d[1][0]=='comment'):,}, "
          f"removed {sum(1 for d in diffs if d[0]=='removed' and d[1][0]=='comment'):,}")
    if args.table:
        pathlib.Path(args.table).write_text(table + "\n", encoding="utf-8")
    if args.sample:
        random.seed(args.seed)
        pool = [d for d in diffs if d[1][0] == "comment"]
        pick = random.sample(pool, min(args.n, len(pool)))
        with open(args.sample, "w", encoding="utf-8") as fh:
            for i, (what, key, name) in enumerate(pick):
                run = new if what == "added" else old
                m = next((m for m in run[key]["m"] if m[0] == name), None)
                sent = (m[7] if m else texts[key][:240]).replace("\n", " ")
                raw, tier = (m[2], m[3]) if m else ("?", "?")
                fh.write(f"D{i:02d} {what:7s} [{name}] raw={raw!r} tier={tier} | {sent}\n")
    if args.titles:
        with open(args.titles, "w", encoding="utf-8") as fh:
            for key in sorted(k for k in texts if k[0] == "rtitle"):
                oc, _ = _sets(old[key]); nc, _ = _sets(new[key])
                fn = full(texts[key])
                for n in sorted((oc | nc) - fn):
                    tag = ("both" if n in oc and n in nc else "old" if n in oc else "new")
                    fh.write(f"{tag:4s} {n} | {texts[key][:150]}\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dump")
    d.add_argument("--resolver", required=True)
    d.add_argument("--out", required=True)
    d.add_argument("--limit", type=int, default=0)
    d.add_argument("--shard", default="0/1", help="I/N: this process does every Nth comment")
    c = sub.add_parser("compare")
    c.add_argument("old")
    c.add_argument("new")
    c.add_argument("--sample")
    c.add_argument("--titles", help="write every non-full-name research-title hit, old vs new")
    c.add_argument("--table")
    c.add_argument("--n", type=int, default=60)
    c.add_argument("--seed", type=int, default=2027)
    args = ap.parse_args()
    dump(args) if args.cmd == "dump" else compare(args)


if __name__ == "__main__":
    main()
