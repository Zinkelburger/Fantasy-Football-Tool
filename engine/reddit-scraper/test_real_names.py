"""Real names, written the ways real sources and real posts write them.

The name rules (README "Name rules"; mcp_server._canon_name, _search_forms,
_brief_terms, _brief_match) are tested here against real data, each layer
with its own source of truth:

1. Sources. The ESPN depth chart, nflverse's weekly opportunity file and the
   official injury reports each write player names their own way ("Ollie
   Gordon II", "Josh Palmer", "Andrew Ogletree"). IDs, not names, say who
   each one is (gsis id -> ESPN id via the depth chart -> the pool's espn_id).
   For every skill player, a name in any source's spelling must look up the
   right pool player, never another one; research_brief's search terms must
   find a title spelled the way any other source spells him, however
   Reddit's search splits punctuation; and the brief's title matcher must
   select that title. FantasyPros rankings have no IDs: every ranked player
   must be found, at his position.
2. Every pool player, in the forms people type (no suffix, a suffix, lower
   case, capitals, no periods or apostrophes, hyphen as a space, a
   possessive, a short first name), inside titles shaped like real ones.
   The wording is invented; the names are real.
3. Real Reddit titles and post bodies from the local corpus (gitignored;
   skipped elsewhere): every one that plainly contains a player's full name,
   in any source's spelling, must be matched to him.
4. Regressions: each name miss seen in real use, retold in invented words.
5. The prefilter's resolver on running text (gems.NameIndex): real
   misspellings of first names, and titles naming another NFL player.

When a test here fails, it names every miss. Fix the rule, or for a new
short first name add the pair to mcp_server._FIRST_NAME_GROUPS. Never
loosen a test to pass: these are the forms the tools will meet.

No Reddit text is committed here (test_gems.NoRedditText): layer 3 reads
the corpus at run time and reports post ids only.
"""
import csv
import json
import re
import sqlite3
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import gems as G
import make_nfl_names as NF
import mcp_server as S
import research as N
import resolve_names as R

HERE = Path(__file__).resolve().parent
ROOT = R.ROOT
SKILL = ("QB", "RB", "WR", "TE")
TEMPLATES = (                       # shapes of real titles; invented wording
    "{} leaves the game with a leg injury",
    "Is {} a must start this week?",
    "{} (ankle) limited Wednesday",
    "Report: {} unlikely to suit up Sunday",
    "{}'s snap share keeps climbing",
)


# ------------------------------------------------------------------ helpers

def _plain_suffix(name):
    """The test's own suffix strip, so the truth does not lean on the code
    under test."""
    toks = name.split()
    if len(toks) > 2 and re.sub(r"\W", "", toks[-1]).lower() in R.SUFFIX_TOKENS:
        toks = toks[:-1]
    return " ".join(toks)


def _tokenizers():
    """Three ways a search engine may split names. A term must work under
    all of them: we do not know which one Reddit uses. Each strips a
    possessive 's first, as search analyzers do."""
    def base(s):
        return re.sub(r"['’]s\b", "", s.lower())

    def split(s):          # punctuation separates words: "A.J." -> a j
        return re.findall(r"[a-z0-9]+", base(s))

    def drop(s):           # periods and apostrophes vanish: "A.J." -> aj
        return re.findall(r"[a-z0-9]+", re.sub(r"[.'’]", "", base(s)))

    def glue(s):           # all punctuation vanishes: "Smith-Njigba" -> smithnjigba
        return re.findall(r"[a-z0-9]+", re.sub(r"[.'’\-]", "", base(s)))
    return split, drop, glue


def _phrase_in(term, text, tok):
    t, x = tok(term), tok(text)
    return bool(t) and any(x[i:i + len(t)] == t for i in range(len(x) - len(t) + 1))


def _search_finds(terms, title):
    """True when, under every tokenizer, some search term hits the title."""
    return all(any(_phrase_in(term, title, tok) for term in terms) for tok in _tokenizers())


