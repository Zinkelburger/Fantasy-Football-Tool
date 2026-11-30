# SUPERSEDED (2026-11-30): first verdict, simulator without the pre-week-1 free-agent fill

This verdict was produced by a simulator in which a team that drafted no K or D/ST started week 1 with those slots empty. Independent verification found the defect; the corrected run is in `VERDICT.md`. Numbers below came from `results_noprefill/` and `out_superseded_noprefill/`. Do not cite them.

# Verdict: draft-card lineup gates for 2027

2026-11-30. Rule: `PREREGISTRATION.md`, written before any result, plus
two dated changes made before their results existed. Numbers:
`out/report.md` (every table), `out/summary.json` (every number).

## How this was run

- The hero follows the card's top pick from `card_port.py`, a port of
  `cardEngine()` in `webapp/app.js` (board order plus the gate switches in
  rules version 2026-11-30.1). The port was checked against the real app
  under node: 0 disagreements in 50,820 comparisons (1,452 states × 35
  configurations, including the rules file as it is). The final re-check
  against the current `app.js` (114,120 comparisons, 0 disagreements) is
  at the end.
- The baseline is plain board order: the next player by FFC price, with
  only the ESPN roster limits. It never drafts a K or D/ST (the board has
  none), so the waiver logic adds them after week 1.
- League: the owner's format, with 16 rounds and D/ST added to the
  simulator.
- Rooms, 12 seats each:
  - decision rooms: noisy family bots and sharp board-order bots
    (2014-2025, 480 and 240 sims a season), and bots that draft in this
    league's real draft order (2020-2025, 240 a season);
  - one-season rooms (2025 only, context): ESPN and Sleeper order, noisy
    and sharp.
- Intervals are 95% Student-t over season means. Simulation noise is 2-4%
  of the season-to-season variance (family 4.3 vs 30.2, sharp 6.5 vs 33.5,
  league 5.3 vs 33.4), so the season count limits precision, not the
  number of sims.

## Gate verdicts

All-play ×1000 for the gate alone against plain board order. 14 points is
about 0.2 wins a season. In brackets: the 95% interval, then the share of
drafts the gate changed.

| Gate (switch) | Class | family 2014-25 | sharp 2014-25 | league 2020-25 | 2025-only rooms (espn / sleeper / espn sharp / sleeper sharp) | Verdict |
|---|---|---|---|---|---|---|
| Fill every starting slot, K and D/ST last (`fill_starting_slots`) | legality | **+14.0 [+0.4, +27.5]**, 100% | **+14.3 [+5.3, +23.3]**, 100% | +23.2 [−2.2, +48.7], 100% | +39 / +50 / +45 / +35 (all above zero) | **Ship** (legality; it also wins) |
| No backup QB or TE first (both switches) | strategy | −3.2 [−13.7, +7.4], 99% | +5.5 [−11.2, +22.1], 99% | −19.0 [−43.6, +5.6], 83% | −5.0 / +5.5 / +5.4 / +20.4 | **Cannot tell → off** |
| No backup QB first (`no_backup_qb_first`) | strategy | −2.3 [−11.7, +7.1] | +4.3 [−13.3, +21.9] | −11.4 [−39.9, +17.2] | −2.7 / +3.2 / −1.1 / −15.5 | **Cannot tell → off** |
| No backup TE first (`no_backup_te_first`) | strategy | +0.5 [−1.5, +2.6] | +1.5 [−1.6, +4.7] | −1.3 [−4.7, +2.1] | −2.5 / +4.2 / +5.6 / +11.0 | **Cannot tell → off** |
| No QB before round 4 (`no_qb_before_round`) | strategy | +0.4 [−0.6, +1.3], 6% | +0.0 [−6.3, +6.3], 16% | +3.8 [−29.5, +37.1], 49% | +0.6 / −1.0 / −12.5 / −2.4 | **Cannot tell → off** |
| QB by round 6 (`qb_by_round`) | strategy | +1.2 [−4.2, +6.6], 60% | +6.4 [−8.4, +21.3], 51% | +12.7 [−9.9, +35.4], 51% | +10.9 / +7.6 / +22.0 / −12.7 | **Cannot tell → off** (leans positive, see below) |
| TE held before his price, rounds 5-9 (`te_rounds_held_before_price`) | strategy | 0.0, 0% | 0.0, 0% | 0.0, 0% | 0 / 0 / 0 / 0 | **Off** (it never changed a pick) |
| Roster caps QB2 RB6 WR6 TE2 (`roster_caps`) | safety | −0.2 [−5.7, +5.3] | +4.4 [−3.9, +12.8] | +13.8 [−18.5, +46.1] | +1.4 / +0.0 / +14.7 / **−51.0** | **Ship** (safety) |
| No unpriced player first (`unranked_not_first`) | safety | +0.0, 1% | −0.5, 3% | 0.0, 0% | 0 / 0 / 0 / 0 | **Ship** (safety) |
| TE by round 10 (`te_by_round`, not preregistered as a gate; exploratory arm) | — | `all` +0.4 [−0.5, +1.2] | +0.9 [−6.2, +8.1] | +17.1 [−8.0, +42.2] | −0.8 / +0.8 / +21.5 / +11.8 | **Off** (not tested as a gate; nothing to support it) |

