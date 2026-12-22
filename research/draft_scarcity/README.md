# Positional scarcity on the draft card: verdict (2026-12-21)

The rule is in `PREREGISTRATION.md`, written before any result, with four
dated changes (3 and 4 are exploratory). The build instructions are in
`SPEC.md`. Every number is in `out/*.md` and `out/*.json`.

## Answer

**Show what is left; do not let it pick.**

- **Ship as a displayed fact:** how many top players are left at each position,
  about how many will be left at your pick after the pair, and the chance the
  next one is gone. These chances are roughly right and better than what the
  card shows now.
- **Do not ship points.** "Waiting costs 13 pts" failed its test, and that
  includes the Wait column on the card today: remove it.
- **Do not ship an order.** No scarcity rule beat board order. One of them, the
  roster-blind drop-off, was worse in the league room.

## Signals tested

| signal | for a drafter on the clock | verdict |
|---|---|---|
| Count left | "4 top-30 backs left, about 1 by #83" | show |
| Chance gone | "Jacobs: about 80% gone by #83" | show |
| Lead backs left | "7 teams' first backs left, about 4 by #83" | show, as a count |
| (a) Drop-off in points | best now minus the likely best later, by past points at that draft slot | do not show |
| (c) Roster-aware drop-off | the same, for what he adds to your lineup and bench | do not show |
| (d) Lean | board price nudged 7-8% toward an empty starting slot | order only: null |

**How this differs from value over replacement.** VOR compares a player with a
fixed baseline, the same at every pick. These compare now with your own later
pick, so they depend on your slot and on who has gone. The counts use no value
at all.

**Two horizons.** Slot 11 picks in pairs, so on the first of a pair the next
pick is two opponents away and everything looks safe. Numbers are therefore for
the first later pick with at least half a round of opponents before it. From
#59 that is #83, not #62.

## 1. Are the chances right?

The first few players at each position, at every turn of the league's 2020 and
2022-25 drafts, scored on drafts left out of the fit; 2026 scored with the
earlier fit. 2021 is excluded (entered offline). Brier: lower is better.

| | pick after the pair | 2026 | next pick | 2026 |
|---|---|---|---|---|
| calls | 8,384 | 1,673 | 7,817 | 1,563 |
| ADP yes/no | .432 | .282 | .499 | .320 |
| card's current yes/no simulation | .295 | .265 | .287 | .268 |
| same chance for everyone | .250 | .252 | .245 | .239 |
| **chosen: ADP with spread, mean of FFC and ESPN** | **.189** | **.156** | **.178** | **.151** |
| with the RB/WR correction (exploratory) | .180 | .137 | .171 | .135 |

- Chosen model minus ADP yes/no, after the pair: −.243 [−.267, −.224],
  resampling drafts. Every tenth is within 5 points of the truth in the five
  drafts.
- **So yes, a probability can replace the yes/no.** At a 50% cut the gain is
  small (after the pair: 70.7% right against 70.5%; in 2026, 74.2% against
  73.5%). The gain is in admitting doubt.
- **Which opponent model:** the mean of FFC and ESPN. FFC alone is close
  (.195); ESPN alone was clearly worse in 2026 (.182).
- **In 2026 it ran low in the middle:** "about 35%" happened 49% of the time.
  Without the correction it called QBs gone too often and backs and receivers
  too rarely, in both periods. The correction helps (−.009 [−.014, −.005]) but
  in 2026 backs were still said 40% gone and 54% were. It was added after seeing
  these results, so 2026 is not a clean test of it.
- **Counts:** top-30 backs left after the pair, said 7.0 on average, was 8.1,
  within one 46% of the time. QB and TE are within one 74% and 82%.
- Lead backs lost: said 2.8, was 2.7.

## 2. Are the points right?

| realised on predicted, 1 = right | slope | needed |
|---|---|---|
| curve points, who was really left | 0.56 [0.51, 0.60] | 0.7 to 1.3: **fails** |
| the same, with the correction | 0.61 [0.54, 0.65] | (exploratory) |
| the same, card's current simulation | 0.56 [0.51, 0.61] | (exploratory) |
| season points of the two players | 0.26 [0.08, 0.47] | - |
| season points, boards in exact ADP order, 2014-25 | 0.62 [0.37, 0.91] | 0.5 to 1.5: passes |