def _read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


class Sources:
    """Who every source name is, by ID. Built once."""
    _built = None

    @classmethod
    def get(cls):
        if cls._built is None:
            cls._built = cls()
        return cls._built

    def __init__(self):
        season = R.current_season()
        self.season = season
        rows = {r["Player"]: r for r in _read(HERE / "combined_with_depth.csv")}
        self.pool = [p for p in S.pool()[0] if "DST" not in p.player_name]
        self.row = {p.player_name: rows[p.player_name] for p in self.pool}
        self.by_espn = {self.row[p.player_name]["espn_id"]: p.player_name
                        for p in self.pool if self.row[p.player_name]["espn_id"]}
        self.missing = []
        depth_path = ROOT / f"data/weekly/depth_{season}.csv"
        depth = _read(depth_path) if depth_path.exists() else []
        if not depth:
            self.missing.append(str(depth_path))
        g2e = {d["gsis_id"]: d["espn_id"] for d in depth}
        # (source, name as written, team, position, espn id or None)
        self.names = [("ESPN depth chart", d["player_name"], d["team"], d["pos_abb"], d["espn_id"])
                      for d in depth if d["pos_abb"] in SKILL]
        opp_path = ROOT / f"data/weekly/opportunity_{season}_weekly.csv"
        if opp_path.exists():
            seen = {}
            for r in _read(opp_path):
                if r["position"] in SKILL:
                    seen[r["player_id"]] = r
            self.names += [("nflverse opportunity", r["name"], r["team"], r["position"], g2e.get(g))
                           for g, r in seen.items()]
        else:
            self.missing.append(str(opp_path))
        inj_path = ROOT / f"data/weekly/injuries_{season}.csv"
        if inj_path.exists():
            seen = {}
            for r in _read(inj_path):
                if r["position"] in SKILL:
                    seen[r["gsis_id"]] = r
            self.names += [("official injury report", r["full_name"], r["team"], r["position"], g2e.get(g))
                           for g, r in seen.items()]
        else:
            self.missing.append(str(inj_path))
        # truth: source name -> pool player, or None when he is not in the pool
        self.truth = {}
        self.spellings = defaultdict(set)        # pool player -> every source spelling
        for src, name, team, pos, espn in self.names:
            t = self._truth(name, team, pos, espn)
            self.truth[(src, name)] = t
            if t:
                self.spellings[t].add(" ".join(name.split()))
        for p in self.pool:
            self.spellings[p.player_name].add(p.player_name)

    def pos(self, player):
        return re.sub(r"\d+$", "", self.row[player]["POS"])

    def _truth(self, name, team, pos, espn):
        if espn and espn in self.by_espn:
            return self.by_espn[espn]
        # Pool rows without an ESPN id: same team, position, surname and
        # first initial (the pool's teams are corrected from live rosters).
        sur = _plain_suffix(name).split()[-1].lower()
        cands = [p.player_name for p in self.pool
                 if not self.row[p.player_name]["espn_id"]
                 and self.row[p.player_name]["Team"] == team and self.pos(p.player_name) == pos
                 and _plain_suffix(p.player_name).split()[-1].lower() == sur
                 and p.player_name[0].lower() == name.strip()[0].lower()]
        return cands[0] if len(cands) == 1 else None


def _forms(name, true_suffix=""):
    """The ways people type one spelling of a name."""
    plain = _plain_suffix(name)
    forms = {name, plain, plain.lower(), plain.upper(),
             re.sub(r"[.'’]", "", plain), plain.replace("-", " ")}
    if true_suffix:
        forms.add(f"{plain} {dict(jr='Jr.', sr='Sr.').get(true_suffix, true_suffix.upper())}")
    first = plain.split()[0].lower()
    for short in S._FIRST_NAME_FORMS.get(first, ()):
        if short != first:
            forms.add(" ".join([short.capitalize(), *plain.split()[1:]]))
    return forms


