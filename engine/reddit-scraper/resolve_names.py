#!/usr/bin/env python3
"""Resolve bare-name mentions to players — surnames, first names, initialisms,
nicknames and misspellings — replacing the dictionary guard in match_players.py.

The guard being replaced tested each name token against /usr/share/dict/words
and dropped anything found there. On Fedora that dict is 480k entries and
includes proper nouns, so it blocked 360 of the pool's 525 name tokens:
Burrow, Hurts, Herbert, Stroud, Jackson, Daniels, Maye and Purdy all failed,
leaving 9 of 39 QBs with any single-token alias at all. Measured against one
r/fantasyfootball QB thread, that cost ~85% of the human-visible mentions.

The replacement rests on a different observation: a surname being an English
word says nothing about whether it's ambiguous *in a fantasy football
context*. What matters is how many draftable players own it. 235 of the pool's
271 surnames have exactly one owner, so they need no disambiguation at all.
The remaining ~36 get a scored resolution pass, and only genuinely contested
ones are handed to an LLM.

Resolution tiers:

    unique      alias has exactly one owner in the pool (full names land here)
    context     several owners, but team / position / a teammate / a nearby
                full-name mention picks one out
    default     several owners, only an alias_overrides.json default separates
                them (a prior, reported as uncertain by the MCP tools). The one
                left is a known guess: a bare "Allen" defaults to Josh Allen.
    ambiguous   several owners and nothing in the text separates them; the
                mention carries every candidate and callers report it as
                unresolved. There is no draft-cost tie-break any more: the
                2026 "presumptive" tier handed every bare "Allen" to Josh
                Allen, which is a guess about fame, not evidence.
    review      a single owner but weak evidence (lowercase, no context)
    rejected    score too low (a lowercase common word with no support)

Order of precedence, 2027 rules (docs/SEASON-REVIEW-2026-11-29.md §1.1):

  1. The pool beats the non-player registry. A name the pool owns is never
     blocked by non_players.json, and suffixes compare exactly, so
     "Marvin Harrison Sr." blocks the father and not the son.
  2. Hand-written nicknames (the CSV Nickname column) resolve anywhere in a
     sentence when written as written there; an all-caps one (CMC, JSN, ETN)
     ignores the system word list entirely.
  3. First names resolve only from CURATED_FIRST_NAMES, a hand-checked list.
  4. Title text (a sentence of the thread title, or any Title Case sentence)
     accepts only full names, nicknames, curated first names, and surnames
     that are not common English words, team words, cities or a registered
     non-player's surname.
  5. A surname several players share is ambiguous unless the same text
     settles it.

Case is a signal and is deliberately preserved: "love him this year" is a verb,
"Love looks like a QB1" is a player.

Invariants that must hold for every pool (checked by test_resolve_names.py and
by expand_pool.py / refresh_pool.py before they write): see
pool_invariant_violations().

Self-test:  python resolve_names.py --selftest
"""

import argparse
import difflib
import json
import pathlib
import re
from collections import defaultdict


# ------------------------------------------------------------- normalization

SUFFIXES = ["Jr.", "Sr.", "II", "III", "IV", "V"]
SUFFIX_TOKENS = frozenset({"jr", "sr", "ii", "iii", "iv", "v"})


def normalize_name_for_matching(name: str) -> str:
    """Normalize a name for matching: drop a trailing suffix, lowercase, drop
    periods and hyphens, collapse whitespace.

    "A.J. Brown" becomes "aj brown"; "Ja'Marr Chase" keeps its apostrophe;
    "Amon-Ra St. Brown" becomes "amonra st brown"; "Marvin Harrison Jr."
    becomes "marvin harrison". Apostrophes are kept here;
    _key() folds them. Moved from main_scrape_reddit_api.py unchanged so the
    resolver no longer imports the retired batch pipeline."""
    if not name:
        return ""
    suffix_pattern = r"\s+(?:" + "|".join(map(re.escape, SUFFIXES)) + r")$"
    name = re.sub(suffix_pattern, "", name).strip()
    name = name.lower()
    name = re.sub(r"\.", "", name)
    name = re.sub(r"-", "", name)
    return re.sub(r"\s+", " ", name).strip()


_norm = normalize_name_for_matching

# ---------------------------------------------------------------- team context

# Abbreviation -> the words a redditor would actually type for that team.
# Used only as a disambiguation signal, so partial coverage is harmless.
TEAM_WORDS = {
    "ARI": "arizona cardinals cards", "ATL": "atlanta falcons",
    "BAL": "baltimore ravens", "BUF": "buffalo bills",
    "CAR": "carolina panthers", "CHI": "chicago bears",
    "CIN": "cincinnati bengals cincy", "CLE": "cleveland browns",
    "DAL": "dallas cowboys", "DEN": "denver broncos",
    "DET": "detroit lions", "GB": "green bay packers gb",
    "HOU": "houston texans", "IND": "indianapolis colts",
    "JAC": "jacksonville jaguars jags", "KC": "kansas city chiefs kc",
    "LAC": "chargers lac bolts", "LAR": "rams lar",
    "LV": "las vegas raiders lv", "MIA": "miami dolphins fins",
    "MIN": "minnesota vikings vikes", "NE": "new england patriots pats",
    "NO": "new orleans saints", "NYG": "giants nyg",
    "NYJ": "jets nyj", "PHI": "philadelphia eagles birds philly",
    "PIT": "pittsburgh steelers", "SEA": "seattle seahawks hawks",
    "SF": "san francisco 49ers niners", "TB": "tampa bay buccaneers bucs",
    "TEN": "tennessee titans", "WAS": "washington commanders commies",
}
# Spelled-out names match ordinary lowercase text; bare abbreviations must be
# written as abbreviations. "WAS", "NO", "GB", "SF", "NE" and "TB" are all
# common English words, and a sentence like "I was planning to draft Williams"
# scored a Washington match off the verb "was" and handed the mention to
# Antonio Williams (WAS) instead of Caleb.
TEAM_TOKENS = {abbr: set(words.split()) for abbr, words in TEAM_WORDS.items()}
TEAM_ABBRS = {abbr: abbr.lower() for abbr in TEAM_WORDS}

# The single alias table for team names. Every other spelling the feeds and
# people use maps to the code TEAM_WORDS, the registry and the pool use: ESPN
# and Sleeper write JAX, LA and WSH, nflverse LA and LV, old exports OAK, SD
# and STL. 18 pool rows once carried JAX/LA from the ESPN depth chart, so
# "Jaguars WR Williams" could not find a Jaguar and their byes were blank.
#
# "LA" maps to LAR because in every feed LA is the Rams (the Chargers are
# always LAC). In prose "LA" is either club, so as sentence context it counts
# for both (TEXT_TEAM_CODES) and can never separate a Ram from a Charger.
TEAM_ALIASES = {"JAX": "JAC", "LA": "LAR", "WSH": "WAS", "SFO": "SF", "TAM": "TB",
                "NOR": "NO", "KAN": "KC", "GNB": "GB", "NWE": "NE", "ARZ": "ARI",
                "BLT": "BAL", "CLV": "CLE", "HST": "HOU", "LVR": "LV", "OAK": "LV",
                "SD": "LAC", "SDG": "LAC", "STL": "LAR", "JAG": "JAC", "LAV": "LV"}
TEAM_FULL_NAMES = {
    "ARI": "Arizona Cardinals", "ATL": "Atlanta Falcons", "BAL": "Baltimore Ravens",
    "BUF": "Buffalo Bills", "CAR": "Carolina Panthers", "CHI": "Chicago Bears",
    "CIN": "Cincinnati Bengals", "CLE": "Cleveland Browns", "DAL": "Dallas Cowboys",
    "DEN": "Denver Broncos", "DET": "Detroit Lions", "GB": "Green Bay Packers",
    "HOU": "Houston Texans", "IND": "Indianapolis Colts", "JAC": "Jacksonville Jaguars",
    "KC": "Kansas City Chiefs", "LV": "Las Vegas Raiders", "LAC": "Los Angeles Chargers",
    "LAR": "Los Angeles Rams", "MIA": "Miami Dolphins", "MIN": "Minnesota Vikings",
    "NE": "New England Patriots", "NO": "New Orleans Saints", "NYG": "New York Giants",
    "NYJ": "New York Jets", "PHI": "Philadelphia Eagles", "PIT": "Pittsburgh Steelers",
    "SF": "San Francisco 49ers", "SEA": "Seattle Seahawks", "TB": "Tampa Bay Buccaneers",
    "TEN": "Tennessee Titans", "WAS": "Washington Commanders",
}
assert set(TEAM_FULL_NAMES) == set(TEAM_WORDS)
_TEAM_LOOKUP = {code: code for code in TEAM_WORDS}
_TEAM_LOOKUP.update(TEAM_ALIASES)
for _code, _full in TEAM_FULL_NAMES.items():
    _TEAM_LOOKUP[_full.split()[-1].upper()] = _code               # JAGUARS, 49ERS
    _TEAM_LOOKUP[_full.upper()] = _code                           # JACKSONVILLE JAGUARS
    _TEAM_LOOKUP[_full.replace(" ", "").upper()] = _code          # JACKSONVILLEJAGUARS
_TEAM_LOOKUP.update({"NINERS": "SF", "BUCS": "TB", "PATS": "NE", "FINS": "MIA",
                     "SKINS": "WAS", "COMMIES": "WAS", "JAGS": "JAC", "BOLTS": "LAC",
                     "VIKES": "MIN", "CARDS": "ARI", "HAWKS": "SEA", "BIRDS": "PHI"})


def normalize_team(code):
    """The canonical team code for any spelling of a team, else None.

    Accepts codes and their feed variants (JAX/JAC, LA/LAR, WSH/WAS, LV/LVR,
    OAK, SD, STL...), nicknames (Jaguars, Jags, Niners) and full names, any
    case. Returns one of the 32 TEAM_WORDS codes, or None for a blank, "FA",
    "nan" or anything unrecognised. "LA" is the Rams, as in every feed; see
    TEXT_TEAM_CODES for how prose "LA" is read."""
    c = " ".join(str(code or "").split()).upper()
    return _TEAM_LOOKUP.get(c)


# A team code written in a sentence -> every club it may mean. Built from the
# same table; only "LA" means two.
TEXT_TEAM_CODES = {k.lower(): frozenset({v}) for k, v in _TEAM_LOOKUP.items()
                   if " " not in k and len(k) <= 4}
TEXT_TEAM_CODES["la"] = frozenset({"LAR", "LAC"})

POSITION_WORDS = {
    "QB": {"qb", "qbs", "quarterback", "quarterbacks", "qb1", "qb2", "superflex"},
    "RB": {"rb", "rbs", "runningback", "running", "rb1", "rb2", "rb3", "handcuff"},
    "WR": {"wr", "wrs", "receiver", "receivers", "wr1", "wr2", "wr3"},
    "TE": {"te", "tes", "tightend", "te1", "te2"},
    "K": {"k", "kicker", "kickers"},
    "DST": {"dst", "def", "defense", "dline"},
}

# Words that carry fantasy intent. Their presence near a bare surname is weak
# evidence the token is a player and not the English word it collides with.
FANTASY_WORDS = {
    "adp", "draft", "drafted", "drafting", "pick", "picked", "round", "rounds",
    "start", "sit", "starting", "bench", "flex", "trade", "traded", "roster",
    "rostered", "waiver", "waivers", "stack", "keeper", "target", "targeting",
    "value", "sleeper", "bust", "upside", "floor", "ceiling", "league", "tier",
    "ppr", "reach", "fell", "falls", "grab", "grabbed", "took", "take", "snagged",
    "points", "fantasy", "mock", "mocks", "turn", "punt", "punted", "injury",
}