A predicted drop is a real drop, but only about half as large as it says, least
reliable in rounds 1-4 (slope 0.51; 0.8 after). At the very next pick, for the
first of a pair, the slope on season points is −0.04 [−1.94, +0.87]: no signal.

**Lead backs.** Each expected lead back lost went with 3.3 [0.3, 6.5] more points
of drop at RB than the curve said, but lead backs did not clearly beat the curve
at the same slot (slots 73-200: +12.6 [−4.1, +27.5], 54 players). A lead from
five drafts and several looks. It supports a count, not a claim.

## 3. Does drafting by it win more?

Same simulator, rooms and seeds as `research/draft_card_backtest`; 4,032 of 4,032
reference sims reproduced exactly. Arm minus the shipped card, all-play ×1000
(14 ≈ 0.2 wins a season), 95% t over seasons.

| order | noisy bots 2014-25 | sharp bots 2014-25 | this league's order 2020-25 | verdict |
|---|---|---|---|---|
| (c), any player | +2.4 [−7.9, +12.7] | +10.4 [−22.9, +43.7] | −12.9 [−54.6, +28.7] | cannot tell |
| (c), within 12 picks | +1.5 [−7.9, +10.9] | +10.5 [−22.9, +43.8] | −17.7 [−58.0, +22.6] | cannot tell |
| (c), within 6 picks | +1.8 [−7.1, +10.8] | +15.5 [−17.2, +48.2] | −13.8 [−50.7, +23.2] | cannot tell |
| (a), within 12 picks | −5.1 [−14.4, +4.2] | −17.5 [−54.4, +19.4] | **−35.5 [−59.7, −11.4]** | **do not ship** |
| (d) lean | +2.8 [−1.5, +7.2] | +13.6 [−2.5, +29.7] | +1.1 [−20.7, +22.9] | cannot tell |
| (c2) exploratory: absences player by player, pair chosen together | +2.5 [−6.9, +11.8] | +7.4 [−22.4, +37.2] | −5.7 [−45.6, +34.3] | cannot tell |

- Smallest Holm-adjusted p over the 15: 0.19, for the loss. No title interval
  excludes zero.
- **The old wait-cost edge does not hold up outside its own seasons.** Finding 03
  had +23 against sharp bots in 2020-25. Here (c) is +43 [−15, +100] in 2020-25
  and −22 [−46, +3] in 2014-19.
- **The "lean" lead did not confirm:** against sharp bots +26 [+6, +47] in
  2020-25, +1 [−26, +27] in 2014-19.
- By the preregistered rule the "cannot tell" orders may exist as switches, off
  by default. I would not build them.
- **None cures the second QB.** (c) still drafts 2.0 QBs a team, because once
  starters are filled every drop-off is near zero and board order decides. In the
  2026 replay it names a second QB at the same six turns as today's card.

## 4. A roster discount hides scarcity

At pick 86 of 2026 the owner had 3 RB and 3 WR. The roster-aware number cut the
RB drop-off from 2.4 to 0.6 and WR from 0.8 to 0.2, leaving TE on top. That is
the same mistake the draft-day page made with its "bench" discount. Counting
absences player by player (c2) did not fix it (0.7). So the display is
roster-blind, with "you have 3" printed beside it.

## 5. The 16 turns of 2026

Draft-day information only, except "was". Counts are now → expected after the
pair (was). Players and all four positions: `out/replay_2026.md`.

