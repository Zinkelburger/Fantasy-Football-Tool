"""Line-for-line Python port of the draft card's top recommendation
(webapp/app.js cardEngine() as of rules version 2026-11-30.1: board
order plus per-switch gates, on the clock), and a league-sim strategy
that drafts with it.

Pure part: card_top(players, picks, mine, settings, cfg) takes the same
plain data the app's cardEngine gets and returns the name the card would
put first ('D/ST' / 'Kicker' for the forced K/D-ST placeholders, None if
the app would return no top). card_top_fast is a twin that scans the
ordered board and stops early; the simulation drafts with it. xcheck.py
runs the real app under node on the same inputs and requires all three
to agree.

cfg (one gate configuration; to_rules() turns it into the app's
data/draft_rules.json switches):
  fill        fill_starting_slots on/off
  tail        its K/D-ST tail, ('DST', 'K') (shipped) or () (never K/D-ST)
  backup_qb   None | 'never' (no_backup_qb_first, whileSlotOpen false)
              | 'open' (whileSlotOpen true) | a round: hold until that
              round (port-only, the app cannot express it)
  backup_te   the same for no_backup_te_first
  qb_floor    0 (off) or the no_qb_before_round round
  deadline    None or the qb_by_round round
  te_deadline None or the te_by_round round
  te_gate     None or (lo, hi) rounds for te_rounds_held_before_price
  caps        roster_caps on/off (QB 2, RB 6, WR 6, TE 2)
  unranked    unranked_not_first on/off
  k_board     port-only: kickers sit on the board at their price
"""
import math

STARTER_SLOTS = {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "K": 1, "DST": 1}
FLEX_POSITIONS = ("RB", "WR")
APP_CAPS = {"QB": 2, "RB": 6, "WR": 6, "TE": 2}
SLATE = {"RB": 3, "WR": 3, "QB": 2, "TE": 2}       # rules.card.slate
OPEN_SLOT_POSITIONS = ("QB", "RB", "WR", "TE", "FLEX")
UNPRICED = 250
# ESPN position limits of the owner's league (settings.rosterSettings.
# positionLimits in data/espn/league_2025.json): the only hard constraint.
ESPN_LIMITS = {"QB": 4, "RB": 8, "WR": 8, "TE": 3, "K": 3, "DST": 3}

PLAIN = dict(fill=False, tail=("DST", "K"), backup_qb=None, backup_te=None, qb_floor=0,
             deadline=None, te_deadline=None, te_gate=None, caps=False, unranked=False,
             k_board=False, board="repo")
# board (port-only, a data choice, not a rules switch): which price orders
# the hero's board. 'repo' = the simulator's season ADP (FFC; 2025
# FantasyPros), as every other arm; 'ffc' / 'espn' / 'mean' = the ADP-source
# study's draft-time FFC, ESPN, or mean(FFC, ESPN) with whichever exists
# (board_prices.json, 2020-2025 only).


def cfg_of(**kw):
    """A gate configuration. backup=X sets both backup_qb and backup_te."""
    if "backup" in kw:
        b = kw.pop("backup")
        kw.setdefault("backup_qb", b if not isinstance(b, (tuple, list)) else b[0])
        kw.setdefault("backup_te", b if not isinstance(b, (tuple, list)) else b[1])
    bad = set(kw) - set(PLAIN)
    if bad:
        raise ValueError(f"unknown gate keys {bad}")
    c = dict(PLAIN)
    c.update(kw)
    c["tail"] = tuple(c["tail"])
    if c["te_gate"] is not None:
        c["te_gate"] = tuple(c["te_gate"])
    return c


def app_expressible(cfg) -> bool:
    return (not cfg["k_board"] and cfg.get("board", "repo") == "repo" and cfg["backup_qb"] in (None, "never", "open")
            and cfg["backup_te"] in (None, "never", "open"))


# ---------------------------------------------------------------- JS math
def js_round(x: float) -> float:
    """Math.round: half rounds toward +infinity."""
    return math.floor(x + 0.5)


