"""Dump 300 real mid-draft states from simulated drafts, run the Python
ports and the JS originals (xcheck_js.cjs) on them, and compare."""
import sys, json, random, subprocess, math
from pathlib import Path
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(REPO / 'engine' / 'league-sim'))
(HERE / 'out').mkdir(exist_ok=True)
import rules
from simfl.config import DEFAULT_LEAGUE as LG
from simfl.montecarlo import get_pool
from simfl.draft import DraftState, snake_order
from simfl.strategies import make
cases, py = [], []
for year in (2015, 2019, 2024):
    pool, _ = get_pool(year)
    for k in range(100):
        rng = random.Random(k)
        teams = [__import__('simfl.models', fromlist=['Team']).Team(idx=i, name=str(i), strategy=make('family')) for i in range(12)]
        st = DraftState(pool, LG, teams)
        stop = rng.randrange(1, 170)
        for seat in snake_order(12, 15)[:stop]:
            t = teams[seat]; st.overall_pick += 1
            p = t.strategy.pick(st, t, rng); st.take(p); t.roster.append(p)
        N = st.overall_pick + 1
        slot = snake_order(12, 15)[N - 1] + 1
        follow = rules.next_pick_for_team(slot, 12, N)
        av = rules.bot_pool(st)
        counts = rules.team_counts(st)
        end = min(follow - 1, 180)
        gone = rules.predict_draft(av, counts, N + 1, end, 12, 15)
        wc = [[pos, rng.uniform(1, 200), rng.choice([None, rng.uniform(1, 260)])] for pos in ('QB','RB','WR','TE')]
        cases.append(dict(avail=av, counts=counts, start=N + 1, end=end, teams=12, rounds=15, wc=wc))
        py.append(dict(gone=sorted(gone), wc=[rules.wait_cost(rules.WEBAPP_FITS, *w) for w in wc]))
json.dump(cases, open(HERE / 'out' / 'xcheck_cases.json', 'w'))
js = json.loads(subprocess.check_output(['node', str(HERE / 'xcheck_js.cjs'), str(HERE / 'out' / 'xcheck_cases.json')]))
bad_g = sum(a['gone'] != b['gone'] for a, b in zip(py, js))
bad_w = sum(any(abs(x - y) > 1e-6 for x, y in zip(a['wc'], b['wc'])) for a, b in zip(py, js))
print(f'{len(cases)} states: predictDraft mismatches {bad_g}, waitCost mismatches {bad_w}')