Interaction check (`all − all_minus_X`, decision rooms). None of these
conflicts with the primary result under rule 5:

| Gate | family | sharp | league |
|---|---|---|---|
| F | +11.8 [−2.1, +25.6] | +6.0 [−3.8, +15.7] | +18.3 [−20.8, +57.5] |
| B | −2.5 [−9.9, +5.0] | +3.1 [−8.7, +14.8] | −15.9 [−49.2, +17.5] |
| Q | +0.6 [−0.4, +1.6] | −0.3 [−8.6, +8.0] | +11.7 [−21.2, +44.6] |
| D | +2.2 [−4.7, +9.1] | +8.7 [−8.3, +25.7] | +12.8 [−32.8, +58.5] |

Titles: no gate's title contrast is wholly below zero in a decision room.

### Notes on the strategy gates

- **No QB before round 4 and backup QB/TE** were based on findings 14 and
  20. Both were relabelled Low confidence today because they rest on the
  old simulator. This backtest is now the only current evidence for these
  gates, and it cannot tell either one from zero. Board order rarely puts
  a QB first before round 4: the QB floor changed only 6% of family drafts.
- **QB by round 6**: the point estimate is positive in all three decision
  rooms, both alone and inside the full set (+1 to +13). The 2025 ESPN and
  Sleeper rooms are wholly positive. Every interval in the decision rooms
  still crosses zero, so the preregistered rule keeps it off.
  - Deadline sweep inside `all`: a later deadline was never better than
    round 6. Rounds 7-12 come out about −10 in the sharp room and wholly
    negative in both noisy 2025 rooms; none is wholly negative in a
    decision room.
  - If the owner wants it on, round 6 is the value to use. The data do not
    require it.
- **QB timing sweeps** (only current evidence):
  - Earliest round (1, 2, 3, 4, 5, 6) against round 4: every difference
    in the decision rooms is within ±4, except the league room (±12, wide).
    None is wholly outside zero there. A floor of 5 or 6 is wholly better
    in the 2025 ESPN room (+6.6, +8.5) and at 6 also in Sleeper (+5.1).
  - Latest round: see the deadline sweep above.
- **The TE dead-zone gate** (fixed to hold back a reach, as `app.js` does)
  never fired. Under board order the first player on the board is almost
  never a TE priced after the current pick, because someone cheaper is
  always left. The gate mattered only while score terms reordered the
  card. Off or on, it changes nothing. Off is simpler.
- **Backup holds**:
  - `whileSlotOpen` true against false: +0.8 / −2.9 / +4.3.
  - The old simulator's hold until rounds 10 and 11 (port-only): +2.4 /
    +2.1 / +4.9, titles in the family room +2.7 pp [+0.8, +4.6].
  - Neither meets rule 7 on all-play.

## Recommended `data/draft_rules.json` switches

