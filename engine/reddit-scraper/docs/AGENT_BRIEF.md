# Gem reader brief

For an agent (or subagent) reading the draft corpus or a weekly thread for
gems. Most of what you read is noise. Finding nothing is the normal, correct
result; a pass that logs nothing has done its job.

Working dir: `engine/reddit-scraper` inside the repo. Python:
`../../.venv-league-sim/bin/python`. Call the module directly when the MCP
server is older than the code, from a script saved anywhere:

    import pathlib, sys, os, subprocess
    ROOT = pathlib.Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
    HERE = ROOT / "engine" / "reddit-scraper"
    sys.path.insert(0, str(HERE)); os.chdir(HERE)
    import mcp_server as S

Do not edit code. No live Reddit access unless your task says so: the corpus
and the research cache are local.

## Loop

1. Get candidates: `S.gem_candidates(thread_id="<id>")` for one thread, or
   `S.gem_candidates(player="Full Name")`. Page with `page=2…` until done.
   Candidates come without scores, on purpose. The prefilter misses many
   mechanism statements (about a third of them survive), so when a specific
   thread matters, read all of it with `S.thread_digest("<id>")`.
2. Read each candidate whole: `text`, `replying_to`, `thread_title`. If the
   context matters, `S.thread_digest("<id>")` shows the thread oldest first
   with survivors marked `[candidate]`.
3. Decide. A gem is ALL of:
   - one player's role or availability stated as a mechanism: slot or
     boundary role, depth-chart order, a snap or touch number, a limp, an
     inactive, a coach's stated plan;
   - a disagreement with the price (ADP, roster %) or with the room's take;
   - checkable in weekly usage: snaps, targets, carries, touches, games.
   Not gems: hype, tiers, "he's a stud", trade or start/sit advice, last
   season's stats, anything you would have to stretch to make falsifiable.
4. For a gem, `S.log_gem(...)` with:
   - `player`: exactly one pool player's full name (anything else is refused);
   - `claim`: one falsifiable sentence in your own words, ending in a period ("Matthew Golden
     plays at least 70% of Green Bay's offensive snaps in weeks 1-7.");
   - `mechanism`: why, in the source's terms;
   - `quote`: the source's own words, under 200 characters, no usernames
     (stored in a local gitignored sidecar, not the committed log);
   - `check`: written from the quote alone, e.g. `snap_share>=0.70 wk1-7`,
     `missed_games>=1 wk1-4`, `room_rank_tgt<=1 wk1-7`. The candidate's
     `draft_check` is a starting point and is often wrong;
   - `source_type`: `beat` (a named reporter), `coach`, `team_sub_fan`,
     `analyst`, `commenter`, `data`; `against`: `market`, `room`, `both`.
   It answers `logged` or `rejected` with every problem; fix and resend.
   Never set a status: `grade_gems.py` grades.
5. Report the ids you logged, or exactly "no gem found".

Window for checks with no stated time: preseason claims use weeks 1-7;
in-season claims use the weeks the source is talking about, else the next
three weeks.
