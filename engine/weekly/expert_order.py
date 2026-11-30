"""Lineup and shortlist ordering from evidence the owner allows, no projections.

The owner's standing rule: never use ESPN projections or ESPN "value" for
advice and never cite a model projection. Allowed: Vegas lines and implied
totals, the FantasyPros expert rank and tier for the decision week, past
opportunity scores (what a player's past usage was worth; not a forecast),
official injury reports, roster %. In the 2026 season log "start the higher
expert rank" beat the actual lineups, and expert rank beat usage expected
points on within-position rank in 13 of 16 position-weeks, so expert order is
the default here.

Pure functions. mcp_server attaches the facts to each ESPN row
(`ecr` positional, `ecr_flx` FantasyPros' FLX board, `past`, `matchup`,
`flags`) and strips `espn_proj` / `proj` / `value` before anything is shown.

ONE comparison, `compare(a, b, boards)`, decides every pair; start_sit,
lineup_recommendation (expert_lineup), the candidate order (`order`) and the
slot choice (`choose`) are all derived from it. Its rules are the table in
compare's docstring. Slot rules on top of it:
  * the candidates are the available, eligible, unlocked players; an
    unbeaten candidate set of one takes the slot; a current occupant who is
    not beaten stays (a toss-up or undecided rival never moves him);
  * an occupant who is beaten is replaced; if several unbeaten candidates
    cannot be ordered among themselves the slot is still filled ("filled,
    order undecided": the one of them that beats the occupant, same position
    first) -- a slot is never left empty while an available eligible player
    exists, and a beaten occupant is never kept;
  * no usable ranking at all is NO ANSWER: the current lineup is kept and no
    move is proposed (lineup_lint has the fixes that need no ranking);
  * unavailable = on bye, no NFL team, or ESPN Out/IR/suspended. Locked
    players keep their slot. Kickoff-flexible slot labels come from
    advisor.reslot_by_kickoff (docs/LINEUP-SLOTTING.md).
"""
from __future__ import annotations

import advisor
from common import ESPN_SLOTS, NON_STARTING_SLOTS

UNAVAILABLE_TAGS = {"OUT", "INJURY_RESERVE", "SUSPENSION"}
FLX_POS = {"RB", "WR", "TE"}
POS_ORDER = ["QB", "RB", "WR", "TE", "K", "DST"]
HIDDEN = ("espn_proj", "proj", "value", "injury_mult", "sources", "surplus")


def clean(p: dict) -> dict:
    """The row without any projection field: what output and ordering may see."""
    return {k: v for k, v in p.items() if k not in HIDDEN}


def rank(p: dict, board: str | None = None) -> float | None:
    e = p.get("ecr_flx") if board == "FLX" else p.get("ecr")
    return (e or {}).get("rank")


def tier(p: dict, board: str | None = None) -> float | None:
    e = p.get("ecr_flx") if board == "FLX" else p.get("ecr")
    return (e or {}).get("tier")


def available(p: dict) -> bool:
    return bool(p.get("team")) and "BYE" not in (p.get("flags") or []) \
        and (p.get("injury") or "ACTIVE") not in UNAVAILABLE_TAGS


def ecr_text(p: dict) -> str:
    r, t = rank(p), tier(p)
    pos = p.get("pos") or ""
    out = f"ECR {pos}{r:.0f}" + (f" T{t:.0f}" if t is not None else "") if r is not None \
        else f"ECR {pos}: not ranked this week"
    if pos in FLX_POS and rank(p, "FLX") is not None:
        out += f", FLX{rank(p, 'FLX'):.0f}"
    return out


def past_text(p: dict) -> str:
    past = p.get("past") or {}
    if past.get("ewma_ep") is None:
        return "past opportunity: none on file"
    last = ""
    if past.get("last_ep") is not None:
        last = f"; last game {past['last_ep']:.1f} opp / {past.get('last_pts') or 0:.1f} pts"
    return f"past opportunity {past['ewma_ep']:.1f} (usage EP, recent games weighted; past usage, not a forecast){last}"