# ------------------------------------------------------------- 1. sources

class RealSourceNames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = Sources.get()
        if cls.src.missing:
            raise unittest.SkipTest(f"season {cls.src.season} source files missing: {cls.src.missing}")

    def test_every_source_name_looks_up_the_right_player(self):
        miss = [(src, name, want, S._canon_name(name))
                for (src, name), want in self.src.truth.items()
                if want and S._canon_name(name) != want]
        self.assertEqual(miss, [], "(source, written, should be, got)")

    def test_no_source_name_looks_up_someone_else(self):
        wrong = []
        for src, name, _, _, espn in self.src.names:
            got = S._canon_name(name)
            if got and espn and self.src.row[got]["espn_id"] not in ("", espn):
                wrong.append((src, name, got))
        self.assertEqual(wrong, [], "(source, written, wrongly looked up as)")

    def test_search_terms_find_every_spelling_whatever_the_input_spelling(self):
        miss = []
        for player, spellings in self.src.spellings.items():
            for given in spellings:
                name, terms = S._brief_terms(given)
                if name != player:
                    continue        # the lookup test reports it
                for title_spelling in spellings:
                    title = TEMPLATES[0].format(title_spelling)
                    if not _search_finds(terms, title):
                        miss.append((given, title_spelling))
        self.assertEqual(miss, [], "(name given to the brief, spelling its search misses)")

    def test_title_matcher_selects_every_spelling(self):
        miss = []
        for i, (player, spellings) in enumerate(sorted(self.src.spellings.items())):
            for title_spelling in spellings:
                title = TEMPLATES[i % len(TEMPLATES)].format(title_spelling)
                if player not in S._brief_match(title, [player], title):
                    miss.append((player, title))
        self.assertEqual(miss, [], "(player, title the brief does not select)")

    def test_every_ranked_player_is_found_at_his_position(self):
        files = sorted((ROOT / "data/weekly").glob(f"ecr_{self.src.season}_wk*.csv"))
        if not files:
            self.skipTest(f"no FantasyPros ranking file for {self.src.season}")
        ranked = [r for r in _read(files[-1]) if r["pos"] in SKILL]
        bad = []
        for r in ranked:
            got = S._canon_name(r["name"])
            if got is None or self.src.pos(got) != r["pos"]:
                bad.append((r["pos"], r["rank_ecr"], r["name"], got))
        self.assertEqual(bad, [], f"{files[-1].name}: (pos, rank, written, looked up as)")


# ------------------------------------------------- 2. every pool player

class EveryPoolPlayerInTitles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = Sources.get()

    def test_every_typed_form_looks_up_searches_and_matches(self):
        lookup, search, match = [], [], []
        for i, p in enumerate(self.src.pool):
            player = p.player_name
            suffix = R._player_suffix(p)
            forms = set()
            for spelling in self.src.spellings[player]:
                forms |= _forms(spelling, suffix)
            _, terms = S._brief_terms(player)
            for j, form in enumerate(sorted(forms)):
                title = TEMPLATES[(i + j) % len(TEMPLATES)].format(form)
                if form == form.title() or form == player:      # lookups take proper names
                    if S._canon_name(form) != player:
                        lookup.append((form, S._canon_name(form)))
                if not _search_finds(terms, title):
                    search.append((player, title))
                if player not in S._brief_match(title, [player], title):
                    match.append((player, title))
        self.assertEqual(lookup, [], "lookup: (typed, got)")
        self.assertEqual(search, [], "search misses: (player, title)")
        self.assertEqual(match, [], "title matcher misses: (player, title)")


# ------------------------------------------------ 3. real Reddit titles

