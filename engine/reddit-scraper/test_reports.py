"""reports.py: which titles are reports, whose they are, and what they say.
Every title is invented (no Reddit text is committed); player names are real."""
import unittest

import reports as R

NAMES = ["Josh Downs", "Alec Pierce", "Tyler Warren", "Ashton Jeanty", "Mike Washington", "Baker Mayfield", "Jordyn Tyson",
         "Christian McCaffrey", "Josh Jacobs", "Dalton Schultz", "Keenan Allen", "Tucker Kraft", "Kirk Cousins",
         "Zach Charbonnet", "Mike Evans", "Rico Dowdle", "Michael Wilson", "Chris Bell", "Jayden Higgins"]
SEP, AUG = 1788300000, 1787500000


def names_in(text):
    return {n for n in NAMES if n in text or n.split()[-1] in text.replace("'", " ").split()}


def one(title, ts=SEP, **post):
    return {r["player"]: r for r in R.parse({"id": "x1", "title": title, "created_utc": ts, **post}, names_in)}


class Kept(unittest.TestCase):
    def check(self, title, name, kind, body="", detail="", source=None, **post):
        got = one(title, **post)
        self.assertIn(name, got, title)
        self.assertEqual((got[name]["kind"], got[name]["body"], got[name]["detail"]), (kind, body, detail), title)
        if source is not None:
            self.assertEqual(got[name]["source"], source)

    def test_lists_and_long_absences(self):
        self.check("Jordyn Tyson (hamstring) goes on IR and will miss at least 4 games", "Jordyn Tyson", "out", "hamstring", "at least 4 games")
        self.check("Club will send Josh Downs to season-ending IR", "Josh Downs", "out", detail="season-ending")
        self.check("[Reporter Name] Jayden Higgins has a torn ACL, sources say", "Jayden Higgins", "out", "acl", "season-ending", "Reporter Name")
        self.check("NFL puts Josh Jacobs on the exempt list. Per Jane Doe", "Josh Jacobs", "out", source="Jane Doe")
        self.check("Zach Charbonnet to open the year on PUP", "Zach Charbonnet", "out")

    def test_activation_is_good_news_even_when_it_names_the_list(self):
        self.check("Team site: we have activated Chris Bell from the NFI list today", "Chris Bell", "back")

    def test_practice(self):
        self.check("Mike Evans (abductor) back at practice Wednesday", "Mike Evans", "back", "abductor")
        self.check("Ashton Jeanty was NOT seen taking part in practice, per @beat.writer", "Ashton Jeanty", "hurt", source="beat.writer")
        self.check("Tucker Kraft (knee) will be on a snap count until October", "Tucker Kraft", "hurt", "knee")
        self.check("Josh Downs is being held out of practice this week", "Josh Downs", "hurt")

    def test_a_not_is_never_lost(self):
        for title in ("Josh Downs is not expected to play @ Texans", "Josh Downs isn't expected to play", "Josh Downs isn’t likely to return this week",
                      "Josh Downs unlikely to play Sunday", "Josh Downs not yet cleared to return", "Josh Downs will not play Sunday",
                      "Josh Downs won't return today", "Josh Downs was not cleared to practice", "Josh Downs not ready to return to practice"):
            with self.subTest(title=title):
                self.assertIn(one(title)["Josh Downs"]["kind"], ("out", "hurt"))

    def test_running_back_is_not_a_back_injury(self):
        self.check("Raiders running back Ashton Jeanty injured today", "Ashton Jeanty", "hurt")
        self.check("Ashton Jeanty (back) injured today", "Ashton Jeanty", "hurt", "back")

    def test_a_list_shares_its_fact_and_each_keeps_his_own_injury(self):
        got = one("Josh Downs (calf), Alec Pierce (heel), and Tyler Warren (groin) all returned to the field. Per Jane Doe")
        self.assertEqual({n: (r["kind"], r["body"]) for n, r in got.items()},
                         {"Josh Downs": ("back", "calf"), "Alec Pierce": ("back", "heel"), "Tyler Warren": ("back", "groin")})

    def test_a_linked_site_is_a_source_and_a_reddit_link_is_not(self):
        self.check("Josh Downs ruled out", "Josh Downs", "out", source="wirewriter", url="https://bsky.app/profile/wirewriter.bsky.social/post/1")
        self.check("Josh Downs ruled out", "Josh Downs", "out", source="", url="https://v.redd.it/abc")

    def test_named_reporter_on_a_depth_chart_spot(self):
        self.check("[Jane Doe] Kirk Cousins has been named the starting QB", "Kirk Cousins", "role")


    def test_the_job_in_the_words_reporters_use(self):
        """From the 2026 case files: each of these kinds of title had made no line."""
        for title in ("[Jane Doe] The club still sees Rico Dowdle as a workhorse", "[Jane Doe] Rico Dowdle took a majority of the carries this week",
                      "[Jane Doe] Rico Dowdle and Ashton Jeanty will split backfield work", "[Jane Doe] Rico Dowdle is the number two back for now",
                      "Jane Doe: Mike Evans is leading the team in catches at camp", "[Jane Doe] Josh Downs has been the quarterback's favorite target",
                      "[Jane Doe] Josh Downs in line for a bigger share", "[Jane Doe] Alec Pierce to be the primary slot and an understudy outside"):
            with self.subTest(title=title):
                self.assertEqual({r["kind"] for r in one(title).values()}, {"role"})

    def test_a_line_never_says_the_opposite_of_its_title(self):
        """Real 2021-2026 titles with the names changed: each had said he has the job."""
        for title, what in (("[Jane Doe] Rico Dowdle not considered immediate 'high-volume' RB", "not high-volume"), ("Jane Doe: Rico Dowdle unlikely to have every-down role", "not every-down role"),
                            ("[Jane Doe] Rico Dowdle likely won't be workhorse back", "not workhorse"), ("[Jane Doe] Rico Dowdle: Unlikely to break camp as starter", "not the starter"),
                            ("[Jane Doe] Josh Downs NOT expected to see expanded role", "not expanded role"), ("[Jane Doe] The club is naming its other man, not Kirk Cousins, as their QB1", "not QB1"),
                            ("[Jane Doe] There is no possible scenario that Kirk Cousins is the starting quarterback Week 1", "not the starter")):
            with self.subTest(title=title):
                self.assertEqual({(r["kind"], r["what"]) for r in one(title).values()}, {("role", what)})
        self.assertEqual(one("[Jane Doe] Rico Dowdle is not hurt but is the lead back")["Rico Dowdle"]["what"], "lead back")

    def test_another_mans_sentence_gives_him_no_job(self):
        for title in ("[Jane Doe] The club is naming a veteran as their starting QB. Kirk Cousins will be the backup.", "[Jane Doe] The other man will be the starting quarterback over No. 1 overall pick Kirk Cousins",
                      "[Jane Doe] The coach is not ready to name a starting quarterback despite sitting Kirk Cousins", "[Jane Doe] Kirk Cousins will be on a short leash if named starting QB",
                      "[Jane Doe] Kirk Cousins will start the second preseason game", "[Jane Doe] Kirk Cousins will start working out next week"):
            with self.subTest(title=title):
                self.assertEqual(one(title), {})
        self.assertEqual(one("[Jane Doe] Rico Dowdle looked sharp. He took the majority of the carries.")["Rico Dowdle"]["what"], "majority of the carries")

    def test_with_the_first_team_stays_in_one_piece(self):
        got = one("[Jane Doe] Josh Downs has been working with 1st-team offense and the club is happy. Alec Pierce has been down the depth chart")
        self.assertEqual({n: r["what"] for n, r in got.items()}, {"Josh Downs": "1st-team offense", "Alec Pierce": "depth chart"})

    def test_fifty_fifty_to_play_is_his_health_not_his_job(self):
        self.check('Rico Dowdle now "50/50" to suit up', "Rico Dowdle", "hurt")
        self.check("Jane Doe: Rico Dowdle 50/50 to play Week 1", "Rico Dowdle", "hurt")
        self.check("[Jane Doe] Rico Dowdle in a 50/50 split so far", "Rico Dowdle", "role")

    def test_no_return_date_is_an_open_injury(self):
        for title in ("Coach unsure how long Josh Downs (knee) will be out", "Coach: hopefully Josh Downs (toe) is ready for Week 1", "No timetable for Josh Downs",
                      "Coach: Josh Downs (knee) without timeline for return"):
            self.assertIn(one(title)["Josh Downs"]["kind"], ("hurt", "out"), title)

    def test_a_return_under_an_injury_heading_is_a_return(self):
        self.check("INJURY NEWS Josh Downs (calf) returned to practice on Tuesday", "Josh Downs", "back", "calf")
        self.check("Josh Downs: Practicing Tuesday", "Josh Downs", "back")
        self.assertEqual(one("Josh Downs: Not practicing Tuesday")["Josh Downs"]["kind"], "hurt")
        self.assertNotEqual(one("Josh Downs went down and didn't return to practice")["Josh Downs"]["kind"], "back")

    def test_a_length_written_as_a_range(self):
        self.check("Josh Downs (knee) will miss two to three weeks, says Jane Doe. He was examined Sunday", "Josh Downs", "out", "knee", "two to three weeks", ts=AUG)

    def test_kept_off_the_list_is_good_news(self):
        self.check("Alec Pierce avoided the PUP list and starts camp", "Alec Pierce", "back")

    def test_last_winters_injury_is_not_a_new_season_ending_one(self):
        got = one("[Jane Doe] Tyler Warren saw the surgeon who repaired his torn Achilles in January. An encouraging visit")["Tyler Warren"]
        self.assertNotEqual((got["kind"], got["detail"]), ("out", "season-ending"))

    def test_held_out_with_stiffness_is_not_a_holdout(self):
        self.check("Jane Doe: Josh Downs held out today with stiffness", "Josh Downs", "hurt", "stiffness", source="Jane Doe")
        self.check("[Jane Doe] Josh Jacobs is holding out of camp in a contract dispute", "Josh Jacobs", "holdout")

    def test_a_camp_play_needs_a_named_reporter_and_the_summer(self):
        title = "[Jane Doe] Baker Mayfield finds Mike Evans for a TD in red zone work"
        self.assertEqual({r["kind"] for r in one(title, ts=AUG).values()}, {"camp"})
        self.assertEqual(one(title, ts=AUG + 60 * 86400), {}, "October is not camp")
        self.assertEqual(one(title.replace("[Jane Doe] ", ""), ts=AUG), {})


