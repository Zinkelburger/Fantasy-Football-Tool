#!/usr/bin/env python3
"""Save league data (weeks 1-15, ESPN GETs only) to a directory OUTSIDE this
public repo, for forensics.py. No cookies, names of people or league id are saved.
  .venv-league-sim/bin/python research/season-review-2026/draft_forensics/fetch_private.py RAW_DIR
"""
import json, sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'engine/weekly'))
import common
common.save_season_shape=lambda *a,**k:None
from espn_league import League
d = Path(sys.argv[1]).resolve()
if REPO in d.parents: sys.exit('RAW_DIR must be outside the repo')
d.mkdir(parents=True, exist_ok=True); out = str(d) + '/'
L = League(2026)
def w(n,o): json.dump(o,open(out+n,'w'))
s=L.settings(); w('teams.json',{'my':s['my_team_id'],'slots':s['slots'],'teams':[{'id':t['id'],'record':t['record']} for t in s['teams']],'seeding':s['playoff_seeding']})
w('schedule.json',L.schedule()); w('draft.json',L.draft_picks())
for k in range(1,16):
    r=L.rosters(k); w(f'ros{k:02d}.json',{str(t):[{x:p[x] for x in('id','name','pos','team','slot_name','espn_actual','injury','acquisition','eligible_slots')} for p in ps] for t,ps in r.items()})
    pp=L.player_points(k,limit=1500); w(f'pts{k:02d}.json',[{x:p[x] for x in('id','name','pos','team','espn_actual','on_team_id')} for p in pp])
    print(k,sum(len(v) for v in r.values()),len(pp),sum(p['espn_actual'] is not None for p in pp))
