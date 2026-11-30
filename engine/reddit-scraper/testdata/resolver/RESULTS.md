# Resolver before/after, 2026-11-30

Measured with `measure.py` over the whole saved corpus (1,573 posts, 151,400
comments, 1,068 research titles), current 649-player pool. "Old" is
`resolve_names.py` at git HEAD 589bd43 with its own `non_players.json` and
`alias_overrides.json`; "new" is the working tree. Reproduce:

    python measure.py dump --resolver <old copy> --out old.jsonl
    python measure.py dump --resolver ../.. --out new.jsonl   # --shard I/N to parallelize
    python measure.py compare old.jsonl new.jsonl --sample s.txt --titles t.txt --table table.md

## Counts

Final run, 2026-11-30, after the follow-up fixes (team codes, suffix-aware
full names, initials, lowercase full names).

| Measure | Old | New |
|---|---:|---:|
| Comment mentions found (confident) | 113,471 | 112,275 |
| Comment (comment, player) pairs, confident | 100,444 | 99,568 |
| Comments with at least one player | 52,959 | 52,157 |
| Comment mentions marked uncertain | 16,695 | 18,777 |
| Full-name pairs in comments (plain match, URLs removed) | 23,878 | 23,878 |
|   dropped (not reported at all) | 1,309 | 2 |
|   reported only as uncertain | 34 | 4 |
| Post-body full-name pairs dropped | 137 | 0 |
| Corpus-title full-name pairs dropped | 47 | 0 |
| Research-title (title, player) pairs, confident | 624 | 624 |
| Research-title full-name pairs dropped | 26 | 0 |

The 2 comment full names still dropped are correct drops: one names Marvin
Harrison Sr. (the father), the other is a folder name in a code block.

## Research titles (`titles_classified.txt`, local only)

Every title hit the plain full-name match does not explain. The classified
lists quote Reddit text, so they are git-ignored (`.gitignore` here); this
file keeps only counts and descriptions.

| | Old | New |
|---|---:|---:|
| Hits | 110 | 83 |
| Wrong | 31 | 3 |
| Debatable (a trade-value chart named after Gibbs) | 1 | 4 |
| Right hits lost by the title rule | | 6 |

The reviewer's count on the same titles was 30 wrong of 109. Remaining wrong:
a defensive end and a broadcaster whose first names are pool surnames (Dillon
Gabriel, Zavier Scott), and a headline about a different Thomas (Zavion
Thomas, likely wrong). Lost right hits: a misspelled first name (Kalif
Raymond), Denzel Boston x2 (city rule), Tyrone Tracy and Mike Washington
(common-word rule), Tee Higgins (now ambiguous). The debatable ones are a
trade-value chart named after Gibbs.

## 60 random differing comment pairs (`sample_classified.txt`, local only, seed 2027)

Drawn from the run just before "zay" was cut from the curated list (the
final run differs from it only in Zay mentions; none is in the sample).

| Class | n |
|---|---:|
| Added by new, right | 29 |
| Added by new, wrong (a retired player's first name read as Tim Patrick's surname) | 1 |
| Removed, old was wrong | 6 |
| Removed presumptive, old guess right, now reported ambiguous | 11 |
| Removed presumptive, unclear which player, now ambiguous | 4 |
| Removed, old right, uncurated first name now unreported | 8 |
| Removed, uncurated first name, unclear | 1 |

From the run before the follow-up fixes (7,624 in the final run): of the
7,636 comment pairs old reported confidently and new does not, 3,823
were "presumptive" and are now reported as uncertain with candidates; 633
were "presumptive" and are now dropped (score floor); 2,050 were first names
no longer aliases (Kirk, Jakobi, Keaton, Ollie, Emmett...); 1,130 other
(title/common-word rules, other-person rules, the registry change).

## Curated first names

The old resolver's first-name hits in comments (13,914 over 379 automatic
keys), ranked by count; the 35 kept names cover 74.4%, plus 2.9% for "Deebo",
already a Nickname-column entry (77.3%). "Zay" (1.8%) was cut because Zay
Jones joins the pool at the next expand_pool run. Dropped from the head of the list for
collisions: AJ (A.J. Brown / AJ Dillon / AJ Barner), JJ (shared nickname),
DK (also DraftKings), Drake (Maye / London), Trevor (Lawrence / Etienne).

## Name-form battery (`name_battery.py`)

Every pool player's full name (618 non-DST players), in "I like <form> this
week.", must resolve to exactly that player. Before = the resolver as of the
first report today; after = with the 2026-11-30 follow-up fixes.

| Form | Applies to | Before | After |
|---|---:|---:|---:|
| as written | 618 | 618 | 618 |
| spaced initials ("A. J. Brown") | 17 | 4 | 17 |
| no periods ("AJ Brown") | 17 | 17 | 17 |
| suffix possessive ("Kenneth Walker III's") | 40 | 40 | 40 |
| curly apostrophe + ’s | 618 | 618 | 618 |
| hyphen as space ("Jaxon Smith Njigba") | 7 | 0 | 7 |
| all caps | 618 | 618 | 618 |
| all lower | 618 | 618 | 618 |

Single-name forms the battery does not cover were fixed and tested directly:
a bare "St. Brown" (was ambiguous), a bare "Walker III's" (was nothing).
