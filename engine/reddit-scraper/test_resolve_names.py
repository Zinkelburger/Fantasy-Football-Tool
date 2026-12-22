"""Offline tests for resolve_names.py: the 2027 name-matching rules and the
pool invariants (docs/SEASON-REVIEW-2026-11-29.md §1.1).

    cd engine/reddit-scraper && ../../.venv-league-sim/bin/python -m unittest test_resolve_names

The invariant tests run over the whole current pool and registry, so a pool
refresh that breaks them fails here as well as in expand_pool.py /
refresh_pool.py.

Every sentence below is written for the test. The cases reproduce the shape of
real 2026 Reddit text (a Title Case headline, a coach's surname after a
colon), never its wording: scraped Reddit text is not committed.
"""
import csv
import json
import pathlib
import shutil
import tempfile
import unittest
from unittest.mock import patch

import sys

import resolve_names as R

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "testdata" / "resolver"))      # name_battery
POOL_CSV = HERE / "combined_with_depth.csv"
TESTDATA = HERE / "testdata" / "resolver"

_POOL = None


def pool():
    global _POOL
    if _POOL is None:
        _POOL = R.load_pool(str(POOL_CSV))
    return _POOL


def scan(text, title="", is_title=None, keep_rejected=False):
    players, aliases, keys, cap, defaults, firsts = pool()
    extra = {} if is_title is None else {"is_title": is_title}
    return list(R.scan(text, aliases, keys, thread_title=title, cap_required=cap,
                       defaults=defaults, first_names=firsts,
                       keep_rejected=keep_rejected, **extra))


def confident(text, title="", is_title=None):
    return {m.player.player_name for m in scan(text, title, is_title)
            if m.tier not in ("review", "ambiguous", "default")}


def uncertain(text, title="", is_title=None):
    return [m for m in scan(text, title, is_title)
            if m.tier in ("review", "ambiguous", "default")]


def pool_names():
    return {p.player_name for p in pool()[0]}


class ImportHygiene(unittest.TestCase):
    def test_no_retired_pipeline_imports(self):
        src = (HERE / "resolve_names.py").read_text(encoding="utf-8")
        for mod in ("adjudicate", "main_scrape_reddit_api", "match_players", "pipeline_utils"):
            self.assertNotRegex(src, rf"^\s*(from|import)\s+{mod}\b", mod)

    def test_normalize_name_for_matching_is_public_and_unchanged(self):
        n = R.normalize_name_for_matching
        self.assertEqual(n("A.J. Brown"), "aj brown")
        self.assertEqual(n("Amon-Ra St. Brown"), "amonra st brown")
        self.assertEqual(n("Marvin Harrison Jr."), "marvin harrison")
        self.assertEqual(n("Gardner Minshew II"), "gardner minshew")
        self.assertEqual(n("Ja'Marr Chase"), "ja'marr chase")
        self.assertEqual(n(""), "")

    def test_public_surface_kept(self):
        # Names mcp_server.py reads today.
        for attr in ("scan", "load_pool", "nickname_collisions", "load_non_players",
                     "load_people_context", "tokenize_spans", "_key", "_tok", "_strip",
                     "SENT_SPLIT", "NON_PLAYER_NAMES", "NON_PLAYER_FIRSTS", "PEOPLE_CONTEXT",
                     "TEAM_WORDS", "NON_PLAYERS_FILE", "COMMON_WORDS", "JARGON", "STOPWORDS",
                     "_DICT_WORDS", "TEAM_SENSE_TOKENS", "OVERRIDES_FILE"):
            self.assertTrue(hasattr(R, attr), attr)
        self.assertEqual(len(pool()), 6)
        self.assertEqual(len(R.load_non_players()), 2)


class PoolBeforeRegistry(unittest.TestCase):
    def test_pool_players_formerly_registered_resolve(self):
        # Both were "not in pool" registry entries that blocked 144 mentions.
        for name in ("Mac Jones", "Malik Davis"):
            self.assertIn(name, pool_names())
            self.assertEqual(confident(f"I picked up {name} off waivers."), {name})

    def test_registry_cannot_block_a_pool_name_even_if_listed(self):
        with patch.object(R, "NON_PLAYER_NAMES", R.NON_PLAYER_NAMES | {"mac jones"}):
            self.assertEqual(confident("I picked up Mac Jones off waivers."), {"Mac Jones"})

    def test_suffix_compares_exactly(self):
        self.assertIn("marvin harrison sr", R.NON_PLAYER_NAMES)
        self.assertEqual(confident("Marvin Harrison Jr. had a touchdown."), {"Marvin Harrison"})
        self.assertEqual(confident("Marvin Harrison had a touchdown."), {"Marvin Harrison"})
        self.assertEqual(confident("Marvin Harrison Sr. was a great Colt."), set())

    def test_suffix_written_after_a_name_must_agree(self):
        # Anthony Richardson Sr. is the pool's; a "Jr." is somebody else.
        self.assertEqual(confident("Anthony Richardson Jr. was drafted."), set())
        self.assertEqual(confident("Anthony Richardson Sr. starts today."), {"Anthony Richardson Sr."})

    def test_suffix_missing_from_pool_name_accepts_any(self):
        # FantasyPros drops suffixes; people write them anyway.
        self.assertEqual(confident("Kyle Pitts Sr. should have a big year."), {"Kyle Pitts"})

    def test_full_names_glued_to_punctuation(self):
        cases = {"8. (31) Jahmyr Gibbs(Det - RB) 9. (36) A.J. Brown(NE - TE?)": {"Jahmyr Gibbs", "A.J. Brown"},
                 "|RB|[Jahmyr Gibbs]()[]()DETRB|Keeper| |QB|[Joe Burrow]()CINQB|Trade|":
                     {"Joe Burrow", "Jahmyr Gibbs"},
                 "Hampton+Chase Brown or Gibbs would suit my roster.":
                     {"Jahmyr Gibbs", "Chase Brown", "Omarion Hampton"},
                 "Receivers: JSN,Justin Jefferson, Egbuka": {"Jaxon Smith-Njigba", "Justin Jefferson", "Emeka Egbuka"},
                 "I ended up with Keenan Allen…not thrilled": {"Keenan Allen"}}
        for text, want in cases.items():
            self.assertEqual(confident(text) & want, want, text)

    def test_no_not_in_pool_class_left(self):
        reg = json.loads((HERE / R.NON_PLAYERS_FILE).read_text(encoding="utf-8"))
        self.assertFalse([n for n, v in reg.items() if (v or {}).get("role") == "not in pool"])
        roles = {(v or {}).get("role") for v in reg.values()}
        self.assertTrue({"coach", "reporter", "retired"} <= roles)

    def test_registered_people_still_blocked(self):
        for text in ("Andy Reid keeps doing that with his backs.",
                     "ESPN's Adam Schefter reported it.",
                     "Mike McCarthy said the offense is fine."):
            self.assertEqual(confident(text), set(), text)


