"""One file per group of players: what the summer's comments and posts said, names hidden.

    ../../.venv-league-sim/bin/python units.py 2022 12      # local/2022/d00.md ... and refs.json

A comment belongs to a player when it names him (full name; or surname, where nobody else fits), or
when it names nobody and answers a comment or a title that names only him. The best 40 by role words
are kept, and 8 at random from the rest, so that what the word rules miss can be measured.
"""
import csv
import gzip
import json
import pathlib
import random
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone

import polars as pl

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path[:0] = [str(REPO / "research/reddit-summer"), str(REPO / "engine/reddit-scraper")]
import pairs as P  # noqa: E402
import summer_outcomes as SO  # noqa: E402
from batches import JUNK  # noqa: E402
from gems import ATTRIBUTION, strong_terms  # noqa: E402

LOCAL = HERE / "local"
CORPUS = REPO / "engine/reddit-scraper/corpus/summers.jsonl"
ENGLISH = set(gzip.open(REPO / "engine/reddit-scraper/wordlist/english_words.txt.gz", "rt").read().split())
TOP, RANDOM, LONG = 40, 8, 480
NICK = {"christian mccaffrey": "CMC", "jonathan taylor": "JT", "juju smith schuster": "JuJu", "tua tagovailoa": "Tua", "dak prescott": "Dak",
        "ceedee lamb": "CeeDee|CD", "ja marr chase": "JaMarr|Jamarr", "ezekiel elliott": "Zeke", "amon ra st brown": "ARSB|Amon Ra|Sun God", "marquise brown": "Hollywood",
        "hollywood brown": "Hollywood", "aj brown": "AJB", "clyde edwards helaire": "CEH", "rhamondre stevenson": "Mondre|Rhamondre", "jaxon smith njigba": "JSN",
        "marvin harrison": "MHJ", "brian thomas": "BTJ", "jahmyr gibbs": "Gibbs", "patrick mahomes": "Mahomes", "tj hockenson": "Hock", "george kittle": "Kittle",
        "deandre hopkins": "DHop|Nuk", "deebo samuel": "Deebo", "michael pittman": "MPJ", "travis etienne": "ETN", "breece hall": "Breece", "saquon barkley": "Saquon",
        "brian robinson": "BRob|B Rob", "bijan robinson": "Bijan", "devon achane": "Achane", "jaylen waddle": "Waddle", "dk metcalf": "DK", "dj moore": "DJM"}
HAND = re.compile(r"\bI (?:was|went|got to|just got|attended|sat|saw|watched)\b.{0,60}\b(?:camp|practice|stadium|session)|\b(?:at|from|went to) (?:camp|practice) (?:today|yesterday)|\bwas (?:there|at (?:camp|practice))|\bin person\b", re.I)
COUNT = re.compile(r"\b\d+ (?:of|out of|for|/) ?\d+\b|\b\d+/\d+\b|\b\d+ (?:snaps|reps|carries|targets|touches|routes|catches|plays|drives)\b|\bevery (?:snap|rep|drive|play)\b|\ball (?:the )?(?:first|1st)", re.I)
TASK = re.compile(r"\bwith the (?:ones|1s|1's|starters|twos|2s|first)\b|\b(?:first|1st)[- ]team\b|\bopening drive\b|\bgoal[- ]?line\b|\bthird down|\b3rd down|\b1[12] personnel|\btwo[- ]wr\b|\b2 ?wr\b|\bpass (?:pro|block)|\bcomes? off the field|\bsat (?:out|with)\b", re.I)
WHY = re.compile(r"\bbecause\b|\bscheme\b|\bvacated\b|\boffensive coordinator\b|\bnew oc\b|\bplay ?call", re.I)
DROP = re.compile(r"^\s*(?:\[deleted\]|\[removed\]|!remindme|>)|\bi am a bot\b|\bwho (?:do|should|would) i\b|\bmy team\b|\bgrade my\b|\brate my\b|\btrade (?:me|him|away)\b|\bkeeper\b|\b(?:10|12|14)[- ]?(?:team|man)\b", re.I)


