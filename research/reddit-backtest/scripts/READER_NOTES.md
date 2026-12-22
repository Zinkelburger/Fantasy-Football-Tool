# Reader rubric: preseason notes (masked)

Each item starts `### <id>`. It is a preseason fantasy-football note about one
player, written before the season. PLAYER is that player; OTHER, TEAM and N hide
other names, teams and numbers. Judge ONLY the words. Do not try to work out who
it is; if you think you know, ignore it.

Write one tab-separated line per item, in this order, no header:
`id  stance  role  specific  avail  source  against`

- stance: what the text as a whole says about PLAYER versus his draft cost.
  1 = worth more than his cost (take him / undervalued); -1 = worth less (fade,
  avoid, too expensive); 0 = fair, mixed, or no view. Use the final or overall
  message, not the count of remarks. Liking a player is not 1 unless it says or
  clearly implies he will out-produce where he is drafted.
- role: direction of claims about his JOB this season (depth-chart order, snaps,
  routes, touches, targets): 1 = bigger than people assume or growing; -1 =
  smaller, shared, blocked or shrinking; 0 = none, neutral or balanced.
- specific: 1 if at least one role claim is concrete (named depth-chart spot, a
  snap or touch share, an alignment, a coach's stated plan, camp usage), else 0.
- avail: 1 if he has a CURRENT injury, suspension, holdout or similar doubt for
  this season (not just old injury history), else 0.
- source: the best source the text names for its role/injury facts: official
  (team or coach), beat (a reporter), analyst, fan (commenters), none.
- against: 1 if the text says it disagrees with his price or the common view,
  else 0.

Read every item yourself and decide. Do NOT write code, keyword rules or a script
to produce labels.
