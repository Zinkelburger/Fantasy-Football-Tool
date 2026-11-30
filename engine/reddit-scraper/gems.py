#!/usr/bin/env python3
"""Gems: the rare Reddit comment worth keeping, logged as a falsifiable check.

Most comments are noise. The 2026 review found that the few useful ones state a
player's role as a mechanism (boundary receiver in two-WR sets, depth-chart
order, a snap threshold, a limp), disagree with the price or the room, are
often about a cheap player, and can be checked against the weekly usage file.
Upvotes do not find them (12 of 13 traced gems were outside their thread's top
five by score), so nothing here reads or sorts by score.

This module is the whole contract, used by every writer and reader:

    schema + validate()     one entry = one falsifiable sentence with a check
    load() / append()       data/gems/gems_<season>.jsonl, append-only writes
    NameIndex               pool names for the prefilter (full name, surname,
                            nickname; shared surnames stay ambiguous)
    signals() / passes()    the cheap prefilter over comments of any score
    draft_check()           a starting check suggested from the text
    READING_BRIEF           the reading step, which may return nothing

No usernames are stored anywhere: the schema has no author field, unknown
fields are rejected, and any string containing "u/<name>" fails validation.
"""

from __future__ import annotations

import csv
import json
import operator
import fcntl
import math
import os
import pathlib
import re
import sys
import tempfile
from contextlib import contextmanager
from datetime import date, datetime, timezone

import resolve_names as R
import sources as SRC
from resolve_names import normalize_name_for_matching

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
GEMS_DIR = REPO / "data" / "gems"
POOL_CSV = HERE / "combined_with_depth.csv"
RANKS = REPO / "data" / "ranks"
# Price files, by season. The pool's FantasyPros export is named for its season;
# the draft board (data/ranks) carries its season in SOURCES.json.
ADP_TEMPLATE = "FantasyPros_{season}_Overall_ADP_Rankings.csv"
BOARD_CSV = "0.5_ppr_with_depth.csv"

FIELDS = ("id", "season", "player", "team", "position", "logged_at", "source_date",
          "permalink", "comment_id", "source_type", "primary_url", "claim", "mechanism",
          "quote", "market_at_log", "against", "check", "status", "graded_at",
          "outcome", "used_in_decision")
SOURCE_TYPES = ("beat", "coach", "team_sub_fan", "analyst", "commenter", "data")
AGAINST = ("market", "room", "both")
# ungradable: the window is final but the usage file has no row to measure
# (he never appears in it, or never played a healthy week of the window).
STATUSES = ("open", "right", "wrong", "void", "ungradable")
POSITIONS = ("QB", "RB", "WR", "TE", "K", "DST")
OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt,
       "==": operator.eq}
QUOTE_MAX = 199          # "short, under 200 chars"
CLAIM_MAX = 300
# u/name in any case, reddit.com/user/name or /u/name, and @handles.
USERNAME = re.compile(r"(?i:(?<![\w/])/?u/[A-Za-z0-9_-]{3,})|(?i:reddit\.com/(?:user|u)/[A-Za-z0-9_-]+)|"
                      r"(?<![\w.@])@[A-Za-z0-9_]{2,}")
USERNAME_FIELD = re.compile(r"author|user|redditor|handle|poster", re.I)

# Per-game metrics read from data/weekly/advanced_usage_<season>_weekly.csv
# (and pts_* from opportunity_<season>_weekly.csv). Graded as the mean over the
# window's team games, healthy absences counted as zero, injured weeks excluded.
BASE_METRICS = {
    "snap_share": "share of offensive snaps (0-1)",
    "target_share": "share of team targets (0-1)",
    "tgt": "targets per game",
    "rush_att": "carries per game",
    "receptions": "receptions per game",
    "touches": "carries + receptions per game",
    "opportunities": "carries + targets per game",
    "rushing_yards": "rushing yards per game",
    "receiving_yards": "receiving yards per game",
    "tgt_rz": "red-zone targets per game",
    "air_yds": "air yards per game",
    "pts_std": "standard fantasy points per game",
    "pts_half": "half-PPR fantasy points per game",
    "pts_ppr": "PPR fantasy points per game",
}
SHARE_METRICS = {
    "position_touch_share": "share of the touches by his team's players at his position",
    "position_rush_share": "share of the carries by his team's players at his position",
}
COUNT_METRICS = {
    "games": "games played in the window (injured weeks excluded; void if mostly injured)",
    "missed_games": "team games he did not play in the window, for any reason (never void)",
}
RANK_PREFIXES = {
    "room_rank_": "rank among his team's players at his position, by per-game mean (1 = most)",
    "team_rank_": "rank among all his team's skill players, by per-game mean (1 = most)",
}
UNIT_METRICS = {"snap_share", "target_share", *SHARE_METRICS}


def known_metric(metric):
    if metric in BASE_METRICS or metric in SHARE_METRICS or metric in COUNT_METRICS:
        return True
    for prefix in RANK_PREFIXES:
        if metric.startswith(prefix) and metric[len(prefix):] in BASE_METRICS:
            return True
    return False


def metric_help():
    """The metric vocabulary, for tool descriptions and error messages."""
    rows = [f"  {k}: {v}" for k, v in {**BASE_METRICS, **SHARE_METRICS, **COUNT_METRICS}.items()]
    rows += [f"  {p}<metric>: {v}" for p, v in RANK_PREFIXES.items()]
    return "\n".join(rows)


def current_season(today=None):
    today = today or date.today()
    return today.year if today.month >= 3 else today.year - 1


def gems_path(season):
    return GEMS_DIR / f"gems_{int(season)}.jsonl"


# --------------------------------------------------------------------- checks

_CHECK_TEXT = re.compile(
    r"^\s*(?P<metric>[a-z_]+)\s*(?P<op>>=|<=|==|>|<)\s*(?P<thr>-?\d+(?:\.\d+)?)\s*"
    r"(?:wk|weeks?)\s*(?P<a>\d{1,2})\s*(?:-|to|–)\s*(?P<b>\d{1,2})\s*$", re.I)


