"""Rule-based stance: fixed phrase lists, frozen before outcomes. (up-down)/(up+down+2)."""
import re
UP = r"""undervalued|under[- ]?drafted|under-?rated|\bvalue\b|\bsteal\b|\bsleeper|break(?:ing)?[- ]?out|\bupside\b|league[- ]winn|target(?:ing)? (?:him|player)|
\bbuy\b|love (?:him|player)|bullish|smash|too (?:low|cheap)|discount|bargain|lead back|bell[- ]?cow|workhorse|three[- ]down|every[- ]down|clear (?:wr|rb|te|qb)?n?\b ?(?:one|starter|alpha)|
\balpha\b|locked[- ]in|named (?:the )?starter|won the job|first[- ]team|vacated|expanded role|more (?:work|volume|touches|targets)|healthy|ceiling|elite|impress|standout|stood out|sleep(?:ing)? on|jump|leap|
goal[- ]line (?:back|work|role)|worth (?:a|the) (?:flier|pick|shot|price)|in on|draft him|like him""".replace("\n", "")
DOWN = r"""overvalued|over[- ]?drafted|over-?rated|\bbust\b|\bfade|avoid|stay(?:ing)? away|too (?:high|early|rich|expensive|steep)|not worth|\bpass on\b|\bsell\b|bearish|
concern|worr|\brisk|injur|hamstring|surgery|\bacl\b|achilles|suspen|holdout|hold[- ]out|hold[- ]in|limited|committee|time ?share|\bsplit\b|crowded|competition|behind (?:other|player)|backup|bench|
regress|declin|washed|\bage\b|\bold\b|cliff|bad (?:offense|team|line|qb)|terrible|awful|\bcapped?\b|\bcaps?\b|\bfloor is low|low floor|volatil|inconsisten|uncertain|unclear|nothing to bank|redraft-irrelevant|undraftable|
\bcut\b|lost (?:the|his) (?:job|role)|reduced|\bmiss(?:ed|es|ing)? (?:n |some |time|games)|not (?:draft|touch)ing|scared""".replace("\n", "")
U, D = re.compile(UP, re.I), re.compile(DOWN, re.I)
def score(text):
    u, d = len(U.findall(text)), len(D.findall(text))
    return (u - d) / (u + d + 2)
