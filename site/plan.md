The draft plan, in three scoring formats.

HOW TO EDIT
  Run `python3 site/build_site.py` after any change here; it writes
  site/data/plan.json, which the page reads.

RULES
  `## id | Section heading` starts a round band.
  `### id | The rule, as a sentence` starts a rule. That headline is
      the rule — it is emphasised by the page, so never wrap it in
      asterisks. This is on purpose: hand-bolded lead sentences drifted
      out of sync with each other, and half of them were bolded across
      a line break, where the markdown never fired at all.
  `@all`  body shown in every format.
  `@std` / `@half` / `@ppr`  body shown only in that format, after @all.
  `@why slug, slug`  the findings behind the rule.
  A rule carrying any of @std/@half/@ppr is flagged "changes with your
  scoring" and can be filtered down to on the page.

  Formats: @std is no points for catches. @half is half a point per
  catch. @ppr is one point per catch.


  The page's own intro text is `plan.intro` in site/copy.md, with the
  rest of the site's prose.


## before | Before you pick

### ranked-list | Bring a ranked list and follow it
@all
Drafting straight off consensus rankings, with no opinions at all, beat
a simulated room of drafters like our family by about ten points of
all-play record (.598). The best strategy we
tested added only about one point more. Discipline is most of the edge,
and it costs you nothing but using the list you brought.
@why 03-discipline-is-the-edge

### strategy-small | Don't expect a clever draft strategy to win it
@all
The best and worst disciplined draft strategies we tested were about 17
points a season apart. Perfect hindsight about which players would hit
would have been worth about 685 points — but that is foresight, not a
skill anyone has. Every attempt we made to judge players better than
the draft price came up short: our projection model and our bust model
lost to or added nothing to the price, and none of our buy/fade marks
was shown to beat it. Bring a list, take the board, and keep your
expectations for "strategy" small.
@why 24-hindsight-optimal-drafts, 25-player-model, 38-bust-chance, 42-marks-vs-price

### take-the-board | Take the board in order, and don't reach
@all
"The board" means your app's average draft position list — where real
drafters are actually taking each player. Simply taking the best player
left on it, without reaching for anyone, beat every custom ranking we
built, including our own.

Reaching is the specific mistake. Every rule below that says "take a
position" means take him when he is roughly the best player left, not
five picks before that.
@why 32-draft-sim, 03-discipline-is-the-edge

### fill-slots | Make sure every starting slot gets filled
@all
Take the next player on your board, with one check: by the end of the
draft every starting slot must have someone in it. That is a necessity,
not a tested edge — a lineup needs a body in every slot. In [the
draft-card backtest](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md) the rule alone against plain board order was
−5.6, −4.7 and +7.0 all-play per thousand games (12, 12 and 6 seasons),
none distinguishable from zero.

Taking the kicker and defense with your last two picks is a convention,
not a finding: the simulated opponents always take theirs with their
last two picks, so the study can't say whether "last" helps.
@why 03-discipline-is-the-edge, 22-waiver-wire-reality

### scoring-matters | Check which scoring your league uses before you take anyone
@all
A catch is worth zero points, half a point, or a full point depending
on the league, and your app's board may not be set to yours, so check.
It moves tight ends most: an elite tight end catches about 90 balls and
the twelfth-best about 50, so the early tight end's edge over the
receivers and backs at the same pick grows from about 19 points a
season in standard to about 34 in full PPR. Who turns out good barely
changes: only 3.8% of drafted running back and receiver seasons change
whether they finished top 24 when rescored from standard to full PPR.
@why 33-te-same-pick, 29-round-profile


## rounds-1-3 | Rounds 1 to 3

### rb-early | Start with running backs: two or three in rounds 1 to 4
@all
Running backs run out first. Their value falls about 45% faster than
receiver value as you go down the list, and the waiver wire restocks
receivers better than backs — the other eleven rosters hold about 66
running back spots. The market already charges the right price for a
back; the edge is taking the faster-draining position first. The
current simulator agrees: open with two or three backs in rounds 1 to
4, and don't force a fourth. (The older "three straight backs wins 20%
of titles" figure came from a simulator version we no longer cite.)
@why 23-early-rb-vs-wr, 36-draft-order, 02-zero-rb-is-a-trap, 01-robust-rb-wins

