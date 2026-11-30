# Draft-card gate backtest (2026-11-30)

Which of the draft card's lineup gates should ship in 2027. Read
`PREREGISTRATION.md` (the rule, written before any result) and
`VERDICT.md` (the answer). `out/report.md` has every table the analysis
produces; `out/summary.json` every number.

## What it does

- **Hero**: the card's top recommendation at each pick, from `card_port.py`,
  a line-for-line port of `cardEngine()` in `webapp/app.js` (board order
  plus the gate switches in `data/draft_rules.json`, rules version
  2026-11-30.1). `card_top_fast` is an early-exit twin the simulation uses;
  it must agree with the port everywhere.
- **Cross-check**: `xcheck.py` runs the real app's `decisionCard()` under
  node (`xcheck_js.cjs`) on random simulated states and every pick of the
  league's six real drafts, for every gate configuration the app can
  express, and also the rules file exactly as it stands. Any disagreement
  between app, port and fast twin fails it. Result in
  `out/xcheck_report.json` (with the sha256 of the `app.js` it checked).
- **League**: the owner's format (`simfl.config.OWNER_LEAGUE`): 12 teams,
  16 rounds, standard scoring, QB/RB×2/WR×2/flex/TE/K/D-ST, bench 7. D/ST is
  new to the simulator (`simfl/dst.py`: points-allowed tier from final
  scores plus a constant, because no play-by-play is stored for 2014-2025).
- **Rooms** (`rooms.py`): calibrated noisy family bots and sharp board-order
  bots on FFC ADP (2014-2025), bots in the order this league actually
  drafted (2020-2025), and 2025-only ESPN and Sleeper rooms.
- **Arms** (`arms.py`): plain board order, the simulator's old baseline, the
  shipped switches, all gates, each gate alone, all minus each, parameter
  sweeps (QB earliest and latest round, backup hold, K/D-ST tail, kicker
  priced on the board, TE deadline), and (addition 2) the board priced by
  FFC, ESPN or their mean, 2020-2025.
- **Statistics** (`analyze.py`): season is the unit; Student-t intervals over
  season means, exact sign-flip p-values, 2014-19 and 2020-25 separately,
  simulation noise against season-to-season spread, and the preregistered
  verdict applied mechanically.

## Rerun everything (one command, from the repo root)

    research/draft_card_backtest/run_all.sh [workers]

which runs, in order: the tests, the board-price table, the gate
simulations (`run.py`, resumable; raw lines in `results/`, gitignored), the
board-price simulations (`run.py --set board` into `results_board/`), the
analysis, and the cross-check against the current `webapp/app.js`. About
two to three hours with 8 free cores. Check how many cores are free first.

Pieces, if you want one:

    .venv-league-sim/bin/python -m unittest discover -s research/draft_card_backtest -p 'test_backtest.py'
    .venv-league-sim/bin/python research/draft_card_backtest/board_prices.py
    .venv-league-sim/bin/python research/draft_card_backtest/run.py --jobs 8
    .venv-league-sim/bin/python research/draft_card_backtest/run.py --set board --jobs 8
    .venv-league-sim/bin/python research/draft_card_backtest/analyze.py
    .venv-league-sim/bin/python research/draft_card_backtest/xcheck.py --random 2000

## Simulator changes this study made (engine/league-sim/simfl)

All keep every earlier result bit-identical (checked on a fixed set of
hero experiments) except one bug fix:

- `pool._ppg_curve` sorted prior-season totals without a tie-break after a
  polars `group_by`, so `prior_ppg` (and lineup projections) could differ
  between processes. Now sorted by total then player id. Earlier runs that
  put arms in different worker processes were therefore not exactly paired.
- `OWNER_LEAGUE`, `get_pool(..., with_dst=True)`, `simfl/dst.py`; D/ST obeys
  the same endgame rule and cap as K; waivers treat D/ST like K.
- `LeagueConfig.fill_holes_before_week1` (on in `OWNER_LEAGUE`, off by
  default): every team fills empty starting slots from free agents before
  the week-1 lineup. Without it a team that drafted no K or D/ST played
  week 1 with those slots empty, which inflated the fill gate in the first
  run (found by independent verification; `run.py --no-prefill` and
  `OWNER_LEAGUE_NO_PREFILL` reproduce that run sim for sim, kept in
  `results*_noprefill/` and `out_superseded_noprefill/`).
- `simfl/data.py` loaders never download. A missing season raises
  `MissingData` naming the file and the command
  (`cd engine/league-sim && ../../.venv-league-sim/bin/python -m simfl fetch --season Y`).
  Fetching (that command, `fetch_all`, or `fetch=True`) is the only network
  path, and it writes a `<file>.meta.json` sidecar with the retrieval time.
  A season that is not over is written as `weekly_<year>.partial.parquet`
  and refused as a season unless `allow_partial=True`. `python -m simfl
  audit` checks every cached season against `data/market/games.csv`. On
  2026-11-30 all 13 cached seasons (2013-2025) were complete; they predate
  the sidecars, so their retrieval date is shown as file mtime.
- `season.play_season` (everything after the draft) split out of
  `run_season`, same rng stream; `DraftState.order` (the pick log) and
  `DraftState.need_set` (a per-pick cache); the base drafter collects its
  40-name window lazily. Speed only.

## Older work here

`report.txt` and `summary.json` are the 2026-11-28 run that the season
review found unsound (reversed TE gate, no shipped arm, baseline already
gated). Kept because other files cite them. Its scripts are in
`legacy_2026_11_28/` and are not maintained.

## Cross-check log

Each line: date, `webapp/app.js` sha256 (first 16), `data/draft_rules.json`
sha256 (first 16) and version, states × configurations = comparisons, and
the result. The current run's full report is `out/xcheck_report.json`.
Counts-only reruns are logged here and do not change VERDICT.md.

- 2026-11-30 · app.js `95c82f912de8d4a9` · rules `1ca35c566ec176a9` (2026-11-30.3) · 3,170 × 36 = 114,120 · 0 disagreements (app vs port, port vs fast twin), no JS errors, no missing switches. Recorded in VERDICT.md.
- 2026-11-30 · app.js `a7e0b47c6b4e41ed` · rules `92121d6071cf85d1` (2026-11-30.4: corrected evidence text, setup-card summary line; switches and card logic unchanged) · 3,170 × 36 = 114,120 · 0 disagreements, no JS errors, no missing switches; unit tests 23/23.
