<!-- Generated: edit readme_template.md, then rerun adp_source_eval.py. Every number comes from that run. -->
# Which ADP source predicts the family league's draft?

Status: final for the 2020 and 2022–2025 drafts, revised after an independent
check (2021 dropped, late-round claim corrected, FFC timing split out).
This study's pick-position scoring excludes 2026: it reads the league's
drafts from `engine/league-sim/data/espn/`, where the 2026 export is
<<league_2026>>. A separate, narrower scoring of 2026 does exist:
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
draft-day board (commit b9f99f1), <<b26_gap_any>> of the <<b26_ffc>> FFC-priced
players sit more than 36 picks from ESPN or Sleeper (<<b26_gap_e>> from ESPN,
<<b26_gap_s>> from Sleeper; FFC ADP against the rank columns). Which source,
or which simple blend, best predicts where players go in the owner's 12-team,
16-round, standard-scoring ESPN league?

## Short answer

- **Scope: this study is about forecasting where opponents take players.**
  Which price to order your own board by is a different question. The
  draft-card backtest found no reason to move the board off FFC (see
  Recommendation).
- **The average of FFC and ESPN predicts pick position best; neither single
  source does.** Over five drafts, for drafted QB/RB/WR/TE priced by both
  (n = <<A_common_n_all>>), mean absolute error is FFC <<A_common_all_mae_FFC>>
  picks, ESPN <<A_common_all_mae_ESPN>>, average <<A_common_all_mae_mean(FFC,ESPN)>>.
  Average minus FFC <<A_common_mean(FFC,ESPN)-FFC_all>>, average minus ESPN
  <<A_common_mean(FFC,ESPN)-ESPN_all>> (95% bootstrap CIs resampling players
  within each draft; resampling whole drafts instead gives
  <<A_common_mean(FFC,ESPN)-FFC_all_drafts>> and
  <<A_common_mean(FFC,ESPN)-ESPN_all_drafts>>, the second being the interval
  `data/draft_rules.json` quotes). The average beat both
  single sources in <<A_common_wins_mean>> of <<A_common_ndrafts>> drafts.
- **That includes rounds 13–16.** There (n = <<A_common_n_rd 13-16>>) the
  MAEs are FFC <<A_common_rd 13-16_mae_FFC>>, ESPN <<A_common_rd 13-16_mae_ESPN>>,
  average <<A_common_rd 13-16_mae_mean(FFC,ESPN)>>. The average beat ESPN in
  <<A_common_rd13_mean_beats_espn>> of 5 drafts: <<A_common_rd13_mean_vs_espn_perdraft>>.
- **FFC against ESPN alone has no stable winner.** Over five drafts, ESPN
  minus FFC is <<A_common_ESPN-FFC_all>>. In the two drafts where FFC's mock
  window closed before draft day (2020, 2023), FFC is the better single source
  (ESPN minus FFC <<Aclean_common_ESPN-FFC_all>>, n = <<Aclean_common_n_all>>),
  and the average still beats it (<<Aclean_common_mean(FFC,ESPN)-FFC_all>>).
- **"Still there at my pick": FFC is clearly worst; ESPN and the average are
  close.** In rounds 13–16, ESPN's probability calls look better than the
  average's only because of players who were never drafted. ESPN prices
  400–500 players and correctly says the fringe ones last. On players who
  were actually drafted, the average is better. Details in Results §3.
- **Sleeper is undetermined.** It exists for only three valid drafts. Adding
  it to the average changes MAE by <<B_common_mean3-mean(FFC,ESPN)_all>> picks.
- **The board's current fallback order (FFC, then Sleeper, then ESPN) is no
  better than FFC alone.** On the fallback set its MAE minus FFC's is
  <<B_fallback_FFC>Sleeper>ESPN-FFC_all>>.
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
is <<r1_2021>>; round 9 is <<r9_2021>>. Scoring it would test how well ADP
predicts a typing order.

The owner's slots are the picks of the owner's team (the same team every
season). The script reads the team from `data/draft_league.json`, the local
league file `engine/draft_preflight.py` writes from the ESPN league (it
holds the league's size, pick order and the owner's team), and never
prints its id. Without that file the owner-slot tables are skipped.

### ADP per source per draft

<<dates_table>>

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

<<coverage_table>>

<<n_unpriced_everywhere>> drafted players are priced by no source:
`results/drafted_unpriced_everywhere.csv`.

## Method