class RealRedditTitles(unittest.TestCase):
    """Local only: corpus/ is gitignored. Reports post ids, never text."""

    @classmethod
    def setUpClass(cls):
        posts = HERE / "corpus" / "posts.jsonl"
        if not posts.exists():
            raise unittest.SkipTest("the Reddit corpus is local and gitignored")
        cls.units = []               # (post id, text, thread title)
        for line in posts.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            title = d.get("title") or ""
            cls.units.append((d["id"], title, title))
            for para in re.split(r"\n\s*\n", d.get("selftext") or ""):
                if para.strip():
                    cls.units.append((d["id"], para, title))
        db = HERE / "corpus" / "research.sqlite3"
        if db.exists():
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            for key, data in con.execute("select key, data from cache"):
                if "discovery" in key:
                    for p in json.loads(data).get("posts", []):
                        cls.units.append((p["id"], p.get("title") or "", p.get("title") or ""))
            con.close()
        src = Sources.get()
        cls.by = defaultdict(set)
        for player, spellings in src.spellings.items():
            for spelling in spellings:
                cls.by[cls.norm(_plain_suffix(spelling))].add(player)
        alts = sorted(map(re.escape, cls.by), key=len, reverse=True)
        cls.rx = re.compile(r"\b(" + "|".join(alts) + r")\b( (?:jr|sr|ii|iii|iv|v)\b)?")
        cls.players = {p.player_name: p for p in src.pool}

    @staticmethod
    def norm(s):
        s = s.lower().replace("’", "'")
        s = re.sub(r"'s\b", "", s)
        s = re.sub(r"['.]", "", s)
        return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", s)).strip()

    def test_every_full_name_in_a_real_title_or_post_is_matched(self):
        url = re.compile(r"\(?https?://\S+|\bwww\.\S+|\br/\w+/comments/\S+")
        # "a Joe Flacco-type quarterback" describes a style, not the player.
        compound = re.compile(r"-(?:type|like|esque|lite|style|level|caliber)\b", re.I)
        miss, pairs = set(), 0
        for pid, text, title in self.units:
            clean = url.sub(" ", text)
            normalized = self.norm(compound.sub(" COMPOUND", clean))
            for m in self.rx.finditer(normalized):
                if normalized[m.end():].startswith(" compound"):
                    continue
                cands = [self.players[n] for n in self.by[m.group(1)]]
                for p in R._suffix_compatible(cands, (m.group(2) or "").strip()):
                    pairs += 1
                    if p.player_name not in S._brief_match(clean, [p.player_name],
                                                           title if text == title else ""):
                        miss.add((pid, p.player_name))
        self.assertGreater(pairs, 0)
        self.assertEqual(sorted(miss), [], f"(post id, player) of {pairs} full-name pairs")


# ---------------------------------------------------------- 4. regressions

def _brief(players, titles, focus="weekly"):
    data = {"posts": [N.post_record(SimpleNamespace(
                id=f"t{i}", title=t, selftext="", url=f"https://example.com/{i}",
                created_utc=__import__("time").time() - 3600, score=1, num_comments=0,
                permalink=f"/r/fantasyfootball/comments/t{i}/x/", subreddit="fantasyfootball",
                link_flair_text="", is_self=False, crosspost_parent_list=[]))
                      for i, t in enumerate(titles)],
            "retrieval": {"cache_hit": False}, "scanned": len(titles)}
    with patch.object(S.NEWS, "discover", return_value=data) as fetch:
        result = S.research_brief(players, focus=focus)
    return result, fetch.call_args.args[3]


