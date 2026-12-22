# Reader rubric: what is in these sentences?

Each item starts `### <id>` and is one sentence or bullet from a preseason
player note. One tab-separated line per item, same order, no header: `id  class  free`

class, exactly one letter:
- R: a checkable present fact or report about role, injury, depth chart, usage in
  camp, contract or availability, or a coach's stated plan
- S: a past statistic or past event (last season's numbers, history, combine)
- P: draft price, ranking, round, or what people pay
- M: a prediction about THIS player's role or output reasoned from a stated
  specific mechanism (why the snaps, touches or targets will change)
- O: opinion, hype, doubt, projection or sentiment without such a mechanism
- F: filler: headings, generic advice, true of almost any player, jokes, empty

free, 1 or 0: 1 if an ordinary free data feed would already show it (depth
chart, injury report, transactions, box-score stats, ADP list), else 0. For O and
F always 0.

Read every item yourself and decide. Do NOT write code, keyword rules or a script
to produce labels.
