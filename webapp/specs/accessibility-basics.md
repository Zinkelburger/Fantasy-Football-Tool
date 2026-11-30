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
  pick changes. A separate polite region announces the suggested pick when
  it changes ("You are on the clock at pick 35. The card's top recommendation:
  X. Facts on him: bye week 8, same as your starter Y"). No marks.
- `#ai-output` is `aria-busy` while an answer streams.
- Panel tabs are `role=tab` with `aria-selected` inside a `tablist`; the
  panels are `tabpanel`s labelled by their tab; ←/→ move between tabs;
  a note tab's close control is a focusable button with a name.
- Icon buttons have names (Help, Settings, Close …, End tour, Collapse
  Your Team, the home link); every dialog is labelled by its heading.
- Sort headers are focusable and expose `aria-sort`.
- Focus is visible (accent outline) on buttons, inputs, links and headers.
- Text contrast is at least 4.5:1, including empty grid labels, pick labels
  on position fills, the unrated ring, the active filter chip, the bots'
  rank numbers in the outlook, danger buttons and placeholders.

## Verify against
- `webapp/app.js` — `renderTabs()`, `announce()`, counter in `renderTable()`,
  `askLLM()` (`aria-busy`), sort header wiring
- `webapp/index.html` — `aria-*` attributes, `#sr-live`
- `webapp/style.css` — `:focus-visible`, contrast notes inline