class Nicknames(unittest.TestCase):
    def test_all_caps_nicknames_at_sentence_start(self):
        cases = {"CMC": "Christian McCaffrey", "JSN": "Jaxon Smith-Njigba",
                 "JT": "Jonathan Taylor", "ETN": "Travis Etienne"}
        for nick, who in cases.items():
            self.assertEqual(confident(f"{nick} is going to smash this week."), {who}, nick)
            self.assertEqual(confident(f"I think {nick} smashes this week."), {who}, nick)

    def test_all_caps_nickname_ignores_system_dictionary(self):
        players, aliases, keys, cap, defaults, firsts = pool()
        for k in ("cmc", "jsn", "jt", "etn"):
            self.assertNotIn(k, cap, k)

    def test_word_nickname_needs_a_capital(self):
        self.assertEqual(confident("Hock is back at practice."), {"T.J. Hockenson"})
        self.assertEqual(confident("he went to hock his watch"), set())


class OtherPeople(unittest.TestCase):
    """People outside the pool, now that the registry no longer lists them."""

    def test_surname_used_as_someone_elses_first_name(self):
        self.assertNotIn("Andy Dalton", confident("My tight end is Dalton Shultz and my QB is Dak."))
        self.assertNotIn("Dillon Gabriel", confident("Ruled out today: DE Gabriel Rubio and two others."))
        # two pool surnames side by side are still both players
        self.assertEqual(confident("Watching the Burrow Chase connection again."),
                         {"Joe Burrow", "Ja'Marr Chase"})

    def test_pop_is_demario_douglas(self):
        self.assertEqual(confident("Pop Douglas plays inside on most snaps."), {"DeMario Douglas"})
        self.assertEqual(confident("I think Pop plays inside again."), {"DeMario Douglas"})
        self.assertNotIn("Isiah Pacheco", confident("I think Pop plays inside again."))

    def test_curated_first_name_running_into_another_surname(self):
        self.assertNotIn("Puka Nacua", confident("I think Puka Jamaar would be a fun hybrid."))
        self.assertIn("Puka Nacua", confident("Would you take Pickens ahead of Puka here?"))

    def test_next_expansion_passes_the_invariants(self):
        # The depth snapshot of 2026-11-29 adds Zay Jones and Zach Ertz; the
        # curated "zay" and the stale "retired" Ertz entry were removed for it.
        import expand_pool as E
        depth = E.ROOT / E.DEPTH_TEMPLATE.format(season=E.pool_season())
        # Fails, never skips: a missing depth snapshot for the current season
        # means the weekly build has not run for it, and expand_pool.py would
        # refuse too. That should be loud.
        self.assertTrue(depth.exists(), f"no depth snapshot {depth} for the current season; "
                                        f"run the weekly build")
        rows = list(csv.DictReader(POOL_CSV.open(encoding="utf-8", newline="")))
        new, _ = E.expand(rows, list(csv.DictReader(depth.open(encoding="utf-8", newline=""))))
        self.assertEqual(R.check_pool_rows(rows + new), [])

    def test_punctuation_between_names_is_a_break(self):
        self.assertIn("George Kittle", confident("Tight ends \u2014 Kittle, Sadiq, LaPorta"))
        self.assertIn("RJ Harvey", confident("sure, Harvey = a pass-catching back"))
        self.assertNotIn("Kyren Williams", confident("He trained with his cousin Kyren Lacey all summer."))

    def test_teammate_evidence_is_same_sentence_only(self):
        text = ("My pick at the turn: Allen. Otherwise it is the "
                "TLaw/Dak/Purdy/Nix group for me.")
        self.assertNotIn("LeQuint Allen", confident(text))