class RealMisses(unittest.TestCase):
    """Each case is a miss seen in real use (date in the comment)."""

    def selected(self, players, title, focus="weekly"):
        result, query = _brief(players, [title], focus)
        return bool(result["threads"]), query

    def test_espn_suffix_name(self):
        # 2026-12-01: "Ollie Gordon II" searched literally; the medical-tent post was missed.
        hit, query = self.selected(["Ollie Gordon II"], "Ollie Gordon walks to the medical tent", "injury")
        self.assertTrue(hit)
        self.assertIn('"Ollie Gordon"', query)

    def test_short_first_name_from_nflverse(self):
        # 2026-12-01: nflverse and the injury reports write "Josh Palmer"; the pool "Joshua Palmer".
        hit, query = self.selected(["Josh Palmer"], "Joshua Palmer sees a season-high target share")
        self.assertTrue(hit)
        self.assertIn('"Joshua Palmer"', query)
        hit, query = self.selected(["Joshua Palmer"], "Josh Palmer sees a season-high target share")
        self.assertTrue(hit)
        self.assertIn('"Josh Palmer"', query)

    def test_father_is_not_the_son(self):
        # 2026-11-29 review: "Marvin Harrison Sr." blocked the receiver (76 mentions).
        self.assertFalse(self.selected(["Marvin Harrison Jr."], "Marvin Harrison Sr. talks about his Colts years")[0])
        self.assertTrue(self.selected(["Marvin Harrison Jr."], "Marvin Harrison Jr. sees a season-high target share")[0])

    def test_title_case_words_are_not_players(self):
        # 2026-11-29 review: "All" became Erick All 10 times, "Green Bay" Taylen Green 4.
        self.assertFalse(self.selected(["Erick All Jr."], "All Of The Week 12 Snap Counts You Need")[0])
        self.assertFalse(self.selected(["Taylen Green"], "Green Bay Offense Stalls Again In The Snow")[0])

    def test_wrong_numeral_is_a_typo(self):
        # Kenneth Walker III is often written with the wrong numeral.
        self.assertTrue(self.selected(["Kenneth Walker III"], "Kenneth Walker IV out-snaps the backup again")[0])

    def test_surname_only_titles(self):
        # 2026-10-28: a "touch share" title naming only "Perine" was missed.
        self.assertTrue(self.selected(["Samaje Perine"], "Coach will keep assessing touch share between Perine and the rookie", "usage")[0])

    def test_hyphen_and_particle_names(self):
        self.assertTrue(self.selected(["Jaxon Smith-Njigba"], "Jaxon Smith Njigba leaves practice early", "injury")[0])
        self.assertTrue(self.selected(["Amon-Ra St. Brown"], "Amon Ra St Brown limited Wednesday", "injury")[0])

    def test_initials_without_periods(self):
        self.assertTrue(self.selected(["A.J. Brown"], "AJ Brown leaves practice early", "injury")[0])
        self.assertTrue(self.selected(["AJ Brown"], "A.J. Brown leaves practice early", "injury")[0])


    def test_suffix_guard_covers_players_outside_the_pool(self):
        # A newcomer the preseason pool lacks keeps the suffix he was given.
        self.assertFalse(self.selected(["Example Newcomer Jr."], "Example Newcomer Sr. retired years ago")[0])
        self.assertTrue(self.selected(["Example Newcomer Jr."], "Example Newcomer promoted to starter")[0])

    def test_rankings_suffix_name(self):
        # 2026-12-01: FantasyPros rankings write "Patrick Mahomes II"; the pool "Patrick Mahomes".
        self.assertEqual(S._canon_name("Patrick Mahomes II"), "Patrick Mahomes")


# --------------------------------------- 5. names in running text (gems.py)

