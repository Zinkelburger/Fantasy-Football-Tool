# Read a player's summer, write what a drafter should know

Your file holds drafted players the day before a fantasy draft (standard scoring, 12 teams). For each:
position, price (where he was drafted overall), then what Reddit posts and comments said from June 1 to
that day, oldest first. Names are hidden: [P] is the player, [M1] [M2]... are team-mates at his position,
[Q] anybody else, [T] a team. `team` means it was written in a team's own subreddit, `fantasy` in a
fantasy one. `(on: ...)` is the title of the post a comment answers. Hiding is by rule and
sometimes hits an ordinary word or misses a name.

Most of it is noise. Your work is to find the few lines a careful drafter would be glad to have read.

**Never use what you know about how any season went.** If you recognise a man, judge him only by the
lines in front of you. The test is worthless otherwise.

For each player, in file order, write one JSON object on one line:

`{"id": "22-003", "summary": "...", "call": 0, "sure": 1, "reason": "...", "items": [{"n": 12, "type": "JOB", "dir": 1, "how": "COUNT", "who": "there", "against": 0}]}`

- **summary**: at most 45 words, for the drafter, newest state first. Say the news itself ("ankle, not
  practising since Aug 20"), never that there is news. The whole story of an injury, not its last line.
  The job with its best evidence. If there is nothing, write "Nothing found." No praise without a fact.
- **call**: will he score more (`1`) or less (`-1`) than players drafted around the same spot at his
  position usually do? `0` when nothing stands out, which is normal. What everybody has read is already in
  the price; look for what the price may not hold.
- **sure**: 1, 2 or 3. **reason**: at most 20 words.
- **items**: up to 8 lines worth knowing, best first; often none. `n` is the line's number.

**type**: the first that fits.
OUT will miss games. HURT injured or limited, no games said to be lost. BACK returned or cleared.
HOLDOUT contract or trade dispute. JOB has the job or is first in line. SHARE shares or loses the job, or
a rival gains. PLAN a concrete planned use. RIVAL news about somebody else in his room. QBTEAM
quarterback, line, coach or scheme. CAMPPLAY plays made or missed in practice or preseason.
PRAISE praised, no role said. PRICE an argument that he costs too much or too little. OTHER.

**dir**: `1` good for his points, `-1` bad, `0` unclear.

**how**, the ground it stands on: `COUNT` somebody counted (carries with the starters, snaps, targets,
practices missed). `TASK` a named duty or place seen in use (in for two-receiver sets, goal line with the
first team, sat out with the starters). `SEEN` how he looked or a play he made. `TOLD` a coach, player or club said
it. `ARGUED` reasoned from past figures, scheme or the depth chart. `BARE` a claim with no ground given.

**who**: `there` the writer watched it himself. `reporter` a journalist, or a fan passing on what one
reported. `club` coach, player, club. `analyst` fantasy or data writer. `fan` nobody named.

**against**: `1` if it goes against his price or against what the others in the thread say, else `0`.

Read every line yourself. No code or keyword search for the judgments, no other files, no looking up.