```
fill_starting_slots          enabled: true   params: { tail: ["DST", "K"] }
no_backup_qb_first           enabled: false
no_backup_te_first           enabled: false
no_qb_before_round           enabled: false  (params unchanged, round 4)
qb_by_round                  enabled: false  (params unchanged, round 6; the value to use if switched on)
te_by_round                  enabled: false
te_rounds_held_before_price  enabled: false
roster_caps                  enabled: true   params: { caps: { QB: 2, RB: 6, WR: 6, TE: 2 } }
unranked_not_first           enabled: true
```

The shipped file (2026-11-30.1) differs on `no_backup_qb_first`,
`no_backup_te_first`, `no_qb_before_round` and `qb_by_round`, which are all
on there. Turning them off is what the preregistered rule says. This exact
set (`rec_FCU`) was run after the results, paired with plain and shipped
(the rerun reproduced all 30,240 shared sims of the main run exactly):

| Contrast (all-play ×1000) | family | sharp | league | wins/season |
|---|---|---|---|---|
| recommended − plain | +13.3 [−0.5, +27.1] | **+14.1 [+2.7, +25.6]** | +25.8 [−5.8, +57.5] | +0.18 / +0.18 / +0.31 |
| recommended − shipped | −0.4 [−10.4, +9.6] | −9.4 [−29.9, +11.1] | −3.3 [−36.7, +30.2] | 0.00 / −0.16 / −0.10 |
| recommended − fill alone | −0.6 [−5.6, +4.3] | −0.2 [−6.6, +6.3] | +2.6 [−5.4, +10.6] | 0.0 / 0.0 / +0.03 |

So the recommended set and the shipped set cannot be told apart. The point
estimate in all three decision rooms slightly favours shipped, about 0.1
wins a season, inside the noise. The difference is almost entirely the QB
deadline (see the notes above). The owner can keep `qb_by_round` on at
round 6 at no measurable cost. The rule just does not let the data claim it
helps.

## Kicker and D/ST timing

- Drafting K and D/ST at all, as the last two picks, is worth a lot
  against leaving them to the wire.
  - `all_F_notail − all`: −11.8 [−25.6, +2.1] family, −6.0 sharp, −18.3
    league, and −36 to −54 (all wholly negative) in the 2025 rooms.
  - Keep the tail.
- A kicker priced on the board at his FFC ADP, taken when he is the first
  name (port-only), beat "K dead last" inside `all`:
  - +12.2 [+5.2, +19.2] family, +23.6 [+4.4, +42.8] sharp, +23.1
    [−3.8, +50.1] league; titles +1.4 pp [+0.3, +2.5] in the family room.
  - Rule 7 is met, but I do not recommend shipping it from this evidence:
    1. The simulator's bots take K only in their last two picks. In the
       real league 18% of kickers went in rounds 8-10 and 75% in rounds
       14-16, so the sim hands an early taker the best kicker unopposed.
    2. The port-only arm has no kicker cap, and it drafted 1.8 kickers per
       roster.
    3. The app's board carries no kickers.
  - It is worth a dedicated test with the bots' K timing calibrated to the
    league and a K cap of 1.

## Board price (addition 2): FFC vs ESPN vs mean(FFC, ESPN)

n = 6 seasons (2020-2025, the only seasons with both sources locally, all
in the tuned window). Plain board order and the shipped gates, each
re-priced. Same seeds, same rooms.

| Contrast (all-play ×1000) | family | sharp | league | Verdict |
|---|---|---|---|---|
| ESPN − FFC, plain | −22.4 [−44.7, −0.2] | +38.3 [+6.3, +70.3] | −28.9 [−134.5, +76.8] | **Do not switch** (wholly below in family; it flips sign with the room) |
| mean − FFC, plain | +1.8 [−12.9, +16.5] | +21.5 [−15.8, +58.7] | +7.9 [−39.2, +55.1] | **Cannot tell → keep FFC** |
| ESPN − FFC, shipped gates | −23.3 [−53.8, +7.1] | −17.1 [−101.7, +67.6] | −42.8 [−149.6, +64.0] | Cannot tell → keep FFC |
| mean − FFC, shipped gates | −3.8 [−27.1, +19.5] | −11.8 [−86.4, +62.7] | +14.3 [−53.0, +81.6] | Cannot tell → keep FFC |