def r1(x: float) -> float:
    v = js_round(x * 10) / 10
    return 0 if v == 0 else v


def snake_team(pick: int, teams: int) -> int:
    rnd = math.ceil(pick / teams)
    idx = (pick - 1) % teams
    return idx + 1 if rnd % 2 == 1 else teams - idx


def next_pick_for_team(team: int, teams: int, made: int) -> int:
    n = made + 1
    while snake_team(n, teams) != team:
        n += 1
    return n


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v


def _eff(p):
    v = p.get("price")
    return v if _is_num(v) and v > 0 else UNPRICED


def _price_src(p):
    """app.js priceSourceOf()."""
    if p.get("priceSrc"):
        return p["priceSrc"]
    rn = p.get("rankNum")
    return "board" if _is_num(rn) and rn < 9999 else "none"


def pos_word(pos):
    """app.js posWord()."""
    return "D/ST" if pos == "DST" else "flex" if pos == "FLEX" else pos


def any_label(pos):
    """The app's generic row when a forced open slot has nobody left on the
    board (app.js cardEngine, 'Any <pos>')."""
    return f"Any {pos_word(pos)}"


def _backup_blocks(mode, have, starters_pos, n_open_slots, rnd):
    """backupGate(): None (switch off) / 'never' / 'open' / a hold round."""
    if mode is None or have < (starters_pos or 1):
        return False
    if mode == "never":
        return True
    if mode == "open":
        return n_open_slots > 0
    return rnd < mode                      # port-only: hold until round `mode`