class FirstNames(unittest.TestCase):
    def test_curated_first_names_resolve(self):
        for first, who in R.CURATED_FIRST_NAMES.items():
            if who in pool_names():
                text = f"I think {first.capitalize()} smashes this week."
                self.assertIn(who, confident(text), first)

    def test_uncurated_first_names_are_not_aliases(self):
        players, aliases, *_ = pool()
        # The key may still exist as somebody's surname (the weekly pool
        # refresh adds depth-chart players); no owner may hold it as a given name.
        for first in ("matt", "adam", "mike", "andy", "josh", "dallas", "kc", "tj", "gardner", "ryan"):
            by_given_name = [p.player_name for p in aliases.get(first, ())
                             if R._tok(p.player_name)[:1] == [first]]
            self.assertEqual(by_given_name, [], first)
        self.assertEqual(confident("My theory stands: Matt Nagy ruins every offense."), set())
        self.assertEqual(confident("Dallas cut him yesterday."), set())

    def test_a_surname_that_names_a_club_needs_the_full_name(self):
        """Invented pool, so the rule holds whoever this week's pool contains."""
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        csv_path = tmp / "pool.csv"
        csv_path.write_text(
            "Player,Team,Bye,POS,Average_ADP,Depth,Depth_Rank,Nickname,espn_id\n"
            "Ozzie Dallas,MIN,6,RB70,200.0,RB3,3,,\n"
            "Wendell Houston,HOU,8,WR70,201.0,WR3,3,,\n"
            "Corwin Green,ARI,14,WR71,202.0,WR3,3,,\n"
            "Milo Pemberton,MIN,6,RB71,203.0,RB2,2,,\n", encoding="utf-8")
        try:
            _, aliases, keys, cap, defaults, firsts = R.load_pool(str(csv_path), warn=False)
        finally:
            R.load_pool(warn=False)                  # leave module state as the real pool's

        def sure(text):
            return {m.player.player_name
                    for m in R.scan(text, aliases, keys, cap_required=cap, defaults=defaults,
                                    first_names=firsts)
                    if m.tier not in ("review", "ambiguous", "default")}

        for text in ("Dallas cut him yesterday.",
                     "I think Dallas wins the division.",
                     "Minnesota at Dallas this week, start your RBs.",
                     "The Dallas RB room is a mess.",
                     "Vikings backfield is thin, and Dallas comes to town.",
                     "Houston WR depth is thin and Houston knows it."):
            self.assertEqual(sure(text) - {"Milo Pemberton"}, set(), text)
        self.assertIn("Ozzie Dallas", sure("Ozzie Dallas got the goal-line work. Dallas should start."))
        self.assertIn("Wendell Houston", sure("Wendell Houston ran every route."))
        # half of a two-word city is an ordinary surname
        self.assertIn("Corwin Green", sure("I would start Green at WR this week."))
        self.assertIn("Milo Pemberton", sure("I would start Pemberton at RB this week."))

    def test_a_club_word_shared_by_several_players_still_needs_the_full_name(self):
        """'Washington' has several owners: a position word nearby must not
        pick one of them for a sentence about the Commanders."""
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        csv_path = tmp / "pool.csv"
        csv_path.write_text(
            "Player,Team,Bye,POS,Average_ADP,Depth,Depth_Rank,Nickname,espn_id\n"
            "Ozzie Washington,LV,8,RB70,200.0,RB2,2,,\n"
            "Wendell Washington,DAL,10,WR70,201.0,WR3,3,,\n"
            "Corwin Washington,PIT,5,TE40,202.0,TE2,2,,\n", encoding="utf-8")
        try:
            _, aliases, keys, cap, defaults, firsts = R.load_pool(str(csv_path), warn=False)
        finally:
            R.load_pool(warn=False)

        def sure(text):
            return {m.player.player_name
                    for m in R.scan(text, aliases, keys, cap_required=cap, defaults=defaults,
                                    first_names=firsts)
                    if m.tier not in ("review", "ambiguous", "default")}

        for text in ("Washington RB room is a mess.",
                     "Start your RBs against Washington this week.",
                     "Washington WR depth is thin."):
            self.assertEqual(sure(text), set(), text)
        self.assertIn("Ozzie Washington",
                      sure("Ozzie Washington got the goal-line work. Washington should start him."))

    def test_curated_list_is_small_and_unique(self):
        self.assertLessEqual(len(R.CURATED_FIRST_NAMES), 40)
        self.assertEqual(len(set(R.CURATED_FIRST_NAMES.values())), len(R.CURATED_FIRST_NAMES))


class Titles(unittest.TestCase):
    """The review's wrong title hits (research titles, 2026)."""
    # Each case is written for the test, with the feature of a real 2026
    # title that the old resolver got wrong (or right).
    WRONG = [
        ("Week 9 Quick Notes for All 32 Teams -- Waddle Rising, Pickens Steady", "Erick All Jr."),
        ("Week 3 Matchup Grades. Takeaways for All Games.", "Erick All Jr."),
        ("Post Game Thread: Green Bay Packers @ Chicago Bears", "Taylen Green"),
        ("Matchup Board: Green Bay has easy QB and WR matchups this week", "Taylen Green"),
        ("The Green Bay Packers ran for 40 yards against the Rams on Sunday.", "Taylen Green"),
        ("Shipley expected to lead the backfield when the Eagles face the Jaguars in London.",
         "Drake London"),
        ("Bryce Young joins a list of Hall of Famers with a rare passing feat", "Breece Hall"),
        ("TreVeyon Henderson update: Likely to play Sunday", "Isaiah Likely"),
        ("IDP risers: T.J. Watt and Aidan Hutchinson", "T.J. Hockenson"),
        ("Sideline reporter Tracy Wolfson: Lamar Jackson will play Sunday", "Tyrone Tracy"),
        ("McCarthy: Skowronek (leg) out for Week 6", "J.J. McCarthy"),
        ("McCarthy plans to keep giving Jaylen Warren the ball", "J.J. McCarthy"),
        ("Falcons CB C.J. Henderson out for Week 6 vs. Bears.", "TreVeyon Henderson"),
        ("Lions activate S Brian Branch, and Branch will debut this week.", "Zachariah Branch"),
        ("Rams LT Alaric Jackson suspended two games. LA will be without Jackson on Sunday.",
         "Lamar Jackson"),
        ("[Schultz] Cardinals sign WR Zay Jones. Jones played in Arizona before.", "Charlie Jones"),
        ("Coach Hot Seat Index - Ryans' Seat Gets Warmer After Texans Lose Again", "Ryan Flournoy"),
        ("Steelers WR DK Metcalf on facing Colts CB Sauce Gardner: no worries", "Gardner Minshew II"),
        ("[Schultz] Cardinals sign WR Zay Jones.", "Dalton Schultz"),
    ]
    RIGHT = [
        ("Week 9 Quick Notes for All 32 Teams -- Waddle Rising, Pickens Steady", "George Pickens"),
        ("[Kaye] Metchie moves up the returner depth chart", "John Metchie III"),
        ("Anyone buying low on Hurts?", "Jalen Hurts"),
        ("Rapoport: Lamar (ankle) could return Week 6", "Lamar Jackson"),
        ("Henderson (ankle) out vs. Raiders", "TreVeyon Henderson"),
        ("Stat of the day: Dart, Nabers and Skattebo have barely shared the field", "Cam Skattebo"),
        ("Bengals still splitting touches between Perine, Chase Brown", "Samaje Perine"),
        ("Coordinator On Jamo's Usage This Season", "Jameson Williams"),
        ("Minter: Jackson (ankle) is improving", "Lamar Jackson"),
        ("FAAB Week 5: Real Price Data for Coleman, Shipley, and Others", "Will Shipley"),
        ("Bengals OC Dan Pitcher on the split between [Perine] and Chase Brown", "Samaje Perine"),
        ("Trade Value Chart - The Gibbs Index of Fantasy Value - Week 7", "Jahmyr Gibbs"),
    ]

    def test_given_name_is_not_fuzzed_onto_a_generated_form(self):
        t = "Where does Jalen rank? Comparing the Eagles\u2019 Jalen Hurts with his peers."
        self.assertEqual(confident(t, t), {"Jalen Hurts"})

    def test_wrong_title_hits_are_gone(self):
        for title, who in self.WRONG:
            self.assertNotIn(who, confident(title, title), title)

    def test_right_title_hits_survive(self):
        for title, who in self.RIGHT:
            self.assertIn(who, confident(title, title), title)

    def test_explicit_title_flag_without_thread_title(self):
        t = "Week 3 Matchup Grades. Takeaways for All Games."
        self.assertNotIn("Erick All Jr.", confident(t, is_title=True))
        self.assertEqual(confident("Mac Jones named the starter", is_title=True), {"Mac Jones"})

    def test_comment_rules_unchanged_by_title_rule(self):
        # In an ordinary sentence a capital mid-sentence still means a name.
        self.assertEqual(confident("I think Hall finishes as an RB1 this year."), {"Breece Hall"})
        self.assertEqual(confident("I would start London over Pickens.", "Week 9 start/sit"),
                         {"Drake London", "George Pickens"})


