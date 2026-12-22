# Pre-registration: a positional-scarcity signal for the draft card

Written 2026-12-21, before any script in this folder was run and before any
number below was computed. Changes after this point are dated at the bottom.

## Why

The owner drafted in 2026 with a card that is board order plus lineup gates.
It never said how much each position would fall off before the next pick, and
it ignored what was already on the roster (in the replay it names a second
QB at six turns). The question: is there a scarcity signal that is (1) true
as information and (2) better than board order as a policy?

## What was already known (so it is not a prediction)

- `simfl` finding 03 (old simulator, seasons 2020-25): a wait-cost drafter
  (`pick_value`) beat the old board-order bot by +23 ±10 all-play ×1000 against
  sharp bots, and by about +4 (a tie) against the noisy family bots.
- `research/draft_card_backtest/VERDICT.md`: the old board-order bot, which
  nudges toward empty starting slots (×0.93 / ×1.08), beat plain board order by
  +10.7 [+2.9, +18.5] (family) and +23.5 [+8.1, +38.9] (sharp). It was named a
  lead for a separate preregistered test. Arm `lean` below is that test.
- `research/adp-source`: mean(FFC, ESPN) predicts this league's picks best over
  five drafts; on 2026 ESPN alone made fewer yes/no errors.

So a positive sharp-room result here is partly expected, from the same
seasons, and is weaker evidence than its interval suggests.

## Signals

T = teams, N = the pick on the clock, F = my next pick, H = my first later
pick with at least T/2 opponent picks between N and it (H = F except on the
short side of the turn, where F comes back after a handful of picks).
f_pos(slot) = historical season points by draft slot, a + b ln(slot).

- **(a) Drop-off.** f(best at the position now) − E[f(best at the position
  still there at H)], the expectation over who gets taken.
- **(b) Starter count.** Starter-grade players left at the position (board
  position rank within T × (starters + half a flex for RB and WR)) beside the
  number of teams that pick before H with that starting slot open.
- **(c) Roster-aware drop-off.** L(my roster + best now) − E[L(my roster + best
  at H)]. L = my lineup's points by slot curve: starters at full value, an
  empty slot at the last drafted slot's value w_pos = f_pos(T × rounds), the
  k-th backup at u(k) × max(0, value − w_pos), where u(k) is the chance that at
  least k of the n starters he can cover are out in a week,
  P(Binomial(n, m) ≥ k). m = (games missed + the bye) / 18 from finding 37:
  QB .170, RB .198, WR .182, TE .207. Positions joined by a flex form one
  group (RB, WR and the flex: n = 5, m = the mean of the two).
- **(d) Lean** (policy only). Board price × 0.93 if the player fills an open
  starting slot, × 1.08 if not. Constants from the old bot, not tuned here.

Curves: refit a + b ln(ADP) per position on 2014-2025 with the season being
scored or simulated left out, by `fit_pick_value.py`'s method (every player on
the ADP board; no stats = 0 points).

## Part 1. Information tests

**Drafts.** The league's real drafts of 2020 and 2022-2025, all 12 seats. 2021
is left out everywhere: its ESPN record is an offline lineup-slot entry, not a
draft order (`research/adp-source`). 2026 is a holdout: scored once with
parameters fitted on the five earlier drafts, never used to choose anything.

**1a. "Gone by my next pick".** Unit: a player on the card slate (first 3 RB,
3 WR, 2 QB, 2 TE by board price) at a turn, not taken by the team on the clock.
Truth: an opponent took him before the horizon. Scored at F and at H.
Models, simplest first:

| id | model | fitted |
|---|---|---|
| S0 | the card's current yes/no simulation (ESPN order, need-aware) | - |
| S1 | yes/no: FFC ADP earlier than the horizon pick | - |
| S2 | ADP with spread: price ~ Normal(ADP, sd = c + d × ADP), given he is still here at N; on FFC, ESPN, mean | c, d |
| S3 | queue: logit = a + b ln((q+1)/(k+1)), q = available players ahead of him in the room's order (mean of FFC and ESPN), k = opponent picks before the horizon; also on FFC and ESPN order | a, b |
| S4 | S3 + c × share of those k picks held by teams with that starting slot open | a, b, c |

Fits are leave-one-draft-out (LODO). Scores: Brier (primary), log loss, hard
accuracy at 50%, reliability in tenths. Intervals: bootstrap over whole drafts,
and over players within drafts.
**Selection:** the simplest model whose pooled LODO Brier at H is within 0.002
of the best. The policy uses it, refitted on the FFC order (the only order the
simulated rooms have), LODO in league-room seasons.

**1b. Drop-offs.** At every turn and position, regress realised on predicted
drop-off: (i) in curve points (who was actually left at H: tests the room
model); (ii) in real season points of the two players (tests curve and room);
(iii) on 2014-2025 boards drafted exactly in ADP order, gaps of 12 and 22
picks, real season points (tests the curve, 12 seasons). Slope 1 is right.
Intervals: bootstrap over seasons. Also: the realised drop-off at the position
the signal ranks first, minus that at the board-order pick's position.
(b) is tested by adding it to (ii) as a second regressor.

