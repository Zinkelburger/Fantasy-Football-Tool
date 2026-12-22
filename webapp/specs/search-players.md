---
id: search-players
title: Search players by name or team
status: implemented
---

**As a user, I want to** type a few letters and find a player instantly,
because during a live draft I have seconds to react.

## Steps
1. Type in the search box (placeholder "/ find"), or press
   **/** anywhere to jump to it with its text selected.

## Expected
- The table narrows live on every keystroke (matches name or team,
  case-insensitive).
- Clearing the box restores the board.
- With no match the table says so: 'No player matches "xyz" in TE. Drafted
  players are hidden.'
- On the clock, the first available match opens in the player tab at once
  (see pre-pick-check).

## Verify against
- `webapp/app.js` — `search-box` input listener, `autoCheckFromSearch()`, `searchText` in `renderTable()`