| pick | took | card's first | by | top-30 RB | top-30 WR | top-12 QB | top-12 TE | lead backs | order (c) says |
|---|---|---|---|---|---|---|---|---|---|
| 11 | Christian McCaffrey | Christian McCaffrey | #35 | 25 → 12 (16) | 25 → 12 (16) | 12 → 11 (10) | 12 → 11 (10) | 27 → 14 (18) | RB |
| 14 | De'Von Achane | De'Von Achane | #35 | 22 → 12 (15) | 25 → 12 (16) | 12 → 11 (10) | 12 → 11 (10) | 24 → 14 (17) | RB |
| 35 | Zay Flowers | Zay Flowers | #59 | 14 → 6 (5) | 16 → 4 (7) | 10 → 8 (7) | 10 → 9 (9) | 16 → 8 (8) | WR |
| 38 | Cam Skattebo | Jameson Williams | #59 | 14 → 6 (5) | 14 → 4 (6) | 9 → 8 (7) | 10 → 9 (9) | 16 → 8 (8) | RB |
| 59 | Jameson Williams | Jameson Williams | #83 | 4 → 1 (0) | 6 → 1 (1) | 7 → 4 (6) | 9 → 7 (5) | 7 → 4 (3) | WR |
| 62 | Parker Washington | DJ Moore | #83 | 4 → 2 (0) | 4 → 1 (0) | 7 → 5 (6) | 9 → 7 (5) | 7 → 4 (3) | QB |
| 83 | Dak Prescott | Dak Prescott | #107 | 0; next tier 22 → 16 (13) | 0; next tier 18 → 10 (12) | 6 → 3 (4) | 5 → 3 (3) | 3 → 2 (0) | QB |
| 86 | Chris Godwin | Matthew Stafford | #107 | 0; next tier 20 → 15 (13) | 0; next tier 18 → 10 (12) | 5 → 3 (3) | 5 → 4 (3) | 1 → 0 (0) | QB |
| 107 | Dallas Goedert | Matthew Stafford | #131 | 0; next tier 13 → 9 (5) | 0; next tier 11 → 5 (4) | 3 → 1 (2) | 3 → 2 (2) | 0 → 0 (0) | QB |
| 110 | Stefon Diggs | Matthew Stafford | #131 | 0; next tier 12 → 9 (5) | 0; next tier 10 → 5 (4) | 3 → 1 (2) | 2 → 2 (1) | 0 → 0 (0) | QB |
| 131 | Najee Harris | Matthew Stafford | #155 | 0; next tier 5 → 3 (3) | 0; next tier 3 → 1 (1) | 2 → 1 (1) | 1 → 1 (1) | 0 → 0 (0) | QB |
| 134 | Rashid Shaheed | Matthew Stafford | #155 | 0; next tier 5 → 3 (3) | 0; next tier 2 → 1 (1) | 2 → 1 (1) | 1 → 1 (1) | 0 → 0 (0) | QB |
| 155 | Tre Tucker | Jared Goff | #179 | 0; next tier 3 → 2 (2) | 0 | 1 → 0 (0) | 1 → 1 (0) | 0 → 0 (0) | QB |
| 158 | Denzel Boston | Hunter Henry | #179 | 0; next tier 3 → 2 (2) | 0 | 0; next tier 7 → 5 (7) | 1 → 1 (0) | 0 → 0 (0) | TE |
| 179 | Raiders D/ST | D/ST | #182 | 0; next tier 2 → 2 (2) | 0 | 0; next tier 7 → 7 (7) | 0; next tier 3 → 3 (3) | 0 → 0 (0) | - |
| 182 | Trey Smack | Kicker | - | 0; next tier 2 → 2 (2) | 0 | 0; next tier 7 → 7 (7) | 0; next tier 3 → 3 (3) | 0 → 0 (0) | - |

What it shows: at #59 and #62 the strip said one or two of the four top-30 backs left
would last to #83. None did. At #86 it said the last lead back would probably go. It could
not say that one of those backs would turn out well, or that taking one was
right: this is one draft, and it validates nothing.

## Limits

- One league, five usable drafts, one group of managers. ESPN's 2026 column is
  a rank; earlier years are average picks.
- "Top-30" means by ADP, not a judgement that a player is good.
- The simulator resolves about 0.15-0.3 wins a season against ADP bots, 0.6 in
  the league room; the wide intervals allow real effects either way. Sims were
  cut to 192 / 96 / 96 a season because the machine was shared: simulation noise
  is 4-24% of season variance, 54% for `lean` in the noisy room.
- Nothing here tests whether seeing the counts makes the owner draft better.

## Rerun

From the repo root, with `P=.venv-league-sim/bin/python` and
`D=research/draft_scarcity` (seconds each, except the simulations: about 13
minutes for each run on 6 workers of a busy machine):

    $P $D/calibrate.py; $P $D/dropoffs.py; $P $D/extra.py; $P $D/recal.py
    nice $P $D/run_policy.py --jobs 6; nice $P $D/run_policy.py --extra --jobs 6
    $P $D/analyze_policy.py; $P $D/replay_2026.py; $P $D/make_vectors.py
    $P -m unittest $D/test_signals.py; node --test $D/test_reference.cjs