class NamesInText(unittest.TestCase):
    """Names as the 2026 corpus writes them (2026-12-21); invented sentences."""

    @classmethod
    def setUpClass(cls):
        cls.index = G.NameIndex.from_csv()

    def named(self, text, is_title=False):
        return {n for v in self.index.named(text, is_title).values() for n in v}

    def test_first_name_one_letter_off(self):
        # "Emmanuel Wilson" is how the season's best gem spelled its player.
        cases = [("Emmanuel Wilson", "Emanuel Wilson"), ("Jonathan Brooks", "Jonathon Brooks"),
                 ("Devante Adams", "Davante Adams"), ("Garret Wilson", "Garrett Wilson"),
                 ("Devonte Smith", "DeVonta Smith"), ("Terrence Ferguson", "Terrance Ferguson"),
                 ("Emmet Johnson", "Emmett Johnson"), ("Bayshul Tuten", "Bhayshul Tuten"),
                 ("Isiah Likely", "Isaiah Likely"), ("Omarian Hampton", "Omarion Hampton"),
                 ("Micheal Wilson", "Michael Wilson"), ("Jaxon Dart", "Jaxson Dart")]
        text = "I think {} gets ten touches a game early on."
        self.assertEqual([w for w, p in cases if p not in self.named(text.format(w))], [])

    def test_titles_naming_another_nfl_player_or_a_word(self):
        cases = [("Jake Andrews makes the roster", "Mark Andrews"), ("Evan Neal vs the old right tackle", "Devin Neal"),
                 ("Report: Geno Stone released", "Geno Smith"), ("Patriots are releasing James Hudson", "Tanner Hudson"),
                 ("Three takeaways from cut downs", "Josh Downs"), ("Stroud has been sharp today", "Bauer Sharp"),
                 ("First game at Ford Field", "Jerome Ford")]
        self.assertEqual([t for t, p in cases if p in self.named(t, True)], [])

    def test_the_players_themselves_still_match(self):
        for title, player in (("Mark Andrews makes the roster", "Mark Andrews"),
                              ("Downs leaves practice early", "Josh Downs"),
                              ("Josh Downs leaves practice early", "Josh Downs"),
                              ("Jerome Ford leaves practice early", "Jerome Ford")):
            self.assertIn(player, self.named(title, True), title)

    def test_no_pool_player_is_listed_as_someone_else(self):
        src = Sources.get()
        bad = sorted((p, w) for p, ws in src.spellings.items() for w in ws
                     if " ".join(R._tok(_plain_suffix(w))) in R.NFL_NAMES)
        self.assertEqual(bad, [], "(pool player, his spelling in wordlist/nfl_names)")


class NflNameList(unittest.TestCase):
    """The committed list belongs to the pool's season, or everyone is told."""

    def test_committed_list_is_for_the_pool(self):
        st = R.pool_status()
        self.assertEqual(st["names_season"], st["pool_season"], "run make_nfl_names.py")
        self.assertEqual(len(R.NFL_NAMES), R.read_pool_meta(R.NFL_NAMES_META)["names"])

    def test_a_list_from_another_season_warns_in_every_tool(self):
        with tempfile.TemporaryDirectory() as d:
            old = Path(d) / "names.json"
            pool = R.read_pool_meta()["season"]
            old.write_text(json.dumps({"season": pool - 1}))
            for path in (old, Path(d) / "missing.json"):
                with patch.object(R, "NFL_NAMES_META", path):
                    self.assertTrue(R.pool_status()["warning"])
                    self.assertIn("make_nfl_names.py", S.pool_warning())

    def test_generator_refuses_a_table_older_than_the_pool(self):
        with self.assertRaisesRegex(SystemExit, "ends in 2025, the pool is 2026"):
            NF.names_from([{"display_name": "Jake Andrews", "last_season": "2025"}], 2026)

    def test_generator_leaves_out_pool_players_under_any_spelling(self):
        rows = [{"display_name": n, "last_season": "2026"}
                for n in ("Jake Andrews", "Josh Palmer", "Mark Andrews", "Marvin Harrison Jr.")]
        self.assertEqual(NF.names_from(rows, 2026), ["jake andrews"])

    def test_a_short_download_writes_nothing(self):
        with patch.object(NF, "fetch", return_value=b"display_name,last_season\nJake Andrews,2099\n"), \
                patch.object(R, "NFL_NAMES_FILE", Path("/nonexistent/x")), \
                self.assertRaisesRegex(SystemExit, "only 1 names"):
            NF.main([])


if __name__ == "__main__":
    unittest.main()