def board(y):
    """{key: (name, pos, draft-day team, price rank)}"""
    return {k: (n, p, P.CODE.get(t, t), r) for k, (n, p, t, r) in SO.board(y).items()}


# Surnames that are everyday words in small letters; any other surname is hidden in any case.
EVERYDAY = set("""hunt cook swift chase fields ford young hill rice white brown green hall moss penny gay judge bell kirk pierce lock means strange still love price
                likely downs fuller charge golden worthy dell burden hurts rush sharp may ward best bush cook dart fair gray king knight lane law long man mason mills miller
                more pace park parker rich rose short small stone strong walker way wood back bond day grant jack major mike mark powers rob west case sutton rush cobb gage
                likely waddle flowers mims pickens""".split()) - {"kirk", "pickens", "waddle", "mims", "sutton", "gage", "mason", "miller", "parker", "mike", "powers"}
SCHOOL = re.compile(r"\b(?:Alabama|Bama|Ohio State|Georgia Tech|Georgia|LSU|Clemson|Oklahoma State|Oklahoma|Texas A&M|Texas Tech|Michigan State|Michigan|Penn State|Notre Dame|USC|UCLA|Oregon State|Oregon|"
                    r"Auburn|Florida State|Florida|Ole Miss|Mississippi State|Mizzou|Missouri|Arkansas|Kentucky|Vanderbilt|South Carolina|North Carolina|NC State|UNC|Wake Forest|Louisville|Virginia Tech|"
                    r"Iowa State|Iowa|Wisconsin|Purdue|Nebraska|Northwestern|Illinois|Maryland|Rutgers|Stanford|Boise State|San Diego State|Fresno State|TCU|Baylor|SMU|Memphis|UCF|Tulane|Colorado State|"
                    r"Kansas State|Utah State|Utah|BYU|Arizona State|Western Michigan|Central Michigan|Boston College|Syracuse|Tulsa|Toledo|Marshall|Liberty|Cal)\b")


