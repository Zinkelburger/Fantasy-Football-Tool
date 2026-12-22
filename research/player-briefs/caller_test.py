"""Does what a play-caller did with his backs elsewhere show up on his next team?

    curl -sLo /tmp/all_playcallers.csv https://raw.githubusercontent.com/samhoppen/NFL_public/main/data/all_playcallers.csv
    .venv-league-sim/bin/python research/player-briefs/caller_test.py /tmp/all_playcallers.csv

Team-seasons 2011-2025 whose main caller (12+ games) changed and had called 16+
games for other teams in the five seasons before. Every number is a difference
from the league that season; intervals are bootstraps over the moves. README.md
has the result.
"""
import sys

import nflreadpy as nfl
import numpy as np
import polars as pl

pc=pl.read_csv(sys.argv[1]).filter(pl.col('season')<=2025)
fix={'OAK':'LV','SD':'LAC','STL':'LA','LAR':'LA'}
pc=pc.with_columns(pl.col('team').replace(fix)).filter(pl.col('week')<=18)
s=nfl.load_player_stats(list(range(2009,2026)),summary_level='week').filter(pl.col('season_type')=='REG').with_columns(pl.col('team').replace(fix))
print(sorted(set(pc['team'])-set(s['team'])))
s=s.with_columns(std=pl.col('rushing_yards').fill_null(0)*.1+pl.col('receiving_yards').fill_null(0)*.1+6*(pl.col('rushing_tds').fill_null(0)+pl.col('receiving_tds').fill_null(0)))
key=['season','week','team']
rb=pl.col('position').is_in(['RB','HB','FB'])
g=s.group_by(key).agg(tgt=pl.col('targets').sum(),att=pl.col('attempts').sum(),car=pl.col('carries').sum(),
  rbcar=pl.col('carries').filter(rb).sum(),rbtgt=pl.col('targets').filter(rb).sum(),tetgt=pl.col('targets').filter(pl.col('position')=='TE').sum(),
  rbpts=pl.col('std').filter(rb).sum(),
  leadrb=pl.col('carries').filter(rb).max(),topt=pl.col('targets').max()).join(pc,on=key,how='inner')
print(g.height)
A=lambda d,k:d.group_by(k).agg(n=pl.len(),rbcar=pl.col('rbcar').mean(),rbtgt=pl.col('rbtgt').sum()/pl.col('tgt').sum(),te=pl.col('tetgt').sum()/pl.col('tgt').sum(),
  passr=pl.col('att').sum()/(pl.col('att').sum()+pl.col('car').sum()),lead=pl.col('leadrb').sum()/pl.col('rbcar').sum(),top=pl.col('topt').sum()/pl.col('tgt').sum(),rbpts=pl.col('rbpts').mean())
M=['rbcar','rbtgt','te','passr','lead','top','rbpts']
ts={(r['season'],r['team']):r for r in A(g,['season','team']).iter_rows(named=True)}
lg={y:{m:np.mean([ts[k][m] for k in ts if k[0]==y]) for m in M} for y in range(2009,2026)}
main={}
for r in g.group_by(['season','team','off_play_caller']).len().sort('len').iter_rows(named=True): main[(r['season'],r['team'])]=(r['off_play_caller'],r['len'])
rows=[]
for (y,t),(c,n) in sorted(main.items()):
  if y<2011 or n<12 or (y-1,t) not in main or main[(y-1,t)][0]==c: continue
  d=g.filter((pl.col('off_play_caller')==c)&(pl.col('season')<y)&(pl.col('season')>=y-5)&(pl.col('team')!=t))
  if d.height<16: continue
  # deviations from league season mean, per season weighted
  sub=A(d,['season']).to_dicts(); w=[x['n'] for x in sub]
  rows.append(dict(y=y,t=t,c=c,**{('c_'+m):np.average([x[m]-lg[x['season']][m] for x in sub],weights=w) for m in M},
   **{('p_'+m):ts[(y-1,t)][m]-lg[y-1][m] for m in M},**{('o_'+m):ts[(y,t)][m]-lg[y][m] for m in M}))
print(len(rows),'moves of a caller with 16+ earlier games elsewhere')
rng=np.random.default_rng(1)
def ci(a,b):
  i=rng.integers(0,len(a),(1500,len(a))); r=[np.corrcoef(a[k],b[k])[0,1] for k in i]; return np.percentile(r,[2.5,97.5])
for m in M:
  a,p,o=(np.array([r[k+m] for r in rows]) for k in('c_','p_','o_'))
  X=np.c_[np.ones(len(a)),(a-a.mean())/a.std(),(p-p.mean())/p.std()]; b=np.linalg.lstsq(X,(o-o.mean())/o.std(),rcond=None)[0]
  hi=a>np.quantile(a,2/3);lo=a<np.quantile(a,1/3)
  print(f"{m:6} caller r={np.corrcoef(a,o)[0,1]:+.2f} [{ci(a,o)[0]:+.2f},{ci(a,o)[1]:+.2f}]  team last yr r={np.corrcoef(p,o)[0,1]:+.2f}  joint b={b[1]:+.2f}/{b[2]:+.2f}  outcome top third {o[hi].mean():+.3f} bottom {o[lo].mean():+.3f}")
# baseline: same caller, same team
same=[(ts[(y-1,t)],ts[(y,t)],y) for (y,t),(c,n) in main.items() if y>=2011 and (y-1,t) in main and main[(y-1,t)][0]==c]
print('caller stays, n',len(same),{m:round(float(np.corrcoef([a[m]-lg[y-1][m] for a,b,y in same],[b[m]-lg[y][m] for a,b,y in same])[0,1]),2) for m in M})