def parse_check(value):
    """A check dict from a dict or from text like 'snap_share>=0.70 wk1-4'.

    Raises ValueError with a message a caller can act on."""
    if isinstance(value, str):
        m = _CHECK_TEXT.match(value)
        if not m:
            raise ValueError("check text must look like 'snap_share>=0.70 wk1-4'")
        thr = float(m["thr"])
        value = {"metric": m["metric"].lower(), "op": m["op"],
                 "threshold": int(thr) if thr.is_integer() and "." not in m["thr"] else thr,
                 "weeks": [int(m["a"]), int(m["b"])]}
    if not isinstance(value, dict):
        raise ValueError("check must be an object with metric, op, threshold, weeks")
    problems = check_problems(value)
    if problems:
        raise ValueError("; ".join(problems))
    return {"metric": value["metric"], "op": value["op"],
            "threshold": value["threshold"], "weeks": list(value["weeks"])}


def check_problems(check):
    if not isinstance(check, dict):
        return ["check must be an object"]
    bad = []
    extra = set(check) - {"metric", "op", "threshold", "weeks"}
    missing = {"metric", "op", "threshold", "weeks"} - set(check)
    if missing:
        bad.append(f"check is missing {', '.join(sorted(missing))}")
    if extra:
        bad.append(f"check has unknown field(s) {', '.join(sorted(extra))}")
    if bad:
        return bad
    metric, op, thr, weeks = check["metric"], check["op"], check["threshold"], check["weeks"]
    if not isinstance(metric, str) or not known_metric(metric):
        bad.append(f"unknown check metric {metric!r}; known metrics:\n{metric_help()}")
    if op not in OPS:
        bad.append(f"check op must be one of {', '.join(OPS)}")
    if isinstance(thr, bool) or not isinstance(thr, (int, float)) or not math.isfinite(thr):
        bad.append("check threshold must be a finite number")
    elif thr < 0:
        bad.append("check threshold cannot be negative: every metric is a count, share or rank")
    elif isinstance(metric, str):
        if metric in UNIT_METRICS and not 0 <= thr <= 1:
            bad.append(f"{metric} is a 0-1 share; write 70% as 0.70")
        if metric.startswith(tuple(RANK_PREFIXES)) and (thr < 1 or float(thr) != int(thr)):
            bad.append("a rank threshold is a whole number from 1")
        if metric in COUNT_METRICS and (thr < 0 or float(thr) != int(thr)):
            bad.append("a game-count threshold is a whole number from 0")
        if (op == ">=" and thr == 0) or (op == "<" and thr == 0) or \
                (metric in UNIT_METRICS and ((op == "<=" and thr >= 1) or (op == ">" and thr >= 1))):
            bad.append("this check cannot be both right and wrong; pick a threshold that can fail")
    if (not isinstance(weeks, (list, tuple)) or len(weeks) != 2
            or not all(isinstance(w, int) and not isinstance(w, bool) for w in weeks)
            or not 1 <= weeks[0] <= weeks[1] <= 22):
        bad.append("check weeks must be [first, last] with 1 <= first <= last <= 22")
    return bad


def format_check(check):
    a, b = check["weeks"]
    return f"{check['metric']} {check['op']} {check['threshold']} wk{a}-{b}"


# ------------------------------------------------------------------ validator

# Periods that do not end a sentence. Name prefixes (St. Brown, vs. Dallas,
# Dr. Smith) and initials (A.J. Brown, U.S.) may be followed by a capital.
# Suffixes and trailing abbreviations (Jr., Sr., etc.) may not: "Harrison Jr.
# leads" is one sentence, "Harrison Jr. He leads" is two. A lone capital
# ("the X.") is not masked: it usually ends a sentence.
_PREFIX_ABBREV = re.compile(r"\b(?:[A-Za-z]\.){2,}|\b(?:St|vs|Mr|Dr|No)\.")
_SUFFIX_ABBREV = re.compile(r"\b(?:Jr|Sr|approx|etc|wk|Wk)\.(?!\s+[A-Z])")


def one_sentence(text):
    """True when text is exactly one declarative sentence: one line, ends in a
    period, and has no other . ! ? ; or ellipsis inside. Initials (A.J.,
    U.S.), name prefixes (St., vs.), a suffix not followed by a new sentence
    (Jr.) and decimals (4.5) are fine, including at the very end. Questions
    are not claims."""
    if not isinstance(text, str):
        return False
    t = text.strip()
    if not t or "\n" in t or not t.endswith(".") or t.endswith("..") or "…" in t or ";" in t:
        return False
    body = _SUFFIX_ABBREV.sub("X", _PREFIX_ABBREV.sub("X", t))
    body = re.sub(r"\d\.\d", "0", body)
    if body.endswith("."):
        body = body[:-1]
    return not re.search(r"[.!?]", body)


# A source is a post, not a profile. The URL is parsed (urllib), the host
# lower-cased with any port and trailing dot removed, and user info refused.
# A host belongs to a social site only when it IS one of the site's
# registered domains or a subdomain of one (exact match, or ends with
# "." + domain): x.com.evil.com and evil.com/x.com/... are ordinary article
# hosts, not X. On social hosts only post shapes are accepted (a whitelist):
#   X / Twitter, its mobile hosts, embed fixers and mirrors (X_DOMAINS, any
#   nitter.* instance):
#       /<name>/status/<id>[/photo/<n>|/video/<n>], /<name>/statuses/<id>,
#       /i/status/<id>, /i/web/status/<id>, /statuses/<id> (any case)
#   Bluesky (bsky.app only):  /profile/<handle>/post/<id>
#   Threads:                  /@<name>/post/<id>, /t/<id>
# Profiles, media tabs, follower lists, shortener links (t.co) and other
# subdomains fail. Reddit user pages are refused. Other hosts are articles.
X_DOMAINS = ("x.com", "twitter.com", "t.co", "fxtwitter.com", "vxtwitter.com", "fixupx.com",
             "fixvx.com", "twittpr.com", "xcancel.com", "nitter.net", "nitter.poast.org",
             "nitter.privacydev.net", "twstalker.com", "twitfix.com")
BSKY_DOMAINS = ("bsky.app", "bsky.social")
THREADS_DOMAINS = ("threads.net", "threads.com")
_X_POST = re.compile(r"^/(?:(?!i/)[a-z0-9_]{1,15}/status(?:es)?/\d+(?:/(?:photo|video)/\d+)?|"
                     r"i/(?:web/)?status(?:es)?/\d+|statuses/\d+)/?$", re.I)
_BSKY_POST = re.compile(r"^/profile/[^/]+/post/[A-Za-z0-9]+/?$")
_THREADS_POST = re.compile(r"^/(?:@[A-Za-z0-9._]+/post/[A-Za-z0-9_-]+|t/[A-Za-z0-9_-]+)/?$")


