"""Start/sit evidence for 2-4 players competing for one lineup spot.

Pure functions, no network. The MCP tool `start_sit` (mcp_server.py)
gathers the live inputs -- ESPN league identities, the official club
reports through injury_check, this week's Vegas lines, FantasyPros
expert consensus -- and hands them here. Everything below is arithmetic
and fixed wording, so the same inputs always give the same report.

The players compared, their teammates and every number in the report
come from data files or live reads. Nothing is named from memory: the
teammates are the team's top usage players in the saved play-by-play
usage, and a teammate ESPN now lists on another team is dropped.

No projection of any kind is computed or shown: not ESPN's, not a
blend, not usage expected points scaled into a forecast. The report
gives the Vegas line, the FantasyPros consensus rank and tier, and what
each player's past usage was worth game by game (the opportunity score:
his carries and targets priced by field position and depth, a
description of last week, not a prediction of this one).

Order rule: FantasyPros expert consensus rank (positional when every
player shares a position, the FLX ranking otherwise) among players whose
official designation is not Out or Doubtful and whose game has not
started. Two players in the same tier are a toss-up: the experts do not
separate them. Unranked players (outside the consensus list) come last.
No answer (pick None, said plainly) when this week's ranking file is
missing, has no rows for the board, or is stale, or when no eligible
player is ranked: never an alphabetical order or another week's ranking.
News, Reddit and teammate injuries are listed for reading, never scored.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
ROLE_SHARE = 0.15       # a teammate with this target or carry share has a real role
PARTIAL_SNAPS = 0.5     # a game under this snap share is flagged as partial
INACTIVES_LEAD = timedelta(minutes=90)
RANKING_MAX_AGE = timedelta(days=7)    # same limit as mcp_server.ECR_MAX_AGE_DAYS


def ranking_problem(ranking: dict | None, now: datetime) -> str | None:
    """Why the expert ranking cannot order this answer, or None. Missing,
    unchecked, unreadable `generated_at` and older than RANKING_MAX_AGE all
    count as stale: no answer is better than an order from an unknown-age file."""
    if not ranking:
        return "the expert ranking file's state was not checked"
    if not ranking.get("ok"):
        return ranking.get("problem") or "the expert ranking is unavailable"
    raw = ranking.get("generated_at")
    try:
        gen = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if gen.tzinfo is None:
            gen = gen.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return (f"the expert ranking file's generated_at is unreadable ({raw!r}); "
                "an unknown age counts as stale")
    if now - gen > RANKING_MAX_AGE:
        return f"STALE expert ranking: generated {raw}, more than {RANKING_MAX_AGE.days} days ago"
    return None


def _f(v) -> float:
    try:
        return float(v) if v not in ("", None) else 0.0
    except ValueError:
        return 0.0


def team_usage(usage: list[dict], team: str, before_week: int, last: int) -> dict:
    """The team's last `last` games on file before the decision week.

    {weeks, team_targets, team_carries, players: {pid: {name, pos, weeks: {w: {tgt, rush, snap}}}}}
    Team carries are the sum of every player's rush attempts that week.
    """
    rows = [r for r in usage if r["team"] == team and int(r["week"]) < before_week]
    weeks = sorted({int(r["week"]) for r in rows})[-last:]
    totals, carries, players = {}, {}, {}
    for r in rows:
        w = int(r["week"])
        if w not in weeks:
            continue
        totals[w] = _f(r["team_targets"])
        carries[w] = carries.get(w, 0.0) + _f(r.get("rush_att"))
        p = players.setdefault(r["player_id"], {"name": r["name"], "pos": r["position"], "weeks": {}})
        p["weeks"][w] = {"tgt": _f(r.get("tgt")), "rush": _f(r.get("rush_att")),
                         "snap": _f(r.get("snap_share")) if r.get("snap_share") not in ("", None) else None}
    return {"team": team, "weeks": weeks, "team_targets": [totals.get(w, 0.0) for w in weeks],
            "team_carries": [carries.get(w, 0.0) for w in weeks], "players": players}


def player_usage(tu: dict, pid: str | None) -> dict:
    """Per-week targets/carries/snap% aligned with tu['weeks'] (None = no usage row),
    pooled target and carry shares over the same team games, and partial games."""
    p = tu["players"].get(pid) if pid else None
    by = (p or {}).get("weeks", {})
    tgt = [by[w]["tgt"] if w in by else None for w in tu["weeks"]]
    rush = [by[w]["rush"] if w in by else None for w in tu["weeks"]]
    snap = [round(by[w]["snap"] * 100) if w in by and by[w]["snap"] is not None else None
            for w in tu["weeks"]]
    team_t, team_c = sum(tu["team_targets"]), sum(tu["team_carries"])
    return {"weeks": tu["weeks"], "targets": tgt, "carries": rush, "snap_pct": snap,
            "target_share": round(sum(x or 0 for x in tgt) / team_t, 3) if team_t else None,
            "carry_share": round(sum(x or 0 for x in rush) / team_c, 3) if team_c else None,
            "no_usage_weeks": [w for w, x in zip(tu["weeks"], tgt) if x is None],
            "partial_weeks": [w for w, s in zip(tu["weeks"], snap)
                              if s is not None and s < PARTIAL_SNAPS * 100]}


def top_teammates(tu: dict, exclude: set[str], n: int) -> list[str]:
    """The team's QB (most snaps in its latest game) plus the n RB/WR/TE with
    the largest pooled target + carry share. Player ids, best first."""
    team_t, team_c = sum(tu["team_targets"]) or 1.0, sum(tu["team_carries"]) or 1.0
    latest = tu["weeks"][-1] if tu["weeks"] else None

    def role(pid):
        ws = tu["players"][pid]["weeks"].values()
        return sum(x["tgt"] for x in ws) / team_t + sum(x["rush"] for x in ws) / team_c

    skill = sorted((pid for pid, p in tu["players"].items()
                    if p["pos"] in ("RB", "WR", "TE") and pid not in exclude),
                   key=lambda pid: (-role(pid), tu["players"][pid]["name"]))[:n]
    qbs = sorted((pid for pid, p in tu["players"].items()
                  if p["pos"] == "QB" and pid not in exclude and latest in p["weeks"]),
                 key=lambda pid: -(tu["players"][pid]["weeks"][latest]["snap"] or 0))
    return qbs[:1] + skill


def opportunity_by_week(rows: list[dict], pid: str | None, weeks: list[int], fmt: str) -> dict:
    """Opportunity score (expected points from that game's usage) and actual
    points per team week, aligned with `weeks`; None = no usage row."""
    by = {int(r["week"]): r for r in rows if pid and r.get("player_id") == pid}

    def col(key):
        return [round(_f(by[w].get(f"{key}_{fmt}")), 1) if w in by else None for w in weeks]
    return {"weeks": weeks, "opportunity": col("ep"), "points": col("pts")}


def ecr_text(e: dict | None, board: str) -> str:
    """'WR5, tier 1 (experts ranged 3-7, sd 1.4)' or the reason it is missing."""
    if not e or e.get("rank") is None:
        return f"not in FantasyPros' {board} consensus this week (unranked: outside their list)"
    out = f"{board}{e['rank']:.0f}"
    if e.get("tier") is not None:
        out += f", tier {e['tier']:.0f}"
    spread = []
    if e.get("min") is not None and e.get("max") is not None:
        spread.append(f"experts ranged {e['min']:.0f}-{e['max']:.0f}")
    if e.get("sd") is not None:
        spread.append(f"sd {e['sd']:.1f}")
    return out + (f" ({', '.join(spread)})" if spread else "")


def results(games: list[dict], team: str, before_week: int, last: int) -> list[str]:
    """'wk 3 L 7-27 @CHI' for the team's last `last` finished games."""
    out = []
    for g in games:
        if g["week"] >= before_week or team not in (g["home_team"], g["away_team"]):
            continue
        if g.get("home_score") is None or g.get("away_score") is None:
            continue
        home = g["home_team"] == team
        us, them = (g["home_score"], g["away_score"]) if home else (g["away_score"], g["home_score"])
        res = "W" if us > them else "L" if us < them else "T"
        opp = g["away_team"] if home else g["home_team"]
        out.append(f"wk {g['week']} {res} {int(us)}-{int(them)} {'vs ' if home else '@'}{opp}")
    return out[-last:]


def offense_by_week(tc_rows: list[dict], team: str, weeks: list[int]) -> list[str]:
    """'wk 3 pass EPA -0.31 (p12) rush EPA -0.20 (p20) plays 52' per week.
    p = percentile among 2021-2025 team-games, higher is better."""
    out = []
    for r in sorted((r for r in tc_rows if r["team"] == team and int(r["week"]) in weeks),
                    key=lambda r: int(r["week"])):
        def m(key):
            v, pc = r.get(key), r.get(f"{key}_pctl")
            if v in ("", None):
                return "n/a"
            return f"{float(v):+.2f}" + (f" (p{int(float(pc))})" if pc not in ("", None) else "")
        out.append(f"wk {r['week']} pass EPA {m('epa_pass')}, rush EPA {m('epa_rush')}, "
                   f"plays {int(_f(r.get('plays')))}")
    return out


def kickoff_utc(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=EASTERN)).astimezone(timezone.utc)


