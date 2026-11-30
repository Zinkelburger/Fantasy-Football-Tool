# Marks against draft price

Outputs of `engine/league-sim/analysis/marks_vs_price.py`, the test
written up as finding 42 (`engine/league-sim/findings/42-marks-vs-price.md`):
do the buy/fade marks from findings 10, 16, 17 and 18 predict anything
beyond draft price? 2018–2025 replayed, 2026 held out on the frozen
draft-day marks. Result: none is shown to beat price out of sample.
Finding 16 is a fairly tight null, 17 a near-miss (+6 points a season,
interval crossing zero), 18 uninformative, and 10 (WR 29+) an in-sample
effect. Single marks could only detect about 17–26 points a season.
Every bootstrap is seeded; reruns are byte-identical.

- `results.json` — every table, per group and baseline, with n,
  intervals and per-year means.
- `run_2026-11-30.txt` — the printed tables from the 2026-11-30 run.

Rerun (about 30 seconds):

```bash
cd engine/league-sim
../../.venv-league-sim/bin/python analysis/marks_vs_price.py --boot 2000
```

The 2026 holdout reads ESPN points from the gitignored local cache
`engine/weekly/cache/espn_points/`; rerun after week 17 for the full
season.