class Names:
    def __init__(self, y):
        self.y, self.board = y, board(y)
        wk = pl.read_parquet(LOCAL / "week1.parquet").filter(pl.col("season") == y)
        self.sur, self.first, self.mates, everyone = defaultdict(Counter), Counter(), defaultdict(list), []
        for t, n, pos, k in wk.select("team", "full_name", "position", "k").iter_rows():
            t, full = P.CODE.get(t, t), P.norm(P.SUFFIX.sub("", n))
            f, _, s = full.partition(" ")
            self.sur[t][s.lower()] += 1
            self.first[f.lower()] += 1
            self.mates[(t, pos)].append((k, n))
            everyone.append(n)
        drafted = Counter(P.norm(P.SUFFIX.sub("", v[0])).split(" ", 1)[-1].lower() for v in self.board.values())
        self.rx, self.trigger, self.own = {}, defaultdict(set), {}
        for k, (n, pos, t, r) in self.board.items():
            full = P.norm(P.SUFFIX.sub("", n))
            f, s = full.split(" ", 1)
            sl, plain = s.lower(), s.lower() in P.WORDS or s.lower() in ENGLISH
            any_ = [rf"(?i:\b{re.escape(full)}\b)"]
            if k in NICK:
                any_.append(rf"\b(?:{NICK[k]})\b")
            if len(f) >= 5 and self.first[f.lower()] <= 1 and f.lower() not in ENGLISH:
                any_.append(rf"(?i:\b{re.escape(f)}\b)")
            guard = r"(?<![A-Za-z] )" if plain else ""
            here = rf"(?i:\b{re.escape(s)}\b)" if not plain else rf"\b{re.escape(s)}\b"
            self.rx[k] = dict(any=re.compile("|".join(any_)), teams=P.backfill.teams(y, n, t), sur=re.compile(here), guard=guard,
                              sub_ok=self.sur[t][sl] <= 1, all_ok=drafted[sl] == 1 and not plain and sum(c[sl] for c in self.sur.values()) <= 2)
            for w in {re.findall(r"\w+", s)[-1].lower(), *([f.lower()] if len(any_) > 1 else []), *(q.split()[0].lower() for q in NICK.get(k, "").split("|") if q)}:
                self.trigger[w].add(k)
        self.lead = re.compile(r"([A-Z][a-z]+)\s+$")
        # hiding
        pt = pl.read_parquet(REPO / "engine/weekly/cache/players.parquet")["display_name"].to_list()
        coach = [r[c] for r in csv.DictReader((REPO / "engine/league-sim/data/market/games.csv").open()) if y - 3 <= int(r["season"]) <= y for c in ("home_coach", "away_coach")]
        coach += list(json.loads((REPO / "engine/reddit-scraper/non_players.json").read_text()))
        self.hide_full = {P.norm(P.SUFFIX.sub("", n)).lower() for n in [*everyone, *pt, *coach] if n and " " in n}
        words = lambda ns, i: {P.norm(P.SUFFIX.sub("", n)).split(" ", 1)[i].lower() for n in ns if n and " " in n}  # noqa: E731
        self.hide_word = {w for w in words([*everyone, *coach], -1) | words(everyone, 0) if len(w) > 2 and w not in ENGLISH}
        self.hide_cap = {w for w in words([*everyone, *coach], -1) | words(everyone, 0) if len(w) > 2} - set("""will may young best early long day case means good little sharp rush the and for camp day week back line field round book bench ball game run land major minor north west east south wide street parks page post
             trade news way side power light fast short long ford worthy new old big king just are you all his her its but not now one two three any out off per sun star win won ross pro per hand hands hope
             hill cook green brown white black""".split()) | {"hill", "cook", "brown", "green", "white"}
        nicks = "|".join(NICK.values())
        self.hide_small = {P.norm(P.SUFFIX.sub("", v[0])).split(" ", 1)[-1].lower() for v in self.board.values()} - EVERYDAY - P.WORDS | {"sanders", "jacobs", "allen", "robinson", "jackson", "mccaffrey"}
        self.hide_nick = re.compile(rf"\b(?:{nicks}|BDJ|Kupp|OBJ|AB|DVP|Gronk|TB12|MVS|DJ|AJ|TJ|CJ|JK|KJ|JJ|LT|Shanny|Kyle|McVay|Belichick|BB)\b")

    def who(self, text, sub):
        """Drafted players a text names."""
        t, team, out = P.norm(text), P.SUB_TEAM.get(sub.lower()), set()
        near = {k for w in set(re.findall(r"\w+", t.lower())) & self.trigger.keys() for k in self.trigger[w]}
        for k in near:
            x = self.rx[k]
            if x["any"].search(t):
                out.add(k)
            elif (team in x["teams"] and x["sub_ok"]) or x["all_ok"]:
                m = x["sur"].search(t)
                if m:
                    b = self.lead.search(t[max(0, m.start() - 20):m.start()])
                    if not b or b.group(1).lower() not in self.first or b.group(1).lower() == P.norm(self.board[k][0]).split()[0].lower():
                        out.add(k)
        return out

    def hide(self, text, k):
        t = soft(re.sub(r"https?://\S+", "", text.replace("\\", "")).replace("’", "'"))
        t = re.sub(r"^\s*\[[^\]]{3,45}\]", "[reporter]", t)
        if k not in self.own:
            self.own[k] = self.patterns(k)
        for rx, to in self.own[k]:
            t = rx.sub(to, t)
        return self.others(t)

    def patterns(self, k):
        n, pos, team, _ = self.board[k]
        out = []
        full = P.norm(P.SUFFIX.sub("", n))
        f, s = full.split(" ", 1)
        own = [re.escape(full), re.escape(s)] + ([NICK[k]] if k in NICK else [])
        cap = s.lower() in EVERYDAY
        out.append((re.compile(rf"\b{re.escape(full)}(?:'s|s)?\b", re.I), "[P]"))
        out.append((re.compile(rf"\b(?:{'|'.join(own)})(?:'s|s)?\b", 0 if cap else re.I), "[P]"))
        out.append((re.compile(rf"\b{re.escape(f)}\b", 0 if f.lower() in ENGLISH and f.lower() in EVERYDAY | {"will", "drew", "rob", "mark", "chase", "josh", "trey", "dak", "christian", "miles", "justin", "case", "chance", "chris"} else re.I), "[P]"))
        for i, (_, m) in enumerate([x for x in self.mates[(team, pos)] if x[0] != k], 1):
            m = P.norm(P.SUFFIX.sub("", m))
            a, b = m.split(" ", 1)
            out.append((re.compile(rf"\b(?:{re.escape(m)}|{re.escape(b)})(?:'s|s)?\b", 0 if b.lower() in EVERYDAY else re.I), f"[M{i}]"))
            out.append((re.compile(rf"\b{re.escape(a)} (?=\[M{i}\])"), ""))
        return out

    def others(self, t):
        t = self.hide_nick.sub("[Q]", t)
        t = P_TEAMS.sub("[T]", t)
        t = re.sub(r"\b(?:[A-Z]{2,3})\b", lambda m: "[T]" if m.group(0) in CODES else m.group(0), t)

        def word(m):
            w = m.group(0)
            lo = re.sub(r"(?:'s|s'|s)$", "", w.lower())
            if w.lower() in self.hide_small or lo in self.hide_small and len(lo) > 4:
                return "[Q]"
            if w.lower() in self.hide_word or lo in self.hide_word and w[0].isupper():
                return "[Q]"
            return "[Q]" if w[0].isupper() and len(w) > 2 and (w.lower() in self.hide_cap or w.endswith("'s") and lo in self.hide_cap) else w
        t = re.sub(r"(?<!\[)\b[A-Za-z][A-Za-z']+\b(?!\])", word, t)
        t = re.sub(r"(\[(?:P|Q|T|M\d+)\])(?:\s+\1)+", r"\1", t)
        t = re.sub(r"\[P\]\s+\[Q\]|\[Q\]\s+\[P\]", "[P]", t)
        t = re.sub(r"(?:/?u/|@)\w+", "[Q]", t)
        t = re.sub(r"(\[(?:P|Q|M\d+)\])(?:,? (?:Jr|Sr|II|III|IV)\b\.?)+", r"\1", t)
        t = SCHOOL.sub("[school]", t)
        t = re.sub(r"\b20[12]\d\b", lambda m: {0: "this year", -1: "last year", 1: "next year"}.get(int(m.group(0)) - self.y, f"{self.y - int(m.group(0))} years ago"), t)
        return re.sub(r"\s+", " ", t).strip()


