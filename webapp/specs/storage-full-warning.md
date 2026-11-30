---
id: storage-full-warning
title: Be told when the browser refuses to save
status: implemented
---

**As a user, I want** to know when a pick or setting could not be saved,
instead of losing it silently on the next reload.

## Steps
1. Use the tool while the browser's storage for the site is full (or
   blocked).

## Expected
- Every write is checked. A failure puts a red banner above the board
  naming the key and the cause ("storage is full") and what to do: export
  your data (Settings → My data) and remove old archived drafts. The
  change stays on screen.
- A pick arriving from the extension during the failure is still shown;
  it used to throw out of the message handler and vanish.
- The draft goes on in memory to the end exactly as it would with
  storage: same pick log, roster, card and verdicts (`webapp/test_feed_replay.cjs`
  "storage full…", `tests/e2e.cjs` "storage full from pick 60").
- Honest limit: a **reload** while storage is full loses the picks made
  since the last good save that are older than ESPN's ticker window. Your
  roster comes back whole (the room reports it), the missing picks show as
  a "Pick feed" gap, and those turns are never judged on a wrong card.
- Starting a new draft, a reset or a restore refuses to clear the old one
  if its archive can't be written.

- Settings → My data → Archived drafts has a **Delete** button per archive
  (with a confirmation), the control the banner points to.

## Verify against
- `webapp/app.js` — `store.save()` (`storageError`), `renderAlerts()`,
  `archiveDraft()`