def et(dt: datetime | None) -> str:
    return dt.astimezone(EASTERN).strftime("%a %m/%d %H:%M ET") if dt else "unknown"


def to_check(player: dict, teammates: list[dict], line: dict | None) -> list[str]:
    """Facts the expert order does not settle, in a fixed order."""
    out = []
    st = player.get("status")
    if st in ("pending", "listed_without_designation") or (
            st == "not_listed" and player.get("designations_published") is False):
        out.append(f"{player['name']}: official designation not out yet ({player.get('final_report') or 'final report date unknown'}).")
    if st in ("unavailable", "unresolved", "identity_unverified", "schedule_unavailable"):
        out.append(f"{player['name']}: official status could not be established ({st}).")
    u = player.get("usage") or {}
    if u.get("no_usage_weeks"):
        out.append(f"{player['name']}: no usage in week(s) {', '.join(map(str, u['no_usage_weeks']))} of the sample.")
    if u.get("partial_weeks"):
        out.append(f"{player['name']}: partial game(s) under {int(PARTIAL_SNAPS * 100)}% snaps in week(s) "
                   f"{', '.join(map(str, u['partial_weeks']))}; their opportunity scores are low for that reason.")
    for t in teammates:
        why = teammate_flag(t)
        if why:
            out.append(f"teammate {why}.")
    if line is None:
        out.append(f"{player['name']}: no line for this game.")
    elif line.get("stale"):
        out.append(f"{player['name']}: line is from a stale source ({line.get('source')}, retrieved {line.get('retrieved_at')}).")
    return out