# ---------------------------------------------------------------- the card
def card_top(players, picks, mine, settings, cfg):
    """players: [{name, pos, team, price, priceSrc}] (the whole board of
    the loaded format); picks: [{name, pos}] in draft order; mine:
    [{name, pos}]; settings: {teams, rounds, slot, starters?, flex?}."""
    teams, rounds, slot = settings["teams"], settings["rounds"], settings["slot"]
    total = teams * rounds
    starters = dict(STARTER_SLOTS)
    starters.update(settings.get("starters") or {})
    flex_slots = 1 if settings.get("flex") is None else settings["flex"]

    # byPrice: eff, then name (JS string order == Python's for BMP names)
    plist = sorted(players, key=lambda p: (_eff(p), p["name"]))
    by_name = {}
    for p in plist:
        by_name[p["name"]] = p          # Map(...): the last one wins
    norm = lambda pos: "DST" if pos == "DEF" else pos
    picks = [{"name": x["name"], "pos": norm(x.get("pos") or "UNK")} for x in picks]
    mine = [{"name": x["name"], "pos": norm(x.get("pos") or "UNK")} for x in mine]
    taken = {x["name"] for x in picks} | {x["name"] for x in mine}
    made = len(picks)
    if not (isinstance(slot, int) and 1 <= slot <= teams):
        return None
    N = next_pick_for_team(slot, teams, made)
    if made >= total or N > total:
        return None
    if N != made + 1:
        raise ValueError("card_top ports the on-the-clock card only")
    rnd = math.ceil(N / teams)
    my_left = sum(1 for n in range(N, total + 1) if snake_team(n, teams) == slot)
    my_counts = {}
    for m in mine:
        if m["pos"] != "UNK":
            my_counts[m["pos"]] = my_counts.get(m["pos"], 0) + 1
    cnt = lambda pos: my_counts.get(pos, 0)
    avail = [p for p in plist if p["name"] not in taken]
    at_pick = avail                    # on the clock: nobody picks before you

    flex_bodies = sum(cnt(pos) for pos in FLEX_POSITIONS)
    flex_open = flex_bodies < sum(starters.get(pos, 0) for pos in FLEX_POSITIONS) + flex_slots
    open_slots = [pos for pos in OPEN_SLOT_POSITIONS
                  if (flex_open if pos == "FLEX" else cnt(pos) < starters.get(pos, 0))]

    rooms = {}
    for p in plist:
        rooms.setdefault(f"{p.get('team')}|{p['pos']}", []).append(p)
    room_of = lambda p: rooms.get(f"{p.get('team')}|{p['pos']}", [p])
    cuff_of = {}
    for m in sorted(mine, key=lambda m: m["name"]):
        p = by_name.get(m["name"])
        if not p or p["pos"] != "RB":
            continue
        r = room_of(p)
        i = next((k for k, q in enumerate(r) if q is p), -1)
        nxt = r[i + 1] if 0 <= i + 1 < len(r) else None
        if nxt:
            cuff_of[nxt["name"]] = p["name"]

    te_zone = cfg["te_gate"]
    qb_from = cfg["qb_floor"] or 0
    memo = {}

    def row_for(p):
        """playerGates(): every enabled player gate that holds him back."""
        if p["name"] in memo:
            return memo[p["name"]]
        pos = p["pos"]
        gates = []
        if pos == "QB" and _backup_blocks(cfg["backup_qb"], cnt("QB"), starters.get("QB", 0), len(open_slots), rnd):
            gates.append("no_backup_qb_first")
        if pos == "TE" and _backup_blocks(cfg["backup_te"], cnt("TE"), starters.get("TE", 0), len(open_slots), rnd):
            gates.append("no_backup_te_first")
        if qb_from and pos == "QB" and rnd < qb_from:
            gates.append("no_qb_before_round")
        if cfg["unranked"] and _price_src(p) != "board":
            gates.append("unranked_not_first")
        if cfg["caps"] and APP_CAPS.get(pos) and cnt(pos) >= APP_CAPS[pos]:
            gates.append("roster_caps")
        if te_zone and pos == "TE" and te_zone[0] <= rnd <= te_zone[1] and N < _eff(p):
            gates.append("te_rounds_held_before_price")
        row = {"name": p["name"], "pos": pos, "price": r1(p["price"]) if _is_num(p.get("price")) else None,
               "gates": gates}
        memo[p["name"]] = row
        return row

    # order(): row price (r1-rounded; null = unpriced), then name.
    key = lambda r: (r["price"] if r["price"] is not None else UNPRICED, r["name"])

    quotas = dict(SLATE)
    if cfg["k_board"]:
        quotas["K"] = 1
    all_rows = sorted((row_for(p) for p in at_pick if p["pos"] in quotas or p["pos"] in starters), key=key)
    chosen, per = {}, {}
    for row in all_rows:
        if row["pos"] not in quotas or per.get(row["pos"], 0) >= quotas[row["pos"]]:
            continue
        per[row["pos"]] = per.get(row["pos"], 0) + 1
        chosen[row["name"]] = row
    for name in cuff_of:
        p = by_name.get(name)
        if p and name not in taken:
            chosen[name] = row_for(p)
    rows = sorted(chosen.values(), key=key)

    tail = list(cfg["tail"])
    opn = {}
    for pos in ["QB", "RB", "WR", "TE"] + tail:
        n = starters.get(pos, 0) - cnt(pos)
        if n > 0:
            opn[pos] = n
    flex_extra = sum(max(0, cnt(pos) - starters.get(pos, 0)) for pos in FLEX_POSITIONS)
    if flex_slots - flex_extra > 0:
        opn["FLEX"] = flex_slots - flex_extra
    open_total = sum(opn.values())
    field_open = [pos for pos in ("QB", "RB", "WR", "TE", "FLEX") if opn.get(pos)]
    tail_open = [pos for pos in tail if opn.get(pos)]
    fillable = lambda r: opn.get(r["pos"], 0) > 0 or (opn.get("FLEX", 0) > 0 and r["pos"] in FLEX_POSITIONS)
    fills = {}
    for pos in ("QB", "RB", "WR", "TE"):
        if not opn.get(pos):
            continue
        best = next((r for r in all_rows if r["pos"] == pos), None)
        if best:
            fills[best["name"]] = pos
    if opn.get("FLEX") and not opn.get("RB") and not opn.get("WR"):
        best = next((r for r in all_rows if r["pos"] in FLEX_POSITIONS), None)
        if best and best["name"] not in fills:
            fills[best["name"]] = "flex"
    for name in fills:
        if name not in chosen:
            rows.append(next(r for r in all_rows if r["name"] == name))
    rows.sort(key=key)

    forced_on = cfg["fill"] and open_total > 0 and my_left <= open_total   # gateFillStartingSlots
    can = lambda r: not r["gates"]

    def pick_among(cands):
        return next((r for r in cands if can(r)), None) or (cands[0] if cands else None)

    deadlines = []                                                           # deadlinePositions
    if not forced_on:
        if cfg["deadline"] and opn.get("QB", 0) > 0 and rnd >= cfg["deadline"]:
            deadlines.append("QB")
        if cfg["te_deadline"] and opn.get("TE", 0) > 0 and rnd >= cfg["te_deadline"]:
            deadlines.append("TE")
    if forced_on and field_open:
        top = pick_among([r for r in all_rows if fillable(r)])
        if not top:                     # nobody left at an open slot: generic row
            return any_label(field_open[0])
    elif forced_on:
        return "D/ST" if tail_open[0] == "DST" else "Kicker"
    elif deadlines:
        top = pick_among([r for r in all_rows if r["pos"] == deadlines[0]])
    else:
        top = next((r for r in all_rows if can(r)), None)
        if not top:
            only_unpriced = lambda r: r["gates"] and all(g == "unranked_not_first" for g in r["gates"])
            top = next((r for r in all_rows if only_unpriced(r)), None)
        if not top:
            top = rows[0] if rows else None
    return top["name"] if top else None


