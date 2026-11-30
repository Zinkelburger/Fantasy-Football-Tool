"""League.draft_settings: the draft tool's league shape from a canned
2026 mSettings payload (engine/fixtures/espn_draft_settings_2026.json).
No network: League.get is patched."""
import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from espn_league import League, draft_settings_from_payload

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "espn_draft_settings_2026.json"


class DraftSettingsTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads(FIXTURE.read_text())

    def test_2026_league_shape(self):
        d = draft_settings_from_payload(self.payload, team_id=1)
        self.assertEqual(d["teams"], 12)
        self.assertEqual(d["rounds"], 16)
        self.assertEqual(d["my_slot"], 11)
        self.assertEqual(d["scoring_format"], "std")
        self.assertEqual(d["draft_type"], "SNAKE")
        self.assertEqual(d["pick_order"], [7, 3, 8, 10, 11, 4, 2, 12, 5, 9, 1, 6])
        self.assertEqual(d["draft_date"], "2026-09-06T13:30:00Z")
        self.assertEqual(d["lineup"], {"QB": 1, "RB": 2, "RB/WR": 1, "WR": 2, "TE": 1,
                                       "DST": 1, "K": 1, "BE": 7})
        self.assertEqual(d["bench"], 7)
        self.assertEqual(d["flex"], [{"slot": "RB/WR", "count": 1, "eligible": ["RB", "WR"]}])
        self.assertNotIn("BE", d["starters"])

    def test_ir_is_not_a_draft_round_and_receptions_set_the_format(self):
        p = copy.deepcopy(self.payload)
        p["settings"]["rosterSettings"]["lineupSlotCounts"]["21"] = 2
        p["settings"]["scoringSettings"]["scoringItems"] = [{"statId": 53, "points": 0.5}]
        d = draft_settings_from_payload(p, team_id=1)
        self.assertEqual((d["rounds"], d["ir_slots"], d["scoring_format"]), (16, 2, "half"))

    def test_team_found_from_swid_and_never_echoed(self):
        p = copy.deepcopy(self.payload)
        p["teams"][0]["owners"] = ["{TEST-SWID}"]
        d = draft_settings_from_payload(p, swid="{TEST-SWID}")
        self.assertEqual((d["my_team_id"], d["my_slot"]), (1, 11))
        self.assertNotIn("TEST-SWID", json.dumps(d))

    def test_method_reads_msettings_only(self):
        lg = League.__new__(League)
        lg.team_id, lg.swid = 1, ""
        with patch.object(League, "get", return_value=self.payload) as get:
            d = lg.draft_settings()
        get.assert_called_once_with(["mSettings", "mTeam"])
        self.assertEqual(d["rounds"], 16)


if __name__ == "__main__":
    unittest.main()
