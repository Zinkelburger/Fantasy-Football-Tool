# Preregistration: line timing for defenses and kickers

Written 2026-12-21, before any outcome was joined to the opening lines.
Only the timing of the lines had been checked: the nfelo file's opening numbers
match this repo's own saved Tuesday lines in 2026 (8 weeks, mean gap 0.0-0.6
spread, 0.0-0.3 total), so "opening" below means "about Tuesday".

**Data.** Regular-season weeks 1-17. D/ST and kicker points from nflverse weekly
stats (2013-2026, 2026 through week 15), closing and opening spreads for every
game, opening totals for 2024-2026 only. ADP: Fantasy Football Calculator,
standard, 12 teams.

- *Tuesday, full*: opening spread and opening total, 2024-2026.
- *Tuesday, partial*: opening spread with the closing total, 2013-2023. This
  understates what is lost, because the total had already moved.

**Scoring.** D/ST: sack 1; interception, fumble recovery, safety, blocked kick 2;
defensive or return touchdown 6; finding 27's points-allowed tiers. Kicker: 3
under 40 yards, 4 for 40-49, 5 for 50+, extra point 1.

**Rank rule.** D/ST: lowest opponent implied total. Kicker: highest own implied
total, +0.7 in a dome (finding 28). Exact ties average.

**Questions, each with a 95% interval**

1. Within-week rank correlation with points: closing, Tuesday, and the forecast
   made 1, 2 and 3 weeks earlier (lines fit plus nfelo rating, the method in
   `engine/weekly/team_strength.py`).
2. Streaming against holding. The first 12 at the position in ADP are treated as
   rostered all season (short lists are filled by last season's points). The
   streamer takes the best of the rest each week. The holder is the average of
   those 12, skipping byes. **Primary result: Tuesday streaming minus holding.**
3. Timing. Same pool: Sunday pick minus Tuesday pick. Then with 1 or 3 rivals
   taking the best Tuesday options first, Sunday minus Tuesday.
4. Stashing: the pick made from the forecast 1, 2 or 3 weeks early, unopposed,
   minus the Tuesday pick with 0, 1 and 3 rivals ahead.

**Intervals.** Bootstrap over weeks inside each season (4,000 draws, seed 0).
Where there are 10+ seasons, also a t interval over season means; the wider one
decides.

**Claim rule.** An effect is claimed only if the interval excludes zero and at
least two thirds of seasons agree in sign. Otherwise it is "not shown", with the
interval. No other pool, rival count or horizon will be promoted to the headline.