def _on(host, domains):
    """True when host is one of domains or a subdomain of one (never a prefix match)."""
    return any(host == d or host.endswith("." + d) for d in domains)


def _is_x(host):
    return _on(host, X_DOMAINS) or host.split(".", 1)[0] == "nitter"


def source_url_problem(url):
    """Why url is not a source (a post or an article), or None."""
    from urllib.parse import urlsplit
    try:
        u = urlsplit(str(url or "").strip())
        u.port                                   # raises on a malformed port
    except ValueError:
        return "not a valid URL"
    if u.scheme.lower() not in ("http", "https") or not u.hostname:
        return "not an http(s) URL"
    if u.username is not None or u.password is not None or "@" in u.netloc:
        return "a URL with user info is not a source"
    host = u.hostname.lower().rstrip(".")
    path = u.path or "/"
    if _on(host, ("reddit.com",)) and re.match(r"^/(?:user|u)/", path, re.I):
        return "a Reddit user page is not a source"
    if _is_x(host):
        return None if _X_POST.match(path) else "on X only a post URL (/<name>/status/<id>) is a source"
    if _on(host, BSKY_DOMAINS):
        return None if host == "bsky.app" and _BSKY_POST.match(path) else \
            "on Bluesky only a bsky.app post URL (/profile/<handle>/post/<id>) is a source"
    if _on(host, THREADS_DOMAINS):
        return None if _THREADS_POST.match(path) else \
            "on Threads only a post URL (/@<name>/post/<id> or /t/<id>) is a source"
    return None


def _is_date(s):
    try:
        date.fromisoformat(s)
        return True
    except (TypeError, ValueError):
        return False


def _is_datetime(s):
    try:
        datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return isinstance(s, str)
    except ValueError:
        return False


_PERMALINK = re.compile(r"^https://(?:www\.)?reddit\.com/(?:r/\w+/)?comments/([a-z0-9]{3,12})(?:/[^\s?#]*)?$")


def canonical_permalink(url):
    """The permalink without query or fragment (?context=3, #thing)."""
    return re.split(r"[?#]", str(url or "").strip(), 1)[0]


def permalink_ids(url):
    """(post_id, comment_id or None) from a reddit permalink; ValueError otherwise.
    A query or fragment (?context=3) is ignored."""
    url = canonical_permalink(url)
    m = _PERMALINK.match(url)
    if not m:
        raise ValueError("permalink must be https://www.reddit.com/r/<sub>/comments/<post>/... ")
    parts = [p for p in url.rstrip("/").split("/comments/")[1].split("/") if p]
    comment = parts[2] if len(parts) >= 3 and re.fullmatch(r"[a-z0-9]{3,12}", parts[2]) else None
    return m.group(1), comment


def make_permalink(subreddit, post_id, comment_id=None):
    base = f"https://www.reddit.com/r/{subreddit}/comments/{post_id}/_/" if subreddit else \
        f"https://www.reddit.com/comments/{post_id}/_/"
    return base + (f"{comment_id}/" if comment_id else "")


def make_id(season, player, permalink):
    post, comment = permalink_ids(permalink)
    slug = re.sub(r"[^a-z0-9]+", "-", R._key(player)).strip("-")
    return f"g{season}-{comment or post}-{slug}"


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v)


def validate(entry, file_season=None):
    """Problems with one gem entry; an empty list means it may be written.

    Checks the exact field set, one-sentence claim, short quote (or null: the
    committed log keeps quotes in a local sidecar), a parseable check on a
    known metric that can fail, a market price with its source, dates in
    order, the status lifecycle, the season of the file it lives in, and that
    no field or value carries a username (u/name, reddit.com/user/name, @name)."""
    if not isinstance(entry, dict):
        return ["entry must be an object"]
    bad = []
    for k in entry:
        if USERNAME_FIELD.search(str(k)):
            bad.append(f"field {k!r} looks like a username field; usernames are never stored")
    missing = [k for k in FIELDS if k not in entry]
    extra = [k for k in entry if k not in FIELDS]
    if missing:
        bad.append(f"missing field(s): {', '.join(missing)}")
    if extra:
        bad.append(f"unknown field(s): {', '.join(extra)}")
    if missing:
        return bad
    if any(USERNAME.search(s) for s in _strings(entry)):
        bad.append("a value contains a username (u/name, reddit.com/user/name or @name); remove it")
    season = entry["season"]
    if not isinstance(season, int) or isinstance(season, bool) or not 2000 <= season <= 2100:
        bad.append("season must be a year such as 2027")
    elif file_season is not None and season != file_season:
        bad.append(f"season {season} does not match the file's season {file_season}")
    if not isinstance(entry["player"], str) or len(entry["player"].split()) < 2:
        bad.append("player must be a full name")
    if entry["team"] != "FA" and SRC.team_code(entry["team"]) != entry["team"]:
        bad.append(f"team must be a team code such as KC (got {entry['team']!r})")
    if entry["position"] not in POSITIONS:
        bad.append(f"position must be one of {', '.join(POSITIONS)}")
    if not _is_datetime(entry["logged_at"]):
        bad.append("logged_at must be an ISO timestamp")
    if not _is_date(entry["source_date"]):
        bad.append("source_date must be an ISO date (YYYY-MM-DD)")
    elif _is_datetime(entry["logged_at"]) and entry["source_date"] > str(entry["logged_at"])[:10]:
        bad.append("source_date is after logged_at: a gem is logged after it is posted")
    if isinstance(entry["permalink"], str) and canonical_permalink(entry["permalink"]) != entry["permalink"]:
        bad.append("permalink must be stored without a query or fragment")
    try:
        post, comment = permalink_ids(entry["permalink"])
        if entry["comment_id"] != comment:
            bad.append("comment_id must match the permalink (null for the post itself)")
    except ValueError as e:
        bad.append(str(e))
    if entry["source_type"] not in SOURCE_TYPES:
        bad.append(f"source_type must be one of {', '.join(SOURCE_TYPES)}")
    if entry["primary_url"] is not None and not re.match(r"^https?://\S+$", str(entry["primary_url"])):
        bad.append("primary_url must be an http(s) URL or null")
    elif entry["primary_url"] is not None and source_url_problem(str(entry["primary_url"])):
        bad.append("primary_url must be the report itself (a post or article), not a profile page: "
                   + source_url_problem(str(entry["primary_url"])))
    if not one_sentence(entry["claim"]):
        bad.append("claim must be one sentence on one line (no semicolons), ending in a period")
    elif len(entry["claim"]) > CLAIM_MAX:
        bad.append(f"claim is over {CLAIM_MAX} characters")
    if not isinstance(entry["mechanism"], str) or not entry["mechanism"].strip():
        bad.append("mechanism must say why the claim should come true (slot role, depth chart, injury)")
    elif len(entry["mechanism"]) > CLAIM_MAX:
        bad.append(f"mechanism is over {CLAIM_MAX} characters")
    q = entry["quote"]
    if q is not None and (not isinstance(q, str) or not q.strip()):
        bad.append("quote must be the source's own words, or null in the committed log")
    elif q is not None and len(q) > QUOTE_MAX:
        bad.append(f"quote must be under 200 characters (got {len(q)})")
    m = entry["market_at_log"]
    if not isinstance(m, dict) or not str(m.get("source") or "").strip() \
            or not ({"adp_rank", "roster_pct"} & set(m)):
        bad.append("market_at_log must be an object with adp_rank or roster_pct and a source")
    else:
        if set(m) - {"adp_rank", "roster_pct", "source", "note"}:
            bad.append("market_at_log allows only adp_rank, roster_pct, source, note")
        r = m.get("adp_rank")
        if r is not None and (isinstance(r, bool) or not isinstance(r, int) or r < 1):
            bad.append("adp_rank must be a whole number from 1, or null when undrafted")
        p = m.get("roster_pct")
        if p is not None and (isinstance(p, bool) or not isinstance(p, (int, float)) or not 0 <= p <= 100):
            bad.append("roster_pct must be 0-100, or null")
    if entry["against"] not in AGAINST:
        bad.append(f"against must be one of {', '.join(AGAINST)}")
    bad += check_problems(entry["check"])
    status = entry["status"]
    if status not in STATUSES:
        bad.append(f"status must be one of {', '.join(STATUSES)}")
    elif status == "open":
        if entry["graded_at"] is not None or entry["outcome"] is not None:
            bad.append("an open gem has graded_at and outcome null")
    else:
        if not _is_date(entry["graded_at"]):
            bad.append("a graded gem needs graded_at (YYYY-MM-DD)")
        if not isinstance(entry["outcome"], str) or not entry["outcome"].strip():
            bad.append("a graded gem needs an outcome sentence")
    if not isinstance(entry["used_in_decision"], bool):
        bad.append("used_in_decision must be true or false")
    if not bad and isinstance(entry["id"], str):
        try:
            if entry["id"] != make_id(entry["season"], entry["player"], entry["permalink"]):
                bad.append("id must be make_id(season, player, permalink)")
        except ValueError:
            pass
    elif not isinstance(entry["id"], str):
        bad.append("id must be a string")
    return bad


