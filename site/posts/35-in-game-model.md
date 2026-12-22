# 35 — Our live win probability was too confident. Here is why, and the fix

**Confidence: High / Medium** (High on made-up matchups with realistic lineups: 1,800 of them over 30 weeks the model never saw; Medium on real leagues, where we have one league and 286 matchups)

## TL;DR

When the new number says 85 to 90%, that side has won 88% of the time in two seasons it was never fitted on. Our old number needed a 13% fudge to look honest. The new one needs none, because we found what was wrong. Before kickoff, though, no model does much better than a coin flip.

## How we tested it

We wrote the rules down first. The model learned from 2021 to 2024 and was scored once on 2025 and 2026. We rebuilt every player's score at each point of every game from play-by-play, dealt out legal lineups, and asked who would win before kickoff, at halftime of each window, after each window, and at fixed points of the clock.

| the number said | it won |
|---|---|
| 60 to 65% | 62% |
| 70 to 75% | 74% |
| 80 to 85% | 84% |
| 85 to 90% | 88% |
| 90 to 95% | 92% |

It also beats the usual shortcut, which takes each projection, multiplies by the share of the game left and draws a bell curve. The edge is small and it shows up while games are being played. Before kickoff the two are equal.

On 286 real matchups from one league, the new number was honest too: calls of 80 to 85% won 82%. That sample is too small to separate it from the shortcut, and we won't claim it does.

## What was wrong with the old one

**It believed recent averages.** A running back who has averaged five more points than another scores about three more next week, not five. For quarterbacks, receivers and tight ends it is closer to two. For kickers it is nearly nothing. Believing the whole gap made one lineup look much better than it was: before kickoff, matchups our old test called 84% were won 67% of the time.

**It expected defenses to gain points.** A defense starts with its shutout bonus and usually loses it. The old model kept adding points on top, about three and a half too many at halftime.

**It allowed too little for surprise during games.** For a starting running back at halftime it allowed 4.6 points of error. The real figure is 5.3.

## What helps, and what doesn't

The real game's score helps. A quarterback trailing by 10 at half scores about a point more the rest of the way than one in a tied game. Running backs don't change.

Links between players help a little. A quarterback rises with his own receivers, and a defense falls when the quarterback it faces does well. Two receivers on the same team are not linked in any way we can measure.

What a player has done so far today does not help. We expected it to, and it made the number slightly worse. The pregame number and the clock already say what there is to say.

## What the page shows

The page names where its expected points came from. They are never ESPN's projections. If there are none for the week, you get the score and no percentage. It never shows more than 99% while somebody still has to play.

The table above used expert rankings we are not free to publish. The page here runs on recent scoring and betting totals instead. On the same test it is nearly as good, and just as honest.
