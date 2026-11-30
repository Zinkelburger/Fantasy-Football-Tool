# Hypothesis backlog

Testable theories queued or proposed, with test designs and a data
feasibility check. Findings graduate from here into numbered files.

## Top draft-research leads (post hoc, not results) and a rerun

**B24. "Lean toward an empty starting slot" as a mild score term.** In
the preregistered draft-card backtest, corrected run
([`research/draft_card_backtest/VERDICT.md`](../../../research/draft_card_backtest/VERDICT.md),
"Not preregistered, worth a test"), the simulator's old board-order
baseline (`old_bpa`: backup holds to rounds 10–11 plus a 0.93/1.08 price
nudge toward empty starting slots) beat plain board order by **+10.7
[+2.9, +18.5]** in the family room and **+23.5 [+8.1, +38.9]** in the
sharp room (all-play ×1000), both robust to leaving out any one season
(12/12), and +9.4 [−30.3, +49.1] in the league room. It was in the study
for continuity only, so this is still a **post hoc lead, not a result**.
It needs its own preregistration, ideally scored on seasons the study has
not seen (2026 onward), with the nudge size fixed before running.

**B25. Kicker at board ADP, and K/D-ST to the wire (neither recommended).**
- A kicker priced at his FFC ADP and taken when he tops the board beat
  "K dead last" inside the full gate set by +12.4 [+5.5, +19.3] family
  and +22.5 [+4.4, +40.7] sharp. Robust to leaving out any season, but it
  does not survive multiplicity over the ~60 parameter contrasts, and it
  is bounded by the bots, which always take K and D/ST with their last
  two picks (the real league took 18% of its kickers in rounds 8–10). The
  arm had no kicker cap (1.8 kickers per roster) and the app's board has
  no kickers.
- Leaving K and D/ST to the wire (`tail: []`) was +9.6 [+0.2, +19.0] in
  the family room, but it fails leave-one-season-out (4 of 12 drops keep
  it above zero), league-room titles are wholly negative, and it relies on
  the simulator's instant, uncontested pickup before week 1, which ESPN's
  post-draft waivers may not allow.
- A fair test calibrates the bots' K timing to the league and caps K at 1.

**B26. Rerun the findings exposed to the week-1 lineup defect.** The
backtest found week-1 lineups were set before any free-agent pickup.
Rerun findings 20 (second QB/TE), 22 (waiver wire), 19 (bench
composition) and any simulated part of 04 (kickers) with
`fill_holes_before_week1` on, paired on seed with the current runs.
Exposed: 20's headline null (±3.5 ×1000), 19's +5 ×1000 bench tilt, and
22's policy ordering (gaps of 0.5–5.6 points). 22's +30-point wire value
and 04's descriptive headline are not.

## Triage 2026-11-30 (after the season review)

`docs/SEASON-REVIEW-2026-11-29.md` section 5 says to stop building new
per-player features meant to beat price (six nulls: findings 25, 31,
38, 42, the opportunity-feature study, the injury predictor). Items that
are that kind of feature are marked *deprioritized*; they stay here so
the design is not lost.

| Item | Status | Note |
|---|---|---|
| B1 → 14 | done, **now Low** | finding 14 is simulator v3; relabelled. Late-QB cost carried by 36 (v5); early-QB half needs a v5 rerun (B18) |
| B2 → 19 | done, sim half stale | finding 19's "adds nothing" is v3 (B18) |
| B3 → 13 | done, sim half stale | finding 13's sim null is v2/v3 (B18) |
| B10 → 20 | done, **now Low** | v3; 36 reproduces the QB2 null in v5, not the TE2 null |
| B4 waiver EV | open | finding 39 built the usage scores; the waiver-bot test was never run. Compare with review item 11 (B20) first |
| B5 RYOE | deprioritized | per-player feature vs price |
| B6 O-line health | open, context only | not a ranking input |
| B7 rookie RB paths | open | descriptive; cheap |
| B8 seat advantage | open | computable from existing v5 grid JSONs |
| B9 rookie reach EV | partly answered | finding 43 measures what the room pays; the hit/bust half is open |
| B11 WR archetypes OOS | **in progress** | 08/09 were retracted before the season; provisional grade in `research/season-review-2026/` (weeks 1–11); final after week 17 |
| B12 pass protection | deprioritized | per-player feature, proxies only |
| B13 trades | out of scope | no data |
| B14 knowable oracle | open, low priority | measures a ceiling, not a feature |
| B15 QB-Elo streaming | open | weekly, not draft |
| B16 props | open | needs paid history or a live paper trade from week 1 |
| B17 settings VBD | open | QB tail bug first |
| B18–B23 | new | review agenda items not done today, below |
| B24–B26 | new | post hoc leads from the card backtest, and the week-1 defect rerun, above |