# ----------------------------------------------------------------- storage
#
# One lock (an flock on a file in corpus/.locks) guards every reader-modifier: log_gem's
# check-and-append and the grader's load-grade-write. Every write goes to a
# temp file in the same directory and is renamed over the season file, so a
# crash leaves the old file or the new one, never half of each.
#
# Quotes. docs/DATA-SOURCES.md says scraped Reddit text is not committed. So by
# default the committed season file carries quote: null and the verbatim
# quote goes to a local sidecar, corpus/gem_quotes_<season>.jsonl (corpus/ is
# gitignored), keyed by gem id; tools merge it back when it is present. Set
# COMMIT_QUOTES = True to keep quotes in the committed file instead.
COMMIT_QUOTES = False
QUOTES_DIR = HERE / "corpus"
LOCK_DIR = HERE / "corpus" / ".locks"      # gitignored, so lock files are never committed


def file_season(path):
    m = re.search(r"gems_(\d{4})\.jsonl$", str(path))
    return int(m.group(1)) if m else None


def quotes_path(season):
    return QUOTES_DIR / f"gem_quotes_{int(season)}.jsonl"


def load(path):
    path = pathlib.Path(path)
    if not path.exists():
        return []
    out = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise ValueError(f"{path.name} line {n} is not JSON: {e}") from None
    return out