def facts(p: dict, with_past: bool = True) -> str:
    """One line of allowed facts. Never a projection, never ESPN's value."""
    m = p.get("matchup") or {}
    game = (f"{'vs ' if m.get('home') else '@'}{m.get('opp')} implied {m.get('imp_own')} "
            f"({advisor.kickoff_label(p)})") if m else "no line on file"
    bits = [f"{p['name']:24} {p['pos']:3} {p.get('team') or '?':4} {p.get('slot_name') or '':6}",
            f"id={p['id']}" if p.get("id") is not None else "", ecr_text(p), game]
    if with_past:
        bits.append(past_text(p))
    if p.get("pct_owned") is not None:
        bits.append(f"rostered {p['pct_owned']}% ({p.get('pct_change', 0):+.1f})")
    if p.get("flags"):
        bits.append("[" + ", ".join(p["flags"]) + "]")
    return "  ".join(b for b in bits if b)


def shortlist_key(p: dict):
    """Expert rank where ranked, then past opportunity, then roster % and its change."""
    r = rank(p)
    past = (p.get("past") or {}).get("ewma_ep")
    return (r is None, r or 0.0, past is None, -(past or 0.0), -(p.get("pct_owned") or 0.0),
            -(p.get("pct_change") or 0.0), str(p.get("id")))


INF = float("inf")


def flx_floor(ecr_rows: list[dict]) -> dict:
    """What the week's FLX board covers, from the ranking file rows (the
    `boards["flx"]` argument of compare):
      starts_at / ends_at  lowest and highest FLX rank on the board;
      pos  {P: [(positional rank, FLX rank, FLX tier)]} for every player of
           position P who is on the FLX board, by positional rank.
    The keyless FantasyPros bucket's FLX file covers about ranks 20-95
    (fftiers.py): the elite are above it and deep players below it, so
    absence from it is never read as 'below it' on its own."""
    import re

    def norm(n):
        n = re.sub(r"[.'’]", "", (n or "").lower())
        return re.sub(r"\s+(jr|sr|ii|iii|iv|v)$", "", n.strip())

    def num(v):
        try:
            x = float(v)
        except (TypeError, ValueError):
            return None
        return x if x == x and x not in (INF, -INF) else None
    flx = {}
    for r in ecr_rows:
        if r.get("pos") == "FLX" and num(r.get("rank_ecr")) is not None:
            flx[norm(r.get("name"))] = (num(r["rank_ecr"]), num(r.get("tier")))
    out = {"starts_at": min((v[0] for v in flx.values()), default=None),
           "ends_at": max((v[0] for v in flx.values()), default=None), "pos": {}}
    for r in ecr_rows:
        f = flx.get(norm(r.get("name")))
        pr = num(r.get("rank_ecr"))
        if r.get("pos") in FLX_POS and f and pr is not None:
            out["pos"].setdefault(r["pos"], []).append((pr, f[0], f[1]))
    for v in out["pos"].values():
        v.sort()
    return out


def _usable(p: dict, boards: dict | None, board: str | None = None) -> bool:
    ok = (boards or {}).get("ok")
    if ok is None:
        return True
    return bool(ok.get("FLX" if board == "FLX" else p.get("pos")))


def _rank(p, boards, board=None):
    return rank(p, board) if _usable(p, boards, board) else None


def _tier(p, boards, board=None):
    return tier(p, board) if _usable(p, boards, board) else None


def interval(p: dict, boards: dict | None) -> tuple[float, float] | None:
    """Where p sits on the FLX scale: (lo, hi), best and worst possible FLX rank,
    closed. For his position's on-board players (positional rank r_i, FLX f_i):
      U(r) = max f_i with r_i <= r   (he is no better than those ranked above him)
      L(r) = min f_i with r_i >= r   (and no worse than those ranked below him)
    On the board: [L(r), U(r)] (his own FLX, widened where the board orders his
    position against its own positional ranks). Off the board: between U and L
    (widened the same way if they cross); above all of them = above the board's
    top (< starts_at); below all of them, or not positionally ranked = below the
    board's bottom (> ends_at). On the FLX board but past the positional
    board's limit (no positional rank): exactly his FLX rank. lo and hi never decrease as positional rank gets
    worse, so the order from intervals never contradicts positional rank and has
    no cycles. None = no usable FLX board, or none of his position is on it."""
    b = (boards or {}).get("flx")
    if not b or not _usable(p, boards, "FLX") or not b.get("starts_at"):
        return None
    pts = b["pos"].get(p.get("pos")) or []
    r, f0 = _rank(p, boards), _rank(p, boards, "FLX")
    if r is None and f0 is not None:
        return f0, f0                                  # on the FLX board, past the positional board's limit
    if not pts:
        return None
    if r is None:
        return b["ends_at"] + 0.5, INF                 # not ranked anywhere: below the board
    up = max([fi for ri, fi, _ in pts if ri <= r], default=-INF)
    low = min([fi for ri, fi, _ in pts if ri >= r], default=INF)
    if _rank(p, boards, "FLX") is not None:
        f = _rank(p, boards, "FLX")
        return min(low, f), max(up, f)
    lo, hi = min(up, low), max(up, low)
    if up == -INF:                                     # nobody of his position ranked above him on it
        lo, hi = -INF, min(low, b["starts_at"]) - 0.5  # above the board's top
    if low == INF:                                     # nobody ranked below him on it
        lo, hi = max(up, b["ends_at"]) + 0.5, INF      # below the board's bottom
    return lo, hi


