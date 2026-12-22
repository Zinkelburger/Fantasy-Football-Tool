# Gem reader: 2026 preseason comments

Each item starts `### <id>`, with its thread title, the players a name matcher
found, sometimes the comment it answers, and the TEXT. All were written before
2026-09-06, before week 1. Judge the TEXT.

A gem is ALL of:
- one player's role or availability stated as a mechanism (slot or boundary role,
  depth-chart order, a snap or touch number, a limp, an inactive, a stated plan);
- a disagreement with his draft price or with the room's usual take;
- checkable against weekly usage (snaps, targets, carries, touches, games).
Not gems: hype, tiers, "he's a stud", trade or start/sit advice, last season's
stats, dynasty value, anything you would have to stretch to make falsifiable.
Most items are not gems. Leaving most out is correct.

Write ONE tab-separated line for each gem only (skip the rest, no header):
`id  player  check  dir  against  source  claim`

- player: full name of exactly one player (QB, RB, WR or TE), as in PLAYERS NAMED.
- check: `metric op threshold wkA-B`, for example `snap_share>=0.65 wk1-7`,
  `room_rank_tgt<=1 wk1-7`, `missed_games>=1 wk1-4`, `touches<=10 wk1-4`.
  Metrics: snap_share, target_share (0-1); tgt, rush_att, receptions, touches,
  opportunities (per game); position_touch_share, position_rush_share (0-1, share
  of his own position group); games, missed_games (counts); room_rank_<metric>
  (rank in his team's position group, 1 = most), team_rank_<metric>. Ops: >= <= > <.
  Take the number from the text when it has one; otherwise the plainest threshold
  that would show the claim true. Use weeks 1-7 unless the text says otherwise;
  never go past week 12.
- dir: 1 if the claim is good for the player's fantasy output against his price,
  -1 if bad.
- against: market (his price), room (what most people say), or both.
- source: beat, coach, analyst, team_sub_fan (written in a team subreddit), or
  commenter.
- claim: one short sentence in your own words. No usernames, no quotation.

Read every item yourself and decide. Do NOT write code, keyword rules or a script
to choose gems. Do not look up any result or open any other file.
