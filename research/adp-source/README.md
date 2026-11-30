<!-- Generated: edit readme_template.md, then rerun adp_source_eval.py. Every number comes from that run. -->
# Which ADP source predicts the family league's draft?

Status: final for the 2020 and 2022–2025 drafts, revised after an independent
check (2021 dropped, late-round claim corrected, FFC timing split out).
This study's pick-position scoring excludes 2026: it reads the league's
drafts from `engine/league-sim/data/espn/`, where the 2026 export is
absent. A separate, narrower scoring of 2026 does exist:
`webapp/score_opponent_model.cjs` scored the draft card's opponent model
on the 2026 draft (picks from the webapp's test fixture; 180 on-the-clock
turns, 1,995 card-row "still there / gone" predictions). ESPN order alone
was wrong on 21.9% of rows and the FFC/ESPN average on 28.3%; on the
owner's 15 turns, 15.3% against 24.3%. That is one draft, so weak
evidence, but it points the other way from this study's five drafts, and
the draft tool's opponent model stays on ESPN order
(`data/draft_rules.json`, `bots`).

## Question

The 2026 draft board prices players with FantasyFootballCalculator (FFC)
12-team standard mock ADP and also shows ESPN and Sleeper columns. On the
draft-day board (commit b9f99f1), 47 of the 182 FFC-priced
players sit more than 36 picks from ESPN or Sleeper (25 from ESPN,
35 from Sleeper; FFC ADP against the rank columns). Which source,
or which simple blend, best predicts where players go in the owner's 12-team,
16-round, standard-scoring ESPN league?

## Short answer

- **Scope: this study is about forecasting where opponents take players.**
  Which price to order your own board by is a different question. The
  draft-card backtest found no reason to move the board off FFC (see
  Recommendation).
- **The average of FFC and ESPN predicts pick position best; neither single
  source does.** Over five drafts, for drafted QB/RB/WR/TE priced by both
  (n = 749), mean absolute error is FFC 14.2
  picks, ESPN 14.5, average 11.5.
  Average minus FFC -2.7 [-3.4, -2.0], average minus ESPN
  -2.9 [-3.7, -2.1] (95% bootstrap CIs resampling players
  within each draft; resampling whole drafts instead gives
  -2.7 [-3.6, -1.8] and
  -2.9 [-3.8, -2.0], the second being the interval
  `data/draft_rules.json` quotes). The average beat both
  single sources in 5 of 5 drafts.
- **That includes rounds 13–16.** There (n = 65) the
  MAEs are FFC 30.1, ESPN 25.2,
  average 18.8. The average beat ESPN in
  5 of 5 drafts: 2020 -10.9 (n=17); 2022 -4.7 (n=13); 2023 -5.4 (n=12); 2024 -2.6 (n=9); 2025 -5.5 (n=14).
- **FFC against ESPN alone has no stable winner.** Over five drafts, ESPN
  minus FFC is +0.2 [-1.0, +1.5]. In the two drafts where FFC's mock
  window closed before draft day (2020, 2023), FFC is the better single source
  (ESPN minus FFC +2.3 [+0.4, +4.3], n = 305),
  and the average still beats it (-1.7 [-2.9, -0.5]).
- **"Still there at my pick": FFC is clearly worst; ESPN and the average are
  close.** In rounds 13–16, ESPN's probability calls look better than the
  average's only because of players who were never drafted. ESPN prices
  400–500 players and correctly says the fringe ones last. On players who
  were actually drafted, the average is better. Details in Results §3.
- **Sleeper is undetermined.** It exists for only three valid drafts. Adding
  it to the average changes MAE by -0.1 [-0.5, +0.4] picks.
- **The board's current fallback order (FFC, then Sleeper, then ESPN) is no
  better than FFC alone.** On the fallback set its MAE minus FFC's is
  +0.5 [-0.8, +2.1].
- **This is five drafts by one group of drafters.** In two of them (2024,
  2025) FFC's window falls after the draft; in one (2022) it ends on draft
  day. It is a lean, not a proof.

## Data

### The league's drafts

`engine/league-sim/data/espn/picks.parquet` (read-only) for 2020 and
2022–2025, from `league_<year>.json` / `players_<year>.json`. Each draft has
192 picks and no keepers.