CODES = set("ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX JAC KC LV LAC LAR MIA MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WAS WSH".split())
P_TEAMS = re.compile(r"#?\b(?:" + "|".join(sorted({w for n in P.SRC.TEAM_NAMES.values() for w in (n, n.split()[-1], " ".join(n.split()[:-1]))} - {"New York"} |
                     {"New York", "Niners", "Bucs", "Pats", "Jags", "Phins", "Fins", "Vikes", "Football Team", "Commies", "Cards", "Bolts", "Philly", "Pack(?!age)", "Lambeau", "Foxborough", "Indy", "Cincy", "Vegas", "Pitt", "Jerry", "Dallas"},
                     key=len, reverse=True)) + r")\b(?:'s|s)?", re.I)


def soft(t):
    """Names in one spelling (A.J. = AJ, Ja'Marr = JaMarr, Smith-Schuster), the rest as written."""
    t = re.sub(r"\b([A-Z])\.\s?([A-Z])\.", r"\1\2", t)
    t = re.sub(r"\bSt\.", "St", t)
    t = re.sub(r"(?<=[A-Za-z])'(?=[A-Z])", "", t)
    return re.sub(r"(?<=[A-Za-z]{2})-(?=[A-Z][a-z])", " ", t)


def score(t):
    low = t.lower()
    s = 2 * min(3, len(strong_terms(low))) + 4 * bool(HAND.search(t)) + 2 * bool(COUNT.search(t)) + 2 * bool(TASK.search(t)) + bool(ATTRIBUTION.search(t)) + bool(WHY.search(t))
    s -= 4 * bool(re.search(r"PlayerProfiler|Pro Football Reference|Consistency:|ranked \w+ in|according to \[", t))   # last year's figures
    return s + (100 <= len(t) <= 1200) - 2 * t.rstrip().endswith("?") - 3 * (len(t) < 60)


