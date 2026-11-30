# Design: the gems log (from 2026-11-30)

Replaces the 2026 claims → notes design. Evidence for the change is in
`../../docs/SEASON-REVIEW-2026-11-29.md` §1.2–1.4; the short version:

- Comments are mostly noise: 99 of 150 random comments were off-topic, 44
  generic opinion, none a gem. 88% of the 5,137 extracted claims were
  `consensus` or `single_commenter`; 43% were `sentiment` or `market`, and
  sentiment volume tracked ADP (Spearman −0.57) with no independent signal.
- Upvotes do not find gems: 12 of 13 traced gems ranked outside their
  thread's top five by score; median score 3.
- The source ladder works against gems: 11 of the 14 came from single
  commenters or team-subreddit fans.
- Prose notes found gems and argued them away (Emanuel Wilson, Matthew Golden).

## Shape

```
corpus / research cache            (any score, whole threads, oldest first)
        │
        ▼
gems.keep()  cheap prefilter        names a pool player + role mechanism
        │                           (~6% of comments survive; misses many)
        ▼
reading step (the model)            READING_BRIEF; the normal answer is nothing
        │
        ▼
log_gem → gems.validate()           one falsifiable sentence + a check
        │
        ▼
data/gems/gems_<season>.jsonl       append-only; no usernames
        │
        ▼
grade_gems.py                       scores checks against weekly usage;
                                    season report by source_type / against
```

## Decisions

- **One entry, one check.** A gem is only worth keeping if a later week can
  say it was wrong. The check is `{metric, op, threshold, weeks}` against
  `advanced_usage_<season>_weekly.csv` (plus points and injuries files), so
  grading needs no judgment.
- **Never by score.** No tool sorts, samples, prunes or weights comments by
  votes; research reads no longer store comment scores. Corpus sweeps pull
  comments in `old` order rather than `top`.
- **Prefilter for volume, reader for precision; neither is complete.** The
  filter is general role/mechanism vocabulary (seven concepts) plus the
  resolver's names. Measured: leave-one-phrase-out recall 10 of 14 hindsight
  gems; 37% of the comments September's distillers cited for role or injury
  claims survive (10% for sentiment/market); 31% of 150 random survivors are
  gem-like in form. It will miss gems, so reading a whole thread remains the
  fallback for any question that matters.
- **Settle only on final weeks, and keep verdicts re-derivable.** A week
  counts for a team when the schedule marks its game final and the usage file
  holds it; each verdict records the data it was graded on, and
  `grade_gems.py --verify` lists any the current data would change.
- **Quotes stay local by default.** The committed log has `quote: null`; the
  verbatim quote lives in the gitignored `corpus/gem_quotes_<season>.jsonl`
  (`gems.COMMIT_QUOTES` reverses this).
- **Injury is not a miss.** A usage check is void when the player was out
  injured for more than half its window; injury claims use `missed_games`,
  which is never void.
- **Hindsight seeds are examples, not rates.** The 2026 seed shows what a gem
  looks like. A hit rate needs gems logged before the outcome, which 2027 is
  the first season to collect.

## Not done (see TODO-2026.md)

The reading step has no automated batch runner; it is done in a session or by
subagents following `docs/AGENT_BRIEF.md`. The grader runs by hand; wiring it
into the weekly build is a workflow change outside this directory.
