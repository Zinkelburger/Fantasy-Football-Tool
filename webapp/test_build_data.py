"""webapp/build_data.py: reproducible bundle, provenance, price/team fields,
retired notes, season-scoped gems/sidecar files, and no Buy/Fade marks. Stdlib only, like the builder (CI runs it with
a bare python3): python3 -m unittest discover -s webapp -p 'test_build_data.py'"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_data as bd                                      # noqa: E402

HDR = "Rank,Player,Team,Bye,POS,ESPN_Rank,Sleeper_Rank,ADP\n"
STD = HDR + ("80,Tyler Warren,IND,11,TE,40,70,79.8\n"
             "60,Cam Skattebo,NYG,8,RB,40,40,60.0\n"
             ",Najee Harris,LAC,7,RB,,190,\n"
             ",Nobody Priced,KC,5,WR,,,\n")
PPR = HDR + "157,Najee Harris,NYG,8,RB,,191,145.5\n"
MKT = os.path.join("engine", "league-sim", "data", "market")
MARKS = ("name,pos,team,finding,slug,dir,note\n"
         "Tyler Warren,TE,IND,33,33-te-same-pick,buy,Round 4 — early tight end pays off.\n")


def gem(player="Najee Harris", date="2026-08-20", **kw):
    g = {"player": player, "team": "NYG", "position": "RB", "source_date": date,
         "permalink": "https://reddit.example/r/x/1", "source_type": "beat",
         "claim": "Takes the passing-down work", "mechanism": "pass protection",
         "quote": "he is the third-down back", "status": "open", "extra": "not bundled"}
    g.update(kw)
    return json.dumps(g)


def make_root(tmp, marks=None, league=None):
    for d in ("data/ranks", "data/notes", MKT):
        os.makedirs(os.path.join(tmp, d), exist_ok=True)
    files = {"data/ranks/std_with_depth.csv": STD, "data/ranks/0.5_ppr_with_depth.csv": HDR,
             "data/ranks/ppr_with_depth.csv": PPR,
             "data/ranks/SOURCES.json": json.dumps({"fetched_at": "2026-09-06T03:53:06+00:00",
                                                    "formats": {}}),
             "data/notes/Najee Harris.md": "**Najee Harris** (NYG, RB, bye 8) — board rank 245 "
                                           "· as of 2026-09-04\n\nBackup behind Cam Skattebo.\n"}
    if marks is not None:
        files[os.path.join(MKT, "findings_marks_2026.csv")] = marks
    if league is not None:
        files["data/draft_league.json"] = json.dumps(league)
    for rel, text in files.items():
        with open(os.path.join(tmp, rel), "w", encoding="utf-8") as f:
            f.write(text)


def build(tmp, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return bd.build_bundle(tmp, quiet=True, **kw)


class BuildDataTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.environ.pop("SOURCE_DATE_EPOCH", None)

    def tearDown(self):
        self.tmp.cleanup()

    def player(self, data, name, fmt="STD"):
        return next(p for p in data["formats"][fmt] if p["name"] == name)

    def test_same_inputs_give_byte_identical_bundle_with_verifiable_hash(self):
        make_root(self.root, MARKS)
        a, data = build(self.root)
        os.utime(os.path.join(self.root, "data/ranks/std_with_depth.csv"), (0, 0))
        b, _ = build(self.root)
        self.assertEqual(a, b)                      # no wall clock, no mtime
        self.assertEqual(bd.content_hash(data), data["build"]["contentHash"])
        self.assertIn(data["build"]["contentHash"], a.splitlines()[1])
        self.assertEqual(data["generatedAt"], "2026-09-06T03:53:06Z")
        paths = {f["path"]: f for f in data["manifest"]["files"]}
        self.assertEqual(paths["data/ranks/std_with_depth.csv"]["asofSrc"], "SOURCES.json fetched_at")
        self.assertEqual(paths["data/notes/"]["asof"], "2026-09-04")
        with open(os.path.join(self.root, "data/ranks/std_with_depth.csv"), "a") as f:
            f.write("170,New Guy,BUF,7,WR,,150,170.0\n")
        c, data2 = build(self.root)
        self.assertNotEqual(data["build"]["contentHash"], data2["build"]["contentHash"])

    def test_source_date_epoch_sets_generated_at(self):
        make_root(self.root)
        os.environ["SOURCE_DATE_EPOCH"] = "1788700000"
        try:
            _, data = build(self.root)
        finally:
            del os.environ["SOURCE_DATE_EPOCH"]
        self.assertEqual(data["build"]["generatedAtSrc"], "SOURCE_DATE_EPOCH")

    def test_price_and_team_fields(self):
        make_root(self.root)
        _, data = build(self.root)
        najee = self.player(data, "Najee Harris")
        self.assertEqual((najee["rank"], najee["rankNum"]), ("—", 9999.0))   # board rank untouched
        self.assertEqual((najee["price"], najee["priceSrc"], najee["priceFallback"]),
                         (190.0, "sleeper", True))
        self.assertEqual((najee["team"], najee["bye"], najee["teamSrc"], najee["teamAsof"],
                          najee["teamBoard"]), ("NYG", "8", "ffc_ppr", "2026-09-06", "LAC"))
        self.assertEqual(najee["teamConflict"], [{"src": "carried", "team": "LAC", "asof": None}])
        warren = self.player(data, "Tyler Warren")
        self.assertEqual((warren["price"], warren["priceSrc"], warren["priceFallback"]),
                         (79.8, "board", False))
        self.assertNotIn("teamBoard", warren)
        self.assertNotIn("teamConflict", warren)
        nobody = self.player(data, "Nobody Priced")
        self.assertEqual((nobody["price"], nobody["priceSrc"], nobody["teamSrc"]),
                         (None, "none", "carried"))
        # Unranked rows still sort after every ranked row.
        self.assertEqual([p["name"] for p in data["formats"]["STD"]][:2],
                         ["Cam Skattebo", "Tyler Warren"])
        self.assertEqual(data["positions"]["board"], ["QB", "RB", "WR", "TE"])
        self.assertIn("K", data["positions"]["absent"])

    def put(self, rel, text):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def set_season(self, season, fetched):
        self.put("data/ranks/SOURCES.json", json.dumps(
            {"fetched_at": fetched, "season": season, "formats": {}}))

    def briefs(self, season=2026, **kw):
        d = {"schema": "player-briefs/1", "season": season, "asof": f"{season}-09-05", "sources": {}, "byName": {
            "Najee Harris": {"line": "On injured reserve (Aug 30).", "out": True, "cmp": {}, "facts": [
                {"k": "role", "t": "2025: 5%", "src": "nflverse", "date": "2026-01"},
                {"k": "status", "t": "on injured reserve", "src": "club log", "date": f"{season}-08-30", "url": "https://club.example"}]},
            "Tyler Warren": {"line": "Listed TE1.", "cmp": {}, "facts": []}}}
        d.update(kw)
        return json.dumps(d)

    def test_briefs_are_bundled_and_only_a_status_fact_sets_injury(self):
        make_root(self.root)
        self.put("data/briefs/briefs_2026.json", self.briefs())
        _, data = build(self.root)
        self.assertEqual(data["briefs"], json.loads(self.briefs()))
        for fmt in ("STD", "PPR"):
            self.assertEqual(self.player(data, "Najee Harris", fmt)["injury"],
                             {"status": "on injured reserve", "src": "club log", "asof": "2026-08-30"})
        self.assertNotIn("injury", self.player(data, "Tyler Warren"))
        self.assertNotIn("injury", self.player(data, "Cam Skattebo"))
        entry = next(f for f in data["manifest"]["files"] if f["path"] == "data/briefs/briefs_2026.json")
        self.assertEqual(entry["asof"], "2026-09-05")

    def test_missing_briefs_warn_and_another_seasons_are_never_used(self):
        make_root(self.root)
        self.put("data/briefs/briefs_2025.json", self.briefs(2025))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            _, data = bd.build_bundle(self.root, quiet=True)
        self.assertIsNone(data["briefs"])
        self.assertIn("WARNING: no player briefs for 2026", out.getvalue())
        self.assertFalse(any("injury" in p for p in data["formats"]["STD"]))
        self.assertFalse(any("briefs" in f["path"] for f in data["manifest"]["files"]))
        for wrong in (self.briefs(2025), self.briefs(schema="player-briefs/2")):
            self.put("data/briefs/briefs_2026.json", wrong)
            with self.assertRaisesRegex(SystemExit, "need player-briefs/1 for 2026"):
                build(self.root)

    def test_no_buy_fade_marks_in_the_bundle_even_with_a_marks_file(self):
        make_root(self.root, MARKS)
        _, data = build(self.root)
        for key in ("fmarks", "fmarksByFormat"):
            self.assertNotIn(key, data)
        self.assertNotIn("marks", data["checks"])
        self.assertFalse(any("findings_marks" in f["path"] for f in data["manifest"]["files"]))

    def test_bundle_season_comes_from_the_board(self):
        make_root(self.root)
        _, data = build(self.root)               # no `season`: year of fetched_at
        self.assertEqual(data["season"], 2026)
        self.set_season(2027, "2027-08-30T10:00:00+00:00")
        _, data = build(self.root)
        self.assertEqual((data["season"], data["rankSources"]["season"]), (2027, 2027))

    def test_notes_are_retired_none_bundled_files_only_counted(self):
        """Owner decision 2026-11-30: no note text reaches the page or the
        Ask AI prompt, whatever its season; the files are only counted."""
        make_root(self.root)
        self.put("data/notes/Old Guy.md", "**Old Guy** (KC, WR, bye 5) · as of 2025-09-01\n\nOld.\n")
        self.put("data/notes/No Date.md", "**No Date** (KC, WR)\n\nUndated.\n")
        self.put("data/notes/Tyler Warren.md", "**Tyler Warren** (IND, TE, bye 11) · as of "
                 "2026-09-05\n\nBuy him.\n\n**Draft take:** round 7.\n")
        text, data = build(self.root)
        self.assertEqual(data["notes"], {})
        self.assertTrue(data["notesRetired"])
        self.assertEqual((data["notesSeason"], data["notesFiles"], data["notesPrevSeason"],
                          data["notesUndated"]), (2026, 4, 1, 1))
        self.assertNotIn("notesDropped", data)
        for words in ("Backup behind Cam Skattebo", "Draft take", "Buy him"):
            self.assertNotIn(words, text)
        # data/notes/ is still an input (its headers are a team source).
        self.assertIn("data/notes/", {f["path"] for f in data["manifest"]["files"]})
        self.set_season(2027, "2027-08-30T10:00:00+00:00")
        _, data = build(self.root)
        self.assertEqual((data["notes"], data["notesPrevSeason"]), ({}, 3))

    def test_this_season_note_header_is_still_a_team_source(self):
        make_root(self.root)
        self.put("data/ranks/std_with_depth.csv", HDR + ",Moved Guy,KC,5,WR,,,\n")
        self.put("data/notes/Moved Guy.md", "**Moved Guy** (DAL, WR, bye 10) · as of 2026-09-03\n")
        _, data = build(self.root)
        guy = self.player(data, "Moved Guy")
        self.assertEqual((guy["team"], guy["teamSrc"], guy["teamAsof"]), ("DAL", "note", "2026-09-03"))
        self.assertEqual(data["notes"], {})

    def test_previous_season_note_is_not_a_team_source(self):
        make_root(self.root)
        self.put("data/ranks/std_with_depth.csv", HDR + ",Moved Guy,KC,5,WR,,,\n")
        self.put("data/notes/Moved Guy.md", "**Moved Guy** (DAL, WR, bye 10) · as of 2025-09-01\n")
        _, data = build(self.root)
        guy = self.player(data, "Moved Guy")
        self.assertEqual((guy["team"], guy["teamSrc"]), ("KC", "carried"))

    def test_gems_current_season_only_and_malformed_lines_skipped(self):
        make_root(self.root)
        _, data = build(self.root)
        self.assertIsNone(data["gems"])                         # no data/gems/ at all
        # Last season's file is never read as this season's.
        self.put("data/gems/gems_2025.jsonl", gem(date="2025-08-20") + "\n")
        _, data = build(self.root)
        self.assertIsNone(data["gems"])
        self.put("data/gems/gems_2026.jsonl", "\n".join([
            gem(),
            gem(player="Tyler Warren Jr.", position="TE"),
            gem(date="2025-12-01"),                  # wrong season inside the file
            gem(claim=""),                           # no claim
            "{not json",
            "[1, 2]",
            ""]) + "\n")
        a, data = build(self.root)
        g = data["gems"]
        self.assertEqual((g["season"], g["file"], g["count"], g["dropped"], g["malformed"]),
                         (2026, "data/gems/gems_2026.jsonl", 2, 2, 2))
        self.assertEqual(sorted(g["byName"]), ["Najee Harris", "Tyler Warren"])
        entry = g["byName"]["Najee Harris"][0]
        self.assertEqual(set(entry), {"claim", "mechanism", "source_date", "permalink",
                                      "source_type", "status", "team", "position"})
        self.assertEqual(entry["source_date"], "2026-08-20")
        self.assertIn("data/gems/gems_2026.jsonl", {f["path"] for f in data["manifest"]["files"]})
        b, _ = build(self.root)
        self.assertEqual(a, b)                                  # still reproducible

    def test_gems_with_null_quotes_build_identically_with_or_without_the_local_quotes(self):
        """The committed log has quote null; quotes live in a gitignored
        sidecar (engine/reddit-scraper/corpus/gem_quotes_<season>.jsonl).
        A fresh clone (no sidecar) and a machine with it build the same bytes,
        and a log that carries quotes builds the same bundle too."""
        make_root(self.root)
        self.put("data/gems/gems_2026.jsonl", gem(quote=None) + "\n")
        fresh, data = build(self.root)
        entry = data["gems"]["byName"]["Najee Harris"][0]
        self.assertNotIn("quote", entry)
        self.assertEqual(entry["claim"], "Takes the passing-down work")
        self.assertNotIn("null", json.dumps(entry))
        os.makedirs(os.path.join(self.root, "engine", "reddit-scraper", "corpus"), exist_ok=True)
        self.put(os.path.join("engine", "reddit-scraper", "corpus", "gem_quotes_2026.jsonl"),
                 json.dumps({"id": "g1", "quote": "he is the third-down back"}) + "\n")
        with_sidecar, _ = build(self.root)
        self.assertEqual(fresh, with_sidecar, "the local quotes file never reaches the bundle")
        self.put("data/gems/gems_2026.jsonl", gem(quote="he is the third-down back") + "\n")
        _, quoted = build(self.root)
        self.assertEqual(quoted["gems"]["byName"], data["gems"]["byName"], "quotes are never bundled")

    def test_season_named_sidecars_follow_the_board_season_with_fallback(self):
        make_root(self.root)
        room = ("name,pos,team,room_rank,room_ahead,room_ahead_gap,room_behind,"
                "room_behind_gap,rook_pick,rook_name,board_sha256\n"
                "Najee Harris,RB,NYG,{r},Cam Skattebo,,,,,,\n")
        self.put(os.path.join(MKT, "position_room_2026.csv"), room.format(r=2))
        self.put(os.path.join(MKT, "position_room_2027.csv"), room.format(r=3))
        self.set_season(2027, "2027-08-30T10:00:00+00:00")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            _, data = bd.build_bundle(self.root, quiet=True)
        self.assertEqual(self.player(data, "Najee Harris")["room"]["rank"], 3)
        self.assertEqual(self.player(data, "Najee Harris", "PPR").get("room"), None)
        os.remove(os.path.join(self.root, MKT, "position_room_2027.csv"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            _, data = bd.build_bundle(self.root, quiet=True)
        self.assertEqual(self.player(data, "Najee Harris")["room"]["rank"], 2)
        self.assertIn("falling back to engine/league-sim/data/market/position_room_2026.csv",
                      out.getvalue())
        self.assertTrue(any("position_room_2026.csv" in w for w in data["checks"]["seasonFiles"]))

    def test_last_season_usage_fields_are_season_neutral_and_name_their_season(self):
        make_root(self.root)
        opp = ("name,pos,ep_std,ppg_std,gapc_std,ep_half,ppg_half,gapc_half,ep_ppr,ppg_ppr,gapc_ppr,td_luck_pg,games\n"
               "Cam Skattebo,RB,{e},11.0,0.5,12,12,0.5,13,13,0.5,0.1,{g}\n")
        self.put(os.path.join(MKT, "opportunity_2025.csv"), opp.format(e=10, g=8))
        self.put(os.path.join(MKT, "opportunity_2026.csv"), opp.format(e=14, g=16))
        _, data = build(self.root)                # 2026 board: last season is 2025
        cam = self.player(data, "Cam Skattebo")
        self.assertEqual((data["prevSeason"], cam["gPrev"], cam["ppgPrev"]), (2025, 8, 11.0))
        self.assertNotIn("g25", cam)
        self.assertNotIn("ppg25", cam)
        self.set_season(2027, "2027-08-30T10:00:00+00:00")
        _, data = build(self.root)                # 2027 board: 2026 usage
        self.assertEqual((data["prevSeason"], self.player(data, "Cam Skattebo")["gPrev"]), (2026, 16))

    def test_league_block_is_bundled(self):
        league = {"teams": 12, "rounds": 16, "my_slot": 11, "scoring_format": "std"}
        make_root(self.root, league=league)
        _, data = build(self.root)
        self.assertEqual(data["league"], league)
        self.assertIn("data/draft_league.json", {f["path"] for f in data["manifest"]["files"]})

    def test_league_file_is_bundled_verbatim_with_keepers_pick_owners_and_lineup(self):
        league = {"season": 2026, "teams": 2, "rounds": 2, "keepers": 1,
                  "pick_owners": [7, 3, 3, 7], "pick_order": [7, 3],
                  "lineup": {"QB": 1, "RB/WR": 1, "BE": 0}, "starters": {"QB": 1, "RB/WR": 1},
                  "flex": [{"slot": "RB/WR", "count": 1, "eligible": ["RB", "WR"]}],
                  "unknown_future_field": {"x": [1]}}
        make_root(self.root, league=league)
        _, data = build(self.root)
        self.assertEqual(data["league"], league)

    def test_rules_file_is_bundled_verbatim_and_listed(self):
        make_root(self.root)
        _, without = build(self.root)
        self.assertIsNone(without["rules"])
        rules = {"schema": "ffda-draft-rules/1", "version": "t1", "rules": []}
        with open(os.path.join(self.root, "data", "draft_rules.json"), "w") as f:
            json.dump(rules, f)
        _, data = build(self.root)
        self.assertEqual(data["rules"], rules)
        self.assertIn("data/draft_rules.json", {f["path"] for f in data["manifest"]["files"]})
        self.assertNotEqual(data["build"]["contentHash"], without["build"]["contentHash"])


if __name__ == "__main__":
    unittest.main()
