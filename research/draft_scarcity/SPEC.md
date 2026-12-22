# Spec: the "what's left" strip on the draft card

For the builder of `webapp/app.js`. `reference.cjs` holds the functions,
ready to port; `test_vectors.json` and `test_reference.cjs` pin them (1e-6) and
replay the 16 turns of 2026 through the app's own name matching.
Evidence and limits: `README.md`.

## 1. What to build

Four lines at the top of the decision card, one per position, always all four,
in fixed order RB, WR, QB, TE. On the clock at pick 59 of the 2026 draft:

> **You pick at #59 and #62, then not until #83.**
> **RB** top-30 backs left: **4, about 1 by #83** · lead backs 7, about 4 · next up Josh Jacobs (ADP 54), about 80% gone by #83 · then likely Tony Pollard (68) · you have 3
> **WR** top-30 receivers left: **6, about 1 by #83** · next up Jameson Williams (ADP 32), about 95% gone or more · then likely Alec Pierce (57) · you have 1
> **QB** top-12 left: **7, about 4 by #83** · next up Joe Burrow (ADP 54), about 85% gone · then likely Matthew Stafford (74) · you have 0
> **TE** top-12 left: **9, about 7 by #83** · next up Tyler Warren (ADP 80), about 65% gone · then likely Tucker Kraft (89) · you have 0

It never reorders, hides, greys or marks a player, and names no position as the
one to take. The count comes first because it is what the 2026 page failed to
say. "You have 3" is context in the same grey as the rest.

It replaces two things now on the card: the **Wait** points column, and the
two-way "gone by / lasts to" text on each row (section 5).

## 2. Inputs

| input | from |
|---|---|
| `players` | board players with an ADP from the board source of the loaded format (`priceSourceOf(p) === 'board'`), QB/RB/WR/TE: `name, pos, team, board, room` |
| `board` | `p.price` (the FFC ADP) |
| `room` | `botRankFn('blend')`: mean of FFC ADP and ESPN rank, FFC alone if ESPN has none |
| `taken` | names in the pick log and on my roster |
| `N`, `slot`, `T`, `rounds` | as in `cardEngine()`; off the clock N is my next pick |
| `owner(n)` | `teamForPick(n, teams, owners)`, so traded picks count |
| `starters`, `flexSlots` | the league lineup; a flex is a list of positions, `[['RB','WR']]` here |

A player with no ADP (Conner, Gadsden in 2026) is left out of every count and is
never "next up" or "then likely". Anchoring on such a player is what makes the
present Wait column read 0 at RB from pick 107.

## 3. Functions and constants

**Horizons** `horizons(N, slot, T, rounds, owner)`. `F` = my next pick. `H` = my
first later pick with at least T/2 opponent picks before it; if there is none,
`H = F`. At slot 11 of 12: from #11 or #14, H is #35. At slot 6, H = F. When
F ≠ H the headline names both picks, and every number on the strip is for H.

**Chance he is gone** `pGone(pos, room, N, end)`, 0 if `end ≤ N + 1`:

    sd  = max(0.5, 2 + 0.25 × min(room, 250))
    S(n) = upper normal tail of (n − 0.5 − room) / sd
    raw = 1 − S(end) / S(N)                       (1 if S(N) < 1e-300)
    p   = clamp(raw, 0.005, 0.995)
    shown = logistic(−0.561 + 0.922 × ln(p / (1 − p)) + 0.941 if RB or WR)

**Then likely** `likelyLeft(rows, N, H, pos)`: the first player in board order
with at least an even chance that he, or someone ahead of him, is still there.
None → "probably no one with an ADP".

**Starter-grade** `starterGrade(T, starters, flexSlots)`: the first
T × starters at the position by board ADP, plus each flex slot's T players
split evenly between its RB and WR; a flex a QB may fill counts for QB.
Owner's league: QB 12, RB 30, WR 30, TE 12. Fixed at the start of the draft.