def to_rules(base_rules: dict, cfg) -> dict:
    """The app's rules object for a gate configuration: every gate not in
    cfg off. Raises KeyError when the app has no switch the cfg needs
    (the cross-check reports that as drift)."""
    import copy
    if not app_expressible(cfg):
        raise ValueError("port-only configuration")
    r = copy.deepcopy(base_rules)
    by = {x["id"]: x for x in r["rules"]}

    def need(rid):
        if rid not in by:
            raise KeyError(rid)
        g = by[rid]
        g["enabled"] = True
        g.setdefault("params", {})
        return g["params"]
    for x in r["rules"]:
        if x.get("kind") in ("term", "gate"):
            x["enabled"] = False
    r.setdefault("card", {})["conflictsDemote"] = False
    r["card"]["slate"] = dict(SLATE)
    r["card"]["openSlotPositions"] = list(OPEN_SLOT_POSITIONS)
    r["card"]["unpricedAt"] = UNPRICED
    if cfg["fill"]:
        need("fill_starting_slots")["tail"] = list(cfg["tail"])
    if cfg["backup_qb"]:
        need("no_backup_qb_first")["whileSlotOpen"] = cfg["backup_qb"] == "open"
    if cfg["backup_te"]:
        need("no_backup_te_first")["whileSlotOpen"] = cfg["backup_te"] == "open"
    if cfg["qb_floor"]:
        need("no_qb_before_round")["round"] = cfg["qb_floor"]
    if cfg["deadline"]:
        need("qb_by_round")["round"] = cfg["deadline"]
    if cfg["te_deadline"]:
        need("te_by_round")["round"] = cfg["te_deadline"]
    if cfg["te_gate"]:
        need("te_rounds_held_before_price")["rounds"] = list(cfg["te_gate"])
    if cfg["caps"]:
        need("roster_caps")["caps"] = dict(APP_CAPS)
    if cfg["unranked"]:
        need("unranked_not_first")
    return r