class SharedSurnames(unittest.TestCase):
    def test_no_draft_cost_tie_break(self):
        [m] = [m for m in scan("I think Brown keeps the lead role this week.") if m.alias == "brown"]
        self.assertEqual(m.tier, "ambiguous")
        self.assertGreater(len(m.candidates), 1)
        src = (HERE / "resolve_names.py").read_text(encoding="utf-8")
        self.assertNotIn('tier = "presumptive"', src)

    def test_previously_presumptive_now_ambiguous(self):
        for text, alias in (("Goff and Willis were my final two picks.", "willis"),
                            ("Higgins at WR14 is too low.", "higgins")):
            ms = [m for m in scan(text) if m.alias == alias]
            self.assertTrue(ms, text)
            self.assertNotEqual(ms[0].tier, "presumptive")

    def test_team_context_settles(self):
        [m] = [m for m in scan("The Bengals said Brown keeps the lead role.") if m.alias == "brown"]
        self.assertEqual((m.player.player_name, m.tier), ("Chase Brown", "context"))

    def test_teammate_settles(self):
        [m] = [m for m in scan("Touch share between Perine and Brown will be assessed.")
               if m.alias == "brown"]
        self.assertEqual((m.player.player_name, m.tier), ("Chase Brown", "context"))

    def test_full_name_elsewhere_settles(self):
        ms = [m for m in scan("Chase Brown looked great. Brown had 20 carries.") if m.alias == "brown"]
        self.assertEqual([(m.player.player_name, m.tier) for m in ms], [("Chase Brown", "context")])


class Invariants(unittest.TestCase):
    """Run over the whole current pool; see R.pool_invariant_violations."""

    @classmethod
    def setUpClass(cls):
        cls.problems = R.pool_invariant_violations(pool()[0])

    def _of(self, prefix):
        return [p for p in self.problems if p.startswith(prefix)]

    def test_every_full_name_resolves_to_its_owner(self):
        self.assertEqual(self._of("full name"), [])
        self.assertEqual(self._of("duplicate"), [])

    def test_every_nickname_resolves(self):
        self.assertEqual(self._of("nickname"), [])

    def test_no_registry_entry_is_a_pool_name(self):
        self.assertEqual(self._of("non_players.json"), [])

    def test_curated_first_names_are_unique(self):
        self.assertEqual(self._of("curated"), [])

    def test_nothing_else(self):
        self.assertEqual(self.problems, [])

    def test_checker_catches_a_broken_pool(self):
        rows = list(csv.DictReader(POOL_CSV.open(encoding="utf-8", newline="")))
        bad = [dict(r) for r in rows]
        dup = dict(bad[0])
        bad.append(dup)                                     # duplicate full name
        bad.append(dict(bad[1], Player="Andy Reid", Nickname=""))  # a registered coach
        problems = R.check_pool_rows(bad)
        self.assertTrue(any(p.startswith("duplicate") for p in problems), problems)
        self.assertTrue(any("andy reid" in p for p in problems), problems)


