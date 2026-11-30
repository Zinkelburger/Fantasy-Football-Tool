#!/usr/bin/env python3
"""Measure the gem prefilter on the saved corpus.

    .venv-league-sim/bin/python engine/reddit-scraper/measure_prefilter.py [--write] [--sample N]

Reports, in order of how much they say:

  1. leave-one-out recall on the 14 hindsight gems: for each gem, the rule
     concepts that fire on that gem and on no other labelled gem are removed,
     and the gem must survive on vocabulary the other 13 also use;
  2. independent recall proxies: (a) of the comments September's distillers
     cited for a `role` or `injury` claim (corpus/claims.jsonl, written before
     these rules existed), the share the prefilter keeps, against the same
     share for `sentiment`/`market` claims as a contrast; (b) survival of
     comments using mechanism wording an independent reviewer chose (that list
     informed the rebuilt vocabulary, so it is no longer independent);
  3. precision: of a fixed random sample of survivors, the share hand-labelled
     gem-like (prefilter_precision_labels.json; labels by the written gem
     definition, ids only);
  4. volume: comments and post passages surviving.

In-sample recall on all 14 is printed too, but it is a fit, not a measure.
The prefilter will miss gems; reading a whole thread remains the fallback
when a specific question matters.

--write saves numbers and comment ids (never text) to
prefilter_measurement.json. --sample N writes N random survivors with text to
corpus/precision_sample.txt (gitignored) for labelling. The corpus is local
and gitignored, so tests re-run this only with GEMS_CORPUS_TEST=1.
"""

import argparse
import collections
import json
import pathlib
import random
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gems as G  # noqa: E402

CORPUS = HERE / "corpus"
OUT = HERE / "prefilter_measurement.json"
LABELS = HERE / "prefilter_precision_labels.json"
SAMPLE_SEED = 2027

# The 14 gems of review §1.3: (player, unit). A unit is a comment id, or
# (post id, "title") / (post id, "para:<text the paragraph contains>").
LABELLED = [
    ("Emanuel Wilson", "p6zxd49"),
    ("Matthew Golden", "p7hedr2"),
    ("Tre Tucker", ("1vlzwks", "para:Tre Tucker")),
    ("Christian Watson", "p62skih"),
    ("Chuba Hubbard", "p7fopff"),
    ("Stefon Diggs", "p69rd69"),
    ("Isaiah Likely", "p7f8ae6"),
    ("Eli Stowers", ("1vz4aky", "title")),
    ("Jaylen Warren", "p61slo8"),
    ("Tony Pollard", "p7lvifh"),
    ("Denzel Boston", "p7rrm58"),
    ("Jalen Coker", "p7l3vg5"),
    ("Alec Pierce", "p61057e"),
    ("Kenneth Walker", "p71g3vg"),
]
# Second sources named in the review row (Likely 9/4, Tucker 9/2); reported, not counted.
ALTERNATES = [("Isaiah Likely", "p7r9kpn"), ("Tre Tucker", "p7bzvyy")]

# Mechanism wording chosen by the 2026-11-30 independent verifier, not drawn
# from the gem quotes. Kept verbatim so the survival rate is comparable.
INDEPENDENT = {
    "snap count": r"\bsnap counts?\b",
    "percent of snaps": r"\b\d{1,3} ?percent of (?:the )?(?:snaps|touches|targets|carries)",
    "route participation": r"route participation|routes run|running routes on",
    "short yardage": r"short[- ]yardage",
    "third/passing down": r"\b(?:third|3rd|passing)[- ]down (?:back|role|work)",
    "named starter": r"named (?:the )?starter|starting job|won the job|the starting (?:rb|wr|te|qb|role)",
    "lead/rb1 role": r"\b(?:lead|rb1|wr1|alpha) role\b",
    "pecking order": r"pecking order|1a|1b",
    "split/timeshare": r"time ?share|split (?:carries|work|snaps|reps)",
    "ir/pup": r"\b(?:placed on ir|on the pup|designated to return)\b",
}


def split_alternatives(pattern):
    """Top-level alternatives of a regex (split on | outside parentheses)."""
    out, depth, cur, i = [], 0, "", 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "\\":
            cur += pattern[i:i + 2]
            i += 2
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "|" and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    return out + [cur]


def phrase_rules():
    """Every top-level alternative of every concept as its own rule:
    (concept#k, needles, regex). The stringent unit for leave-one-out."""
    rules = []
    for name, needles, rx in G.RULES:
        for k, alt in enumerate(split_alternatives(rx.pattern)):
            rules.append((f"{name}#{k}", needles, re.compile(alt)))
    return rules