def compare(a: dict, b: dict, boards: dict | None = None) -> str:
    """'a' (a better), 'b', 'toss_up' or 'undecided'. The only comparison.

    boards = {"ok": {"QB".."DST", "FLX": usable?}, "flx": flx_floor(rows)};
    a board that is not usable counts as absent.

    | case                                         | result                          |
    |----------------------------------------------|---------------------------------|
    | same position, both ranked, same tier        | toss_up                         |
    | same position, both ranked                   | better positional rank          |
    | same position, one ranked                    | the ranked one                  |
    | same position, neither ranked                | undecided                       |
    | same position, one past the positional       | by FLX standing (intervals):    |
    |   board's limit but on the FLX board         | his FLX rank, never 'unranked'  |
    | different positions, no usable FLX board     | undecided                       |
    | both on the FLX board, same FLX tier         | toss_up                         |
    | both on the FLX board                        | better FLX rank (undecided only |
    |                                              | where the board contradicts its |
    |                                              | own positional order)           |
    | off the board, above his position's best     | above the board's top: beats    |
    |   on-board player                            | every on-board player           |
    | off the board, below his position's worst    | below the board's bottom: loses |
    |   on-board player (or not ranked at all)     | to every on-board player        |
    | off the board inside his position's range    | placed between his position's   |
    |                                              | neighbours on the board; where  |
    |                                              | that interval overlaps the other|
    |                                              | player: undecided               |
    | two above (or two below) at diff. positions  | undecided                       |
    Every cross-position result comes from comparing intervals(): it is
    antisymmetric, has no cycles, and never contradicts positional rank."""
    if a.get("pos") == b.get("pos"):
        ra, rb = _rank(a, boards), _rank(b, boards)
        if ra is None or rb is None:
            # A player on the FLX board but past the positional board's limit is
            # placed at his FLX rank (interval), never as 'unranked'.
            ia, ib = interval(a, boards), interval(b, boards)
            if (_rank(a, boards, "FLX") is not None or _rank(b, boards, "FLX") is not None) \
                    and ia is not None and ib is not None:
                fa, fb = _rank(a, boards, "FLX"), _rank(b, boards, "FLX")
                if fa is not None and fb is not None and _tier(a, boards, "FLX") is not None \
                        and _tier(a, boards, "FLX") == _tier(b, boards, "FLX"):
                    return "toss_up"
                return "a" if ia[1] < ib[0] else "b" if ib[1] < ia[0] else "undecided"
            if ra is None and rb is None:
                return "undecided"
            return "a" if rb is None else "b"
        ta, tb = _tier(a, boards), _tier(b, boards)
        if ta is not None and ta == tb:
            return "toss_up"
        return "a" if ra < rb else "b" if rb < ra else "toss_up"
    ia, ib = interval(a, boards), interval(b, boards)
    if ia is None or ib is None:
        return "undecided"
    fa, fb = _rank(a, boards, "FLX"), _rank(b, boards, "FLX")
    if fa is not None and fb is not None:
        ta, tb = _tier(a, boards, "FLX"), _tier(b, boards, "FLX")
        if ta is not None and ta == tb:
            return "toss_up"
    if ia[1] < ib[0]:
        return "a"
    if ib[1] < ia[0]:
        return "b"
    return "undecided"


def _unbeaten(cands: list[dict], boards) -> list[dict]:
    return [c for c in cands if not any(o is not c and compare(o, c, boards) == "a" for o in cands)]