## Added 2026-11-30 from the season review

**B18. Rerun the simulator-v3 findings in v5** (review item 12). 01,
02, 13, 14, 19, 20 rest wholly or partly on v3 and are relabelled
Low/stale. Full grid at 1,440 seasons per arm with cleared `results*/`,
plus a sharp-room arm; for 14, sweep QB rounds 1–12 so the draft card's
no-QB-before-round-4 gate has evidence. Days of compute.

**B19. Start/sit: ECR vs usage expected points vs a blend** (review
item 9). Baseline ECR. Needs a weekly ECR snapshot saved alongside each
decision (review item 2); 2026 has snapshots for weeks 2, 3, 4, 6, 8
only. ECR beat usage EP on within-position rank correlation in 13 of 16
position-weeks in 2026.

**B20. Guard thresholds and the holes-only policy on real moves**
(review item 11). Check the in-season guard thresholds on all 12 teams'
2026 moves, and compare the owner's 27 transactions with finding 22's
holes-only policy.

**B21. Findings 10 and 17 re-test with the rules frozen.** Finding 10:
WR, age ≥ 29 on Sept 1. Finding 17: the WR target-excess quintiles as
`findings_marks.f17_targets` computes them. Grade against ±12
same-position ADP neighbours on full-season standard points
(`analysis/marks_vs_price.py`), 2026 full season, then 2027. Finding 10
is the one in-sample effect in finding 42; finding 17 is its near-miss
(+6 points [−1, +14]). Each mark direction can only detect about 17–26
points a season per eight drafts, so pool years before concluding.

**B22. Weather: the fair test** (finding 26 update). Grade
forecast-flagged games against the closing total once a full season of
pregame forecasts is archived; the 2026 archive held 11 rows, all week
8, at the review. Until then the per-answer weather requirement in
AGENTS.md has no evidence behind it (review section 5).

**B23. The DJ Turner flag against finding 26.** Finding 26 found WR/CB
matchups have zero predictive value; the memory flag says to mention
WRs facing CIN. Either test the CB-specific claim or drop the flag.

## Running / queued

**B1. QB draft-round sweep** — *graduated to
[finding 14](14-qb-round-sweep.md)*: rounds 4–6 peak (.588 all-play),
near-flat 2–8, real decay past 10. Levels vs family are discipline-
gap-inflated under v3 calibration; only within-sweep differences are
QB effects.

**B2. Bench composition: hoard RBs vs WRs** — *graduated to
[finding 19](19-bench-composition.md)*: the lottery-ticket asymmetry
is real (21% vs 13% sustained-run rate) but converts to only
+0.5 all-play / +1.1 titles, within noise. RB as bench tiebreak,
nothing more.

**B10. Second-QB insurance** (extended to TE) — *graduated to
[finding 20](20-second-qb-te.md)*: null on every forced-vs-banned
contrast, on two independent base drafters (|Δ| ≤ 0.25 ± 0.35 all-play).
The backup does play (QB2 starts ~27% of weeks on a frozen roster), but
waivers sell the same coverage. Real effects found instead: QB2 forced
at r12–14 costs 0.4–0.6, and punting TE1 to r10 without streaming costs
1.4. Also documents a `pick_value` wart — a global `BENCH_WEIGHT` over
raw (non-replacement-adjusted) points makes it take a QB2 ~100% of the
time; worth ≈0.1–0.3 to fix, i.e. nothing.