### zero-rb | Don't let anyone talk you into Zero RB
@all
Zero RB means deliberately taking no running back in the early rounds
and patching the position later. In the current simulator, every
receiver-first plan we imported from a popular PPR study lost to an
RB-first opening in our format. Zero RB itself was last tested in an
older simulator version we no longer cite, so treat the direction as
solid and the old title numbers as retired.
@why 02-zero-rb-is-a-trap, 23-early-rb-vs-wr


## rounds-4-8 | Rounds 4 to 8

### qb-timing | No quarterback timing rule has evidence behind it: take him off your board
@all
In [the draft-card backtest](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md), no
earliest round for a quarterback, from 1 to 6, could be told apart
from any other, and a "quarterback by round 6" deadline leaned positive
in all three rooms but every interval crossed zero. So there is no "not
before round 4" and no "by round 6": take your quarterback when he is
the next player on your board. An early quarterback is fairly priced.

One caution from a different test: forcing the first quarterback later
and later cost more each round, about +10 points a season at round 4
against about −17 at round 10. Don't skip past him for long when the
board has him next.
@why 36-draft-order, 06-qb-timing

### bad-team-wr1 | The best receiver on a bad team is not the edge we thought
@all
Bad teams trail, trailing teams throw, and one receiver eats most of
it — so a losing team's number one receiver should be a bargain. In
the middle rounds he looked like one: top 24 at his position 43% of
the time against 25% for others.

Re-checking that at every price killed it. Those receivers are
expensive, and almost any expensive receiver hits; once you compare
them only against receivers who cost the same pick, the edge is
indistinguishable from zero. The draft tool doesn't mark them; since
November 2026 it shows no buy or fade marks at all.
@why 08-bad-team-wr1-edge

### no-marks | No buy or fade marks: none was shown to beat the draft price
@all
Touchdown luck, targets, the injury-prone label and receiver age are
all real facts about players at equal points per game. None of them has
been shown to beat the draft price. Compared with players who cost the
same pick, eight drafts and last season held out:

- **Touchdown luck** looks priced in: a real effect much above 8 points
  a season is unlikely.
- **Targets** came out about 6 points a season the marked way, in 7 of
  8 seasons, but not clearly above zero, and last season's target fades
  went the marked way only 3 times in 11. Unproven either way.
- **The injury-prone label** at quarterback and receiver told us
  nothing either way.
- **Receivers 29 and older** scored about 15 points a season less than
  receivers at the same price, but on an age cutoff chosen on those same
  seasons; only 11 players since are a fair test.

The sample could only have seen effects of about 17 to 26 points a
season for a single mark, so most of these are "not shown", not
"proven worthless". The owner removed the marks from the draft tool on
30 November 2026; use these facts to understand a player, not to move
him up or down your list.
@why 42-marks-vs-price, 16-td-luck-regresses, 17-buy-targets-not-efficiency, 18-injury-prone-is-mostly-myth, 10-wr-age-effects

### decline-trap | The receiver who is cheap after a bad year is priced about right
@all
The profile is specific: top 20 at his position two years ago, bad last
year, and priced like a bargain now. We used to call him a trap on the
strength of 17 players. Widened to ten drafts and 44 of them, the trap
is gone — he does about as well as his price, no better and no worse.

Neither the bounce-back story nor the trap story is worth acting on.
Buy him if the price is right for other reasons.
@why 09-decline-discount-trap

### injury-prone | Ignore the "injury-prone" label at quarterback and receiver
@all
We checked whether missing games one year predicts missing games the
next. At quarterback and receiver it does not, so the label is not a
reason to pass on a player. It isn't shown to be a bargain either. At
tight end missed time did repeat more often, on only 24 repeat cases.
@why 18-injury-prone-is-mostly-myth, 42-marks-vs-price


## rounds-9-12 | Rounds 9 to 12

