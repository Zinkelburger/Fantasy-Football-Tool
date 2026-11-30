---
id: switch-scoring-format
title: Switch between STD / 0.5 PPR / PPR rankings
status: implemented
---

**As a user, I want to** switch the board between scoring formats because my
leagues score differently.

## Steps
1. Use the "Scoring" dropdown in the header, or Settings → Draft →
   Scoring (also on the Draft setup card).

## Expected
- The board re-sorts to that format's rankings immediately.
- The choice persists across page reloads (localStorage).
- Picked/team/target state carries over — it is keyed by player name, not
  by format.
- If the bundle has no data for a format, that option is disabled and
  labelled "(no data)". If it was selected before, the selector shows the
  format actually loaded and the board stamp says "PPR data is missing
  from this bundle — showing STD" — it used to fall back to STD silently
  while still saying PPR.

## Verify against
- `webapp/app.js` — `loadedFormat()`, `allPlayers()`, `scoring-format` change
  listener, stamp in `renderTable()`
