"""What Reddit is good for: reported facts about a player, one short line each.

Three seasons of backtests (research/reddit-backtest/) found one thing on Reddit
that price had not already absorbed: news about whether a player can play. So
this reads thread TITLES only and keeps the ones that report something:

    out      ruled out, on a list, suspended, a long absence
    hurt     injured, missed or limited in practice, questionable
    holdout  a contract dispute that keeps him off the field
    back     returned, activated, cleared
    moved    traded, cut, signed
    role     a named reporter or coach on his job (starter, No. 2, workload)

Arrests and charges are never reported: a rule that reads words cannot tell the
accused from the victim. The league's action (exempt list, suspension) is.

Everything else is dropped: opinions, questions, highlights, trades, rankings.
No comments are read, no votes, no model. Each line is written here from the
parsed facts, never copied, so it can be shown or saved; the title comes along
for checking and stays on this machine. A post nobody put a name to is marked
"no source named". Reddit is the pointer; the named reporter or club is the
evidence.

    python reports.py "Jordyn Tyson" "Tucker Kraft"        # live, last 7 days
    python reports.py --draft 150                          # saved corpus, by board price
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timezone
from urllib.parse import urlsplit

AVAILABILITY = ("out", "hurt", "holdout", "back")
MAX_LINES = 4            # per player
SAME_STORY = 3 * 86400   # one line for the same fact reported again within three days

# Not a report, whatever words it uses.
JUNK = re.compile(
    r"\[(?:highlights?|oc|film[^\]]*|hard knocks|pff|meme|video|game ?thread|post ?game[^\]]*)\]|\bhighlights?\b"
    r"|\bdays? (?:away|until)\b|\brankings?\b|\btiers?\b|\bprojections?\b|\bmock\b|\bADP\b|\bstart[ /]sit\b|\bsleepers?\b|\bbusts?\b"
    r"|\bwaiver wire\b|\bfantasy (?:football|outlook|impact|managers?)\b|\bq ?& ?a\b|\blive at\b|\bmegathread\b|\bgame thread\b|\bama\b"
    r"|\brate my\b|\bshould i\b|\bam i\b|\bwho (?:do|should|are|would)\b|\bwould you\b|\bdo you\b|\bwhat (?:do|are|is|would|round)\b"
    r"|\btrade (?:away|advice|help|value|for)\b|\bdrop \w+ for\b|\bhandcuff\b|\bpreseason week \d\b|\bfan club\b"
    r"|\brecap\b|\btakeaways\b|\bpower rank|\bmic'?d up\b|\bhappy birthday\b|\bdeep dive\b|\bbreak(?:ing|s)? (?:it )?down\b|\bfilm review\b|\bcard\b|\bjersey\b|\btop 100\b|\bworth (?:a|the|it)\b", re.I)
# A fan talking about himself. Not applied to "[Reporter] ..." or a club's "We have activated ...".
FIRST_PERSON = re.compile(r"\b(?:i|i'm|i’m|i've|i’ve|my|we|our|me)\b(?![^\"“]*[\"”])", re.I)
CLUB_VOICE = re.compile(r"\bwe(?: have|[’']ve) (?:activated|placed|signed|waived|released|traded|claimed)\b", re.I)
QUESTION = re.compile(r"\?\s*$|^(?:is|are|was|will|can|could|does|did|has|why|how|where|when|which|if)\b", re.I)

W = r"(?:a |an |about |at least |approximately |around |the next |up to |roughly )*"
SPAN = re.compile(rf"\b(?:miss(?:es|ing)?|out(?: for)?|sidelined(?: for)?)\s+({W}(?:\w+|\d+(?:[-–]| to )\d+)[ -](?:games?|weeks?|months?))\b", re.I)
SEASON = re.compile(r"\b(?:season[- ]ending|(?:out|miss\w*|lost|done)(?: for)? (?:the |all of the )?(?:rest of the |entire |whole |20\d\d )?season|torn (?:acl|achilles|patellar))\b", re.I)
BODY = (r"ankle|knee|hamstring|calf|groin|quad\w*|achilles|acl|mcl|meniscus|shoulder|hip|toe|foot|heel|back|neck|ribs?|chest|pec\w*|elbow|"
        r"wrist|hand|finger|thumb|concussion|oblique|abdom\w*|core muscle|illness|soft[- ]tissue|biceps?|triceps?|forearm|collarbone|leg|thigh|"
        r"appendi\w*|hernia|lisfranc|turf toe|tightness|stiffness|a[bd]ductor|lower[- ]body|upper[- ]body")

# In order: the first that matches the player's own part of the title wins.
KINDS = [
    ("out", "on injured reserve", r"\b(?:placed?|placing|moved?|moving|land\w*|going|headed|put)\b[^.]{0,40}\b(?:IR|injured reserve)\b|\b(?:to|on) (?:the )?(?:season-ending )?(?:IR|injured reserve)\b"),
    ("back", "off the injured list", r"\b(?:activat\w+|off|removed|passed|comes? off|came off)\b[^.]{0,70}\b(?:PUP|NFI|IR|injured reserve|physically unable|non-football|exempt)\b|\bpassed (?:his |a )?physical\b"),
    ("out", "on the PUP or NFI list", r"\b(?:PUP|physically unable to perform|NFI|non-football (?:injury|illness))\b"),
    ("out", "on the commissioner's exempt list", r"\bexempt list\b"),
    ("out", "possible suspension", r"\b(?:potential|possible|facing|could|may)\b[^.]{0,40}\bsuspen\w+"),
    ("out", "suspended", r"\bsuspend\w+|\bsuspension\b"),
    ("holdout", "contract dispute", r"(?<!not )(?<!n't )(?<!n’t )\b(?:holding|held) (?:out|in)\b(?! of)|\bhold[- ]?(?:out|in)\b|\bcontract (?:dispute|standoff)\b"),
    # Before "expected to play", or the "not" is lost and the line says the opposite.
    ("out", "not expected to play", r"(?:\bnot|\bnever|n[’']?t|\bun(?:likely|able)|\bno longer|\bdoubtful)\b(?:[^.]{0,12}\b(?:expected|likely|set|on track|cleared|ready))?\s+to (?:play|return|suit up|go|be (?:ready|available|active))\b"
             r"|\bnot (?:yet |been |yet been )?cleared\b|\b(?:won[’']?t|will not) return\b"),
    ("back", "expected to play", r"\b(?:expected|likely|set|on track|good|cleared) to (?:play|return|practice|go)\b|\bwill (?:play|return)\b|\b(?:should|going to|will) be (?:all good|fine|ready|ok(?:ay)?)\b|\boptimistic\b[^.]{0,40}\b(?:play|ready|week 1)\b|\bnot expected to (?:miss|be out)\b|\bavoid\w*\b[^.]{0,30}\b(?:injury|serious|major|tear)\b"),
    ("back", "trending toward playing", r"\btrending in the right direction\b|\bprogressing (?:really |very )?well\b"),
    ("out", "expected to miss time", r"\bexpected to miss\b|\bwill miss\b(?! practice)|\bto miss (?:time|the|week|at least|\w+ (?:games?|weeks?))\b"),
    ("hurt", "on a snap count", r"\b(?:snap|pitch) count\b"),
    ("hurt", "rehabbing", r"\brehabbing\b|\brehabilitat\w+"),
    ("out", "not expected to play", r"\b(?:ruled? out|not (?:expected|likely) to play|unlikely to play|won[’']?t play|will not play|(?:is|are|listed as|officially) (?:inactive|out)\b(?! (?:at|of|here|there|on))|inactives?\b|still out|out (?:to start|indefinitely|for week|week|vs|against|today|tonight|sunday|monday|thursday)|sidelined)\b|\bout for (?:the|week|at least|several|\d|multiple)\b"),
    ("back", "back at practice", r"\breturn\w* to (?:full |the )?(?:practic\w*(?! squad)|field|action)\b|\bback (?:at|in|on|to) (?:full |the |team )?(?:practic\w*(?! squad)|field|drills)\b|\bfull (?:practice|participant|participation|go)\b|\bactivated\b|\bcleared\b|\bpractic\w+ (?:in full|fully)\b|\bfully participat\w+\b"),
    ("hurt", "left practice or a game injured", r"\bleft (?:practice|the game|the field|early)\b|\bleaving\b[^.]{0,20}\bpractice\b|\bexit\w*\b[^.]{0,30}\b(?:practice|game|injury)\b|\bcarted\b|\blimp\w*\b|\bhobbl\w*\b|\bhelped off\b|\bmedical tent\b|\bto the locker room\b"),
    ("hurt", "missed practice", r"\bDNP\b|\b(?:not|didn[’']?t|did not|isn[’']?t|won[’']?t|yet to|hasn[’']?t|missed|misses|missing|sits? out|absent from|held out of)\b[^.]{0,35}\bpractic\w*\b|\boff to the side\b|\bon the side\b"),
    ("hurt", "limited in practice", r"\blimited\b(?! (?:to|upside|edition|role|success|run))"),
    ("hurt", "questionable", r"\bquestionable\b|\bdoubtful\b|\bgame[- ]time decision\b|\bday[- ](?:to|by)[- ]day\b|\bweek[- ](?:to|by)[- ]week\b|\bunclear\b[^.]{0,30}\bplay\b"),
    ("hurt", "injured", r"\binjur(?:y|ed)\b|\bsurgery\b|\bsprain\w*|\bstrain\w*|\bfractur\w*|\bbroken\b|\btorn\b|\btear\b|\bgot hurt\b|\bpulled (?:his|a)\b|\bconcussion\b|\bMRI\b|\bsetback\b|\bdealing with\b"),
    ("moved", "traded", r"\btrad(?:e[ds]?|ing)\b|\bacquir\w+\b|\bsending\b|\bsent to\b"),
    ("moved", "released or waived", r"\b(?:releas(?:e[ds]?|ing)|waiv(?:e[ds]?|ing)|cut(?:ting|s)?|parting ways)\b(?![- ]?(?:block|day|down|list|candidates?))"),
    ("moved", "signed or claimed", r"\bclaim\w+\b|\b(?:sign(?:s|ed|ing)?|agree[ds]?)\b(?=.{0,140}\b(?:with|to|by)\b)(?![^.]*\bextension\b)|\bexpected to sign\b"),
    ("role", "named the starter", r"\b(?:named|will be|is|as|remain\w*|announced?\w*)\b[^.]{0,25}\b(?:start(?:er|ing (?:QB|quarterback|RB|running back|receiver|tight end)))\b|\bwill start\b|\bno competition\b"),
    # The job is quoted, two or three words, because "workload" alone says nothing.
    ("role", "", r"\bNo\. ?\d (?:receiver|WR|wideout|quarterback|QB|running back|RB|back|tight end|TE)\b|\b(?:QB|RB|TE|WR) ?[1-4]\b|\b(?:third|second)[- ]string\b"
                 r"|\broster bubble\b|\bheavy (?:dose|workload)\b|\bnormal heavy workload\b|\blead back\b|\bbell[- ]?cow\b|\btimeshare\b|\bcommittee\b|\bexpanded role\b"),
]
KINDS = [(k, what, re.compile(p, re.I)) for k, what, p in KINDS]
# "is not likely", "if he is hurt": the words are there, the fact is not.
NOT_SO = re.compile(r"\b(?:not likely to happen|not (?:serious|expected to be (?:serious|long))|would (?:be|have)|rumou?r|speculation|could be cut|danger of|whether|asked (?:if|about)|on if|eligib\w+|injury update|var(?:y|ies)\b|considered retirement|(?:his |a )rookie (?:year|season)|last (?:season|year)|if (?:he|someone|they|cut|healthy|\w+ (?:is|gets|goes|misses)))\b", re.I)

BRACKET = re.compile(r"^\s*[\[(]([^\])]{3,40})[\])]")
_NAME = r"[A-Z][\w’'-]+(?:\.[\w-]+)*"
PER = re.compile(rf"\b(?:[Pp]er|[Vv]ia|[Aa]ccording to)\s+(?:NFL [Ii]nsider\s+)?(@[\w.-]+|(?:{_NAME}\s+){{0,2}}{_NAME})")
LEAD = re.compile(r"^((?:[A-Z][\w.’'-]+\s){0,2}[A-Z][\w.’'-]+)\s?:\s")
COACH = re.compile(r"\b((?:HC|OC|DC|GM|Coach|Head coach)\s+[A-Z][\w.’'-]+(?:\s[A-Z][\w’'-]+)?)")
TEAM = re.compile(r"\b(?:" + "|".join("cardinals falcons ravens bills panthers bears bengals browns cowboys broncos lions packers texans colts "
                                       "jaguars jags chiefs raiders chargers rams dolphins vikings patriots pats saints giants jets eagles steelers "
                                       "49ers niners seahawks buccaneers bucs titans commanders".split()) + r")\b", re.I)
SOFT_SOURCE = {"source", "sources", "team", "report", "reports", "breaking", "update", "official", "multiple", "news", "nfl"}
SOCIAL = {"reddit.com", "www.reddit.com", "old.reddit.com", "redd.it", "i.redd.it", "v.redd.it", "youtube.com", "www.youtube.com", "youtu.be"}
SENTENCE = re.compile(r"(?<![A-Z])(?<!Jr)(?<!Sr)(?<!No)(?<!vs)[.;!](?=\s)|\s\|\s|\n")
SPLIT = re.compile(r"(?<![A-Z])(?<!Jr)(?<!Sr)(?<!No)(?<!vs)[.;!](?=\s)|\s\|\s|\n|\s[—–-]+>?\s|,? (?:but|while|and|as|with|after)\s|,\s")


def source_of(title: str, url: str = "", names_in=None) -> str:
    """Who reported it, as the title names him; else the linked site; else ''."""
    t = " ".join(title.split())
    m = BRACKET.search(t)
    if m and m.group(1).lower() not in SOFT_SOURCE and not JUNK.search(m.group(0)):
        return m.group(1).strip().lstrip("@")
    for rx in (PER, LEAD):
        m = rx.search(t)
        if m:
            who = re.sub(r"[.,:]+$|[’']s$", "", m.group(1)).strip().lstrip("@").removesuffix(".bsky.social")
            if (who and who.lower() not in SOFT_SOURCE and not JUNK.search(f"[{who}]")
                    and not re.search(r"\binjury\b|\bupdate\b", who, re.I) and not (names_in and names_in(who))):
                return who
    m = COACH.search(t)
    if m:
        return m.group(1)
    host = (urlsplit(url or "").hostname or "").lower()
    if host and host not in SOCIAL and "redd" not in host:
        path = urlsplit(url).path
        handle = re.match(r"/(?:profile/)?@?([\w.-]+)", path)
        if host in {"bsky.app", "x.com", "twitter.com"} and handle:
            return handle.group(1).removesuffix(".bsky.social")
        return host.removeprefix("www.")
    return ""


def _kind(text: str):
    if NOT_SO.search(text):
        return None
    for kind, what, rx in KINDS:
        m = rx.search(text)
        if m:
            return kind, what or m.group(0).strip()
    return None


# August: "won't play Friday" is a preseason rest day, not news.
PRESEASON_REST = re.compile(r"\b(?:monday|thursday|friday|saturday|sunday|tonight|today|tomorrow|preseason|this game|unis)\b", re.I)
# "X will back up Mayfield": the report is about X.
OBJECT = r"(?:back ?up|behind|opposite|ahead of|over|replac\w+|like|to|from)\s+(?:QB|RB|WR|TE|the|starter)?\s*"


def _surname(name: str) -> str:
    return re.sub(r"\s+(?:Jr\.?|Sr\.?|I{2,3}|IV)$", "", name).split()[-1]


def _own_part(title: str, name: str, others, names_in):
    """The stretch of the title that is about this player: his own segment, and
    in a list ("A (calf), B (heel) and C returned") the first later one with a fact."""
    if others:                                        # a fact in one sentence is not borrowed by another
        title = next((s for s in SENTENCE.split(title) if name in names_in(s)), title)
    parts, last = [], 0
    for m in SPLIT.finditer(title):
        parts.append(title[last:m.start()])
        last = m.end()
    parts = [p for p in (*parts, title[last:]) if p.strip()]
    at = next((i for i, p in enumerate(parts) if name in names_in(p)), None)
    if at is None or not others:
        return title
    if _kind(parts[at]):
        return parts[at]
    # Only a bare list item borrows the next fact: "Downs (calf), Pierce (heel) and
    # Warren returned", never "Washington took most carries after Jeanty left".
    if re.search(r"[A-Za-z]{2,}", re.sub(r"\([^)]*\)", "", parts[at].partition(_surname(name))[2]).replace("Jr", "").replace("III", "")):
        return parts[at]
    seen = parts[at]
    for p in parts[at + 1:]:
        seen += ", " + p
        if _kind(p):
            return seen
    return parts[at]


def parse(post: dict, names_in) -> list[dict]:
    """The reported facts in one post title: one dict per player, often none.
    `names_in(text)` returns the confidently resolved player names in a text."""
    title = " ".join((post.get("title") or "").split())
    fan = FIRST_PERSON.search(title) and not (BRACKET.match(title) or CLUB_VOICE.search(title))
    if fan or JUNK.search(title) or QUESTION.search(title) or "highlight" in (post.get("flair") or "").lower():
        return []
    names = names_in(BRACKET.sub("", title))
    if not names or len(names) > 6:
        return []
    speaker = LEAD.match(BRACKET.sub("", title).strip())  # "Schultz: Diggs to sign" is by a Schultz, not about one
    if speaker and " " not in speaker.group(1):
        names = {n for n in names if _surname(n).lower() != speaker.group(1).lower()}
    who, out = source_of(title, post.get("url") or post.get("source_url") or "", names_in), []
    for name in names:
        part = _own_part(BRACKET.sub("", title), name, set(names) - {name}, names_in)
        hit = _kind(part)
        if not hit:
            continue
        kind, what = hit
        if kind == "role" and (not who or re.search(OBJECT + r"(?:[A-Z][\w’'.-]+\s)?" + re.escape(_surname(name)), part)):
            continue                                  # a fan's opinion of his job, or another man's job
        if kind == "moved" and re.search(r"\bextension\b|\brestructur\w+|\barrest\w*|\bcourt\b|\bjail\b", title, re.I):
            continue                                  # paid, or released from custody: not moved
        if kind == "moved" and not (who or TEAM.search(title)):
            continue                                  # somebody's fantasy trade
        body = detail = ""
        if kind in AVAILABILITY:
            surname = re.escape(_surname(name))
            own = re.search(rf"{surname}[^(]{{0,8}}\(([^)]{{3,25}})\)", part, re.I)
            # "running back", "on the other hand": those two count only in "(back)".
            found = [b.lower() for b in re.findall(rf"\b({BODY})\b", own.group(1) if own else part, re.I)]
            body = next((b for b in found if own or b not in {"back", "hand"}), "")
            if kind in ("out", "hurt"):
                span = SPAN.search(title) if len(names) == 1 else SPAN.search(part)
                if SEASON.search(part):
                    kind, detail = "out", "season-ending"
                elif span:
                    kind, detail = "out", re.sub(r"\s+", " ", span.group(1)).lower()
            if (what in ("not expected to play", "expected to miss time") and PRESEASON_REST.search(title)
                    and detail in ("", "this game")
                    and datetime.fromtimestamp(post["created_utc"], timezone.utc).month == 8):
                continue
        out.append({"player": name, "kind": kind, "what": what, "body": body, "detail": detail, "source": who,
                    "ts": post["created_utc"], "id": post["id"], "title": title,
                    "url": post.get("url") or post.get("source_url") or ""})
    return out


def line(r: dict) -> str:
    """One report in our own words: '2026-08-26 OUT: injured (acl), season-ending. Adam Schefter'."""
    day = datetime.fromtimestamp(r["ts"], timezone.utc).strftime("%Y-%m-%d")
    text = r["what"] + (f" ({r['body']})" if r["body"] else "") + (f", {r['detail']}" if r["detail"] else "")
    return f"{day} {r['kind'].upper()}: {text}. " + (r["source"] or "no source named")


def merge(reports: list[dict]) -> dict[str, list[dict]]:
    """{player: newest first}, one entry per story: the same fact within three
    days keeps the copy that says most (a named source, a length, a body part)."""
    by = defaultdict(list)
    says = lambda r: (bool(r["source"]), bool(r["detail"]), bool(r["body"]))  # noqa: E731
    for r in sorted(reports, key=lambda r: r["ts"]):
        for i, old in enumerate(by[r["player"]]):
            if old["kind"] == r["kind"] and (old["what"] == r["what"] or r["kind"] in ("out", "moved")) \
                    and r["ts"] - old["ts"] <= SAME_STORY:
                if says(r) > says(old):
                    by[r["player"]][i] = r
                break
        else:
            by[r["player"]].append(r)
    return {p: sorted(rs, key=lambda r: -r["ts"]) for p, rs in by.items()}


def render(merged: dict, players, limit: int = MAX_LINES, titles: bool = False) -> str:
    """Per player: can he play (the newest availability report) first, then the
    rest. A player with nothing gets one line saying so."""
    out, quiet = [], []
    for name in players:
        rs = merged.get(name) or []
        if not rs:
            quiet.append(name)
            continue
        first = next((r for r in rs if r["kind"] in AVAILABILITY), None)
        rs = ([first] if first else []) + [r for r in rs if r is not first]
        out.append(name)
        for r in rs[:limit]:
            out.append("  " + line(r) + (f"  [{r['id']}] {r['title'][:160]}" if titles else ""))
    if quiet:
        out.append("No report found (not the same as healthy): " + ", ".join(quiet))
    return "\n".join(out)


def draft_sheet(merged: dict, players) -> str:
    """Draft day. Who cannot play, in full; one line for anybody else reported on.

    The split is measured (research/reddit-backtest/scripts/09_reports_check.py):
    in 2026 the "out" players missed 3.25 of the first 4 games, the "hurt" and
    "back" ones no more than players nobody reported on."""
    now = {n: next((r for r in merged.get(n, []) if r["kind"] in AVAILABILITY), None) for n in players}
    stop = [n for n in players if now[n] and now[n]["kind"] in ("out", "holdout")]
    rest = [n for n in players if n not in stop and merged.get(n)]
    out = ["CANNOT PLAY, OR MAY NOT (check the club before you pick him)"]
    out += [f"  {n}: {line(now[n])}" for n in stop] or ["  nobody reported"]
    out += ["", "ALSO REPORTED (hurt and back did not predict missed games)"]
    out += [f"  {n}: {line(now[n] or merged[n][0])}" for n in rest] or ["  nothing"]
    quiet = len(players) - len(stop) - len(rest)
    return "\n".join([*out, "", f"No report found on the other {quiet}. That is not the same as healthy."])


def main() -> int:
    import argparse
    import mcp_server as S
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("players", nargs="*")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--draft", type=int, metavar="N", help="the first N players on the board, from the saved corpus")
    ap.add_argument("--until", help="YYYY-MM-DD: ignore anything later (corpus only)")
    ap.add_argument("--titles", action="store_true", help="show the original titles (local check only)")
    a = ap.parse_args()
    if not a.draft:
        print(S.player_reports(a.players, a.days))
        return 0
    end = datetime.fromisoformat(a.until).replace(tzinfo=timezone.utc).timestamp() if a.until else float("inf")
    found = [r for p in S._read_jsonl(S.POSTS) if p["created_utc"] < end for r in parse(p, S._title_names)]
    board = [p.player_name for p in sorted(S.pool()[0], key=lambda p: p.player_adp)[:a.draft]]
    print(render(merge(found), board, titles=True) if a.titles else draft_sheet(merge(found), board))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