def threads(y):
    """Posts of the summer with their comments, each unit dated before the draft."""
    end, seen = P.last_day(y), set()
    day = lambda t: datetime.fromtimestamp(t, timezone.utc).date().isoformat()  # noqa: E731
    for path in (LOCAL / f"threads_{y}.jsonl", CORPUS, LOCAL / "discuss.jsonl"):
        for x in path.open(encoding="utf-8") if path.exists() else ():
            try:
                p = json.loads(x)
            except json.JSONDecodeError:
                continue
            d = day(p["created_utc"])
            if d[:4] != str(y) or d > end or p["id"] in seen:
                continue
            seen.add(p["id"])
            p["day"] = d
            p["comments"] = [dict(c, day=day(c["t"])) for c in p.get("comments", ()) if day(c["t"]) <= end]
            yield p


def parts(text):
    for x in re.split(r"\n\s*\n|\n(?=\s*[*-] )", text or ""):
        if len(x.strip()) >= 30:
            yield x.strip()


def collect(y, workers=4):
    """Threads shared out over processes: each gets an equal part."""
    U, n = defaultdict(list), Counter()
    with ProcessPoolExecutor(workers) as ex:
        for u, c in ex.map(_collect, [(y, i, workers) for i in range(workers)]):
            n.update(c)
            for k, v in u.items():
                U[k] += v
    return U, n


def _collect(job):
    y, part, workers = job
    N, U, n = Names(y), defaultdict(list), Counter()
    for i, p in enumerate(threads(y)):
        if i % workers != part:
            continue
        n["threads"] += 1
        named = N.who(p["title"], p["subreddit"])
        for k in named:
            U[k].append(dict(kind="POST", id=p["id"], day=p["day"], sub=p["subreddit"], text=p["title"], title="", score=99, up=None))
        for x in parts(p["selftext"]):
            if x.count("|") > 6:              # a table
                continue
            for k in N.who(x, p["subreddit"]):
                U[k].append(dict(kind="BODY", id=p["id"], day=p["day"], sub=p["subreddit"], text=x, title=p["title"], score=score(x) + 1, up=None))
        who = {}
        for c in sorted(p["comments"], key=lambda c: c["t"]):
            n["comments"] += 1
            b = c["body"] or ""
            if len(b) < 30 or DROP.search(b):
                continue
            mine = N.who(b, p["subreddit"])
            who[c["id"]] = mine
            if not mine:                      # "he" answers a comment or a title about one man
                up = who.get(c["parent"][3:]) if c["parent"].startswith("t1_") else named
                mine = up if up and len(up) == 1 and re.search(r"\b(?:he|him|his)\b", b, re.I) else set()
                who[c["id"]] = mine
            if len(mine) > 6:
                bits = [x for x in parts(b)]
            else:
                bits = [b]
            for bit in bits:
                for k in (mine if len(bits) == 1 else N.who(bit, p["subreddit"])):
                    n["units"] += 1
                    U[k].append(dict(kind="COMMENT", id=c["id"], post=p["id"], day=c["day"], sub=p["subreddit"], text=bit, title=p["title"], score=score(bit), up=c["score"]))
    return dict(U), n


