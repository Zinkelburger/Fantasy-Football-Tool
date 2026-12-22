---
id: browse-on-a-phone
title: Use the tool in a narrow window or on a phone
status: implemented
---

**As a user, I want to** read my options in half a laptop screen beside the
draft room, or on a phone, without two panels sharing the width.

## Steps
1. Open the tool in a window under 860px wide.
2. Switch between **Pick**, **Players**, **Player**, **Draft Board** and
   **Team** in the bar at the bottom.

## Expected
- One view fills the screen at a time. It opens on **Pick** (the position
  table and the list) when my draft slot is known, else on **Players**.
- Tapping a player opens **Player**. Opening a tab brings its view along.
- Alerts sit above every view, so a problem is never on a hidden one.
- Nothing scrolls the page sideways. Under 620px the list drops the rank and
  the chance at the nearer pick; the board drops Team, and in Manual mode the
  site rank; long names wrap.
- The draft board's columns stop shrinking at 64px and the grid pans sideways
  with the round numbers pinned.
- Under 620px Help and Settings open full screen.
- Widening the window goes back to two panels, and narrowing it again lands
  on a view that matches the open tab.

## Verify against
- `webapp/style.css`: `@media (max-width: 860px)`, `(max-width: 620px)`, `(hover: none)`
- `webapp/app.js`: `onePane()`, `showMobileView()`, `boardColWidth()`
- `tests/e2e.cjs` ("phone layout…", "screens…")
