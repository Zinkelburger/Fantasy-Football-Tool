"""The props loader's limits, with a fake API. Nothing here can reach the network."""
import json
import os
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import odds_props as op

NOW = datetime(2030, 10, 3, 12, tzinfo=timezone.utc)
GAMES = {("PHI", "BUF"), ("KC", "DEN")}
EVENTS = [{"id": "e1", "away_team": "Philadelphia Eagles", "home_team": "Buffalo Bills",
           "commence_time": "2030-10-06T17:00:00Z"},
          {"id": "e2", "away_team": "Kansas City Chiefs", "home_team": "Denver Broncos",
           "commence_time": "2030-10-06T20:25:00Z"},
          {"id": "next", "away_team": "Dallas Cowboys", "home_team": "New York Giants",
           "commence_time": "2030-10-13T17:00:00Z"}]


class FakeApi:
    def __init__(self, left=500, used=6, fail_on=None, events=EVENTS):
        self.left, self.used, self.fail_on, self.events, self.paid = left, used, fail_on, events, []
        self.markets, self.keep_books = [], False

    def __call__(self, path, key, **params):
        if path == "events":
            return self.events, {} if self.left is None else {"x-requests-remaining": str(self.left)}
        event_id = path.split("/")[1]
        self.paid.append(event_id)
        self.markets.append(params["markets"])
        if event_id == self.fail_on:
            raise RuntimeError("Odds API HTTP 500")
        e = next(e for e in self.events if e["id"] == event_id)
        head = {} if self.used is None else {"x-requests-last": str(self.used)}
        return (e if self.keep_books else {**e, "bookmakers": []}), head


class SlowApi(FakeApi):
    """Slow enough that two runs overlap, and it counts the key's credits down."""

    def __call__(self, path, key, **params):
        out = super().__call__(path, key, **params)
        if path != "events":
            self.left -= self.used
        time.sleep(0.1)
        return out


class LoaderTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = {"ODDS_PROPS_ENABLED": "1", "ODDS_API_KEY": "SECRET-KEY", "ODDS_PROPS_MONTHLY_CREDITS": ""}
        for p in (mock.patch.object(op, "DIR", Path(tmp.name) / "props"),
                  mock.patch.object(op, "week_games", lambda s, w, t=None: {g for g in GAMES if not t or t & set(g)}),
                  mock.patch.object(op, "load_env", dict), mock.patch.dict(os.environ, env),
                  mock.patch("urllib.request.urlopen", side_effect=AssertionError("network"))):
            p.start()
            self.addCleanup(p.stop)

    def run_fetch(self, api, now=NOW, **kw):
        return op.fetch(2030, 5, get=api, now=now, **kw)

    def refused(self, api, text, **kw):
        with self.assertRaisesRegex(op.Refused, text):
            self.run_fetch(api, **kw)
        self.assertEqual(api.paid, [])

    def test_off_by_default(self):
        api = FakeApi()
        with mock.patch.dict(os.environ, {"ODDS_PROPS_ENABLED": ""}):
            self.refused(api, "off")
        self.assertEqual(op.spent_this_month(NOW), 0)

    def test_buys_only_this_weeks_games_and_keeps_the_ledger(self):
        api = FakeApi()
        r = self.run_fetch(api)
        self.assertEqual((api.paid, r["saved"], r["credits"], r["error"]), (["e1", "e2"], 2, 12, None))
        self.assertEqual(op.spent_this_month(NOW), 12)
        self.assertEqual(set(op.snapshots(2030, 5)), GAMES)

    def test_team_filter(self):
        api = FakeApi()
        self.run_fetch(api, teams={"DEN"})
        self.assertEqual(api.paid, ["e2"])

    def test_markets_not_posted_are_refunded(self):
        self.run_fetch(FakeApi(used=2))
        self.assertEqual(op.spent_this_month(NOW), 4)

    def test_same_game_is_not_bought_twice_in_twelve_hours(self):
        self.run_fetch(FakeApi())
        api = FakeApi()
        r = self.run_fetch(api, now=NOW.replace(hour=20))
        self.assertEqual((api.paid, len(r["skipped"])), ([], 2))
        self.assertEqual(op.spent_this_month(NOW), 12)

    def test_started_games_are_skipped(self):
        api = FakeApi()
        r = self.run_fetch(api, now=datetime(2030, 10, 6, 18, tzinfo=timezone.utc))
        self.assertEqual(api.paid, ["e2"])
        self.assertIn("PHI@BUF: already started", r["skipped"])

    def test_run_limit(self):
        self.refused(FakeApi(), "over this run's limit", max_credits=11)

    def test_monthly_budget_holds_across_runs_and_resets(self):
        with mock.patch.dict(os.environ, {"ODDS_PROPS_MONTHLY_CREDITS": "20"}):
            self.run_fetch(FakeApi())
            later = NOW.replace(day=5)
            self.refused(FakeApi(), "month's props budget", now=later)
            self.assertEqual(op.spent_this_month(NOW), 12)
            november = [{**e, "commence_time": "2030-11-06T17:00:00Z"} for e in EVENTS]
            self.assertEqual(self.run_fetch(FakeApi(events=november), now=NOW.replace(month=11))["saved"], 2)

    def test_reserve_for_spreads_and_totals(self):
        self.refused(FakeApi(left=op.RESERVE + 11), "would leave under")
        self.refused(FakeApi(left=None), "did not say")

    def test_a_failure_stops_the_run_and_stays_booked(self):
        events = EVENTS[:2]
        api = FakeApi(fail_on="e1", events=events)
        r = self.run_fetch(api)
        self.assertEqual(api.paid, ["e1"])
        self.assertIn("HTTP 500", r["error"])
        self.assertEqual(op.spent_this_month(NOW), 6)      # the failed game may have been charged

    def test_an_unreadable_ledger_stops_the_fetch(self):
        op.DIR.mkdir(parents=True)
        for text in ("", "{oops", "[]", '{"2030-10": {}}', '{"2030-10": {"spent": "x"}}'):
            with self.subTest(text):
                (op.DIR / "ledger.json").write_text(text)
                self.refused(FakeApi(), "ledger")
                with self.assertRaisesRegex(op.Refused, "ledger"):
                    op.spent_this_month(NOW)
                self.assertEqual((op.DIR / "ledger.json").read_text(), text)

    def test_a_crash_while_saving_the_ledger_leaves_the_old_one(self):
        self.run_fetch(FakeApi())
        before = (op.DIR / "ledger.json").read_text()
        api = FakeApi()
        with mock.patch("os.replace", side_effect=OSError("disk")), self.assertRaises(OSError):
            self.run_fetch(api, now=NOW.replace(day=5))
        self.assertEqual(((op.DIR / "ledger.json").read_text(), api.paid), (before, []))

    def two_runs(self, api):
        errors = []

        def go():
            try:
                self.run_fetch(api)
            except op.Refused as e:
                errors.append(str(e))
        runs = [threading.Thread(target=go) for _ in range(2)]
        [t.start() for t in runs]
        [t.join() for t in runs]
        return errors

    def test_two_runs_at_once_buy_each_game_once(self):
        api = SlowApi()
        self.two_runs(api)
        self.assertEqual(sorted(api.paid), ["e1", "e2"])
        self.assertEqual(op.spent_this_month(NOW), 12)

    def test_two_runs_at_once_keep_the_reserve(self):
        api = SlowApi(left=op.RESERVE + 12)
        with mock.patch.object(op, "MIN_AGE", op.timedelta(0)):       # both want both games
            errors = self.two_runs(api)
        self.assertEqual((api.left, len(errors)), (op.RESERVE, 1))

    def test_reply_is_kept_and_estimate_booked_without_a_cost_header(self):
        for i, used in enumerate(("", None, "n/a")):
            with self.subTest(used):
                now = NOW.replace(day=3 + i)
                r = self.run_fetch(FakeApi(used=used), now=now)
                self.assertEqual((r["saved"], r["credits"]), (2, 12))
                self.assertEqual(op.spent_this_month(NOW), 12 * (i + 1))

    def test_blank_remaining_header_is_refused(self):
        self.refused(FakeApi(left=""), "did not say")

    def test_new_markets_are_bought_and_only_those(self):
        self.run_fetch(FakeApi())
        api = FakeApi(used=1)
        r = self.run_fetch(api, now=NOW.replace(hour=14), markets=op.STANDARD + (op.RECEPTIONS,))
        self.assertEqual((api.paid, api.markets), (["e1", "e2"], [op.RECEPTIONS] * 2))
        self.assertEqual((r["credits"], op.spent_this_month(NOW)), (2, 14))
        self.assertEqual(self.run_fetch(FakeApi(), now=NOW.replace(hour=15))["saved"], 0)

    def test_table_joins_markets_bought_at_different_times(self):
        def ou(line):
            return [{"name": n, "description": "Al Back", "price": -110, "point": line} for n in ("Over", "Under")]

        def api_with(market, line):
            api = FakeApi(used=1, events=[{**EVENTS[0], "bookmakers": [
                {"key": "a", "markets": [{"key": market, "outcomes": ou(line)}]}]}])
            api.keep_books = True
            return api
        self.run_fetch(api_with("player_rush_yds", 40.5), markets=("player_rush_yds",))
        self.run_fetch(api_with(op.RECEPTIONS, 2.5), now=NOW.replace(hour=14), markets=(op.RECEPTIONS,))
        self.run_fetch(api_with("player_rush_yds", 70.5), now=NOW.replace(day=5), markets=("player_rush_yds",))
        with mock.patch.object(op, "positions", lambda s, n: {}):
            rows = op.table(2030, 5)
        self.assertEqual(len(rows), 1)
        self.assertEqual(set(rows[0]["stats"]), {"rush_yds", "receptions"})
        self.assertGreater(rows[0]["stats"]["rush_yds"]["mean"], 70)          # the newer price only
        self.assertEqual(rows[0]["retrieved_at"], "2030-10-03T14:00:00+00:00")  # the older of the two

    def test_key_is_never_saved_or_shown(self):
        self.run_fetch(FakeApi())
        for p in op.DIR.rglob("*.json"):
            self.assertNotIn("SECRET-KEY", p.read_text())
        err = op.urllib.error.HTTPError("https://x/?apiKey=SECRET-KEY", 401, "no", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=err), self.assertRaises(RuntimeError) as c:
            op._get("events", "SECRET-KEY")
        self.assertNotIn("SECRET-KEY", str(c.exception))

    def test_dry_run_makes_no_request(self):
        with mock.patch("sys.argv", ["odds_props.py", "--season", "2030", "--week", "5"]), \
                mock.patch("builtins.print") as out:
            self.assertEqual(op.main(), 0)
        text = " ".join(str(c.args[0]) for c in out.call_args_list)
        self.assertIn("at most 12 credits", text)
        self.assertIn("no request made", text)


if __name__ == "__main__":
    unittest.main()