**What may be displayed as a fact.**
- *A percentage* ("61% gone by #38"): the chosen model's LODO Brier beats S1 and
  the base rate with a draft-bootstrap interval wholly below zero against S1;
  every reliability tenth with n ≥ 100 is within 0.10; and its 2026 Brier is no
  worse than S0's and S1's.
- *Points* ("−24 pts by #38"): slope (i) in [0.7, 1.3] and slope (iii) in
  [0.5, 1.5] with an interval above zero. Otherwise names only.

## Part 2. Policy test

**Harness.** `research/draft_card_backtest` unchanged and imported: same league
(`OWNER_LEAGUE` with the pre-week-1 fill), rooms, seeds, seat rotation and
outcome records. Reference `rec_FCU` = the shipped card (board order with fill,
roster caps and priced-first). Every arm keeps those three gates; only the
order inside them changes.

| arm | choice at each pick |
|---|---|
| `rec_FCU` | the shipped card (reference) |
| `plain` | board order, no gate (context) |
| `mv_full` | the position whose first allowed player has the largest (c); ties within 0.5 points go to board order |
| `mv_tie12` | the same, only among players priced within 12 picks of the shipped card's top |
| `mv_tie6` | within 6 picks |
| `drop_tie12` | (a) instead of (c), within 12 picks (roster-blind) |
| `lean` | (d) |

**Rooms.** Decision rooms `family` and `sharp` (2014-2025) and `league`
(2020-2025; 2021 stays in for comparability with the earlier study, and its
exclusion is reported). Sims a season 480 / 240 / 240. If a timing pilot (one
block a room, wall time only, outcomes not read) projects more than 60 minutes
on the cores that are free, all counts are scaled by one common factor and the
factor is reported.

**Analysis.** As before: season is the unit, 95% Student-t over season means,
all-play ×1000 primary; titles, wins and points secondary. Primary family: 5
arms × 3 rooms, arm − `rec_FCU`, Holm-adjusted over the 15. Leave-one-season-out
for any interval that excludes zero. 2014-19 and 2020-25 also shown separately.

**Decision rule.**
1. *Do not ship as an order*: all-play or titles wholly below zero in any
   decision room.
2. *On by default*: not 1; all-play wholly above zero in at least one decision
   room; Holm p < 0.05 there; survives dropping any one season.
3. *Off-by-default switch*: neither 1 nor 2. If an interval is wholly above
   zero but fails Holm or the season drops, the label is "leans positive, not
   established"; otherwise "cannot be told from board order".
4. `mv_tie12` is the arm of interest if several qualify equally (named now, so
   the best of five is not picked afterwards).

A display is judged by Part 1 only. A null in Part 2 does not remove a true
fact; a good Part 1 does not license an order.

## Part 3. The owner's 2026 draft

The 16 real turns, draft-day board, frozen parameters. A description, not a
test: one draft, seen by the author of this file in outline already (the six
second-QB turns). Nothing is tuned on it.

## Changes after first writing

1. 2026-12-21, before any script was run: the machine is shared and
   overloaded, so the policy test runs on at most 6 niced workers with
   192 / 96 / 96 sims a season (family / sharp / league) instead of
   480 / 240 / 240. No season, room or arm is dropped. The earlier study's
   simulation noise was 1-3% of season-to-season variance at the full counts;
   the share at these counts is reported with the results.
2. 2026-12-21, before any script was run: H falls back to F when no later pick
   of mine has T/2 opponent picks before it (the last turns of a draft).
3. 2026-12-21, after Part 1a was read (it chose S2 on the mean of FFC and ESPN)
   and while Parts 1b and 2 were running, neither output read. Prompted by the
   season's draft forensics (`research/season-review-2026/draft_forensics`),
   which looked at the owner's pick 86. All of it is **exploratory**: outside
   the 15 primary contrasts, unable to earn "on by default".
   - Policy arm `mv2_tie12`: `mv_tie12` with three changes. (i) Absences are
     enumerated player by player, so a spare WR cannot cover a missing RB
     starter; signal (c) lets any backup in the RB/WR group cover any slot, which
     may hide thin RB depth. A player is worth value ÷ (1 − m) in the weeks he
     is in, and an empty slot is worth the floor. (ii) Only players with an ADP
     count as "best left". (iii) On the short side of the turn the two picks are
     chosen together: the best first position, then the best second given the
     first, and the one more likely to be gone by F is taken now.
   - Calibration and drop-offs repeated with only FFC-priced players counted.
   - Lead-back count: RBs first on their team by ADP. (iv) Do they return more
     than the RB curve says at the same slot (2014-2025, slots 1-72 and 73-200)?
     (v) Does the fall in their number add to the curve drop-off at RB?
   Nothing here is tuned to pick 86.
4. 2026-12-21, after Parts 1a and 1b were read, policy output still unread.
   **Exploratory.** 1a showed the chosen model says QBs go too often and backs
   and receivers too rarely, in the five drafts and in 2026, and 1b's slope (i)
   failed its [0.7, 1.3] band. Check whether a recalibration fixes both: S5 =
   logit(gone) on logit(S2), the need share, and one offset for RB/WR. Scored
   LODO and on 2026. It has been seen after the fact, so 2026 is no longer a
   clean holdout for it. The policy arms are not changed. Also: is the expected
   number of starter-grade players left at H right, by position?
