# Label one title about one player

Each line of your file is `id<TAB>pos<TAB>title`. [P] is the player (QB, RB, WR or
TE), [Q] is anybody else, [T] a team, [Y] a year. The titles were posted in summer,
before a season. Judge only what the title says about [P].

Write one line per input line, same order: `id<TAB>type<TAB>dir<TAB>source`

**type**: the first that fits.

| type | the title says that [P] |
|---|---|
| OUT | will miss games: on a list, surgery, "out for", suspended, a long absence |
| HURT | has an injury or missed or was limited in practice, no games said to be lost |
| BACK | returned to practice, was cleared or activated, "will be ready" |
| HOLDOUT | is holding out or in, wants a trade or a new deal, skipped for his contract |
| PAID | signed an extension or a new deal with his own team |
| MOVED | was traded, signed elsewhere, released, or may be soon |
| JOB | has the job or is first in line: named starter, first-team reps, listed first, "clear No. 1", lead back, bell cow, ahead of [Q] |
| SHARE | shares or loses the job: committee, split, behind [Q], second team, "earning reps", rival gaining |
| PLAN | has a concrete planned use: more touches or targets, slot or outside, third downs, goal line, a number of touches, a role in the new scheme |
| PRAISE | is praised by coach, teammate or reporter with no role said: best shape, looks explosive, great camp, "impressed" |
| CAMPPLAY | made plays, or poor ones, in a practice or preseason game: touchdown, drops, standout list, stat line |
| RIVAL | is affected by news about somebody else in his room: [Q] hurt, traded, drafted, signed, cut |
| QBTEAM | is affected by quarterback, line, coach or scheme news |
| OPINION | is argued about: analysts' or fans' value, ranking, sleeper, bust, projection, statistics of past seasons |
| NONE | nothing about his coming season: old highlights, jerseys, videos, jokes, awards, quotes on other topics, questions, trades in somebody's league, lists he is merely in |

**dir**: `1` good for how much [P] will play and produce, `-1` bad, `0` neither or
unclear. HURT, OUT, HOLDOUT and SHARE are normally -1; a SHARE for a man who had
no job before ("earning reps") is 1. NONE is always 0.

**source**: `coach` (coach, GM or the club itself), `reporter` (a named reporter or
outlet, "[Name]" at the start, "per"), `player` (himself or a teammate), `analyst`
(fantasy or data writer, podcast), `fan` (nobody named, a fan's own words).

If two types fit, take the higher in the table, except that JOB, SHARE and PLAN beat
PRAISE and CAMPPLAY always. Most titles are OPINION or NONE. Do not guess who [P]
is and do not use anything you know about a season. Read every line yourself; no
code or keyword rules for the labels.
