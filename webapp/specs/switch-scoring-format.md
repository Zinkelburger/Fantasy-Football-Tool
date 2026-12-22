---
id: switch-scoring-format
title: Switch between STD / 0.5 PPR / PPR rankings
status: implemented
---

**As a user, I want to** switch the board between scoring formats because my
leagues score differently.

## Steps
1. Settings → Draft → Scoring, then Save. The Draft setup card shows the
   current one.

## Expected
- The board re-sorts to that format's rankings immediately.
- The choice persists across page reloads (localStorage).
- Picked/team/target state carries over — it is keyed by player name, not
  by format.
- If the bundle has no data for a format, that option is disabled and
  labelled "(no data)". If it was selected before, a line above the board says "PPR data is missing
  from this bundle — showing STD" — it used to fall back to STD silently
  while still saying PPR.

## Verify against
- `webapp/app.js` — `loadedFormat()`, `allPlayers()`, `saveSettings()`, stamp in `renderTable()`