# ------------------------------------------------------------ fast twin
class SeasonBoard:
    """Per-season precomputation for card_top_fast: the board in the
    card's row order (r1 price, then name), each player's room successor
    (handcuffs), positions. Built once per season."""

    def __init__(self, players):
        by_price = sorted(players, key=lambda p: (_eff(p), p["name"]))
        self.next_in_room = {}
        last = {}
        for p in by_price:
            k = f"{p.get('team')}|{p['pos']}"
            if k in last:
                self.next_in_room[last[k]] = p["name"]
            last[k] = p["name"]
        self.rows = []
        for p in players:
            rp = r1(p["price"]) if _is_num(p.get("price")) else None
            self.rows.append((rp if rp is not None else UNPRICED, p["name"], p["pos"], _eff(p),
                              _price_src(p) != "board"))
        self.rows.sort(key=lambda t: (t[0], t[1]))
        self.pos_of = {p["name"]: p["pos"] for p in players}


def card_top_fast(board: SeasonBoard, taken: set, mine, settings, cfg, N):
    """card_top() for the league-sim, same answer (tests and xcheck.py
    assert it on thousands of states), scanning the ordered board and
    stopping at the first row that settles the answer."""
    teams, rounds, slot = settings["teams"], settings["rounds"], settings["slot"]
    total = teams * rounds
    starters = dict(STARTER_SLOTS)
    starters.update(settings.get("starters") or {})
    flex_slots = 1 if settings.get("flex") is None else settings["flex"]
    rnd = math.ceil(N / teams)
    my_left = sum(1 for n in range(N, total + 1) if snake_team(n, teams) == slot)
    my_counts = {}
    for m in mine:
        if m["pos"] != "UNK":
            my_counts[m["pos"]] = my_counts.get(m["pos"], 0) + 1
    cnt = lambda pos: my_counts.get(pos, 0)
    flex_bodies = sum(cnt(pos) for pos in FLEX_POSITIONS)
    flex_open = flex_bodies < sum(starters.get(pos, 0) for pos in FLEX_POSITIONS) + flex_slots
    n_open_slots = sum(1 for pos in OPEN_SLOT_POSITIONS
                       if (flex_open if pos == "FLEX" else cnt(pos) < starters.get(pos, 0)))
    te_zone = cfg["te_gate"]
    qb_from = cfg["qb_floor"] or 0
    blocks = {"QB": _backup_blocks(cfg["backup_qb"], cnt("QB"), starters.get("QB", 0), n_open_slots, rnd)
              or bool(qb_from and rnd < qb_from),
              "TE": _backup_blocks(cfg["backup_te"], cnt("TE"), starters.get("TE", 0), n_open_slots, rnd)}
    if cfg["caps"]:
        for pos, c in APP_CAPS.items():
            if cnt(pos) >= c:
                blocks[pos] = True
    te_live = bool(te_zone and te_zone[0] <= rnd <= te_zone[1])
    unr = cfg["unranked"]
    quotas = dict(SLATE)
    if cfg["k_board"]:
        quotas["K"] = 1

    def all_rows():
        """(name, pos, other_gate, unranked_gate) in the card's order."""
        for t in board.rows:
            name, pos = t[1], t[2]
            if name in taken or not (pos in quotas or pos in starters):
                continue
            other = blocks.get(pos, False) or (te_live and pos == "TE" and N < t[3])
            yield name, pos, other, unr and t[4]

    tail = list(cfg["tail"])
    opn = {}
    for pos in ["QB", "RB", "WR", "TE"] + tail:
        n = starters.get(pos, 0) - cnt(pos)
        if n > 0:
            opn[pos] = n
    flex_extra = sum(max(0, cnt(pos) - starters.get(pos, 0)) for pos in FLEX_POSITIONS)
    if flex_slots - flex_extra > 0:
        opn["FLEX"] = flex_slots - flex_extra
    open_total = sum(opn.values())
    field_open = [pos for pos in ("QB", "RB", "WR", "TE", "FLEX") if opn.get(pos)]
    tail_open = [pos for pos in tail if opn.get(pos)]
    forced_on = cfg["fill"] and open_total > 0 and my_left <= open_total

    def pick_among(pred):
        first = None
        for name, pos, other, un in all_rows():
            if not pred(pos):
                continue
            if not other and not un:
                return name
            if first is None:
                first = name
        return first

    if forced_on and field_open:
        return (pick_among(lambda pos: opn.get(pos, 0) > 0 or (opn.get("FLEX", 0) > 0 and pos in FLEX_POSITIONS))
                or any_label(field_open[0]))
    if forced_on:
        return "D/ST" if tail_open[0] == "DST" else "Kicker"
    if cfg["deadline"] and opn.get("QB", 0) > 0 and rnd >= cfg["deadline"]:
        return pick_among(lambda pos: pos == "QB")
    if cfg["te_deadline"] and opn.get("TE", 0) > 0 and rnd >= cfg["te_deadline"]:
        return pick_among(lambda pos: pos == "TE")

    cuffs = set()
    for m in mine:
        if board.pos_of.get(m["name"]) == "RB":
            nxt = board.next_in_room.get(m["name"])
            if nxt and nxt not in taken:
                cuffs.add(nxt)
    per = {}
    first_unpriced = first_in_rows = None
    for name, pos, other, un in all_rows():
        if not other and not un:
            return name                                  # allRows.find(can)
        if un and not other and first_unpriced is None:
            first_unpriced = name
        if first_in_rows is None:
            in_rows = name in cuffs
            if pos in quotas and per.get(pos, 0) < quotas[pos]:
                per[pos] = per.get(pos, 0) + 1
                in_rows = True
            if in_rows:
                first_in_rows = name
        elif pos in quotas:
            per[pos] = per.get(pos, 0) + 1
    return first_unpriced or first_in_rows