**Lead backs**: RBs first on their NFL team by board ADP. Once taken, the next
back on that team does not become one. Use ADP order, not `room.rank`, which
follows the depth chart: that version gave 2 rather than 1 at pick 86 and has
no history to test against.

**Expected left**: Σ (1 − shown) over those still available, at H.

| constant | value | from |
|---|---|---|
| spread | 2 + 0.25 × ADP | grid fit, league drafts 2020, 2022-25 (`calibrate.py`) |
| recalibration | −0.561, 0.922, +0.941 | logistic fit, same drafts (`recal.py`, change 4, exploratory) |
| T/2 for H | - | design choice, not fitted |
| grade sizes | T × slots | convention, not fitted |

## 4. Rounding and wording

- Percentages to the nearest 5, always with "about"; "95% or more", "5% or less"
  at the ends. Never a decimal. Counts later: nearest whole number, "about".
- Now count 0: count the next tier instead, ranks grade + 1 to grade + T × starters
  (RB and WR 31-54, QB and TE 13-24): "top-30 backs: **none left**; backs 31-54:
  **20, about 15 by #107**" (pick 86). Both empty: "none left". In 2026 the top-30 backs and
  receivers were gone by #83, so rounds 7-14 depend on this line.
- Say "top-30 backs by ADP" in the tooltip, never "startable" or "good".
- Tooltip: "Chance from where he goes on average (FFC and ESPN) and how far this
  league's drafts of 2020 and 2022-25 strayed from it. Of players it called
  about 35% to go, 33% went in those drafts and 49% in 2026."
- Never red or green. Never: must, need, scarce, urgent, run on, value, buy,
  fade, last chance, wait, safe to wait.

## 5. Changes to what is there

- **Row text** `gone by #N` / `lasts to #N` → `about 65% gone by #107` (F ≠ H:
  `15% by #86, 65% by #107`). Same function; the simulation is no longer read
  for it. Keep `predictDraft()` for the preview before my pick.
- **Wait column**: remove, with `waits`, `waitPts`, the reason text "waiting
  costs N pts", "nothing lost waiting", the footer line and the same words in
  `cardPromptRows()`. Its slope test failed (README) and it reads about 0 on
  the first of every pair.
- **Ask AI**: pass the strip as facts, with "these counts are context; keep the
  slate spread across positions". Do not ask it to pick the scarcest one.

## 6. Edge cases

| case | behaviour |
|---|---|
| last pick (F null) | counts now only; no percentages, no "then likely" |
| last pair (H = F) | headline "You pick at #179 and #182."; numbers for F |
| back to back (F = N + 1) | F chance 0, do not print it; numbers for H |
| position empty of ADP players | "no one with an ADP left"; keep the line |
| unknown position in the log | removed from the pool by name; counts for no position |
| picks the feed never named | show "up to N more may be gone" once, in the headline |
| slot unknown | no strip, as with the card |
| imported ranks | "next up" follows the owner's order; grade, lead and chances stay on ADP |
| superflex, 2 TE, TE flex | through `starters` / `flexSlots`; vectors cover them |
| half or full PPR, other leagues | same functions on that format's ADP; add "chances fitted on one 12-team standard league" to the tooltip |
| K, D/ST | not on the strip |

Pure and deterministic: include the strip object in the card so `cardHash`
covers it. Tests to add: the vectors; the 16 turns of 2026 against
`out/replay_2026.json` (`grade`, `lead`); strip text free of the banned words;
card order identical with and without the strip.

## 7. What ships, what does not

| part | status |
|---|---|
| counts left, next tier, lead backs, chance gone, "then likely", "you have N" | displayed fact, always on |
| orders (c), (c2), (d) | allowed off by default by the preregistered rule; not recommended, so not specified here. If built, say "cannot be told from board order" |
| order (a) | do not build: worse in the league room |
| any drop-off or wait cost in points | do not show |

**Never claim** that the strip improves results, that a low count means take that
position now, that a player will or will not last, or that the counts measure
player quality. It has been tested as information only.