# Initialisms and short tokens that are football jargon, never a player. The
# thread had "WR" resolving to Wan'Dale Robinson, "TD" to Tank Dell, "OC"
# (offensive coordinator) to Omar Cooper, "RB" to Rashod Bateman.
JARGON = {
    "qb", "rb", "wr", "te", "dst", "def", "st", "ol", "dl", "lb", "cb", "db",
    "td", "tds", "int", "ints", "fg", "yac", "adp", "ppr", "bpa", "fa", "ir",
    "oc", "dc", "hc", "gm", "nfl", "nfc", "afc", "sf", "wk", "gb", "sos", "bye",
    "rz", "ay", "mvp", "roy", "dpoy", "opoy", "pff", "espn", "cbs", "lol", "imo",
    "imho", "fwiw", "idk", "tbh", "ngl", "smh", "afaik", "eta", "ot", "op",
}

# Two different kinds of collision, which need two different rules.
#
# STOPWORDS are ordinary high-frequency English. Lowercase, they are never a
# player — in "i'd love one QB from that Dak group" it is the verb, and no amount of
# candidate ambiguity changes that. These are dropped outright rather than
# queued, because asking a model about them wastes its attention on a question
# with a known answer.
STOPWORDS = set("""
the be to of and in that have it for not on with he as you do at this but his
by from they we say her she or an will my one all would there their what so up
out if about who get which go me when make can like time no just him know take
people into year your good some could them see other than then now look only
come its over think also back after use two how our work first well way even
new want because any these give day most us is was are been has had were said
did may part run play pass catch need hope hate miss hit deep top best
worst big huge great solid fine sure right left high low late early last next
full half free hard easy long short wait watch start end keep lose win drop add
cut hold move feel seem guess mean matter chance shot room board spot line side
front here more much many own same still too very put ask try call leave might
must never off point really show tell thing week month game team season night
down ball green price likely little young pick
am pm im ive ill id dont doesnt didnt cant wont isnt arent wasnt werent hasnt
havent wouldnt couldnt shouldnt thats theres heres whats lets gonna wanna gotta
yeah yep nope ok okay guy guys man dude bro thanks thank please sorry
""".split())

# WEAK_NAMES are dictionary words that are, in a football context, mostly
# surnames. Lowercase they are genuinely ambiguous, so they are gated out of
# auto-acceptance but still queued for adjudication when several players share
# them: "my washington pick" really is Parker Washington.
# Deliberately short. A surname only belongs here if the lowercase word is
# genuinely common English *in a football conversation* — which "burrow",
# "hurts", "chase", "brown", "smith" and "jackson" are not, whatever the
# dictionary says. Listing those would re-create the bug this module exists to
# fix, gating the very surnames the redesign was meant to rescue and losing
# a lowercase "burrow in round 6" all over again.
WEAK_NAMES = set("""
white black blue strange swift hall hunt fields mason cook bell lane rice reed
dell branch marks max noel rome tate tracy warren washington worthy wright jack
james justice lamb lemon london loop love
""".split())

# Both tiers demand a capital before a mention is auto-accepted. Unlike the
# 480k dictionary this replaces, neither blocks anything outright at match
# time — "at a fair price" is dropped while "Price is a sleeper" survives.
# "love" belongs to the stopword tier, not this one, even though two players
# are named Love: as a verb it is far too common for a lowercase occurrence to
# mean the player, so it takes a capital L to count at all.
assert not (STOPWORDS & WEAK_NAMES), sorted(STOPWORDS & WEAK_NAMES)
COMMON_WORDS = STOPWORDS | WEAK_NAMES

SCORE_ACCEPT = 5    # >= this: confident
SCORE_REVIEW = 2    # >= this: reported as review/ambiguous; below: drop

# Two-word place names. Either word alone may be a surname the pool owns
# ("Green Bay" made Taylen Green four times in research titles), so the pair
# is consumed as a place before any single token can match.
CITY_PHRASES = frozenset(p.replace("_", " ") for p in """
green_bay tampa_bay kansas_city new_england new_orleans new_york las_vegas
los_angeles san_francisco san_diego st_louis salt_lake""".split())

# Single-word places a title may name: every NFL city and state word, the
# international-series cities, and big cities that are also pool surnames
# (London, Boston). Used only by the title rule; in a comment "London" is
# Drake London far more often than the city.
CITY_WORDS = frozenset("""
arizona atlanta baltimore buffalo carolina charlotte chicago cincinnati
cleveland dallas denver detroit houston indianapolis jacksonville miami
minnesota minneapolis nashville tennessee philadelphia pittsburgh seattle
washington oakland phoenix glendale foxborough orchard landover arlington
inglewood london munich berlin frankfurt madrid dublin paris mexico toronto
melbourne rio boston austin portland orlando vegas brazil germany spain
ireland england canada australia
""".split())

# Words the title rule treats as everyday English, on top of COMMON_WORDS.
# Deliberately NOT the 480k system dictionary: that lists burrow, herbert,
# scott and gabriel, and would drop most of the pool's surnames from every
# headline. These are pool surnames a headline plausibly uses as the word:
# "Week 4 Fast Facts for All 32 Teams", "Hall of Famers", "Likely to suit up".
TITLE_ENGLISH = frozenset("""
all likely case young will long little new strong golden green price
worthy gray grey page best sharp lock ford
""".split())

# Surnames that are words only when written lowercase ("first downs").
LOWERCASE_ENGLISH = frozenset({"downs"})

# Hand-curated first names: the bare given names redditors actually use for
# one specific player. Replaces the 2026 rule that made EVERY first name in
# the pool an alias (379 of them) and then needed three heuristics and a
# 557-entry registry to stop "Matt Nagy" becoming Matt Gay. Built from the
# corpus: the old resolver's first-name hits ranked by count, each checked by
# hand for collisions with coaches, reporters, other players and English
# words (see testdata/resolver/RESULTS.md). key -> exact pool name.
# "zay" (Zay Flowers, 251 hits) was cut on 2026-11-30: Zay Jones is on the
# Cardinals' depth chart and joins the pool at the next expand_pool run, and
# pool_invariant_violations() refuses a curated name two players share.
CURATED_FIRST_NAMES = {
    "puka": "Puka Nacua", "bijan": "Bijan Robinson",
    "javonte": "Javonte Williams", "nico": "Nico Collins",
    "saquon": "Saquon Barkley", "chuba": "Chuba Hubbard",
    "rome": "Rome Odunze", "tua": "Tua Tagovailoa",
    "ladd": "Ladd McConkey", "baker": "Baker Mayfield",
    "lamar": "Lamar Jackson", "rhamondre": "Rhamondre Stevenson",
    "breece": "Breece Hall", "kaleb": "Kaleb Johnson",
    "ceedee": "CeeDee Lamb",
    "parker": "Parker Washington", "jamarr": "Ja'Marr Chase",
    "dak": "Dak Prescott", "wandale": "Wan'Dale Robinson",
    "juwan": "Juwan Johnson", "geno": "Geno Smith",
    "najee": "Najee Harris", "tee": "Tee Higgins",
    "treveyon": "TreVeyon Henderson", "amonra": "Amon-Ra St. Brown",
    "cyrus": "Cyrus Allen", "davante": "Davante Adams",
    "tyreek": "Tyreek Hill", "rashee": "Rashee Rice",
    "luther": "Luther Burden", "chig": "Chig Okonkwo",
    "jeremiyah": "Jeremiyah Love", "woody": "Woody Marks",
    "kyren": "Kyren Williams", "keon": "Keon Coleman",
}
# Curated first names that are also English words need a capital ("tee
# time", "rome wasn't built", "baker's dozen", "woody" as an adjective).
CURATED_NEEDS_CAP = frozenset({"rome", "baker", "tee", "woody", "parker"})


def _key(s):
    """Lookup key: the pipeline's normalizer plus apostrophe folding.

    normalize_name_for_matching strips periods and hyphens but keeps
    apostrophes, so "Wan'Dale Robinson" and the "Wandale Robinson" people
    actually type never met. Same for De'Von, Ja'Marr, Amon-Ra."""
    return _norm(s).replace("'", "").replace("’", "")