def teammate_flag(t: dict) -> str | None:
    """Why a teammate with a real role (>= ROLE_SHARE of targets or carries)
    is worth a look, or None. On this week's report, or missing from the
    latest game while not on the report (IR and inactive players are not
    on practice reports, so 'not listed' does not mean he played)."""
    share = max(t.get("target_share") or 0, t.get("carry_share") or 0)
    if share < ROLE_SHARE:
        return None
    head = f"{t['name']} ({t['pos']}, {share:.0%} share)"
    if t.get("status") not in ("not_listed", None):
        return f"{head}: {t.get('report') or t.get('status')}"
    if (t.get("targets") or [0])[-1] is None:
        return (f"{head}: not on this week's report but no usage in week {t['weeks'][-1]}; "
                "IR or inactive players are not listed, verify his status")
    return None


def decide(players: list[dict], now: datetime, ranking: dict | None = None, floor: dict | None = None) -> dict:
    """Apply the order rule. players carry name, pos, status, kickoff_utc
    (datetime or None), locked, ecr (positional {rank, tier} or None) and
    ecr_flx (FLX board entry or None).

    Players at different positions are compared by expert_order.cross_order,
    the same function lineup_recommendation uses: FLX rank where on the board,
    an elite player the truncated FLX board omits ranks above its top, and a
    comparison the data cannot make is NO ANSWER (undecided), never "unranked".
    floor: expert_order.flx_floor of the week's ranking file.

    ranking: the ranking file's state ({ok, problem}, mcp_server._ecr_state).
    A missing or stale ranking file, or no eligible player in the consensus,
    is a refusal: pick None and the reason in plain words. Never an order by name."""
    excluded, eligible = [], []
    for p in players:
        ko = p.get("kickoff_utc")
        if p.get("status") in ("out", "doubtful"):
            excluded.append(f"{p['name']} (officially {p['status']})")
        elif p.get("locked") or (ko and ko <= now):
            excluded.append(f"{p['name']} (game started; lineup locked)")
        else:
            eligible.append(p)

    def rank(p):
        return (p.get("ecr") or {}).get("rank")
    eligible.sort(key=lambda p: (rank(p) is None, rank(p) or 0, p["name"]))
    if not eligible:
        return {"pick": None, "toss_up": False, "excluded": excluded,
                "text": "No eligible player: " + "; ".join(excluded)}
    problem = ranking_problem(ranking, now)
    if problem:
        ranking = {"ok": False, "problem": problem}
    if not ranking["ok"]:
        names = ", ".join(p["name"] for p in eligible)
        text = (f"NO ANSWER: {ranking.get('problem') or 'the expert ranking is unavailable'}. The order rule needs "
                f"this week's expert consensus, so no pick is made between {names} (not alphabetical, not by "
                "another week's ranking).")
        if excluded:
            text += " Excluded: " + "; ".join(excluded) + "."
        return {"pick": None, "toss_up": False, "excluded": excluded, "refused": True, "text": text}
    # One comparison for every pair, the same one lineup_recommendation uses
    # (expert_order.compare): positional rank within a position, the FLX board
    # across positions, a player past the positional limit at his FLX rank.
    import expert_order
    cross = len({p.get("pos") for p in eligible}) > 1 and all(p.get("pos") for p in eligible)
    boards = {"flx": floor} if floor else None
    chosen, kind, _note = expert_order.choose(eligible, None, boards)
    ordered = expert_order.order(eligible, boards)
    tail = (" Excluded: " + "; ".join(excluded) + ".") if excluded else ""
    if kind == "undecided":
        names = ", ".join(p["name"] for p in ordered)
        if all(rank(p) is None and (p.get("ecr_flx") or {}).get("rank") is None for p in eligible):
            text = (f"NO ANSWER: none of {names} is in this week's expert consensus, so nothing orders "
                    "them (no alphabetical pick).")
        else:
            facts = "; ".join(f"{p['name']} ({expert_order.ecr_text(p)})" for p in ordered) if cross else names
            text = f"NO ANSWER: this week's ranks cannot order them. Each player's facts: {facts}."
        return {"pick": None, "toss_up": False, "excluded": excluded, "refused": True, "text": text + tail}
    pick = chosen
    rest = [p for p in ordered if p is not pick]
    toss = kind == "toss_up"
    if cross:
        why = f" (toss-up: the experts do not separate him from {rest[0]['name']})" if toss and rest else ""

        def label(p):
            e, f = p.get("ecr") or {}, p.get("ecr_flx") or {}
            out = f"{p['pos']}{e['rank']:.0f}" + (f" T{e['tier']:.0f}" if e.get("tier") is not None else "") \
                if e.get("rank") is not None else f"{p['pos']} unranked"
            return out + (f", FLX{f['rank']:.0f}" if f.get("rank") is not None else ", off the FLX board")
        text = f"{pick['name']}{why}. Expert order: " + " > ".join(f"{p['name']} {label(p)}" for p in [pick] + rest) + "."
        return {"pick": pick["name"], "toss_up": toss, "excluded": excluded, "refused": False, "text": text + tail}
    if rank(pick) is None and not rest:
        why = " (the only eligible player; he is not in the expert consensus)"
    elif toss and rest:
        why = f" (toss-up: same expert tier as {rest[0]['name']})"
    else:
        why = ""

    def show(p):
        if rank(p) is not None:
            return f"#{rank(p):.0f}" + (f" T{p['ecr']['tier']:.0f}" if p["ecr"].get("tier") is not None else "")
        f = (p.get("ecr_flx") or {}).get("rank")
        return f"FLX{f:.0f} (past the positional list)" if f is not None else "unranked"
    order = " > ".join(f"{p['name']} {show(p)}" for p in [pick] + rest)
    return {"pick": pick["name"], "toss_up": toss, "excluded": excluded, "refused": False,
            "text": f"{pick['name']}{why}. Expert order: {order}." + tail}


def swap_window(players: list[dict], pick: str | None) -> str | None:
    """Can the pick still be benched for each alternative after his inactives?
    Inactives come about 90 minutes before kickoff; a player whose game has
    started cannot be moved into the lineup."""
    p = next((x for x in players if x["name"] == pick), None)
    if not p or not p.get("kickoff_utc"):
        return None
    inactive = p["kickoff_utc"] - INACTIVES_LEAD
    bits = []
    for alt in players:
        if alt is p or not alt.get("kickoff_utc"):
            continue
        if alt["kickoff_utc"] > inactive:
            bits.append(f"{p['name']}'s inactives ({et(inactive)}) come before {alt['name']} kicks off "
                        f"({et(alt['kickoff_utc'])}): you can still swap to {alt['name']} if {p['name']} is inactive.")
        else:
            bits.append(f"{alt['name']} kicks off ({et(alt['kickoff_utc'])}) before {p['name']}'s inactives "
                        f"({et(inactive)}): if {p['name']} is a late scratch, {alt['name']} can no longer be swapped in.")
    return " ".join(bits) or None
