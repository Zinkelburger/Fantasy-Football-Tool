---
id: reset-draft-state
title: Reset everything between drafts
status: implemented
---

**As a user, I want to** wipe all draft state in one click so my second draft
starts clean.

## Steps
1. Settings (⚙) → Debug tab → "Reset draft state" → confirm.
2. In Manual/debug mode there's also a red **Reset draft** button right in the
   header, for quick repeated resets while testing.

## Expected
- Clears: picked players, my team, target markers, un-pick overrides, and the
  extension's stored draft data (a clear message is sent to the bridge). Stops
  following a Sleeper draft.
- Does NOT clear: API key, model, prompts, scoring format.
- Asks for confirmation before wiping, and always archives first (picks
  or not: the archive keeps your ratings, note edits, imported ranks, gate
  switches and settings) under a timestamped key that Settings → My data → Archived
  drafts can restore; the draft log stays in IndexedDB. If the archive
  cannot be written (storage full), nothing is cleared.
- Also clears the last AI ranking and predict mode, resets the draft
  metadata (so the next first pick starts a fresh draft) and shows the
  Draft setup card again.
- This is the Debug-mode wipe. The everyday way between drafts is
  **Start a new draft** (see start-new-draft), which archives instead
  of deleting and keeps ratings.

- The header button only appears when Manual mode is on.

## Verify against
- `webapp/app.js` — `resetDraftState()`, `#btn-reset-top` toggle in `renderAll()`
