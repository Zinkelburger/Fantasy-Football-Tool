# 20 — Backup QBs and TEs are a free choice; timing isn't

**Confidence: Low** (an older version of our simulator that we no longer cite; the backup-quarterback half has since been confirmed by [finding 36](#/blog/36-draft-order), the backup-tight-end half has not)

> **Draft-card backtest, corrected 30 November 2026.** We replayed
> simulated drafts (twelve seasons in two rooms, six in a third) to test
> the draft tool's rules against simply taking the next player on the
> board ([the verdict](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md)). A first run had a simulator defect
> (week-1 lineups were set before any free-agent pickup) and is
> withdrawn; an earlier version of this note quoted it.
> A "no backup quarterback or tight end first" rule came out −3.3, +5.5
> and −16.0 all-play per thousand games in [the verdict](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md), which
> cannot be told from zero.
> Inside this simulator no draft rule could be told apart from taking
> the next player on the board, at a resolution of about 0.15 to 0.3
> wins a season.

> **Relabelled 30 November 2026.** This post used to say High. It ran
> on version 3 of our simulator, which our own rules now say is too old
> to quote. The current simulator ([finding 36](#/blog/36-draft-order))
> agrees that a backup quarterback is a free choice, but finds a backup
> tight end slightly *worse* than taking nobody, which this post's "TE2
> is free" does not match. For both questions, go by finding 36.
>
> A second caveat, found the same day: the simulator set week-1
> lineups before any free-agent pickup, so a team missing a starter
> played week 1 with the slot empty. This post's whole "no difference"
> result sits inside the range that defect could move. The two timing
> costs below are less exposed, and punting your starting tight end to
> round 10 (about a point and a half of all-play) is outside it.

## TL;DR

In an older version of our simulator, spending a late pick on a backup quarterback or tight end made no difference: we forced teams to take one, and banned teams from taking one, and every version finished within a third of a point of the control. The newer simulator agrees for the quarterback and not for the tight end (skip him). Two timing mistakes looked real, too.

## What we tested

We ran our simulated league with strategies forced to draft a second QB or second TE at round 10, 12, or 14 — and with strategies banned from drafting one at all. Each version played 1,440 seasons against an identical field, and we repeated the whole experiment with two different base drafting styles. Every version landed within about a third of a point of all-play (your record if you had played every team every week) of the control. Taking the backup costs nothing; skipping it costs nothing. That bench spot is yours to play with.

## Why the pick is worthless even though the backup plays

The surprise is that the backup genuinely plays. On rosters frozen after the draft, a round-12 backup QB started about four weeks a season — byes, injuries, the odd week he looked better than the starter — and added around 23 points. That sounds like value.

It isn't, because the waiver wire sells the same ticket. Almost all of those starts come in weeks where your lineup slot would otherwise be *empty*, and an empty slot gets filled by a Tuesday claim just as well as by a draft pick. [Our waiver study](#/blog/22-waiver-wire-reality) found the same thing from the other side: a waiver QB is the one pickup that reliably works. A drafted backup and a claimed one plug the same hole.

## The timing mistakes that are real

If you do want a backup QB, take him around round 10; waiting until 12–14 was mildly but consistently bad, because by then the startable backups are gone and you're burning the pick. Don't double up either — backup TE in round 12 plus backup QB in 13 was the worst combination we tried. And the big one: pushing your *starting* TE to round 10 with no follow-up plan cost about a point and a half of all-play, the largest penalty in the whole experiment. Waiting on TE [still works](#/blog/05-never-pay-up-for-te), but only if you then stream the position — playing whichever waiver TE has the best matchup each week — instead of riding one late pick.

One caveat: this is calibrated to our family's habits. A room that hoards QBs early would make late backups scarcer and could change the QB answer.