**2021 is excluded everywhere.** The league record says draft type
`OFFLINE`, and its "pick order" is a lineup-slot entry, not a draft. Round 1
is 8 QB, 4 RB; round 9 is 9 K, 1 QB, 1 WR, 1 RB. Scoring it would test how well ADP
predicts a typing order.

The owner's slots are the picks of the owner's team (the same team every
season). The script reads the team from `data/draft_league.json`, the local
league file `engine/draft_preflight.py` writes from the ESPN league (it
holds the league's size, pick order and the owner's team), and never
prints its id. Without that file the owner-slot tables are skipped.

### ADP per source per draft

| year | draft (UTC) | FFC mock window | FFC drafts |
|---|---|---|---|
| 2020 | 2020-09-06 13:30 | 2020-08-25 to 2020-09-01 | 2667 |
| 2022 | 2022-09-04 14:00 | 2022-08-31 to 2022-09-04 | 2112 |
| 2023 | 2023-09-03 13:45 | 2023-08-30 to 2023-09-01 | 1104 |
| 2024 | 2024-08-25 13:30 | 2024-08-30 to 2024-09-01 | 742 |
| 2025 | 2025-08-24 13:30 | 2025-08-25 to 2025-09-01 | 2017 |

| draft | ESPN | Sleeper standard | FantasyPros std consensus |
|---|---|---|---|
| 2020 | FP PPR page, 09-04 | **missing** | FP, 09-06 (CBS/MFL/Fantrax) |
| 2022 | FP PPR page, 08-31 | FP std page, 09-03 | FP, 09-03 |
| 2023 | FP PPR page, 08-27 | **missing** | **missing** |
| 2024 | FP PPR page, 08-19 | FP std page, 08-12 | FP, 08-12 |
| 2025 | FP PPR page, 08-21 | FP std page, 08-24 | FP, 08-24 |
| 2026 | board b9f99f1, rank | board b9f99f1, rank | not saved |

- **Where the numbers come from.** "FP" means FantasyPros pages copied from
  the Wayback Machine. URLs, capture times and what failed are in
  [SOURCES.md](SOURCES.md).
- **What is committed.** The study runs from `tables/`, one small CSV per
  source and year holding name, position, team, ADP (and stdev for FFC), plus
  the capture time and URL. The raw pages are not committed (`raw/` is
  git-ignored). `fetch_raw.py` re-downloads them and `build_tables.py`
  rebuilds `tables/`.
- **ESPN** comes from the ESPN column on FantasyPros' PPR page. ESPN
  publishes one ADP across all formats, which is also what the board's ESPN
  column holds. FantasyPros shows each site's ADP as a whole number.
- **FFC.** The repo's `adp_standard_2025.json` does not match today's FFC API
  (132 of 138 players differ) and is not used.
- **No historical ESPN or Sleeper ADP was in the repo.**

### Coverage (drafted QB/RB/WR/TE)

| year | source | drafted | priced_in_source | cov rd 1-4 | cov rd 5-8 | cov rd 9-12 | cov rd 13-16 | cov all |
|---|---|---|---|---|---|---|---|---|
| 2020 | FFC | 168 | 192 | 100% | 100% | 100% | 84% | 98% |
| 2020 | ESPN | 168 | 415 | 100% | 100% | 98% | 72% | 95% |
| 2020 | FP_AVG | 168 | 272 | 100% | 100% | 100% | 100% | 100% |
| 2022 | FFC | 168 | 169 | 100% | 100% | 87% | 60% | 90% |
| 2022 | ESPN | 168 | 183 | 100% | 100% | 91% | 64% | 92% |
| 2022 | Sleeper | 168 | 242 | 100% | 100% | 96% | 92% | 98% |
| 2022 | FP_AVG | 168 | 278 | 100% | 100% | 100% | 100% | 100% |
| 2023 | FFC | 166 | 166 | 100% | 100% | 93% | 48% | 89% |
| 2023 | ESPN | 166 | 419 | 100% | 100% | 98% | 55% | 92% |
| 2024 | FFC | 168 | 161 | 100% | 100% | 85% | 54% | 89% |
| 2024 | ESPN | 168 | 416 | 100% | 100% | 98% | 46% | 92% |
| 2024 | Sleeper | 168 | 280 | 100% | 100% | 100% | 100% | 100% |
| 2024 | FP_AVG | 168 | 306 | 100% | 100% | 100% | 100% | 100% |
| 2025 | FFC | 167 | 184 | 100% | 100% | 89% | 72% | 93% |
| 2025 | ESPN | 167 | 407 | 100% | 100% | 93% | 60% | 92% |
| 2025 | Sleeper | 167 | 267 | 100% | 100% | 100% | 96% | 99% |
| 2025 | FP_AVG | 167 | 301 | 100% | 100% | 100% | 100% | 100% |

