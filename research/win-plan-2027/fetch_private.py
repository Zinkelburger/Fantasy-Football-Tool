#!/usr/bin/env python3
"""Cache this league's 2018-2026 regular seasons OUTSIDE the public repo (ESPN GETs only).

  nice .venv-league-sim/bin/python research/win-plan-2027/fetch_private.py [CACHE_DIR]

Default CACHE_DIR is ~/.cache/ff-win-plan-2027. Never stored: cookies, league id, league, team or
manager names (managers become a salted hash, used only to join seasons). Seasons before 2024 answer only
on ESPN's leagueHistory endpoint, which ignores the week and returns the FINAL roster every time, so weekly
rosters are saved for 2024 on only. Per week: rosters with lineup slots (2024+), and every player's
league-scored points and targets (all seasons). About 250 requests, one at a time.
"""
import hashlib, json, os, sys, time, urllib.error, urllib.request
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "engine/weekly"))
import common
common.save_season_shape = lambda *a, **k: None
from common import ESPN_POSITIONS, ESPN_SLOTS
from espn_league import READ, League
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / ".cache/ff-win-plan-2027").resolve()
if REPO == OUT or REPO in OUT.parents: sys.exit("CACHE_DIR must be outside the repo")
OUT.mkdir(parents=True, exist_ok=True)
salt_f = OUT / "salt"
if not salt_f.exists(): salt_f.write_text(os.urandom(16).hex()); salt_f.chmod(0o600)
SALT = salt_f.read_text()
LAST = {2026: 14}

def get(L, views, week=None, headers=None):
    v = "&".join(f"view={x}" for x in views) + (f"&scoringPeriodId={week}" if week else "")
    base = (f"{READ}/seasons/{L.season}/segments/0/leagues/{L.league_id}?{v}" if L.season >= 2024
            else f"{READ}/leagueHistory/{L.league_id}?seasonId={L.season}&{v}")
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(base, headers=L._headers(headers)), timeout=90) as r:
                d = json.loads(r.read()); time.sleep(.2); return d[0] if isinstance(d, list) else d
        except (urllib.error.URLError, TimeoutError) as e:
            if k == 3: raise SystemExit(f"ESPN {L.season} week {week}: {type(e).__name__}")
            time.sleep(3 * (k + 1))

def stat(p, w):
    for s in p.get("stats", []):
        if s.get("scoringPeriodId") == w and s.get("statSourceId") == 0 and s.get("statSplitTypeId") == 1:
            return s.get("appliedTotal"), (s.get("stats") or {}).get("58"), s.get("proTeamId")
    return None, None, None

for y in range(2018, 2027):
    L = League(y); f = OUT / f"season_{y}.json"
    if not f.exists():
        d = get(L, ["mSettings", "mTeam", "mMatchupScore", "mDraftDetail"])
        s = d["settings"]; swid = L.swid
        h = lambda o: hashlib.sha256((SALT + o).encode()).hexdigest()[:10]
        f.write_text(json.dumps({
            "reg": s["scheduleSettings"]["matchupPeriodCount"],
            "slots": {k: v for k, v in s["rosterSettings"]["lineupSlotCounts"].items() if v},
            "teams": [{"id": t["id"], "mgr": h(sorted(t["owners"])[0]) if t.get("owners") else None,
                       "me": swid in (t.get("owners") or []), "rank": t.get("rankCalculatedFinal"), "seed": t.get("playoffSeed"),
                       "rec": {k: t["record"]["overall"][k] for k in ("wins", "losses", "ties", "pointsFor", "pointsAgainst")},
                       "acq": t["transactionCounter"].get("acquisitions"), "trades": t["transactionCounter"].get("trades")} for t in d["teams"]],
            "sched": [[m["matchupPeriodId"], (m.get("home") or {}).get("teamId"), (m.get("home") or {}).get("totalPoints"),
                       (m.get("away") or {}).get("teamId"), (m.get("away") or {}).get("totalPoints")] for m in d["schedule"]],
            "draft": [[p["overallPickNumber"], p["playerId"], p["teamId"]] for p in d["draftDetail"]["picks"]]}))
    reg = json.loads(f.read_text())["reg"]
    for w in range(1, min(reg, LAST.get(y, 99)) + 1):
        g = OUT / f"wk_{y}_{w:02d}.json"
        if g.exists(): continue
        info, ros = {}, {}
        for t in get(L, ["mRoster"], w)["teams"] if y >= 2024 else []:
            ros[t["id"]] = []
            for e in t.get("roster", {}).get("entries", []):
                p = e["playerPoolEntry"]["player"]; a = stat(p, w)
                info[p["id"]] = [p["fullName"], ESPN_POSITIONS.get(p.get("defaultPositionId")), *a]
                ros[t["id"]].append([p["id"], ESPN_SLOTS.get(e["lineupSlotId"], str(e["lineupSlotId"]))])
        filt = {"players": {"filterSlotIds": {"value": [0, 2, 4, 6, 16, 17]}, "limit": 1500, "offset": 0,
                            "sortPercOwned": {"sortAsc": False, "sortPriority": 1}, "filterStatsForCurrentSeasonScoringPeriodId": {"value": [w]}}}
        k = get(L, ["kona_player_info"], w, {"X-Fantasy-Filter": json.dumps(filt)})
        for pp in k.get("players", []):
            p = pp["player"]; a = stat(p, w)
            if a[0] is not None: info[p["id"]] = [p["fullName"], ESPN_POSITIONS.get(p.get("defaultPositionId")), *a]
        g.write_text(json.dumps({"ros": ros, "info": info}))
    print(y, "weeks", reg, "cached", flush=True)
