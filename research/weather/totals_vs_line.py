import numpy as np, polars as pl
C='engine/weekly/cache/'
g=pl.concat([pl.read_parquet(f'{C}pbp_{y}.parquet',columns=['game_id','season_type','home_score','away_score','weather','roof','wind','total_line','spread_line']).filter(pl.col('season_type')=='REG').unique('game_id') for y in range(2021,2026)])
w=pl.col('weather').fill_null('').str.to_lowercase()
g=g.with_columns(wind_mph=pl.coalesce(pl.col('wind'), w.str.extract(r'wind:\s*[a-z]*\s*(\d+)',1).cast(pl.Int32,strict=False)),
  rain=w.str.contains(r'\brain|shower|drizzle|thunder|storm') & ~w.str.contains(r'chance|0%|no rain'), snow=w.str.contains('snow'),
  indoors=pl.col('roof').is_in(['dome','closed']), resid=pl.col('home_score')+pl.col('away_score')-pl.col('total_line'))
rng=np.random.default_rng(1)
def r(df,lab):
    x=df['resid'].drop_nulls().to_numpy(); bs=[rng.choice(x,len(x)).mean() for _ in range(4000)]
    print(f'{lab:22} n={len(x):4}  line={df["total_line"].mean():5.1f}  actual-minus-line {x.mean():+5.2f} pts  90% [{np.percentile(bs,5):+.1f},{np.percentile(bs,95):+.1f}]  under {np.mean(x<0)*100:.0f}%')
r(g.filter('indoors'),'indoors')
o=g.filter(~pl.col('indoors'))
r(o.filter(pl.col('wind_mph')<10),'outdoor wind <10')
r(o.filter(pl.col('wind_mph').is_between(10,14)),'outdoor wind 10-14')
r(o.filter(pl.col('wind_mph')>=15),'outdoor wind 15+')
r(o.filter(pl.col('wind_mph')>=20),'outdoor wind 20+')
r(o.filter('rain'),'outdoor rain')
r(o.filter('snow'),'outdoor snow')
