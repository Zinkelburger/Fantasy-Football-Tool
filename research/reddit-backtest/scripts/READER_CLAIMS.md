# Reader rubric: single claims (masked)

Each item starts `### <id>`. It is one preseason claim about one player (PLAYER)
taken from Reddit. OTHER, TEAM and N hide names, teams and numbers. Judge ONLY
the words; do not try to work out who it is.

One tab-separated line per item, same order, no header: `id  dir  specific`

- dir: what the claim implies for PLAYER's production this season compared with
  what his price or the common view assumes. 1 = better / bigger role / healthier
  than assumed / undervalued; -1 = worse / smaller or shared role / hurt or may
  miss time / overvalued; 0 = neutral, balanced, two-sided, or not about that.
- specific: 1 if it states a concrete, checkable fact or number about his role or
  availability (depth-chart spot, snap or touch share, alignment, reps, injury,
  practice status, games out), else 0.

Read every item yourself and decide. Do NOT write code, keyword rules or a script
to produce labels.
