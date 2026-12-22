---
id: decision-card
title: See my options, and what will be left later, at every pick
status: implemented
---

**As a user, I want** one screen that shows a few players at every position
and how much of each position will be left at my next picks, so I can choose
without hunting through tabs. The tool does not choose for me.

## Steps
1. Look at the right panel. It is the same on the clock and between turns.
2. Click a player, or press **C** and use the arrows, to open his tab.
3. **Hide** folds the lists for this pick; they open again at the next one.

## Expected
- **Headline**: "You pick at #59 and #62, then not until #83." Between turns:
  "You pick in 6 picks, at #59 and #62, then not until #83." Two picks count
  as a pair when fewer than half a round of opponents pick between them
  (`pickGroup()`). The tooltip says where the pick number came from ("from
  the draft room" / "counted from the feed (not confirmed by the room)") and
  how it knows whose pick it is.
- **Open spots**: "Open starting spots: QB, TE, D/ST, K · 9 picks left". A
  player of unknown position fills nothing and is named. Once picks left
  equal open spots it adds "Every pick left has to fill one of these." and
  what to do about D/ST (the lowest week 1 opponent implied total, finding
  27) and K (any). K and D/ST are not on this board and appear nowhere else.
- **Position table**: four rows, always RB, WR, QB, TE.
  - *Have*: players on my roster at the position.
  - *Next up*: the first one left on my board who can play, his ADP, and the chance he is
    gone by my next picks.
  - *Likely still there at #83*: the first player on my board whose own chance
    of still being there is at least even, or "no one likely". This differs
    from `likely_left` in `research/draft_scarcity`, which names the first
    player for whom "he, or someone ahead of him, is there" is an even bet: in
    25 of 60 cells of the 2026 draft that player was himself more likely gone
    than not. `left_vectors.json` holds both.
  - *Left now → by #83*: how many of the top group are left now and about how
    many then. The top group is as many as the league can start at the
    position (12 teams: 12 QB, 30 RB, 30 WR, 12 TE by ADP). When it is empty
    the next group is counted. RB also counts lead backs, the first back by
    ADP on each NFL team.
  - Each line of that cell is shaded by itself: one colour, darker for a
    larger share of that line's own group expected to go. The numbers and the
    line's tooltip say the same. A group with "none left" is all gone and
    gets the darkest shade.
  - A player who is out is not counted here, like one with no ADP: he is never
    next up or likely there, and the next man moves up a group. The tooltip
    names him: "Not counted: Josh Jacobs, out."
- **The later pick** is my first pick with at least half a round of opponents
  before it. For a pair at 59 and 62 that is 83, not 62. When the two
  differ, both chances are shown ("15% by #62, 80% by #83").
- **Chances** come from the average of FFC and ESPN ADP and how far this
  league's past drafts strayed from it (`pGone()`; evidence, wording and
  limits in `research/draft_scarcity/SPEC.md`). Rounded to 5. The tooltip
  gives the error on past drafts, and in any league but a 12-team standard
  one says the chances were not fitted on it. Players without an FFC ADP
  show "—" and are left out of the counts.
- **The list**: 3 RB, 3 WR, 2 QB and 2 TE (`card.slate` in the rules file) in
  board order. No row is marked first, my roster never removes a position,
  and nothing in the position table changes the order.
  - Each row: position, player, team, board rank, stable or upside (blank
    when neither), what he would be for me (starts, flex, depth, backup, or
    "backs up Skattebo"), the chance he is gone, and one line from his brief:
    his availability first, then the newest dated report, then last season's
    role. Reddit gems are only in his tab.
  - Shown without a click when true: "no FFC ADP · priced Sleeper 190 (round
    16)", "reach of 59 picks (4.9 rounds) against his Sleeper price 190",
    a team change, and a bye shared with one of my starters.
  - **It holds still through a pair.** Players taken since the first of the
    two picks stay in place, crossed out, with the pick; the next man on the
    board is added below them.
  - **Between turns** it lists the first players with at least an even chance
    of reaching me.
- **Players who are out** (`p.injury`) keep their place on the board and share
  one line at the end of their position: "Out: Jacobs, on the commissioner's
  exempt list, Aug 30", or just the names when there are several ("Out:
  Conner, Benson"). Each name opens his tab, and its tooltip has his status,
  source and date. They do not use up a place in the list. The board, my
  lineup and his tab flag him too.
- **"status not checked"** follows the name of a player whose injury status
  had no source that could be read, or who has no brief. When the copy has no
  briefs at all, one line under the list says so instead. No mark does not
  mean healthy: practice reports and questionable tags are not covered.
- **Width**: at 1280 px and up the list has the panel's full width until a tab
  has something in it; then the tabs sit beside it.
- **Below 860 px** the lists are always open: there is no Hide button there.
- **Missing picks**: "Up to 2 more may be gone: 2 picks the feed did not show."
- **Lineups**: 8 to 16 teams, PPR and two-TE lineups go through the same
  counts. Superflex, a flex that takes a TE, two flexes and IDP are not
  supported: the setup screen blocks them, and if I go on anyway the headline
  says which spots the counts leave out.
- **Pure and deterministic.** `cardEngine()` takes the pick log, my roster,
  the league shape and the rules and returns a plain object; no clock, no
  randomness. Brief wording is not part of it, so an edited brief does not
  change the card's hash. Without briefs (`FF_DATA.briefs` null) the line is
  simply absent.
- **Keepers** on later picks count under Have and fill the lineup. Their picks
  are not my turns, and nobody else picks there.

## What the rules still do
The card object also carries an order the screen does not show: board order
plus the gates in `data/draft_rules.json`, with the player it would put first
(`card.top`). It is written to the draft log and compared with my pick (see
divergence-banner), and it decides when K and D/ST are forced. The gates,
switches and evidence are in Settings → Draft (see draft-setup).
`webapp/test_card_gates.cjs` checks all 128 combinations of the seven lineup
switches against an independent reference; `test_card_fill.cjs` checks that
following it always fills the lineup.

## Verify against
- `webapp/app.js`: `horizons()`, `pGone()`, `scarcityFacts()`, `tierLeft()`,
  `pickGroup()`, `menuPlayers()`, `cardEngine()`, `renderCardHtml()`,
  `renderLeftHtml()`, `renderMenuHtml()`, `renderCard()`
- `webapp/test_whats_left.cjs` (the research vectors, the 16 turns of the 2026
  draft, pairs, wording), `test_decision_card.cjs`, `test_replay_2026.cjs`,
  `tests/e2e.cjs`
