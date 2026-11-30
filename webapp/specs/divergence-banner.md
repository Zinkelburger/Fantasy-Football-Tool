---
id: divergence-banner
title: Be told, without a lecture, when my pick differed from the card
status: implemented
---

**As a user, I want** a plain note when the pick the feed puts on my roster
is not the card's top recommendation, with the facts that were on him, so a
deviation is a decision I made knowingly and is on record.

## Steps
1. Make a pick in the draft room that differs from the card's #1.
2. Read the note above the board; **Dismiss** removes it.

## Expected
- "Pick 131: You took Najee Harris; the card had Josh Downs first (Najee
  Harris was not on the card) — no FFC ADP · priced Sleeper 190 (round 16) ·
  reach of 59 picks (4.9 rounds) against his Sleeper price 190 · …".
  Neutral styling, no scolding, no verdict words.
- **Which pick was mine comes from the roster the feed attributes to me**
  (ESPN's draft-board cells marked myTeam, Sleeper's roster panel, or my
  manual +Team), never from snake arithmetic on the order picks arrived in:
  my k-th roster player in draft order is my k-th turn (`attributeMine()`).
- **Every one of my picks is judged once**, whatever the batch size: a tab
  that slept through 30 picks still gets a verdict for each of my turns in
  them (`feedSync()`; review 2026-11-29 §2: the old check looked at the
  last 12 picks only).
- A turn is judged only once the pick feed shows the log complete up to my
  pick (my pick seen by the feed exactly at my turn). Otherwise a "Pick
  feed" note says which pick is missing or misplaced, and that turn waits —
  it is never judged on a wrong card.
- Compared against the card shown when that pick was on the clock if its
  picks-before match the final log, otherwise the same card rebuilt from
  the picks before it. Taking a forced K or D/ST is never a divergence; nor
  is an off-board name of unknown position on a forced K/D-ST turn.
- One note per differing turn, dismissible, kept across reloads; an undo of
  that pick (my roster shrinks) removes it. Each judged turn is written to
  the draft log as a `turn` event, and each divergence as `divergence`.

## Verify against
- `webapp/app.js` — `divergenceFor()`, `attributeMine()`, `turnState()`,
  `feedSync()`, `feedGaps()`, `renderAlerts()`
- `webapp/test_feed_replay.cjs`, `webapp/test_decision_card.cjs`, `tests/e2e.cjs`
