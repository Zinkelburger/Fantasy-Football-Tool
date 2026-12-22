#!/usr/bin/env python3
"""Short, sourced player briefs for the draft tool. No model, no projections,
no verdicts: the same feeds give the same bytes.

    .venv-league-sim/bin/python engine/player_briefs.py                  # draft morning: fetch, then build (2 min)
    .venv-league-sim/bin/python engine/player_briefs.py --no-fetch       # build from the feeds fetched last
    .venv-league-sim/bin/python engine/player_briefs.py news             # save today's news; daily in August
    ... --asof 2026-09-05 --board webapp/fixtures/board_2026_std.json    # a replay

Writes data/briefs/briefs_<season>.json (webapp/build_data.py bundles it; the
format is in data/briefs/README.md). The season is the draft board's
(data/ranks/SOURCES.json). The as-of day is today, and never later than the
draft date in data/draft_league.json when that is this season's.

A brief is one line of at most MAX_WORDS words (status, last year's role, what
changed, the room, the open question) plus the dated facts behind it, and
`why`: the same facts as a short paragraph on how he came to his job. A field
with no source is left out and listed in `missing`; nothing is guessed. What
depends on the pick is not in the text: the page works it out when it draws
the card.
"""
import argparse
import collections
import copy
import datetime
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import brief_feeds as feeds  # noqa: E402
import draft_board as db  # noqa: E402

REPO = feeds.REPO
TEAMS = set(feeds.NICK.values())
SCHEMA = "player-briefs/1"
OUT_TEMPLATE = "data/briefs/briefs_{season}.json"
FORMATS = {"std": "STD", "half": "0.5PPR", "ppr": "PPR"}
MAX_WORDS = 40
WHY_WORDS = 75
TOOK = 0.10                 # a departed teammate with this share of the work explains the opening
SEASON_START = "07-01"      # older club moves are last season's business
ROSTER_LAG = 3              # days the league's roster may trail a club's own log
CLOSE = 30                  # picks: a teammate priced this near shares the job
OUT = {"ir": "on injured reserve", "pup": "on the PUP list", "nfi": "on the non-football injury list",
       "waived-injured": "waived injured", "exempt": "on the commissioner's exempt list",
       "suspended": "suspended", "settlement": "released with an injury settlement", "released": "released"}
GONE = {"settlement", "released"}
BACK = {"active", "activated", "signed", "re-signed", "claimed", "traded"}
SHORT = {"on the commissioner's exempt list": "exempt list", "on injured reserve": "IR", "on the PUP list": "PUP",
         "on the non-football injury list": "NFI", "waived injured": "waived injured",
         "released with an injury settlement": "released"}
