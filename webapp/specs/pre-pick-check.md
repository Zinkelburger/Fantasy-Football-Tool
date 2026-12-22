---
id: pre-pick-check
title: Check a player before I take him
status: implemented
---

**As a user, I want** the facts about any player at this pick, with one
keystroke, before I click in the draft room.

## What it cannot do
The extension cannot see who I have open or queued in the draft room, so the
tool cannot warn about a player I never looked at here.

## Steps
1. On the clock press **/** and type a few letters: the first available match
   opens in the player tab, with no click, and I can keep typing.
2. Or click a player anywhere, or move with **↑/↓** on the board or the list.

## Expected
- The player tab starts with "At pick 131" and one line per fact:
  - in amber: a fallback price and its source, a reach past `reach_warn`
    picks, a team change, a bye shared with a starter, "injury designation:
    … (source, date)", "Already drafted.";
  - "Pick 59 is 10 picks after his FFC ADP 49.2.";
  - "Chance he is gone: 30% by #62, 95%+ by #83.";
  - his place on the depth chart by price, who he backs up, who backs him up;
  - my count at his position after this pick, the lineup and the usual cap;
  - whether he fills an open spot, and how many available players are ahead
    of him on my board.
- With a brief, at most two comparisons with the others on the list
  (`briefContext()`), then "What is known": each fact with its source and
  date, a link where there is one, and the open question. "Injury status not
  checked." comes first when no source for it could be read or he has no brief.
- "What is known" also shows with no draft slot set and after the last pick,
  when there is no pick to check him against.
- Then this season's Reddit gems and my note (see
  read-player-note).
- Moving with the keys or search opens tabs only on the clock, or when a
  player tab is already up. It never replaces a note I am editing.
- It comes from the same engine as the list. A name not on the board says so.
- Each player checked on the clock is written to the draft log.

## Verify against
- `webapp/app.js`: `cardEngine().check`, `renderCheckHtml()`, `renderCheck()`,
  `showSelected()`, `autoCheckFromSearch()`
- `webapp/test_decision_card.cjs`, `webapp/test_replay_2026.cjs` (pick 131),
  `tests/e2e.cjs` ("on the clock, / and a few letters…")
