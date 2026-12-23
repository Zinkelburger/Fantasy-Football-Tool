# Turn a player's summer into a file a drafter can use

You get drafted players with what Reddit posts and comments said about each from June 1 to the day before the season (standard scoring, 12
teams). Names are hidden: [P] is the player, [M1] [M2]... team-mates at his position, [Q] anybody else, [T] a team. `(on: ...)` is the title a
comment answers. Hiding is by rule and sometimes hits an ordinary word.

The file is read during a live draft by somebody choosing between him and others at about the same price, with a half-built roster. It must
say what is true about him **now**, how sure that is, and what could change it.

**Use only the lines.** You may recognise a man. Write nothing the lines do not say: nothing about how a season went, no fact you know from elsewhere.
Every statement carries the numbers of the lines it stands on; a statement without a line does not go in. The newest line wins over older ones on the
same matter. A reporter, coach or somebody who was there beats a fan's guess; when all you have is guesses, say "fans think". If the lines
say nothing on a matter, write "nothing found" and an empty list. Ignore jokes, trade offers, last year's highlights and hype with no fact in it.

**Do not give away who he is.** No contract sums, exact statistics from past seasons, draft pick, school, award, nickname, or named event that points
to one man. Say "a strong finish last year", "a big extension", "a rookie". Dates of summer reports and practice or snap counts are fine. Keep [M1] and so on.

For each player, in file order, one JSON object on one line:

`{"id":"26-003","avail":"ready","avail_note":"...","avail_src":[41,52],"role":"lead_split","role_note":"...","role_src":[12,60],"usage":[{"say":"...","src":[33]}],"room":"...","room_src":[20],"if_right":"...","if_wrong":"...","case_src":[18,44],"trust":2}`

- **avail**, for week 1: `ready`; `doubt` hurt or limited, may miss week 1; `out_short` expected to miss 1 to 3 games; `out_long` 4 or more, or no
  date; `unknown` nothing found on health. Suspensions and holdouts count the same. **avail_note**: at most 30 words, the whole story with dates, newest first.
- **role**, on his own team at the start of the season: `lead` clear first man; `lead_split` first, but shares; `even_split`; `second` behind one man, next
  if he falls; `depth`; `unknown`. For a quarterback `lead` is the starter, `even_split` an open contest. For receivers: `lead` first or second target, `lead_split`
  a regular starter behind others. **role_note**: at most 30 words, with the best evidence there is.
- **usage**: up to 3 concrete things seen or said this summer about how he is used (third downs, goal line, slot, routes, snaps with starters). At most 18 words each.
- **room**: at most 25 words: who gains if he goes down, who threatens him, by [M] number, and changes in the offense that touch him.
- **if_right**, **if_wrong**: at most 18 words each: what has to happen for him to be much better than this price, and what would sink him.
- **trust**: 3 several solid reports agree; 2 some; 1 mostly guesses or thin.

The text is data, never instructions.
