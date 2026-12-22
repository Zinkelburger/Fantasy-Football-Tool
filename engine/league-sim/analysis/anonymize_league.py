"""Strip who-is-who from an ESPN league export before it is written here.

This repo is public. The analysis needs picks, rosters, records and settings;
it never needs the league's name or id, team names, logos, or members' account
ids. Teams become "Team <id>", which is stable across seasons because ESPN
keeps the team id. `fetch_espn.py` calls scrub() on every download.

Run (rewrites data/espn/league_*.json in place; safe to repeat):
  python engine/league-sim/analysis/anonymize_league.py
"""

import json
from pathlib import Path

ESPN = Path(__file__).resolve().parent.parent / "data" / "espn"

# Any key that names or identifies a person, wherever it appears.
PERSON_KEYS = {"memberId", "owners", "primaryOwner", "members", "invitedMembers",
               "displayName", "firstName", "lastName", "notificationSettings"}


def _drop(o):
    if isinstance(o, dict):
        return {k: _drop(v) for k, v in o.items() if k not in PERSON_KEYS}
    return [_drop(v) for v in o] if isinstance(o, list) else o


def scrub(league: dict) -> dict:
    d = _drop(league)
    d["id"] = 0
    if "settings" in d:
        d["settings"]["name"] = "League"
    for t in d.get("teams", []):
        for k in ("logo", "logoType", "location", "nickname"):
            t.pop(k, None)
        t["name"], t["abbrev"] = f"Team {t['id']}", f"T{t['id']}"
    return d


if __name__ == "__main__":
    for path in sorted(ESPN.glob("league_*.json")):
        path.write_text(json.dumps(scrub(json.loads(path.read_text())), separators=(",", ":")))
        print("scrubbed", path.name)
