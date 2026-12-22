"""Load notes and claims, mask names/teams/numbers, write local/ batches. No outcomes."""
import collections, csv, json, random, re, sys
import polars as pl
from common import *
random.seed(20261221)
TEAMS = """Arizona Cardinals Cards Atlanta Falcons Baltimore Ravens Buffalo Bills Carolina Panthers Chicago Bears Cincinnati Cincy Bengals
Cleveland Browns Dallas Cowboys Boys Denver Broncos Detroit Lions Green Bay Packers Pack Houston Texans Indianapolis Indy Colts Jacksonville Jaguars Jags
Kansas City Chiefs Vegas Raiders Angeles Chargers Bolts Rams Miami Dolphins Fins Phins Minnesota Vikings Vikes England Patriots Pats Orleans Saints York Giants
Jets Philadelphia Philly Eagles Pittsburgh Steelers Francisco Niners Seattle Seahawks Hawks Tampa Buccaneers Bucs Tennessee Titans Nashville
Washington Commanders Commies ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB GNB HOU IND JAX JAC KC LAC LAR LV MIA MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WAS WSH
LA NYC NFC AFC Lambeau SoFi Arrowhead""".split()
OK = set("""QB RB WR TE K DST D ST ADP PPR IR PUP NFI OC HC DC GM I TD TDs QBs RBs WRs TEs YPC YPRR YAC PPG EPA FAAB FLEX NFL ESPN Reddit FFC Yahoo Sleeper FantasyPros
Role Injury Market Sentiment Room Draft Week Camp OTA OTAs RBBC HVT Red Zone MRI ACL MCL PCL Achilles Underdog ECR OL OLine DVOA PFF FF Hound N Superflex SF1 A B C AM PM TLDR IMO LOL""".split())
ptab = pl.read_parquet(REPO / "engine/weekly/cache/players.parquet")
FIRST, LAST = set(), set()
for n in ptab["display_name"].to_list():
    w = re.sub(r"\b(Jr|Sr|II|III|IV)\b\.?", "", n or "").split()
    if len(w) >= 2:
        FIRST.add(w[0].lower().strip(".")); LAST.add(w[-1].lower())
nonp = json.load(open(REPO / "engine/reddit-scraper/non_players.json"))
for n in nonp:
    w = n.split(); LAST.add(w[-1].lower()); FIRST.add(w[0].lower())
nick = collections.defaultdict(set)
for r in csv.DictReader(open(REPO / "engine/reddit-scraper/combined_with_depth.csv", encoding="utf-8")):
    for x in re.split(r"[;,|]", r["Nickname"] or ""):
        if x.strip(): nick[key(r["Player"])].add(x.strip().lower())
allnick = {x for s in nick.values() for x in s if " " not in x}
priced = {}
for y in SRC:
    for k, v in board(y).items(): priced[k] = v[0]
PSUR = {k.split()[-1] for k in priced} | {k.split()[0] for k in priced}

def load():
    N = []
    for y in SRC:
        b = board(y)
        for name, t in notes(y).items():
            k = key(name); N.append(dict(year=y, name=name, key=k, text=body(t), priced=k in b,
                                         pos=b[k][1] if k in b else None, rank=b[k][3] if k in b else None))
    return N
N = load(); C = jl(CORPUS / "claims.jsonl")
low = collections.Counter(w for x in N for w in re.findall(r"(?<![\w'’])[a-z][a-z'’]+", x["text"]))
# lowercase words that are both names and ordinary English: ordinary unless used far more as a name
ENGLISH = set("""love hall cook brown white hill moss swift golden likely young price charge may bell chase rice waller cousins fields hurts burden
will mark drake chance justin case cooper cam trey dak rome ray bo green black dart fair ford gay gray judge king knight lane law long man mason miller moore
north pace park parker reed rich rose rush sharp short small smith stone strong walker ward watson way west wood wright back best bond bush carter day
drew grant jack jones lamb lock mac major means mike nick pat powers rob sam skinny ty travis warren wells win wilson worthy tucker tank tee case boston 
allen johnson taylor williams daniels hunter chris kyle ben joe josh james john henry jackson jordan tyler dallas evans adams davis harris robinson
downs pickens pitts gibbs flowers mims nabers""".split())
common_name = {w for w in ENGLISH if low[w] >= 3 and w in set("""love hall cook brown white hill golden likely young price may chase rice fields hurts burden will mark chance case green black fair gay judge king lane law long man north pace park rich rose rush sharp short small stone strong way west wood back best bond bush day grant lock major means powers win worthy ward walker swift moss drew dart flowers downs tank tee boston lamb charge wells bell knight""".split())}

