# The draft plan on one page

Everything we have tested, reduced to what you actually do on draft
night. Every rule links to the write-up behind it, where you can see the
data and how confident we are.

The headline first: inside our simulator, no draft rule could be told
apart from taking the next player on your board, at a resolution of
about 0.15 to 0.3 wins a season. The rules below are about not
reaching, not leaving a slot empty, and knowing which popular ideas
the evidence doesn't back. [Draft-card backtest](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md)

## Before you pick

- **Bring a ranked list and follow it.** Drafting straight off consensus
  rankings beat a simulated room like our family's by about ten points
  of all-play record (.598), and the best strategy we tested added only
  about one point more. [Finding 03](#/blog/03-discipline-is-the-edge)
- **Don't expect a clever draft strategy to win it.** The best and worst
  disciplined strategies were about 17 points a season apart. Perfect
  hindsight about players would be worth about 685, but that is
  foresight, not a skill: our projection model and bust model added
  nothing to the draft price, and no buy/fade mark was shown to beat it.
  [Finding 24](#/blog/24-hindsight-optimal-drafts) ·
  [Finding 25](#/blog/25-player-model) ·
  [Finding 38](#/blog/38-bust-chance)
- **Draft off ADP and don't reach.** In simulated leagues, taking the
  market in order won 20.7% of titles against 9.3% for a drafter
  modelled on our family, and it beat every blend with our own model.
  [Finding 32](#/blog/32-draft-sim)
- **Take the next player on your board, and make sure every starting
  slot gets filled.** That is a necessity, not a tested edge: alone
  against plain board order it was −5.6, −4.7 and +7.0 all-play per
  thousand games, none distinguishable from zero. Kicker and defense
  with the last two picks is a convention the study can't test (its
  bots always do that). No quarterback or tight-end timing rule has
  evidence behind it either.
  [Draft-card backtest](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md)

## Rounds 1 to 3: running backs

- **Open with running backs: two or three in rounds 1 to 4.** In the
  current simulator an RB-first opening won 21% of titles in our league,
  against 8.3% for an average team, though its margin over other
  disciplined plans depends on how the room drafts.
  [Finding 01](#/blog/01-robust-rb-wins) ·
  [Finding 36](#/blog/36-draft-order)
- **The reason is that running backs run out first.** Their value falls
  about 45% faster than receiver value, the market already prices that,
  so the edge is taking the faster-draining position first.
  [Finding 23](#/blog/23-early-rb-vs-wr)
- **Don't let anyone talk you into Zero RB.** Every receiver-first plan
  we imported lost to an RB-first opening in our standard-scoring league
  in the current simulator; Zero RB itself was last tested in an older
  one we no longer cite.
  [Finding 02](#/blog/02-zero-rb-is-a-trap)

## Rounds 4 to 8: quarterback and receivers

- **No quarterback timing rule: take him when he is next on your
  board.** In the backtest no earliest round from 1 to 6 differed, and a
  "by round 6" deadline leaned positive but every interval crossed zero.
  An early quarterback is fairly priced; just don't skip past him for
  long, since forcing him later cost more each round in a separate test.
  [Draft-card backtest](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md) ·
  [Finding 36](#/blog/36-draft-order) ·
  [Finding 06](#/blog/06-qb-timing)
- **"Top receiver on a bad team" is not an edge.** Compared only with
  receivers who cost the same pick, it is no different from zero.
  [Finding 08](#/blog/08-bad-team-wr1-edge)
- **No buy or fade marks: none was shown to beat the draft price.**
  Against players who cost the same pick, touchdown luck looks priced
  in; targets came out about 6 points a season the marked way but
  unproven (last season's target fades went 3 of 11); the injury-prone
  label told us nothing; receivers 29 and older scored about 15 points
  a season less, on an age cutoff chosen on the same seasons. The sample
  could only see effects of about 17 to 26 points a season, so this is
  "not shown", not "worthless". The owner removed the marks from the
  draft tool. [Finding 42](#/blog/42-marks-vs-price) ·
  [Finding 16](#/blog/16-td-luck-regresses) ·
  [Finding 17](#/blog/17-buy-targets-not-efficiency)
- **The receiver who is cheap because last year was bad is priced about
  right.** Top 20 two years ago, bad last year: he does about as well
  as his price, no better and no worse.
  [Finding 09](#/blog/09-decline-discount-trap)
- **Ignore the "injury-prone" label at quarterback and receiver.** Missed
  time at those positions does not carry over, and the label isn't shown
  to be a bargain either. At tight end missed time did repeat more often
  (24 repeat cases).
  [Finding 18](#/blog/18-injury-prone-is-mostly-myth)

## Rounds 9 to 12: tight end and the bench

- **Take a tight end when your format's board says he is the value, in
  any round; don't reach for one.** Tight ends taken early do beat the
  receivers and running backs taken at the same picks: they win that
  comparison 69% of the time and bust at half the rate. But in 3,600
  simulated seasons per plan, no forced tight-end round reliably beat
  just taking the board. Only reaching about 8 picks in round 2 (−3.7
  points of title rate) and waiting to stream from round 10 (−2.2)
  clearly lost; the rest were too close to call. After round 4 the odds
  of an elite season drop steeply, so don't expect one from a
  middle-round tight end. No tight-end timing rule has evidence behind
  it: the tool's middle-round gate never changed a pick in the backtest.
  [Draft-card backtest](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md) ·
  [Finding 33](#/blog/33-te-same-pick) ·
  [Finding 05](#/blog/05-never-pay-up-for-te)
- **No rule for a backup quarterback or tight end.** A "no backups
  first" rule could not be told apart from plain board order in the
  backtest; take a backup when he is next on your board.
  [Draft-card backtest](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md) ·
  [Finding 36](#/blog/36-draft-order)
- **Don't draft to a roster template.** Forcing a fixed shape makes you
  pass on better players. Weak evidence: the roughly 10 points of
  drafted talent it cost comes from a roster-shape study that was
  retracted (Low confidence) for that very flaw, and its shape rankings
  and advice went with it.
  [Finding 34](#/blog/34-roster-shape) ·
  [Finding 36](#/blog/36-draft-order)
- **Don't spend mid-round picks stocking the bench with running backs.**
  Late backs are real lottery tickets, but tilting a bench toward them
  bought nothing measurable (a weak, older-simulator result, at the size
  a later-found simulator defect could move). Let a back
  break a tie for the last bench spots.
  [Finding 19](#/blog/19-bench-composition)
- **Your star running back's backup is insurance, not profit.** When the
  starter is out he scores like a low-end RB1, but paying extra for him
  bought nothing (a weak, older-simulator result). Take him if he's
  free, never reach for him.
  [Finding 13](#/blog/13-handcuffs-are-free-insurance)

## Rounds 13 to 15: kicker and defense

- **Take them late — the last two picks by convention — and don't think
  hard about them.** A kicker's hot start predicts almost nothing about
  the rest of his season.
  [Finding 04](#/blog/04-kickers-are-noise)
- **Defense comes down to one number: how many points the opponent is
  expected to score.** Draft whoever plays the worst offenses early,
  then change defense every week all season.
  [Finding 27](#/blog/27-dst-model)
- **For kickers, pick the offense and the stadium, not the leg.** A dome
  is worth about 0.7 kicker points a game; his own history adds almost
  nothing. [Finding 28](#/blog/28-kicker-model)
- **"He's on a better offense" is not a tiebreaker.** Vegas does know
  which offenses will score the most, but the price already carries it:
  between same-position players within six picks, the one on the better
  offense outscored the other only 46% of the time.
  [Finding 30](#/blog/30-good-offense-tiebreak)

## During the season

- **Use the waiver wire to fill holes.** Filling the empty starting
  slots that byes and injuries open is worth about 30 points a season.
  Weekly churn came out a few points behind hole-filling, but that
  ordering is small enough that a later-found simulator defect could
  change it. [Finding 22](#/blog/22-waiver-wire-reality)
- **Hot and cold streaks mean nothing.** How a player did over his last
  three weeks predicts nothing about next season. Price him on the full
  season. [Finding 15](#/blog/15-late-season-momentum-myth)
- **Read injury tags like this.** Out and Doubtful mean zero points. A
  player listed as Questionable on Friday plays 69% of the time, and
  when he does he is worth about 83% of his usual production.
  [Finding 21](#/blog/21-injury-model)
- **Don't overthink weekly matchups.** Knowing the opponent is worth
  about a point a week at quarterback and running back and nothing at
  receiver, and the betting line already carries most of it, weather
  included. [Finding 26](#/blog/26-team-environment)

## What to expect from a pick

- **A first-round pick gives you a weekly starter 81% of the time. A
  fifteenth-round pick gives you one 5% of the time.** Early picks buy
  reliability and late picks buy lottery tickets. Spend them that way.
  [Finding 29](#/blog/29-round-profile)
- **Losing two finals in a row is normal bad luck, not a broken plan.**
  Even a dominant team turns its edge into a title only about one year
  in five; the playoffs are two or three single-week coin flips.
  [Finding 12](#/blog/12-championship-variance)