class PoolProvenance(unittest.TestCase):
    """The pool records the season and export it was built from
    (combined_with_depth.meta.json, written by build_pool.py). Writers refuse a
    pool built for another season; the resolver warns. Season is set to 2027
    throughout, with a 2026 pool on disk."""

    def setUp(self):
        import build_pool as B
        import expand_pool as E
        self.B, self.E = B, E
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        (self.tmp / "data" / "ranks").mkdir(parents=True)
        (self.tmp / "data" / "weekly").mkdir(parents=True)
        self.here = self.tmp / "engine" / "reddit-scraper"
        self.here.mkdir(parents=True)
        self.pool = self.here / "pool.csv"
        self.meta = self.here / "pool.meta.json"
        shutil.copy(POOL_CSV, self.pool)
        self.meta.write_text(json.dumps({"season": 2026, "source": "FantasyPros_2026_Overall_ADP_Rankings.csv"}))
        self.sources = self.tmp / "data" / "ranks" / "SOURCES.json"
        self.sources.write_text(json.dumps({"season": 2027, "fetched_at": "2027-08-20T00:00:00+00:00"}))
        self._depth(2026, "Example Lastyear")

    def _depth(self, season, name):
        path = self.tmp / "data" / "weekly" / f"depth_{season}.csv"
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["player_name", "team", "pos_abb", "pos_rank", "espn_id"])
            w.writeheader()
            w.writerow({"player_name": name, "team": "JAX", "pos_abb": "WR", "pos_rank": "6", "espn_id": "9"})

    def _export(self, season, n=60):
        """A season's FantasyPros export: the first n rows of the real 2026 one."""
        src = (HERE / "FantasyPros_2026_Overall_ADP_Rankings.csv").read_text(encoding="utf-8").splitlines()
        path = self.here / f"FantasyPros_{season}_Overall_ADP_Rankings.csv"
        path.write_text("\n".join(src[:n + 1]) + "\n", encoding="utf-8")
        return path

    def _patches(self):
        E, B = self.E, self.B
        return [patch.object(E, "ROOT", self.tmp), patch.object(E, "HERE", self.here),
                patch.object(E, "SOURCES", self.sources), patch.object(E, "POOL", self.pool),
                patch.object(E, "META", self.meta), patch.object(E, "DEPTH", None),
                patch.object(B, "HERE", self.here), patch.object(B, "POOL", self.pool),
                patch.object(B, "META", self.meta), patch.object(R, "SOURCES", self.sources)]

    def _run(self, main, argv=()):
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.ExitStack() as st:
            for p in self._patches():
                st.enter_context(p)
            st.enter_context(contextlib.redirect_stdout(out))
            code = main(list(argv))
        return code, out.getvalue()

    def test_season_comes_from_sources_json(self):
        self.assertEqual(self.E.pool_season(self.sources), 2027)
        self.sources.write_text(json.dumps({"fetched_at": "2027-08-20T00:00:00+00:00"}))
        self.assertEqual(self.E.pool_season(self.sources), 2027)
        self.sources.write_text("{}")
        with self.assertRaises(SystemExit):
            self.E.pool_season(self.sources)

    def test_expand_refuses_last_seasons_depth_chart(self):
        before = self.pool.read_bytes()
        with self.assertRaises(SystemExit) as cm:
            self._run(self.E.main)
        self.assertIn("depth_2027.csv", str(cm.exception))
        self.assertEqual(self.pool.read_bytes(), before)

    def test_expand_refuses_a_2026_pool_even_with_a_2027_export_on_disk(self):
        # The old check only asked whether FantasyPros_2027 existed, then
        # expanded the 2026 pool and called the result a 2027 pool.
        self._depth(2027, "Example Newyear")
        self._export(2027)
        before = self.pool.read_bytes()
        with self.assertRaises(SystemExit) as cm:
            self._run(self.E.main)
        self.assertIn("was built for 2026", str(cm.exception))
        self.assertIn("build_pool.py --season 2027", str(cm.exception))
        self.assertEqual(self.pool.read_bytes(), before)

    def test_build_then_expand_2027(self):
        self._depth(2027, "Example Newyear")
        self._export(2027)
        code, out = self._run(self.B.main)
        self.assertEqual(code, 0)
        meta = json.loads(self.meta.read_text())
        self.assertEqual((meta["season"], meta["source"], meta["rows"]),
                         (2027, "FantasyPros_2027_Overall_ADP_Rankings.csv", 60))
        self.assertTrue(meta["built_at"].startswith(("2026", "2027", "20")))
        rows = list(csv.DictReader(self.pool.open(encoding="utf-8")))
        self.assertEqual(len(rows), 60)
        # nicknames carried over from the previous pool
        self.assertEqual(next(r for r in rows if r["Player"] == "Christian McCaffrey")["Nickname"], "CMC")
        code, out = self._run(self.E.main)
        self.assertEqual(code, 0)
        self.assertIn("season 2027: depth depth_2027.csv, pool built for 2027 from "
                      "FantasyPros_2027_Overall_ADP_Rankings.csv", out)
        rows = {r["Player"]: r for r in csv.DictReader(self.pool.open(encoding="utf-8"))}
        self.assertIn("Example Newyear", rows)
        self.assertNotIn("Example Lastyear", rows)
        self.assertEqual(rows["Example Newyear"]["Team"], "JAC")       # ESPN's JAX normalised

    def test_build_refuses_without_the_seasons_export(self):
        with self.assertRaises(SystemExit) as cm:
            self._run(self.B.main)
        self.assertIn("FantasyPros_2027", str(cm.exception))

    def test_refresh_refuses_a_2026_pool_before_fetching(self):
        import refresh_pool as F
        self._export(2027)
        with contextlib_patches(self._patches()), \
                patch.object(F, "POOL", self.pool), patch.object(F, "fetch") as fetch:
            with self.assertRaises(SystemExit) as cm:
                F.main([])
        self.assertIn("was built for 2026", str(cm.exception))
        fetch.assert_not_called()

    def test_resolver_warns_on_a_stale_pool(self):
        import contextlib
        import io
        err = io.StringIO()
        with patch.object(R, "SOURCES", self.sources), patch.object(R, "POOL_META", self.meta), \
                contextlib.redirect_stderr(err):
            st = R.pool_status()
            R.load_pool()
        self.assertTrue(st["stale"])
        self.assertIn("built for 2026", st["message"])
        self.assertIn("WARNING resolve_names", err.getvalue())
        self.assertTrue(R.POOL_STATUS["stale"])
        R.load_pool(warn=False)                      # leave module state as the real pool's
        self.assertFalse(R.pool_status()["stale"])

    def test_clock_season_matches_gems(self):
        import datetime
        for d, want in ((datetime.date(2027, 2, 28), 2026), (datetime.date(2027, 3, 1), 2027),
                        (datetime.date(2026, 11, 30), 2026)):
            self.assertEqual(R.clock_season(d), want, d)

    def test_three_seasons_compared_with_a_faked_clock(self):
        import datetime
        sources26 = self.tmp / "data" / "ranks" / "S26.json"
        sources26.write_text(json.dumps({"season": 2026}))
        # Nov 2026: pool, SOURCES and clock agree -> no warning
        st = R.pool_status(meta=self.meta, sources=sources26, today=datetime.date(2026, 11, 30))
        self.assertFalse(st["warning"])
        self.assertEqual(st["message"], "")
        # April 2027, SOURCES.json still on 2026 (the spring lag): a warning,
        # not stale for the writers, and it names all three seasons
        st = R.pool_status(meta=self.meta, sources=sources26, today=datetime.date(2027, 4, 1))
        self.assertTrue(st["warning"])
        self.assertTrue(st["mismatch"])
        self.assertFalse(st["stale"])
        self.assertEqual((st["pool_season"], st["sources_season"], st["clock_season"]), (2026, 2026, 2027))
        for part in ("pool built for 2026", "SOURCES.json says 2026", "clock says 2027"):
            self.assertIn(part, st["message"])
        # August 2027, SOURCES.json moved on, pool did not: stale and loud
        st = R.pool_status(meta=self.meta, sources=self.sources, today=datetime.date(2027, 8, 20))
        self.assertTrue(st["stale"] and st["warning"])
        self.assertIn("SOURCES.json says 2027", st["message"])

    def test_load_pool_warns_on_a_clock_mismatch(self):
        import contextlib
        import datetime
        import io
        err = io.StringIO()
        with patch.object(R, "clock_season", return_value=2027), contextlib.redirect_stderr(err):
            R.load_pool()
        self.assertIn("SEASON MISMATCH", err.getvalue())
        self.assertIn("clock says 2027", R.POOL_STATUS["message"])
        R.load_pool(warn=False)
        self.assertFalse(R.pool_status(today=datetime.date(2026, 11, 30))["warning"])

    def test_current_pool_records_its_provenance(self):
        meta = R.read_pool_meta()
        self.assertEqual(meta.get("season"), 2026)
        self.assertEqual(meta.get("source"), "FantasyPros_2026_Overall_ADP_Rankings.csv")

    def test_build_pool_parses_the_2026_export_like_the_old_builder(self):
        rows = {r["Player"]: r for r in self.B.parse_export(HERE / "FantasyPros_2026_Overall_ADP_Rankings.csv")}
        self.assertEqual(len(rows), 337)
        cur = {r["Player"]: r for r in csv.DictReader(POOL_CSV.open(encoding="utf-8"))}
        for name, r in rows.items():
            self.assertIn(name, cur)
            self.assertEqual(float(r["Average_ADP"]), float(cur[name]["Average_ADP"]), name)
            self.assertEqual((r["POS"], r["Depth"]), (cur[name]["POS"], cur[name]["Depth"]), name)

    def test_no_literal_season_in_pool_code_paths(self):
        import re
        for name in ("expand_pool.py", "refresh_pool.py", "resolve_names.py", "build_pool.py"):
            for n, line in enumerate((HERE / name).read_text(encoding="utf-8").splitlines(), 1):
                code = line.split("#")[0]
                if re.search(r"""["'/_]20\d\d[_.]""", code):
                    self.fail(f"{name}:{n} names a season literally: {line.strip()}")