def window(text, rx):
    """A long comment is cut around the place that names him."""
    t = " ".join(text.split())
    if len(t) <= LONG:
        return t
    m = rx.search(P.norm(t))
    a = max(0, (m.start() if m else 0) - LONG // 3)
    return ("... " if a else "") + t[a:a + LONG] + " ..."


def main():
    y, files = int(sys.argv[1]), int(sys.argv[2])
    N = Names(y)
    saved = LOCAL / f"units_{y}.json"
    if not saved.exists() or saved.stat().st_mtime < (LOCAL / f"threads_{y}.jsonl").stat().st_mtime:
        saved.write_text(json.dumps(collect(y), ensure_ascii=False))
    if files == 0:
        return
    U, n = json.loads(saved.read_text())
    out = LOCAL / str(y)
    out.mkdir(exist_ok=True)
    rng, refs, blocks, size = random.Random(y), {}, {}, []
    for k, (name, pos, team, rank) in N.board.items():
        rows, seen = [], []
        for u in sorted(U.get(k, ()), key=lambda u: (-u["score"], u["day"], u["id"])):
            w = set(re.findall(r"[a-z]{4,}", u["text"].lower()))
            if not w or any(len(w & v) >= .7 * min(len(w), len(v)) for v in seen):
                continue
            rows.append(u)
            seen.append(w)
        post, rest = [u for u in rows if u["kind"] == "POST"], [u for u in rows if u["kind"] != "POST"]
        post = [u for u in post if not JUNK.search(u["text"])]
        post = sorted(post, key=lambda u: (-score(u["text"]), u["day"]))[:30]
        per = Counter()
        rest = [u for u in rest if u["kind"] != "BODY" or per.update([u["id"]]) or per[u["id"]] <= 2]
        good, tail = [u for u in rest if u["score"] >= 3], []
        pick = good[:TOP]
        ids = {id(u) for u in pick}
        tail = [u for u in rest if id(u) not in ids]
        pick += [dict(u, drawn=True) for u in rng.sample(tail, min(RANDOM, len(tail)))]
        items = sorted(post + pick, key=lambda u: (u["day"], u["kind"] != "POST"))
        me = N.rx[k]
        mates = [m for q, m in N.mates[(team, pos)] if q != k]
        lines = [f"## {{id}} | {pos} | drafted about {rank:.0f}th overall | {len(mates)} other {pos}s on the team"]
        for j, u in enumerate(items, 1):
            text = N.hide(window(u["text"], re.compile(me["any"].pattern + "|" + me["sur"].pattern)), k)
            place = {"fantasyfootball": "fantasy", "DynastyFF": "fantasy", "nfl": "nfl"}.get(u["sub"], "team")
            about = "" if u["kind"] == "POST" else f" (on: {N.hide(u['title'], k)[:110]})"
            lines.append(f"{j}. {u['day'][5:]} {u['kind']} {place}{about}: {text}")
        blocks[k] = "\n".join(lines)
        refs[k] = dict(name=name, pos=pos, team=team, rank=rank, all=len(U.get(k, ())), good=len(good), items=items)
        size.append(len(blocks[k]))
    ks = sorted(blocks)
    rng.shuffle(ks)
    for i, k in enumerate(ks):
        refs[k]["id"] = f"{y % 100}-{i:03}"
    for f in out.glob("d*.md"):
        f.unlink()
    for b in range(files):
        (out / f"d{b:02}.md").write_text("\n\n".join(blocks[k].replace("{id}", refs[k]["id"], 1) for k in ks[b::files]), encoding="utf-8")
    (out / "refs.json").write_text(json.dumps(refs, ensure_ascii=False))
    c = sorted(len(r["items"]) for r in refs.values())
    print(y, dict(n), "players", len(ks), "items median", c[len(c) // 2], "none", c.count(0), "kinds", Counter(u["kind"] for r in refs.values() for u in r["items"]),
          "chars", sum(size), "per file", sum(size) // files)


if __name__ == "__main__":
    main()
