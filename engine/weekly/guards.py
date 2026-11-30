"""Deterministic in-season guards: lineup lint and drop guard.

Pure functions. No network, no projections: nothing here reads
`espn_proj`, `proj` or any model point estimate. Every input is passed in
by the caller (lineup_lint.py for the live/saved collection, mcp_server for
the add/drop preview), and every finding carries its source and retrieval
time. Missing data is UNKNOWN, never healthy, never zero, never "no byes".

Lineup lint (`lint`)
--------------------
Hard failures (verdict FAIL, exit 2), each with a concrete fix:
  EMPTY_SLOT, NO_NFL_TEAM (every phase), BYE, OFFICIAL_OUT, OFFICIAL_DOUBTFUL,
  ESPN_OUT_IR_SUSP (ESPN says out/IR/suspended and no official row says otherwise),
  ESPN_TAG_NEWER (ESPN out/IR/suspended on a Questionable / blank official row,
    and the tag is inside the inactives window -- from about 90 min before
    kickoff -- or was first seen after the club report),
  UNVERIFIED_FINAL (final run, kickoff within 3 h, official status unknown).
The fix is the eligible, unlocked bench player with an official clean
status (not listed / listed without designation ON THE FINAL REPORT) and the
best season points per game to date -- a stated record, not a projection.
Bench players whose status is merely unknown (including "practice report out,
no game status yet") or who missed practice late in the week come after
verified ones and are labelled. No candidate -> "HOLE: add a <pos> from the
wire" (finding 22: fill holes).

Official statuses: out / doubtful / questionable (designated); not_listed and
listed_without_designation are clean ONLY on the final report. A midweek
report with no game status yet arrives as "practice_only", which is unknown,
never clean.

Soft warnings (WARN, exit 1):
  Q_WITH_CLEAN_ALT  Questionable starter, same-position bench player with no
                    designation. Acknowledge, never auto-swap: the 2026 replay
                    was +8 over 3 cases, a coin flip.
  ESPN_TAG_CONFLICT ESPN out/IR/suspended tag older than the club report that
                    lists him Questionable / without designation: the report
                    stands until inactives; recheck then.
  DNP_LATE          starter did not practice on the latest posted day after at
                    least one earlier day (e.g. Wed DNP + Thu DNP). Acknowledge.
  BYE_LOOKAHEAD     a coming week (1-3 ahead) where a starting slot has no
                    healthy, non-bye player on the roster. Plan the add early.
  TIMING_ONLY       docs/LINEUP-SLOTTING.md: a later kickoff belongs in the
                    open slot. Same players, no points change.
  STALE_INPUT       bundle/usage/schedule/report older than the decision needs.

Unknowns (UNVERIFIED, exit 3; never reported as PASS):
  STATUS_UNKNOWN, UNKNOWN_SCHEDULE, KICKOFF_UNKNOWN.

Deliberately not included: "a bench player has a higher season PPG" (the
2026 replay: -55 points if followed) and any usage-EP version of it (inert).

Drop guard (`drop_guard`)
-------------------------
Verdicts: allow / info / needs-override.
  G1 PRODUCER   drop ranks inside QB12/RB30/WR30/TE12 by league points to date
                or by opportunity score. Reasons: injured_multiweek (only when
                the OFFICIAL club report says Out; an ESPN tag never counts),
                role_lost (needs a note citing the depth_chart change), user.
  G2 KICKER_HOLD  K for K, unless the current K is on bye, Out/IR or released
                (findings 04/28: kicker scoring does not persist). user.
  G3 CHURN      (a) third non-D/ST hole-NO add this scoring week, (b) more than
                10 such adds this season, (c) dropping someone added <= 2
                scoring weeks ago who is not Out. D/ST exempt; adds whose
                hole flag is unknown are not counted; pending/failed waiver
                claims are not counted. user.
  G4 RIVAL_INFO teams within a game of you that are short at the position: info.
  G1_UNVERIFIED / GUARD_ERROR  the guard could not read its inputs. Never
                overridable: fix the input and preview again.

Overrides are per rule, never one flag for everything: `overrides` is
{rule_code: reason} (parse_overrides("G1_PRODUCER:role_lost, G3_CHURN_SEASON")).
A bare rule code means reason "user". The proposal token carries the exact
overrides, and the question put to the user names each overridden rule.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import advisor
from common import ESPN_SLOTS, NON_STARTING_SLOTS

SCHEMA_VERSION = 1
BENCH, IR = 20, 21
FINAL_PHASES = {"thu", "sun", "mon"}
PHASES = {"tue", "thu", "sun", "mon", "adhoc", "replay"}
FINAL_WINDOW = timedelta(hours=3)
THU_HORIZON = timedelta(hours=24)
INACTIVES_LEAD = timedelta(minutes=90)   # inactives post about 90 minutes before kickoff

CLEAN = {"not_listed", "listed_without_designation"}
DESIGNATED = {"out", "doubtful", "questionable"}
ESPN_OUT = {"OUT", "INJURY_RESERVE", "SUSPENSION"}
EXIT = {"PASS": 0, "WARN": 1, "FAIL": 2, "UNVERIFIED": 3, "ERROR": 4, "OFF": 0}   # OFF: after the last scoring week

# Starter lines in a 12-team QB / 2RB / 2WR / flex / TE league.
#
# Measured 2026-11-30 (guard_thresholds.py) on all 12 teams' 2026 moves: 201
# executed FA/waiver moves, league points weeks 1-12, 4-week window after each
# move (raw points, bench included; no projection, no win probability).
#   G1 drops ranked inside the cap by points to date: n=10 in total (QB 2, RB 1,
#     WR 3, TE 4). Both QBs kept scoring like starters (QB12 line) and neither
#     add outscored them; the RB/WR ones mostly scored ~0 after (injured). Drops
#     ranked cap..2x cap: n=41, 3 scored like starters after. Too few producer
#     drops to move the caps either way: unchanged.
#   G3 adds: hole fills n=26, add outscored the drop in 19, started in 25,
#     median window gap +15.5 pts. Non-hole adds n=71, outscored the drop in 42
#     (59%) but were started in only 30 (42%), median gap +5.0. 42 adds could
#     not be classified (no saved injury report after week 7). Skill/K adds per
#     team (hole or not): 4-21, median 11. Consistent with finding 22 (holes pay,
#     upgrades mostly sit on the bench); not strong enough to retune 2 / 10.
#   Re-drops within 2 weeks: n=65; the new add outscored the re-dropped player in
#     38 (58%). The rule stays a prompt to think, not a measured edge.
PRODUCER_CAP = {"QB": 12, "RB": 30, "WR": 30, "TE": 12}
CHURN_WEEK_MAX = 2          # a third non-hole add in one scoring week fires
CHURN_SEASON_MAX = 10       # more than ten in a season fires
REDROP_WEEKS = 2
LOOKAHEAD_WEEKS = 3         # BYE_LOOKAHEAD checks this many weeks after the lint week

# Per-rule overrides. A rule missing here cannot be overridden at all.
RULE_REASONS = {
    "G1_PRODUCER": {"injured_multiweek", "role_lost", "user"},
    "G1_UNRANKED": {"user"},
    "G1_PARTIAL": {"user"},
    "G2_KICKER_HOLD": {"user"},
    "G3_CHURN_WEEK": {"user"},
    "G3_CHURN_SEASON": {"user"},
    "G3_REDROP": {"user"},
}
NEVER_OVERRIDE = {"G1_UNVERIFIED", "GUARD_ERROR"}   # the guard could not read its inputs
PRACTICE_ONLY = "practice_only"                      # report out, no game status yet: unknown


def roster_hash(roster: list[dict]) -> str:
    """Fingerprint of a roster and its lineup (player ids and slots). Every write
    proposal carries the one it was computed on; execution refuses on a change."""
    import hashlib
    key = sorted((int(p["id"]), -1 if p.get("slot") is None else int(p["slot"])) for p in roster)
    return hashlib.sha1(repr(key).encode()).hexdigest()[:12]


def parse_overrides(text) -> dict:
    """'G1_PRODUCER:role_lost, G3_CHURN_SEASON' -> {G1_PRODUCER: role_lost, G3_CHURN_SEASON: user}.
    A dict passes through (validated). Raises ValueError for an unknown rule or
    reason, for a never-overridable rule, and for the old catch-all flags."""
    if not text:
        return {}
    items = text.items() if isinstance(text, dict) else (
        (part.partition(":")[0], part.partition(":")[2]) for part in str(text).split(",") if part.strip())
    out = {}
    for code, reason in items:
        code, reason = code.strip().upper(), (reason or "user").strip().lower() or "user"
        if code.lower() in {"explicit", "injured_multiweek", "role_lost"}:
            raise ValueError("override is per rule: name each rule, e.g. override='G1_PRODUCER:role_lost' "
                             "or 'G2_KICKER_HOLD' (there is no override for every rule at once)")
        if code in NEVER_OVERRIDE:
            raise ValueError(f"{code} means the guard could not read its inputs; it cannot be overridden. "
                             "Fix the input and preview again.")
        if code not in RULE_REASONS:
            raise ValueError(f"unknown rule {code!r}; overridable rules: {sorted(RULE_REASONS)}")
        if reason not in RULE_REASONS[code]:
            raise ValueError(f"{code} accepts reasons {sorted(RULE_REASONS[code])}, not {reason!r}")
        out[code] = reason
    return out


def _norm(name: str) -> str:
    import injury_check
    return injury_check.norm(name or "")


def _status(official: dict, pid) -> str:
    """Official status for one player; anything missing is 'unknown'."""
    s = (official.get(pid) or {}).get("status")
    return s if s else "unknown"


def _is_dnp(v) -> bool:
    v = str(v or "").strip().upper()
    return v.startswith("DNP") or v.startswith("DID NOT") or v == "OUT"


def late_dnp(practice: dict | None) -> str | None:
    """'Wed DNP, Thu DNP' when the latest posted practice day is a DNP after at
    least one earlier posted day, or the final saved practice line ('last') is a
    DNP. A lone first-day DNP (a rest day) is not flagged. None otherwise."""
    practice = practice or {}
    posted = [(d, v) for d, v in practice.items() if str(v or "").strip()]
    if not posted:
        return None
    day, val = posted[-1]
    if _is_dnp(val) and (len(posted) >= 2 or day == "last"):
        return ", ".join(f"{d.title()} {v}" for d, v in posted)
    return None


def _known_clean(status: str) -> bool:
    return status in CLEAN


def _is_unknown(status: str) -> bool:
    return status not in CLEAN and status not in DESIGNATED


def _slot_name(slot) -> str:
    return ESPN_SLOTS.get(slot, str(slot))


def _evidence(official: dict, pid, value=None, source=None) -> dict:
    o = official.get(pid) or {}
    return {"source": source or o.get("source") or "none",
            "retrieved_at": o.get("retrieved_at"),
            "value": value if value is not None else o.get("status") or "unknown"}


def _starting_slot_list(slots: dict) -> list[int]:
    out = []
    for s, n in sorted(slots.items()):
        if s not in NON_STARTING_SLOTS:
            out += [s] * int(n)
    return out


def _ppg_text(ppg: dict, pid) -> str:
    r = ppg.get(pid)
    if not r or r.get("ppg") is None:
        return "no league points on record"
    return f"{r['ppg']:.1f} pts/game over {r['games']} game(s), league scoring to date"


def _fix_candidates(slot: int, roster: list[dict], official: dict, ppg: dict,
                    byes: set | None, used: set) -> list[tuple[bool, dict]]:
    """Bench players who can legally fill `slot`, best first.
    (verified_clean, player). Never a locked, IR-slot, bye or designated player."""
    out = []
    for p in roster:
        if p.get("slot") != BENCH or p.get("locked") or p["id"] in used:
            continue
        if slot not in (p.get("eligible_slots") or ()):
            continue
        if byes is not None and p.get("team") in byes:
            continue
        if not p.get("team"):
            continue                                   # released / no NFL team
        st = _status(official, p["id"])
        if st in DESIGNATED or (p.get("espn_tag") or "ACTIVE") in ESPN_OUT:
            continue
        verified = (_known_clean(st) and byes is not None
                    and not late_dnp((official.get(p["id"]) or {}).get("practice")))
        rate = (ppg.get(p["id"]) or {}).get("ppg")
        out.append((verified, rate, p))
    out.sort(key=lambda t: (not t[0], t[1] is None, -(t[1] or 0.0)))
    return [(v, p) for v, _, p in out]


def _pos_for_slot(slot: int) -> str:
    return {0: "QB", 2: "RB", 4: "WR", 6: "TE", 16: "D/ST", 17: "K",
            3: "RB or WR", 5: "WR or TE", 23: "RB, WR or TE", 7: "QB, RB, WR or TE"}.get(slot, _slot_name(slot))


def _make_fix(slot: int, starter: dict | None, roster, official, ppg, byes, used) -> tuple[dict, list[dict]]:
    cands = _fix_candidates(slot, roster, official, ppg, byes, used)
    if not cands:
        pos = _pos_for_slot(slot)
        return ({"hole": pos, "move": f"HOLE: no eligible healthy bench player; add a {pos} from the wire "
                                      "(finding 22: fill holes)"}, [])
    verified, c = cands[0]
    used.add(c["id"])
    moves = []
    if starter is not None:
        moves.append({"player_id": starter["id"], "name": starter["name"], "from_slot": slot,
                      "to_slot": BENCH, "from": _slot_name(slot), "to": "BE"})
    moves.append({"player_id": c["id"], "name": c["name"], "from_slot": BENCH, "to_slot": slot,
                  "from": "BE", "to": _slot_name(slot)})
    st = _status(official, c["id"])
    dnp = late_dnp((official.get(c["id"]) or {}).get("practice"))
    note = None
    if not verified:
        note = (f"replacement missed practice late in the week ({dnp}); check injury_check first" if dnp
                else f"replacement's official status is {st} (no final game status / bye not verified); "
                     "check injury_check first")
    return ({"player_id": c["id"], "name": c["name"],
             "move": f"{c['name']} BE -> {_slot_name(slot)}"
                     + (f" (for {starter['name']})" if starter else ""),
             "basis": _ppg_text(ppg, c["id"]) + " (a record, not a projection)",
             "official_status": st,
             "status_verified": verified,
             "note": note},
            moves)


def _kick(kickoffs: dict, team):
    k = kickoffs.get(team) if team else None
    if isinstance(k, str):
        try:
            k = datetime.fromisoformat(k.replace("Z", "+00:00"))
        except ValueError:
            return None
        if k.tzinfo is None:
            k = k.replace(tzinfo=advisor.EASTERN)
    return k.astimezone(timezone.utc) if k else None


def _when(v) -> datetime | None:
    if not v:
        return None
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def espn_tag_newer(p: dict, o: dict, k: datetime | None, now: datetime) -> str | None:
    """Why an ESPN Out/IR/suspended tag beats a Questionable / blank official row,
    or None when the official report stands.

    Official club reports decide status up to the inactives deadline. The ESPN
    tag wins when it is inside the game-day window (from about 90 minutes
    before kickoff, when inactives post) or when it was first seen after the
    club report (p['espn_tag_since'], kept by lineup_lint, against the report's
    publication time, or its retrieval time, which is later). An old tag that
    predates a newer club report never overrides it."""
    tag = p.get("espn_tag") or "ACTIVE"
    if k is not None and k - INACTIVES_LEAD <= now < k:
        return (f"ESPN {tag} inside the inactives window (from {_kick_label(k - INACTIVES_LEAD)}, "
                f"kickoff {_kick_label(k)}): treat as inactive")
    since = _when(p.get("espn_tag_since"))
    rep = _when(o.get("published_at")) or _when(o.get("retrieved_at"))
    if since and rep and since > rep:
        return (f"ESPN {tag} first seen {since:%Y-%m-%d %H:%MZ}, after the club report "
                f"({rep:%Y-%m-%d %H:%MZ}): newer than the official status")
    return None


def _kick_label(k: datetime | None) -> str | None:
    return k.astimezone(advisor.EASTERN).strftime("%a %m-%d %H:%M ET") if k else None


LONG_TERM_OUT = {"INJURY_RESERVE", "SUSPENSION"}


def _unfillable(starting: list[int], players: list[dict]) -> list[int]:
    """Starting slots no available player can fill. Most restrictive slot first;
    each slot takes the candidate who fits the fewest other open slots."""
    open_slots = sorted(starting, key=lambda s: (advisor.SLOT_OPENNESS.get(s, 1), s))
    free = list(players)
    missing = []
    for i, s in enumerate(open_slots):
        cands = [p for p in free if s in (p.get("eligible_slots") or ())]
        if not cands:
            missing.append(s)
            continue
        rest = open_slots[i + 1:]
        best = min(cands, key=lambda p: (sum(1 for r in rest if r in (p.get("eligible_slots") or ())), str(p["id"])))
        free.remove(best)
    return missing


def bye_lookahead(roster: list[dict], slots: dict, byes_ahead: dict | None, week: int) -> list[dict]:
    """BYE_LOOKAHEAD warnings for the coming weeks. byes_ahead {week: set | None};
    None for a week means its schedule is not cached (said so, never 'no byes').
    Healthy here = has an NFL team, not on bye that week, not ESPN IR/suspended
    and not in the IR slot. Weekly injury reports do not exist yet for those weeks."""
    if not byes_ahead:
        return []
    starting = _starting_slot_list(slots)
    out, unknown = [], []
    for w in sorted(byes_ahead):
        byes = byes_ahead[w]
        if w <= week:
            continue
        if byes is None:
            unknown.append(w)
            continue
        avail = [p for p in roster if p.get("team") and p["team"] not in byes and p.get("slot") != IR
                 and (p.get("espn_tag") or "ACTIVE") not in LONG_TERM_OUT]
        for s in _unfillable(starting, avail):
            pos = _pos_for_slot(s)
            gone = [f"{p['name']} ({p['team']} bye)" for p in roster
                    if s in (p.get("eligible_slots") or ()) and p.get("team") in byes]
            hurt = [f"{p['name']} (ESPN {p.get('espn_tag')})" for p in roster
                    if s in (p.get("eligible_slots") or ()) and (p.get("espn_tag") or "ACTIVE") in LONG_TERM_OUT]
            out.append({"code": "BYE_LOOKAHEAD", "slot": _slot_name(s), "player_id": None, "name": None,
                        "week_ahead": w,
                        "evidence": {"source": "schedules (byes) + ESPN roster", "retrieved_at": None,
                                     "value": f"week {w} ({w - week} week(s) ahead): no healthy non-bye player for "
                                              f"the {_slot_name(s)} slot" + (": " + ", ".join(gone + hurt) if gone or hurt else "")},
                        "fix": {"hole": pos, "week": w,
                                "move": f"plan a {pos} add before week {w} (finding 22: fill holes); "
                                        "nothing to do this week"}})
    if unknown:
        out.append({"code": "BYE_LOOKAHEAD", "slot": None, "player_id": None, "name": None,
                    "evidence": {"source": "schedules parquet", "retrieved_at": None,
                                 "value": f"schedule for week(s) {', '.join(map(str, unknown))} not cached: "
                                          "bye lookahead not checked (unknown, not 'no byes')"},
                    "fix": {"move": "refresh the schedule cache (refresh_week)"}})
    return out


def lint(ctx: dict) -> dict:
    """Lint one lineup. See the module docstring for codes and the result schema.

    ctx keys: season, week, phase, now (aware datetime), slots {slot_id: n},
    roster [{id, name, pos, team, slot, eligible_slots, locked, espn_tag}],
    byes (set, or None when the schedule has no rows for the week),
    byes_ahead {week: set|None} for BYE_LOOKAHEAD (optional),
    kickoffs {team: datetime|iso}, official {player_id: {status, source,
    retrieved_at, practice, injury}}, ppg {player_id: {ppg, games}},
    stale [str], freshness {...}, git_sha.
    """
    phase = ctx.get("phase") or "adhoc"
    if phase not in PHASES:
        raise ValueError(f"phase must be one of {sorted(PHASES)}")
    now = ctx.get("now") or datetime.now(timezone.utc)
    slots = ctx["slots"]
    roster = ctx["roster"]
    byes = ctx.get("byes")
    kickoffs = ctx.get("kickoffs") or {}
    official = ctx.get("official") or {}
    ppg = ctx.get("ppg") or {}
    final = phase in FINAL_PHASES
    hard, soft, unknown = [], [], []
    unchecked: list[dict] = []

    starters = [p for p in roster if p.get("slot") not in NON_STARTING_SLOTS and p.get("slot") is not None]
    lineup = []
    for p in sorted(starters, key=lambda p: p["slot"]):
        k = _kick(kickoffs, p.get("team"))
        lineup.append({"slot": _slot_name(p["slot"]), "player_id": p["id"], "name": p["name"],
                       "pos": p["pos"], "team": p.get("team"), "kickoff_et": _kick_label(k),
                       "locked": bool(p.get("locked")),
                       "official_status": None if p["pos"] == "DST" else _status(official, p["id"]),
                       "espn_tag": p.get("espn_tag"),
                       "on_bye": None if byes is None else p.get("team") in byes})

    if byes is None:
        unknown.append({"code": "UNKNOWN_SCHEDULE", "slot": None, "player_id": None, "name": None,
                        "evidence": {"source": "schedules parquet", "retrieved_at": (ctx.get("freshness") or {}).get("schedule_cache_mtime"),
                                     "value": f"no games cached for week {ctx['week']}: byes unknown, not 'no byes'"},
                        "fix": {"move": "refresh the schedule cache (refresh_week) and lint again"}})

    # Which hard problem, if any, each starter has. Dedicated slots first so a
    # flex fix never takes the only eligible player a dedicated slot needs.
    problems: list[tuple[int, dict | None, str, dict]] = []
    filled: dict[int, int] = {}
    for p in starters:
        filled[p["slot"]] = filled.get(p["slot"], 0) + 1
    for s in sorted(set(_starting_slot_list(slots))):
        missing = _starting_slot_list(slots).count(s) - filled.get(s, 0)
        for _ in range(max(0, missing)):
            problems.append((s, None, "EMPTY_SLOT",
                             {"source": "ESPN roster", "retrieved_at": (ctx.get("freshness") or {}).get("roster_read_at"),
                              "value": f"{_slot_name(s)} slot has no player"}))
    for p in starters:
        if p.get("locked"):
            continue                       # game underway: never moved, nothing to fix
        st = _status(official, p["id"])
        tag = (p.get("espn_tag") or "ACTIVE")
        k = _kick(kickoffs, p.get("team"))
        if not p.get("team"):
            # Released / unsigned: no game to play in any phase.
            problems.append((p["slot"], p, "NO_NFL_TEAM",
                             {"source": "ESPN roster", "retrieved_at": (ctx.get("freshness") or {}).get("roster_read_at"),
                              "value": f"{p['name']} has no NFL team (released or unsigned): he cannot score"}))
            continue
        if byes is not None and p.get("team") in byes:
            problems.append((p["slot"], p, "BYE", {"source": "schedules parquet",
                                                    "retrieved_at": (ctx.get("freshness") or {}).get("schedule_cache_mtime"),
                                                    "value": f"{p.get('team')} has no game in week {ctx['week']}"}))
            continue
        if k is None:
            # Every phase and every position (D/ST included): a starter with no
            # kickoff on file cannot be timed or checked.
            unknown.append({"code": "KICKOFF_UNKNOWN", "slot": _slot_name(p["slot"]), "player_id": p["id"],
                            "name": p["name"], "evidence": {"source": "lines + schedule", "retrieved_at": None,
                                                            "value": "no kickoff on file"},
                            "fix": {"move": "check schedule(team=...)"}})
        if p["pos"] == "DST":
            continue                       # no official report for a team defence
        if st == "out":
            problems.append((p["slot"], p, "OFFICIAL_OUT", _evidence(official, p["id"])))
        elif st == "doubtful":
            problems.append((p["slot"], p, "OFFICIAL_DOUBTFUL", _evidence(official, p["id"])))
        elif tag in ESPN_OUT and st not in {"questionable", "listed_without_designation"}:
            problems.append((p["slot"], p, "ESPN_OUT_IR_SUSP",
                             {"source": "ESPN injury tag (lags club reports)", "retrieved_at": (ctx.get("freshness") or {}).get("roster_read_at"),
                              "value": f"ESPN {tag}; official: {st} (conflict note: no official row clears him)"}))
        elif tag in ESPN_OUT and espn_tag_newer(p, official.get(p["id"]) or {}, k, now):
            problems.append((p["slot"], p, "ESPN_TAG_NEWER",
                             {"source": "ESPN injury tag vs club report",
                              "retrieved_at": (ctx.get("freshness") or {}).get("roster_read_at"),
                              "value": f"official {st}; " + espn_tag_newer(p, official.get(p["id"]) or {}, k, now)}))
        elif _is_unknown(st):
            near = k is None or (k - now) <= FINAL_WINDOW
            if final and near and (k is None or k > now):
                problems.append((p["slot"], p, "UNVERIFIED_FINAL",
                                 _evidence(official, p["id"], value=f"{st}; kickoff {_kick_label(k) or 'unknown'}")))
            elif phase == "thu" and k is not None and k - now > THU_HORIZON:
                # Thursday run checks Thursday games only; said in the verdict.
                unchecked.append({"name": p["name"], "slot": _slot_name(p["slot"]), "kickoff_et": _kick_label(k)})
            else:
                unknown.append({"code": "STATUS_UNKNOWN", "slot": _slot_name(p["slot"]), "player_id": p["id"],
                                "name": p["name"], "evidence": _evidence(official, p["id"]),
                                "fix": {"move": f"injury_check(names='{p['name']}') once the report is out; "
                                                "unknown is not healthy"}})

    dedicated = set(advisor.DEDICATED)
    problems.sort(key=lambda t: (t[0] not in dedicated, t[0]))
    used: set = set()
    fix_moves: list[dict] = []
    for slot, p, code, ev in problems:
        fix, moves = _make_fix(slot, p, roster, official, ppg, byes, used)
        fix_moves += moves
        hard.append({"code": code, "slot": _slot_name(slot), "player_id": p["id"] if p else None,
                     "name": p["name"] if p else None, "evidence": ev, "fix": fix})

    flagged = {h["player_id"] for h in hard}
    # Q starter with an undesignated same-position bench player: acknowledge.
    for p in starters:
        if p.get("locked") or p["id"] in flagged or _status(official, p["id"]) != "questionable":
            continue
        alts = [b for b in roster if b.get("slot") == BENCH and not b.get("locked") and b["pos"] == p["pos"]
                and b.get("team") and not (byes is None or b.get("team") in byes)
                and _known_clean(_status(official, b["id"]))
                and (b.get("espn_tag") or "ACTIVE") not in ESPN_OUT
                and p["slot"] in (b.get("eligible_slots") or ())]
        if not alts:
            continue
        def practice(pid):
            o = official.get(pid) or {}
            pr = o.get("practice") or {}
            return " ".join(f"{d.title()} {v or '-'}" for d, v in pr.items()) or "no practice lines on file"
        soft.append({"code": "Q_WITH_CLEAN_ALT", "slot": _slot_name(p["slot"]), "player_id": p["id"],
                     "name": p["name"], "ack_required": True,
                     "evidence": {**_evidence(official, p["id"]),
                                  "starter": {"name": p["name"], "practice": practice(p["id"]),
                                              "kickoff_et": _kick_label(_kick(kickoffs, p.get("team")))},
                                  "alternatives": [{"player_id": b["id"], "name": b["name"],
                                                    "status": _status(official, b["id"]),
                                                    "practice": practice(b["id"]),
                                                    "kickoff_et": _kick_label(_kick(kickoffs, b.get("team")))}
                                                   for b in alts]},
                     "fix": {"player_id": alts[0]["id"], "name": alts[0]["name"], "auto": False,
                             "move": f"acknowledge: keep {p['name']} or start {', '.join(b['name'] for b in alts)}; "
                                     "a coin flip in the 2026 replay, never an automatic swap"}})

    # Starter who missed practice late in the week: acknowledge (never a swap).
    for p in starters:
        if p.get("locked") or p["id"] in flagged or p["pos"] == "DST":
            continue
        dnp = late_dnp((official.get(p["id"]) or {}).get("practice"))
        if dnp:
            soft.append({"code": "DNP_LATE", "slot": _slot_name(p["slot"]), "player_id": p["id"],
                         "name": p["name"], "ack_required": True,
                         "evidence": {**_evidence(official, p["id"]), "practice": dnp},
                         "fix": {"move": f"{p['name']} did not practice late in the week ({dnp}); "
                                         "check the final report/inactives before kickoff and keep a "
                                         "same-position bench option in a later slot"}})

    # ESPN Out/IR/suspended on a Questionable / blank official row, older than the
    # report and outside the inactives window: the report stands; say so.
    for p in starters:
        tag = p.get("espn_tag") or "ACTIVE"
        if p.get("locked") or p["id"] in flagged or p["pos"] == "DST" or tag not in ESPN_OUT:
            continue
        soft.append({"code": "ESPN_TAG_CONFLICT", "slot": _slot_name(p["slot"]), "player_id": p["id"],
                     "name": p["name"], "ack_required": True,
                     "evidence": {**_evidence(official, p["id"]), "espn_tag": tag},
                     "fix": {"move": f"official report says {_status(official, p['id'])}; ESPN still shows {tag} "
                                     "from before that report. Recheck at inactives (about 90 min before kickoff): "
                                     "an ESPN Out tag then is a FAIL"}})

    soft += bye_lookahead(roster, slots, ctx.get("byes_ahead"), ctx["week"])

    # Kickoff flexibility (LINEUP-SLOTTING): later kickoffs into open slots.
    timing_starters = []
    for p in starters:
        if p["id"] in flagged:
            continue
        k = _kick(kickoffs, p.get("team"))
        timing_starters.append((p["slot"], {**p, "matchup": {"kickoff": k.isoformat() if k else None}}))
    relabelled = advisor.reslot_by_kickoff(timing_starters)
    timing_moves = []
    for (slot, before), (_, after) in zip(timing_starters, relabelled):
        if before["id"] != after["id"]:
            timing_moves.append({"player_id": after["id"], "name": after["name"], "to_slot": slot,
                                 "to": _slot_name(slot), "timing": True})
    if timing_moves:
        soft.append({"code": "TIMING_ONLY", "slot": None, "player_id": None, "name": None,
                     "evidence": {"source": "kickoffs (lines file / schedule)", "retrieved_at": None,
                                  "value": "open slots should hold the latest kickoffs"},
                     "fix": {"move": "; ".join(f"{m['name']} -> {m['to']}" for m in timing_moves)
                             + " (slot timing only, no points change; docs/LINEUP-SLOTTING.md)",
                             "moves": timing_moves}})

    for s in ctx.get("stale") or []:
        soft.append({"code": "STALE_INPUT", "slot": None, "player_id": None, "name": None,
                     "evidence": {"source": "freshness check", "retrieved_at": None, "value": s},
                     "fix": {"move": "refresh the stale input, then lint again"}})

    if hard:
        verdict = "FAIL"
    elif unknown:
        verdict = "UNVERIFIED"
    elif soft:
        verdict = "WARN"
    else:
        verdict = "PASS"
    fix_moves.sort(key=lambda m: (m["to_slot"] != BENCH, m["to_slot"]))
    scope = None
    if unchecked:
        days = sorted({(u["kickoff_et"] or "?")[:3] for u in unchecked})
        scope = (f"{verdict} for Thursday's game(s) only; {len(unchecked)} {'/'.join(days)} starter(s) not yet "
                 "checked (their reports are not out): this is not a verdict for the week")
    return {"schema": SCHEMA_VERSION, "season": ctx["season"], "week": ctx["week"], "phase": phase,
            "scope": scope, "unchecked": unchecked,
            "run_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "git_sha": ctx.get("git_sha"), "verdict": verdict, "exit_code": EXIT[verdict],
            "freshness": ctx.get("freshness") or {}, "lineup": lineup,
            "hard": hard, "soft": soft, "unknown": unknown,
            "fix_moves": fix_moves, "fix_token": None,
            "basis": "Rules only: byes, official reports, ESPN tags, kickoffs, points per game to date. "
                     "No projections. UNVERIFIED is never a pass."}


def error_result(season: int, week: int, phase: str, message: str, now: datetime | None = None) -> dict:
    """ESPN or another required read failed: exit 4, never silent, never a pass."""
    now = now or datetime.now(timezone.utc)
    return {"schema": SCHEMA_VERSION, "season": season, "week": week, "phase": phase,
            "run_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "git_sha": None,
            "verdict": "ERROR", "exit_code": EXIT["ERROR"], "freshness": {}, "lineup": [],
            "scope": None, "unchecked": [],
            "hard": [], "soft": [], "unknown": [], "fix_moves": [], "fix_token": None,
            "error": message, "basis": "The lint could not read its inputs; this is not a pass."}


def table(result: dict) -> str:
    """Short human table for a lint result."""
    out = [f"lineup_lint {result['season']} week {result['week']} [{result['phase']}] "
           f"{result['verdict']} (exit {result['exit_code']}) at {result['run_at']}"]
    if result.get("error"):
        out.append(f"  ERROR: {result['error']}")
        return "\n".join(out)
    if result["verdict"] == "OFF":
        out.append(f"  {result['basis']}")
        return "\n".join(out)
    if (result.get("freshness") or {}).get("kickoff_source"):
        out.append(f"  {result['freshness']['kickoff_source']}")
    for row in result.get("lineup", []):
        flags = []
        if row.get("on_bye"):
            flags.append("BYE")
        if row.get("locked"):
            flags.append("locked")
        out.append(f"  {row['slot']:6} {row['name'][:24]:24} {row.get('team') or '?':4} "
                   f"{row.get('kickoff_et') or 'kickoff ?':17} "
                   f"official={row.get('official_status') or '-':<26} espn={row.get('espn_tag') or '-'}"
                   + (f"  [{', '.join(flags)}]" if flags else ""))
    for label, items in (("HARD", result.get("hard", [])), ("WARN", result.get("soft", [])),
                         ("UNKNOWN", result.get("unknown", []))):
        for f in items:
            who = f" {f['name']}" if f.get("name") else ""
            slot = f" ({f['slot']})" if f.get("slot") else ""
            fix = f.get("fix") or {}
            out.append(f"  {label:7} {f['code']}{who}{slot}: {f['evidence'].get('value')}")
            if fix.get("move"):
                out.append(f"          fix: {fix['move']}" + (f" -- {fix['basis']}" if fix.get("basis") else ""))
    if result.get("fix_token"):
        out.append(f"  fix proposal_token: {result['fix_token']} (apply_lineup only after explicit user approval)")
    if result.get("scope"):
        out.append(f"  SCOPE: {result['scope']}")
    if result["verdict"] == "UNVERIFIED":
        out.append("  UNVERIFIED is not a pass: something load-bearing is unknown.")
    return "\n".join(out)


# ------------------------------------------------------------------ drop guard
def _rank(pool: dict, pid_or_key, pos: str) -> int | None:
    """1-based rank of pid among pool entries at pos by `value`, or None."""
    vals = sorted(((r["value"], k) for k, r in pool.items() if r.get("pos") == pos and r.get("value") is not None),
                  key=lambda t: -t[0])
    for i, (_, k) in enumerate(vals, 1):
        if k == pid_or_key:
            return i
    return None


def holes_from_roster(roster: list[dict], slots: dict, byes: set | None, official: dict | None = None) -> set[str]:
    """Positions where the dedicated starting slots cannot be filled by a player
    who is not on bye and not out (official Out/Doubtful or ESPN Out/IR/Susp)."""
    official = official or {}
    need: dict[str, int] = {}
    for s, n in slots.items():
        if s in advisor.DEDICATED:
            need[advisor.DEDICATED[s]] = need.get(advisor.DEDICATED[s], 0) + int(n)
    out = set()
    for pos, n in need.items():
        ok = [p for p in roster if p["pos"] == pos and p.get("team")
              and not (byes is not None and p["team"] in byes)
              and (p.get("espn_tag") or "ACTIVE") not in ESPN_OUT
              and _status(official, p["id"]) not in {"out", "doubtful"}]
        if len(ok) < n:
            out.add(pos)
    return out


def drop_guard(ctx: dict) -> dict:
    """Guard one add/drop. ctx keys:
      season, week, add {id,name,pos,team}, drop {id,name,pos,team,espn_tag} | None,
      roster [rows], points {player_id: {name,pos,value}} | None (league points to date),
      opportunity {player_id: {name,pos,value}} | None (opportunity score),
      official {player_id: {status,...}}, byes set|None, holes set[str],
      log {"adds_week": int|None, "adds_season": int|None, "added_week": {pid: week}} | None,
      rivals [{team, games_back, healthy, slots}] | None,
      overrides {rule: reason} or override "G1_PRODUCER:role_lost, ..." (parse_overrides),
      override_note str.
    """
    add, drop = ctx["add"], ctx.get("drop")
    week = ctx["week"]
    official = ctx.get("official") or {}
    byes = ctx.get("byes")
    overrides = parse_overrides(ctx.get("overrides") or ctx.get("override") or "")
    note = (ctx.get("override_note") or "").strip()
    rules: list[dict] = []
    info: list[str] = []

    def fire(code, detail, evidence):
        accepts = RULE_REASONS.get(code, set())
        reason = overrides.get(code)
        valid = False
        if reason == "injured_multiweek":
            st = _status(official, drop["id"]) if drop else "unknown"
            tag = (drop or {}).get("espn_tag") or "ACTIVE"
            valid = st == "out"
            if not valid:
                info.append(f"override {code}:injured_multiweek rejected: the official club report says "
                            f"{st}, not Out (ESPN tag {tag} is not an official designation; an IR placement "
                            "is on the club's transactions page -- if that is the case, ask the user to "
                            f"override {code} as their own choice)")
        elif reason == "role_lost":
            valid = bool(note)
            if not valid:
                info.append(f"override {code}:role_lost rejected: cite the depth_chart change in override_note")
        elif reason == "user":
            valid = True
        rules.append({"code": code, "blocking": True, "detail": detail, "evidence": evidence,
                      "accepts": sorted(accepts), "overridden": bool(valid),
                      "override_reason": reason if valid else None})

    drop_pos = (drop or {}).get("pos")
    # G1 producer
    if drop and drop_pos in PRODUCER_CAP:
        cap = PRODUCER_CAP[drop_pos]
        pts, opp = ctx.get("points"), ctx.get("opportunity")
        pr = _rank(pts, drop["id"], drop_pos) if pts else None
        orank = (_rank(opp, drop["id"], drop_pos) or _rank(opp, f"name:{_norm(drop['name'])}", drop_pos)
                 or _rank(opp, f"name:{drop['name']}", drop_pos)) if opp else None
        failed_weeks = ctx.get("points_failed_weeks") or []
        if ctx.get("rank_mode") == "preseason":
            # No games played yet: league points and usage do not exist (not
            # unreadable). Rank by draft position in this league instead.
            dr = ctx.get("draft")
            if dr is None:
                fire("G1_UNVERIFIED", f"cannot rank {drop['name']}: preseason mode, and the league draft could not "
                     "be read", {"source": "ESPN mDraftDetail", "value": "unreadable input; cannot be overridden"})
            else:
                drk = _rank(dr, drop["id"], drop_pos)
                info.append(f"preseason mode: no league points or usage yet, so producers are ranked by draft "
                            f"position in this league; {drop['name']} was "
                            + (f"the {drop_pos}{drk} drafted" if drk else "not drafted") + f" (cap {drop_pos}{cap})")
                if drk is not None and drk <= cap:
                    fire("G1_PRODUCER", f"{drop['name']} was drafted as {drop_pos}{drk} in this league (preseason "
                         f"mode: draft position stands in for points before any game; cap {drop_pos}{cap}).",
                         {"source": "ESPN league draft (preseason mode)", "draft_rank": drk})
        elif ctx.get("points_read") is not None and not ctx["points_read"]["read"]:
            pr_ = ctx["points_read"]
            why = (pr_["past_week"] if pr_.get("past_week") else
                   (f"read 0 of {len(pr_['expected'])} week(s) of league points to date"
                    + (f" (failed, empty or no numeric actuals: {', '.join(map(str, pr_['failed']))})"
                       if pr_["failed"] else ""))
                   if pr_["expected"] else
                   f"there is no week before decision week {week} to read, and this is not preseason "
                   "(no positive evidence that the league is in week 1)")
            fire("G1_UNVERIFIED", f"cannot rank {drop['name']}: {why}",
                 {"source": "ESPN league points", "value": "unreadable input; cannot be overridden"})
        elif pts is None and opp is None:
            fire("G1_UNVERIFIED", f"cannot rank {drop['name']}: league points and opportunity scores unavailable",
                 {"source": "none", "value": "unknown is not 'safe to drop'; this cannot be overridden"})
        elif pts is None and orank is None and not ((pr is not None and pr <= cap)):
            fire("G1_UNVERIFIED", f"cannot rank {drop['name']}: league points could not be read and he is not in "
                 "the opportunity file", {"source": "none", "value": "unreadable input; cannot be overridden"})
        elif (pr is not None and pr <= cap) or (orank is not None and orank <= cap):
            weakest = []
            for p in ctx["roster"]:
                if p["id"] == drop["id"] or p.get("locked") or p["pos"] not in PRODUCER_CAP \
                        or p.get("slot") not in (BENCH, None):
                    continue
                v = (pts or {}).get(p["id"], {}).get("value")
                weakest.append((v if v is not None else -1.0, p))
            weakest.sort(key=lambda t: t[0])
            alts = [f"{p['name']} ({p['pos']}, " + (f"{v:.0f} pts to date)" if v >= 0 else "no pts on record)") for v, p in weakest[:3]]
            fire("G1_PRODUCER",
                 f"{drop['name']} is {drop_pos}{pr if pr else '?'} by league points to date"
                 f" and {drop_pos}{orank if orank else '?'} by opportunity score (cap {drop_pos}{cap})."
                 + (f" Weakest alternatives to drop instead: {', '.join(alts)}." if alts else ""),
                 {"source": "league points to date + opportunity_<season>.csv",
                  "points_rank": pr, "opportunity_rank": orank, "alternatives": alts})
        elif ctx.get("points_read") is not None and pts is not None and (
                pr is None or set(ctx["points_read"].get("no_stat_line") or [])
                >= set(ctx["points_read"]["read"])):
            fire("G1_UNRANKED", f"{drop['name']} has no numeric league points in any of the "
                 f"{len(ctx['points_read']['read'])} week(s) read as a {drop_pos} (missing from the rows, listed at "
                 "another position, or no stat line every week): his points to date are unknown, which is not "
                 "'safe to drop'",
                 {"source": "league points to date", "value": "missing from every week"})
        elif pr is None and orank is None:
            fire("G1_UNRANKED", f"{drop['name']} is in neither league points to date nor the opportunity file "
                 "(name mismatch or no usage): his rank is unknown, which is not 'safe to drop'",
                 {"source": "league points to date + opportunity_<season>.csv", "value": "unknown"})
        elif failed_weeks:
            fire("G1_PARTIAL", f"league points missing week(s) {', '.join(map(str, failed_weeks))}: {drop['name']} "
                 f"ranks {drop_pos}{pr if pr else '?'} on the other weeks and {drop_pos}{orank if orank else '?'} by "
                 "opportunity, which may understate him", {"source": "league points (partial)",
                                                            "failed_weeks": failed_weeks})
    # G2 kicker hold
    if drop and add.get("pos") == "K" and drop_pos == "K":
        st = _status(official, drop["id"])
        tag = drop.get("espn_tag") or "ACTIVE"
        exempt = None
        if not drop.get("team"):
            exempt = "released (no NFL team)"
        elif byes is not None and drop["team"] in byes:
            exempt = f"{drop['team']} on bye in week {week}"
        elif st == "out" or tag in ESPN_OUT:
            exempt = f"official {st} / ESPN {tag}"
        if exempt:
            info.append(f"kicker swap allowed: {exempt}")
        else:
            fire("G2_KICKER_HOLD",
                 f"kicker-for-kicker swap while {drop['name']} is playing: hold your kicker unless bye, Out/IR or "
                 "released (findings 04/28: kicker scoring does not persist; 2026 holding the drafted K was +12)",
                 {"source": "byes + official/ESPN status", "value": f"official {st}, ESPN {tag}"})
    # G3 churn (D/ST exempt; filling a hole exempt from the count rules)
    log = ctx.get("log")
    if add.get("pos") != "DST":
        hole = ctx["hole"] if "hole" in ctx else add.get("pos") in (ctx.get("holes") or set())
        if hole is None:
            info.append("hole flag unknown (inputs missing): churn count rules G3_CHURN_WEEK/SEASON not evaluated")
            hole = True                    # unknown is never counted against the budget
        if log is None:
            info.append("churn counts unavailable (season log unreadable); G3 not evaluated")
        else:
            if log.get("log_missing"):
                info.append("no season log yet: churn counted from zero (season_log.py backfill fills it)")
            if not hole and log.get("adds_week") is not None and log["adds_week"] >= CHURN_WEEK_MAX:
                fire("G3_CHURN_WEEK", f"this would be non-hole add #{log['adds_week'] + 1} this scoring week "
                     "(finding 22: hunting upgrades costs about 5 pts/season vs filling holes)",
                     {"source": "season log", "value": log["adds_week"]})
            if not hole and log.get("adds_season") is not None and log["adds_season"] >= CHURN_SEASON_MAX:
                fire("G3_CHURN_SEASON", f"this would be non-hole add #{log['adds_season'] + 1} this season "
                     f"(budget {CHURN_SEASON_MAX})",
                     {"source": "season log", "value": log["adds_season"]})
            if drop and drop_pos != "DST":
                added = (log.get("added_week") or {}).get(drop["id"])
                if added is not None and week - added <= REDROP_WEEKS and _status(official, drop["id"]) != "out":
                    fire("G3_REDROP", f"{drop['name']} was added in week {added}; dropping him {week - added} "
                         "scoring week(s) later", {"source": "season log", "value": added})
    # G4 rival info
    if any(r["code"] == "G1_PRODUCER" for r in rules) and ctx.get("rivals"):
        short = [r for r in ctx["rivals"] if r.get("healthy", 0) < r.get("slots", 0)]
        if short:
            info.append("RIVAL_INFO: teams within a game of you that are short at " + drop_pos + ": "
                        + ", ".join(f"{r['team']} ({r['healthy']}/{r['slots']} healthy starters)" for r in short)
                        + ". Who claims him cannot be known in advance.")
    if ctx.get("schedule_note"):
        info.append(ctx["schedule_note"])
    pr_ = ctx.get("points_read")
    if pr_ is not None and pr_["read"] and drop and drop.get("pos") in PRODUCER_CAP:
        info.append(f"league points read for week(s) {', '.join(map(str, pr_['read']))} "
                    f"({len(pr_['read'])} of {len(pr_['expected'])})"
                    + (f"; failed or empty: {', '.join(map(str, pr_['failed']))}" if pr_["failed"] else "")
                    + (f"; {drop['name']} had no stat line in week(s) "
                       f"{', '.join(map(str, pr_['no_stat_line']))} (counted as 0: did not play)"
                       if pr_.get("no_stat_line") else ""))
    fired = {r["code"] for r in rules}
    for code in sorted(set(overrides) - fired):
        info.append(f"override {code} not used: that rule did not fire")
    applied = {r["code"]: r["override_reason"] for r in rules if r["overridden"]}
    outstanding = [r for r in rules if not r["overridden"]]
    if outstanding:
        verdict = "needs-override"
    elif rules or info:
        verdict = "info"
    else:
        verdict = "allow"
    return {"verdict": verdict, "rules": rules, "info": info,
            "overrides": applied, "override": ", ".join(f"{k}:{v}" for k, v in applied.items()) or None,
            "override_note": note or None,
            "basis": "League points to date, opportunity score, byes, official status, season log. No projections."}


def override_question(g: dict) -> str:
    """The clause the question put to the user must carry: every overridden rule by name."""
    by = {r["code"]: r for r in g.get("rules", [])}
    parts = []
    for code, reason in (g.get("overrides") or {}).items():
        detail = (by.get(code) or {}).get("detail", "")
        parts.append(f"{code} ({detail.split(' Weakest alternatives')[0]}; reason: {reason}"
                     + (f", note: {g['override_note']}" if reason == "role_lost" and g.get("override_note") else "")
                     + ")")
    return ("overriding " + " and ".join(parts)) if parts else ""


def guard_text(g: dict) -> list[str]:
    out = [f"drop_guard: {g['verdict'].upper()}"]
    for r in g["rules"]:
        if r["overridden"]:
            state = f"OVERRIDDEN ({r['code']}:{r.get('override_reason') or 'user'})"
        elif r["code"] in NEVER_OVERRIDE:
            state = "cannot be overridden: the guard could not read its inputs; fix the input and preview again"
        else:
            state = ("needs override: only if the user chooses, override='"
                     + r["code"] + ":" + "|".join(r["accepts"]) + "'")
        out.append(f"  {r['code']}: {r['detail']} [{state}]")
    out += [f"  info: {i}" for i in g["info"]]
    if g["verdict"] == "needs-override":
        out.append("  This proposal cannot be executed as is. Overrides are per rule: only if the user explicitly "
                   "chooses to override a named rule, preview again with override='<RULE>:<reason>' for each one "
                   "(override_note for role_lost). The question to the user will name every overridden rule.")
    return out
