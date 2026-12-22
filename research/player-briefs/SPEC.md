# Integration spec: player briefs in the draft tool

Data, step 1 and step 4 are built (`engine/player_briefs.py`,
`webapp/build_data.py`, `engine/draft_preflight.py`). Line numbers are of
2026-12-21 (`f1d2bbe`).

## Data

`briefs_<season>.json`, schema `player-briefs/1` in `data/briefs/`:

```
{schema, season, asof, sources, byName: {"<board name>": {
  line,                 at most 40 words; status, last year, what changed, room, question
  why,                  at most 75 words: the job, who left it, where he came from, last season's finish,
                        who calls the plays, the quarterback; the facts in sentences, nothing new
  out: true,            only when a dated source has him on IR, PUP, NFI, exempt, suspended, waived injured or released
  question,             the one open question; absent when the facts raise none
  facts: [{k, t, src, date, url?}],   k = status | role | finish | changed | room | hurt | job | report | gem
  cmp: {car, tgt, gl, snap, games, slot},   numbers for the comparison at the pick
  missing: [k]}}}       fields with no source, so an empty field is visible;
                        "status" there: his club's page could not be read
```

Names are the board's own `name`, so no matching happens in the browser.

## Step 1: the status alone (smallest useful change)

`webapp/app.js` prints `p.injury` as a card warning; until 2026-12-21 nothing
in the repo set that field, so the warning had never fired.

`load_briefs()` returns this season's file, None with a WARNING when there is
none, and stops the build on another season or schema. `extra()` sets
`p.injury = {status, src, asof}` from the `status` fact of a player with `out`.

Checked on the 2026 fixtures: at pick 62 the row for Josh Jacobs (third on
the card, no warning today) reads "injury designation: on the commissioner's
exempt list (NFL.com, 2026-08-30)"; at pick 107 James Conner and Trey
Benson get theirs. The card's order does not change.

## Step 2: the line on the card and in the player pane

- `build_data.py` (done): `FF_DATA.briefs`, and the file in the manifest.
- `app.js:2808`, beside `gemsFor`: `const briefFor = p => (DATA.briefs && DATA.briefs.byName[p.name]) || null;`
- Card row (`renderCardHtml`, the `dc-why` line, `app.js` about 1600): show `brief.line`, then the
  `briefContext(...)` facts in a separate muted line. Pass both in through `data` so the renderer stays pure.
- Player pane (`renderNotePane`, 4252): the line, then one row per fact as `date · text · source ↗`. Replace
  "No note for this player yet" with the brief. The user's own note stays editable below it.
- The context goes in the card's *render*, not in `card` itself: `cardHash` must not change with wording.

`brief_context.cjs` is a pure function with no dependencies: paste it into `app.js` next to `decisionCard`.

## Step 3: Ask AI

In `buildCardPrompt` (1667) add one block per card row: the line, the facts with dates, and the context facts.
Rule 4 of that prompt already says to use only the facts given. After the answer, run the check in
`player_briefs.prose_problems` (ported): a number or a name that is not in the facts is flagged on screen, the
way `namesOffCard` flags players.

## Step 4: preflight

B2 FAILs when the briefs are missing, another season's or more than 48 h old at
the draft. B3 WARNs for a failed club page (`sources.club.failed`) and for any of
the 150 cheapest players with no brief.

## An optional LLM sentence

Not used, and not needed: the template line is complete. If wanted, the model gets the
facts of one brief and nothing else, writes at most 40 words, and `prose_problems()` throws the answer away
if it holds a number or name the facts do not. The template line is the fallback.