### tight-end | Take a tight end when the board says he is the value; don't reach for one
@all
Both halves of this matter, and they pull in opposite directions.

The good half: early tight ends really are worth their pick. Since
2018, 26 tight ends went in the first four rounds. For each one we
looked at the receivers and backs drafted within six picks of him, and
in 18 of those 26 cases the tight end turned out to be the better pick.
They almost never collapse — 8% of them busted, against 20 to 24% for
the receivers and backs going at the same picks.

The other half: in our championship simulation, no forced tight-end
round reliably beat a drafter who just took the best player available.
Only two plans clearly lost: reaching about 8 picks above his price in
round 2 (about 3.7 points of title rate) and waiting until round 10 to
stream (about 2.2). Every other round, including 5 and 6, which came
out slightly ahead, was too close to call.

So: take a tight end when your format's board says he is the best
player left, in any round, and don't reach above his price for one.
After round 4 the odds of an elite season drop steeply, so don't expect
one from a middle-round tight end. (We used to say never shop in rounds
5 to 9. Our own numbers didn't support it, and we withdrew it in
November 2026.)

No tight-end timing rule has evidence behind it. The draft tool's
middle-round tight-end gate never changed a single pick in [the
draft-card backtest](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md), and no
forced round beat taking the board in the championship test above.
@std
Standard scoring is where an elite tight end is worth the least. Those
26 early tight ends were worth 19 points more across a season than the
receivers and backs at the same picks — real, but a luxury rather than
a priority. Let him come to you and don't feel bad if he doesn't.
@half
Worth a little more than in standard: 25 points across a season over
the receivers and backs at the same picks.
@ppr
This is where elite tight ends are worth the most, and it is not close:
34 points across a season over the receivers and backs at the same
picks, nearly double the standard-scoring figure. The reason is catch
volume — an elite tight end catches around 90 balls while the twelfth-
best catches about 50, and in full PPR that gap is 40 extra points by
itself.

That is why a full-PPR board already lists the elite tight ends earlier
than a standard one, about half a round to a round. Following your own
format's board is how you take that into account; it is not a reason to
reach past it.
@why 33-te-same-pick, 05-never-pay-up-for-te

### second-qb-te | No rule for a backup quarterback or tight end
@all
A "no backups first" rule could not be told apart from plain board
order in [the draft-card backtest](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md),
so take a backup when he is the next player on your board, like anyone
else. For what it's worth, a separate test found a backup quarterback
made no difference and a backup tight end slightly worse than none.
@why 36-draft-order

