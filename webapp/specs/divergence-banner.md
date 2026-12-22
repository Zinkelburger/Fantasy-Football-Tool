---
id: divergence-banner
title: Keep a record of where my picks differed from the rules
status: implemented
---

**As a user, I want** the draft log to record each pick that was not the one
the rules would have put first, so I can review the draft afterwards. Nothing
about it shows during the draft.

## Steps
1. Draft. 2. Export the draft log afterwards and read it (see draft-log).

## Expected
- No note on screen (the "You took X; the card had Y first" notes piled up
  over the board; removed 2026-12-21).
- The record keeps who I took, who the rules had first, where he was in that
  order and the facts that were on him.
- **Which pick was mine comes from the roster the feed attributes to me**,
  never from snake arithmetic on arrival order: my k-th roster player in
  draft order is my k-th turn (`attributeMine()`).
- **Every one of my picks is judged once**, whatever the batch size
  (`feedSync()`), and only when the pick feed is complete up to it. Until
  then a "Pick feed" alert says which pick is missing.
- Compared with the card shown at that pick if its picks-before match the
  final log, else the same card rebuilt. A forced K or D/ST is never a
  difference. An undo of the pick removes the record.
- Each judged turn is a `turn` event in the log, each difference a
  `divergence` event.

## Verify against
- `webapp/app.js`: `divergenceFor()`, `attributeMine()`, `turnState()`,
  `feedSync()`, `feedGaps()`
- `webapp/test_feed_replay.cjs`, `webapp/test_decision_card.cjs`, `tests/e2e.cjs`
