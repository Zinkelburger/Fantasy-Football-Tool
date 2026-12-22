# Read a player's summer, make a call

Your file holds drafted players as of the day before the draft. For each: his
price (where he was drafted overall), his place on the depth chart, his room, and
everything news accounts and Reddit post titles said about him or his room since June 1.

For each player decide whether he will score **more or less than players drafted
around the same spot at his position usually do** this season. Everybody has read
the obvious news, so it is in the price. Look for what the price may not hold: who
the team says has the job, how sure they are, how the reports changed over the
summer, whether hype rests on a role or only on praise, and whether an injury is
being shrugged off. "No call" is right when nothing stands out.

Write one tab-separated line per player, all players, same order:

`name  call  sure  item  type  reason`

- call: `1` better than his price, `-1` worse, `0` no call
- sure: 1, 2 or 3
- item: the number of the one line the call rests on (0 if no call)
- type: OUT HURT BACK HOLDOUT PAID MOVED JOB SHARE PLAN PRAISE CAMPPLAY RIVAL QBTEAM
  OPINION or NONE (meanings in RUBRIC.md, same folder)
- reason: at most 20 words, your own

Read everything yourself. No code for the judgments, no other files, no looking up.
Never use knowledge of how the season went.