def order(cands: list[dict], boards: dict | None = None) -> list[dict]:
    """Best-first order that never contradicts compare: repeatedly take the
    unbeaten candidates (ties among them listed by FLX standing, then positional rank)."""
    def show(c):
        # Among candidates compare() cannot separate: FLX rank where on the board,
        # else the best FLX standing he could have, then positional rank.
        f = _rank(c, boards, "FLX")
        iv = interval(c, boards)
        place = f if f is not None else (iv[0] if iv else INF)
        return (place, _rank(c, boards) is None, _rank(c, boards) or 0.0, c["name"])
    left, out = list(cands), []
    while left:
        top = _unbeaten(left, boards) or left
        top.sort(key=show)
        out += top
        left = [c for c in left if not any(c is t for t in top)]
    return out


def choose(cands: list[dict], occupant: dict | None, boards: dict | None = None) -> tuple[dict | None, str, str | None]:
    """(chosen, kind, note). kind: 'decided', 'toss_up' (experts do not separate
    the best; the occupant, or the first listed, is kept), 'undecided' (the best
    cannot be ordered: the occupant stays if nobody beats him; otherwise the slot
    is filled with one of the unbeaten, labelled) or 'empty' (no candidate)."""
    if not cands:
        return None, "empty", None
    top = order(_unbeaten(cands, boards), boards)
    occ = next((c for c in cands if occupant is not None and c is occupant), None)
    names = lambda xs: " / ".join(f"{c['name']} ({ecr_text(c)})" for c in xs)   # noqa: E731
    if occ is not None and any(occ is t for t in top):
        rivals = [t for t in top if t is not occ]
        if not rivals:
            return occ, "decided", None
        kinds = {compare(occ, t, boards) for t in rivals}
        kind = "undecided" if "undecided" in kinds else "toss_up"
        return occ, kind, f"{kind.replace('_', '-')}: {names([occ] + rivals)}; kept {occ['name']}"
    if len(top) == 1:
        return top[0], "decided", None
    pair_kinds = {compare(x, y, boards) for i, x in enumerate(top) for y in top[i + 1:]}
    if pair_kinds <= {"toss_up"}:
        # One tie-break everywhere (start_sit too): positional rank within a position.
        if len({t.get("pos") for t in top}) == 1:
            top = sorted(top, key=lambda t: (_rank(t, boards) is None, _rank(t, boards) or 0.0, t["name"]))
        return top[0], "toss_up", f"toss-up: {names(top)}; took {top[0]['name']}"
    pool = [t for t in top if occ is not None and compare(t, occ, boards) == "a"] or top
    # Which of the unorderable to start is not an expert call: same position as the
    # beaten occupant first, then positional rank, past opportunity, roster % (all
    # shown), never a projection. The note says the order is undecided.
    pool.sort(key=lambda t: (occ is None or t.get("pos") != occ.get("pos"), _rank(t, boards) is None,
                             _rank(t, boards) or 0.0, -((t.get("past") or {}).get("ewma_ep") or 0.0),
                             -(t.get("pct_owned") or 0.0), t["name"]))
    return pool[0], "undecided", (f"filled, order undecided between {names(top)}; started {pool[0]['name']}"
                                  + (f" (beats {occ['name']})" if occ is not None else ""))


def cross_order(cands: list[dict], boards: dict | None) -> tuple[list[dict], str | None]:
    """(order, reason it cannot be decided or None) for a start/sit style question.
    `boards` may also be a bare flx_floor dict (treated as all boards usable)."""
    if boards is not None and "flx" not in boards and "ok" not in boards:
        boards = {"flx": boards}
    top = order(_unbeaten(cands, boards), boards)
    if len(top) > 1 and {compare(x, y, boards) for i, x in enumerate(top) for y in top[i + 1:]} - {"toss_up"}:
        return order(cands, boards), ("cannot be ordered from this week's ranks: "
                                      + ", ".join(f"{c['name']} ({ecr_text(c)})" for c in top))
    return order(cands, boards), None


