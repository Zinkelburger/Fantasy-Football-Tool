# Label single lines

Each line of your file is `number<TAB>position<TAB>place<TAB>text`: one Reddit post or comment from a summer
before a football season, about one player, [P]. Lines are shuffled: neighbours have nothing to do with each
other. [M1] [M2]... are team-mates at his position, [Q] anybody else, [T] a team. `place` is where it was
written: `team` a team's own subreddit, `fantasy`, `nfl`. `(on: ...)` is the post a comment answers. Hiding is
by rule and sometimes hits an ordinary word.

Judge only what the line says about [P]. Do not work out who he is, and use nothing you know about a season.

Write one line per input line, same order: `number<TAB>type<TAB>dir<TAB>how<TAB>who<TAB>worth`

**type**, the first that fits:
OUT will miss games. HURT injured or limited, no games said to be lost. BACK returned or cleared.
HOLDOUT contract or trade dispute. JOB has the job or is first in line. SHARE shares or loses the job, or
a rival gains. PLAN a concrete planned use. RIVAL news about somebody else in his room. QBTEAM
quarterback, line, coach or scheme. CAMPPLAY plays made or missed in practice or preseason.
PRAISE praised, no role said. PRICE an argument about what he costs or how he will score.
NONE nothing about his coming season, jokes, questions, somebody else's news, only named in a list.

**dir**: `1` good for how much he will play and score, `-1` bad, `0` unclear. NONE is always 0.

**how**, the ground it stands on: `COUNT` somebody counted (carries with the starters, snaps, targets,
practices missed, this summer). `TASK` a named duty or place seen in use this summer (in for two-receiver
sets, goal line with the first team, sat out with the starters). `SEEN` how he looked or a play he made this
summer. `TOLD` a coach, player or club said it. `ARGUED` reasoned from past figures, scheme or the depth
chart. `BARE` a claim with no ground given. NONE lines: `BARE`.

**who**: `there` the writer watched it himself. `reporter` a journalist, or somebody passing on what one
reported. `club` coach, player, club. `analyst` fantasy or data writer. `fan` anybody else.

**worth**: `1` if a careful drafter would be glad to have read this line: it says something particular about
his job, health or use that his draft price might not hold. Else `0`. Most are 0.

Read every line yourself: no code or keyword rules for the labels, no other files, no looking up.
