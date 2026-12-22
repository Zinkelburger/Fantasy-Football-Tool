---
id: start-new-draft
title: Start a new draft without losing the old one
status: implemented
---

**As a user, I want** a plain "New draft" control — not a Debug-mode wipe —
that clears the board for my next draft and keeps the last one somewhere.

## Steps
1. Settings → Draft → **Start a new draft…**, or **New draft** on the
   Draft Board toolbar.
2. Confirm in the prompt, or Cancel.

## Expected
- The prompt says what happens: "Start a new draft? The current one
  (<date>, <n> picks) is archived first." Cancel (or Escape) changes
  nothing.
- Confirming archives the draft under a dated key and starts clean exactly
  as in stale-draft-guard, then shows the Draft setup card.
- Ratings, edited notes, imported ranks and settings are kept.
- A Sleeper draft being followed is let go, so a reload does not bring its
  picks back.
- **Recoverable.** The archive (`ffda.archive.<timestamp>`) holds the picks,
  extension state, ticker order, Sleeper log, positions set by hand,
  divergences, the logged-pick list and the draft-log id; the log's events
  stay in IndexedDB. Settings → My data → **Archived drafts** lists every
  archive (time, picks, why) with **Restore**, which first archives the
  draft on screen, then puts the old one back with its draft log id, so its
  log exports again. The Ask AI cache of the old draft is not reused.
- The control is outside Debug mode; Settings → Debug → Reset draft state
  remains as the testing wipe (see reset-draft-state).

## Verify against
- `webapp/app.js` — `promptNewDraft()`, `startNewDraft()`, `archiveDraft()`,
  `restoreArchive()`, `renderArchives()`, `clearDraftState()`
- `tests/e2e.cjs` ("a new draft archives the old one, and Restore brings it back")
- `webapp/index.html` — `#btn-new-draft`, `#btn-new-draft-board`
