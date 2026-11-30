---
id: draft-board
title: Snake draft board with deterministic pick prediction
status: implemented
---

**As a user, I want** a Sleeper-style draft board — every team's picks laid
out on the snake — plus a "Simulate to my pick" simulation, so I can answer "will
this player make it back to me?" and "should I take a QB now?" with
evidence instead of vibes.

## Steps
1. Open the **Draft Board** tab (or press **B**).
2. Set my slot in Settings → Draft (or the setup card), or let it
   auto-detect from my first pick. The toolbar shows a read-only
   "12 teams · 16 rounds · your slot: N · change in Settings → Draft"
   summary (the Teams / Slot / Rounds selects also appear there in Debug
   mode).
3. Click **Simulate to my pick** — predict mode stays on, re-simulating after
   every real pick; **Return to live** removes the simulation.

## Expected
- A grid, one column per team, one row per round, snake numbering
  (1.01 … 1.12, then 2.12 back to 2.01). Filled cells show the player's
  short name (first-initial abbreviation) on a position color (QB/RB/WR/TE/
  K/DST each get a color); pick number, position, and full name live in the
  cell tooltip. Names stay on one line, ellipsized if they still don't fit —
  with 12+ columns horizontal space is the premium, and wrapping would
  reserve a second name line in every cell of the board.
- **The whole grid fits the panel** — columns shrink to the available width
  (no minimum), so a 12-team × 16-round board never needs horizontal
  scrolling; empty future cells show just the tiny pick label.
- Real picks keep their full position color (pick labels at least
  4.5:1); simulated cells have a dashed orange border **and** say "sim"
  after the pick number, so prediction vs real is not colour-only.
  Off-board picks (K/DST) still occupy their slot.
- My column is outlined; my next pick's cell is highlighted pink, and the
  main player table shows a matching pink "Your next pick — #N (x picks
  away)" line at the same depth.
- Team headers show the team name plus drafted-position counts (RB2 WR1 …;
  positions with none drafted are omitted). The needs detail lives in the
  header tooltip: "needs QB, TE" (or "starters ✓"), escalating to "REALLY
  needs RB" when the team is deep in the draft with none of them (no RB/WR
  by round 4, no QB by round 10, no TE by round 12). The Your Team panel
  bolds badly-needed positions in its "Still need" line using the same
  thresholds. A badly short team also says so **in the header**, as
  text ("needs QB" in red under its counts) — it used to be hover-only.
- Clicking a header asks first ("Set your draft slot to 3?") and only
  then sets/unsets my slot; it used to change the slot silently on any
  stray click.
- **Simulate to my pick** deterministically simulates only the picks between now
  and my next turn — the decision-relevant window. By default opponents
  draft by their own site's rankings (ESPN or Sleeper, whichever the draft
  is on; falls back to board rank), adjusted for each team's needs (no
  early second QB/TE, positional caps, forced starter-filling late). No AI
  involved. It requires a known slot; on the clock it simulates nothing
  (there are no picks before mine) but still shows the outlook.
- When there is no next pick the outlook says why, in words: rounds set
  too low ("Pick 182 is beyond 12 x 15 = 180 — rounds is probably wrong",
  with a **Set 16 rounds** button), slot unknown ("set it in Settings →
  Draft"), or my last pick made. It never says "click your column
  header" when the cause is something else.
- A toolbar button next to **Return to live** always states which ranking
  the bots are using ("Bots: ESPN ADP") and opens a popover holding the two
  controls: **Bots follow** picks the ranking they draft by — site ADP
  (auto), ESPN ADP, Sleeper rank, or my board rank (edits included) — and
  **Bot style** switches between need-aware (the wouldDraft filter above)
  and pure best available (strictly the next name in the ranking). Changing
  either re-simulates immediately when predict mode is on. The label is
  never hidden behind the gear: it is the assumption every surprising
  prediction traces back to, so it stays on screen.
- The popover closes on Escape, or on any click outside it (clicks
  inside it never close it); the gear's `aria-expanded` tracks the
  open state.
- Simulated cells are colored with a dashed orange border; on the main
  table, players predicted gone before my next pick get an orange tint.
- An outlook answers the meta-game question per position: best available
  **now** vs **Yours at <pick>**, how many are **taken before you**, who
  I get **if I pass** until my *following* pick, and the **cost of
  waiting** — what passing costs in season points a pick at that slot has
  historically returned (not a player projection), with the board
  spots lost shown underneath as the familiar sanity check. Under a point
  the cell reads "nothing" rather than a bare 0; a position that empties
  out entirely reads "runs out".
- **The cost is priced in points, not rank spots.** Each position has a
  fitted points-per-draft-slot curve, `E[season pts] = a + b·ln(slot)`
  (`PICK_VALUE_FITS`, the pooled 2020–2025 standard-scoring rows of
  `engine/league-sim/data/pick_value_fits.json` — the same curves the
  league-sim's `pick_value` drafter wins with). Waiting costs
  `E(pos, rank now) − E(pos, rank if I pass)`. Rank spots are not
  comparable across positions and counting them inverts the answer: from
  1.01 a 30-spot TE slide is ~29 points while a 16-spot RB slide is ~107,
  so a spot-counting board recommends the tight end.
- Every name in the outlook carries **two** numbers: my board rank (what
  the cost is priced off) and the ranking the bots sort on (what decides
  who actually disappears), with a legend naming both, plus what the points
  are and where the curve comes from — the legend's first line stays
  visible and the explanation folds into a "what the points mean"
  disclosure that stays open across re-renders once opened. Showing only the first makes any
  player my board rates well above the site's look like a broken
  simulation — the ESPN-36 / board-18 gap is the explanation.
- The outlook's headline points at the answer instead of computing its own:
  "Your pick now — the card's top: **X**" (off the clock "At your pick 21 —
  …") with the card's reason. The pick itself is the decision card's job
  (see decision-card), which is the same on every tab and does not need
  predict mode; this table is the detail behind its wait costs.
- **Predict and live coexist**: predict mode persists, and every new real
  pick (or slot / league-shape change) re-simulates the window instead of
  leaving a stale overlay — the outlook is marked "live". While the mode is
  on, the toolbar swaps the button for **Return to live**, which drops
  the simulated picks (real picks always render as they arrive either way).
- **Layout:** the Draft Board tab scrolls as a whole when the outlook is
  tall, and the grid keeps at least a 16rem strip of its own; at 1280x720
  and 1440x900 nothing overlaps Your Team (the grid used to collapse to
  0-11px with the legend drawn over "Still need"). A toolbar **New
  draft** button opens the start-new-draft prompt.
- Teams / slot / rounds persist (defaults 12 / auto / 16), as do the bot
  ranking/style selects (defaults site ADP / need-aware); predict mode
  persists too and is cleared by Reset draft state.

## Verify against
- `webapp/app.js` — `renderBoard()`, `renderOutlook()`, `computePrediction()`,
  `runPrediction()`, `predictDraft()`, `wouldDraft()`, `snakeTeamForPick()`,
  `nextPickForTeam()`, `pickLogEntries()`, `effectiveSlot()`, `yourNextPick()`,
  `renderAll()` (auto re-simulation), `expectedPoints()`, `waitCost()`,
  `PICK_VALUE_FITS`, `BENCH_WEIGHT`, `FLEX_POSITIONS`, `BADLY_NEEDED_BY_ROUND`
- `webapp/app.js` — `nextPickProblem()`, `roundsProblem()`
- `webapp/index.html` — `#board-view`
