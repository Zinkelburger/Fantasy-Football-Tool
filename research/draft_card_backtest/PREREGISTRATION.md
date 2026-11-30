# Pre-registration: which draft-card lineup gates ship in 2027

Written 2026-11-30, before any simulation in this round was run. The
2026-11-28 run (`report.txt`, `summary.json`, kept in place because
other files cite them; superseded) is the
reason for this round, not evidence for it: it had no arm for the
shipped configuration, reversed the TE gate, and used a baseline that
already held backups and nudged toward empty slots (review,
`docs/SEASON-REVIEW-2026-11-29.md` section 2). Changes made after this
file was first written are listed at the bottom with the reason.

## Question

For each lineup gate on the draft card, does adding it to plain board
order change this league's season results, and is the answer the same
whatever the other eleven managers do? Marks and score terms are out of
scope (owner decision); every score term is off in every arm.

## The hero

The hero's choice at each of his picks is the card's top recommendation,
computed by `card_port.py`, a line-for-line port of `cardEngine()` in
`webapp/app.js` (top-selection only, all score terms off, so the order is
board price, then name). The port is checked against the real app under
node on the same states (`xcheck.py`; pass = identical top on every
state, for every gate configuration listed below that the app can
express). If the app's choice would break an ESPN position limit
(QB 4, RB 8, WR 8, TE 3, K 3, D/ST 3, from the league's ESPN settings)
the hero takes the next legal player in the card's order. That is the
only constraint outside the gates.

The hero's board is the season's preseason FFC standard ADP (2025:
FantasyPros, as in every published finding), without K or D/ST, as in
the app. Players off the board are fallback-priced by prior-season
points (the simulator's draft rank), the stand-in for the app's
Sleeper/ESPN fallback price. Teams (for the handcuff rows the slate
adds) come from the preseason ADP board, never the end-of-season team.

## League

The owner's league: 12 teams, 16 rounds, ESPN standard scoring
(non-PPR), starters QB, RB×2, WR×2, RB/WR flex, TE, K, D/ST, bench 7
(`data/draft_league.json`). The simulator had no D/ST and 15 rounds; it
gains a D/ST slot for this study (`simfl.config.OWNER_LEAGUE`): weekly
D/ST points are the ESPN points-allowed tier from final scores
(`data/market/games.csv`) plus a constant 6.0 for sacks, turnovers and
return scores (no play-by-play is stored locally for 2014-2025, so D/ST
weeks vary only through points allowed). Bots draft K and D/ST in their
last two picks, as before for K. The hero's D/ST, when a gate makes him
take one, is the one whose week-1 opponent has the lowest implied total
(finding 27), from the closing week-1 line in `games.csv` (a small,
arm-neutral leak: the closing line is a few days after a draft); his
kicker is the cheapest kicker on the board, else the best prior-season
kicker.

## Arms (hero configurations)

Gates, by the app's rule id, and their class:

| Gate | App switch | Class |
|---|---|---|
| F: fill every starting slot (incl. K, D/ST last) | `starting_slots_forced` | legality |
| B: no backup QB/TE on top | `second_qb_te_not_top` (whileSlotOpen false) | strategy |
| Q: no QB before round 4 | `no_qb_before_round` round 4 | strategy |
| D: QB by round 6 | `open_slot_deadline` QB 6, on [QB] | strategy |
| T: TE dead zone, hold back a TE who is a reach in rounds 5-9 (`N < price`, as `app.js:1016`) | `te_dead_zone_gate` | strategy |
| C: roster caps QB2 RB6 WR6 TE2 | `roster_caps` | safety |
| U: no unpriced player on top | `unranked_not_top` | safety |

Arms:

1. `plain`: board order, legal roster only. No gate. Never drafts K or
   D/ST (the board has none), so the in-season hole-filler adds them
   after week 1.
2. `old_bpa`: the simulator's old "board order" (`simfl.strategies.BPA`:
   backup bans to rounds 10/11, 0.93/1.08 nudge toward empty slots), for
   continuity with earlier findings only.
3. `shipped`: the switches as in `data/draft_rules.json` version
   2026-11-28.3: F, B, Q4, D6, C, U on; T off.
4. `all`: F, B, Q4, D6, T, C, U.
5. `only_X` for X in F, B, Q, D, T, C, U: plain plus that gate.
6. `all_minus_X` for each of the seven.
7. Variants (exploratory): B with whileSlotOpen true (`all_B_open`); B
   as the old simulator's round holds, QB until round 10, TE until 11
   (`all_B_r10`, port-only, the app cannot express it); F with no K/D-ST
   tail (`all_F_notail`, never drafts K/D-ST); kicker on the board at
   his FFC price, D/ST still last (`all_K_price`, port-only).
8. QB timing sweeps on `all`: earliest round 1 (off), 2, 3, 5, 6
   (`all_qfloor_R`; 4 is `all`); latest round off, 5, 7, 8, 10, 12
   (`all_qdead_R`; 6 is `all`, off is `all_minus_D`).

## Opponent models (rooms)

| Room | Seasons | Bots |
|---|---|---|
| `family` | 2014-2025 | the calibrated noisy family bots on FFC ADP (as all findings) |
| `sharp` | 2014-2025 | 11 deterministic board-order bots on FFC ADP (old `BPA`) |
| `league` | 2020-2025 | deterministic bots that take players in the order this league actually drafted them that year (`data/espn/picks.parquet`), undrafted players after by FFC ADP; same sanity layer |
| `espn`, `espn_sharp` | 2025 only | family-noise / deterministic bots on 2025 ESPN standard rank (archived JuiceBox sheet) |
| `sleeper`, `sleeper_sharp` | 2025 only | the same on 2025 Sleeper standard ADP |

ESPN and Sleeper ranks exist locally for 2025 only (and 2026, which has
no full season of results), so those rooms are one season each.

Decision rooms: `family`, `sharp`, `league`. The one-season rooms are
reported for every arm but cannot veto or support a verdict, because one
season cannot separate a gate's effect from that season.

## Simulation

Hero rotated through all 12 seats (seat = i mod 12). Seed per sim
`Random(hash((2027, year, i)) & 0x7FFFFFFF)`, the same for every arm, so
arms are paired sim for sim (and the hero's choices use no randomness,
so two arms that draft identically get identical seasons). Sims per
season: 480 in `family` (40 per seat), 240 in each deterministic room
(their drafts depend only on the hero's seat), 960 in `espn` and
`sleeper`. No leakage: draft inputs are preseason ADP, the preseason
team and prior-season points; lineups and waivers use the simulator's
leak-free projections.

## Metrics

Primary: all-play win percentage ×1000 (as before). Secondary: title
rate (percentage points), regular-season wins, points for. ×1000
all-play converts to wins a season at about 14/1000 per point (12 points
≈ 0.17 wins).

## Comparison and intervals

Unit of analysis: the season. For arm A against reference R (always
`plain` for verdicts), per season the mean over sims of (A − R), paired
by sim. Across seasons: mean and a Student-t 95% interval with n−1
degrees of freedom (n = 12, or 6 in `league`), because it carries the
season-to-season variance at its proper small-sample width (a percentile
bootstrap over 12 seasons is known to be too narrow). Reported beside
it: seasons won out of n and an exact sign-flip randomization p-value
(all 2^n sign patterns). Windows 2014-19 (clean of all tuning) and
2020-25 (rules and bots were tuned there) are reported separately, as
descriptive splits. Simulation noise is shown per room: the average
within-season standard error of the paired difference against the
between-season standard deviation of the season means.

One-season rooms: mean and a 95% interval over sims, clustered by seat
(12 clusters, t with 11 df), labelled as describing 2025 only.

## Decision rule (fixed before results)

For gate X, the primary contrast is `only_X − plain` on all-play ×1000.
The interaction check is `all − all_minus_X`.

1. **Do not ship**: the primary interval is wholly below zero in any
   decision room. For the legality gate F this reads "costs points, ship
   only because the lineup needs it" and is reported, not hidden.
2. **Ship (evidence)**: the primary interval is wholly above zero in at
   least one decision room and not wholly below zero in any.
3. **Ship (legality / safety)**: F (legality) and C, U (safety) ship
   when rule 1 does not apply, including when the result cannot be told
   from zero.
4. **Cannot tell (off)**: a strategy gate (B, Q, D, T) whose primary
   interval contains zero in every decision room ships off.
5. If the primary and interaction contrasts point opposite ways with
   one of them wholly outside zero in a decision room, a strategy gate
   is "cannot tell (off)" at best.
6. Titles are reported for every contrast. A strategy gate whose title
   contrast is wholly below zero in a decision room cannot be "ship
   (evidence)".
7. Parameter values (QB floor, QB deadline, backup hold, K/D-ST tail)
   change from the shipped value only if `alternative − shipped value`
   (both inside `all`) is wholly above zero in at least one decision room
   and not wholly below zero in any. Otherwise the shipped value stays
   (if the gate ships at all). The sweeps are exploratory and many; one
   interval in twenty excludes zero by chance.

## What 12 seasons can resolve

Last round's between-season spread put the 12-season interval at about
±12 all-play ×1000, about ±0.17 wins a season. Effects smaller than that
cannot be told from zero here, and a gate that matters in only a few
drafts out of a hundred will usually land in "cannot tell".

## Changes after first writing

1. 2026-11-30, before any backtest result existed. The webapp builder
   shipped rules version 2026-11-30.1 while this study was being built:
   score terms are gone from the engine, gates have new ids
   (`fill_starting_slots`, `no_backup_qb_first`, `no_backup_te_first`,
   `no_qb_before_round`, `qb_by_round`, `te_by_round`,
   `te_rounds_held_before_price`, `roster_caps`, `unranked_not_first`),
   the TE gate became an ordinary "not first" gate, and the no-clean-row
   fallbacks changed (the first clean player on the whole board, not the
   slate). The port follows the new engine, since that is what would ship.
   Because the backup gate is now two switches, four arms were added
   (`only_BQ`, `only_BT`, `all_BQ_only`, `all_BT_only`; B in the table
   above means both switches), and one exploratory arm for the new TE
   deadline switch (`all_tdead_10`, te_by_round 10). The decision rule
   applies to the two backup switches separately as well as together. No
   other change.
2. 2026-11-30, an addition made before any of its results existed (and
   before any gate result was read): which price should order the owner's
   own board. Requested after the ADP-source study
   (`research/adp-source/`) found mean(FFC, ESPN) predicts this league's
   picks best. Arms (`arms.BOARD_ARMS`, run with `run.py --set board` into
   `results_board/`): plain board order priced by (a) FFC alone, (b) ESPN
   alone, (c) mean(FFC, ESPN), whichever exists when only one does
   (`bd_ffc`, `bd_espn`, `bd_mean`), and the same three under the shipped
   gates (`bdS_*`). Prices are the study's draft-time files
   (`board_prices.json`, built by `board_prices.py` with the study's own
   parser; ESPN = the ESPN column of archived FantasyPros PPR pages, one ADP
   across ESPN formats). Players neither source prices are fallback-priced
   by prior-season points, as before. Seasons with both sources locally:
   2020-2025 (n = 6) only, all of them inside the tuned window. Rooms:
   family, sharp, league (the 2025-only ESPN/Sleeper rooms are left out:
   one season). Rule, the same as above with the reference changed:
   `bd_espn − bd_ffc` and `bd_mean − bd_ffc` (and the `bdS_` pairs) with
   t intervals over 6 seasons (5 df). "Switch the board to X" only if the
   interval is wholly above zero in at least one room and not wholly below
   in any; wholly below in any room means "do not switch"; otherwise
   "cannot tell", which keeps FFC (the current board).
3. 2026-11-30, AFTER the results: one arm, `rec_FCU` (fill + roster caps +
   unpriced, the switch set the rule recommends), was run into
   `results_partial/` with `plain`, `shipped` and `only_F` repeated, so
   the recommended configuration itself has numbers. It does not change
   any verdict; it is reported as a post-hoc check. The rerun reproduced
   every shared sim of the main run exactly.
4. 2026-11-30, AFTER the results: a simulator defect found by independent
   verification. `simfl/season.py` set week-1 lineups before any free
   agency ran, so a team that drafted no K or D/ST (plain board order, and
   every arm without the fill gate or its K/D-ST tail) started week 1 with
   both slots empty, which no real manager does. Fixed behind
   `LeagueConfig.fill_holes_before_week1` (on in `OWNER_LEAGUE`; off by
   default and in `OWNER_LEAGUE_NO_PREFILL`, which reproduces the first run
   sim for sim): every team fills empty starting slots from free agents
   before the week-1 lineup, exactly as the weekly post-waiver free agency
   does. Every arm in every room was rerun under the corrected simulator;
   the first run's output is kept as `results*_noprefill/` and
   `out_superseded_noprefill/`, and VERDICT.md is rewritten from the new
   output. The decision rule is unchanged. Added to the reporting, also
   after the results and at the verifier's request: Holm-adjusted p-values
   over the primary contrasts, leave-one-season-out checks for every
   interval that excludes zero, and the correlation between rooms (they
   share seasons). These are reported beside the preregistered rule and do
   not replace it.

