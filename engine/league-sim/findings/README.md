# Findings

Every factoid from the league-sim project, one file per claim, each
with its data, exact methodology, and an honest confidence rating.
Shared infrastructure (data sources, scoring, simulator design,
validation) lives in [METHODS.md](METHODS.md) — read that once first.

**Confidence scale**
- **High** — large sample or simulation-verified, survives robustness
  checks, coherent mechanism.
- **Medium** — real signal in this window, but modest sample or one
  specification weakens it.
- **Low** — suggestive only; do not build a slide on it without the
  caveats attached.

**Simulator status (2026-08-01): environment v5.** On top of v4's
injury realism (real Friday reports drive start/sit, finding 21;
promotion recalibrated 0.85/0.55/0.30; knowably-done players get cut),
a waiver-realism audit fixed three measured artifacts: managers no
longer claim players who are knowably out for the year (was 25% of the
default policy's adds), a sniped hole claim now falls through to a
midweek free-agency grab instead of an empty starting slot (was ~2.6
empty hero slots/season, mostly TE/K), and no manager drops the only
active body at a starting position. Version history in
[finding 13](13-handcuffs-are-free-insurance.md). **Every "sim v3" and
"sim v4" number below is stale until the grid reruns** — directionally
plausible, not citable. Clear `results*/` before rerunning; the grid
silently reuses cached cells. "Data" findings measure reality directly
and are unaffected.

| # | Finding | Evidence | Confidence |
|---|---|---|---|
| [01](01-robust-rb-wins.md) | RB-first opening is the best plan in this family room (v3: 20.3% titles, not citable; v5 spot-check .610/21%); the margin over other disciplined plans is room-specific | sim v3 + v5 spot-check | Low (v3 numbers) / Medium (RB-first, v5) — relabelled 2026-11-30 |
| [02](02-zero-rb-is-a-trap.md) | WR-first shapes are PPR imports and lose here: v5 — all four MockoScience PPR strategies lose (−1.6 to −5.0 all-play vs robust_rb). The v3 Zero-RB 9.7% vs 20.3% titles is not citable; Zero RB itself not rerun in v5 | sim v3 + v5 imports | Low (v3 numbers) / Medium (v5 imports) — relabelled 2026-11-30 |
| [03](03-discipline-is-the-edge.md) | CORRECTED: discipline IS the edge (~90% of it); sharp-room test shows robust_rb's edge is room-specific, wait-cost math's survives. (renamed 2026-11-30 from `03-adp-discipline-is-not-an-edge.md`, which said the opposite) | sim v5 | High |
| [04](04-kickers-are-noise.md) | Early-season kicker scoring predicts nothing; never chase | data | High |
| [05](05-never-pay-up-for-te.md) | Top-8 TE production is available late every year; the pure-wire punt is drying up. **Its "never spend an early pick" is partly superseded by [33](33-te-same-pick.md).** The old shared reading "rounds 5–9 are the trap" was withdrawn with 33's 2026-11-30 rewrite: take a TE when the board says he is the value, never pay a premium. In the preregistered card backtest (research/draft_card_backtest/VERDICT.md) the TE timing gate never changed a pick | data + sim v3 | High ("don't pay up") / Medium (the trend) |
| [06](06-qb-timing.md) | Early QB is fairly priced; late-QB-plus-streaming measurably costs (v5 re-confirms; early QB gains real value vs sharp rooms) | data + sim v3 + v5 spot-check | Medium |
| [07](07-what-a-starter-is-worth.md) | Positional value curves: why rounds 1–3 are RB rounds here | data | High |
| [08](08-bad-team-wr1-edge.md) | Mid-round alpha WRs on doubted teams nearly double the hit rate — but the board-wide re-test says that is price mix, not an edge. **Update 2026-08-06:** room rank on its own is null too (not-team-WR1: −4.9% [−15.2, +5.8] in the mid-round window); WR3-or-lower busts +21.3% board-wide but the whole effect is 2021-25, so it fails the era test finding 10 passed. No mark either way | data | Medium (null) |
| [09](09-decline-discount-trap.md) | **RETRACTED** — the "fallen stud" bust trap does not replicate: re-run over ten drafts, +2 pts of top-24 rate [−11, +15] vs WRs at the same price. The market prices him correctly | data | Low (retracted) |
| [10](10-wr-age-effects.md) | WRs 29+ underperform same-price WRs (price-standardized top-24 −8 pts [−15, −1]); the 29–30 "death zone" framing was overfit. Against price ([42](42-marks-vs-price.md)): +15 pts/season [+7, +24] below same-price WRs, 7/8 seasons; the cut was chosen on the same seasons, only 2026 (n=11) is out of sample | data | Medium (29+, in-sample) / Low (29–30 zone) |
| [11](11-audit-your-own-drafts.md) | **NULL** — grading real drafts against six settled rules over 72 team-seasons finds nothing; the TE dead-zone rule even comes out backwards (+0.59 SD). Draft haul is the wrong yardstick for single-pick rules, and observed shape is endogenous ([36](36-draft-order.md)'s warning, reproduced). Audit your league for rule *compliance*, never for outcome correlation | data | High (for the null) |
| [12](12-championship-variance.md) | Back-to-back runner-up finishes are variance, not process failure | data + sim v3 | High |
| [13](13-handcuffs-are-free-insurance.md) | Handcuffs are correctly-priced insurance: free to hold, no edge (also: environment version table) | data + sim v3 | Low (sim v2/v3, stale) — relabelled 2026-11-30 |
| [14](14-qb-round-sweep.md) | QB timing sweep (v3, not citable). Late-QB cost now carried by [36](36-draft-order.md) in v5; the corrected card backtest (research/draft_card_backtest/VERDICT.md) finds no earliest QB round 1–6 differs from round 4, and QB-by-round-6 (+1.0, +11.3, +7.7) cannot be told from zero | sim v3 — stale | Low — relabelled 2026-11-30 |
| [15](15-late-season-momentum-myth.md) | Late-season momentum is a myth: last weeks add zero beyond full-season PPG (RB whisper only) | data | High |
| [16](16-td-luck-regresses.md) | TD luck regresses at equal PPG (WR/TE; superseded for RB/QB by research/regression-to-expected). **At equal price the marks are a fairly tight null**: buys and fades pooled +1.8 pts/season [−4.2, +8.5] vs same-price players ([42](42-marks-vs-price.md)). Not buy/fade advice | data | High (regression at equal PPG, WR/TE) |
| [17](17-buy-targets-not-efficiency.md) | WR targets add signal beyond PPG; YAC and catch rate add none. **At equal price the target marks are a near-miss, unproven**: pooled +6.0 pts/season [−1.3, +13.8], 7/8 seasons each direction, 2026 fades 3/11 ([42](42-marks-vs-price.md)). Not buy/fade advice | data | High (vs PPG) |
| [18](18-injury-prone-is-mostly-myth.md) | "Injury-prone" barely persists — zero at QB/WR, real at TE, suggestive at RB. The QB/WR "buy" mark against price is uninformative (−1.7 pts [−19.3, +14.7], n=81, [42](42-marks-vs-price.md)) | data |  Medium  |
| [19](19-bench-composition.md) | Bench RBs are real lottery tickets (21% vs 13% sustained runs) but hoarding them adds ~nothing — tiebreak only | data + sim v3 | Low (sim v3 null) / Medium (descriptive split) — relabelled 2026-11-30 |
| [20](20-second-qb-te.md) | A 2nd QB/TE is a free choice (v3, not citable). In v5, [36](36-draft-order.md) reproduces the QB2 null but finds a TE2 slightly worse than nothing; the card backtest (corrected run) cannot tell its "no backup QB/TE first" gate from zero (−3.3, +5.5, −16.0) | sim v3 — stale | Low — relabelled 2026-11-30 |
| [21](21-injury-model.md) | Injury reference: Questionable = 69% to play at 83% strength (QB free, TE −25%); median absence 2 wks, rising hazard | data | High (play rates, Questionable discount) / Medium (durations, rust) |
| [22](22-waiver-wire-reality.md) | **CORRECTED 2026-08-05** — the wire is worth **~30 pts/season (+0.031 all-play)**, 3× the stale v4 number (two v4 bugs crippled the with-wire arm). It is *all* hole-patching: a holes-only policy gets +35.4 on 4.3 claims, weekly bench churn gets only +30.3 on 14.2. A full roster has an empty starting slot ~7×/season (K 2.5, TE 1.5, QB 1.2). Waiver QBs are real (11.4 pts/wk); everything else is a body (~4.5) | sim v5 | High |
| [23](23-early-rb-vs-wr.md) | Early RB > early WR is a per-game talent premium (+35 pts at rank 1, crossover ~rank 38), already priced into ADP — the edge is taking the faster-decaying position first; floor flips at rank ~12 | data + sim v5 | High |
| [24](24-hindsight-optimal-drafts.md) | Hindsight-optimal drafts: perfect foresight is worth +685 pts/season vs disciplined drafting (heuristics differ by ~17); optima open RB1, buy the actual QB1 in rounds 2–3, win the season in rounds 4–8, and spend the endgame on undrafted breakouts | exact search | High |
| [25](25-player-model.md) | **CORRECTED 2026-08-05** — the ridge projection model (20 features incl. salary/cap-share, TD luck, age, draft capital; extends Kapania 2012) does **not** beat the ADP board: it loses at all four positions (−0.055 ± 0.019 paired). The earlier "+.09/+.11/+.15 at QB/WR/TE" scored the model on 2,232 players and ADP on only the 1,217 it covers. Only ADP+½·model wins, by +0.006 ± 0.005. Depth-chart room order is a real predictor but adds nothing on top of ADP (it is read off ADP) | data | High (correction) / Low (the ADP+model stack) |
| [26](26-team-environment.md) | Team Elo/ratings: y-o-y stability 0.59, next-season scoring corr only ~0.4 — zero gain season-long; weekly matchup worth +1.3/+1.2 pts at QB/RB and ~0 at WR; Vegas + opponent features help only QB. Weather: wind −1.8 QB/−0.6 WR, RBs immune, already priced into totals. **Update 2026-10-30:** 2021-25 check — rain cuts every skill position (TE −25%, low confidence); wind/rain games ran 3 pts under the closing total, but on observed weather (hindsight), so not an edge; pregame forecasts now archived for the fair test WR/CB directional matchup: split-half reliability 0.07–0.18, zero predictive value. Injury history: null survives multivariate control | data | High |
| [27](27-dst-model.md) | D/ST weekly model: opponent implied total alone = .304 within-week rank corr (naive .127); O-line, giveaways, own defense, even backup-QB status add ≤.005 — the closing line prices it all. Stream by implied total; don't pay for "good defense" | data | High |
| [28](28-kicker-model.md) | Kicker weekly model: .186 ceiling (half of D/ST), kicker's own history worth .079 — stream the situation (win prob, dome/wind, coach FG-tendency), never the kicker; everything beyond Vegas = +0.02 | data | High |
| [29](29-round-profile.md) | Starter rate by round 81%→5%, same in std/half/PPR; late-RB-stash is a myth (R9-15 RB 8.9% vs WR 11.2%); late WR/TE hits are young (−1.7/−1.9 yrs); TE/QB stay startable deep | data | High (hit-rate structure) / Medium (late-hit trait profile) |
| [30](30-good-offense-tiebreak.md) | Preseason Vegas win line → team PPG is real (rho +.45, 23/23 seasons) but **dead as a player tiebreak**: same-position pairs within 6 ADP slots, better offense won only 46% — ADP already prices team quality | data | High |
| [31](31-rookie-model.md) | **CORRECTED 2026-08-05** — the rookie model (draft capital + combine + landing spot, no absolute ADP) **ties NFL draft order** (−0.001 ± 0.023 over 36 position-classes) and shows no edge over rookie ADP where that can be tested. The earlier "beats rookie ADP at QB/WR/TE" gave the 74% of rookies the market never priced a tied worst-rank; only 26% are priced, and QB/TE can't be tested at all. Board's value is coverage (80 rookies vs ~20), not accuracy; at RB the crowd wins | data | High (correction) / Low (anything about rookie ADP) |
| [32](32-draft-sim.md) | 9,000 simulated leagues (2020-25, seat-rotated, shared luck) settle finding 25 on the outcome that matters: pure ADP .595 all-play / 20.7% titles > 25% model tilt 18.7% > 50/50 blend 14.8% > pure model 10.8% > family control 9.3%. **Every step toward the model makes drafting worse** — the model is context, never list order. Discipline is the edge | sim | High |
| [33](33-te-same-pick.md) | **REWRITTEN 2026-11-30.** Early TEs (R1-4, 2018-25) beat the WR/RBs drafted at the same picks 69% of the time and bust at half the rate; top-6 odds fall steeply after R4 (86→53→30→16%). On titles (sim v5) no forced TE timing beat taking the board; loss tracks the price paid. The old "never rounds 5–9" is withdrawn: the same-pick net is positive there, the round-5/6 sim arms were best (unresolved), and findings 11 and 36 disagree with it. In the preregistered card backtest (research/draft_card_backtest/VERDICT.md) the TE timing gate never changed a pick | data + sim v5 | Medium (same-pick) / High (cliff); no TE timing rule supported |
| [34](34-roster-shape.md) | **RETRACTED same day** — priced roster shape by forcing positional templates; templates cost ~10 pts of drafted talent by reaching, and the RB/WR ones secretly pinned QB=1/TE=1 so they tested "no backup QB/TE" instead. Shape orderings unusable. What survives: wire-off costs −31, independently reproducing finding 22. Live version is finding 36 | sim v5 | Low (retracted) / High (wire-off −31 survives) |
| [35](35-in-game-model.md) | **Live win probability.** Fantasy points accrue linearly with the game clock (quarters 21.6/28.6/22.6/27.1%; the only bumps are the two 2-minute drills), so `remaining = 0.92 × proj × frac_left` is the whole model — game script, live production and Vegas add 1–2% combined. Same-team WR↔WR correlation is **0.00**; only QB↔own pass-catcher (0.28) and opposing QB↔QB (0.12) are real. Every simulation is overconfident at the tails (we say 85%, reality 78%); zero-inflated marginals, stack correlation and heteroskedastic sigma **all fail to fix it**, and a flat 0.87 shrink toward 50% beats all three. Ceiling is set by projection quality, not simulation machinery | data (5 seasons pbp) | High (scoring curve, correlations) / Medium (calibration) |
| [36](36-draft-order.md) | QB timing is the only draft-order lever: round 4 +10 pts, round 10 −17 (27-pt spread, monotone). Everything else is noise — QB2 wins +0.4% titles ±2.9, TE timing flat, late RB vs late WR +1.6 ±2.3. A TE2 is worse than nothing. Open 2-3 RB in rounds 1-4. The observational "late RBs win" gap is endogenous and vanishes when forced | sim v5 | High (QB timing, QB2/TE2 nulls) / Medium (early-RB count) |
| [37](37-injury-by-position-age-week.md) | Injury risk: positions miss 2.1–2.7 games a season with no significant gap between them; RB season-enders come earlier (median last week 7 vs 9–11); new absences roughly double by the fantasy playoffs; age raises games missed at WR only | data | High (calendar, position null) / Medium (age) / Low (TE production cell) |
| [38](38-bust-chance.md) | Bust chance is real and calibrated, and it is entirely the draft price: price-only AUC .79; age, TD luck, injury history, prior PPG, targets, carries add nothing (14/14 noise). Addendum 2026-11-30: the marks themselves add nothing either ([42](42-marks-vs-price.md)) | data | High |
| [39](39-opportunity-scores.md) | Opportunity scores: per-position expected points from usage. The 2026-09-15 correction supersedes the original predictive claims (the "held-out" next-week test reused in-season coefficients); usage beats points for next-week MAE, but a 20–30% blend of actual points beats usage alone | data | High (descriptive fit) / Medium (next-week prediction) |
| [42](42-marks-vs-price.md) | **The buy/fade marks were never shown to beat draft price.** 2018–25 vs same-price players, 2026 held out: 16 a fairly tight null (+1.8 [−4.2, +8.5]), 17 a near-miss (+6.0 [−1.3, +13.8]), 18 uninformative, 10 an in-sample effect (+15.2 [+6.7, +24.3]). Single marks could only detect ~17–26 pts/season. Marks removed by owner decision | data | Medium |
| [43](43-room-reach-by-round.md) | What this room pays for: reaches for TEs in rounds 1–6, lets RBs fall in rounds 4–6, no QB reach beyond one season (was numbered 37) | data | Medium (RB discount, TE premium, QB null) |

## External research and descriptive replications

These numbered notes preserve useful outside results and distinguish them
from our own measurements. Inclusion does not establish a predictive edge
or add a production ranking rule.

| # | Finding | Evidence | Confidence |
|---|---|---|---|
| [40](40-receiver-route-mix.md) | Short-route roles draw more targets in external research; our free data lacks the short/deep route shares needed to replicate it | external reports; original full methods unavailable | Low for prediction; not replicated |
| [41](41-receiver-opportunity-and-scheme.md) | Flowers' opportunity and QB splits largely reproduce with free data; play-action targets yielded 16.96 vs 8.18 yards/target in 2025 | local descriptive reproduction + external hypothesis | High for reproduced totals; Low for prediction |

**Confidence audit (2026-11-30).** Relabelled today: 01, 02, 13, 14,
19, 20 (simulator v2/v3, which this page calls not citable) and 33
(headline withdrawn). Every rating now uses only High / Medium / Low;
the old "Medium-High" ratings became Medium or High (06, 10, 29, 33,
43). `findings/test_confidence.py` fails if a finding's header and its
row here disagree or use a label off the scale (run
`../../../.venv-league-sim/bin/python test_confidence.py` from this
directory). Caveats that remain inside a rating:
- [05](05-never-pay-up-for-te.md), [06](06-qb-timing.md), [12](12-championship-variance.md):
  carry v3 numbers as cross-checks. Their data halves (05, 12) and the v5
  confirmation (06) carry the rating; do not quote the v3 figures.
- [16](16-td-luck-regresses.md): "High" holds for WR/TE only; RB/QB
  superseded by `research/regression-to-expected/`.
- [39](39-opportunity-scores.md): now High (descriptive fit) / Medium
  (next-week prediction), per its own 2026-09-15 correction.
- [10](10-wr-age-effects.md): the 29+ cut was chosen on all the seasons
  it is graded on; only 2026 (n=11) is out of sample.

**Draft-card backtest (corrected 2026-11-30).** The preregistered gate
test in `research/draft_card_backtest/VERDICT.md` was rerun after a
simulator defect was fixed (week-1 lineups had been set before any
free-agent pickup); the first verdict is superseded. Inside this
simulator no draft rule can be told apart from taking the next player on
the board, at a resolution of roughly 0.15–0.3 wins a season, and no gate
survives Holm adjustment across 23 contrasts. Filling every starting slot
ships because a complete lineup needs it, not for a measured gain.
The same defect may touch findings 04, 19, 20 and 22 (dated caveats in
each; rerun is BACKLOG B26).

**Buy/fade marks are research only (2026-11-30).** `analysis/findings_marks.py`
and `data/market/findings_marks_*.csv` turn findings 10/13/14/16/17/18/33
into per-player marks. They are not product inputs: [finding 42](42-marks-vs-price.md)
found the stat-rule marks do not beat draft price, and the draft tool no
longer shows marks. The marks the owner saw on draft day 2026 are frozen
in `research/season-review-2026/marks_draftday_2026-09-06.csv`; the
working-tree CSVs were regenerated on 2026-11-26 and are not a
pre-season record.

Open hypotheses with test designs live in [BACKLOG.md](BACKLOG.md)
(B4–B23; triaged 2026-11-30 at the top of that file: v5 reruns of the
v3 findings, start/sit ECR vs usage, guard thresholds, the finding 10
re-test, the weather fair test, and the older B-items with status).

Reproduce anything:

```bash
venv/bin/python -m simfl analyze kickers|streaming|scarcity
venv/bin/python -m simfl.grid --heroes all -n 240   # strategy backtest
venv/bin/python -m simfl.plots                      # all figures
venv/bin/python scripts/wr_archetypes.py            # findings 08-10
venv/bin/python scripts/wr_room_rank.py             # finding 08 room-rank update
venv/bin/python analysis/draft_leaks.py             # finding 11 (any league export)
venv/bin/python scripts/next_season_signal.py       # findings 15-18 (--quick to skip stats suite)
venv/bin/python analysis/rb_wr_curves.py            # finding 23 curves + figure
venv/bin/python analysis/rb_wr_swap.py              # finding 23 causal swap test
venv/bin/python analysis/sharp_room.py              # finding 03 sharp-room table
venv/bin/python analysis/oracle_draft.py            # finding 24 (--test for beam sanity)
venv/bin/python scripts/fetch_market_data.py        # contracts/draft/rosters for finding 25
venv/bin/python analysis/player_model.py            # finding 25 model + 2026 board
venv/bin/python analysis/team_ratings.py            # finding 26 Elo/SRS + stability
venv/bin/python analysis/weekly_model.py            # finding 26 next-week model + weather
venv/bin/python analysis/wr_cb_proxy.py             # finding 26 WR/CB proxy (fetches pbp)
venv/bin/python analysis/nfelo_study.py             # finding 26 nfelo backtest
venv/bin/python analysis/market_implied.py season   # 2026 market environment (needs .env key)
venv/bin/python analysis/dst_model.py               # finding 27 D/ST model
venv/bin/python analysis/kicker_model.py            # finding 28 kicker model
venv/bin/python analysis/te_same_pick.py            # finding 33 TE same-pick test + figures
venv/bin/python analysis/wire_worth.py              # finding 22 headline pairing
venv/bin/python analysis/wire_decompose.py          # finding 22 holes vs churn vs naive
venv/bin/python analysis/wire_hole_value.py         # finding 22 value of one patched hole
venv/bin/python analysis/roster_shape.py --formats std,half,ppr  # finding 34
venv/bin/python analysis/roster_shape.py --formats std --nowire --nsims 40  # finding 34 wire-off arm
venv/bin/python analysis/marks_vs_price.py         # finding 42 marks vs draft price (+2026 holdout)
venv/bin/python analysis/flowchart.py               # finding 36 QB timing + QB2/TE2
venv/bin/python analysis/qb2_usefulness.py          # finding 36 QB2 starts + titles
venv/bin/python analysis/te_timing.py               # finding 36 TE window sweep
venv/bin/python analysis/bench_tilt_v5.py           # finding 36 late RB vs late WR
venv/bin/python analysis/draft_shape_bands.py       # finding 36 observational bands
```
