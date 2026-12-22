---
id: accessibility-basics
title: Use the draft tool with a screen reader or keyboard
status: implemented
---

**As a user** who relies on a keyboard or screen reader, **I want** the
draft's key moments announced and every control reachable and named.

## Steps
1. Navigate with Tab / arrows; listen with a screen reader during a draft.

## Expected
- The header pick counter is a polite live region, rewritten only when the
  pick changes. A separate polite region announces my turn ("You are on the
  clock. You pick at #59 and #62, then not until #83.").
- Player rows take focus: Tab stops once in the board and once in the list,
  and the arrows move from there. Row buttons are reached by their keys
  (1-5, P, T), so Tab does not walk through one button per player.
- No fact is carried by colour alone: the shaded cell has its numbers, and
  "out" is a word.
- `#ai-output` is `aria-busy` while an answer streams.
- Panel tabs are `role=tab` with `aria-selected` inside a `tablist`; the
  panels are `tabpanel`s labelled by their tab; ←/→ move between tabs;
  a note tab's close control is a focusable button with a name.
- Icon buttons have names (Help, Settings, Close …, End tour, the home link); every dialog is labelled by its heading.
- Sort headers are focusable and expose `aria-sort`.
- Focus is visible (accent outline) on buttons, inputs, links and headers.
- Text contrast is at least 4.5:1, including empty grid labels, pick labels
  on position fills, the darkest shaded cell, the unrated ring, the active
  filter chip, danger buttons and placeholders.

## Verify against
- `webapp/app.js` — `renderTabs()`, `announce()`, counter in `renderTable()`,
  `askLLM()` (`aria-busy`), sort header wiring
- `webapp/index.html` — `aria-*` attributes, `#sr-live`
- `webapp/style.css` — `:focus-visible`, contrast notes inline