12 drafted players are priced by no source:
`results/drafted_unpriced_everywhere.csv`.

## Method

`adp_source_eval.py` covers QB/RB/WR/TE only. K and D/ST go in the league's
last rounds whatever the sources say.

1. **Pick-position error.** For each drafted player, |actual overall pick −
   source ADP|, overall and by the round actually taken. Two versions:
   - **Common set:** only players every compared source prices.
   - **Fallback set:** every drafted player. A missing price counts as
     200, just past the last pick (the source says "undrafted").
   - The average of FFC and ESPN uses whichever one prices the player when
     the other does not.
2. **Still there at pick s.** For each pick slot s:
   - **Candidates:** players within 24 picks of s by any source or
     by their actual pick, and not taken more than 24 picks before
     s. The candidate set is the same for every source.
   - **Truth:** the player was still undrafted when s came up.
   - **Hard call:** "available" if ADP ≥ s − 0.5.
   - **Probability:** 1 − Φ((s − 0.5 − ADP)/sd), with sd = max(0.5,
     1.14 + 0.092 × ADP). That sd is a straight-line fit of FFC's
     per-player stdev, used for every source so Brier scores compare.
   - **Scope:** all 12 seats and the owner's slots.
   - **Rounds 13–16 split** three ways: candidates who were drafted at some
     point, candidates never drafted, and candidates whose ESPN ADP is within
     FFC's ceiling (FFC's deepest ADP that year, about 165–175).