**B3. Handcuff strategy at scale** — *graduated to
[finding 13](13-handcuffs-are-free-insurance.md)*: ran the full grid
twice (with and without news-aware projections, which shipped
alongside). Dead tie with plain pick_value (.598 vs .599) — insurance
is fairly priced at zero; handcuff on ties only. NOTE for other
findings: the engine environment changed (v2 calibration, v3 news
promotion) — see the version table in finding 13 before quoting
levels from `results/`.

## Proposed — data confirmed available

**B4. Waiver EV upgrade.** Current sim FA valuation = EWMA of points
+ skeptical prior (`lineup.py`), which is points-chasing with shrinkage.
Upgrade path: nflverse `load_ff_opportunity` provides *expected*
fantasy points from usage (targets, carries, air yards) — claim
players whose expected points exceed actual (usage precedes scoring).
Test: does an expected-points waiver bot beat the EWMA bot?

**B5. Runner skill vs situation (the Jeanty question).** NGS rushing
(2016+) has `rush_yards_over_expected` — expected yards conditions on
blocking/defenders at handoff, so RYOE isolates the runner. PFR
advstats add yards-before-contact vs after. Test: low-volume RBs with
high RYOE/att — do they outperform when volume arrives (next 4 weeks
after a starter injury, or next season)? If yes, it's a waiver/stash
screen the league can't see.

**B6. O-line health index + visualization.** Weekly OL starters from
`load_snap_counts` (positions T/G/C) + `load_injuries`: continuity =
how many of the week-1 starting five are playing. Test: team RB
fantasy PPG vs OL continuity, within-team across weeks. Deliverable:
team × week heatmap; use as a context layer for waiver decisions.

**B7. Rookie RB paths to relevance.** All rookie RBs 2020-2025: week
they first cracked positional top-24, and whether the incumbent ahead
of them (by preseason depth) played that week — separates "earned the
job" from "injury opened the door," by draft capital. Informs how to
value rookie RB stashes and when to buy.

**B8. Draft-seat advantage.** Family-vs-family title/finish rates by
seat — computable from existing grid JSONs (hero=family cells rotate
seats). Settles whether the snake position matters enough to argue
about draft-order lotteries.

**B9. Rookie reach EV.** The league reaches ~7 picks on rookies
(calibration data). Cohort: rookies vs veterans at equal ADP, hit and
bust rates by position. Is the family's rookie thing a leak or a lean?

**B11. WR archetypes out-of-sample.** *(In progress 2026-11-30. No 2026 list was ever written down, so `research/season-review-2026/grade_wr_archetypes.py` rebuilds the cohorts from the frozen draft-day board. Provisional, weeks 1–11, ADP 36–120: bad-team WR1s hit 1 of 5, fallen studs bust 3 of 5. Too few to grade; final after week 17.)* Findings 08-10 predictions
frozen before the 2026 season: bad-team-WR1s should hit ≥40%,
fallen studs should bust ≥50%. Score them next January.

