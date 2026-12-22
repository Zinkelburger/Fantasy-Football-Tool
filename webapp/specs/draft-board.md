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
  main player table shows a matching pink "Your pick 59, 14 away" line at the
  same depth.
- Team headers show the team name plus drafted-position counts (RB2 WR1 …;
  positions with none drafted are omitted). The needs detail lives in the
  header tooltip: "needs QB, TE" (or "starters ✓"), escalating to "REALLY
  needs RB" when the team is deep in the draft with none of them (no RB/WR
  by round 4, no QB by round 10, no TE by round 12). A badly short team also says so **in the header**, as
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
  (there are no picks before mine).
- When there is no next pick a line above the grid says why, in words: rounds set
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
- While simulating, one line above the grid says which picks are simulated and
  from which ranking. The per-position table that used to sit here is gone:
  the position table beside my options has the settled numbers (see
  decision-card), and the points cost of waiting was removed because it failed
  its calibration test (`research/draft_scarcity/README.md`).
- **Predict and live coexist**: predict mode persists, and every new real
  pick (or slot / league-shape change) re-simulates the window instead of
  leaving a stale overlay. While the mode is
  on, the toolbar swaps the button for **Return to live**, which drops
  the simulated picks (real picks always render as they arrive either way).
- **Layout:** the grid keeps at least a 16rem strip of its own. In a wide
  window the options sit beside the tabs; opening the Draft Board puts it
  under them, at full panel width. A toolbar **New draft** button opens the
  start-new-draft prompt.
- Teams / slot / rounds persist (defaults 12 / auto / 16), as do the bot
  ranking/style selects (defaults site ADP / need-aware); predict mode
  persists too and is cleared by Reset draft state.

## Verify against
- `webapp/app.js` — `renderBoard()`, `renderOutlook()`, `computePrediction()`,
  `runPrediction()`, `predictDraft()`, `wouldDraft()`, `snakeTeamForPick()`,
  `nextPickForTeam()`, `pickLogEntries()`, `effectiveSlot()`, `yourNextPick()`,
  `renderAll()` (auto re-simulation), `BADLY_NEEDED_BY_ROUND`
- `webapp/app.js` — `nextPickProblem()`, `roundsProblem()`
- `webapp/index.html` — `#board-view`