def read_jsonl(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def rule_of(sig):
    if sig["strong"]:
        return "role concept"
    if len(sig["weak"]) >= 2:
        return "two weak role words + context"
    return "team-voiced role change, cheap player"


def label_counts(labels, kept_ids):
    """(gem_like, labelled_in_sample) over labels whose id is still a survivor."""
    rows = [v for k, v in labels.get("labels", {}).items() if k in kept_ids]
    return sum(1 for v in rows if v == "gem-like"), len(rows)


def measure(index=None, corpus=CORPUS, labels_path=LABELS, labelled=None, alternates=None):
    index = index or G.NameIndex.from_csv()
    labelled_units = LABELLED if labelled is None else labelled
    alternate_units = ALTERNATES if alternates is None else alternates
    posts = {p["id"]: p for p in read_jsonl(corpus / "posts.jsonl")}
    comments = read_jsonl(corpus / "comments.jsonl")
    sub = {pid: G.subreddit_of(p.get("permalink")) for pid, p in posts.items()}
    by_id = {c["id"]: c for c in comments}

    def context_of(c):
        parent = c.get("parent_id") or ""
        up = by_id.get(parent[3:], {}).get("body", "") if parent.startswith("t1_") else ""
        return {"parent": up, "title": posts.get(c.get("post_id"), {}).get("title", "")}

    kept, by_rule, by_sub = set(), collections.Counter(), collections.Counter()
    inferred = 0
    for c in comments:
        ok, s = G.keep(c.get("body") or "", sub.get(c.get("post_id"), ""), index=index, **context_of(c))
        if ok:
            kept.add(c["id"])
            inferred += s["players_inferred"]
            by_rule[rule_of(s)] += 1
            by_sub[sub.get(c.get("post_id"), "") or "?"] += 1

    post_units = post_kept = 0
    for pid, p in posts.items():
        units = [("title", p.get("title") or "")] + [
            (f"para:{i}", part) for i, part in enumerate(G.paragraphs(p.get("selftext")))]
        for key, text in units:
            post_units += 1
            ok, _ = G.keep(text, sub.get(pid, ""), index=index, title=p.get("title", ""),
                           is_title=key == "title")
            post_kept += ok

    def unit_args(unit):
        """(text, subreddit, kwargs) for a labelled unit."""
        if isinstance(unit, str):
            c = by_id[unit]
            return c.get("body") or "", sub.get(c.get("post_id"), ""), context_of(c)
        pid, key = unit
        title = posts[pid].get("title", "")
        if key == "title":
            return title, sub.get(pid, ""), {"is_title": True}
        needle = key.split(":", 1)[1]
        text = next(x for x in G.paragraphs(posts[pid].get("selftext")) if needle in x)
        return text, sub.get(pid, ""), {"title": title}

    rows, fired = [], []
    for player, unit in labelled_units + alternate_units:
        text, s, kw = unit_args(unit)
        ok, sig = G.keep(text, s, index=index, **kw)
        concepts = set(G.strong_terms(text.lower()))
        rows.append({"player": player, "unit": unit if isinstance(unit, str) else list(unit),
                     "survives": bool(ok), "alternate": (player, unit) in alternate_units,
                     "concepts": sorted(concepts),
                     "player_named": player in (sig or {}).get("players", [])})
        fired.append(concepts)

    # Leave-one-out over the labelled gems (alternates excluded from both
    # sides), at two grains: whole concepts, and single phrases (each top-level
    # alternative of a concept), which is the stringent one.
    n = len(labelled_units)
    phrases = phrase_rules()
    p_fired = []
    for player, unit in labelled_units:
        text, _s, _kw = unit_args(unit)
        p_fired.append(set(G.strong_terms(text.lower(), phrases)))
    loo = loo_phrase = 0
    for k, (player, unit) in enumerate(labelled_units):
        text, s, kw = unit_args(unit)
        others = set().union(*[fired[j] for j in range(n) if j != k])
        own = fired[k] - others
        ok, _ = G.keep(text, s, index=index, rules=[r for r in G.RULES if r[0] not in own], **kw)
        p_others = set().union(*[p_fired[j] for j in range(n) if j != k])
        p_own = p_fired[k] - p_others
        ok_p, _ = G.keep(text, s, index=index, rules=[r for r in phrases if r[0] not in p_own], **kw)
        rows[k]["concepts_only_this_gem"] = sorted(own)
        rows[k]["survives_leave_one_out"] = bool(ok)
        rows[k]["phrases_only_this_gem"] = sorted(p_own)
        rows[k]["survives_leave_one_phrase_out"] = bool(ok_p)
        loo += ok
        loo_phrase += ok_p

    # Independent wording.
    ind_rx = {k: re.compile(v, re.I) for k, v in INDEPENDENT.items()}
    hit, kept_ind = collections.Counter(), collections.Counter()
    any_hit = any_kept = 0
    for c in comments:
        body = c.get("body") or ""
        if len(body) < G.MIN_CHARS:
            continue
        tags = [k for k, rx in ind_rx.items() if rx.search(body)]
        if not tags or not index.named(body):
            continue
        ok = c["id"] in kept
        any_hit += 1
        any_kept += ok
        for t in tags:
            hit[t] += 1
            kept_ind[t] += ok

    # Distiller-cited comments (independent of these rules).
    claim_rows = read_jsonl(corpus / "claims.jsonl") if (corpus / "claims.jsonl").exists() else []
    cited = collections.defaultdict(set)
    for r in claim_rows:
        if r.get("comment") in by_id:
            cited["role/injury" if r.get("type") in ("role", "injury") else "sentiment/market"].add(r["comment"])
    mech = cited["role/injury"]
    opinion = cited["sentiment/market"] - mech

    labels = json.loads(labels_path.read_text(encoding="utf-8")) if labels_path.exists() else {}
    gem_like, labelled_n = label_counts(labels, kept)
    labelled = [r for r in rows if not r["alternate"]]
    return {
        "corpus": {"posts": len(posts), "comments": len(comments), "post_units": post_units},
        "leave_one_out_recall": f"{loo}/{n}",
        "leave_one_phrase_out_recall": f"{loo_phrase}/{n}",
        "distiller_cited_survival": {
            "role_or_injury_claim_comments": f"{len(mech & kept)}/{len(mech)}",
            "share": round(len(mech & kept) / max(len(mech), 1), 3),
            "contrast_sentiment_or_market_only": f"{len(opinion & kept)}/{len(opinion)}",
            "contrast_share": round(len(opinion & kept) / max(len(opinion), 1), 3)},
        "independent_wording_survival": {
            "note": "the verifier's phrases informed the rebuilt rules; not independent any more",
            "all": f"{any_kept}/{any_hit}",
            "share": round(any_kept / max(any_hit, 1), 3),
            "by_phrase": {k: f"{kept_ind[k]}/{hit[k]}" for k in INDEPENDENT}},
        "precision": {"gem_like": gem_like, "n": labelled_n,
                      "share": round(gem_like / labelled_n, 3) if labelled_n else None,
                      "labels": labels_path.name, "definition": labels.get("definition")},
        "in_sample_recall": f"{sum(r['survives'] for r in labelled)}/{len(labelled)}",
        "comments_surviving": len(kept),
        "comments_surviving_share": round(len(kept) / max(len(comments), 1), 4),
        "comments_surviving_with_players_from_parent_or_title": inferred,
        "post_units_surviving": post_kept,
        "survivors_by_rule": dict(by_rule),
        "survivors_by_subreddit": dict(by_sub.most_common()),
        "labelled": rows,
        "limits": ("Leave-one-out recall and independent-wording survival are the estimates of "
                   "recall; the 14 were found by hindsight, so in-sample recall is a fit. Precision "
                   "is one labeller's reading of a random sample. The prefilter will miss gems; "
                   "reading a whole thread remains the fallback when a specific question matters."),
        "_kept_ids": sorted(kept),
    }


def write_sample(res, n, corpus=CORPUS):
    """N random survivors with text to corpus/precision_sample.txt (gitignored)."""
    comments = {c["id"]: c for c in read_jsonl(corpus / "comments.jsonl")}
    posts = {p["id"]: p for p in read_jsonl(corpus / "posts.jsonl")}
    ids = random.Random(SAMPLE_SEED).sample(res["_kept_ids"], min(n, len(res["_kept_ids"])))
    out = []
    for cid in ids:
        c = comments[cid]
        title = posts.get(c.get("post_id"), {}).get("title", "")
        out.append(f"### {cid} | {title[:90]}\n{' '.join((c.get('body') or '').split())[:600]}\n")
    path = corpus / "precision_sample.txt"
    path.write_text("\n".join(out), encoding="utf-8")
    return path, ids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="save prefilter_measurement.json")
    ap.add_argument("--sample", type=int, default=0, help="write N random survivors for labelling")
    args = ap.parse_args()
    if not (CORPUS / "comments.jsonl").exists():
        sys.exit("no local corpus (engine/reddit-scraper/corpus/ is gitignored)")
    res = measure()
    if args.sample:
        path, _ = write_sample(res, args.sample)
        print(f"wrote {path}")
    res.pop("_kept_ids")
    print(json.dumps({k: v for k, v in res.items() if k != "labelled"}, indent=1))
    for r in res["labelled"]:
        loo = "" if r["alternate"] else (
            f"  loo={'ok' if r['survives_leave_one_out'] else 'MISS'}"
            f" phrase-loo={'ok' if r['survives_leave_one_phrase_out'] else 'MISS'} own={r['phrases_only_this_gem']}")
        print(f"  {'ok ' if r['survives'] else 'MISS'} {r['player']:18} {r['concepts']}{loo}"
              + ("  (alternate)" if r["alternate"] else ""))
    if args.write:
        OUT.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {OUT.name}")


if __name__ == "__main__":
    main()
