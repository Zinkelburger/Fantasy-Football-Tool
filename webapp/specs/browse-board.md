---
id: browse-board
title: Browse the ranked player board
status: implemented
---

**As a user, I want to** see every draftable player in one ranked table so I
always know who the best available players are — without columns I don't
need or jargon I have to guess at.

## Steps
1. Open `index.html`.
2. Hover any column header for a plain-language explanation.
3. Click the Rank / ESPN / Sleeper headers to sort by that column.

## Expected
- A table sorted by overall rank with columns: Rank, Player, Team, Pos,
  **one** site-rank column and the rating button. (Byes are in my lineup.)
- The Pos column includes NFL-team depth: **WR2** = that team's 2nd-ranked
  WR (bundled ranks, so imported ranks don't reshuffle other teams' depth).
- The site-rank column auto-matches where the draft is happening: ESPN by
  default, Sleeper once the extension reports a Sleeper draft. Settings can
  pin it to ESPN, Sleeper, or show both.
- Site ranks show the delta vs board rank, signed by how the site *feels*
  about the player: **(+n)** = the site is n spots higher on them (goes
  earlier there), **(−n)** = n spots lower (may fall to you); no delta when
  they agree. The delta is rendered quietly (dim, small) — context, not
  alarm — with the full explanation in the cell tooltip.
- Clicking a sortable header re-sorts the view (↓ marks the active sort);
  sorting never changes the real board order used by the AI prompt,
  predictions, or the pick marker (the marker only shows in rank order).
- Every column header has a tooltip explaining what it means (what "Pos"
  depth numbers mean, whose ranking "ESPN" is, etc.).
- A player with no board rank shows **"no ADP"** in the Rank column
  (tooltip: "Outside the 15-round ADP sample — no mock-draft price"), never
  a bare "—"; the team panel and the suggestion say the same instead of
  "#—" (`rankLabel()`).
- Why a row is tinted is written on it: "backs up your McCaffrey" (green
  handcuff row) and "predicted gone ~#78" (orange row) as small text tags
  under the name. Both tints stay visible when the row is selected;
  selection shows as accent lines above and below.
- The table fits its panel beside the list at half a laptop screen (about
  380px): names wrap and the site-rank delta goes, so Rating stays on screen.
- Sort headers are focusable; Enter or Space sorts, and `aria-sort` marks
  the active one.
- "Show drafted (58)" counts the drafted board players.
- Picked players are struck through and dimmed (hidden by default).
- Players on my team are marked with a ★.
- A pink "Your pick 59, 14 away" line shows where my pick lands (not on the
  clock; see draft-board);
  orange rows are players predicted gone by then after "Simulate to my pick".
- A row with no board ADP keeps "no ADP" in the Rank column and adds a tag
  "no ADP · priced Sleeper 190 (round 16)" (the bundle's fallback price, in
  words); a player whose team changed since the board CSV gets "team
  changed: was LAC"; a player who is out gets "Out: on injured reserve, Sep 1".
  Clicking a row opens his tab with the facts at this pick (see pre-pick-check).
- The data-generated stamp lives in the ? help dialog, so I can tell if my
  rankings are stale; a line above the board appears only when the ADP sample
  is more than a week old or missing. Its source is in Settings → Draft.
- Search filters as you type, debounced 120ms so a fast typist isn't held
  up by a full board rebuild per keystroke.

## Verify against
- `webapp/app.js` — `renderTable()`, `rankLabel()`, `rowTags()`, `siteColumns()`,
  `draftSite()`
- `webapp/style.css` — `@container (max-width: 460px)`
- `webapp/index.html` — `#player-table` header tooltips