3. **Blends.** The average of FFC and ESPN; the mean, median and minimum of
   the available sources among FFC, ESPN and Sleeper (mean3, median3, min3);
   and FFC, then Sleeper, then ESPN (the board's current order).
4. **Intervals.** 95% bootstrap intervals, 2000 resamples, seeded. Two
   runs give byte-identical output.
   - Pick error resamples players within each draft. Where there are at
     least four drafts, whole drafts are also resampled.
   - Still-there calls resample players within each draft: one player sits
     in many neighbouring slots, so slots are not independent.
   - Per-draft results are shown alongside, because five drafts is the real
     limit.

## Results

All numbers are in `results/` (`tables.md`, the CSVs, `headline.json`).
Differences are a − b in picks (negative = a better), with 95% CI.

### 1. Pick-position error, FFC vs ESPN, five drafts

Common set (MAE, picks):

| band | n | FFC | ESPN | mean(FFC,ESPN) |
|---|---|---|---|---|
| all | 749 | 14.2 | 14.5 | 11.5 |
| rd 1-4 | 240 | 6.1 | 4.9 | 4.7 |
| rd 5-8 | 240 | 14.6 | 13.2 | 11.6 |
| rd 9-12 | 204 | 18.3 | 23.7 | 17.2 |
| rd 13-16 | 65 | 30.1 | 25.2 | 18.8 |

Per draft:

| year | n | FFC | ESPN | mean(FFC,ESPN) |
|---|---|---|---|---|
| 2020 | 159 | 13.0 | 14.8 | 11.1 |
| 2022 | 148 | 16.4 | 14.8 | 13.1 |
| 2023 | 146 | 12.6 | 15.4 | 11.1 |
| 2024 | 146 | 15.6 | 13.0 | 11.2 |
| 2025 | 150 | 13.5 | 14.3 | 11.2 |

Two intervals per row, from two bootstrap methods on the same estimate:
"resample players" draws drafted players with replacement within each
draft; "resample drafts" draws whole drafts with replacement (five drafts,
so it is the coarser and more honest one about draft-to-draft variation).

| comparison | resample players | resample drafts |
|---|---|---|
| average − FFC, all rounds | -2.7 [-3.4, -2.0] | -2.7 [-3.6, -1.8] |
| average − ESPN, all rounds | -2.9 [-3.7, -2.1] | -2.9 [-3.8, -2.0] |
| ESPN − FFC, all rounds | +0.2 [-1.0, +1.5] | +0.2 [-1.5, +2.0] |
| average − FFC, rd 13–16 | -11.3 [-15.3, -7.3] | -11.3 [-15.4, -6.8] |
| average − ESPN, rd 13–16 | -6.3 [-11.4, -2.0] | -6.3 [-8.9, -4.0] |
| ESPN − FFC, rd 9–12 | +5.4 [+2.5, +8.5] | |

Bias runs in opposite directions. Mean (pick − ADP) is FFC
+3.0, ESPN -5.8, average
-1.4.

Fallback set (all 837 drafted players):
- **MAE:** FFC 16.6, ESPN 17.2,
  average 14.1.
- **Average − FFC:** -2.6 [-3.5, -1.5].
- **Average − ESPN:** -3.2 [-4.0, -2.4].
- **Rounds 13–16, average − ESPN:** -5.4 [-8.3, -2.6].
- **Draft wins:** the average beat both singles in 5
  of 5 drafts.

**FFC timing.** These are the headline numbers with and without the drafts
whose FFC window is not clean:

| drafts | n | FFC | ESPN | average | ESPN − FFC | average − FFC | average − ESPN |
|---|---|---|---|---|---|---|---|
| all five | 749 | 14.2 | 14.5 | 11.5 | +0.2 [-1.0, +1.5] | -2.7 [-3.4, -2.0] | -2.9 [-3.7, -2.1] |
| 2020, 2023 (window closed before the draft) | 305 | 12.8 | 15.1 | 11.1 | +2.3 [+0.4, +4.3] | -1.7 [-2.9, -0.5] | -4.0 [-5.2, -2.7] |
| 2020, 2023, rd 13–16 | 29 | 26.9 | 25.7 | 17.1 | -1.2 [-10.3, +10.6] | -9.8 [-16.9, -2.9] | -8.6 [-17.3, -1.2] |

The average wins either way. Which single source is second depends on which
drafts are counted.

### 2. With Sleeper (2022, 2024, 2025) and FantasyPros consensus

Sleeper, common set (n = 444):

| band | n | FFC | ESPN | Sleeper | mean(FFC,ESPN) | mean3 | median3 | min3 | FFC>Sleeper>ESPN |
|---|---|---|---|---|---|---|---|---|---|
| all | 444 | 15.2 | 14.0 | 14.4 | 11.8 | 11.7 | 12.3 | 14.5 | 15.2 |
| rd 1-4 | 144 | 6.5 | 4.9 | 6.4 | 4.9 | 4.9 | 5.1 | 5.6 | 6.5 |
| rd 5-8 | 144 | 15.5 | 13.6 | 14.8 | 12.2 | 12.3 | 12.3 | 13.7 | 15.5 |
| rd 9-12 | 120 | 19.9 | 22.1 | 20.3 | 17.1 | 17.0 | 17.9 | 19.6 | 19.9 |
| rd 13-16 | 36 | 32.8 | 24.8 | 25.6 | 20.3 | 19.5 | 22.5 | 35.8 | 32.8 |

Per draft:

| year | n | FFC | ESPN | Sleeper | mean(FFC,ESPN) | mean3 | median3 | min3 | FFC>Sleeper>ESPN |
|---|---|---|---|---|---|---|---|---|---|
| 2022 | 148 | 16.4 | 14.8 | 15.3 | 13.1 | 13.2 | 13.9 | 15.2 | 16.4 |
| 2024 | 146 | 15.6 | 13.0 | 13.1 | 11.2 | 11.1 | 11.9 | 13.9 | 15.6 |
| 2025 | 150 | 13.5 | 14.3 | 14.8 | 11.2 | 10.9 | 11.1 | 14.3 | 13.5 |

- **Sleeper − ESPN:** +0.4 [-1.0, +1.7].
- **Sleeper − FFC:** -0.7 [-2.4, +1.0].
- **mean3 − average of FFC and ESPN:** -0.1 [-0.5, +0.4]
  (rd 13–16: -0.8 [-2.7, +1.2]).

With three drafts, Sleeper's place cannot be settled.

FantasyPros consensus (2020, 2022, 2024, 2025; n = 603):
- **MAE:** 13.5, against FFC 14.6,
  ESPN 14.2 and the average
  11.6.
- **FP − FFC:** -1.1 [-2.4, +0.2].
- **FP − ESPN:** -0.8 [-1.9, +0.3].

2024 Sleeper captured before vs after the draft (MAE): Sleeper 13.1, Sleeper_after 12.1, FFC 15.6, ESPN 13.0 (n=146).

### 3. Still there at pick s

All 12 seats, five drafts, common set (Brier, lower is better; accuracy of
the hard call):

| candidates | pairs | FFC | ESPN | average |
|---|---|---|---|---|
| all rounds | 46,182 | 0.211 (73%) | 0.157 (79%) | 0.151 (80%) |
| rd 13–16 | 6,419 | 0.417 (48%) | 0.272 (62%) | 0.296 (59%) |
| rd 13–16, drafted players | 3,575 | 0.269 | 0.327 | 0.244 |
| rd 13–16, never drafted | 2,844 | 0.602 | 0.203 | 0.360 |
| rd 13–16, ESPN ADP within FFC's ceiling | 3,277 | 0.378 | 0.314 | 0.338 |

ESPN − average Brier (negative = ESPN better), 95% CI:

| candidates | common set | fallback set |
|---|---|---|
| all rounds | +0.006 [-0.002, +0.014] | -0.009 [-0.016, -0.002] |
| rd 13–16 | -0.024 [-0.055, +0.008] | -0.032 [-0.046, -0.020] |
| rd 13–16, drafted players | +0.082 [+0.044, +0.121] | +0.069 [+0.040, +0.100] |
| rd 13–16, never drafted | -0.158 [-0.192, -0.123] | -0.062 [-0.076, -0.048] |
| rd 13–16, ESPN ADP within FFC's ceiling | -0.024 [-0.058, +0.012] | -0.021 [-0.051, +0.010] |

Per draft, ESPN − average, rd 13–16, common set: 2020 -0.013; 2022 -0.047; 2023 -0.059; 2024 +0.018; 2025 -0.008.

What the tables show:
- **Rounds 13–16, all candidates:** ESPN's edge over the average comes
  entirely from never-drafted fringe players.
- **Drafted players only:** the average is better in every draft
  (2020 +0.103; 2022 +0.035; 2023 +0.075; 2024 +0.102; 2025 +0.096).
- **Within FFC's ceiling:** the difference's interval crosses zero.
- **FFC is worst throughout:** ESPN − FFC is
  -0.054 [-0.068, -0.040] over all rounds and
  -0.145 [-0.197, -0.089] in rounds 13–16.

The owner's own slots (80 slots), common
set:
- **Brier, all rounds:** FFC 0.213, ESPN
  0.158, average
  0.151.
- **Brier, rd 13–16:** FFC 0.420, ESPN
  0.272, average
  0.296.
- **ESPN − average, rd 13–16:** -0.024 [-0.056, +0.009].

With Sleeper (three drafts, all seats, common set), Brier over all rounds is
FFC 0.215, ESPN
0.154, Sleeper
0.175, average
0.151, mean3
0.148. mean3 − average is
-0.003 [-0.007, +0.002].

### Why FFC fails late: tail calibration

Share of the players each source priced in a band who were drafted at all
(players in brackets):

| source ADP | FFC | ESPN | Sleeper | FP_AVG |
|---|---|---|---|---|
| 1-120 | 99% (617) | 100% (553) | 99% (356) | 99% (477) |
| 121-144 | 80% (109) | 94% (88) | 85% (62) | 85% (84) |
| 145-168 | 49% (144) | 77% (93) | 64% (58) | 64% (83) |
| 169-192 | 0% (2) | 56% (79) | 42% (64) | 35% (80) |
| 193-+ |  | 2% (1027) | 11% (249) | 11% (433) |

FFC mocks stop at pick 180. A player taken late in some mocks and not at all
in others gets an ADP only from the mocks that took him, so FFC's 145–168
band mixes real 150th picks with players this league never takes.

## Recommendation for the 2027 board

This is a lean from five drafts. Two questions get different answers, and
they should not be mixed up:

- **Forecast:** where will the other managers take each player? This study
  answers that. It drives "still there at my next pick" and "will he last"
  calls.
- **Order:** what price should your own board be sorted by? A forecast of
  opponents is not automatically the best order for your own picks. That was
  tested separately.

### Forecasting opponents (this study)

1. **Forecast with the average of FFC and ESPN, in every round.** It was the
   best predictor of pick position in each of the five drafts, including
   rounds 13–16. It is also as good as anything for still-there calls on
   players who actually get drafted. The one 2026 card-row scoring (see the
   top) favoured ESPN order alone; until 2026 is in this study, treat the
   choice for the draft card's opponent model as open.
2. **Use ESPN alone only where FFC has no price.** That is roughly past pick
   170, plus the players FFC's 15-round mocks never price. ESPN's depth is
   its one real edge: it knows which fringe players go undrafted. Do not
   read FFC ADPs past about 145 as pick numbers: 49% of FFC's
   145–168 players were drafted at all.
3. **Leave Sleeper out of the forecast for now.** Three valid drafts cannot
   say whether it adds anything. Drop it from the fallback order: FFC, then
   Sleeper, then ESPN did no better than FFC. Do not use the minimum of the
   sources.
4. **Keep ESPN's actual `averageDraftPosition` value** next to its rank in
   `engine/update_ranks.py`, so the average uses a value.

### Ordering your own board (the draft-card backtest)

[`research/draft_card_backtest/VERDICT.md`](../draft_card_backtest/VERDICT.md), section "Board price (addition 2)"
(corrected run, after the week-1 lineup defect was fixed), re-priced the
hero's own board for 2020–2025 (plain board order). Effects are all-play ×
1000, with 95% CI:

| contrast | family room | sharp room | league room |
|---|---|---|---|
| ESPN − FFC | −19.1 [−41.7, +3.5] | +48.4 [−0.0, +96.7] | −33.6 [−134.5, +67.3] |
| average − FFC | +1.5 [−15.3, +18.2] | +29.1 [−15.0, +73.2] | +2.8 [−30.5, +36.1] |

- **ESPN:** cannot be told from zero, and the sharp room points the other
  way from family and league, so there is no case for switching.
- **The average:** no measurable gain, so **keep FFC as the board's
  ordering price.**
- **Use the average for the forecasts only:** availability, "will he last",
  and reach and value flags.

This study changed no code outside `research/adp-source/`.

## What would firm it up

- **Export the 2026 draft.** Run `engine/league-sim/analysis/fetch_espn.py`
  for 2026 so `league_2026.json` and `players_2026.json` exist. The script
  then scores 2026 against the draft-day board. The
  `engine/weekly/cache/espn_points/2026_wk*_ALL.json` files hold today's
  rosters, not draft-day ones, so the draft cannot be rebuilt from them.
- **Save FFC, ESPN (value and rank), Sleeper and FantasyPros standard ADP the
  morning of each draft from 2027,** with fetch timestamps. Wayback copies
  are hit-or-miss: there is no 2023 standard page, and FantasyPros pages are
  now JavaScript-rendered. FFC's past-year API window can land after the
  draft.
- **More drafts.** Five is the real limit; Sleeper needs several more.
- **One untested idea:** the league drafts in ESPN's room, whose default
  queue follows ESPN's own rankings. ESPN's preseason default rankings for
  each year would test whether that drives ESPN's late-round fit.

## Files and rerun

| file | what it is |
|---|---|
| `adp_source_eval.py` | the study; writes `results/` and this README from `readme_template.md` |
| `tables/` | per-source ADP tables the study reads (committed) |
| `build_tables.py` | rebuilds `tables/` from `raw/` |
| `fetch_raw.py` | re-downloads `raw/` (git-ignored) from the URLs in `SOURCES.md` |
| `SOURCES.md` | URLs, capture and retrieval dates, what failed |

From the repo root:

```
.venv-league-sim/bin/python -I research/adp-source/adp_source_eval.py
```

This takes about two minutes and reads only local files. To rebuild the
tables from scratch, first run `fetch_raw.py` and then `build_tables.py`.