class Dropped(unittest.TestCase):
    def test_words_that_mean_something_else(self):
        """All of these made a false line in the 2026 summer."""
        for title in ("[Jane Doe] The corner was sent to cover Mike Evans on the next play", "[Jane Doe] The site released a list of the best 100, Mike Evans is on it",
                      "[Jane Doe] The club gives away Baker Mayfield's wig from the schedule release video", "Baker Mayfield limited jerseys in stock",
                      "[Jane Doe] The rookie has been Baker Mayfield's favorite target", "[Jane Doe] Mike Evans likely to play in the big slot role".replace("likely to play in the big slot role", "will play the X receiver")):
            with self.subTest(title=title):
                self.assertEqual({r["kind"] for r in one(title).values()} - {"camp"}, set())


    def test_not_reports(self):
        for title in ("[Highlight] Josh Downs injured on a great catch", "Should I drop Josh Downs, he is out for the season",
                      "Is Josh Downs injured?", "I lost Josh Downs to IR, my season is over", "Josh Downs is a sleeper once he returns to practice",
                      "Josh Jacobs' eligibility for injured reserve", "Traded Dowdle away for Mike Evans", "Josh Downs could have a big role", "Texans bring Josh Downs back to the practice squad",
                      "Cardinals and Michael Wilson agreed to a three-year extension, per Jane Doe", "We are Josh Downs (10) days away from football"):
            with self.subTest(title=title):
                self.assertEqual(one(title), {})

    def test_flair_marks_a_highlight(self):
        self.assertEqual(one("Josh Downs injured on this play", flair="Highlight"), {})

    def test_denied_or_conditional_facts(self):
        for title in ("Josh Downs going on injured reserve: not likely to happen", "Coach trusts Josh Downs if someone goes down with an injury",
                      "GM asked whether the team will release Josh Jacobs"):
            with self.subTest(title=title):
                self.assertEqual(one(title), {})
        got = one("Christian McCaffrey (tightness) is hurt and not holding in, per Jane Doe")
        self.assertNotEqual(got.get("Christian McCaffrey", {}).get("kind"), "holdout")

    def test_never_accuses_anybody(self):
        for title in ("Arrest made in burglary at home of Colts receiver Josh Downs", "Josh Downs arrested, per Jane Doe",
                      "[Jane Doe] Colts WR Josh Downs was released at noon after his arrest"):
            with self.subTest(title=title):
                self.assertEqual(one(title), {})
        self.assertEqual(one("League puts Josh Downs on the exempt list after charges")["Josh Downs"]["what"],
                         "on the commissioner's exempt list")

    def test_another_players_news(self):
        self.assertNotIn("Mike Washington", one("Mike Washington took most carries after Ashton Jeanty left practice"))
        self.assertNotIn("Baker Mayfield", one("[Jane Doe] The rookie will back up Baker Mayfield as QB2"))

    def test_the_reporter_is_not_the_player(self):
        self.assertEqual(set(one("(Schultz) Colts are signing Keenan Allen to a one-year deal")), {"Keenan Allen"})
        self.assertEqual(set(one("Schultz: Keenan Allen to sign with the Colts")), {"Keenan Allen"})

    def test_preseason_rest_is_not_news_but_a_september_absence_is(self):
        title = "Baker Mayfield will not play tonight, per Jane Doe"
        self.assertEqual(one(title, ts=AUG), {})
        self.assertEqual(one("Baker Mayfield won't play today, per Jane Doe")["Baker Mayfield"]["kind"], "out")


