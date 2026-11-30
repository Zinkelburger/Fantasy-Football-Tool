import sys, numpy as np, polars as pl
C = 'engine/weekly/cache/'
YEARS = range(2021, 2026)

games, stats = [], []
for y in YEARS:
    p = pl.read_parquet(f'{C}pbp_{y}.parquet', columns=['game_id','season','week','home_team','away_team','home_score','away_score','weather','roof','wind','temp','season_type'])
    games.append(p.filter(pl.col('season_type') == 'REG').unique('game_id'))
    stats.append(pl.read_parquet(f'{C}player_stats_{y}.parquet').filter(pl.col('season_type') == 'REG'))
g = pl.concat(games)
w = pl.col('weather').fill_null('').str.to_lowercase()
g = g.with_columns(
    wind_mph=pl.coalesce(pl.col('wind'), w.str.extract(r'wind:\s*[a-z]*\s*(\d+)', 1).cast(pl.Int32, strict=False)),
    calm_txt=w.str.contains('calm'),
    rain=w.str.contains(r'\brain|shower|drizzle|thunder|storm') & ~w.str.contains(r'chance|0%|no rain'),
    snow=w.str.contains('snow'),
    indoors=pl.col('roof').is_in(['dome', 'closed']),
).with_columns(wind_mph=pl.when(pl.col('calm_txt') & pl.col('wind_mph').is_null()).then(0).otherwise(pl.col('wind_mph')))

def bucket(df):
    return df.with_columns(cond=pl.when(pl.col('indoors')).then(pl.lit('indoors'))
        .when(pl.col('wind_mph').is_null()).then(pl.lit('outdoor, wind unknown'))
        .when(pl.col('wind_mph') >= 20).then(pl.lit('wind 20+'))
        .when(pl.col('wind_mph') >= 15).then(pl.lit('wind 15-19'))
        .otherwise(pl.lit('outdoor <15')))

s = pl.concat(stats, how='diagonal_relaxed')
# kicker points, ESPN-style default
kp = (pl.col('pat_made').fill_null(0) - pl.col('pat_missed').fill_null(0) - pl.col('fg_missed').fill_null(0)
      + 3*(pl.col('fg_made_0_19').fill_null(0)+pl.col('fg_made_20_29').fill_null(0)+pl.col('fg_made_30_39').fill_null(0))
      + 4*pl.col('fg_made_40_49').fill_null(0) + 5*(pl.col('fg_made_50_59').fill_null(0)+pl.col('fg_made_60_').fill_null(0)))
s = s.with_columns(pts=pl.when(pl.col('position') == 'K').then(kp).otherwise(pl.col(sys.argv[1] if len(sys.argv) > 1 else 'fantasy_points')))
s = s.filter(pl.col('position').is_in(['QB','RB','WR','TE','K'])).select('player_id','position','season','game_id','team','pts')

# D/ST by team-game (sacks, INT, FR, def/ST TDs, safeties, points-allowed tiers; no yardage tiers)
d = pl.concat(stats, how='diagonal_relaxed').group_by('season','game_id','team').agg(
    (pl.col('def_sacks').fill_null(0).sum()
     + 2*pl.col('def_interceptions').fill_null(0).sum() + 2*pl.col('fumble_recovery_opp').fill_null(0).sum()
     + 6*(pl.col('def_tds').fill_null(0).sum() + pl.col('special_teams_tds').fill_null(0).sum())
     + 2*pl.col('def_safeties').fill_null(0).sum()).alias('base'))
opp = g.select('game_id', pl.col('home_team').alias('team'), pl.col('away_score').alias('pa')).vstack(
      g.select('game_id', pl.col('away_team').alias('team'), pl.col('home_score').alias('pa')))
d = d.join(opp, on=['game_id','team']).with_columns(pts=pl.col('base') + pl.when(pl.col('pa')==0).then(5)
    .when(pl.col('pa')<=6).then(4).when(pl.col('pa')<=13).then(3).when(pl.col('pa')<=17).then(1)
    .when(pl.col('pa')<=27).then(0).when(pl.col('pa')<=34).then(-1).when(pl.col('pa')<=45).then(-3).otherwise(-5))
d = d.select(pl.col('team').alias('player_id'), pl.lit('DST').alias('position'), 'season','game_id','team','pts')

a = pl.concat([s, d.with_columns(pl.col('pts').cast(pl.Float64))], how='diagonal_relaxed')
a = a.with_columns(n=pl.len().over('player_id','season'), tot=pl.col('pts').sum().over('player_id','season'))
a = a.filter(pl.col('n') >= 6).with_columns(base=(pl.col('tot')-pl.col('pts'))/(pl.col('n')-1))
floor = {'QB':10,'RB':6,'WR':6,'TE':4,'K':0,'DST':-99}
a = a.filter(pl.col('base') >= pl.col('position').replace_strict(floor, return_dtype=pl.Float64))
a = bucket(a.join(g.select('game_id','wind_mph','rain','snow','indoors'), on='game_id'))

rng = np.random.default_rng(0)
def eff(df):
    gid = df['game_id'].to_numpy(); act = df['pts'].to_numpy(); base = df['base'].to_numpy()
    u, inv = np.unique(gid, return_inverse=True)
    A = np.bincount(inv, act); B = np.bincount(inv, base)
    est = A.sum()/B.sum()-1
    bs = [ (A[i].sum()/B[i].sum()-1) for i in (rng.integers(0, len(u), len(u)) for _ in range(2000)) ]
    lo, hi = np.percentile(bs, [5, 95])
    return f'{est*100:+5.1f}% [{lo*100:+.0f},{hi*100:+.0f}] n={len(df)} g={len(u)}'

conds = ['indoors','outdoor <15','wind 15-19','wind 20+']
print('effect vs own leave-one-out season avg, 90% game-bootstrap CI, 2021-2025 REG')
for pos in ['QB','RB','WR','TE','K','DST']:
    x = a.filter(pl.col('position')==pos)
    print(f'\n{pos}')
    for c in conds: print(f'  {c:14} {eff(x.filter(pl.col("cond")==c))}')
    print(f'  {"wind 15+":14} {eff(x.filter(pl.col("wind_mph")>=15, ~pl.col("indoors")))}')
    print(f'  {"rain":14} {eff(x.filter(pl.col("rain"), ~pl.col("indoors")))}')
    print(f'  {"snow":14} {eff(x.filter(pl.col("snow"), ~pl.col("indoors")))}')
print('\ngames:', g.height, 'outdoor wind unknown:', g.filter(~pl.col('indoors'), pl.col('wind_mph').is_null()).height,
      'wind15+:', g.filter(~pl.col('indoors'), pl.col('wind_mph')>=15).height, 'rain:', g.filter(~pl.col('indoors'), pl.col('rain')).height,
      'snow:', g.filter(~pl.col('indoors'), pl.col('snow')).height)