def expert_lineup(players: list[dict], slots: dict[int, int], ok_boards: dict[str, bool],
                  floor: dict | None = None) -> dict:
    """Assign starters by compare(). ok_boards: board ('QB'..'DST', 'FLX') -> usable.
    floor: flx_floor of the week's file. Returns {starters [(slot, player|None)],
    bench, moves, notes [str], undecided [str], no_answer [slot labels]}."""
    slot_list: list[int] = []
    for s, n in sorted(slots.items()):
        if s not in NON_STARTING_SLOTS:
            slot_list += [s] * int(n)
    if not any(ok_boards.values()):
        # No usable ranking: NO ANSWER for every slot. No moves at all (not even
        # timing swaps or bye benchings): lineup_lint lists the fixes that need no
        # ranking, with its own token.
        starters = [(p["slot"], p) for p in players if p.get("slot") in slot_list]
        bench = [p for p in players if p.get("slot") not in slot_list]
        return {"starters": starters, "bench": bench, "moves": [], "no_answer": ["every slot"], "notes": [
            "NO ANSWER for every slot: no usable expert ranking this week; current lineup kept, no moves proposed. "
            "lineup_lint(week) lists fixes that need no ranking (byes, official Out) with its own token"],
            "undecided": []}
    boards = {"ok": dict(ok_boards), "flx": floor if ok_boards.get("FLX") else None}
    slot_list.sort(key=lambda s: (s not in advisor.DEDICATED, advisor.SLOT_OPENNESS.get(s, 1), s))
    assign: list[dict | None] = [None] * len(slot_list)
    used: set = set()
    for p in players:                                   # locked starters keep their slot
        if p.get("locked") and p.get("slot") in slot_list:
            for i, s in enumerate(slot_list):
                if s == p["slot"] and assign[i] is None:
                    assign[i] = p
                    used.add(p["id"])
                    break
    current = {}
    for p in players:
        if p.get("slot") in slot_list and not p.get("locked"):
            current.setdefault(p["slot"], []).append(p)
    notes, undecided, no_answer = [], [], []
    toss_notes: list[tuple[str, list]] = []
    for i, s in enumerate(slot_list):
        if assign[i] is not None:
            continue
        label = ESPN_SLOTS.get(s, str(s))
        cands = [p for p in players if p["id"] not in used and not p.get("locked") and available(p)
                 and s in (p.get("eligible_slots") or ())]
        occupant = next((p for p in current.get(s, []) if p["id"] not in used and any(p is c for c in cands)), None)
        need = [advisor.DEDICATED[s]] if s in advisor.DEDICATED else (
            ["FLX"] + sorted({c["pos"] for c in cands}))
        missing = [b for b in need if not ok_boards.get(b)]
        chosen, kind, note = choose(cands, occupant, boards)
        if missing and s in advisor.DEDICATED:
            no_answer.append(label)
            if occupant is None and chosen is not None:
                note = f"NO ANSWER (no usable {missing[0]} ranking); slot filled with {chosen['name']}, order undecided"
            else:
                chosen, note = occupant, f"NO ANSWER (no usable {missing[0]} ranking); {occupant['name'] if occupant else 'slot'} kept"
            notes.append(f"{label}: {note}")
        elif kind == "undecided":
            undecided.append(f"{label}: {note}")
        elif kind == "toss_up":
            tied = [c for c in cands if c is chosen or compare(chosen, c, boards) == "toss_up"]
            toss_notes.append((f"{label}: {note}", tied))
        elif note:
            notes.append(f"{label}: {note}")
        elif chosen is not None and _rank(chosen, boards) is None and chosen is not occupant:
            notes.append(f"{label}: filled with {chosen['name']}, the only available candidate (not in the "
                         "expert ranking; order undecided)")
        if missing and s not in advisor.DEDICATED:
            no_answer.append(f"{label} (no usable {', '.join(missing)} ranking: cross-position order undecided)")
        if chosen is not None:
            assign[i] = chosen
            used.add(chosen["id"])
        elif not cands:
            notes.append(f"{label}: HOLE -- no available eligible player (bye / Out / IR); lineup_lint will name it")
    starters = list(zip(slot_list, assign))
    started_ids = {p["id"] for _, p in starters if p}
    # A toss-up note only matters when someone in the tie sits.
    notes += [n for n, tied in toss_notes if not all(t["id"] in started_ids for t in tied)]
    by_rank = {p["id"]: s for s, p in starters if p}
    starters = advisor.reslot_by_kickoff(starters)
    moves = advisor._moves(players, starters, slots)
    for m in moves:
        m["timing"] = by_rank.get(m["player_id"], m["to_slot"]) != m["to_slot"]
    bench = [p for p in players if p["id"] not in {q["id"] for _, q in starters if q}]
    return {"starters": starters, "bench": bench, "moves": moves, "notes": notes, "undecided": undecided,
            "no_answer": no_answer}
