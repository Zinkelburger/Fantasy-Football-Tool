---
id: pre-pick-check
title: Check a player before I take him
status: implemented
---

**As a user, I want** to check any player while I'm on the clock — with one
keystroke, not a hunt for his row — and see the plain facts against him
(price and its source, reach, team change, bye clash, injury, roster slots,
depth chart, this season's Reddit gems, where he sits on the card) before I
click in the draft room.

In 2026 Najee Harris at 131 was a 59-pick reach with no board ADP and a
stale team, and nothing on screen said so before the pick.

## What it cannot do
The extension cannot see which player the owner has open or queued in
ESPN's draft room: no saved room markup shows where ESPN keeps it, and the
scraper reads only the pick ticker and the roster cells. So the tool
**cannot warn before a pick that was never checked here.** The check is
made as fast as possible instead.

## Steps
1. On the clock, press **/** and type a few letters of a name: the first
   available match is checked at once, no click.
2. Or move with **↑/↓** on the board, click a player, or focus the card
   with **C** and press **1**–**9**.
3. Read the strip at the bottom of the card; × closes it.

## Expected
- "Check: Najee Harris (RB NYG) at pick 131" with one line per fact,
  facts to weigh in amber, good news in green, context neutral:
  - every fact the card prints on his row (see decision-card): "no FFC ADP ·
    priced Sleeper 190 (round 16)"; "reach of 59 picks (4.9 rounds) against
    his Sleeper price 190"; "team changed: the FFC board says LAC; ffc_ppr
    2026-09-06 says NYG"; "bye week 8, same as your starters …"; an injury
    designation when the bundle has one;
  - "value 7 picks vs this pick (FFC ADP 79.8)" when it is not a reach;
  - "Likely lasts to your next pick (#134) in the opponent simulation" or
    "Likely gone by your next pick (#107; the opponent simulation takes him
    at #106)";
  - "4 RBs on your roster after this pick; your lineup starts 2 RB plus 1
    RB/WR flex (usual cap 6)", and a bye shared with a bench player;
  - "He backs up your X (depth chart by price on the board)" / "His backup
    on the board: Y (available)";
  - "Fills an open starting slot (TE)" and the open-slots count;
  - "The card's top recommendation", "Card #4 of 13; 3 available players
    are ahead of him on your board", or "Not on the card — 23 available
    players are ahead of him on your board", plus any gate that holds him
    back ("Card rule: …");
  - each of this season's Reddit gems for him: "Reddit gem, 2027-08-31
    (team subreddit): claim [status]" with a "source ↗" link (new tab).
- It is the card's own engine (`prePickCheck()` shares `cardEngine()`), so
  check and card cannot disagree. A name not on the board (K, D/ST) says so.
- No Buy/Fade marks and no round-guide verdicts.
- Advice only — the strip says "make the pick in your draft room". It shows
  only on the clock and clears when the pick count moves.
- Each check shown is written to the draft log.

- The strip belongs to one turn: it clears off the clock and when the next
  turn starts, even two turns in a row.

## Verify against
- `webapp/app.js` — `cardEngine().check`, `prePickCheck()`, `renderCheckHtml()`,
  `selectForCheck()`, `renderCheck()`, `autoCheckFromSearch()`, `moveSelection()`
- `webapp/test_decision_card.cjs`, `webapp/test_replay_2026.cjs` (pick 131),
  `tests/e2e.cjs` ("on the clock, / and a few letters…")