@contextmanager
def locked(path):
    """Exclusive lock for one season file, shared by every writer."""
    path = pathlib.Path(path).resolve()
    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(path)).strip("_")
    with open(LOCK_DIR / f"{name}.lock", "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def _ordered(entry):
    return {k: entry[k] for k in FIELDS}


def _atomic_write(path, rows):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False, allow_nan=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        pathlib.Path(tmp).unlink(missing_ok=True)
        raise


def _dedupe(entries, path):
    """Collapse duplicate ids instead of refusing to write.

    An exact repeat is dropped. A conflicting repeat (same id, different
    content) keeps the first row and moves the others to
    gems_<season>.conflicts.jsonl beside the file, with a warning, so a bad
    write can be repaired by hand and never bricks the log."""
    seen, out, conflicts = {}, [], []
    for e in entries:
        key = e.get("id")
        if key not in seen:
            seen[key] = e
            out.append(e)
        elif json.dumps(e, sort_keys=True) != json.dumps(seen[key], sort_keys=True):
            conflicts.append(e)
    if conflicts:
        side = pathlib.Path(path).with_suffix(".conflicts.jsonl")
        with open(side, "a", encoding="utf-8") as fh:
            for e in conflicts:
                fh.write(json.dumps(e, ensure_ascii=False) + "\n")
        print(f"warning: {len(conflicts)} conflicting duplicate id(s) moved to {side.name}",
              file=sys.stderr)
    return out


def _check_all(entries, path):
    season = file_season(path)
    problems = []
    for e in entries:
        problems += [f"{e.get('id', '?')}: {p}" for p in validate(e, season)]
    if problems:
        raise ValueError("season file not written:\n  - " + "\n  - ".join(problems))


def modify(path, fn):
    """Load, apply fn(entries) -> new entries, validate, write; all under the lock.
    Returns the new entries."""
    path = pathlib.Path(path)
    with locked(path):
        entries = _dedupe(load(path), path)
        new = _dedupe(list(fn([dict(e) for e in entries])), path)
        _check_all(new, path)
        if new != entries or not path.exists():
            _atomic_write(path, [_ordered(e) for e in new])
        return new


def write_all(entries, path):
    """Atomically replace a season file under the lock. Every entry is
    validated first; one bad entry and nothing is written. Duplicate ids are
    collapsed (see _dedupe), not fatal."""
    entries = list(entries)
    return modify(path, lambda _old: entries)


def _save_quote(season, gem_id, quote):
    qpath = quotes_path(season)
    with locked(qpath):
        rows = [r for r in load(qpath) if r.get("id") != gem_id]
        rows.append({"id": gem_id, "quote": quote})
        _atomic_write(qpath, rows)


def quotes(season):
    """{gem id: quote} from the local sidecar; empty when it is absent."""
    try:
        return {r["id"]: r.get("quote") for r in load(quotes_path(season)) if r.get("id")}
    except ValueError:
        return {}


def with_quotes(entries):
    """Entries with the sidecar quote filled in where the committed one is null."""
    cache, out = {}, []
    for e in entries:
        if e.get("quote") is None:
            q = cache.setdefault(e["season"], quotes(e["season"])).get(e["id"])
            e = dict(e, quote=q)
        out.append(e)
    return out


def append(entry, path):
    """Validate and append one gem under the lock. Raises ValueError listing
    every problem, including a duplicate id; nothing is written on failure.
    Unless COMMIT_QUOTES, the quote goes to the local sidecar and the
    committed entry carries quote: null."""
    path = pathlib.Path(path)
    problems = validate(entry, file_season(path))
    if problems:
        raise ValueError("gem not logged:\n  - " + "\n  - ".join(problems))
    stored = dict(entry)
    quote = stored.get("quote")
    if not COMMIT_QUOTES:
        stored["quote"] = None

    def add(entries):
        if any(g.get("id") == stored["id"] for g in entries):
            raise ValueError(f"gem not logged:\n  - gem {stored['id']} is already logged")
        return entries + [stored]

    modify(path, add)
    if quote and not COMMIT_QUOTES:
        _save_quote(entry["season"], entry["id"], quote)
    return stored


def new_entry(*, season, player, team, position, source_date, permalink, source_type,
              claim, mechanism, quote, market_at_log, against, check, primary_url=None,
              used_in_decision=False, logged_at=None):
    """A complete open entry with id, comment_id and timestamps filled in.
    The permalink is stored without its query (?context=3)."""
    permalink = canonical_permalink(permalink)
    _, comment = permalink_ids(permalink)
    return {
        "id": make_id(season, player, permalink), "season": season, "player": player,
        "team": team, "position": position,
        "logged_at": logged_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_date": source_date, "permalink": permalink, "comment_id": comment,
        "source_type": source_type, "primary_url": primary_url, "claim": claim.strip(),
        "mechanism": mechanism.strip(), "quote": (quote or "").strip() or None,
        "market_at_log": market_at_log,
        "against": against, "check": parse_check(check), "status": "open",
        "graded_at": None, "outcome": None, "used_in_decision": bool(used_in_decision),
    }


# -------------------------------------------------------------------- market

class MarketMissing(ValueError):
    """No price file for the season: never fall back to another year's prices."""


def _file_date(path):
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).date().isoformat()


