"""Tests for site/build_site.py: no Buy/Fade marks, the season comes from
the data, and the posts stay in step with the findings.

    python3 -m unittest discover -s site -p 'test_*.py'
"""
import contextlib
import csv
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_site as bs                                     # noqa: E402


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


class TempRoot(unittest.TestCase):
    """build_site's module paths pointed at a scratch repo."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.mkt = self.root / bs.MKT_REL
        self.mkt.mkdir(parents=True)
        (self.root / "data" / "ranks").mkdir(parents=True)
        self.saved = {k: getattr(bs, k) for k in ("ROOT", "MKT", "RANKS")}
        bs.ROOT, bs.MKT, bs.RANKS = self.root, self.mkt, self.root / "data" / "ranks"

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(bs, k, v)
        self.tmp.cleanup()

    def set_board_season(self, season):
        (bs.RANKS / "SOURCES.json").write_text(json.dumps(
            {"season": season, "fetched_at": f"{season}-09-01T00:00:00+00:00"}))

    def implied(self, season):
        write_csv(self.mkt / f"implied_{season}.csv", [
            {"team": "Los Angeles Rams", "imp_ppg": "24.0", "imp_opp_ppg": "20.0",
             "imp_wins": "10"}])

    def games(self, *seasons):
        write_csv(self.mkt / "games.csv", [
            {"season": str(s), "game_type": "REG", "week": "1", "home_team": "LA",
             "away_team": "SF", "roof": "dome", "total_line": "44", "spread_line": "3"}
            for s in seasons])


class SeasonFromData(TempRoot):
    def test_draft_season_is_the_boards(self):
        self.set_board_season(2027)
        self.assertEqual(bs.draft_season(), 2027)

    def test_no_board_falls_back_to_newest_implied_file(self):
        self.implied(2026)
        self.implied(2027)
        self.assertEqual(bs.draft_season(), 2027)

    def test_preseason_uses_the_seasons_files(self):
        self.implied(2027)
        self.games(2026, 2027, 2027)
        pre = bs.build_preseason(2027)
        self.assertEqual(pre["season"], 2027)
        self.assertEqual(pre["k"][0]["games"], 2)      # only 2027's games

    def test_preseason_falls_back_with_a_warning_and_says_so(self):
        self.implied(2026)
        self.games(2026)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            pre = bs.build_preseason(2027)
        self.assertEqual(pre["season"], 2026)
        self.assertIn("WARNING", out.getvalue())
        self.assertEqual(pre["k"][0]["games"], 1)

    def test_weekly_fallback_is_labelled_with_the_season(self):
        self.games(2027)
        saved = bs.WEEKLY_LATEST
        bs.WEEKLY_LATEST = self.root / "missing.json"
        try:
            wk = bs.build_weekly(2027)
        finally:
            bs.WEEKLY_LATEST = saved
        self.assertEqual(wk["season"], 2027)
        self.assertTrue(wk["label"].startswith("2027 Week 1"))
        self.assertEqual(len(wk["dst"]), 2)

    def test_copy_fills_season_tokens(self):
        copy = bs.build_copy(2027)
        self.assertIn("2027 draft", copy["board.title"]["text"])
        self.assertNotIn("{{", json.dumps(copy))
        # no block uses {{last_season}} today; the token is documented for
        # whoever edits copy.md, so it still has to work
        (self.root / "copy.md").write_text("# a.b\n{{last_season}} expected\n")
        saved, bs.SITE = bs.SITE, self.root
        try:
            self.assertEqual(bs.build_copy(2027)["a.b"]["text"], "2026 expected")
        finally:
            bs.SITE = saved


class NoMarks(TempRoot):
    def test_board_rows_carry_no_marks(self):
        self.set_board_season(2027)
        write_csv(self.mkt / "model_board_2027.csv", [
            {"name": "A Player", "pos": "WR", "pred_ppg": "10", "ppg": "9",
             "age": "25", "cap_pct": "1", "room_rank": ""}])
        # a marks file on disk must be ignored
        write_csv(self.mkt / "findings_marks_2027.csv", [
            {"name": "A Player", "pos": "WR", "finding": "16", "slug": "x",
             "dir": "buy", "note": "n"}])
        with contextlib.redirect_stdout(io.StringIO()):
            board = bs.build_board(2027)
        row = board["std"]["WR"][0]
        self.assertNotIn("marks", row)
        self.assertEqual(row["name"], "A Player")

    def test_generator_never_reads_marks_or_a_literal_season(self):
        src = (HERE / "build_site.py").read_text()
        code = re.sub(r'"""(.|\n)*?"""', "", src)           # docstrings out
        code = "\n".join(l.split("#")[0] for l in code.splitlines())
        self.assertNotIn("findings_marks", code)
        # season-named files are templates ({season}), never a year
        self.assertEqual(re.findall(r"_20\d\d[._]", code), [])
        self.assertEqual(re.findall(r'"20\d\d"', code), [])


class PostsInStep(unittest.TestCase):
    """Run against the real repo files."""

    def setUp(self):
        self.posts = {p.stem for p in bs.POSTS.glob("[0-9][0-9]-*.md")}
        self.findings = {p.stem for p in bs.FINDINGS.glob("[0-9][0-9]-*.md")}

    def test_every_post_has_its_finding(self):
        self.assertEqual(sorted(self.posts - self.findings), [])

    def test_new_findings_are_published_or_listed_unpublished(self):
        for n in ("42", "43"):
            stem = next(s for s in self.findings if s.startswith(n + "-"))
            self.assertTrue(stem in self.posts or stem in bs.UNPUBLISHED, stem)

    def test_all_blog_links_resolve(self):
        bs.check_blog_links()                                # raises on a bad link

    def test_broken_link_fails_the_build(self):
        with tempfile.TemporaryDirectory() as d:
            site = Path(d)
            (site / "posts").mkdir()
            (site / "posts" / "01-a.md").write_text("[x](#/blog/02-gone)\n")
            for f in ("plan.md", "copy.md"):
                (site / f).write_text("")
            saved = bs.POSTS, bs.SITE, bs.ROOT
            bs.POSTS, bs.SITE, bs.ROOT = site / "posts", site, site
            try:
                with self.assertRaises(SystemExit):
                    bs.check_blog_links()
            finally:
                bs.POSTS, bs.SITE, bs.ROOT = saved

    def test_finding_03_name_matches_its_title(self):
        self.assertIn("03-discipline-is-the-edge", self.findings)
        self.assertIn("03-discipline-is-the-edge", self.posts)

    def test_withdrawn_claims_are_not_asserted(self):
        """Finding 33's "never rounds 5-9" was withdrawn and the Buy/Fade
        marks removed (2026-11-30). Reader-facing text may mention them
        only as history."""
        texts = {p.name: p.read_text() for p in bs.POSTS.glob("*.md")}
        for f in ("plan.md", "copy.md"):
            texts[f] = (bs.SITE / f).read_text()
        banned = [r"(?<![\"“])[Nn]ever (shop for one in )?rounds? 5", r"hallway",
                  r"draft tool marks", r"marks are on the \[draft tool\]",
                  r"Fade last year's", r"is worth buying", r"buying opportunity",
                  r"never the (5–9 )?middle", r"Not the middle"]
        hits = [(name, pat) for name, t in texts.items() for pat in banned
                if re.search(pat, t)]
        self.assertEqual(hits, [])

    def test_relabelled_posts_match_their_findings(self):
        for stem in ("14-qb-round-sweep", "20-second-qb-te",
                     "01-robust-rb-wins", "02-zero-rb-is-a-trap"):
            line = next(l for l in (bs.POSTS / f"{stem}.md").read_text().splitlines()
                        if "Confidence:" in l)
            level = line.split("Confidence:", 1)[1].strip(" *")
            self.assertTrue(level.startswith("Low"), stem)

    def test_post_confidence_matches_its_finding(self):
        """Every confidence level in a post's confidence paragraph is one its finding states, and the
        headline level, the first one, is the same. Post 08 said Low where
        finding 08 says Medium until 2026-11-30."""
        lv = r"(High|Medium|Low)"

        def para(path):
            lines = path.read_text().splitlines()
            i = next(k for k, l in enumerate(lines)
                     if "Confidence:" in l and not l.startswith(">"))
            out = []
            for line in lines[i:]:
                if not line.strip():
                    break
                out.append(line)
            return " ".join(out)

        bad = []
        for p in sorted(bs.POSTS.glob("[0-9][0-9]-*.md")):
            f = bs.FINDINGS / p.name
            if not f.exists():
                continue
            fl = re.findall(r"\*\*(?:Confidence:\s*)?" + lv + r"\b", para(f))
            pl = re.findall(r"\b" + lv + r"\b", para(p))
            if not fl or not pl or set(pl) != set(fl) or pl[0] != fl[0]:
                bad.append(f"{p.stem}: post {pl} vs finding {fl}")
        self.assertEqual(bad, [])

    def test_full_writeup_links_go_to_posts_or_github(self):
        html = "".join(p["html"] for p in bs.build_blog())
        rel = [h for h in re.findall(r'href="([^"]+)"', html)
               if not h.startswith(("#/", "http"))]
        self.assertEqual(rel, [])

    def test_findings_without_posts_are_listed(self):
        for stem in ("40-receiver-route-mix", "41-receiver-opportunity-and-scheme",
                     "43-room-reach-by-round"):
            self.assertIn(stem, bs.UNPUBLISHED)
        self.assertEqual(sorted(self.findings - self.posts - bs.UNPUBLISHED), [])

    def test_waiver_post_matches_the_corrected_finding(self):
        """Finding 22 was corrected to ~30 points on 2026-08-05; the post
        kept saying 5 to 12 until 2026-11-30."""
        post = (bs.POSTS / "22-waiver-wire-reality.md").read_text()
        tldr = post.split("## TL;DR", 1)[1].split("\n## ", 1)[0]
        self.assertNotIn("5 to 12", tldr)
        self.assertIn("30 points", tldr)
        self.assertNotIn("5 to 12", (bs.SITE / "plan.md").read_text())

    def test_no_synced_post_is_behind_its_finding(self):
        """A post/page, or a finding it cites, edited after it was marked
        in sync fails here. Fix: reread and resync it, then
        --mark-synced <stem | page:name>."""
        changed = [s for s, kind in bs.stale_posts() if kind == bs.CHANGED]
        self.assertEqual(changed, [])


class SyncCheck(unittest.TestCase):
    """The post/page <-> finding hash record, on a scratch site."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        (d / "posts").mkdir()
        (d / "findings").mkdir()
        (d / "posts" / "01-a.md").write_text(
            "# 01 — A\n\nIt won 20% of titles, as [B](#/blog/02-b) says 34 points.\n")
        (d / "findings" / "01-a.md").write_text("# 01 — A\nwon 20% of titles\n")
        (d / "findings" / "02-b.md").write_text("# 02 — B\nworth 34 points\n")
        (d / "plan.md").write_text("### r | A rule\n@all\nAbout 45% faster.\n@why 02-b\n")
        self.saved = bs.POSTS, bs.FINDINGS, bs.SYNC, bs.SITE
        bs.POSTS, bs.FINDINGS, bs.SYNC, bs.SITE = (d / "posts", d / "findings",
                                                   d / "post_sync.json", d)
        self.d = d

    def tearDown(self):
        bs.POSTS, bs.FINDINGS, bs.SYNC, bs.SITE = self.saved
        self.tmp.cleanup()

    def mark_all(self):
        with contextlib.redirect_stdout(io.StringIO()):
            bs.mark_synced(["all"])

    def test_units_are_posts_and_pages(self):
        self.assertEqual(bs.sync_units(), ["01-a", "page:plan.md"])
        self.assertEqual(bs.cited_findings("01-a"), ["01-a", "02-b"])
        self.assertEqual(bs.cited_findings("page:plan.md"), ["02-b"])

    def test_unmarked_then_synced_then_changed(self):
        self.assertEqual(bs.stale_posts(), [("01-a", bs.UNMARKED),
                                            ("page:plan.md", bs.UNMARKED)])
        self.mark_all()
        self.assertEqual(bs.stale_posts(), [])
        (self.d / "findings" / "01-a.md").write_text("# 01 — A\nwithdrawn\n")
        self.assertEqual(bs.stale_posts(), [("01-a", bs.CHANGED)])

    def test_an_edit_to_the_post_alone_is_detected(self):
        self.mark_all()
        f = self.d / "posts" / "01-a.md"
        f.write_text(f.read_text() + "\nA new claim.\n")
        self.assertEqual(bs.stale_posts(), [("01-a", bs.CHANGED)])

    def test_a_cross_cited_finding_change_is_detected(self):
        self.mark_all()
        (self.d / "findings" / "02-b.md").write_text("# 02 — B\nretracted\n")
        self.assertEqual(sorted(bs.stale_posts()),
                         [("01-a", bs.CHANGED), ("page:plan.md", bs.CHANGED)])

    def test_hash_not_file_time(self):
        self.mark_all()
        f = self.d / "findings" / "01-a.md"
        os.utime(f, (f.stat().st_atime, f.stat().st_mtime + 3600))   # touched only
        self.assertEqual(bs.stale_posts(), [])

    def test_build_warns_loudly_and_strict_fails(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            bs.report_stale()
        self.assertIn("WARNING: 2 post(s)/page(s) may disagree", out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            bs.report_stale(strict=True)

    def test_mark_synced_rejects_an_unknown_unit(self):
        with self.assertRaises(SystemExit):
            bs.mark_synced(["99-nope"])

    def test_numbers_check_flags_a_figure_missing_from_the_cited_finding(self):
        warns = [(k, fig) for k, fig, _, _ in bs.number_warnings()]
        self.assertIn(("page:plan.md", "45%"[:-1]), warns)     # 45 is not in 02-b
        self.assertNotIn(("01-a", "34"), warns)                # 34 is in 02-b
        self.assertNotIn(("01-a", "20"), warns)                # 20 is in its own finding


class SeasonStrict(TempRoot):
    def test_bundle_season_mismatch_and_fallback_are_problems(self):
        bundle = self.root / "players-data.js"
        bundle.write_text('window.FF_DATA = {"season": 2027};\n')
        saved = bs.BUNDLE, list(bs.SEASON_FALLBACKS)
        bs.BUNDLE = bundle
        bs.SEASON_FALLBACKS.clear()
        try:
            self.assertEqual(bs.season_problems(2027), [])
            self.assertTrue(any("2026" in m and "2027" in m
                                for m in bs.season_problems(2026)))
            self.implied(2026)
            self.games(2026)
            with contextlib.redirect_stdout(io.StringIO()):
                bs.build_preseason(2027)                       # falls back
            self.assertTrue(bs.season_problems(2027))
        finally:
            bs.BUNDLE = saved[0]
            bs.SEASON_FALLBACKS[:] = saved[1]


class DeployStrictness(unittest.TestCase):
    """build_deploy.py: strict by hand; not in Cloudflare Pages or with --no-strict."""

    def setUp(self):
        sys.path.insert(0, str(HERE.parent))
        import build_deploy
        self.bd = build_deploy

    def test_hand_run_is_strict(self):
        self.assertEqual(self.bd.site_build_strictness(["build_deploy.py"], {}),
                         (["--strict"], None))
        self.assertEqual(self.bd.site_build_strictness(["build_deploy.py"], {"CF_PAGES": "0"})[0],
                         ["--strict"])

    def test_cloudflare_pages_build_is_not_strict(self):
        extra, why = self.bd.site_build_strictness(["build_deploy.py"], {"CF_PAGES": "1"})
        self.assertEqual(extra, [])
        self.assertIn("CF_PAGES=1", why)

    def test_no_strict_flag(self):
        extra, why = self.bd.site_build_strictness(["build_deploy.py", "--no-strict"], {})
        self.assertEqual(extra, [])
        self.assertIn("--no-strict", why)

    def test_main_passes_the_strictness_through(self):
        src = (HERE.parent / "build_deploy.py").read_text()
        self.assertIn('site_build_strictness(sys.argv, os.environ)', src)
        self.assertIn('"build_site.py"), *extra]', src)


class SyncCoversPages(unittest.TestCase):
    def test_sync_units_are_every_post_and_both_pages(self):
        units = bs.sync_units()
        for page in ("page:plan.md", "page:copy.md"):
            self.assertIn(page, units)
        posts = {p.stem for p in bs.POSTS.glob("[0-9][0-9]-*.md")
                 if (bs.FINDINGS / f"{p.stem}.md").exists()}
        self.assertTrue(posts and posts <= set(units))


class OffseasonRollover(TempRoot):
    """Ranks rolled to 2027, implied_2027.csv not built yet, bundle 2027:
    a warning, never a failure, unless strict (a hand-run deploy)."""

    def test_warns_without_strict_and_fails_with_it(self):
        self.set_board_season(2027)
        self.implied(2026)
        self.games(2026)
        bundle = self.root / "players-data.js"
        bundle.write_text('window.FF_DATA = {"season": 2027};\n')
        saved = bs.BUNDLE, list(bs.SEASON_FALLBACKS)
        bs.BUNDLE = bundle
        bs.SEASON_FALLBACKS.clear()
        try:
            season = bs.draft_season()
            with contextlib.redirect_stdout(io.StringIO()):
                pre = bs.build_preseason(season)
            self.assertEqual((season, pre["season"]), (2027, 2026))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                probs = bs.report_season(season)            # no exception
            self.assertTrue(probs)
            self.assertIn("SEASON WARNING", out.getvalue())
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
                bs.report_season(season, strict=True)
        finally:
            bs.BUNDLE = saved[0]
            bs.SEASON_FALLBACKS[:] = saved[1]


if __name__ == "__main__":
    unittest.main()