def _key_exact(s):
    """_key() that keeps a trailing suffix: "Marvin Harrison Sr." ->
    "marvin harrison sr". The registry is keyed this way so a father and a son
    stay two people; stripping the suffix is what let the retired Marvin
    Harrison Sr. block 76 mentions of the receiver."""
    s = str(s or "").lower()
    s = re.sub(r"[.\-'’]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _suffix_of(name):
    """'sr' for "Anthony Richardson Sr.", 'jr', 'ii'..., or '' for none."""
    toks = _key_exact(name).split()
    return toks[-1] if len(toks) > 2 and toks[-1] in SUFFIX_TOKENS else ""


def _surname_key(k):
    """Last name token of a key, skipping a suffix token."""
    toks = [t for t in k.split() if t not in SUFFIX_TOKENS] or k.split()
    return toks[-1] if toks else ""


def _tok(s):
    return _key(s).split()


def _strip(word):
    """Normalize one raw word for lookup, keeping the original for case tests."""
    word = word.strip("“”\"'’`.,!?;:()[]{}*_~/\\…")
    word = re.sub(r"[^\w'’.\-]+$", "", word)       # "brown!🚀" -> "brown"
    word = re.sub(r"[’']s$", "", word.strip("“”\"'’`.,!?;:()[]{}*_~/\\…"))
    word = word.strip("“”\"'’`.,!?;:()[]{}*_~/\\…")   # "[Mendoza]'s" -> "Mendoza"
    return _key(word)


def _strip_keep_s(word):
    """Same, but folding the possessive apostrophe instead of dropping the s.

    A surname ending in s, written as a possessive, is ambiguous with a
    different player's first name: "Adam's" strips to "adam" (Adam Randall)
    when every occurrence in the corpus meant Davante Adams, and "Jayden
    Daniel's" strips to "daniel" (Daniel Jones) while also blocking the
    "jayden daniels" full-name match. Callers try this form first and fall
    back to _strip when the pool does not know it — "Cook's" folds to "cooks",
    which owns nothing, so it correctly falls back to James Cook."""
    return _key(word.strip("“”\"'’`.,!?;:()[]{}*_~/\\…").replace("’", "").replace("'", ""))


def tokenize(sentence):
    """Split a sentence into raw tokens, breaking on slashes.

    Redditors list players slash-separated — "Purdy/Nix/TLaw",
    "Baker/Goff", "Maye/Hurts/Allen". Plain whitespace splitting
    made those a single unmatchable token and lost most of the misses in the
    QB-thread benchmark."""
    return [t for t, _ in tokenize_spans(sentence)]


def tokenize_spans(sentence):
    """tokenize(), but each token carries whether a separator preceded it.

    "Puka/Jamaar" and "Puka Jamaar" tokenize identically, yet only the second
    could be one person's name. Adjacency tests need to tell them apart, so the
    flag records that this token began a new list item rather than continuing a
    phrase.

    Also splits where punctuation glues two words with no space: draft
    exports and lineup posts write "Gibbs(Det - RB)", "[Joe Burrow]()CINQB",
    "Hampton+Chase Brown", "JSN,Puka Nacua", "WR:Nico Collins" and
    "Allen…what", and every one of those full names was invisible. Trailing
    punctuation stays on its token ("Odunze," is still a list item)."""
    out = []
    pending = False
    for w in sentence.split():
        if not any(ch.isalnum() for ch in w):
            # "—", ">>", "=", "&": not a word, but a break between words.
            # "Bucky >> Love" is two players, not a first name and surname.
            pending = True
            continue
        for k, t in enumerate(x for x in _GLUE.split(w) if x):
            out.append((t, k > 0 or pending))
            pending = False
    return out


# Inside one whitespace token: / | + < > = always ("CJ Daniels>Makai Lemon");
# a comma, colon, semicolon or ellipsis only when a word follows it
# ("Taylor….so"); an opening bracket after a word ("Gibbs(Det"); a closing
# one before a word ("Coker).There"); markdown links "](", "]()", "]()[]()".
_GLUE = re.compile(r"[/|+<>=]|[,;:]+(?=\w)|(?:…|\.{2,})[.…]*(?=\w)|(?<=\w)[(\[]"
                   r"|[)\]][.,;:!?]*(?=\w)|\]\(\)(?:\[\]\(\))?|\]\(")


# ------------------------------------------------------------- alias building

_SURNAME_PARTICLES = frozenset("st van von de del della la le da di du dos mac ter".split())


def build_aliases(players):
    """Returns (aliases, cap_required, first_names).

    aliases maps an alias string to every player owning it — multi-owner keys
    are kept because disambiguation happens at resolve time with context.

    cap_required maps a key to how much capitalization it demands:

        "cap"     a capital anywhere, sentence-initial included. For surnames
                  that happen to be dictionary words — Love, Price, Washington
                  — and for hand-written nicknames that are English words
                  (Hock, Tet, Zeus). "Love in the 9th" is the player; "i love
                  him" is not.
        "strict"  a capital that is NOT sentence-initial, since at the start of
                  a sentence every word is capitalized and the capital proves
                  nothing. For ordinary English (Will, Just, Take).

    first_names is the set of CURATED_FIRST_NAMES keys that reach a pool
    player. No other first name is an alias: "Matt", "Adam", "Mike" and "Andy"
    are coaches and reporters at least as often as they are players."""
    aliases = defaultdict(list)
    cap_required = {}
    first_names = set()

    def add(key, p):
        if not key or len(key) < 2 or key in JARGON:
            return
        if p not in aliases[key]:
            aliases[key].append(p)
        if key in STOPWORDS:
            cap_required[key] = "strict"
        elif key in WEAK_NAMES:
            cap_required.setdefault(key, "cap")

    concat = set()
    givens = set()
    for p in players:
        p._nick_keys = frozenset()
        if str(p.player_depth or "").startswith("DST"):
            # A pool name looks like "<City> <Club> DST   (<bye>)". Registering only
            # that full string meant NO comment could ever match one: nobody
            # types it. The city alone stays banned — it matches every mention
            # of the city. What makes a defense unambiguous is the defense
            # token beside it: "Packers" is the team, "Packers D" is the unit.
            # So pair each way of naming the team with each way of saying
            # defense, and register nothing bare.
            full = _key(re.sub(r"\s*\(\d+\)\s*$", "", p.player_name))
            add(full, p)
            words = full.split()
            if words and words[-1] == "dst":
                words = words[:-1]
            if words:
                team_forms = {" ".join(words), words[-1]}
                if len(words) > 1:
                    team_forms.add(" ".join(words[:-1]))
                for form in team_forms:
                    if not form:
                        continue
                    for tag in ("d", "dst", "d st", "def", "defense", "dline"):
                        add(f"{form} {tag}", p)
            continue
        toks = _tok(p.player_name)
        if len(toks) < 2:
            add(" ".join(toks), p)
            continue
        first, last = toks[0], toks[-1]
        add(" ".join(toks), p)                       # "marvin harrison"
        exact = _key_exact(p.player_name)
        if exact != " ".join(toks):
            add(exact, p)                            # "erick all jr"
        add(f"{first[0]} {last}", p)                 # "j allen"
        add(f"{first[0]}{last}", p)                  # "jallen"
        concat.add(f"{first[0]}{last}")
        givens.add(first)
        add(last, p)                                 # "allen"
        spaced = _key(p.player_name.replace("-", " ")).split()
        if spaced != toks:
            add(" ".join(spaced), p)                 # "jaxon smith njigba"
            last_raw = _key(re.sub(r"\s+(?:Jr\.?|Sr\.?|II|III|IV|V)$", "",
                                   p.player_name).split()[-1].replace("-", " "))
            if " " in last_raw:
                add(last_raw, p)                     # "smith njigba"
        if len(toks) > 2 and toks[-2] in _SURNAME_PARTICLES:
            add(" ".join(toks[-2:]), p)              # "st brown"
        if CURATED_FIRST_NAMES.get(first) == p.player_name:
            add(first, p)                            # "bijan"
            first_names.add(first)
            if first in CURATED_NEEDS_CAP:
                cap_required.setdefault(first, "cap")

        # Abbreviations are deliberately NOT generated. Initialisms (CMC, JSN),
        # initial+surname-prefix forms (TLaw, CRod) and truncations (Skat,
        # Monty) are all real, but deriving them mechanically costs far more
        # than it earns: measured over 2,960 comments the generators made 79
        # good mentions against 2,451 junk ("it" for Isaac TeSlaa, "me" for
        # Mike Evans). The hand-written Nickname column scored 147 good to 2
        # junk. So abbreviations come from the CSV, not from a rule.
        # Pipe-separate to give one player several: "Sun God|ARSB".
        nicks = set()
        for nick in str(p.player_nickname or "").split("|"):
            k = _key(nick)
            if not k:
                continue
            add(k, p)
            nicks.add(k)
            if nick.strip().isupper():
                # CMC, JSN, JT, ETN: an initialism is never the English word
                # the system dictionary happens to list, wherever it sits in
                # the sentence. 2026 gated these at sentence start and lost
                # ~854 openings. (Two-letter ones still need caps in the text;
                # scan() handles that.)
                cap_required.pop(k, None)
            elif k in _DICT_WORDS or k in STOPWORDS or k in WEAK_NAMES:
                # "Hock", "Tet", "Zeus" are English words. A capital is enough,
                # sentence start included: the column is hand-written, so the
                # nickname is how people write the player.
                cap_required[k] = "cap"
        p._nick_keys = frozenset(nicks)

    # Each player carries the alias keys that reach him, so a fuzzy hit can ask
    # whether he is also named here by a key that did not need fuzzing.
    owned = defaultdict(set)
    for k, ps in aliases.items():
        for p in ps:
            owned[id(p)].add(k)
    for p in players:
        p._alias_keys = owned[id(p)]
    # Read by fuzzy matching: a given name that is not an alias must not be
    # edit-distanced onto one ("Jalen" -> "jallen", Josh Allen), and the
    # generated "jallen" forms are not a fuzzy target at all.
    global POOL_GIVEN_NAMES, CONCAT_KEYS
    POOL_GIVEN_NAMES = frozenset(givens)
    CONCAT_KEYS = frozenset(concat - {k for k in aliases if k in givens})
    return dict(aliases), cap_required, first_names


POOL_GIVEN_NAMES = frozenset()
CONCAT_KEYS = frozenset()


# Words a fuzzy match must never start from: the vendored word list (see
# load_dict_words) plus this floor list of words the fuzzy rule must always
# know.
#
# This inverts the call made for *exact* surname matching, where the
# dictionary was thrown out because it blocked Burrow, Hurts and Herbert. The
# calculus inverts for fuzzy: an exact hit on "Burrow" is evidence, while an
# edit-distance hop from "Maybe" to "Maye" is not. A misspelling is not a word.
# That single rule is worth ~1,050 false positives per 47k comments.
_FUZZY_STOP_FLOOR = frozenset("""
maybe thank bench though christ browns cleveland randy shough tank brown daniels
thanks thought through their there these those where when what which while
should would could about above after again against because before being below
between both during each further having into itself more most other over same
some such than that then they this under until very were will with your
""".split())


WORDLIST = pathlib.Path(__file__).resolve().parent / "wordlist" / "english_words.txt.gz"


def load_dict_words(path=None):
    """The English word list, from the copy vendored in this repo
    (wordlist/english_words.txt.gz; source and licence in wordlist/SOURCE.txt),
    plus the floor list above. Returns a frozenset of lowercase words.

    The system dictionary is never read. Once it was, and a host without
    /usr/share/dict/words silently resolved differently: fuzzy matching, the
    "Got Herbert" sentence-start rule and the title rule all lean on it. One
    file in the repo makes every machine behave the same; gems.py uses this
    loader too. Raises if the vendored file is missing, because an empty word
    list is exactly the silent failure this replaces."""
    import gzip
    p = pathlib.Path(path or WORDLIST)
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        words = {w.strip() for w in fh if w.strip()}
    if len(words) < 100_000:
        raise RuntimeError(f"{p} holds only {len(words)} words; the vendored list is damaged")
    return frozenset(words) | _FUZZY_STOP_FLOOR


_load_dict_words = load_dict_words      # old private name
DICT_WORDS = load_dict_words()
_DICT_WORDS = DICT_WORDS


NFL_NAMES_FILE = pathlib.Path(__file__).resolve().parent / "wordlist" / "nfl_names.txt.gz"
NFL_NAMES_META = NFL_NAMES_FILE.with_name("nfl_names.meta.json")      # season it was built for


def load_nfl_names(path=NFL_NAMES_FILE):
    """Full names of NFL players past and present who are not in the pool
    (make_nfl_names.py; gzip, one "first last" per line): "Jake Andrews
    makes the roster" is not Mark Andrews. The pool always wins. A missing
    file is an error: names would resolve differently without it."""
    import gzip
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return frozenset(w.strip() for w in fh if w.strip())


NFL_NAMES = load_nfl_names()


def _one_edit(a, b):
    """True when a and b differ by one letter added, dropped, changed or by
    two neighbours swapped."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return (a[i + 1:] == b[i + 1:] or a[i:] == b[i + 1:] or a[i + 1:] == b[i:]
            or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:]))


def misspelled_first_name(first, last, aliases):
    """[player] when `first last` is one pool player's full name with one
    letter wrong in the first name ("Emmanuel Wilson", "Devante Adams"), else
    []. The surname must be exact, the first letter right, the name five
    letters or more and nobody else's."""
    if len(first) < 5 or f"{first} {last}" in NFL_NAMES:
        return []
    hits = [p for p in aliases.get(last) or () if len(_tok(p.player_name)) == 2 and _tok(p.player_name)[-1] == last
            and len(_tok(p.player_name)[0]) >= 5 and _tok(p.player_name)[0][0] == first[0]
            and _one_edit(first, _tok(p.player_name)[0])]
    return hits if len(hits) == 1 else []


NON_PLAYERS_FILE = "non_players.json"


def load_non_players(path=NON_PLAYERS_FILE):
    """People who turn up constantly and are not in the pool: coaches, beat
    writers, analysts, retired players.

    Returns (full-name keys, first-name keys). Full names are blocked as spans
    in scan(), but only when the pool does not own the same n-gram: the pool
    always wins. Keys keep their suffix (_key_exact), so "Marvin Harrison Sr."
    is "marvin harrison sr" and never collides with the receiver.

    The first-name set is kept for callers that read it; scan() no longer uses
    it, because bare first names now come only from CURATED_FIRST_NAMES.

    Active players who are merely outside the pool do NOT belong here. 2026
    registered 268 of them as "not in pool"; when the pool grew from 337 to
    649 on Oct 28, 86 of those were real pool players and the resolver dropped
    1,510 full-name mentions (Mac Jones, Malik Davis...)."""
    try:
        with open(pathlib.Path(__file__).resolve().parent / path, encoding="utf-8") as fh:
            reg = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return frozenset(), frozenset()
    full, firsts = set(), set()
    for name in reg:
        k = _key_exact(name)
        if " " in k:
            full.add(k)
            firsts.add(k.split()[0])
    return frozenset(full), frozenset(firsts)


NON_PLAYER_NAMES, NON_PLAYER_FIRSTS = load_non_players()


def load_people_context(path=NON_PLAYERS_FILE):
    """Surnames of coaches and coordinators that place a sentence on a team.

    "Pitcher said the touch share between Perine and Brown will be assessed"
    names no team, but Dan Pitcher is Cincinnati's coordinator, which is the
    evidence that separates Chase Brown from A.J. Brown. Read from the same
    registry as the non-player names: an entry with a "team" code
    contributes its surname. Returns {team: {surname, ...}}."""
    try:
        with open(pathlib.Path(__file__).resolve().parent / path, encoding="utf-8") as fh:
            reg = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}
    out = defaultdict(set)
    for name, info in reg.items():
        team = (info or {}).get("team") if isinstance(info, dict) else None
        k = _key(name)
        if team and " " in k:
            out[team.upper()].add(k.split()[-1])
    return dict(out)