MONTH = ("", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def pct(x):
    return f"{round(100 * x)}%"


def md(iso):
    return f"{MONTH[int(iso[5:7])]} {int(iso[8:10])}"


def last(name):
    return re.sub(r"\s+(?:Jr\.?|Sr\.?|II|III|IV|V)$", "", name).split(" ", 1)[-1]


def listing(items):
    return " and ".join(filter(None, [", ".join(items[:-1]), items[-1]])) if items else ""


def words(text):
    return len(text.split())


def _days(a, b):
    return (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days


def standing(p, facts):
    """(list he is on or None, confirmed). The latest dated event in his
    club's log and the reviewed entries decides. A PUP or NFI entry from before
    the cut to 53 is the camp list, which ends that day. The league's roster
    of the as-of day is the last word, except on moves it may not show yet.

    A club log is not confirmed by itself when that club's page failed or
    skips the cut to 53, or once a waived-injured player has had his day on
    waivers: a later release or reversion would not be seen (Jerome Ford and
    Trey Benson, 2026). News never puts a player on a list."""
    start, cutdown, asof, cur = f"{facts['season']}-{SEASON_START}", facts["cutdown"], facts["asof"], None
    events = [(e["date"], 0, e["kind"], e["team"], e["url"], "club log") for e in p["moves"]]
    events += [(r["date"], 1, r["status"], p["team"], r["url"], r["src"]) for r in p["reviewed"] if r.get("status")]
    for date, _, kind, team, url, source in sorted(events, key=lambda e: e[:2]):
        if date < start:
            continue
        if kind in ("pup", "nfi") and cutdown and date < cutdown:
            continue
        if kind in GONE and team != p["team"]:
            continue                    # an old club let him go; the board has the new one
        if kind in OUT:
            cur = {"kind": kind, "team": team, "text": OUT[kind], "date": date, "url": url, "source": source}
        elif kind in BACK:
            cur = None
    entry = p.get("list")
    now = entry["kind"] if entry else "off" if not cur else ""       # "" = he is on no roster we can read
    roster = {"text": OUT[now], "date": entry["date"], "url": entry["url"], "source": "NFL roster via nflverse"} if now in OUT else None
    if not cur:
        fresh = any(kind in BACK and _days(d, asof) <= ROSTER_LAG for d, _, kind, *_ in events)
        return (roster, True) if roster and not fresh else (None, True)
    settled = _days(cur["date"], asof) > ROSTER_LAG
    if cur["kind"] not in GONE and (settled or cur["kind"] == "waived-injured"):
        if roster and now != cur["kind"]:
            return roster, True
        if now == "off" and settled:
            return cur, False
    if cur["source"] == "club log":
        club = (facts.get("sources") or {}).get("club") or {}
        whole = not {cur["team"], p["team"]} & set(club.get("failed", []) + club.get("partial", []))
        lapsed = cur["kind"] == "waived-injured" and _days(cur["date"], asof) > 1
        if lapsed or not (whole or now is None or now == cur["kind"]):
            return cur, False
    return cur, True


def status(p, facts):
    """{text, date, url, source} of the list he is confirmed to be on, else None."""
    cur, sure = standing(p, facts)
    return cur if sure else None


def role(p, prev):
    u = p["last"]
    if not u:
        r = p["rookie"]
        return f"Rookie, pick {r}." if r else ""
    g = f"in {u['games']} games" if u["games"] != 1 else "in 1 game"
    if p["pos"] == "QB":
        return f"{prev}: {pct(u['att'])} of {u['teams'][-1]} passes when active, {u['carries'] / u['games']:.1f} carries a game, {g}."
    if p["pos"] == "RB":
        gl = f", {u['gl']} of {u['glTeam']} carries inside the 5" if u["gl"] >= 3 else ""
        return f"{prev}: {pct(u['car'])} of {u['teams'][-1]} carries, {pct(u['tgt'])} of targets{gl}, {g}."
    snap = f"{pct(u['snap'])} of snaps, " if u["snap"] is not None else ""
    return f"{prev}: {snap}{pct(u['tgt'])} of {u['teams'][-1]} targets {g}."


def arrival(p):
    """The club's own dated entry for how he joined his team, if it is there."""
    return next((e for e in reversed(p["moves"]) if e["team"] == p["team"] and e["kind"] in ("signed", "traded", "claimed")), None)


def changes(p, t, season):
    """[(short text, long text, source key, date, url)], most relevant first."""
    out, u = [], p["last"]
    if u and u["teams"][-1] != p["team"] and p["team"] in TEAMS:
        a = arrival(p)
        old, new, day = u["teams"][-1], p["team"], md(a["date"]) if a else ""
        moved = {"signed": f"Left {old} and signed with {new} on {day}.", "traded": f"Traded from {old} to {new} on {day}.",
                 "claimed": f"Claimed by {new} on {day}, after {season - 1} with {old}."}[a["kind"]] if a else f"Moved from {old} to {new}."
        out.append((f"New team ({u['teams'][-1]} to {p['team']}).",
                    moved,
                    "club" if a else "depth", a["date"] if a else None, a["url"] if a else None))
    col = "carries" if p["pos"] == "RB" else "targets"
    gone = [x for x in t["left"][col] if x["name"] != (u or {}).get("name") and p["pos"] != "QB" and (p["pos"] != "TE" or x["pos"] in ("TE", "WR"))]
    if gone and sum(x["share"] for x in gone) >= 0.10:
        tot = pct(sum(x["share"] for x in gone))
        two = [last(x["name"]) for x in gone[:2]]
        who = f"{', '.join(two)} and {len(gone) - 2} more" if len(gone) > 2 else " and ".join(two)
        out.append((f"{who} left {tot} of {col}.", departed(gone, tot, col, p["team"], season - 1), "usage+depth", None, None))
    if t["qb"] and t["qbPrev"] and t.get("qbNew") and p["pos"] != "QB":
        out.append((f"New QB {last(t['qb'])}.", f"{t['qb']} is the quarterback now; it was {t['qbPrev']} in {season - 1}.", "depth", None, None))
    oc, call = t["oc"] or {}, t.get("caller") or {}
    new_caller = call.get("back") is not None
    if new_caller:
        both = "coach" if call["name"] == t["hc"] != t["hcPrev"] else "play-caller"
        out.append((f"New {both} {last(call['name'])}.", caller_fact(p, call, season), "callers", None, None))
    if t["hc"] and t["hcPrev"] and t["hc"] != t["hcPrev"]:
        out.append(("" if new_caller else f"New coach {last(t['hc'])}.", f"{t['hc']} replaced {t['hcPrev']} as head coach" +
                    (f", with {oc['name']} as the new offensive coordinator." if oc.get("since") == season else "."), "hc", None, None))
    elif oc.get("since") == season and t["ocPrev"] and oc["name"] != t["ocPrev"]:
        # A new coordinator under the man who still calls the plays changes little: Chicago, 2026.
        same = call.get("name") if call and not new_caller else None
        out.append(("" if call else f"New OC {last(oc['name'])}.", f"{oc['name']} replaced {t['ocPrev']} as offensive coordinator" +
                    (f"; {same} still calls the plays." if same and same != oc["name"] else "."), "oc", None, None))
    return out


def backs(c):
    """What running backs got in a play-caller's earlier games, beside the
    league in the same seasons. A record, not a forecast."""
    return f"running backs got {pct(c['tgt'])} of targets (league {pct(c['tgtLg'])}) and {c['car']:.0f} carries a game (league {c['carLg']:.0f})"


def years(c):
    return f"{listing(c['teams'])}, {c['first']}" + (f"-{c['last'] % 100:02d}" if c["last"] != c["first"] else "")


def caller_fact(p, call, season):
    """Who calls the plays now, who did, and his record with running backs."""
    was = listing([n + (f" ({g} games)" if len(call["prev"]) > 1 else "") for n, g in call["prev"][:3]])
    head, c = f"{call['name']} calls the plays now; in {season - 1} it was {was}.", call["back"]
    if not c:
        return f"{head} No recent record elsewhere: under {feeds.CALLER_GAMES} games as play-caller since {season - feeds.CALLER_YEARS}."
    if p["pos"] != "RB":
        return f"{head} Before: {years(c)}, {c['games']} games."
    return f"{head} In his {c['games']} games before ({years(c)}) {backs(c)}."


def finish(p, facts):
    """Where he ended last season at his position, in the league's scoring."""
    u = p["last"]
    if not u or u["pts"] <= 0 or not u.get("finish"):
        return ""
    return f"{u['pos']}{u['finish']} in {facts['scoring']} scoring in {facts['season'] - 1}: {u['pts']:.0f} points in {u['games']} game{'s' if u['games'] != 1 else ''}, {u['pts'] / u['games']:.1f} a game."


def why(p, facts, st, unsure):
    """The brief as a paragraph, in the order of the owner's 2024 notes: can he
    play, whose job it is and who left it, where he came from, what he did, who
    calls the plays, who throws. Only what facts already hold; the
    last sentences go first when it is over WHY_WORDS."""
    season, t, u = facts["season"], facts["teams"].get(p["team"]) or NO_TEAM, p["last"]
    out = []
    if st:
        out.append(f"{st['text'][0].upper()}{st['text'][1:]} since {md(st['date'])}.")
    elif unsure:
        out.append(f"Not confirmed: {unsure['text']} ({md(unsure['date'])}).")
    elif nowhere(p, facts["asof"]):
        out.append(nowhere(p, facts["sources"]["depth"]["asof"]))
    col = "carries" if p["pos"] == "RB" else "targets"
    gone = [x for x in t["left"][col] if p["pos"] != "QB" and x["share"] >= TOOK and x["name"] != (u or {}).get("name")
            and (p["pos"] != "TE" or x["pos"] == "TE")]
    if p["slot"]:
        a, b = room(p)
        job = f"{p['team']}'s {p['pos']}{p['slot']} on the depth chart"
        if a:
            job += f", behind {tag(a)}"
        elif b:
            job += f"; next is {tag(b)}"
        else:
            job += "; nobody behind him has a price"
        out.append(job + ".")
        if gone:
            each = [f"{x['name']} ({pct(x['share'])} of {col}{', now ' + x['now'] if x['now'] else ''})" for x in gone[:2]]
            out.append(f"Left since last season: {listing(each)}.")
    if u and u["teams"][-1] != p["team"] and p["team"] in TEAMS:
        a = arrival(p)
        how = {"signed": "signed", "traded": "traded", "claimed": "claimed"}[a["kind"]] if a else "moved"
        out.append(f"New to the team: {how}" + (f" {md(a['date'])}, was with {u['teams'][-1]}." if a else f" from {u['teams'][-1]}."))
    if u:
        out.append(finish(p, facts))
    elif p["rookie"]:
        out.append(f"Rookie, pick {p['rookie']} overall.")
    call = t.get("caller") or {}
    if call.get("back") is not None:
        c = call["back"]
        out.append(f"New play-caller {call['name']}" + (", no recent record as one elsewhere." if not c else f" ({years(c)})." if p["pos"] != "RB" else f": in his games for {years(c)}, {backs(c)}."))
    elif not call and t["hc"] and t["hcPrev"] and t["hc"] != t["hcPrev"]:
        out.append(f"New head coach {t['hc']}.")
    if t["qb"] and t["qbPrev"] and t.get("qbNew") and p["pos"] != "QB":
        out.append(f"New quarterback {t['qb']}.")
    out = [x for x in out if x]
    while words(" ".join(out)) > WHY_WORDS and len(out) > 1:
        out.pop()
    return " ".join(out)


def departed(gone, total, col, team, prev):
    """Who left and what he had, in a sentence."""
    if len(gone) == 1:
        x = gone[0]
        where = f"{x['name']} left for {x['now']}" if x["now"] else f"{x['name']} is no longer with {team}"
        return f"{where}; he had {pct(x['share'])} of {team} {col} in {prev}."
    each = [f"{x['name']} {pct(x['share'])}{', now with ' + x['now'] if x['now'] else ''}" for x in gone[:4]]
    more = f"; and {len(gone) - 4} more" if len(gone) > 4 else ""
    return f"{len(gone)} players who left had {total} of {team} {col} in {prev}: {'; '.join(each)}{more}."


def tag(r):
    """A teammate with his price and, when he is out, the list he is on."""
    note = ", " + r["out"] if r.get("out") else ""
    return f"{last(r['name'])} (pick {round(r['price'])}{note})" if r["price"] else f"{last(r['name'])} (no price{note})"


def room(p):
    """(ahead, next): the teammate directly ahead on the depth chart and the
    best-priced one behind it."""
    if not p["slot"]:
        return None, None
    ahead = [r for r in p["room"] if r["slot"] < p["slot"]]
    behind = sorted((r for r in p["room"] if r["slot"] > p["slot"] and r["price"]), key=lambda r: r["price"])
    return (max(ahead, key=lambda r: r["slot"]) if ahead else None), (behind[0] if behind else None)


def room_fact(p):
    """The whole room on the depth chart, in a sentence."""
    ahead = listing([tag(r) for r in p["room"] if r["slot"] < p["slot"]])
    behind = listing([tag(r) for r in p["room"] if r["slot"] > p["slot"]])
    return f"Listed {p['pos']}{p['slot']}" + (f", behind {ahead}" if ahead else "") + \
        (f"{' and' if ahead else ','} ahead of {behind}" if behind else "") + "."


def nowhere(p, asof):
    """For a player with a price whom no depth chart lists."""
    if p["listed"]:
        return ""
    return f"No team and on no depth chart ({md(asof)})." if p["team"] not in TEAMS else f"On no depth chart ({md(asof)})."


def room_text(p):
    a, b = room(p)
    slot = f"{p['pos']}{p['slot']}" if p["slot"] else None
    if not slot:
        return ""
    if a and (p["pos"] != "WR" or p["slot"] > 2):
        return f"Listed {slot} behind {tag(a)}."
    return f"Listed {slot}; next is {tag(b)}." if b else f"Listed {slot}; nobody behind him has a price."


def question(p, st, prev, left=()):
    """The one open question these facts raise, or None. First match wins."""
    a, b = room(p)
    u, price = p["last"], p["price"] or 999
    if st:
        return "Does anyone sign him?" if st.get("kind") in GONE else "When can he play, and who has the job by then?"
    rival = next((r for r in (a, b) if r and r.get("out") not in (None, "released") and r["price"]), None)
    if rival:
        return f"How long is {last(rival['name'])} out, and what is left when he returns?"
    if a and p["pos"] != "WR":
        if (a["price"] or 999) > price:
            return f"The depth chart has {last(a['name'])} first and the price has him first: who starts?"
        return f"Does he get work with {last(a['name'])} healthy?"
    if a and p["slot"] >= 3:
        return f"Does he stay on the field in two-receiver sets over {last(a['name'])}?"
    if not u and p["rookie"]:
        return "Does he have the role in week 1?"
    if p["pos"] == "RB" and b and b["price"] - price <= CLOSE:
        return f"How is the work split with {last(b['name'])}?"
    if u and u["teams"][-1] != p["team"] and p["team"] in TEAMS:
        return f"Does his {u['teams'][-1]} role carry over?"
    col, lab = ("car", "carries") if p["pos"] == "RB" else ("tgt", "targets")
    if u and p["pos"] != "QB" and u[col + "Late"] is not None and abs(u[col + "Late"] - u[col]) >= 0.07:
        return f"Which role returns: {pct(u[col])} of {lab} all year or {pct(u[col + 'Late'])} over the last six weeks?"
    if sum(x["share"] for x in left) >= 0.20:
        return f"Who takes the {lab} that left?"
    if u and u["teamGames"] - u["games"] >= 4:
        return f"Does he last? He missed {u['teamGames'] - u['games']} games in {prev}."
    return None                         # nothing specific: say nothing


NO_TEAM = {"left": {"carries": [], "targets": []}, "qb": None, "qbPrev": None, "oc": None, "ocPrev": None, "hc": None, "hcPrev": None}


def brief(p, facts):
    season, src = facts["season"], facts["sources"]
    prev = season - 1
    t = facts["teams"].get(p["team"]) or NO_TEAM
    now, sure = standing(p, facts)
    st, unsure, did = now if sure else None, None if sure else now, role(p, prev)
    ch = changes(p, t, season)
    q = question(p, st, prev, [] if p["pos"] == "QB" else t["left"]["carries" if p["pos"] == "RB" else "targets"])
    absent = "" if st else nowhere(p, src["depth"]["asof"])
    if absent and p["team"] not in TEAMS:
        q = "Does anyone sign him?"
    elif unsure:
        q = "Can he play in week 1?"
    lead = f"{st['text'][0].upper()}{st['text'][1:]} ({md(st['date'])})." if st else absent
    if unsure:
        lead = f"Not confirmed: {unsure['text']} ({md(unsure['date'])}). {lead}".strip()
    if not st and p["news"] and p["news"]["health"]:
        lead = f"{lead} Availability news {md(p['news']['date'])} ({p['news']['src'].replace('www.', '')}).".strip()
    extra = [c[0] for c in ch if c[0]]
    line = [x for x in (lead, did, room_text(p), q or "") if x]
    for k in range(len(extra), -1, -1):     # drop the least relevant change until it fits
        parts = [x for x in (lead, did, *extra[:k], room_text(p), q or "") if x]
        if words(" ".join(parts)) <= MAX_WORDS:
            line = parts
            break
    while words(" ".join(line)) > MAX_WORDS and len(line) > 2:
        line.pop(-2)                        # then the room, never the status or the question
    out = {"line": " ".join(line), "why": why(p, facts, st, unsure), "facts": []}
    if not out["why"]:
        del out["why"]

    def add(k, text, source, date, url=None):
        out["facts"].append({x: v for x, v in (("k", k), ("t", text), ("src", source), ("date", date), ("url", url)) if v})
    if st:
        add("status", st["text"], st["source"], st["date"], st["url"])
    # Whether he can play comes first: the list he is on, then the reports.
    if unsure:
        who = "His club's log" if unsure["source"] == "club log" else unsure["source"]
        add("report", f"{who} had him {unsure['text']} on {md(unsure['date'])}, but that could not be confirmed as of {md(facts['asof'])}.",
            unsure["source"], unsure["date"], unsure["url"])
    for r in [r for r in p["reviewed"] if r.get("text")][-1:] + ([p["news"]] if p["news"] else []):
        add("report", r["text"], r["src"], r["date"], r["url"])
    heard = p["summer"] or {"jobs": [], "mate": None, "hurt": None}
    if heard["hurt"]:
        h = heard["hurt"]
        add("hurt", f"Reported hurt since {md(h['since'])}{' (' + h['body'] + ')' if h['body'] else ''}"
            f"{', with a return in between' if h['between'] else ', with no report of a return'}. Newest: {h['what']}, {md(h['date'])}.",
            h["src"], h["date"], h["url"])
    if did:
        add("role", did, "nflverse" if p["last"] else "NFL draft", src["usage"]["asof"] if p["last"] else f"{season}-04")
    if finish(p, facts):
        add("finish", finish(p, facts), "nflverse", src["usage"]["asof"])
    label = {"callers": "play-caller list, nflverse", "club": "club log", "depth": "depth chart", "usage+depth": "nflverse, depth chart", "hc": "Wikipedia, dated", "oc": "Wikipedia, dated"}
    for _, text, s, d, url in ch:
        wiki = src[s]["now"] if s in ("hc", "oc") else None
        listed = src["callers"]["now"] if s == "callers" else None
        add("changed", text, label[s], d or ((wiki or listed)["timestamp"][:10] if wiki or listed else src["depth"]["asof"]),
            url or (feeds.WIKI_URL.format(wiki["revision"]) if wiki else listed["url"] if listed else None))
    if p["slot"]:
        add("room", room_fact(p), "ESPN depth chart via nflverse", src["depth"]["asof"])
    elif absent:
        add("room", absent, "ESPN depth chart via nflverse", src["depth"]["asof"])
    for j in heard["jobs"]:
        add("job", j["text"], j["src"], j["date"], j["url"])
    if heard["mate"]:
        j = heard["mate"]
        add("job", f"About a teammate: {j['text']}", j["src"], j["date"], j["url"])
    for g in p["gems"][:1]:
        add("gem", g["claim"], "Reddit gem, one sourced claim", g["source_date"], g["permalink"])
    if q:
        out["question"] = q
    if st:
        out["out"] = True
    u = p["last"] or {}
    out["cmp"] = {k: v for k, v in (("car", u.get("car")), ("tgt", u.get("tgt")), ("gl", round(u["gl"] / u["glTeam"], 2) if u.get("glTeam") else None),
                                    ("snap", u.get("snap")), ("games", u.get("games")), ("slot", p["slot"])) if v is not None}
    have = {f["k"] for f in out["facts"]}
    gaps = [k for k in ("role", "room", "report", "gem") if k not in have]
    if unsure or (not st and p["team"] in src["club"]["failed"] + src["club"]["partial"] and not src["roster"]["used"]):
        gaps.insert(0, "status")            # what we have on him is unconfirmed, or nothing whole could be read
    if p["team"] in TEAMS and not (t["hc"] and t["hcPrev"] and t["oc"] and t["ocPrev"]):
        gaps.append("changed")              # his team's coaches are not known
    if gaps:
        out["missing"] = gaps
    return out


def build(facts):
    facts = copy.deepcopy(facts)            # the rooms get their teammates' status below
    out = {n: st["text"] for n, p in facts["players"].items() for st in [status(p, facts)] if st}
    key = {(re.sub(r"\W", "", n.lower()), p["team"]): n for n, p in facts["players"].items()}
    for p in facts["players"].values():
        for r in p["room"]:
            full = key.get((re.sub(r"\W", "", r["name"].lower()), p["team"]), r["name"])
            if full in out:
                r["out"] = SHORT.get(out[full], out[full])
    by = {n: brief(p, facts) for n, p in sorted(facts["players"].items()) if p["inBrief"] or n in out}
    return {"schema": SCHEMA, "season": facts["season"], "asof": facts["asof"], "sources": facts["sources"], "byName": by}


def coverage(briefs):
    n = len(briefs["byName"])
    c = collections.Counter()
    for b in briefs["byName"].values():
        c.update({f["k"] for f in b["facts"]})
        c["question"] += "question" in b
    return n, dict(c)


def prose_problems(prose, b):
    """For an optional LLM rewrite of a brief: every number and every
    capitalised name in the prose must be in the brief's own text. Returns
    the offenders; anything returned means the rewrite is thrown away."""
    src = " ".join([b["line"]] + [f["t"] + " " + f.get("date", "") for f in b["facts"]])
    nums = set(re.findall(r"\d+(?:\.\d+)?", src))
    bad = [x for x in re.findall(r"\d+(?:\.\d+)?", prose) if x not in nums]
    known = set(re.findall(r"[A-Z][\w'’.-]*", src))
    for m in re.finditer(r"(?<![.!?] )(?<!^)\b[A-Z][\w'’-]+", prose):
        if m.group(0) not in known:
            bad.append(m.group(0))
    if words(prose) > MAX_WORDS:
        bad.append(f"{words(prose)} words")
    return bad


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def league(root, season):
    """data/draft_league.json when it is this season's, else {}."""
    path = pathlib.Path(root) / "data" / "draft_league.json"
    d = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return d if d.get("season") == season else {}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", nargs="?", choices=("build", "news"), default="build")
    ap.add_argument("--season", type=int, help="default: the draft board's; for news, the calendar year")
    ap.add_argument("--asof", help="YYYY-MM-DD, default today; facts dated later are ignored")
    ap.add_argument("--board", help="a saved board JSON instead of data/ranks (a replay)")
    ap.add_argument("--no-fetch", action="store_true", help="use the feeds fetched last (data/briefs/cache/<season>/)")
    ap.add_argument("--facts-out", help="also write the collected facts here")
    ap.add_argument("--out", help=f"default {OUT_TEMPLATE}")
    ap.add_argument("--show", nargs="*", default=[], help="print these players' briefs")
    a = ap.parse_args(argv)
    if a.command == "news":
        new, failed = feeds.fetch_news(a.season or db.current_season())
        print(f"news: {new} new items" + (f"; WARNING, not read: {', '.join(failed)}" if failed else ""))
        return 0 if new or len(failed) < 10 else 1      # one dead feed is a warning, a dead network is not
    season = a.season or db.board_season(db.load_rank_sources(str(REPO / "data" / "ranks")))
    if not season:
        sys.exit("ERROR: data/ranks/SOURCES.json names no season; run engine/update_ranks.py or pass --season")
    lg = league(REPO, season)
    today, draft = datetime.date.today().isoformat(), (lg.get("draft_date") or "")[:10]
    asof = a.asof or today
    datetime.date.fromisoformat(asof)
    if asof[:4] != str(season) or asof > today or (draft and asof > draft):
        sys.exit(f"ERROR: as-of day {asof} does not fit the {season} draft ({draft or 'date unknown'}); pass --asof, "
                 "or refresh the board with engine/update_ranks.py. Nothing written.")
    board = feeds.file_board(a.board) if a.board else feeds.live_board(REPO, FORMATS[lg.get("scoring_format") or "std"])
    if not a.no_fetch:
        feeds.fetch(season, asof)
    facts = feeds.collect(season, asof, board)
    if a.facts_out:
        write(pathlib.Path(a.facts_out), facts)
    out = build(facts)
    path = pathlib.Path(a.out) if a.out else REPO / OUT_TEMPLATE.format(season=season)
    write(path, out)
    for n in a.show:
        b = out["byName"][n]
        print(f"\n{n}\n  {b['line']}  [{words(b['line'])}w]")
        for f in b["facts"]:
            print(f"    {f['k']:8} {f['t']}  <{f['src']}, {f['date']}>")
    n, have = coverage(out)
    print(f"wrote {path} ({path.stat().st_size // 1024} KB), as of {asof}: {n} players; with "
          + ", ".join(f"{k} {have.get(k, 0)}" for k in ("status", "role", "changed", "room", "report", "gem", "question")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
