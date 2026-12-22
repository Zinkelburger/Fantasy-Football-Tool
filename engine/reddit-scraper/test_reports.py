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


class Dropped(unittest.TestCase):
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
        self.assertIn("other 1", rest)


if __name__ == "__main__":
    unittest.main()