- The ADP-source study's finding (the mean predicts this league's picks
  best) is about forecasting opponents. Ordering your own board by that
  forecast did not win here.
- Six seasons resolve only effects above about ±15 (family) to ±50
  (league). The deterministic league room swings ±100 by season.
- Two confounds: the family and sharp bots themselves draft from FFC, and
  ESPN's 2021-22 ADP lists only about 200 players.

## Stability across opponent models

- Fill-every-slot is positive in all seven rooms.
- Every strategy gate changes sign from one room to another. Examples:
  backup QB/TE −19 in the league room and +20 in sharp 2025; QB-by-6 +22
  in ESPN sharp and −13 in Sleeper sharp; roster caps −51 in Sleeper sharp
  2025 (one season).
- The full set against plain: family +13.7 [−5.5, +33.0], sharp +23.5
  [+2.3, +44.8], league +29.1 [−5.9, +64.1]. Most of that is the fill gate.
- By window, the full set against plain:
  - 2014-19 (clean): +4.3 family (3/6 seasons won), +5.3 sharp (4/6).
  - 2020-25 (tuned): +23.1 family, +41.8 sharp.
  - The gain is concentrated in the window where rules and bots were tuned.

## What 12 seasons cannot resolve

- The half-width of the interval in the decision rooms is about ±10-20
  all-play ×1000 (0.15-0.3 wins a season), and ±35 in the six-season
  league room.
- A gate that changes a few drafts in a hundred (the QB floor, unpriced,
  TE dead zone) cannot be told from zero at any affordable n. Its verdict
  is about relevance, not sign.
- The simulator's own fixed behaviour bounds what can be learned:
  - the bots' K/D-ST timing;
  - D/ST points from the points-allowed tier plus a constant (no
    play-by-play is stored for 2014-2025);
  - the hero's in-season management is the default waiver policy in every
    arm.

## Not preregistered, worth a test

The simulator's old "board order" baseline (`old_bpa`: backup holds to
rounds 10 and 11 plus a 0.93/1.08 price nudge toward empty starting slots)
beat the shipped card:

- family +17.1 [+4.8, +29.4] (10 of 12 seasons won)
- sharp +21.3 [+2.9, +39.6]
- league −2.3 [−42.4, +37.9]

It was in the study for continuity only, so this is a lead, not a verdict.
The candidate is "lean toward an empty starting slot" as a mild score term,
tested under its own preregistration.

## Cross-check against the current app.js (end of work)

Latest re-run: `app.js` sha256 `792b98874829ea06…` and rules file
`99d3e8841a1e1e83…` (version 2026-11-30.2, where the draft builder set the
gate switches from this verdict: fill, caps and unpriced on; both backup
gates, the QB floor, the QB deadline, the TE deadline and the TE gate off).

- 3,170 states: 2,000 random, all 1,152 picks of the six real drafts, and
  18 built states where a forced open QB or TE slot has nobody left on the
  board (the app's "Any QB" / "Any TE" row; every configuration with the
  fill switch on returns it on all 18, port and app alike).
- 36 configurations, including the rules file exactly as it stands.
- 114,120 comparisons: 0 disagreements between app and port, 0 between
  port and the fast twin, no JS errors, no missing switch ids.

The same `app.js` and rules hashes as the previous re-run (113,472
comparisons, without the 18 exhausted-slot states); the "Any <pos>" fix
was already in that `app.js`, but no checked state reached it until the 18
were added. Earlier checks: `060fd81a…` / 2026-11-30.1, 110,320 comparisons, 0
disagreements; mid-study `8723cb90…`, 50,820 comparisons, 0 disagreements.
Details in `out/xcheck_report.json`. The configurations exercise every
switch the app has, including `te_by_round`, `whileSlotOpen` true and
false, and an empty K/D-ST tail, not only the shipped settings.