PEOPLE_CONTEXT = load_people_context()

# Every word that names a team. "Dallas cut him" resolved to Dallas Goedert
# and "KC games" to KC Concepcion while every first name was an alias; with a
# curated first-name list those tokens are simply not aliases (and the
# invariants forbid curating one). Still used by the title rule, by
# nickname_collisions, and by mcp_server's search-term and candidate filters.
TEAM_SENSE_TOKENS = frozenset(
    [w for words in TEAM_WORDS.values() for w in words.split()]
    + [a.lower() for a in TEAM_WORDS] + [a.lower() for a in TEAM_ALIASES])

# The team words that name a club on their own. Half of a two-word city does
# not ("Green" is nobody's team), so those stay ordinary surnames. A bare
# "Dallas" is the Cowboys first: the weekly pool refresh added a depth-chart
# running back with that surname, he was its only owner, and every "Dallas cut
# him" in the corpus became him. For these words, being the only owner in the
# pool is not evidence, and neither is a position word or a team word nearby
# ("Minnesota at Dallas, start your RBs"). Only the player's full name in the
# same comment is.
CLUB_NAME_WORDS = TEAM_SENSE_TOKENS - frozenset("green bay city las new san england".split())


def fuzzy_alias(token, raw_token, alias_keys, cutoff=0.86,
                corroborated=lambda alias: False):
    """Catch the misspellings the threads are full of: Mahommes, Kiddle, Charbs.

    Gated on capitalization, and on the token not being an English word.
    Capitalization alone does not work, because a sentence opens with a
    capital whatever the word: "Maybe I'm biased" resolved to Drake Maye 336
    times, "Thank you" to Tank Bigsby 186, "Bench:" in a rate-my-team post to
    Jack Bech 146, and "to Cleveland lol" to Colston Loveland 51.

    A dictionary word can still match if `corroborated` says the same player is
    named elsewhere in the comment by an alias that did not need fuzzing. That
    is what keeps "Kyler Murry" — "Kyler" sits beside it — while
    dropping "Maybe I'm just biased", where no Drake Maye appears anywhere in
    the comment. Misspellings travel with the name they misspell; ordinary
    words do not."""
    if len(token) < 5 or not raw_token[:1].isupper():
        return None
    hit = difflib.get_close_matches(token, alias_keys, n=1, cutoff=cutoff)
    if not hit:
        return None
    if token.lower() in _DICT_WORDS and not corroborated(hit[0]):
        return None
    return hit[0]


# ------------------------------------------------------------------ resolution

class Mention:
    __slots__ = ("player", "alias", "raw", "tier", "score", "why", "sentence",
                 "candidates", "sent_idx", "word_idx", "default")

    def __init__(self, player, alias, raw, tier, score, why, sentence, candidates,
                 sent_idx=0, word_idx=0, default=None):
        self.player, self.alias, self.raw = player, alias, raw
        self.tier, self.score, self.why = tier, score, why
        self.sentence, self.candidates = sentence, candidates
        # (sent_idx, word_idx) locate the mention inside its comment, so an
        # adjudication can be pinned to this occurrence rather than to the
        # token globally.
        self.sent_idx, self.word_idx = sent_idx, word_idx
        self.default = default

    def __repr__(self):
        name = self.player.player_name if self.player else "?"
        return f"<{self.raw!r} -> {name} [{self.tier}/{self.score}] {self.why}>"


DEFAULT_BONUS = 3


def _score_candidate(p, ctx):
    """Evidence that this specific candidate is the one meant.

    The adjudicated default is deliberately NOT counted here — see
    _apply_default, which folds it in only where it cannot outrank evidence."""
    s, why = 0, []
    if _full_name_in(p, ctx.get("comment_toks", " ")):
        s += 3; why.append("full name in comment")
    elif _full_name_in(p, ctx.get("thread_toks", " ")):
        s += 1; why.append("full name in thread")
    team = normalize_team(p.team_name)
    if (TEAM_TOKENS.get(team, set()) & ctx["sent_words"]
            or team in ctx.get("team_codes", ())):
        s += 2; why.append(f"team {team}")
    else:
        # Staff surnames are often plain words (Pitcher, Quinn), so only a
        # capitalized one counts — a baseball aside must not place a sentence
        # in Cincinnati.
        staff = PEOPLE_CONTEXT.get(p.team_name, set())
        named = staff & (ctx.get("cap_words", set()) | ctx.get("title_cap_words", set()))
        if named:
            s += 2; why.append(f"{p.team_name} staff {sorted(named)[0]}")
        else:
            # A teammate named in the same text: "touch share between Perine
            # and Brown" is Chase Brown, because Perine is a Bengal.
            mates = [k for k, team in ctx.get("teammates", ())
                     if team == p.team_name and k not in getattr(p, "_alias_keys", ())]
            if mates:
                s += 2; why.append(f"teammate {mates[0]}")
    pos = re.sub(r"\d+", "", str(p.player_depth or ""))
    if POSITION_WORDS.get(pos, set()) & ctx["sent_words"]:
        s += 2; why.append(f"pos {pos}")
    elif ctx["capitalized"] and POSITION_WORDS.get(pos, set()) & ctx["title_words"]:
        # Title hints are ambient — every comment in a QB thread gets them — so
        # they may sharpen a mention that already looks like a name, but must
        # not by themselves promote a lowercase common word ("i love him").
        s += 1; why.append(f"pos {pos} in title")
    return s, why


def _apply_default(scored, default):
    """Fold in an adjudicated default without letting it overrule evidence.

    A token answered the same way three times becomes a default, and the README
    calls that "a prior, not a collapse" — the other candidates stay reachable
    and context can still overturn it. Added as a flat bonus it could not: at +3
    against team evidence worth +2, `allen -> Josh Allen` beat LeQuint Allen
    four times in one discussion of the Jacksonville backfield, at `context` tier,
    with the JAX running back sitting right there in the pool.

    So the bonus applies only where the default is already tied for best on
    evidence — deciding between candidates the context does not separate, which
    is the job it was promoted to do. Where another candidate has strictly
    better evidence, the prior yields."""
    if not default:
        return scored
    best = max((s for s, _, _ in scored), default=0)
    return [(s + DEFAULT_BONUS, p, w + ["adjudicated default"])
            if p.player_name == default and s >= best else (s, p, w)
            for s, p, w in scored]


def resolve(alias, raw_token, candidates, ctx, sentence, sent_idx=0, word_idx=0):
    """Pick a player for one alias occurrence, or mark it for the LLM."""
    multiword = " " in alias
    score, why = 0, []

    # --- shape of the alias itself
    if multiword:
        score += 4; why.append("multi-word")
    elif len(alias) <= 2:
        score += 1; why.append("2-letter initialism")
    else:
        score += 2

    # --- capitalization, the signal the old pipeline discarded
    raw_token_cap = raw_token.lstrip("“\"'(‘[*_")[:1].isupper()
    if raw_token_cap:
        if ctx["sentence_initial"]:
            score += 1; why.append("capitalized (sentence-initial)")
        else:
            score += 2; why.append("capitalized")
    elif multiword and len(alias.split()[0]) > 1:
        why.append("lowercase full name")   # "josh allen" is still Josh Allen
    else:
        score -= 2; why.append("lowercase")

    if FANTASY_WORDS & ctx["sent_words"]:
        score += 1; why.append("fantasy context")

    # A hand-written nickname written with its capital is as deliberate as a
    # full name: "JT" and "CMC" are nobody's English.
    if (not multiword and raw_token_cap
            and any(alias in getattr(c, "_nick_keys", ()) for c in candidates)):
        score += 2; why.append("hand-written nickname")

    # --- which candidate
    ctx = dict(ctx, capitalized=raw_token_cap)
    scored = []
    for p in candidates:
        cs, cwhy = _score_candidate(p, ctx)
        scored.append((cs, p, cwhy))
    scored = _apply_default(scored, ctx.get("default"))
    scored.sort(key=lambda t: (-t[0], t[1].player_adp))

    club_word = (not multiword and alias in CLUB_NAME_WORDS
                 and not any(alias in getattr(c, "_nick_keys", ()) for c in candidates))
    if club_word and not any(_full_name_in(c, ctx.get("comment_toks", " "))
                             for c in candidates):
        # See CLUB_NAME_WORDS: with no full name beside it the word is the
        # club, however many players share it. A position or team word nearby
        # must not pick one of several owners ("Washington RB room").
        score = min(score, SCORE_REVIEW - 1)
        why.append("names a club, player not named in full")
        tier = "rejected"
    elif len(candidates) == 1:
        best = scored[0]
        score += 2 + best[0]; why.append("unique in pool"); why += best[2]
        tier = "unique"
    else:
        top, second = scored[0], scored[1]
        if top[0] > second[0]:
            score += 2 + top[0]; why += top[2]
            if ("adjudicated default" in top[2]
                    and top[0] - DEFAULT_BONUS <= second[0]):
                # Only the prior separated them. That is a reasonable guess
                # for a dossier and not evidence for a lineup decision, so
                # it carries its own label rather than borrowing "context".
                why.append("default picks one")
                tier = "default"
            else:
                why.append("context picks one")
                tier = "context"
        else:
            # Nothing in the text separates them. 2026 broke this tie on draft
            # cost ("presumptive": every bare Allen was Josh Allen); that is a
            # guess about fame, not evidence, so the mention is reported as
            # ambiguous with every candidate attached.
            score -= 1; why.append(f"{len(candidates)} plausible owners")
            tier = "ambiguous"

    player = scored[0][1]
    # The score floor applies to ambiguous mentions too: a contested surname
    # with no supporting evidence is noise, not work for the LLM.
    if score < SCORE_REVIEW:
        tier = "rejected"
    elif tier != "ambiguous" and score < SCORE_ACCEPT:
        tier = "review"
    return Mention(player, alias, raw_token, tier, score, ", ".join(why),
                   sentence, [p for _, p, _ in scored], sent_idx, word_idx,
                   ctx.get("default"))


# -------------------------------------------------------------------- scanning

SENT_SPLIT = re.compile(
    r"(?<!\b[A-Z]\.)(?<!\b(?:St|Jr|Sr|Mr|Dr|vs|No)\.)(?<=[.!?])\s+|\n+")


# Tokens that legitimately sit in front of a surname without being a first
# name. Beat reports are written this way constantly: "Bengals WR Chase",
# "RB Hubbard (hamstring)", "Coach Campbell".
_NAME_PREFIX = frozenset("""
qb rb wr te k dst def ol ot og c dl de dt lb cb s fs ss ils olb edge
coach hc oc dc gm rookie veteran star former ex sr jr saint
""".split()) | {t.lower() for words_ in TEAM_WORDS.values() for t in words_.split()} \
  | {a.lower() for a in TEAM_WORDS} | {a.lower() for a in TEAM_ALIASES}


# Initials written as a given name: "C.J. Henderson", "T.J. Watt", "TJ Watt".
# All-caps like a team or position code, but those are in _NAME_PREFIX/JARGON.
_ONE_INITIAL = re.compile(r"^[A-Z]\.?$")
_BYLINE = re.compile(r"^\[[^\]\s]+\]:?$")
_INITIALS = re.compile(r"^(?:[A-Z]\.){1,3}$|^[A-Z]{2}$")


