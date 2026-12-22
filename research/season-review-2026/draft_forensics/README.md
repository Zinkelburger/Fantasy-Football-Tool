# Draft forensics, 2026 (weeks 1-14)

Why the owner's 2026 season went 5-9, turn by turn. One season and one draft:
this describes what happened and validates nothing. "Hindsight" marks any number
that uses results.

## Reproduce

```
R=/some/dir/outside/the/repo
P=.venv-league-sim/bin/python; D=research/season-review-2026/draft_forensics
$P $D/fetch_private.py $R          # ESPN reads only, about 20 s
$P $D/forensics.py $R              # season usage turns waits swaps builds
node $D/replay_today_card.cjs      # today's card at the same turns
mkdir $R/old && git archive 84bc6ab webapp | tar x -C $R/old
node $D/replay_draftday_tool.cjs $R/old   # the page as it was on draft day
```

The league data stays outside this public repo; the scripts refuse a path inside it.

## Results

**Season.** The team scored about the league average (1233 against 1231) and was
6.6 wins by all-play against 5 real ones. Started points against the league average:

| QB | RB1 | RB2 | WR1 | WR2 | flex | TE | D/ST | K |
|---|---|---|---|---|---|---|---|---|
| +35 | +31 | +8 | +15 | 0 | −11 | −41 | +4 | −40 |

- The draftees' hindsight-best lineup ranked 7th of 12; roster moves ranked 3rd.
- Points left on the bench look bad in hindsight (11th), but against a rule with
  no hindsight (start the best season-to-date average) the lineup calls were
  about average: +79 against +69.

**Roster shape.** Four RBs and eight WRs were drafted (league median six and six).
The room took 33 RBs between the owner's third and fourth. WR4 to WR8 scored 305
points and gave the lineup 9. Added RBs started for 150 points, against a league
average of 36: the waiver wire supplied the RB depth the draft did not.

**The scarcity number existed and did not reach the clock.** Commit 84bc6ab
computed a "cost of waiting" per position. It was on the second tab, behind a
button that was off by default. The default view showed board order, a round
guide and a "still need" line with no positional cost.

**It was also wrong for this draft slot.** Slot 11 picks in pairs (35/38, 59/62,
83/86...). The number compares this pick with the owner's *next* pick, so on the
first of a pair it covers two opposing picks and reads about zero. It said "no
position is scarce" at 35, 83, 107, 131 and 179. Measured to the pick after the
pair, with the room's real picks and the tool's own historical curve, pick 83 was
RB 13, QB 8, TE 7, WR 4. Its named survivor was exactly right 9 times in 28.

**The card before the 2026-12-21 rebuild still had the two-pick horizon**, in a
visible column, and two more problems (all three are fixed by the rebuild):

- It names a second QB first at 86, 107, 110, 131, 134 and 155. The order is
  plain ADP, `no_backup_qb_first` is off, and the QB cap is 2. Switching that gate
  on gives a WR at five of the six turns and a TE at the sixth, never an RB.
- Players with no FFC ADP anchor the wait cost. From pick 107 RB reads 0
  because James Conner, whom nobody drafted, counts as the best RB left. Oronde
  Gadsden does the same at TE from pick 86 (0.3; the draft-day tool said 7).

**Turns.** On draft-day information 11, 14, 35, 38, 59 and 83 were fine, and 14
(Achane, 15 points) was bad luck. 62 was defensible. The clear misses were:

- **86, Godwin:** a fourth WR with three RBs rostered. Two priced lead backs were
  left, one by 107, and seven RBs went in between. The board had Chuba Hubbard one
  place above Godwin, and the tool's own note said to take him in round 8 or 9 as
  an RB3. That Hubbard then scored 253 is hindsight; the depth problem was not.
- **131, Najee Harris:** no FFC ADP and 59 picks ahead of his Sleeper price.

**Builds.** No shape separated the teams. RBs drafted against points for:
Spearman −0.01. The top-scoring team drafted two RBs and seven WRs.

## Limits

- Nobody recorded which tab was open, whether the button was pressed, or what Ask
  AI answered, so the replay shows what the page offered, not what was read.
- "Swaps" keep every later pick and move unchanged, add a hindsight-best gain to
  real scores, and count only losses overturned. Read them as upper bounds.
- The wait-cost curve is a 2020-25 average of points by draft slot. It is not a
  projection for any player.
- Priced lead backs are RBs first on their team's depth chart by price, ADP under 170.