def contextlib_patches(patches):
    import contextlib
    st = contextlib.ExitStack()
    for p in patches:
        st.enter_context(p)
    return st


class RefreshScriptsFailLoudly(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.pool = self.tmp / "pool.csv"
        shutil.copy(POOL_CSV, self.pool)
        # Season files are SeasonFiles' business; pin them so these tests do
        # not depend on which season data/ranks/SOURCES.json names.
        import expand_pool as E
        for p in (patch.object(E, "pool_season", return_value=2026),
                  patch.object(E, "season_inputs",
                               side_effect=lambda season, need_depth=True: (
                                   self.pool, {"season": 2026, "source": "test"}))):
            p.start()
            self.addCleanup(p.stop)

    def _depth(self, rows):
        path = self.tmp / "depth.csv"
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["player_name", "team", "pos_abb", "pos_rank", "espn_id"])
            w.writeheader()
            w.writerows(rows)
        return path

    def test_expand_pool_refuses_a_violating_pool(self):
        import expand_pool as E
        before = self.pool.read_bytes()
        depth = self._depth([{"player_name": "Andy Reid", "team": "KC", "pos_abb": "QB",
                              "pos_rank": "9", "espn_id": "1"}])
        with patch.object(E, "POOL", self.pool), patch.object(E, "DEPTH", depth):
            with self.assertRaises(SystemExit) as cm:
                E.main([])
        self.assertNotEqual(cm.exception.code, 0)
        self.assertEqual(self.pool.read_bytes(), before)

    def test_expand_pool_writes_a_clean_addition(self):
        import expand_pool as E
        depth = self._depth([{"player_name": "Example Zzyzxian", "team": "KC", "pos_abb": "WR",
                              "pos_rank": "6", "espn_id": "2"}])
        with patch.object(E, "POOL", self.pool), patch.object(E, "DEPTH", depth):
            self.assertEqual(E.main([]), 0)
        self.assertIn("Example Zzyzxian", self.pool.read_text(encoding="utf-8"))

    def test_refresh_pool_refuses_a_violating_pool(self):
        import refresh_pool as F
        rows = list(csv.DictReader(self.pool.open(encoding="utf-8", newline="")))
        rows.append(dict(rows[0]))                           # duplicate name already in the file
        with self.pool.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        before = self.pool.read_bytes()
        live = {"1": {"full_name": rows[1]["Player"], "position": rows[1]["POS"][:2],
                      "team": "MIA" if rows[1]["Team"] != "MIA" else "KC"}}
        with patch.object(F, "POOL", self.pool), patch.object(F, "fetch", return_value=live):
            with self.assertRaises(SystemExit) as cm:
                F.main([])
        self.assertNotEqual(cm.exception.code, 0)
        self.assertEqual(self.pool.read_bytes(), before)

    def test_refresh_pool_writes_a_team_change(self):
        import refresh_pool as F
        rows = list(csv.DictReader(self.pool.open(encoding="utf-8", newline="")))
        target = next(r for r in rows if r["Player"] == "George Pickens")
        # Sleeper spells Jacksonville JAX; the pool must get JAC and JAC's bye.
        live = {"1": {"full_name": "George Pickens", "position": target["POS"][:2], "team": "JAX"}}
        with patch.object(F, "POOL", self.pool), patch.object(F, "fetch", return_value=live), \
                patch.object(F, "refresh_nfl_names") as names:
            F.main([])
        names.assert_called_once()                   # the list of other players follows the pool
        after = {r["Player"]: r for r in csv.DictReader(self.pool.open(encoding="utf-8"))}
        self.assertEqual(after["George Pickens"]["Team"], "JAC")
        jac_bye = next(r["Bye"] for r in after.values() if r["Team"] == "JAC" and r["Bye"])
        self.assertEqual(after["George Pickens"]["Bye"], jac_bye)