`adp_source_eval.py` covers QB/RB/WR/TE only. K and D/ST go in the league's
last rounds whatever the sources say.

1. **Pick-position error.** For each drafted player, |actual overall pick −
   source ADP|, overall and by the round actually taken. Two versions:
   - **Common set:** only players every compared source prices.
   - **Fallback set:** every drafted player. A missing price counts as
     <<unpriced>>, just past the last pick (the source says "undrafted").
   - The average of FFC and ESPN uses whichever one prices the player when
     the other does not.
2. **Still there at pick s.** For each pick slot s:
   - **Candidates:** players within <<window>> picks of s by any source or
     by their actual pick, and not taken more than <<window>> picks before
     s. The candidate set is the same for every source.
   - **Truth:** the player was still undrafted when s came up.
   - **Hard call:** "available" if ADP ≥ s − 0.5.
   - **Probability:** 1 − Φ((s − 0.5 − ADP)/sd), with sd = max(0.5,
     <<sd_a>> + <<sd_b>> × ADP). That sd is a straight-line fit of FFC's
     per-player stdev, used for every source so Brier scores compare.
   - **Scope:** all 12 seats and the owner's slots.
   - **Rounds 13–16 split** three ways: candidates who were drafted at some
     point, candidates never drafted, and candidates whose ESPN ADP is within
     FFC's ceiling (FFC's deepest ADP that year, about 165–175).
