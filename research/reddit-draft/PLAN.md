# Would Reddit player files have won the family draft? Written 2026-12-22, before any file was written or draft made

**Question (the owner's).** Scrape and compile Reddit as well as we can, with the best model (Opus 5.6). Does a drafter who has those files while he builds
his team end with a better team than one who does not, against the family?

**Files.** `summers.py`: every player priced to pick 210, about 120 lines each, names hidden. `WRITER.md`: Opus 5.6 turns them into one
file each: health for week 1, job, use, who is behind him, best and worst case, every statement with the lines it stands on.

**Are the files right?** Before any draft: health and job in the file against what happened in weeks 1-4 and 1-2, beside two guesses that cost nothing: "everybody is
ready", "the dearest man at his position on the team leads". And where the useful lines came from: subreddit, post or comment, date.

**Drafts.** The league of `research/draft_card_backtest`: 12 teams, 16 rounds, standard scoring, eleven calibrated family drafters. Opus 5.6 makes the
first 14 picks one at a time (kicker and D/ST go by the board). Waivers and lineups are the same machine for every arm. Seats 1-12, the same random
numbers in every arm.

| arm | sees | drafts a season |
|---|---|---|
| `board` | hidden names, position, price, team code, rookie or not | 24 |
| `files` | the same, and the files | 24 |
| `names` | real names, no files | 12 |
| board order, a family drafter | no model at all | 24 |

**Primary.** All-play share in weeks 1-14, `files` minus `board`, paired by seat and random numbers, 2025 and 2026 each and together. All-play is the share of the
other teams beaten each week; the league average is .500. **The files help if** the 95% interval of the pairs excludes 0 **and** both seasons point the same way.
Also: wins, playoffs, and how each arm does against .500.

**The known weakness.** Opus 5.6 may know how 2025 went and how 2026 began. The owner wants this model all the same. So: names are hidden and
the writer must leave out what gives a man away; a separate Opus 5.6 is asked to name every player from the files alone; the `names` arm shows what
its memory is worth on its own; and the gain is split by whether the men picked could be named. If the gain sits in the men it can name, it is called memory.

**Two seasons.** Every draft in a season meets the same injuries and breakouts. 48 pairs are not 48 seasons: the interval says whether the files made better
teams in 2025 and 2026, not whether they will in 2027.

## Added 2026-12-22, before any comparison of arms was looked at

Asked to name the 198 men of 2025 from their files, positions and prices, Opus 5.6 named all 198, though no file holds a name. So splitting the gain into men it can
and cannot name is not possible, and hidden names keep nothing from it. What is left to tell reading from remembering is the `names` arm: there it knows for certain who everybody is and
has no files. If memory of the season were steering picks, that arm would beat `board`.

- `files` beats `board` **and** `names` does not: the files did it.
- `names` beats `board` by as much: memory explains it, and the files are not shown to help.
- `files` minus `names` is the strict comparison, and is reported beside the primary one. `names` gets 24 drafts a season like the others.

## Added 2026-12-22 after the arms were compared: the real family, not a simulated one

The owner asked why the simulated family should stand for his. Two faults in the family of `sim.py`, found before this test was run: in rounds 1-2 its picks spread 12-13 picks around the
market price, the real family's 3-7 in six of the seven drafts 2020-26; and its waiver rule (`PointsChaser`) is a worse one than the hero's (`WaiverPolicy`), so the gap to "a family drafter" is not drafting alone.
The comparisons between arms are not touched by either.

`real_room.py`: the real draft of a season is played again with one seat changed. The other eleven make their real picks. If a man is gone, or a better-priced man of the same position is
still there past the pick at which he really went, they take the best-priced man at that position. **Every team gets the same waiver and lineup rule.** All-play, weeks 1-14.

1. Board order in each of the 12 seats, 2020-2026: against what the real person in that seat drafted. No model, seven seasons.
2. 2026: Opus with files, without, and with real names, in each of the 12 seats twice; the owner's seat 12 times.

Everybody's real draft averages .500 by construction. **Opus drafts better than the real family if** `files` minus the real drafter, averaged by seat, has a 95% interval over the 12 seats above 0. One season: it says so for 2026 only.