def price_source(season, here=None, ranks=None):
    """(kind, path, label) for the season's ADP, or raise MarketMissing.

    First the pool's FantasyPros export for that season
    (FantasyPros_<season>_Overall_ADP_Rankings.csv, the file refresh_pool and
    expand_pool build the pool from), then the draft board if
    data/ranks/SOURCES.json says it was fetched for that season. A file for
    another season is never used: last year's prices would make every
    "cheap" and every market_at_log silently wrong."""
    ranks = RANKS if ranks is None else ranks
    here = HERE if here is None else here
    fp = here / ADP_TEMPLATE.format(season=int(season))
    if fp.exists():
        return "fantasypros", fp, f"FantasyPros overall ADP, {fp.name} (file dated {_file_date(fp)})"
    try:
        meta = json.loads((ranks / "SOURCES.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        meta = {}
    board = ranks / BOARD_CSV
    board_season = meta.get("season") or (str(meta.get("fetched_at") or "")[:4] or None)
    if board.exists() and str(board_season) == str(season):
        when = str(meta.get("fetched_at") or "")[:10] or _file_date(board)
        return "board", board, (f"draft board ADP, data/ranks/{BOARD_CSV} "
                                f"({meta.get('board_source', 'board')}, fetched {when})")
    raise MarketMissing(
        f"no {season} price file: add {fp.name} to engine/reddit-scraper/ or refresh "
        f"data/ranks for {season} (SOURCES.json season is {board_season or 'unset'}); "
        f"in season, pass roster_pct instead")


def adp_market(player, season, here=None, ranks=None):
    """{'adp_rank', 'source'} from the season's price file; rank null (with a
    note) for a player outside it, which means undrafted. Raises MarketMissing
    when the season has no price file. source names the file and its date."""
    kind, path, src = price_source(season, here, ranks)
    want = normalize_name_for_matching(player)
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if kind == "fantasypros":
                    name = re.sub(r"\s+[A-Z]{2,3}\s+\(\d+\)\s*$", "", row.get("Player (Bye)", "")).strip()
                else:
                    name = row.get("Player", "")
                if normalize_name_for_matching(name) == want and str(row.get("Rank") or "").isdigit():
                    return {"adp_rank": int(row["Rank"]), "source": src}
    except (OSError, KeyError, ValueError) as exc:
        raise MarketMissing(f"{path.name} is unreadable ({type(exc).__name__})") from None
    return {"adp_rank": None, "source": src, "note": "not in the ADP list (undrafted)"}


# ---------------------------------------------------------------- pool names

# Resolver tiers that are a lead for several candidates, not an attribution.
UNCERTAIN = ("review", "ambiguous", "default")


class NameIndex:
    """Pool lookups for the gem tools, on top of the resolver: one matcher for
    the whole directory. A mention the resolver cannot settle (a shared
    surname such as "Warren") returns every candidate and stays ambiguous;
    curated first names ("Puka", "Bijan") and nicknames ("JT") count; titles
    get the resolver's title rule. No word list lives here."""

    def __init__(self, players, tables):
        self.aliases, self.keys, self.cap, self.defaults, self.firsts = tables
        self.players, self.by_key = {}, {}
        for p in players:
            name = p.player_name
            pos = re.sub(r"\d+$", "", str(p.player_depth or p.player_position or ""))
            if not name or "DST" in name or pos.startswith("DST"):
                continue
            try:
                adp = float(p.player_adp)
            except (TypeError, ValueError):
                adp = 999.0
            team = SRC.team_code(p.team_name) if isinstance(p.team_name, str) else None
            self.players[name] = {"name": name, "team": team or "FA", "position": pos, "adp": adp}
            self.by_key.setdefault(R._key(name), []).append(name)

    @classmethod
    def from_csv(cls, path=None):
        players, aliases, keys, cap, defaults, firsts = R.load_pool(str(path or POOL_CSV))
        return cls(players, (aliases, keys, cap, defaults, firsts))

    @classmethod
    def from_rows(cls, rows):
        players = R.players_from_rows(rows)
        return cls(players, R.build_tables(players))

    def named(self, text, is_title=False):
        """{token as written: [candidate pool names]} for one text."""
        out = {}
        if not text:
            return out
        for m in R.scan(text, self.aliases, self.keys, cap_required=self.cap,
                        defaults=self.defaults, first_names=self.firsts,
                        is_title=True if is_title else None):
            if m.tier in ("rejected", "gated"):
                continue
            pool = m.candidates if m.tier in UNCERTAIN and m.candidates else [m.player]
            cands = [c.player_name for c in pool if c.player_name in self.players]
            if cands:
                out.setdefault(m.raw, list(dict.fromkeys(cands)))
        return out

    def resolve(self, name):
        """Pool names a written name can only mean (suffix- and apostrophe-blind)."""
        return list(self.by_key.get(R._key(name), []))

    def owned_aliases(self, name):
        """Alias keys that reach only this player (surname, nickname, curated first name)."""
        return {k for k, owners in self.aliases.items()
                if len(owners) == 1 and owners[0].player_name == name and len(k) >= 2}

    def adp(self, name):
        return self.players.get(name, {}).get("adp", 999.0)


# ----------------------------------------------------------------- prefilter
#
# Rules are general role/mechanism vocabulary, grouped into named concepts
# (alignment, depth chart, workload role, usage numbers, availability...).
# They were rebuilt on 2026-11-30 after an independent check found the first
# version was partly phrases lifted from the 14 hindsight gems. The headline
# measure is leave-one-out recall: for each labelled gem, drop the concepts
# that fire only on that gem and see whether it still survives
# (measure_prefilter.py). The prefilter will miss gems; reading a whole
# thread stays the fallback when a specific question matters.

_USAGE_NOUN = r"(?:snaps?|touch(?:es)?|targets?|carries|routes?|reps|looks|catches|receptions|plays|work|workload|backfield|stats)"
_RULES = [
    # (concept, substrings one of which must occur, pattern on lowercased text)
    ("alignment", ("slot", "boundary", "outside", "wide", "inline", "in-line", "motion", "personnel",
                   " x ", " z ", "x-", "z-", "x receiver", "z receiver", "split"),
     r"\bslot\b(?<!ir slot)(?<!flex slot)(?<!bench slot)(?<!roster slot)(?<!taxi slot)|\bboundary\b|"
     r"\boutside (?:receiver|wr|role|spot)\b|\bout wide\b|\bin-?line\b|\bmotion\b|\b1[123] personnel\b|"
     r"\b[xzf][- ](?:receiver|wr|spot|role|position)\b|\b(?:two|three|2|3)[- ]?(?:wr|wide)(?: sets?)?\b|"
     r"\bsplit (?:out|wide)\b"),
    ("depth chart", ("depth", "string", "team", "starter", "starting", "pecking", "job", "1a", "1b"),
     r"\bdepth chart\b|\b(?:first|second|third|1st|2nd|3rd)[- ](?:team|string|stringer)\b|\bpecking order\b|"
     r"\bnamed (?:the |a )?starter\b|\bstarting (?:job|role|spot|lineup|rb|wr|te|qb|running back|receiver|tight end)\b|"
     r"\bwon the (?:job|starting)\b|\b1a\b|\b1b\b"),
    ("workload role", ("down", "cow", "workhorse", "pace", "committee", "share", "split", "lead", "yardage",
                       "goal", "red", "rotation", "backup"),
     r"\b(?:three|3|every|early|passing|third|3rd)[- ]down\b|\bbell[- ]?cow\b|\bworkhorse\b|\bchange[- ]of[- ]pace\b|"
     r"\bcommittee\b|\btime ?share\b|\bsplit (?:carries|work|snaps|reps|touches)\b|\blead (?:back|role|rb)\b|"
     r"\bshort[- ]yardage\b|\bgoal[- ]?line (?:back|role|work|carries|touches)\b|"
     r"\bred[- ]?zone (?:role|work|back|target|looks|touches)\b|\brotation\b|\bbackup (?:rb|role|job)\b"),
    ("target role", ("target", "option", "receiver", "#", "number", "alpha", "best", "wr", "rb", "te"),
     r"(?:#|\bnumber )\s?(?:1|2|3|one|two)\s+(?:target|option|receiver|wr|rb|te|back|guy)\b|\btop target\b|"
     r"\balpha\b|\bbest (?:fantasy )?(?:wr|rb|te|receiver|back|option)\b|"
     r"\b(?:the|their|his|real|true|clear|de facto) (?:wr|rb|te)\s?[1-3]\b"),
    ("usage number", ("%", "percent", "snap", "touch", "target", "carr", "route", "rep", "look", "catch", "recep"),
     r"\d{1,3}(?:\.\d)?\s?(?:%|percent)\+?\s+(?:of\s+(?:the\s+|his\s+|their\s+)?)?(?:\w+\s+)?" + _USAGE_NOUN +
     r"|\b\d{1,2}\s?(?:-|to)\s?\d{1,2}\s+" + _USAGE_NOUN +
     r"|\b\d{1,2}\+?\s+(?:touches|targets|carries|looks|catches)\s+(?:a|per)\s+(?:game|week)"
     r"|\b(?:over|under|at least|above|below|north of|south of)\s+\d{1,3}\s?(?:%|percent)"),
    ("usage measure", ("snap", "route", "share", "participation"),
     r"\bsnap (?:counts?|share|rate|%)|\broute (?:participation|share|rate)|\broutes run\b|"
     r"\b(?:target|touch|carry|rush|opportunity) share\b"),
    ("availability", ("limp", "boot", "cart", "injur", "ir", "pup", "nfi", "practic", "inactive", "scratch",
                      "unplayable", "suspen", "holdout", "held out", "ruled out", "surgery", "designated",
                      "demot", "benched"),
     r"\blimp\w*|\bwalking boot\b|\bcarted\b|\bhelped off\b|\binjured reserve\b|\b(?:placed on|on|to) (?:the )?ir\b|"
     r"\bpup\b|\bnfi\b|\bdesignated to return\b|\b(?:did not|didn'?t|limited|full|missed) (?:in )?practi\w*|"
     r"\b(?:inactive|healthy scratch|unplayable|suspended|suspension|holdout|held out|ruled out|surgery|"
     r"demoted|benched)\b"),
]
RULES = [(name, needles, re.compile(pat)) for name, needles, pat in _RULES]   # on lowercased text


def strong_terms(low, rules=None):
    """{concept: [matches]} for already-lowercased text."""
    out = {}
    padded = f" {low} "
    for name, needles, rx in rules or RULES:
        if any(n in padded for n in needles):
            hits = sorted({m.group(0) for m in rx.finditer(low)})
            if hits:
                out[name] = hits
    return out


# Weak role words: common alone, telling in pairs with context.
WEAK_WORDS = frozenset("""target targets starter starting started snap snaps touch touches carries
    routes route behind ahead outside split workload volume usage role roles opportunity opportunities
    reps practice camp preseason playbook chemistry separation primary featured""".split())
WEAK_PHRASES = re.compile(r"\b(?:wr|rb|te)\s?[1-3]\b|\bgoal[- ]line\b|\bred[- ]zone\b|\d\s?%|\b(?:a|per) game\b")
_WORDS = re.compile(r"[a-z0-9]+")
ATTRIBUTION = re.compile(
    r"\b(?:(?-i:per\s+[A-Z@])|according to|reports?\b|reported(?:ly)?|sources?\b|"
    r"beat (?:writer|reporter)s?|insider|word (?:around|is|out of)|camp|practices?|practiced|"
    r"coach(?:es|ing)?\b|coordinator|said|says|confirm\w*|as an? (?:\w+ )?fan|"
    r"i watch(?:ed)?|film|preseason|hearing|heard)\b", re.I)
# The team speaking through a reporter: "the Raiders say", "they trust Walker".
_TEAM_NICKS = sorted({n.split()[-1].lower() for n in SRC.TEAM_NAMES.values()})
TEAM_VOICE = re.compile(r"\b(?:team|coach(?:es)?|staff|they|" + "|".join(_TEAM_NICKS) + r")\s+"
                        r"(?:say|says|said|believe|believes|expect|expects|trust|trusts|plan|plans|"
                        r"view|views|see|sees|want|wants)\b", re.I)
# A projected change in role, which a team voice or a cheap price makes worth reading.
ROLE_CHANGE = re.compile(r"\b(?:step (?:forward|up)|(?:bigger|larger|expanded|increased|reduced|smaller) role|"
                         r"role (?:grows?|growing|expands?|expanding|shrinks?)|take (?:a|the) (?:big|bigger|biggest|next) step|"
                         r"breakout|break out)\b", re.I)
# A beat-style headline names team and position before the player.
BEAT_TITLE = re.compile(r"^[A-Z][A-Za-z.'-]+(\s+[A-Z][A-Za-z.'-]+)?\s+(QB|RB|WR|TE|K|DST|GM|HC|OC|DC)\b")
CHEAP_ADP = 100          # pick number at or after which a player is "cheap"
MIN_CHARS = 40
FANTASY_ROOMS = {s.lower() for s in SRC.GROUPS["fantasy"] + SRC.GROUPS["news"]}


def subreddit_of(permalink):
    m = re.match(r"(?:https?://(?:www\.)?reddit\.com)?/r/([^/]+)/", permalink or "")
    return m.group(1) if m else ""


def _weak(low):
    return (set(_WORDS.findall(low)) & WEAK_WORDS) | {m.group(0) for m in WEAK_PHRASES.finditer(low)}


def signals(text, subreddit="", names=None, index=None, is_title=False, rules=None):
    """The prefilter's evidence for one text. Never reads score.

    Player names are looked up only when the role vocabulary could pass, so a
    text with none reports players=[]: that is "not looked up", not "nobody"."""
    text = text or ""
    low = text.lower()
    strong = strong_terms(low, rules)
    weak = _weak(low)
    attribution = bool(ATTRIBUTION.search(text))
    team_voice = bool(TEAM_VOICE.search(text))
    role_change = bool(ROLE_CHANGE.search(text))
    team_sub = bool(subreddit) and subreddit.lower() not in FANTASY_ROOMS
    if names is None:
        could = strong or len(weak) >= 2 or (role_change and (team_voice or attribution))
        names = index.named(text, is_title) if (index and could and len(text) >= MIN_CHARS) else {}
    cheap = bool(index) and any(
        all(index.adp(c) >= CHEAP_ADP for c in cs) for cs in names.values())
    return {
        "chars": len(text),
        "strong": sorted(strong),
        "strong_terms": strong,
        "weak": sorted(weak),
        "attribution": attribution,
        "team_voice": team_voice,
        "role_change": role_change,
        "team_sub": team_sub,
        "cheap_player": cheap,
        "players": sorted({c for cs in names.values() for c in cs}),
        "players_inferred": False,
    }


def passes(sig, require_player=True):
    """Keep a text when it names a pool player and states role mechanism:
    one role concept (alignment, depth chart, workload role, target role,
    usage number or measure, availability); or two weak role words plus
    attribution, a team voice, a team subreddit or a cheap player; or a
    projected role change voiced by the team (or attributed) about a cheap
    player. Under 40 characters never passes."""
    if sig["chars"] < MIN_CHARS or (require_player and not sig["players"]):
        return False
    if sig["strong"]:
        return True
    if len(sig["weak"]) >= 2 and (sig["attribution"] or sig["team_voice"] or sig["team_sub"]
                                  or sig["cheap_player"]):
        return True
    return sig["role_change"] and (sig["team_voice"] or sig["attribution"]) and \
        (sig["cheap_player"] or not require_player)


def keep(text, subreddit="", index=None, parent="", title="", is_title=False, rules=None):
    """(passes, signals or None) for one text, cheapest tests first.

    Same verdict as passes(signals(...)); it only skips work. is_title marks
    the text itself as a thread title (resolver title rule). When a comment
    names nobody ("he tops the depth chart"), the players named in the
    comment it answers (parent), then in the thread title (title rule), are
    used and sig["players_inferred"] says so. rules overrides the concept list
    (leave-one-out measurement)."""
    text = text or ""
    if len(text) < MIN_CHARS:
        return False, None
    low = text.lower()
    if not strong_terms(low, rules):
        if len(_weak(low)) < 2 and not (any(n in low for n in ("step", "role", "break")) and ROLE_CHANGE.search(text)):
            return False, None
    if not index:
        return False, None
    names, inferred = index.named(text, is_title), False
    if not names:
        for ctx, ctx_title in ((parent, False), ("" if is_title else title, True)):
            names = index.named(ctx, ctx_title) if ctx else {}
            if names:
                inferred = True
                break
    if not names:
        return False, None
    sig = signals(text, subreddit, names=names, index=index, rules=rules)
    sig["players_inferred"] = inferred
    return passes(sig), sig


def paragraphs(text, limit=800):
    """A post body split into prefilter units (a roundup is many units)."""
    for part in re.split(r"\n\s*\n|\n(?=\s*[*-] )", text or ""):
        part = part.strip()
        if part:
            yield part[:limit]


# --------------------------------------------------------------- draft check

def _window_cap(window):
    a, b = window
    return max(1, (b - a + 1) // 2)


def draft_check(text, position="", window=(1, 4)):
    """A starting check suggested from the text, or None. The reader must
    confirm it says what the source said; it is a draft, not a grade."""
    t = text or ""
    a, b = int(window[0]), int(window[1])
    wk = [a, b]

    def c(metric, op, thr):
        return {"metric": metric, "op": op, "threshold": thr, "weeks": wk}

    m = re.search(r"(\d{1,2})\s?(?:-|to)\s?(\d{1,2})\s?%\s*(?:of\s+(?:the\s+)?)?(touches|carries|work|backfield|snaps)", t, re.I)
    if m:
        lo = int(m.group(1)) / 100
        kind = m.group(3).lower()
        return c("snap_share" if kind == "snaps" else
                 "position_rush_share" if kind == "carries" else "position_touch_share", ">=", round(lo, 2))
    m = re.search(r"(\d{1,3})\s?%\+?\s+(?:of\s+(?:the\s+)?)?(?:\w+\s+)?(snaps|touches|carries|targets)", t, re.I) \
        or re.search(r"(?:over|at least|above)\s+(\d{1,3})\s?%", t, re.I)
    if m:
        pct = int(m.group(1)) / 100
        kind = (m.group(2) if m.lastindex and m.lastindex >= 2 else "snaps").lower()
        metric = {"snaps": "snap_share", "touches": "position_touch_share",
                  "carries": "position_rush_share", "targets": "target_share"}[kind]
        if 0 < pct <= 1:
            return c(metric, ">=", round(pct, 2))
    m = re.search(r"(\d{1,2})\s?(?:-|to)\s?(\d{1,2})\s+(touches|targets|carries)", t, re.I) \
        or re.search(r"(\d{1,2})\+?\s+(touches|targets|carries)\s+(?:a|per)\s+game", t, re.I)
    if m:
        kind = m.groups()[-1].lower()
        return c({"touches": "touches", "targets": "tgt", "carries": "rush_att"}[kind], ">=", int(m.group(1)))
    if re.search(r"\b(?:limp\w*|hurt|injur\w*|hamstring|ankle|knee|groin|concussion|surgery)\b", t, re.I):
        return c("missed_games", ">=", 1)
    if re.search(r"\b(?:inactive|unplayable|healthy scratch)\b", t, re.I):
        return c("games", "<=", _window_cap(window))
    if re.search(r"\b(?:three|3)[- ]down\b|\bbell[- ]?cow\b|\bworkhorse\b", t, re.I):
        return c("snap_share", ">=", 0.65)
    m = re.search(r"#\s?([1-3])\s+target|\bnumber (one|two)\s+target|\btop target\b", t, re.I)
    if m:
        n = {"one": 1, "two": 2}.get((m.group(2) or "").lower()) or int(m.group(1) or 1)
        return c("team_rank_tgt", "<=", n)
    m = re.search(r"\btop\s?([1-3])\s+(?:wr|rb|te|receiver)|\b(?:wr|rb|te)\s?([1-3])\b", t, re.I)
    if m:
        return c("room_rank_snap_share", "<=", int(m.group(1) or m.group(2)))
    if re.search(r"depth chart|\bstarter\b|\bstarting\b|\bstarted\b|\blead back\b|first[- ]team", t, re.I):
        return c("room_rank_snap_share", "<=", 3 if position == "WR" else 1)
    if re.search(r"\bboundary\b|\bslot\b", t, re.I):
        return c("snap_share", ">=", 0.70)
    return None


READING_BRIEF = """\
READING STEP. Read each candidate in full (with its thread title and parent).
Most candidates are not gems; returning nothing is the normal, correct answer.
A gem is ALL of:
  - one player's role or availability stated as a mechanism (slot or boundary
    role, depth-chart order, a snap or touch threshold, a limp, an inactive);
  - a disagreement with the price (ADP or roster %) or with the room's take;
  - checkable against weekly usage (snaps, targets, carries, games played).
Not gems: hype, tiers, "he's a stud", trade advice, last season's stats,
anything you would have to stretch to make falsifiable. Upvotes are not
evidence either way; candidates are listed without scores on purpose.
For a gem, call log_gem with one falsifiable sentence and a check you write
from the quote alone (the draft_check is a starting point, often wrong).
Then say which you logged. If none qualifies, say exactly: no gem found.
The prefilter misses many gems (about a third of mechanism statements pass
it); if a specific question matters, read the whole thread instead."""

_NONE_LINE = "Then say which you logged. If none qualifies, say exactly: no gem found."


def reading_brief(n_logged=0):
    """The reading brief for a response that also lists n_logged logged gems.
    "no gem found" is the answer only when nothing is logged; otherwise the
    logged gems are quoted and an empty read is "no new gem found"."""
    if not n_logged:
        return READING_BRIEF
    return READING_BRIEF.replace(_NONE_LINE, (
        f"Then say which you logged. logged_gems already lists {n_logged} gem(s): quote them "
        f"with their status. If no candidate qualifies, say: no new gem found."))
