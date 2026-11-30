# 2026 season regrade

Rerunnable grades for the claims checked in `docs/SEASON-REVIEW-2026-11-29.md`
(sections 4 and 5, agenda item 5). One command, run from the repo root:

```
.venv-league-sim/bin/python research/season-review-2026/regrade.py --through-week N
```

`N` defaults to the latest week with ESPN points in the local cache. The command
writes `output/regrade_2026_wk01-<NN>_<YYYY-MM-DD>.md` (readable) and a matching
`.json` (every number plus per-player detail), and prints the markdown. If a
section's inputs are missing it prints `Cannot grade: missing <file>` and the
other sections still run. `--no-write` prints only; `--date` overrides the date
stamp; `--out-dir` writes elsewhere.

**After week 17:** rerun with `--through-week 17` and commit the output (the md and
json in `output/`, never `output/local/`). Sections 2 and 3 are labelled provisional
until then. Run it only after the weekly refresh has finished (check the mtimes of
the caches below): the first 2026-11-30 output was built while the caches were being
refreshed to week 12 and moved D/ST from .295 to .372 and Questionable n from 62 to 107.

**Determinism.** Every bootstrap is seeded and its inputs are sorted (no set,
dict-hash or polars join order feeds a sample), so two runs give byte-identical
files whatever `PYTHONHASHSEED` is. Check with:

```
.venv-league-sim/bin/python research/season-review-2026/test_determinism.py --through-week N
```

It runs the regrade twice into temp dirs (PYTHONHASHSEED 1 and 12345) and diffs
every file; it writes nothing in the repo. CI runs it too (`tests/run_python_suites.py`):
on a clone without the gitignored `engine/weekly/cache/espn_points/` it is
skipped with that reason and exits 0; with the cache it runs in full.

**Privacy (public repo).** Section 6 needs the owner's weekly scores and start/bench
choices. The committed md/json keep only aggregates (weeks graded, total rule −
actual, number of start/sit differences, starters with no score). The per-week
detail goes to `output/local/`, which `.gitignore` in this folder excludes.

## Frozen draft-day record

`marks_draftday_2026-09-06.csv` and `board_draftday_2026-09-06.csv` come from
`freeze_draftday_marks.py`, which reads the `fmarks` object and STD board inside
`webapp/data/players-data.js` at commit **84bc6ab** (2026-09-06, the last build
before the league draft) with `git show`. They are the marks the owner actually
saw. The working-tree `findings_marks_2026.csv` was regenerated on 2026-11-26 and
is not a pre-season record. Do not edit these three files.

## Sections

| # | Module | Claim checked | Inputs |
|---|---|---|---|
| 1 | `grade_marks.py` | Draft-day buy/fade marks (findings 10, 13, 14, 16, 17, 18, 33): buys beat, fades fall short of, unmarked same-position players within ±12 picks of FFC ADP (min 3 neighbours). ±6 and ±24 as sensitivity; unmarked-vs-own-neighbours coin-flip reference; results with the both-buy-and-fade players included and excluded; a coverage table (finding × direction × position: marks, scored, no FFC ADP, too few neighbours). At ±12 only 81 of 180 marks are scorable (no QB mark, no finding-14 mark). | frozen CSVs; ESPN points* |
| 2 | `grade_wr_archetypes.py` | Backlog B11, findings 08–10: bad-team WR1s hit (top-24) ≥40%, fallen studs bust (outside WR45) ≥50%. The findings never wrote a 2026 list; cohorts are rebuilt with `scripts/wr_archetypes.py`'s flag rules from the frozen board, 2024/25 finishes (`simfl.build_pool`, offline caches) and 2025 win% (nflverse pbp). | frozen board; `engine/league-sim/data/weekly_2024/2025.parquet`, `adp_*.json`, `byes_*.json`; `engine/weekly/cache/pbp_2025.parquet`*; ESPN points* |
| 3 | `grade_momentum.py` | Finding 15: last-3-weeks PPG adds nothing beyond season-to-date PPG. In-season analogue: partial r of last-3 with next-3 given to-date, pooled and per position, player-clustered bootstrap. The season-level test (2026 last-4 weeks vs full season → 2027) is a stub until January 2028. | ESPN points*; nflverse stats/snaps* to tell a sat-out zero from a played zero |
| 4 | `grade_injuries.py` | Finding 21: Questionable plays 69% (QB 47%, TE 74%) at 0.83× own baseline (QB 0.88, TE 0.76). Same method as `analysis/injury_model.py`. | `data/weekly/injuries_2026.csv` (or `engine/weekly/cache/injuries_2026.parquet`*); `engine/weekly/cache/player_stats_2026.parquet`*, `snaps_2026.parquet`* |
| 5 | `grade_dst.py` | Finding 27: lower opponent implied total ↔ more D/ST points, within-week Spearman .304. Main uses closing lines only (played rows of `lines_2026.csv`); pregame snapshots reported separately. | `data/weekly/lines_2026.csv`; ESPN DST and ALL files* |
| 6 | `grade_lineups.py` | "Start the higher-ECR player" vs actual starters vs hindsight optimum, point totals only. Weeks without an ECR snapshot cannot be graded. Committed output is aggregate only; per-week detail and starters with no score (with a bye check) go to `output/local/`. | `engine/weekly/cache/season_log_2026.sqlite3`*; `data/weekly/ecr_2026_wkNN.csv`*; `engine/weekly/cache/schedules_2026.parquet`* |

\* gitignored local cache: present only on the machine that ran the weekly
engine. ESPN points are `engine/weekly/cache/espn_points/2026_wkNN_{ALL,DST}.json`.
`common.py` holds the shared helpers (paths, name normalization, Wilson and
bootstrap intervals, correlations).

## Data quirks the grades handle

- ESPN's `espn_actual` is null only on a bye. A player who sat out scores 0, so
  ESPN alone cannot mark a did-not-play. Section 4 uses nflverse stats rows (and
  snaps as a cross-check); section 3 counts a zero as a game only where the nflverse
  caches show he played, and reports the ESPN-only design (every zero a game) as
  its sensitivity.
- The week-6 DST file was fetched before kickoff (all null) and weeks 7+ have no DST
  file. The ALL files carry the same 32 D/ST rows (identical in weeks 1–5), so
  section 5 falls back to them.
- `lines_2026.csv` rows with `played == false` are pregame snapshots; section 5's
  main number uses closing (played) lines only and lists any pregame weeks separately.

## Reporting rules

Grade full lists, state n, give Wilson intervals for rates and bootstrap intervals
for residuals and correlations, never turn a point gap into a win probability, and
say "cannot grade" where data are missing instead of substituting.