def mask(text, player):
    t = text.replace("’", "'")
    pk = key(player); parts = [p for p in pk.split() if len(p) > 1]
    own = {pk, player.lower().replace("’", "'"), *nick.get(pk, ())}
    for n in sorted(own, key=len, reverse=True):
        t = re.sub(r"(?<!\w)" + re.escape(n) + r"(?!\w)", "PLAYER", t, flags=re.I)
    for p in parts + [player.split()[-1].lower()]:
        if p in common_name: t = re.sub(r"(?<!\w)" + re.escape(p.capitalize()) + r"(?!\w)", "PLAYER", t)
        else: t = re.sub(r"(?<!\w)" + re.escape(p) + r"(?!\w)", "PLAYER", t, flags=re.I)
    tl = {x.lower() for x in TEAMS}
    def sub(m):
        w = m.group(0); base = re.sub(r"'s$|s'$", "", w).strip(".'-"); suf = "'s" if w.endswith("'s") else ""
        if base in ("PLAYER", "OTHER", "TEAM") or base in OK or re.fullmatch(r"(QB|RB|WR|TE|DST|K)\d*", base): return w
        lo = base.lower()
        if base in TEAMS: return "TEAM" + suf
        if w[0].isupper():
            before = t[max(0, m.start() - 3):m.start()]
            start = m.start() == 0 or bool(re.search(r"[.!?:\n\"“*\-•(]\s*\"?$", before))
            isname = lo in LAST or lo in FIRST or lo in allnick or "-" in base and lo.split("-")[0] in LAST | FIRST
            if start: return ("OTHER" + suf) if (isname and low[lo] < 5) or low[lo] == 0 and lo not in low else w
            return ("OTHER" + suf) if isname or low[lo] < 3 else w
        if lo in tl and len(lo) > 4 and lo not in ("green", "giants", "city", "vegas"): return "TEAM" + suf
        if (lo in PSUR or lo in allnick) and lo not in common_name and len(lo) > 2 and lo not in WORDS: return "OTHER" + suf
        return w
    t = re.sub(r"[A-Za-z][A-Za-z.'\-]*[A-Za-z']|[A-Za-z]", sub, t)
    t = re.sub(r"https?://\S+", "LINK", t)
    t = re.sub(r"[$]?\d[\d,.]*", "N", t)
    t = re.sub(r"\b(PLAYER|OTHER|TEAM)(\s+\1\b)+", r"\1", t)
    return t
import gzip
W = set(gzip.open(REPO / "engine/reddit-scraper/wordlist/english_words.txt.gz", "rt").read().split())
# ordinary lowercase words that are also priced names: keep when the text corpus uses them often in lowercase
WORDS = {w for w in PSUR | allnick if w in W and low[w] >= 5}
if __name__ == "__main__":
    LOCAL.mkdir(exist_ok=True)
    json.dump([dict(x) for x in N], open(LOCAL / "notes_raw.json", "w"))
    print("lowercase words kept though also names:", sorted(WORDS)[:200])
    S = [x for x in N if x["text"] and x["priced"]]
    random.shuffle(S)
    for i, x in enumerate(S): x["id"] = f"n{i:04d}"; x["masked"] = mask(x["text"], x["name"])
    json.dump(S, open(LOCAL / "notes_scored.json", "w"))
    print(collections.Counter((x["year"], "empty" if not x["text"] else "priced" if x["priced"] else "unpriced") for x in N))
    b = board(2026)
    Q = [dict(c, key=key(c["player"])) for c in C if key(c["player"]) in b]
    random.shuffle(Q)
    for i, c in enumerate(Q): c["id"] = f"c{i:04d}"; c["masked"] = mask(c["claim"] + (f" (conditional on: {c['conditional_on']})" if c.get("conditional_on") else ""), c["player"])
    json.dump(Q, open(LOCAL / "claims_scored.json", "w"))
    print("claims on priced players", len(Q), "of", len(C), collections.Counter(c["type"] for c in Q))
    print("chars masked notes", sum(len(x["masked"]) for x in S), "claims", sum(len(c["masked"]) for c in Q))