class Shown(unittest.TestCase):
    def rows(self, *posts):
        return R.merge([r for i, (title, ts) in enumerate(posts)
                        for r in R.parse({"id": f"p{i}", "title": title, "created_utc": ts}, names_in)])

    def test_same_story_once_keeping_the_copy_that_says_more(self):
        m = self.rows(("Jordyn Tyson out for the season", SEP), ("[Jane Doe] Jordyn Tyson (hamstring) placed on IR", SEP + 60))
        self.assertEqual([r["source"] for r in m["Jordyn Tyson"]], ["Jane Doe"])

    def test_newest_status_first_and_silence_is_not_health(self):
        m = self.rows(("Josh Downs (calf) injured", SEP - 9 * 86400), ("Josh Downs returned to practice", SEP))
        text = R.render(m, ["Josh Downs", "Mike Evans"])
        self.assertLess(text.index("BACK"), text.index("HURT"))
        self.assertIn("not the same as healthy): Mike Evans", text)

    def test_lines_never_copy_the_title(self):
        title = "[Jane Doe] Josh Downs suffered a gnarly calf injury in the red zone drill"
        self.assertNotIn("gnarly", R.render(self.rows((title, SEP)), ["Josh Downs"]))

    def test_draft_sheet_puts_the_players_who_cannot_play_on_top(self):
        m = self.rows(("Mike Evans limited in practice", SEP), ("Jordyn Tyson placed on IR", SEP))
        top, rest = R.draft_sheet(m, ["Mike Evans", "Jordyn Tyson", "Josh Downs"]).split("ALSO REPORTED")
        self.assertIn("Jordyn Tyson", top)
        self.assertIn("Mike Evans", rest)
        self.assertIn("on 1 of 3", rest)

    def test_a_post_in_both_files_keeps_its_link_and_so_its_source(self):
        swept = {"id": "x1", "title": "The club views Rico Dowdle as its three-down back", "created_utc": SEP}
        whole = dict(swept, url="https://www.nbcsports.com/a")
        got = R.saved_posts([swept, dict(swept, id="x2")], [whole, dict(whole, id="old", created_utc=5)], 10, SEP + 1)
        self.assertEqual((sorted(got), got["x1"]["url"]), (["x1", "x2"], whole["url"]))
        self.assertEqual([r["source"] for r in R.parse(got["x1"], names_in)], ["nbcsports.com"])

    def test_three_weeks_open(self):
        day, end = 86400, SEP + 86400
        m = lambda *p: R.open_injury([r for t, ago in p for r in one(t, ts=SEP - ago * day).values()], end)  # noqa: E731
        hurt, dnp, knee, back = "Josh Downs injured", "Josh Downs not practicing", "Josh Downs (knee) limited in practice", "Josh Downs (knee) returned to practice"
        self.assertTrue(m((hurt, 25), (dnp, 1)))
        self.assertIsNone(m((hurt, 15), (dnp, 1)), "under three weeks")
        self.assertIsNone(m((hurt, 40), (dnp, 16)), "nothing new for two weeks")
        self.assertIsNone(m((hurt, 25), (hurt, 5), (back, 1)), "he is back")
        self.assertIsNone(m((hurt, 25), (back, 12), (dnp, 1)), "a new injury starts a new count")
        self.assertTrue(m((knee, 25), (back, 12), (knee, 1)), "the same knee again does not")
        self.assertIsNone(m((knee, 25), (back, 12), ("Josh Downs thought about quitting after his knee injury", 1)), "looking back is not a status")

    def test_draft_sheet_shows_a_role_line_under_the_other_back_and_forgets_june(self):
        m = self.rows(("[Jane Doe] Rico Dowdle is the lead back", SEP), ("Josh Downs ruled out", SEP - 60 * 86400))
        text = R.draft_sheet(m, ["Ashton Jeanty", "Josh Downs"], SEP + 60, {"Ashton Jeanty": ("LV", "RB"), "Rico Dowdle": ("LV", "RB")})
        self.assertIn("Ashton Jeanty: teammate Rico Dowdle, 2026-09-01 ROLE: lead back. Jane Doe", text)
        self.assertNotIn("Downs", text.split("HURT 21")[0])


if __name__ == "__main__":
    unittest.main()
