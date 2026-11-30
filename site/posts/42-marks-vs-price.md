# 42 — Our buy and fade marks were never shown to beat the draft price

**Confidence: Medium** (eight drafts, four definitions of "same price", last season held out; the evidence differs mark by mark, and the sample could only have seen large effects)

> **Revised 30 November 2026,** the same day it was first written,
> after an independent rerun. The first version called the marks a
> proven null. That was too strong: for most marks this sample could
> not have detected an effect smaller than about 17 to 26 points a
> season. What the test shows is that none of the marks has been
> demonstrated to beat the draft price. The owner removed them from the
> draft tool on 30 November 2026; that was a decision, not a result of
> proof that they are worthless.

## TL;DR

On draft day 2026 our draft tool showed 180 buy and fade marks on 132 players, most of them from four findings: touchdown luck, receiver targets, the injury-prone label and receiver age. Each finding was right about what it measured, but none had been tested against the question that matters on draft night: does the mark tell you anything the price hasn't? Now it has. Touchdown luck looks priced in; targets are an unproven near-miss; the injury label tells us nothing either way; receiver age shows an effect on a cutoff we chose on the same data. None is proven against price, and the draft tool no longer shows marks.

## The test we should have run first

[Touchdown luck](#/blog/16-td-luck-regresses) and [targets](#/blog/17-buy-targets-not-efficiency) were measured on players who scored the same points per game. A draft compares players who cost the same pick, and the price has partly moved already: the touchdown-lucky back costs more partly *because* of the touchdowns, and everyone counts targets.

## How we tested it

Every quarterback, running back, receiver and tight end with a draft price from 2018 to 2025: 1,489 player-seasons. We ran the exact rules that shipped, unchanged, on what was known before each draft.

For each marked player we found the unmarked players at the same position drafted within 12 picks of him that year. A buy "went the marked way" if he outscored them; a fade if he fell short. Unmarked players beat their own neighbours about half the time, so about 50% is the bar. We repeated it with windows of 6 and 24 picks and with a price curve fit on the other seasons, and finally graded 2026 — which none of this had seen — on the marks the draft tool actually showed, through week 11.

One more number matters before the results: how big an effect this sample could have seen. For a single mark direction, about 17 to 26 points a season. Smaller effects could be real and still look like nothing here.

## What each mark showed

| Mark | What we found | Verdict |
|---|---|---|
| Touchdown luck (finding 16) | Buys and fades together came out within a few points of same-price players under every definition of price, and the fade side ran the wrong way. A real effect much above 8 points a season is unlikely. | **Priced in** (a fairly tight null) |
| Targets (finding 17) | About +6 points a season the marked way (somewhere between −1 and +14), and the marked way in 7 of 8 seasons for both buys and fades. But 2026's fades went the marked way only 3 times in 11. | **Near-miss, unproven** |
| Injury label, QB/WR buy (finding 18) | Anywhere from a sizeable loss to a sizeable gain. | **Uninformative** |
| Receiver 29 or older, fade (finding 10) | About 15 points a season below same-price receivers, in 7 of 8 seasons and under every definition of price; 7 of 11 fell short in 2026. | **An effect, on a cutoff chosen in-sample** |

Adding any mark to the price did not improve bust prediction — but that test also misses the receiver-age effect, which is the clearest one, so it is too blunt to call anything a null.

## Last season, held out

On the marks shown on draft day 2026, through week 11, buys went the marked way 27 times out of 48 and fades 20 times out of 44. Rows of 9 to 22 players decide nothing on their own. Two stood out, in opposite directions: target fades went 3 of 11, against their history, and touchdown-luck buys at running back and quarterback went 8 of 9, even though our own re-check says that is the part of touchdown luck that does *not* regress.

## Receiver age, honestly

It is the clearest result, and still not a mark. The age-29 cut was chosen on the same seasons it is graded on, so only 2026 (11 players) is truly new. With twelve groups tested, its strength drops to borderline after correcting for that. And on the clock it would shade a pick, not flip one. It and the targets mark are the two we will re-test with their rules frozen: the 2026 full season, then 2027.

## What changed

- The draft tool shows no buy or fade marks; that was the owner's decision.
- Findings 16 and 17 are still true as written at equal points per game. For drafting, touchdown luck reads as "the price already knows"; targets read as "not proven either way".
- Any future mark has to beat same-price players, on seasons it wasn't built on, with a sample big enough to see the effect it claims, before it goes on a board.

## Honest limits

The sample is small for this question, so most "no" answers here mean "not shown", not "proven zero". The rules' thresholds were picked on these same seasons, which biases the test toward finding an edge. The prices are national mock-draft prices, not our league's own. And 2026 is graded through week 11; the full-season regrade runs after week 17.
