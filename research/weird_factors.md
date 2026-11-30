- Turf vs Grass field
    Higher variability? More injury potential
- Home vs Away
- Vegas odds
    From gemini:
    point spread tells you the likely game script, and the Over/Under (O/U) tells you the expected scoring environment.
    High O/U, target QBs, WRs, receiving RBs
    Large spread (-10 favorite), favored team's RB is a good play
- RBs better in the snow, hard to pivot to stop them
    Downgrade WRs
- Weather (wind / rain) — checked 2026-10-30, context only, not a ranking adjustment
    Written up as finding 26 update 2026-10-30; game_weather prints it under flagged games
    Source: r/fantasyfootballcoding 1xjl6d4 "Gridcast" Chrome extension post (2026-10-30, self-promo, 0 comments)
        Claims from 2016-2025: wind 15+ QB -10%, K -8%, D/ST +22%; rain QB/WR -12%; RBs dip slightly; TEs only care at 20+
        Extension = NWS forecast badge per rostered player. ff-weather already does this (game_weather(week), NWS)
    Our check: research/weather/position_effects.py, 2021-2025 REG, std scoring, player vs own leave-one-out season avg
        Conditions are nflverse game-time reports (observed), NOT pregame forecasts
        Wind 15+ (96 games): QB -15%, RB -11%, WR -12%, TE -17%, K -9%, D/ST +9% (no yardage tiers)
        Rain (55 games): QB -11%, RB -12%, WR -15%, TE -25%, K -2%
        Agrees on direction for QB/WR/K/D-ST. Disagrees: RBs drop about as much as WRs; TEs drop in 15-19 mph and rain
        20+ mph is only 20 games; CIs span ~30 pts. Snow 11 games: RB +27%, WR -24% (supports note above, tiny n)
    Does the market already price it? research/weather/totals_vs_line.py, actual total minus nflverse closing total
        Wind 15+: -2.8 pts (90% CI -4.7 to -0.8), 60% unders. Rain: -3.5 (-6.6 to -0.3), 69% unders. Indoors +1.5
        Hindsight bias: we picked games by weather that actually happened, which may be worse than the forecast the line priced
        Real test needs saved pregame forecasts; the ff-weather cache keeps them only 30 days, so start archiving to test this
- Divisonal games
    Better prepared opponents, often very close games or upsets
    Lower scoring, grind
- Bye week or short week
    More or less time to prepare
- Offensive line stats
    Injuries in the news
    New guards, etc.
- Referee crews
    Call home team vs away team at different rates
    Call more offensive holding, more defensive pass interference
- Player's past injury status
    Potentially can re-injure
- New offensive, defensive coordinators
    Have to reset all previous observations about the team when you get a new one
- Red Zone opportunity
    First reads (not necessarily targets)
- Catchable balls vs non-catchable
    Even if its 10 targets, they might have all been "throw away", vs dropping 10 passes
- Air Yards & aDOT (Average Depth of Target)
    A receiver with a high number of targets but low yardage might be a prime "buy-low" candidate if you see their air yards are also very high. It means the opportunity is there, but they've been unlucky (bad throws, drops, etc.). This suggests a breakout could be coming.
- Handcuffs with high upside
    Backup to a bell-cow RB
- League specifics: e.g. does everyone go 0RB, or RB heavy?
    Look at historical draft data for your league idk, figure it out
- Defenses perform against RBs "funnel"
    Idk how to measure this. I think certain RBs are better cutting inside, vs going outside. Idk how to distinguish that in data
    Defense: Yards Per Carry (YPC) Allowed by Direction
    Player: Run Direction Percentage or Run Direction Frequency
- Only stats from the end of the previous season, not the whole thing
    A player could have fallen off as the season progressed
    Take only the last 5 games or so, not the whole season
- Contract negotiations/no preseason
    Players take a while to ramp up with no preseason
- CB matchups
    If there's historical data for the CB matchups, could indicate they shut down the WR1
    Terry McLaurin lines up on the left side, was shut down by the CB that always lines up there too
    Hunter Henry was shut down by the Chargers CB
    DJ Turner (CIN) — idea, not a rule (2026-10-10)
        Parker Washington 1-10 on 3 tgts @CIN wk4 2026; Reddit film post says Turner had him most routes
        r/fantasyfootball "Is your WR1 going against the Bengals?" (1wzkjtw): only one 100-yd WR vs CIN since 2025
        Quick check, 2025 stats: 19 games by WRs averaging 6+ tgt/g, vs CIN 9.4 PPR vs 12.2 their own avg elsewhere
            12 of 19 below; can't tell which WR Turner actually covered (no charting data)
        Finding 26: WR/CB directional proxy is noise; a charted shadow CB is untested, one memorable game is availability bias
        To test properly: every defense's WR points-vs-own-average, see if CIN's gap holds year to year or is just a tail

- Consider Vegas odds estimated yards/touchdown, whatever your scoring system is. If its wrong
- Players don't have odds
- Where was the guy who did regression analysis on the dataset

Using the median (betting odds) is different than using the expected value (a better metric for fantasy). People who are highly injury prone like McCaffrey would also not work as well using betting odds yardage/TDs.

That being said, using betting odds as a proxy is pretty darn useful, even for players you think have large tails in their distribution if possible outcomes. 
"The problem with RBs is that you need to lines for receptions, yards, receiving TDs, rushing yards, and rushing TDs. There's probably only like 4-5 players that have lines out there for all five. Even TE is hard to get lines on, there's only about 6 guys that have all of the lines for yards, rec, and TDs."

OL injuries

Likely matchups in the game (CB vs TE for example, idk)

- I had a lot of stuff for this on the hard drive right, idk

- Can I do ELO rankings for all NFL players? Find their raw skills?

- Yards after contact, but only behind LOS, only when RB hit from behind the line of scrimmage

- Historical injured players -> air yard shares. When a player goes down, who takes their place

https://www.reddit.com/r/fantasyfootball/comments/1noe3cv/who_were_you_dead_wrong_about_that_the_experts/