def _preceded_by_other_first_name(words, normed, after_sep, i, aliases):
    """True if a bare surname at i is preceded by somebody else's first name.

    Longer n-grams match first, so reaching a bare surname at all means the
    pair in front of it is not a name the pool owns. If that preceding token is
    a capitalized word that is not a position, a team, or an honorific, the two
    together are a different person's full name: "Jimmy Smith" is not DeVonta,
    "Landon Robinson" is not Bijan, "C.J. Henderson" is not TreVeyon.

    Sentence-initial position is excluded for ordinary English words, because
    there the capital proves nothing ("Got Herbert late")."""
    if i == 0 or after_sep[i]:
        return False
    prev_raw, prev = words[i - 1], normed[i - 1]
    # Strip opening punctuation before testing the capital: "[Jordan Schultz]
    # BREAKING: ..." must still read Jordan as a given name.
    lead = prev_raw.lstrip("([{\"'“‘*_")
    if not lead[:1].isupper() or not prev:
        return False
    if prev in _NAME_PREFIX or prev in JARGON:
        return False              # "WR Chase", "Coach Campbell", "JAX Allen"
    if prev in STOPWORDS and prev != "will":
        return False              # Title Case: "The Gibbs Index", "Say a Prayer for Shipley"
    if aliases.get(f"{prev} {normed[i]}"):
        return False              # the pair itself is a pool name
    if _INITIALS.match(lead):
        return True               # "C.J. Henderson", "TJ Watt"
    owners = aliases.get(prev)
    if owners and any(prev == _tok(c.player_name)[-1] or prev in getattr(c, "_nick_keys", ())
                      for c in owners):
        return False              # two pool surnames side by side: "Burrow Chase"
    if i - 1 == 0 and prev_raw == lead and prev in _DICT_WORDS:
        # The preceding word opens the sentence and is an ordinary English
        # word: "Got Herbert", "Assuming Bijan". A token that arrived wrapped
        # in punctuation is a byline, not a sentence opening.
        return False
    if lead.isupper():
        return False              # "JAX Allen", "BREAKING Allen"
    if lead != lead.rstrip(".,;:!?)]}-–—/\\\"'’"):
        return False              # punctuation between them: a list, not a name
    # Deliberately not exempting a first name the pool owns: owning the first
    # name of somebody else is not evidence that this surname is yours; only
    # owning the pair is ("Zay Jones" is not Zay Flowers plus a Jones).
    return True


def _first_name_of_someone_else(words, normed, after_sep, i, aliases, cands,
                                title_mode=False):
    """True if a curated first name runs straight into another surname.

    "Zay Jones" is not Zay Flowers and "Puka Jamaar" is not one person, but
    "Puka/Jamaar", "Puka, Jamaar" and "Bijan and Gibbs" are lists or prose.
    Only the next token counts, only across plain whitespace, and only if it
    is capitalized, not ordinary English, not a team or position word, and
    not a name of the same player."""
    if i + 1 >= len(words) or after_sep[i + 1]:
        return False
    sep = ".,;:!?)]}-–—/\\\"'’"
    if words[i].rstrip("’'s") != words[i].rstrip("’'s" + sep):
        return False
    nxt, k = words[i + 1], normed[i + 1]
    if not nxt[:1].isupper() or not k or not k.isalpha():
        return False
    if k in COMMON_WORDS or k in JARGON or k in _NAME_PREFIX or k in SUFFIX_TOKENS:
        return False
    owners = aliases.get(k)
    if owners is not None:
        return not any(c in owners for c in cands)
    if k in FANTASY_WORDS or k in _CALENDAR or k in TEAM_SENSE_TOKENS:
        return False
    # An unknown capitalized word is a surname ("Kyren Lacey"), unless the
    # sentence is Title Case, where every word is capitalized.
    return not (title_mode and k in _DICT_WORDS)


_CALENDAR = frozenset("""
monday tuesday wednesday thursday friday saturday sunday january february march
april may june july august september october november december week weeks
""".split())


def _surname_used_as_first_name(words, normed, after_sep, i, aliases, title_mode=False):
    """True if a bare surname runs straight into a capitalized word nobody in
    the pool owns: "Dalton Shultz" is not Andy Dalton, "Gabriel Rubio" is not
    Dillon Gabriel. Two pool names side by side ("Burrow Chase connection")
    are left alone. In ordinary prose a capital mid-sentence is a name; in
    Title Case it proves nothing, so there the next word must also be absent
    from the system dictionary ("Pickens Gets Paid" is not a person)."""
    if i + 1 >= len(words) or after_sep[i + 1]:
        return False
    sep = ".,;:!?)]}-–—/\\\"'’"
    if words[i].rstrip("’'s") != words[i].rstrip("’'s" + sep):
        return False
    nxt, k = words[i + 1], normed[i + 1]
    if not nxt[:1].isupper() or nxt.isupper() or not k or not k.isalpha() or len(k) < 3:
        return False
    if (k in aliases or k in COMMON_WORDS or k in FANTASY_WORDS or k in JARGON
            or k in _NAME_PREFIX or k in _CALENDAR or k in TEAM_SENSE_TOKENS
            or k in SUFFIX_TOKENS):                         # "Walker III's"
        return False
    return not (title_mode and k in _DICT_WORDS)


def _is_surname(key, cands):
    return any(key == _tok(c.player_name)[-1] for c in cands)


_TITLE_CASE_MIN_WORDS = 4
_TITLE_CASE_SHARE = 0.6


def _title_case(words, normed, aliases):
    """True for a Title Case sentence ("Week 2 Fast Facts for All 32 Teams").

    Counted over the words of four or more letters that are not names the
    pool knows and not acronyms: a list of players ("Dak, Tlaw, Purdy, Nix")
    is capitalized because it is names, not because it is a headline."""
    sig = [w for w, n in zip(words, normed)
           if n and len(n) >= 4 and n.isalpha() and n not in aliases
           and not w.strip("“”\"'’`.,!?;:()[]{}*_~").isupper()]
    if len(sig) < _TITLE_CASE_MIN_WORDS:
        return False
    capped = sum(1 for w in sig if w.lstrip("“”\"'’`([{*_")[:1].isupper())
    return capped / len(sig) >= _TITLE_CASE_SHARE


def _title_reject(key, cands, first_names, registry_surnames):
    """Why a single-token alias may not count in title text, or "".

    Titles are Title Case often enough that a capital proves nothing there:
    "All" became Erick All, "Green Bay" Taylen Green, "London" Drake London,
    "Hall of Famers" Breece Hall. In titles a bare token counts only if it is
    a hand-written nickname, a curated first name, or a surname that is not
    common English, a team word, a city, or a registered coach's surname
    ("McCarthy: Skowronek ruled out" is Mike McCarthy, the coach) unless the
    same title places him on the player's team."""
    if any(key in getattr(c, "_nick_keys", ()) for c in cands):
        return ""
    if key in first_names:
        return ""
    if key in COMMON_WORDS or key in TITLE_ENGLISH:
        return "title: common English word"
    if key in TEAM_SENSE_TOKENS or key in CITY_WORDS:
        return "title: team or city word"
    if len(cands) == 1 and key in registry_surnames:
        return _TITLE_REGISTRY
    return ""


# The one title rejection that evidence can lift: "Minter: Jackson (ankle)"
# is Lamar, because Jesse Minter coaches Baltimore, whatever retired Jacksons
# the registry holds.
_TITLE_REGISTRY = "title: surname of a registered coach"
_EVIDENCE = ("team ", " staff ", "teammate ", "full name in comment")


_REG_CACHE = [None, frozenset()]