3. **Blends.** The average of FFC and ESPN; the mean, median and minimum of
   the available sources among FFC, ESPN and Sleeper (mean3, median3, min3);
   and FFC, then Sleeper, then ESPN (the board's current order).
4. **Intervals.** 95% bootstrap intervals, <<boot>> resamples, seeded. Two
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

<<A_common_mae_table>>

Per draft:

<<A_common_perdraft>>

Two intervals per row, from two bootstrap methods on the same estimate:
"resample players" draws drafted players with replacement within each
draft; "resample drafts" draws whole drafts with replacement (five drafts,
so it is the coarser and more honest one about draft-to-draft variation).

| comparison | resample players | resample drafts |
|---|---|---|
| average − FFC, all rounds | <<A_common_mean(FFC,ESPN)-FFC_all>> | <<A_common_mean(FFC,ESPN)-FFC_all_drafts>> |
| average − ESPN, all rounds | <<A_common_mean(FFC,ESPN)-ESPN_all>> | <<A_common_mean(FFC,ESPN)-ESPN_all_drafts>> |
| ESPN − FFC, all rounds | <<A_common_ESPN-FFC_all>> | <<A_common_ESPN-FFC_all_drafts>> |
| average − FFC, rd 13–16 | <<A_common_mean(FFC,ESPN)-FFC_rd 13-16>> | <<A_common_mean(FFC,ESPN)-FFC_rd 13-16_drafts>> |
| average − ESPN, rd 13–16 | <<A_common_mean(FFC,ESPN)-ESPN_rd 13-16>> | <<A_common_mean(FFC,ESPN)-ESPN_rd 13-16_drafts>> |
| ESPN − FFC, rd 9–12 | <<A_common_ESPN-FFC_rd 9-12>> | |

Bias runs in opposite directions. Mean (pick − ADP) is FFC
<<A_common_bias_FFC>>, ESPN <<A_common_bias_ESPN>>, average
<<A_common_bias_mean(FFC,ESPN)>>.

Fallback set (all <<A_fallback_n_all>> drafted players):
- **MAE:** FFC <<A_fallback_all_mae_FFC>>, ESPN <<A_fallback_all_mae_ESPN>>,
  average <<A_fallback_all_mae_mean(FFC,ESPN)>>.
- **Average − FFC:** <<A_fallback_mean(FFC,ESPN)-FFC_all>>.
- **Average − ESPN:** <<A_fallback_mean(FFC,ESPN)-ESPN_all>>.
- **Rounds 13–16, average − ESPN:** <<A_fallback_mean(FFC,ESPN)-ESPN_rd 13-16>>.
- **Draft wins:** the average beat both singles in <<A_fallback_wins_mean>>
  of 5 drafts.

**FFC timing.** These are the headline numbers with and without the drafts
whose FFC window is not clean:

| drafts | n | FFC | ESPN | average | ESPN − FFC | average − FFC | average − ESPN |
|---|---|---|---|---|---|---|---|
| all five | <<A_common_n_all>> | <<A_common_all_mae_FFC>> | <<A_common_all_mae_ESPN>> | <<A_common_all_mae_mean(FFC,ESPN)>> | <<A_common_ESPN-FFC_all>> | <<A_common_mean(FFC,ESPN)-FFC_all>> | <<A_common_mean(FFC,ESPN)-ESPN_all>> |
| 2020, 2023 (window closed before the draft) | <<Aclean_common_n_all>> | <<Aclean_common_all_mae_FFC>> | <<Aclean_common_all_mae_ESPN>> | <<Aclean_common_all_mae_mean(FFC,ESPN)>> | <<Aclean_common_ESPN-FFC_all>> | <<Aclean_common_mean(FFC,ESPN)-FFC_all>> | <<Aclean_common_mean(FFC,ESPN)-ESPN_all>> |
| 2020, 2023, rd 13–16 | <<Aclean_common_n_rd 13-16>> | <<Aclean_common_rd 13-16_mae_FFC>> | <<Aclean_common_rd 13-16_mae_ESPN>> | <<Aclean_common_rd 13-16_mae_mean(FFC,ESPN)>> | <<Aclean_common_ESPN-FFC_rd 13-16>> | <<Aclean_common_mean(FFC,ESPN)-FFC_rd 13-16>> | <<Aclean_common_mean(FFC,ESPN)-ESPN_rd 13-16>> |

The average wins either way. Which single source is second depends on which
drafts are counted.

### 2. With Sleeper (2022, 2024, 2025) and FantasyPros consensus

Sleeper, common set (n = <<B_common_n_all>>):

<<B_common_mae_table>>

Per draft:

<<B_common_perdraft>>

- **Sleeper − ESPN:** <<B_common_Sleeper-ESPN_all>>.
- **Sleeper − FFC:** <<B_common_Sleeper-FFC_all>>.
- **mean3 − average of FFC and ESPN:** <<B_common_mean3-mean(FFC,ESPN)_all>>
  (rd 13–16: <<B_common_mean3-mean(FFC,ESPN)_rd 13-16>>).

With three drafts, Sleeper's place cannot be settled.

FantasyPros consensus (2020, 2022, 2024, 2025; n = <<C_common_n_all>>):
- **MAE:** <<C_common_all_mae_FP_AVG>>, against FFC <<C_common_all_mae_FFC>>,
  ESPN <<C_common_all_mae_ESPN>> and the average
  <<C_common_all_mae_mean(FFC,ESPN)>>.
- **FP − FFC:** <<C_common_FP_AVG-FFC_all>>.
- **FP − ESPN:** <<C_common_FP_AVG-ESPN_all>>.

2024 Sleeper captured before vs after the draft (MAE): <<sleeper_after_line>>.

### 3. Still there at pick s

All 12 seats, five drafts, common set (Brier, lower is better; accuracy of
the hard call):

| candidates | pairs | FFC | ESPN | average |
|---|---|---|---|---|
| all rounds | <<av_A_all_common_all rounds_pairs>> | <<av_A_all_common_all rounds_FFC_brier>> (<<av_A_all_common_all rounds_FFC_acc>>) | <<av_A_all_common_all rounds_ESPN_brier>> (<<av_A_all_common_all rounds_ESPN_acc>>) | <<av_A_all_common_all rounds_mean(FFC,ESPN)_brier>> (<<av_A_all_common_all rounds_mean(FFC,ESPN)_acc>>) |
| rd 13–16 | <<av_A_all_common_rd 13-16_pairs>> | <<av_A_all_common_rd 13-16_FFC_brier>> (<<av_A_all_common_rd 13-16_FFC_acc>>) | <<av_A_all_common_rd 13-16_ESPN_brier>> (<<av_A_all_common_rd 13-16_ESPN_acc>>) | <<av_A_all_common_rd 13-16_mean(FFC,ESPN)_brier>> (<<av_A_all_common_rd 13-16_mean(FFC,ESPN)_acc>>) |
| rd 13–16, drafted players | <<av_A_all_common_rd 13-16, drafted players_pairs>> | <<av_A_all_common_rd 13-16, drafted players_FFC_brier>> | <<av_A_all_common_rd 13-16, drafted players_ESPN_brier>> | <<av_A_all_common_rd 13-16, drafted players_mean(FFC,ESPN)_brier>> |
| rd 13–16, never drafted | <<av_A_all_common_rd 13-16, never-drafted players_pairs>> | <<av_A_all_common_rd 13-16, never-drafted players_FFC_brier>> | <<av_A_all_common_rd 13-16, never-drafted players_ESPN_brier>> | <<av_A_all_common_rd 13-16, never-drafted players_mean(FFC,ESPN)_brier>> |
| rd 13–16, ESPN ADP within FFC's ceiling | <<av_A_all_common_rd 13-16, ESPN ADP within FFC's ceiling_pairs>> | <<av_A_all_common_rd 13-16, ESPN ADP within FFC's ceiling_FFC_brier>> | <<av_A_all_common_rd 13-16, ESPN ADP within FFC's ceiling_ESPN_brier>> | <<av_A_all_common_rd 13-16, ESPN ADP within FFC's ceiling_mean(FFC,ESPN)_brier>> |

ESPN − average Brier (negative = ESPN better), 95% CI:

| candidates | common set | fallback set |
|---|---|---|
| all rounds | <<avb_A_all_common_all rounds_ESPN-mean(FFC,ESPN)>> | <<avb_A_all_fallback_all rounds_ESPN-mean(FFC,ESPN)>> |
| rd 13–16 | <<avb_A_all_common_rd 13-16_ESPN-mean(FFC,ESPN)>> | <<avb_A_all_fallback_rd 13-16_ESPN-mean(FFC,ESPN)>> |
| rd 13–16, drafted players | <<avb_A_all_common_rd 13-16, drafted players_ESPN-mean(FFC,ESPN)>> | <<avb_A_all_fallback_rd 13-16, drafted players_ESPN-mean(FFC,ESPN)>> |
| rd 13–16, never drafted | <<avb_A_all_common_rd 13-16, never-drafted players_ESPN-mean(FFC,ESPN)>> | <<avb_A_all_fallback_rd 13-16, never-drafted players_ESPN-mean(FFC,ESPN)>> |
| rd 13–16, ESPN ADP within FFC's ceiling | <<avb_A_all_common_rd 13-16, ESPN ADP within FFC's ceiling_ESPN-mean(FFC,ESPN)>> | <<avb_A_all_fallback_rd 13-16, ESPN ADP within FFC's ceiling_ESPN-mean(FFC,ESPN)>> |

Per draft, ESPN − average, rd 13–16, common set: <<avper_A_all_common_rd 13-16>>.

What the tables show:
- **Rounds 13–16, all candidates:** ESPN's edge over the average comes
  entirely from never-drafted fringe players.
- **Drafted players only:** the average is better in every draft
  (<<avper_A_all_common_rd 13-16, drafted players>>).
- **Within FFC's ceiling:** the difference's interval crosses zero.
- **FFC is worst throughout:** ESPN − FFC is
  <<avb_A_all_common_all rounds_ESPN-FFC>> over all rounds and
  <<avb_A_all_common_rd 13-16_ESPN-FFC>> in rounds 13–16.

The owner's own slots (<<av_A_own_common_all rounds_slots>> slots), common
set:
- **Brier, all rounds:** FFC <<av_A_own_common_all rounds_FFC_brier>>, ESPN
  <<av_A_own_common_all rounds_ESPN_brier>>, average
  <<av_A_own_common_all rounds_mean(FFC,ESPN)_brier>>.
- **Brier, rd 13–16:** FFC <<av_A_own_common_rd 13-16_FFC_brier>>, ESPN
  <<av_A_own_common_rd 13-16_ESPN_brier>>, average
  <<av_A_own_common_rd 13-16_mean(FFC,ESPN)_brier>>.
- **ESPN − average, rd 13–16:** <<avb_A_own_common_rd 13-16_ESPN-mean(FFC,ESPN)>>.

With Sleeper (three drafts, all seats, common set), Brier over all rounds is
FFC <<av_B_all_common_all rounds_FFC_brier>>, ESPN
<<av_B_all_common_all rounds_ESPN_brier>>, Sleeper
<<av_B_all_common_all rounds_Sleeper_brier>>, average
<<av_B_all_common_all rounds_mean(FFC,ESPN)_brier>>, mean3
<<av_B_all_common_all rounds_mean3_brier>>. mean3 − average is
<<avb_B_all_common_all rounds_mean3-mean(FFC,ESPN)>>.

### Why FFC fails late: tail calibration

Share of the players each source priced in a band who were drafted at all
(players in brackets):

<<calibration_table>>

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
   read FFC ADPs past about 145 as pick numbers: <<cal_FFC_145-168>> of FFC's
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
