---
id: build-your-team
title: See my lineup by starting slot
status: implemented
---

**As a user, I want to** see my roster as a lineup, so open spots and my
backs' backups are in view while I pick.

## Steps
1. Let the extension detect my roster, or with **Manual mode** on click
   "+Team" on a row / press **T**.
2. Click a player, or a backup, to open his tab.

## Expected
- A table above the board: Slot, Your team, Bye, Backup. One row per starting
  slot of the league's lineup, "open" in an empty one, then the bench. Slots
  are filled by price (`lineupRows()`), the same lineup the bye fact uses.
- For each of my running backs, the back next behind him on his NFL team by
  price, with his board rank while he can be had, else "gone" or "yours".
  Running backs only (see depth-handcuffs).
- A player who is out is flagged. A player of unknown position goes to the
  bench, marked "position unknown".
- Rostered players get a ★ on the board. Adding a player by hand also marks
  him picked; removing him keeps him picked (Undo puts him back).
- The × button appears only in Manual mode and only on players added by hand.

## Verify against
- `webapp/app.js`: `renderTeam()`, `lineupRows()`, `handcuffOf()`, `toggleTeam()`
- `webapp/style.css`: `.lineup`