def _registry_surnames():
    """Surnames of registered coaches and front-office people, re-read when
    the registry is reloaded (mcp_server.report_non_player reassigns
    NON_PLAYER_NAMES). Coaches are who a headline names by surname alone
    ("McCarthy: Skowronek ruled out"); reporters are bylined in brackets, so
    their surnames ("Shipley") do not cost Will Shipley his headlines."""
    if _REG_CACHE[0] is not NON_PLAYER_NAMES:
        _REG_CACHE[0] = NON_PLAYER_NAMES
        try:
            reg = json.loads((pathlib.Path(__file__).resolve().parent
                              / NON_PLAYERS_FILE).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            reg = {}
        _REG_CACHE[1] = frozenset(
            _surname_key(_key_exact(name)) for name, info in reg.items()
            if isinstance(info, dict) and info.get("role") in _STAFF_ROLES)
    return _REG_CACHE[1]


_STAFF_ROLES = frozenset({"coach", "front office", "executive"})


def _suffix_compatible(cands, nxt):
    """Candidates whose own suffix agrees with a suffix token written right
    after the name: "Richardson Jr." is not Anthony Richardson Sr.

    A candidate whose suffix (pool name, else depth chart) is exactly the one
    written wins outright: "Walker III" is Kenneth Walker III, not Devontez
    Walker. Otherwise a candidate is dropped only when the suffixes name two
    generations: "Sr." against a known Jr./II/III ("Marvin Harrison Sr." is
    the father) or "Jr." against a known Sr. Numerals are typo-prone
    ("Kenneth Walker IV" meant III) and an unknown suffix accepts anything;
    the FantasyPros export drops them and people add them loosely."""
    if nxt not in SUFFIX_TOKENS:
        return cands
    exact = [c for c in cands if _player_suffix(c) == nxt]
    if exact:
        return exact

    def other_generation(own):
        return bool(own) and own != nxt and "sr" in (own, nxt)
    return [c for c in cands if not other_generation(_player_suffix(c))]


def _full_name_in(p, toks):
    """Is p's full name in toks (" "-joined normalized tokens, padded with
    spaces), token-bounded and not followed by a suffix that makes it someone
    else? A substring test made "Marvin Harrison Sr. was a Colts legend"
    count as the receiver's full name."""
    key = _key(p.player_name)
    if not key or " " not in key:
        return False
    for m in re.finditer(r"(?<= )" + re.escape(key) + r"(?= )", toks):
        nxt = toks[m.end():].split(" ", 2)
        if _suffix_compatible([p], nxt[1] if len(nxt) > 1 else ""):
            return True
    return False


def _other_people(sentences, aliases, first_names, cap_required, max_ngram=4):
    """Pre-pass over a whole comment; returns (other_surnames, teammates).

    (1) Other people: a registered non-player, or a surname wearing somebody
    else's first name, makes every later bare use of that surname in the same
    text theirs, not ours: "S Brian Branch (Achilles) ... Branch is set to
    debut", "Zay Jones. Jones was with Arizona". The pool wins here as in
    scan(): a registry key the pool also owns names nobody else.
    (2) Teammates: capitalized tokens that name exactly one pool player, as
    team evidence for a surname several players share, keyed by sentence.
    Same sentence only: across a whole comment a QB list ("TLaw/Dak/Purdy")
    made every later bare Allen the Jaguars running back.

    `sentences` is scan()'s list of (sentence, words, after_sep, normed)."""
    other_surnames, teammates = set(), defaultdict(list)
    for s_i, (sentence, words, after_sep, normed) in enumerate(sentences):
        for n in range(max_ngram, 1, -1):
            for i in range(len(words) - n + 1):
                key = " ".join(x for x in normed[i:i + n] if x)
                if key in NON_PLAYER_NAMES and not aliases.get(key):
                    other_surnames.add(_surname_key(key))
        for i, key in enumerate(normed):
            cands = aliases.get(key)
            if not cands:
                continue
            if (key not in first_names and _is_surname(key, cands)
                    and _preceded_by_other_first_name(words, normed, after_sep, i, aliases)):
                other_surnames.add(key)
            elif (len(cands) == 1 and len(key) >= 3 and key not in cap_required
                  and words[i].lstrip("“\"'(‘[*_")[:1].isupper()
                  and not str(cands[0].player_depth or "").startswith("DST")
                  and cands[0].team_name):
                teammates[s_i].append((key, cands[0].team_name))
    return other_surnames, teammates


def scan(text, aliases, alias_keys, thread_title="", max_ngram=4, fuzzy=True,
         cap_required=frozenset(), keep_rejected=False, defaults=None,
         first_names=frozenset(), is_title=None):
    """Yield Mentions for every alias occurrence in one comment.

    keep_rejected surfaces what the gates would have discarded (tier "gated"
    or "rejected"), for audits.

    is_title: True treats every sentence as title text, False none; None (the
    default) treats a sentence as title text when it is part of thread_title
    or is written in Title Case. Callers scanning a bare title with no
    thread_title should pass is_title=True."""
    comment_norm = _norm(text)
    thread_norm = _norm(thread_title)
    title_words = set(thread_norm.split())
    title_cap_words = {_strip(w) for w in thread_title.split()
                       if w.strip("'’\"")[:1].isupper() and _strip(w)}
    title_flat = " ".join(thread_title.split())
    registry_surnames = _registry_surnames()

    sentences = []
    for sentence in (s.strip() for s in SENT_SPLIT.split(text) if s.strip()):
        spans = tokenize_spans(sentence)
        words = [t for t, _ in spans]
        after_sep = [sep for _, sep in spans]
        normed = [_strip(w) for w in words]
        # A possessive that the pool knows verbatim beats the s-stripped form:
        # "Adam's" -> adams (Davante), not adam.
        for j, w in enumerate(words):
            if re.search(r"[’']s\b", w):
                keep = _strip_keep_s(w)
                # ...unless the stripped form is itself a surname the pool
                # knows: "Cook's weekly output" is James Cook's.
                stripped_is_surname = normed[j] in aliases and normed[j] not in first_names
                if keep in aliases and keep != normed[j] and not stripped_is_surname:
                    normed[j] = keep
        # Spaced initials are one given name: "A. J. Brown", "T J Watt".
        k = 0
        while k < len(words) - 1:
            if _ONE_INITIAL.match(words[k]) and _ONE_INITIAL.match(words[k + 1]):
                j = k
                while j < len(words) and _ONE_INITIAL.match(words[j]):
                    j += 1
                words[k:j] = ["".join(words[k:j])]
                normed[k:j] = ["".join(normed[k:j])]
                after_sep[k:j] = [after_sep[k]]
            k += 1
        sentences.append((sentence, words, after_sep, normed))
    comment_toks = " " + " ".join(n for *_, nm in sentences for n in nm if n) + " "
    thread_toks = " " + " ".join(n for n in (_strip(w) for w in tokenize(thread_title)) if n) + " "

    other_surnames, teammates = _other_people(sentences, aliases, first_names,
                                              cap_required, max_ngram)

    for sent_idx, (sentence, words, after_sep, normed) in enumerate(sentences):
        flat = " ".join(sentence.split())
        # Part of the thread title: the title itself, or the head of a post
        # scanned as title + body. A short comment that happens to repeat one
        # title word ("Hall") is not a title.
        in_title = bool(title_flat) and flat in title_flat and (
            flat == title_flat or len(words) >= 3)
        title_mode = (is_title if is_title is not None else
                      in_title or _title_case(words, normed, aliases))
        sent_words = set(w for w in normed if w)
        upper_words = {n for w, n in zip(words, normed)
                       if n and w.strip("'’").isupper()}
        # Team codes count only written as codes ("WAS", "NO", "LA" are also
        # words); "LA" places the sentence with both Los Angeles clubs.
        team_codes = set().union(*(TEXT_TEAM_CODES.get(n, ()) for n in upper_words))
        cap_words = {n for w, n in zip(words, normed)
                     if n and w.strip("'’")[:1].isupper()}
        ctx_base = {"comment_norm": comment_norm, "thread_norm": thread_norm,
                    "comment_toks": comment_toks, "thread_toks": thread_toks,
                    "sent_words": sent_words, "title_words": title_words,
                    "upper_words": upper_words, "cap_words": cap_words,
                    "team_codes": team_codes,
                    "title_cap_words": title_cap_words,
                    "teammates": teammates.get(sent_idx, ())}
        consumed = set()
        # longest n-gram first so "josh allen" beats "allen"
        for n in range(max_ngram, 0, -1):
            for i in range(len(words) - n + 1):
                if any(j in consumed for j in range(i, i + n)):
                    continue
                key = " ".join(x for x in normed[i:i + n] if x)
                if not key:
                    continue
                cands = aliases.get(key)
                # Two capitalized words with nothing between them ("Coleman, Bell"
                # is a list, not Coleman Bell).
                pair = (n == 2 and not cands and normed[i] and normed[i + 1] and not after_sep[i + 1]
                        and words[i][:1].isupper() and words[i][-1:] not in ",.;:!?)/")
                if pair and key not in NON_PLAYER_NAMES:
                    cands = misspelled_first_name(normed[i], normed[i + 1], aliases)
                if n > 1 and not cands and (key in NON_PLAYER_NAMES or key in CITY_PHRASES
                                            or (pair and key in NFL_NAMES)):
                    # "Andy Reid", "Marvin Harrison Sr.", "Green Bay": consume
                    # the whole span so no shorter n-gram inside it can match.
                    # The pool always wins: this branch is reached only when
                    # the pool owns no such n-gram.
                    consumed.update(range(i, i + n))
                    continue
                matched_key = key
                gated = ""
                if cands and i + n < len(words) and normed[i + n] in SUFFIX_TOKENS:
                    kept = _suffix_compatible(cands, normed[i + n])
                    if not kept:
                        gated = "suffix names a different person"
                    cands = kept or cands
                strictness = cap_required.get(key)
                if gated:
                    pass
                elif cands and n == 1 and i == 0 and _BYLINE.match(words[i]):
                    # "[Schultz] Cardinals are signing...": a reporter's
                    # byline, not Dalton Schultz. "[Perine]" inside a quote
                    # is still the player.
                    gated = "bracketed byline"
                elif cands and strictness and not words[i].lstrip("“\"'(‘[*_")[:1].isupper():
                    gated = "dictionary word, written lowercase"
                elif cands and strictness == "strict" and i == 0:
                    # A sentence opens with a capital whatever the word, so
                    # the capital is no evidence: "Just the waiting sucks" is
                    # not Justice Hill.
                    gated = "sentence-initial capital proves nothing"
                elif (cands and n == 1 and key not in first_names and _is_surname(key, cands)
                      and _preceded_by_other_first_name(words, normed, after_sep, i, aliases)):
                    gated = "surname preceded by another person's first name"
                elif (cands and n == 1 and key not in first_names and _is_surname(key, cands)
                      and not any(key in getattr(c, "_nick_keys", ()) for c in cands)
                      and _surname_used_as_first_name(words, normed, after_sep, i, aliases,
                                                      title_mode)):
                    gated = "surname used as another person's first name"
                elif (cands and n == 1 and key in other_surnames and _is_surname(key, cands)
                      and not any(_full_name_in(c, comment_toks) for c in cands)):
                    gated = "surname of another person named in this text"
                elif (cands and n == 1 and key in first_names
                      and _first_name_of_someone_else(words, normed, after_sep, i, aliases,
                                                      cands, title_mode)):
                    gated = "first name followed by another surname"
                elif cands and len(key) <= 2 and not words[i].strip("'’.,").isupper():
                    # Two-letter aliases are initialisms — JJ, QJ — and are
                    # written in caps. Lowercased, "I'd" folds to "id".
                    gated = "two-letter alias not written in caps"
                elif cands and n == 1 and title_mode and key in LOWERCASE_ENGLISH and words[i][:1].islower():
                    gated = "title: common English word, written lowercase"      # "cut downs"
                elif cands and n == 1 and title_mode:
                    gated = _title_reject(key, cands, first_names, registry_surnames)
                if gated and gated != _TITLE_REGISTRY and not keep_rejected:
                    continue
                if not cands and n == 1 and fuzzy and key not in POOL_GIVEN_NAMES:
                    def _corroborated(alt_key, _cn=comment_norm, _sw=sent_words):
                        """Is this player already named here without fuzzing?"""
                        for p in aliases.get(alt_key) or ():
                            for a in getattr(p, "_alias_keys", ()) or ():
                                if a != alt_key and (a in _sw or f" {a} " in f" {_cn} "):
                                    return True
                        return False
                    alt = fuzzy_alias(key, words[i], alias_keys,
                                      corroborated=_corroborated)
                    if alt:
                        cands, matched_key = aliases.get(alt), alt
                        if title_mode:
                            gated = _title_reject(alt, cands, first_names, registry_surnames)
                            if gated and gated != _TITLE_REGISTRY and not keep_rejected:
                                continue
                if not cands:
                    continue
                ctx = dict(ctx_base, sentence_initial=(i == 0),
                           default=(defaults or {}).get(matched_key))
                m = resolve(matched_key, words[i], cands, ctx, sentence, sent_idx, i)
                if gated == _TITLE_REGISTRY and any(e in m.why for e in _EVIDENCE):
                    gated = ""
                if gated:
                    m.tier, m.why = "gated", gated
                if m.tier not in ("rejected", "gated"):
                    consumed.update(range(i, i + n))
                    yield m
                elif keep_rejected:
                    yield m


OVERRIDES_FILE = "alias_overrides.json"
# Tokens alias_overrides.json records as context-dependent (a list value).
# resolve() never breaks their ties on draft cost; filled by apply_overrides.
SHARED_ALIASES = set()


def apply_overrides(aliases, cap_required, players, path=OVERRIDES_FILE):
    """Fold in adjudications recorded by a human or by the model.

    Returns the default map: token -> player name.

    A null verdict blacklists the token outright — "not a player" is a complete
    answer. A player verdict is only a *default*: the other candidates stay in
    the table and context can still overturn it. Collapsing the alias instead
    would make Braelon Allen permanently unreachable the moment "Allen" was
    settled as Josh once, and the surnames worth adjudicating are exactly the
    ones several players share."""
    p = pathlib.Path(path)
    if not p.is_absolute():
        p = pathlib.Path(__file__).resolve().parent / p
    if not p.exists():
        return 0
    try:
        table = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return 0
    by_name = {pl.player_name: pl for pl in players}
    defaults = {}
    for tok, who in table.items():
        if who is None:
            aliases.pop(tok, None)
        elif isinstance(who, list):
            # A shared alias with NO default: "jj" is Justin Jefferson in a
            # fantasy thread and J.J. McCarthy in a Giants thread, and only
            # the context can say which. Every listed owner stays reachable;
            # a mention with no separating evidence is ambiguous, as it
            # should be, and goes to adjudication per occurrence.
            owners = [by_name[n] for n in who if n in by_name]
            if owners:
                aliases[tok] = owners
                cap_required.pop(tok, None)
                SHARED_ALIASES.add(tok)
        elif who in by_name and tok in aliases:
            defaults[tok] = who
            cap_required.pop(tok, None)
        elif who in by_name:
            aliases[tok] = [by_name[who]]
            cap_required.pop(tok, None)
            defaults[tok] = who
    return defaults


def nickname_collisions(players):
    """Hand-written nicknames that would steal mentions from someone else.

    "Chubb" sat in the Nickname column for Chuba Hubbard; every "Chubb" in a
    Browns thread became a Panthers running back. A nickname is rejected when
    it is already another pool player's name token, a registered non-player's
    surname, a team word, jargon or a stopword. Returns
    [(nickname, player_name, conflict), ...]; empty means the column is clean."""
    tokens = defaultdict(set)
    for p in players:
        if str(p.player_depth or "").startswith("DST"):
            continue
        for tok in _tok(p.player_name):
            tokens[tok].add(p.player_name)
        for nick in str(p.player_nickname or "").split("|"):
            if _key(nick):
                tokens[_key(nick)].add(p.player_name)
    non_player_last = {_surname_key(k) for k in NON_PLAYER_NAMES}
    # A nickname that is also a pool player's name token is allowed only when
    # alias_overrides.json has adjudicated the token to the nickname's owner:
    # "JJ" is Justin Jefferson by default and J.J. McCarthy when the context
    # says quarterback. That is a recorded decision, not an accident.
    adjudicated = {}
    try:
        adjudicated = json.loads((pathlib.Path(__file__).resolve().parent
                                  / OVERRIDES_FILE).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass
    problems = []
    for p in players:
        for nick in str(p.player_nickname or "").split("|"):
            k = _key(nick)
            if not k:
                continue
            others = tokens.get(k, set()) - {p.player_name}
            ruling = adjudicated.get(k)
            if others and (ruling == p.player_name
                           or isinstance(ruling, list) and p.player_name in ruling):
                continue
            if others:
                problems.append((nick, p.player_name, "name of " + ", ".join(sorted(others))))
            elif k in non_player_last:
                problems.append((nick, p.player_name, "surname of a registered non-player"))
            elif k in TEAM_SENSE_TOKENS:
                problems.append((nick, p.player_name, "team word"))
            elif k in JARGON or k in STOPWORDS:
                problems.append((nick, p.player_name, "jargon or stopword"))
    return problems


# ------------------------------------------------- season, provenance, teams

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
POOL_CSV = HERE / "combined_with_depth.csv"
POOL_META = HERE / "combined_with_depth.meta.json"
SOURCES = ROOT / "data" / "ranks" / "SOURCES.json"
DEPTH_TEMPLATE = "data/weekly/depth_{season}.csv"
ADP_TEMPLATE = "FantasyPros_{season}_Overall_ADP_Rankings.csv"

def current_season(sources=None):
    """The season the tools serve: data/ranks/SOURCES.json `season` (written by
    update_ranks.py; draft_board.board_season reads the same field), else the
    year of its fetched_at. Raises SystemExit if neither can be read: a
    guessed season is how August 2027 would have used 2026's files."""
    p = pathlib.Path(sources or SOURCES)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"cannot read the season from {p}: {exc}; pass --season") from None
    v = data.get("season")
    if isinstance(v, int) or (isinstance(v, str) and v.isdigit()):
        return int(v)
    f = str(data.get("fetched_at") or "")[:4]
    if f.isdigit():
        return int(f)
    raise SystemExit(f"{p} has no season or fetched_at; pass --season")


def read_pool_meta(meta=None):
    """What combined_with_depth.meta.json records about the pool: season,
    source file, built_at. {} when there is no record."""
    try:
        return json.loads(pathlib.Path(meta or POOL_META).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def clock_season(today=None):
    """The season by the calendar: March onward is the new season, January
    and February still the old one. The same rule gems.current_season uses;
    gems.py can call this instead of keeping its own copy."""
    import datetime
    today = today or datetime.date.today()
    return today.year if today.month >= 3 else today.year - 1


def pool_status(season=None, meta=None, sources=None, today=None, names_meta=None):
    """Where the pool stands against the season, from three sources:

        pool_season     combined_with_depth.meta.json (what build_pool.py built)
        sources_season  data/ranks/SOURCES.json (what the draft side serves)
        clock_season    the calendar (clock_season(); what gems.py logs under)

    and names_season (wordlist/nfl_names.meta.json): the pool season the list
    of other NFL players was built for. Another season than the pool's is a
    warning naming make_nfl_names.py.

    Returns {"pool_season", "sources_season", "clock_season", "names_season",
    "current_season", "source", "built_at", "stale", "mismatch", "warning",
    "message"}. current_season is the SOURCES.json season (or `season`), the
    one the pool writers check: stale means the pool was not built for it, and
    expand_pool/refresh_pool refuse. mismatch means the three seasons do not
    all agree (or one is unknown); that is always a warning, never a refusal,
    because from March until the August draft prep SOURCES.json legitimately
    lags the clock and in-season research must keep working. warning is
    stale or mismatch; message names all three seasons whenever it is set."""
    m = read_pool_meta(meta)
    why = ""
    if season is not None:
        src = int(season)
    else:
        try:
            src = current_season(sources)
        except SystemExit as exc:
            src, why = None, str(exc)
    clk = clock_season(today)
    ps = m.get("season")
    ps = int(ps) if isinstance(ps, (int, str)) and str(ps).isdigit() else None
    out = {"pool_season": ps, "sources_season": src, "clock_season": clk,
           "current_season": src, "source": m.get("source"), "built_at": m.get("built_at"),
           "stale": False, "mismatch": False, "warning": False, "message": ""}
    out["stale"] = src is None or ps is None or ps != src
    out["mismatch"] = None in (ps, src) or len({ps, src, clk}) > 1
    out["names_season"] = ns = read_pool_meta(names_meta or NFL_NAMES_META).get("season")
    names_msg = "" if ns == ps and ns is not None else (
        f"NFL NAME LIST: built for {ns or 'an unrecorded season'}, the pool for {ps}; new players' "
        f"names may be read as pool players until make_nfl_names.py is run.")
    out["warning"] = out["stale"] or out["mismatch"] or bool(names_msg)
    if not (out["stale"] or out["mismatch"]):
        out["message"] = names_msg
        return out
    pool_txt = (f"pool built for {ps} from {m.get('source')}" if ps is not None
                else f"pool season unrecorded (no {POOL_META.name})")
    src_txt = (f"data/ranks/SOURCES.json says {src}" if src is not None
               else f"data/ranks/SOURCES.json season unknown ({why})")
    parts = [f"SEASON MISMATCH: {pool_txt}; {src_txt}; the clock says {clk}."]
    target = max(x for x in (ps, src, clk) if x is not None)
    if ps is None or ps < target:
        parts.append(f"Player teams, ADP and depth may be last season's. When the "
                     f"{target} FantasyPros export is out: download "
                     f"{ADP_TEMPLATE.format(season=target)} and run build_pool.py --season {target}.")
    if src is not None and src < clk:
        parts.append(f"SOURCES.json lags the clock: normal from March until the {clk} "
                     f"ranks are fetched (update_ranks.py).")
    out["message"] = " ".join(parts + ([names_msg] if names_msg else []))
    return out


def depth_suffixes(season=None, depth=None):
    """{name key without suffix: {suffix or ""}} from the season's ESPN depth
    chart, which keeps the suffixes the FantasyPros export strips ("Marvin
    Harrison Jr.", "Kenneth Walker III", "Aaron Jones Sr."). {} when the
    file is missing; callers then know nothing about generations."""
    if depth is None:
        try:
            depth = ROOT / DEPTH_TEMPLATE.format(season=season or current_season())
        except SystemExit:
            return {}
    out = defaultdict(set)
    try:
        with open(depth, encoding="utf-8", newline="") as fh:
            import csv
            for r in csv.DictReader(fh):
                n = " ".join(str(r.get("player_name") or "").split())
                if n:
                    out[_key(n)].add(_suffix_of(n))
    except OSError:
        return {}
    return dict(out)


def _player_suffix(p):
    """A player's generational suffix: from his pool name, else the depth
    chart (set by load_pool as _true_suffix), else "" (unknown)."""
    return _suffix_of(p.player_name) or getattr(p, "_true_suffix", "")


def non_player_conflict(name: str, players=None, depth=None) -> "str | None":
    """Why registering `name` in non_players.json would shadow a pool player,
    or None if it would not.

    Suffix-aware: the registry keeps suffixes, so "Marvin Harrison Sr." is
    allowed (the pool's Marvin Harrison is "Marvin Harrison Jr." on the depth
    chart), while "Marvin Harrison" and "Marvin Harrison Jr." are refused. When
    the pool player's own suffix is unknown, a suffixed name is refused: it
    cannot be told apart. Also refuses anyone on the current depth chart: the
    registry is for people who are not players."""
    clean = " ".join(str(name or "").split())
    exact, base = _key_exact(clean), _key(clean)
    if " " not in base:
        return f"{clean!r} is a single token; register a full name"
    suffix = _suffix_of(clean)
    if players is None:
        import csv
        with open(POOL_CSV, encoding="utf-8", newline="") as fh:
            players = players_from_rows(list(csv.DictReader(fh)))
    known = depth_suffixes(depth=depth) if depth is not None else depth_suffixes()
    for p in players:
        if str(p.player_depth or "").startswith("DST"):
            continue
        pk, pe = _key(p.player_name), _key_exact(p.player_name)
        if exact in (pk, pe):
            return f"{clean!r} is pool player {p.player_name}"
        if base != pk:
            continue
        own = _suffix_of(p.player_name)
        if not own:
            seen = known.get(pk)
            if seen is None:
                return (f"{clean!r} shares a name with pool player {p.player_name}, whose "
                        f"suffix is unknown; the two cannot be told apart")
            own = next(iter(seen)) if len(seen) == 1 else None
            if own is None or own == suffix:
                return f"{clean!r} is pool player {p.player_name} (depth chart spelling)"
        elif own == suffix:
            return f"{clean!r} is pool player {p.player_name}"
    for k, sufs in known.items():
        if base == k and suffix in sufs:
            return f"{clean!r} is on the current depth chart; the registry is for non-players"
    return None


class PoolPlayer:
    """The FootballPlayer fields the resolver reads, built from a csv row
    without pandas, so expand_pool.py / refresh_pool.py can check a pool they
    are about to write using only the standard library."""

    def __init__(self, player_name, team_name="", player_position="",
                 player_adp=999.0, player_depth="", player_nickname=""):
        self.player_name, self.team_name = player_name, team_name
        self.player_position, self.player_adp = player_position, player_adp
        self.player_depth, self.player_nickname = player_depth, player_nickname

    def __repr__(self):
        return f"PoolPlayer({self.player_name!r})"


def players_from_rows(rows):
    """PoolPlayers from combined_with_depth.csv rows (csv.DictReader dicts)."""
    out = []
    for r in rows:
        name = " ".join(str(r.get("Player") or "").split())
        if not name or name.lower() == "nan":
            continue
        try:
            adp = float(r.get("Average_ADP") or 999)
        except ValueError:
            adp = 999.0
        nick = str(r.get("Nickname") or "")
        out.append(PoolPlayer(name, str(r.get("Team") or ""), str(r.get("POS") or ""),
                              adp, str(r.get("Depth") or ""),
                              "" if nick.lower() == "nan" else nick))
    return out


def build_tables(players, overrides_path=OVERRIDES_FILE):
    """(aliases, fuzzy_keys, cap_required, defaults, first_names) for players."""
    aliases, cap_required, first_names = build_aliases(players)
    defaults = apply_overrides(aliases, cap_required, players, overrides_path)
    fuzzy_keys = [k for k in aliases if k not in cap_required and " " not in k
                  and k not in CONCAT_KEYS]
    return aliases, fuzzy_keys, cap_required, defaults, first_names


POOL_STATUS = {}


def load_pool(csv_path=None, warn=True):
    """(players, aliases, fuzzy_keys, cap_required, defaults, first_names).

    Warns on stderr, and records in POOL_STATUS, when the pool was built for
    another season (pool_status). It does not refuse: in-season research must
    keep working on the pool it has."""
    import sys
    from FootballPlayer import FootballPlayer
    csv_path = csv_path or POOL_CSV
    players = FootballPlayer.from_csv(str(csv_path))
    status = pool_status() if pathlib.Path(csv_path).resolve() == POOL_CSV else {}
    POOL_STATUS.clear()
    POOL_STATUS.update(status)
    if warn and status.get("warning"):
        print(f"WARNING resolve_names: {status['message']}", file=sys.stderr)
    known = depth_suffixes()
    for p in players:
        sufs = known.get(_key(p.player_name))
        if sufs and len(sufs) == 1:
            p._true_suffix = next(iter(sufs))
    aliases, cap_required, first_names = build_aliases(players)
    defaults = apply_overrides(aliases, cap_required, players)
    # A staff surname that is also a player's name is no evidence of a team:
    # "Taylor and Brown" is Jonathan Taylor far more often than Zac Taylor,
    # and Dennis Allen must not pull every Brown toward Chicago. Keep only the
    # surnames nobody in the pool answers to (pitcher, nagy, harbaugh...).
    for team, surnames in PEOPLE_CONTEXT.items():
        PEOPLE_CONTEXT[team] = {s for s in surnames if s not in aliases}
    # Fuzzy matching searches these keys; weak ones would turn every typo into a
    # nickname collision, so they are excluded from the search space.
    fuzzy_keys = [k for k in aliases if k not in cap_required and " " not in k
                  and k not in CONCAT_KEYS]
    return players, aliases, fuzzy_keys, cap_required, defaults, first_names


# ------------------------------------------------------------------ invariants

def _confident(ms):
    return {m.player.player_name for m in ms
            if m.tier not in ("review", "ambiguous", "default", "rejected", "gated")}


def _resolves_to(text, name, tables, is_title=None):
    aliases, keys, cap, defaults, firsts = tables
    ms = list(scan(text, aliases, keys, cap_required=cap, defaults=defaults,
                   first_names=firsts, is_title=is_title))
    got = _confident(ms)
    unsure = {c.player_name for m in ms if m.tier in ("review", "ambiguous", "default")
              for c in m.candidates}
    return got == {name} and not (unsure - {name}), got | unsure


_SUFFIX_TEXT = {"jr": "Jr.", "sr": "Sr.", "ii": "II", "iii": "III", "iv": "IV", "v": "V"}


def name_forms(name, suffix=""):
    """The ways a full name is written that must all resolve to its owner:
    as written, without its suffix, with his real suffix (from the depth
    chart) when the pool name lacks it — or " Jr." when nobody knows one —
    and each of those as a possessive."""
    base = re.sub(r"\s+(?:Jr\.?|Sr\.?|II|III|IV|V)$", "", name).strip()
    forms = [name, base if base != name else f"{name} {_SUFFIX_TEXT.get(suffix, 'Jr.')}"]
    return forms + [f"{f}'s" for f in forms]


def pool_invariant_violations(players, registry_names=None, overrides_path=OVERRIDES_FILE):
    """Every rule a pool must satisfy, as a list of human-readable problems.

    1. No two pool players share a normalized full name (nothing could ever
       tell them apart).
    2. Every player's full name — with and without suffix, plain and
       possessive, mid-sentence, sentence-initial and in a title — resolves
       to exactly that player.
    3. Every Nickname-column entry resolves to its owner at sentence start and
       mid-sentence, written as written in the column.
    4. No non_players.json entry normalizes to a pool player's name.
    5. Every CURATED_FIRST_NAMES key belongs to exactly its named player: not
       another pool player's first name, surname or nickname.
    6. Every team code is one the resolver's TEAM_WORDS knows (JAC, not JAX).

    Empty list means the pool is safe to write. expand_pool.py and
    refresh_pool.py refuse to write a pool for which this is non-empty."""
    problems = []
    real = [p for p in players if not str(p.player_depth or "").startswith("DST")]
    if not any(hasattr(p, "_true_suffix") for p in real):
        known = depth_suffixes()          # rows from a csv: same suffix knowledge as load_pool
        for p in real:
            sufs = known.get(_key(p.player_name))
            if sufs and len(sufs) == 1:
                p._true_suffix = next(iter(sufs))
    for p in players:
        team = str(p.team_name or "").strip()
        if team.lower() in ("", "nan"):
            continue
        if team not in TEAM_WORDS:
            problems.append(f"team code {team!r} of {p.player_name} is not in the resolver's "
                            f"team table (normalize_team gives {normalize_team(team)!r})")
    seen = defaultdict(list)
    for p in real:
        seen[_key(p.player_name)].append(p.player_name)
    for k, names in seen.items():
        if len(names) > 1:
            problems.append(f"duplicate full name {k!r}: {names}")
    tables = build_tables(players, overrides_path)
    for p in players:
        if str(p.player_depth or "").startswith("DST"):
            clean = re.sub(r"\s*\(\d+\)\s*$", "", p.player_name).strip()
            team = " ".join(clean.split()[:-1])
            texts = [f"I like the {clean} this week.", f"{team} defense is a stream."]
        else:
            if len(seen[_key(p.player_name)]) > 1:
                continue
            texts = []
            for f in name_forms(p.player_name, _player_suffix(p)):
                texts += [f"I like {f} this week.", f"{f} is the play this week."]
        for t in texts:
            for title in (None, True):
                ok, got = _resolves_to(t, p.player_name, tables, is_title=title)
                if not ok:
                    where = " (title)" if title else ""
                    problems.append(f"full name{where}: {t!r} -> {sorted(got) or 'nothing'}")
    aliases = tables[0]
    for p in real:
        for nick in str(p.player_nickname or "").split("|"):
            nick = nick.strip()
            if not nick:
                continue
            k = _key(nick)
            for t in (f"{nick} is the play this week.", f"I like {nick} this week."):
                ok, got = _resolves_to(t, p.player_name, tables)
                if not ok and k in SHARED_ALIASES:
                    # Recorded in alias_overrides.json as shared on purpose
                    # ("JJ": Jefferson or McCarthy): reaching its owner as one
                    # of exactly the recorded candidates is the right answer.
                    listed = {c.player_name for c in aliases.get(k, ())}
                    ok = p.player_name in got and got <= listed
                if not ok:
                    problems.append(f"nickname {nick!r} of {p.player_name}: "
                                    f"{t!r} -> {sorted(got) or 'nothing'}")
    pool_keys = {}
    for p in real:
        pool_keys[_key(p.player_name)] = p.player_name
        pool_keys[_key_exact(p.player_name)] = p.player_name
    for k in (NON_PLAYER_NAMES if registry_names is None else registry_names):
        if k in pool_keys:
            problems.append(f"non_players.json entry {k!r} is pool player {pool_keys[k]}")
    owners = defaultdict(set)
    for p in real:
        toks = _tok(p.player_name)
        for t in (toks[:1] + toks[-1:]) if len(toks) > 1 else toks:
            owners[t].add(p.player_name)
        for nick in str(p.player_nickname or "").split("|"):
            if _key(nick):
                owners[_key(nick)].add(p.player_name)
    names = {p.player_name for p in real}
    for k, who in CURATED_FIRST_NAMES.items():
        if who not in names:
            continue          # player left the pool; the key is simply unused
        others = owners.get(k, set()) - {who}
        if others:
            problems.append(f"curated first name {k!r} ({who}) is also a name of "
                            f"{', '.join(sorted(others))}")
        if k in TEAM_SENSE_TOKENS or k in JARGON or k in STOPWORDS:
            problems.append(f"curated first name {k!r} ({who}) is a team word or English")
    return problems


def check_pool_rows(rows):
    """pool_invariant_violations() for csv rows about to be written."""
    return pool_invariant_violations(players_from_rows(rows))


# ------------------------------------------------------------------- self-test

SELFTEST = [
    # (sentence, expected player, note). Sentences are invented: each keeps
    # the shape of a 2026 comment the resolver once got wrong, never its words.
    ("Shough, Nix, Dak, Purdy and Tlaw all work.", "Dak Prescott", "bare first name"),
    ("Shough, Nix, Dak, Purdy and Tlaw all work.", "Trevor Lawrence", "TLaw nickname"),
    ("Shough, Nix, Dak, Purdy and Tlaw all work.", "Tyler Shough", "unique surname"),
    ("i grabbed burrow with my sixth pick in a ten team draft", "Joe Burrow", "lowercase, fantasy ctx"),
    ("Mahommes was gone a pick ahead of my Baker selection", "Patrick Mahomes", "misspelling"),
    ("I might take Skatebo pretty late", "Cam Skattebo", "misspelling"),
    ("Took Stafford in round 8 and Love in round 9", "Jordan Love", "Love=QB via ctx"),
    ("Got Herbert in round 8 and I am content", "Justin Herbert", "dict word"),
    ("Honestly it’s Davante Adam’s year", "Davante Adams", "possessive of a plural surname"),
    ("Jayden Daniel's cost keeps climbing", "Jayden Daniels", "Daniel's != Daniel"),
    ("Cook's yardage beat Swift by a lot", "James Cook", "possessive falls back"),
    ("My theory stands: Matt Nagy ruins every offense", None,
     "first name + unknown surname is another person"),
    ("“Things look good,” ESPN’s Adam Schefter said", None, "reporter, not Adam Randall"),
    ("When did Calvin Austin last matter?", "Calvin Austin III", "full name without suffix"),
    ("Word is the Giants released QB Brandon Allen", None, "surname wearing another first name"),
    ("Marvin Harrison Sr. was a Colt", None, "the father, not the son"),
    ("Marvin Harrison Jr. had a touchdown", "Marvin Harrison", "the son"),
    ("Week 9 Quick Notes for All 32 Teams", None, "title: All is a word"),
    ("CMC is the RB1 again", "Christian McCaffrey", "nickname at sentence start"),
    ("Except Andy Reid does that when he has the right back", None, "coach, not Andy Borregales"),
    ("My old roster: Chase, Adams, and Mike Williams", "Ja'Marr Chase", "list survives"),
    ("Assuming Bijan and Gibbs are gone early", "Bijan Robinson",
     "sentence-initial capital is not a surname"),
    ("Everyone says Puka/Jamaar, and minus Jamaar it gets murky", "Puka Nacua",
     "slash list is not a full name"),
    ("negative perception of him", None, "no false positive"),
    ("I love him this year", None, "lowercase 'love' is a verb"),
    ("Waiting on C Williams around pick 7.8", "Caleb Williams", "initial+surname"),
    ("Achane being there only helps Willis' upside", "Malik Willis", "possessive"),
]


def selftest():
    players, aliases, keys, cap, defaults, firsts = load_pool()
    print(f"pool: {len(players)} players, {len(aliases)} alias keys "
          f"({len(cap)} need a capital)\n")
    ok = fail = 0
    for sentence, expect, note in SELFTEST:
        found = {m.player.player_name: m for m in
                 scan(sentence, aliases, keys, thread_title="Which QB are you drafting this year?",
                      first_names=firsts,
                      cap_required=cap, defaults=defaults)
                 if m.tier != "rejected"}
        if expect is None:
            passed = not found
            got = ", ".join(found) or "(nothing)"
        else:
            passed = expect in found
            got = ", ".join(f"{k}[{v.tier}]" for k, v in found.items()) or "(nothing)"
        ok, fail = (ok + 1, fail) if passed else (ok, fail + 1)
        print(f"  {'PASS' if passed else 'FAIL'}  {note:28s} {sentence[:44]!r:48s} -> {got}")
    print(f"\n{ok} passed, {fail} failed")
    return fail


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--text", help="resolve names in an ad-hoc string")
    ap.add_argument("--check-nicknames", action="store_true",
                    help="list Nickname-column entries that collide with another name")
    args = ap.parse_args()
    if args.selftest:
        raise SystemExit(1 if selftest() else 0)
    if args.check_nicknames:
        problems = nickname_collisions(load_pool()[0])
        for nick, who, why in problems:
            print(f"{nick!r} for {who}: {why}")
        print(f"{len(problems)} collision(s)")
        raise SystemExit(1 if problems else 0)
    if args.text:
        players, aliases, keys, cap, defaults, firsts = load_pool()
        for m in scan(args.text, aliases, keys, cap_required=cap, defaults=defaults,
                      first_names=firsts):
            print(m)
        return
    ap.print_help()


if __name__ == "__main__":
    main()
