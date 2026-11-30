"""Pick the Family QB pos_bias that reproduces the 2026 league's QB slide
(QBs taken after pick 72 went ~22 picks later than ADP). Family-only
drafts, 2020-2025, 60 drafts per season per bias."""
import sys, random, statistics as st
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'engine' / 'league-sim'))
from simfl.config import DEFAULT_LEAGUE as LG
from simfl.montecarlo import get_pool
from simfl.draft import run_draft
from simfl.models import Team
from simfl.strategies import Family
import sys as _s
for bias in [float(x) for x in _s.argv[1:]] or (1.08, 1.2, 1.3, 1.4):
    late, all_ = [], []
    for year in range(2020, 2026):
        pool, _ = get_pool(year)
        for k in range(20 if len(_s.argv) > 1 else 60):
            rng = random.Random(k)
            teams = [Team(idx=i, name=str(i), strategy=Family(pos_bias={"QB": bias, "RB": 1.05, "TE": 1.02})) for i in range(12)]
            for pk, t, p in run_draft(pool, teams, LG, rng):
                if p.pos == 'QB' and p.adp is not None:
                    all_.append(pk - p.adp)
                    if pk > 72: late.append(pk - p.adp)
    print(f'QB bias {bias}: QBs picked after 72: mean pick-ADP {st.mean(late):+.1f} (n={len(late)}); all QBs {st.mean(all_):+.1f}')