class NonPlayerConflict(unittest.TestCase):
    """non_player_conflict(name): the check report_non_player calls."""

    def test_suffix_aware(self):
        self.assertIsNone(R.non_player_conflict("Marvin Harrison Sr."))
        self.assertIn("Marvin Harrison", R.non_player_conflict("Marvin Harrison"))
        self.assertIn("Marvin Harrison", R.non_player_conflict("Marvin Harrison Jr."))

    def test_depth_chart_suffix_decides(self):
        # Aaron Jones is "Aaron Jones Sr." on the depth chart: registering
        # that name would shadow the pool player.
        self.assertIsNotNone(R.non_player_conflict("Aaron Jones Sr."))
        self.assertIsNotNone(R.non_player_conflict("Kenneth Walker III"))

    def test_people_who_are_not_players_pass(self):
        for name in ("Andy Reid", "Adam Schefter", "Some Newbeatwriter"):
            self.assertIsNone(R.non_player_conflict(name), name)

    def test_refusals(self):
        self.assertIn("single token", R.non_player_conflict("Allen"))
        self.assertIn("pool player", R.non_player_conflict("mac   jones"))
        # an active player outside the pool is not a non-player either
        depth = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, depth)
        f = depth / "d.csv"
        f.write_text("player_name,team\nExample Backup,KC\n")
        self.assertIn("depth chart", R.non_player_conflict("Example Backup", depth=f))

    def test_unknown_suffix_is_refused(self):
        players = [R.PoolPlayer("Example Person", "KC", "WR1", 50.0, "WR1", "")]
        empty = pathlib.Path(tempfile.mkdtemp()) / "none.csv"
        self.assertIn("cannot be told apart",
                      R.non_player_conflict("Example Person Sr.", players=players, depth=empty))


class WordList(unittest.TestCase):
    """The resolver reads its English word list from the repo only."""

    def test_vendored_and_documented(self):
        self.assertTrue(R.WORDLIST.exists())
        src = (R.WORDLIST.parent / "SOURCE.txt").read_text(encoding="utf-8")
        self.assertIn("public domain", src.lower())
        words = R.load_dict_words()
        self.assertGreater(len(words), 400_000)
        for w in ("got", "herbert", "maybe", "hock", "index"):
            self.assertIn(w, words, w)
        self.assertEqual(words, R.DICT_WORDS)

    def test_same_result_with_no_system_dictionary(self):
        import builtins
        real_open = builtins.open

        def no_system_dict(path, *a, **k):
            if str(path).startswith(("/usr/share/dict", "/usr/dict")):
                raise OSError("no system dictionary on this host")
            return real_open(path, *a, **k)
        with patch("builtins.open", no_system_dict):
            words = R.load_dict_words()
        self.assertEqual(words, R.DICT_WORDS)
        src = (HERE / "resolve_names.py").read_text(encoding="utf-8")
        code = "\n".join(line.split("#")[0] for line in src.splitlines())
        self.assertNotIn("/usr/share/dict/words\"", code)

    def test_missing_vendored_file_is_an_error(self):
        with self.assertRaises(OSError):
            R.load_dict_words(pathlib.Path(tempfile.gettempdir()) / "no-such-wordlist.txt.gz")


class TeamCodes(unittest.TestCase):
    def test_normalize(self):
        cases = {"JAX": "JAC", "JAC": "JAC", "jax": "JAC", "LA": "LAR", "LAR": "LAR",
                 "LAC": "LAC", "WSH": "WAS", "WAS": "WAS", "LV": "LV", "LVR": "LV",
                 "OAK": "LV", "SD": "LAC", "STL": "LAR", "SFO": "SF", "TAM": "TB",
                 "NOR": "NO", "KAN": "KC", "GNB": "GB", "NWE": "NE", "ARZ": "ARI",
                 "BLT": "BAL", "CLV": "CLE", "HST": "HOU", "KC": "KC",
                 "Jaguars": "JAC", "jags": "JAC", "Niners": "SF", "49ers": "SF",
                 "Los Angeles Rams": "LAR", " las vegas  raiders ": "LV", "Commanders": "WAS"}
        for code, want in cases.items():
            self.assertEqual(R.normalize_team(code), want, code)
        for junk in ("", None, "nan", "FA", "XYZ", "Los Angeles", "green", "N/A"):
            self.assertIsNone(R.normalize_team(junk), junk)

    def test_every_canonical_code_is_stable(self):
        for code in R.TEAM_WORDS:
            self.assertEqual(R.normalize_team(code), code)
            self.assertEqual(R.normalize_team(R.normalize_team(code.lower())), code)

    def test_team_spellings_as_sentence_context(self):
        # each spelling places a shared surname on the right club
        cases = [("JAX", "allen", "LeQuint Allen"), ("JAC", "allen", "LeQuint Allen"),
                 ("WSH", "mccaffrey", "Luke McCaffrey"), ("WAS", "mccaffrey", "Luke McCaffrey"),
                 ("LVR", "thomas", "Ian Thomas"), ("LV", "thomas", "Ian Thomas"),
                 ("LA", "allen", "Davis Allen"), ("LAR", "allen", "Davis Allen"),
                 ("LA", "mitchell", "Keaton Mitchell"), ("LAC", "mitchell", "Keaton Mitchell")]
        for code, alias, who in cases:
            text = f"{code} update: {alias.capitalize()} is expected to start."
            [m] = [m for m in scan(text) if m.alias == alias]
            self.assertEqual((m.player.player_name, m.tier), (who, "context"), text)

    def test_jax_allen_is_not_josh_allen(self):
        [m] = [m for m in scan("JAX lost again and Allen fumbled twice.") if m.alias == "allen"]
        self.assertEqual((m.player.player_name, m.tier), ("LeQuint Allen", "context"))

    def test_la_never_separates_a_ram_from_a_charger(self):
        players = [R.PoolPlayer("Alpha Zorblatt", "LAR", "WR1", 50.0, "WR1", ""),
                   R.PoolPlayer("Beta Zorblatt", "LAC", "WR2", 60.0, "WR2", ""),
                   R.PoolPlayer("Gamma Zorblatt", "KC", "WR3", 70.0, "WR3", "")]
        aliases, keys, cap, defaults, firsts = R.build_tables(players)

        def tier(text):
            [m] = [m for m in R.scan(text, aliases, keys, cap_required=cap, defaults=defaults,
                                     first_names=firsts) if m.alias == "zorblatt"]
            return m.player.player_name, m.tier, {c.player_name for c in m.candidates}
        name, t, cands = tier("LA update: Zorblatt is expected to start.")
        self.assertEqual(t, "ambiguous")
        self.assertEqual(tier("LAC update: Zorblatt is expected to start.")[:2],
                         ("Beta Zorblatt", "context"))
        self.assertEqual(tier("LAR update: Zorblatt is expected to start.")[:2],
                         ("Alpha Zorblatt", "context"))

    def test_every_pool_team_is_in_the_team_table(self):
        teams = {str(p.team_name).strip() for p in pool()[0]} - {"", "nan"}
        self.assertEqual(teams - set(R.TEAM_WORDS), set())
        rows = list(csv.DictReader(POOL_CSV.open(encoding="utf-8")))
        self.assertFalse([r["Player"] for r in rows if r["Team"] and not r["Bye"].strip()])

    def test_invariant_catches_an_espn_code(self):
        rows = list(csv.DictReader(POOL_CSV.open(encoding="utf-8", newline="")))
        rows[0] = dict(rows[0], Team="JAX")
        self.assertTrue(any(p.startswith("team code 'JAX'") for p in R.check_pool_rows(rows)))

    def test_jaguars_receiver_resolves(self):
        [m] = [m for m in scan("Jaguars WR Williams had eight targets.") if m.alias == "williams"]
        self.assertEqual((m.player.player_name, m.tier), ("CJ Williams", "context"))