**B17. Do league-settings adjustments survive a real waiver wire?**
`analysis/settings_vbd.py` reproduces a Subvertadown VBD sensitivity
study on our own finding-07 curves: replacement level is the only thing
league settings touch, so a knob moves a position in proportion to how
steep its curve is where the knob drags that baseline. Three of its four
results reproduce cleanly — PPR (WR up, RB down, TE mildly up, QB mildly
down), WR slots (2WR->4WR barely moves relative value because the WR
curve is flat, while one extra RB slot moves RB12 from pick 36 to 20),
and superflex x league size (QB replacement collapses QB17 -> QB29 from
8 to 14 teams). **The fourth does not**: VBD says QBs should be drafted
later as a 1QB league grows, and on our curves QB1 sits at pick 6-7 in
all four league sizes. Suspect the QB curve tail (QB#40 reads 3.7 PPG —
backups slipping past the six-game filter); fix that before trusting
either answer. Then the real test, which VBD cannot do and we can: run
the simulator at 10 and 14 teams and at superflex, and check whether the
predicted shifts survive an emergent wire. Prior from
[finding 06](06-qb-timing.md)/[22](22-waiver-wire-reality.md): VBD
overstates the "wait on QB" adjustment at every 1QB league size, because
it assumes replacement level is obtainable and the wire says it is not.
Graduating this would retire finding 36's biggest caveat ("superflex or
TE-premium would break the QB and TE results") and let the draft tool
parameterize its advice on league settings instead of hardcoding
12-team standard. Note the webapp trap: `PICK_VALUE_FITS` is fit on
*overall ADP slot* in a 12-team standard market, so it cannot simply be
fed a different league size — it needs refitting against positional rank
plus a rank-to-slot map per setting.

## Proposed — feasibility limited, proxies only

**B12. RB pass protection.** No free pass-block grades exist. Proxies:
(a) pass-down snap share — RB on field on 3rd-and-long/two-minute
(from `load_participation`, complete through ~2023, or situational
target/carry splits from pbp after); (b) year-over-year growth in
pass-down usage as the "earned trust" signal. Tests: do rookies with
higher pass-down usage outscore same-capital rookies? Does pass-down
share predict snap share the following season? (The quote is the
hypothesis: backs who can't protect don't see the field.)

**B13. Trades.** Not modeled, no historical league trade data in the
exports. Out of scope unless the league exports activity logs.

**B15. QB-Elo streaming/downgrade features.** nfelo's continued QB-Elo
(`data/market/qb_elos.csv`) tracks per-QB value live (same-season corr
with fantasy PPG 0.78) and its `qb_adj` columns price starter→backup
downgrades per game. Tests: (a) does adding own-QB value to the weekly
QB model beat M4's .434? (b) can the sim's `Streamer("QB")` policy
rank wire QBs by QB-Elo instead of trailing points, and does that
close any of late-QB's −2.9 gap (finding 06)? (c) opponent-QB-out
context for weekly projections. See finding 26's nfelo section.

**B14. Knowable-information oracle.** Finding 24 measured the
*foresight* ceiling: +685 pts/season over disciplined drafting. Rerun
the same beam search but restrict the oracle's evaluation to
information available at draft time (previous-season points, ADP,
age/rookie status, the finding 15–18 signals) and score the resulting
rosters on the *actual* season. The gap splits into "knowable at the
draft" (a real skill ceiling a better bot could chase) vs "pure luck."
Machinery exists (`analysis/oracle_draft.py` — swap `board.tot`/
`hero_eval`'s objective for a draft-time projection, keep hindsight
scoring); the design question is which projection defines "knowable."

**B16. Player props as the live projection.** Finding 35 showed the
in-game win probability is capped by projection quality, and the
headroom test put the gap between a crude and a decent projection at
6 points of matchup-winner accuracy *at kickoff* (68.3% → 74.3%),
shrinking to 0.3 points by the start of Q4. Props are the market's own
per-player projection, and findings 26/27/28 all landed on "the
closing line already prices what our features see" — so props are the
obvious next rung. Test: pull Sunday-morning props (rec yds, rush yds,
pass yds, receptions, anytime TD) from the Odds API, de-vig each pair,
convert to expected fantasy points, and score them against Sleeper's
free weekly projection and against actuals. Questions: (a) do props
beat Sleeper's projection on the ~150–200 starters they cover?
(b) does the win probability's Brier improve at kickoff, where the
headroom actually is? (c) is a props/projection blend better than
either — finding 25's ADP+½·model pattern suggests it might be.
Cheapest version is paper-trading it live from week 1; a real backtest
needs the $59 one-month historical plan. Ships as
`site/data/props_<week>.json` behind the `projOf()` fallback chain in
`site/live.js` (see docs/SITE_PLAN.md).