### roster-shape | Don't draft to a roster template
@all
Forcing yourself to fill a fixed shape — so many backs, so many
receivers — makes you pass on better players. That is a weak result:
the roughly 10 points of drafted talent it cost comes from a roster-shape
study that was retracted the day it was written, for exactly this flaw
(Low confidence), and [finding 36](#/blog/36-draft-order) repeats it
only as a warning. What does stand is the logic: take the best player,
and if you must constrain anything, constrain *when* you take a
position, never *how many*. The retracted study's shape rankings and
its advice for managers who never touch the waiver wire are gone.
@why 34-roster-shape, 36-draft-order

### bench-rbs | Don't spend mid-round picks stocking the bench with running backs
@all
Late running backs really are lottery tickets — they turn into
multi-week starters a little more often than late receivers — but
tilting a bench toward them bought nothing measurable. Let a back break
a tie for your last bench spots. (That "bought nothing" comes from an
older simulator version we no longer cite, and sits right at the size a
later-found simulator defect could move, so it is a weak result.)
@why 19-bench-composition

### handcuffs | Your star running back's backup is insurance, not profit
@all
When the starter is out, his backup scores like a low-end RB1 — the
insurance is real. But a drafter who paid extra for his own handcuffs
did no better than one who didn't. Take him if he is free. Never reach
for him. (The "no better" half comes from older simulator versions we
no longer cite, so it is a weak result; the production numbers are
solid.)
@why 13-handcuffs-are-free-insurance


## rounds-13-15 | Rounds 13 to 15

### kdst-last | Take a kicker and a defense late, and don't think hard about which
@all
This is the one part of the plan that does not change with your
scoring at all — catches don't score for kickers or defenses in any
format, so these two lists are the same in every league.

Taking them with your last two picks is the usual convention; nothing
we tested shows "last" is better than "late". What is measured: a
kicker's hot start predicts almost nothing about the rest of his
season, so don't spend anything chasing one.
@why 04-kickers-are-noise, 27-dst-model, 28-kicker-model

### defense-one-number | For a defense, the only number that matters is how bad the opponent's offense is
@all
Draft whoever plays the worst offenses in the first few weeks, then
change your defense every week all season. Picking defenses by their
opponent works more than twice as well as picking by how good the
defense itself is.

Our ranked lists for both positions are on the
[kickers and defenses](#/board) tab.
@why 27-dst-model

### kicker-offense | For a kicker, pick the offense and the stadium, not the leg
@all
Kickers score when their team moves the ball. Take the kicker on a good
offense, and break ties with a dome — an indoor game is worth about 0.7
kicker points and wind costs about 0.5. His own history adds almost
nothing.
@why 28-kicker-model

### offense-not-tiebreak | "He's on a better offense" is not a tiebreaker between two skill players
@all
Vegas does know which offenses will score the most, and it is right.
But everyone can see the same betting lines, so that knowledge is
already inside the price you are paying in the draft: between two
players at the same position within six picks, the one on the better
offense outscored the other only 46% of the time. It is what our kicker
and defense lists are built from; it does not help you choose between
two receivers.
@why 30-good-offense-tiebreak


## season | During the season

### waivers | Use the waiver wire to fill holes
@all
Never start an empty slot. Filling the holes that byes and injuries
open is worth about 30 points over a season, and a quarterback hole
alone is worth about 14 points a time. That size is solid. Whether
claiming an upgrade every week does worse than claiming only for a hole
is not settled: in our run churn came out a few points behind, but the
gap is small enough that a simulator defect found later could reorder
it. Filling holes is the part to be sure of.
@why 22-waiver-wire-reality

### momentum | Hot and cold streaks mean nothing for next season
@all
How a player did over his last three weeks tells you nothing about how
he does next year. This is not a small effect we are rounding down; it
is a firm, well-measured zero. Price players on the whole season.
@why 15-late-season-momentum-myth

### injury-tags | Read the injury tags like this
@all
Out and Doubtful mean zero points; don't start them. A player listed as
Questionable on Friday plays about 69% of the time, and when he does
play he scores about 83% of what he normally would — a little over
half his usual line, all told, before you know anything else.
@why 21-injury-model

### matchups | Don't overthink weekly matchups
@all
Knowing the opponent is worth about one point a week at quarterback and
running back and nothing at receiver, and the betting line already
carries most of that. Weather is in the line too. Start your best
players.
@why 26-team-environment


## expectations | What to expect from your picks

### round-profile | Early picks buy reliability, late picks buy lottery tickets
@all
A first-round pick gives you a player worth starting most weeks 81% of
the time. A fifteenth-round pick does it 5% of the time. Spend them
accordingly: don't expect a late pick to solve a starting job, and
don't burn an early one on a player you are unsure about.

This table barely moves between formats. Only 3.8% of drafted running
back and receiver seasons change whether they finished in the top 24 of
their position when you rescore them from standard to full PPR — the
same players are good in both, they just score differently.

One myth to drop in every format: late-round running backs do not hit
more often than late-round receivers. In rounds 9 to 15 backs returned
a startable season 8.9% of the time and receivers 11.2%, and receivers
led in six of the eight seasons. In full PPR the gap is wider still,
8.4% against 12.0%. Neither gap is big enough to be sure of, so the
honest version is that there is no late-round running back edge in any
format — the one you remember was that season's luck.
@why 29-round-profile

### variance | Losing two finals in a row is normal bad luck, not a broken plan
@all
Even the best plan on this page wins the title something like one year
in five. Over a handful of seasons that produces long dry spells purely
by chance. Judge your draft by whether you followed a tested plan, not
by whether it won.
@why 12-championship-variance