class NameForms(unittest.TestCase):
    """Edge cases the verifier reproduced, and the battery's guard."""

    def test_full_name_match_is_suffix_aware(self):
        text = "Marvin Harrison Sr. was a Colts great. Harrison caught 143 balls one year."
        self.assertNotIn("Marvin Harrison", confident(text))
        self.assertIn("Marvin Harrison",
                      confident("Marvin Harrison Jr. scored. Harrison is the WR1 now."))

    def test_full_name_context_is_token_bounded(self):
        # "chase brown" is a substring of "chase browning"; it is not his name.
        [m] = [m for m in scan("Chase Browning is out. Brown had a big day.") if m.alias == "brown"]
        self.assertEqual(m.tier, "ambiguous")

    def test_full_name_match_is_token_bounded(self):
        players = pool()[0]
        cook = next(p for p in players if p.player_name == "James Cook")
        self.assertFalse(R._full_name_in(cook, " james cooks "))
        self.assertTrue(R._full_name_in(cook, " love james cook here "))

    def test_spaced_initials(self):
        self.assertEqual(confident("A. J. Brown had a big game."), {"A.J. Brown"})
        self.assertEqual(confident("T. J. Hockenson is back."), {"T.J. Hockenson"})

    def test_particle_surname(self):
        self.assertEqual(confident("I like St. Brown this week."), {"Amon-Ra St. Brown"})

    def test_wrong_numeral_is_a_typo_not_another_person(self):
        self.assertEqual(confident("Kenneth Walker IV had 20 carries."), {"Kenneth Walker"})

    def test_suffix_with_possessive_picks_the_suffixed_player(self):
        self.assertEqual(confident("Walker III's carries went up."), {"Kenneth Walker"})

    def test_hyphen_as_space_and_case(self):
        self.assertEqual(confident("I like Jaxon Smith Njigba this week."), {"Jaxon Smith-Njigba"})
        self.assertEqual(confident("i like josh allen this week"), {"Josh Allen"})
        self.assertEqual(confident("I LIKE JOSH ALLEN THIS WEEK"), {"Josh Allen"})

    def test_battery_floor(self):
        """Every generated form of every pool name; floors set from the
        2026-11-30 run (testdata/resolver/RESULTS.md)."""
        import name_battery
        counts = name_battery.run(*pool())
        for form, (ok, total) in counts.items():
            self.assertGreaterEqual(ok / total, name_battery.FLOOR[form], f"{form}: {ok}/{total}")


class MutationGuards(unittest.TestCase):
    """Rules no other test would notice losing."""

    def _sentences(self, text):
        out = []
        for sent in R.SENT_SPLIT.split(text):
            spans = R.tokenize_spans(sent)
            out.append((sent, [w for w, _ in spans], [s for _, s in spans],
                        [R._strip(w) for w, _ in spans]))
        return out

    def test_prepass_lets_the_pool_win(self):
        players, aliases, keys, cap, defaults, firsts = pool()
        with patch.object(R, "NON_PLAYER_NAMES", R.NON_PLAYER_NAMES | {"mac jones"}):
            other, _ = R._other_people(self._sentences("Mac Jones started. Jones was sharp."),
                                       aliases, firsts, cap)
        self.assertNotIn("jones", other)
        other, _ = R._other_people(self._sentences("Andy Reid spoke. Reid was upbeat."),
                                   aliases, firsts, cap)
        self.assertIn("reid", other)

    def test_curated_duplicate_is_a_violation(self):
        with patch.dict(R.CURATED_FIRST_NAMES, {"jalen": "Jalen Hurts"}):
            problems = R.pool_invariant_violations(pool()[0])
        self.assertTrue(any(p.startswith("curated first name 'jalen'") for p in problems), problems)

    def test_curated_english_first_names_need_a_capital(self):
        players, aliases, keys, cap, defaults, firsts = pool()
        for k in ("rome", "baker", "tee", "woody", "parker"):
            self.assertEqual(cap.get(k), "cap", k)
        self.assertEqual(confident("we got a tee time and a baker came along"), set())
        gated = [m for m in scan("we got a tee time", keep_rejected=True) if m.alias == "tee"]
        self.assertEqual([m.tier for m in gated], ["gated"])


if __name__ == "__main__":
    unittest.main()