# ------------------------------------------------------- league-sim side
_BP = {}


def board_prices(year):
    """{pool-name key: (ffc, espn)} for a season, from board_prices.json."""
    if year not in _BP:
        import importlib.util
        import json
        from pathlib import Path
        here = Path(__file__).resolve().parent
        spec = importlib.util.spec_from_file_location(
            "adp_source_eval", here.parent / "adp-source" / "adp_source_eval.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        table = json.loads((here / "board_prices.json").read_text()).get(str(year))
        if table is None:
            raise KeyError(f"no FFC/ESPN board prices for {year}")
        _BP[year] = (mod.norm_name, {k: (v["ffc"], v["espn"]) for k, v in table.items()})
    return _BP[year]


def board_rows(pool, year, k_board=False, src="repo"):
    """The hero's board for one season: (pid -> row dict, rows list).
    Board price = the season's ADP; off-board players are fallback-priced
    by the simulator's draft rank (prior-season points), priceSrc
    'sleeper' (the app's first fallback). K only with k_board; never D/ST.
    Team = the ADP board's, his draft-day team since 2026-12-22 (simfl/summer_teams.py;
    before that the files named a later team; only the handcuff label reads it)."""
    from simfl.data import load_adp
    adp = load_adp(year)
    team_by = {(e["pos"], float(e["adp"])): e.get("team", "") for e in adp}
    rows, by_pid = [], {}
    if src != "repo":
        norm, prices = board_prices(year)
    for p in pool:
        if p.pos == "DST" or (p.pos == "K" and not k_board):
            continue
        team = team_by.get((p.pos, float(p.adp)), "") if p.adp is not None else ""
        if src == "repo":
            if p.adp is not None:
                price, psrc = float(p.adp), "board"
            else:
                price, psrc = float(p.draft_rank), "sleeper"
        else:
            f, e = prices.get(norm(p.name), (None, None))
            v = {"ffc": f, "espn": e,
                 "mean": (f + e) / 2 if f is not None and e is not None else (f if f is not None else e)}[src]
            price, psrc = (float(v), "board") if v is not None else (float(p.draft_rank), "sleeper")
        row = {"name": f"{p.name}~{p.pid}", "pos": p.pos, "team": team, "price": price,
               "priceSrc": psrc, "pid": p.pid}
        rows.append(row)
        by_pid[p.pid] = row
    return by_pid, rows


def label(p) -> str:
    """The unique display name a pool player carries in card states."""
    return f"{p.name}~{p.pid}"


class CardHero:
    """A league-sim drafting strategy: on each pick, the card's top
    recommendation under `cfg`, made legal against ESPN position limits."""

    name = "card_gates"
    label = "Card (gates only)"

    def __init__(self, cfg, tag="card", faithful=False):
        from simfl.waivers import WaiverPolicy
        self.cfg = cfg
        self.name = tag
        self.faithful = faithful        # True: card_top (slow), else the fast twin
        self.waiver_policy = WaiverPolicy()
        self.trace = None               # set to a list to record states

    def bind_year(self, year):
        from simfl.montecarlo import get_pool
        from simfl.dst import week1_opp_implied
        pool, _ = get_pool(year, with_dst=True)
        self.year = year
        self.by_pid, self.rows = board_rows(pool, year, self.cfg["k_board"],
                                            self.cfg.get("board", "repo"))
        self.board = SeasonBoard(self.rows)
        self.opp_imp = week1_opp_implied(year)

    def _legal(self, team, pos):
        return team.count_pos(pos) < ESPN_LIMITS.get(pos, 99)

    def pick(self, state, team, rng):
        lg = state.league
        mine = [{"name": label(p), "pos": p.pos} for p in team.roster]
        settings = {"teams": lg.n_teams, "rounds": lg.rounds, "slot": team.idx + 1,
                    "starters": {k: v for k, v in lg.starters.items() if k != "FLEX"},
                    "flex": lg.starters.get("FLEX", 0)}
        taken_pids = state._taken
        if self.faithful or self.trace is not None:
            # the app's own input: the whole board, every pick in order
            players = self.rows
            picks = [{"name": label(p), "pos": p.pos} for p in state.order]
            top = card_top(players, picks, mine, settings, self.cfg)
            if self.trace is not None:
                fast = card_top_fast(self.board, {label(p) for p in state.order}, mine, settings,
                                     self.cfg, state.overall_pick)
                self.trace.append({"picks": picks, "mine": mine, "slot": team.idx + 1,
                                   "top": top, "fast": fast})
        else:
            top = card_top_fast(self.board, {label(p) for p in state.order}, mine, settings,
                                self.cfg, state.overall_pick)
        avail = state.available
        if top in ("D/ST", "Kicker"):
            pos = "DST" if top == "D/ST" else "K"
            got = self._kdst(avail, pos, team)
            if got is not None:
                return got
        elif top is not None and top.startswith("Any "):
            # nobody left on the board at the open slot: any legal player
            # there from the draft room (pool order = prior-season points)
            want = {"flex": FLEX_POSITIONS}.get(top[4:], (top[4:],))
            got = next((q for q in avail if q.pos in want and self._legal(team, q.pos)), None)
            if got is not None:
                return got
        elif top is not None:
            pid = top.rsplit("~", 1)[1]
            p = next((q for q in avail if q.pid == pid), None)
            if p is not None and self._legal(team, p.pos):
                return p
        # the app named nobody legal: next legal player in board order
        for row in self.rows:
            if row["pid"] not in taken_pids and self._legal(team, row["pos"]):
                return next(q for q in avail if q.pid == row["pid"])
        return next(q for q in avail if self._legal(team, q.pos))

    def _kdst(self, avail, pos, team):
        if not self._legal(team, pos):
            return None
        cands = [p for p in avail if p.pos == pos]
        if not cands:
            return None
        if pos == "DST":
            # finding 27: the defense facing the lowest week-1 implied total
            return min(cands, key=lambda p: (self.opp_imp.get(p.team, 99.0), p.draft_rank))
        return min(cands, key=lambda p: (p.adp if p.adp is not None else 9999, p.draft_rank))
