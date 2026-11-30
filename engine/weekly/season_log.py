"""Season log: every lint run, lineup snapshot, finding, proposal, guard verdict
and observed add/drop, in one local SQLite file per season.

Location: engine/weekly/cache/season_log_<season>.sqlite3, gitignored by
engine/weekly/.gitignore (cache/). Never commit it: the repo is public and
this file holds league rosters. FF_SEASON_LOG_DIR overrides the directory.

    .venv-league-sim/bin/python engine/weekly/season_log.py report [--season 2026]
    .venv-league-sim/bin/python engine/weekly/season_log.py runs [--week 10]
    .venv-league-sim/bin/python engine/weekly/season_log.py backfill --rosters R.json \
        --points P.json [--transactions T.json] [--team 1] [--lint]
    .venv-league-sim/bin/python engine/weekly/season_log.py regrade --rosters R.json --points P.json

Moves: status executed / pending (waiver claim not yet processed) / failed (lost
claim); only executed adds count. hole 1/0/NULL (unknown, never counted against
the churn budget). App-made moves carry after_verdict: what drop_guard would have
said with that week's inputs.

The end-of-season audit becomes a query: starters with hard findings that
were not fixed, points of guarded drops after the drop, kicker churn.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from common import CACHE

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(
  run_id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, season INTEGER, week INTEGER,
  phase TEXT, verdict TEXT, exit_code INTEGER, freshness_json TEXT, git_sha TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS lineup_snapshot(
  run_id INTEGER, slot TEXT, player_id INTEGER, name TEXT, pos TEXT, team TEXT, kickoff TEXT,
  locked INTEGER, official_status TEXT, espn_tag TEXT, on_bye INTEGER);
CREATE TABLE IF NOT EXISTS lint_finding(
  run_id INTEGER, code TEXT, severity TEXT, player_id INTEGER, name TEXT,
  evidence_json TEXT, fix_json TEXT, acked INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS lineup_final(
  season INTEGER, week INTEGER, slot TEXT, player_id INTEGER, name TEXT, pos TEXT, team TEXT,
  pts REAL, PRIMARY KEY(season, week, player_id));
CREATE TABLE IF NOT EXISTS proposal(
  token TEXT PRIMARY KEY, ts TEXT, season INTEGER, week INTEGER, kind TEXT, payload_json TEXT,
  guard_json TEXT, verdict TEXT, override TEXT, approved INTEGER DEFAULT 0, executed_ts TEXT);
CREATE TABLE IF NOT EXISTS txn(
  id INTEGER PRIMARY KEY AUTOINCREMENT, espn_tx_id TEXT UNIQUE, processed_ts TEXT, season INTEGER,
  scoring_week INTEGER, type TEXT, add_id INTEGER, add_name TEXT, add_pos TEXT, drop_id INTEGER,
  drop_name TEXT, drop_pos TEXT, via_tool INTEGER, token TEXT, guard_verdict TEXT, rules_json TEXT,
  hole INTEGER DEFAULT 0, source TEXT);
"""
# Columns added after the first 2026 logs were written; connect() adds them in place.
# status: executed | pending (a waiver claim not yet processed) | failed (lost/cancelled claim).
# hole: 1 filled a hole, 0 did not, NULL unknown (inputs missing); hole_basis says why.
# after_verdict/after_json: what drop_guard would have said about a move made outside
# the tools (ESPN app), computed after the fact from the inputs of that week.
MIGRATIONS = {"runs": [("scope", "TEXT"), ("unchecked", "INTEGER")],
              "txn": [("status", "TEXT DEFAULT 'executed'"), ("claim_id", "TEXT"), ("hole_basis", "TEXT"),
                      ("after_verdict", "TEXT"), ("after_json", "TEXT")]}
COUNTED = "IFNULL(status,'executed')='executed'"
# Only a PASS or WARN on live data with every starter checked clears "not linted":
# a FAIL means the lineup still fails; ERROR/UNVERIFIED did not check it; a
# Thursday-scoped run left Sunday/Monday starters unchecked; a saved replay is not
# the lineup as it now stands.
CLEARING = ("PASS", "WARN")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def db_path(season: int, path: Path | str | None = None) -> Path:
    if path:
        return Path(path)
    base = Path(os.environ.get("FF_SEASON_LOG_DIR") or CACHE)
    return base / f"season_log_{season}.sqlite3"


def connect(season: int, path: Path | str | None = None) -> sqlite3.Connection:
    p = db_path(season, path)
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    for table, cols in MIGRATIONS.items():
        have = {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
        for name, decl in cols:
            if name not in have:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
    con.commit()
    return con


# ------------------------------------------------------------------ writes
def record_lint(result: dict, source: str = "live", path=None) -> int:
    """Store one lint result (any verdict, ERROR included). Returns run_id."""
    con = connect(result["season"], path)
    with con:
        cur = con.execute(
            "INSERT INTO runs(ts, season, week, phase, verdict, exit_code, freshness_json, git_sha, source,"
            " scope, unchecked) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (result.get("run_at") or _now(), result["season"], result["week"], result.get("phase"),
             result["verdict"], result["exit_code"], json.dumps(result.get("freshness") or {}, default=str),
             result.get("git_sha"), source, result.get("scope"), len(result.get("unchecked") or [])))
        run_id = cur.lastrowid
        for r in result.get("lineup", []):
            con.execute("INSERT INTO lineup_snapshot VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (run_id, r["slot"], r["player_id"], r["name"], r["pos"], r.get("team"),
                         r.get("kickoff_et"), int(bool(r.get("locked"))), r.get("official_status"),
                         r.get("espn_tag"), None if r.get("on_bye") is None else int(r["on_bye"])))
        for sev, key in (("hard", "hard"), ("soft", "soft"), ("unknown", "unknown")):
            for f in result.get(key, []):
                con.execute("INSERT INTO lint_finding(run_id, code, severity, player_id, name, evidence_json, fix_json)"
                            " VALUES (?,?,?,?,?,?,?)",
                            (run_id, f["code"], sev, f.get("player_id"), f.get("name"),
                             json.dumps(f.get("evidence"), default=str), json.dumps(f.get("fix"), default=str)))
        if result.get("error"):
            con.execute("INSERT INTO lint_finding(run_id, code, severity, evidence_json) VALUES (?,?,?,?)",
                        (run_id, "ERROR", "error", json.dumps({"value": result["error"]})))
    con.close()
    return run_id


def record_proposal(season: int, token: str, kind: str, week: int, payload: dict,
                    guard: dict | None = None, path=None) -> None:
    con = connect(season, path)
    with con:
        con.execute("INSERT OR REPLACE INTO proposal(token, ts, season, week, kind, payload_json, guard_json,"
                    " verdict, override) VALUES (?,?,?,?,?,?,?,?,?)",
                    (token, _now(), season, week, kind, json.dumps(payload, default=str),
                     json.dumps(guard, default=str) if guard else None,
                     (guard or {}).get("verdict"), (guard or {}).get("override")))
    con.close()


def record_txn(season: int, scoring_week: int, add: dict | None, drop: dict | None, *,
               via_tool: bool, espn_tx_id: str | None = None, token: str | None = None,
               guard: dict | None = None, hole: bool | None = False, kind: str = "FREEAGENT",
               source: str = "", processed_ts: str | None = None, status: str = "executed",
               claim_id: str | None = None, hole_basis: str | None = None, path=None) -> None:
    """One observed add/drop. A tool-executed move later seen in ESPN's
    transaction feed is the same move: the feed row fills in its espn id and
    its scoring week (ESPN's feed is the record; the tool logs the decision week,
    which differs for a pickup made before ESPN's Tuesday rollover).
    status 'pending' = a waiver claim not processed yet: never counted as an add."""
    con = connect(season, path)
    add, drop = add or {}, drop or {}
    try:
        with con:
            _insert_txn(con, season, scoring_week, add, drop, via_tool, espn_tx_id, token, guard,
                        hole, kind, source, processed_ts, status, claim_id, hole_basis)
    finally:
        con.close()


def _insert_txn(con, season, scoring_week, add, drop, via_tool, espn_tx_id, token, guard,
                hole, kind, source, processed_ts, status="executed", claim_id=None, hole_basis=None) -> None:
    if espn_tx_id and con.execute("SELECT 1 FROM txn WHERE espn_tx_id=?", (espn_tx_id,)).fetchone():
        return
    if espn_tx_id:
        # Same move logged by the tool: match by players within one scoring week either
        # side (decision week vs ESPN's scoring week), then adopt ESPN's week.
        same = con.execute("SELECT id FROM txn WHERE espn_tx_id IS NULL AND via_tool=1"
                           " AND scoring_week BETWEEN ? AND ? AND IFNULL(add_id,0)=? AND IFNULL(drop_id,0)=?"
                           " AND IFNULL(status,'executed')!='failed' ORDER BY ABS(scoring_week-?) LIMIT 1",
                           (scoring_week - 1, scoring_week + 1, add.get("id") or 0, drop.get("id") or 0,
                            scoring_week)).fetchone()
        if same:
            con.execute("UPDATE txn SET espn_tx_id=?, processed_ts=?, scoring_week=?, status=? WHERE id=?",
                        (espn_tx_id, processed_ts, scoring_week, status, same["id"]))
            return
    con.execute("INSERT INTO txn(espn_tx_id, processed_ts, season, scoring_week, type, add_id, add_name,"
                " add_pos, drop_id, drop_name, drop_pos, via_tool, token, guard_verdict, rules_json, hole, source,"
                " status, claim_id, hole_basis)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (espn_tx_id, processed_ts or _now(), season, scoring_week, kind, add.get("id"),
                 add.get("name"), add.get("pos"), drop.get("id"), drop.get("name"), drop.get("pos"),
                 int(via_tool), token, (guard or {}).get("verdict"),
                 json.dumps({k: guard.get(k) for k in ("rules", "overrides") if guard.get(k) is not None})
                 if guard else None,
                 None if hole is None else int(bool(hole)), source, status, claim_id, hole_basis))


def settle_claims(season: int, feed: list[dict], team, path=None) -> list[str]:
    """Settle pending waiver claims from ESPN's transaction feed (mTransactions2 rows).
    ESPN keeps the claim (PENDING, id X) and writes a processing row with
    relatedTransactionId X: EXECUTED -> executed, FAILED_* / CANCELED -> failed.
    Without a claim id, match my team's WAIVER processing row by players within one
    scoring week. Returns one line per settled claim."""
    con = connect(season, path)
    out = []
    try:
        with con:
            pend = [dict(r) for r in con.execute("SELECT * FROM txn WHERE status='pending'")]
            for r in pend:
                hit = None
                for t in feed:
                    if str(t.get("teamId")) != str(team) or t.get("type") != "WAIVER":
                        continue
                    st = str(t.get("status") or "")
                    if st == "PENDING":
                        continue
                    if r.get("claim_id") and t.get("id") == r["claim_id"] and st == "CANCELED":
                        hit = t
                        break
                    if r.get("claim_id") and t.get("relatedTransactionId") == r["claim_id"]:
                        hit = t
                        break
                    if not r.get("claim_id"):
                        items = t.get("items") or []
                        a = next((i.get("playerId") for i in items if i.get("type") == "ADD"), None)
                        d = next((i.get("playerId") for i in items if i.get("type") == "DROP"), None)
                        if (a or 0) == (r.get("add_id") or 0) and (d or 0) == (r.get("drop_id") or 0) \
                                and abs(int(t.get("scoringPeriodId") or 0) - int(r["scoring_week"] or 0)) <= 1:
                            hit = t
                            break
                if not hit:
                    continue
                ts = datetime.fromtimestamp((hit.get("processDate") or hit.get("proposedDate") or 0) / 1000,
                                            timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                if hit.get("status") == "EXECUTED":
                    con.execute("UPDATE txn SET status='executed', espn_tx_id=?, processed_ts=?, scoring_week=?"
                                " WHERE id=?", (hit.get("id"), ts, int(hit.get("scoringPeriodId") or r["scoring_week"]),
                                               r["id"]))
                    out.append(f"claim settled: +{r['add_name']} -{r['drop_name'] or '-'} EXECUTED (wk{hit.get('scoringPeriodId')})")
                else:
                    con.execute("UPDATE txn SET status='failed', processed_ts=? WHERE id=?", (ts, r["id"]))
                    out.append(f"claim settled: +{r['add_name']} -{r['drop_name'] or '-'} {hit.get('status')} "
                               "(lost/cancelled: not counted as an add)")
    finally:
        con.close()
    return out


def mark_executed(season: int, token: str, path=None) -> dict | None:
    """Flag a proposal executed (consumed; the row is created if the preview's copy
    is missing). Returns the proposal row."""
    con = connect(season, path)
    with con:
        con.execute("INSERT OR IGNORE INTO proposal(token, ts, season) VALUES (?,?,?)", (token, _now(), season))
        con.execute("UPDATE proposal SET approved=1, executed_ts=COALESCE(executed_ts, ?) WHERE token=?",
                    (_now(), token))
        row = con.execute("SELECT * FROM proposal WHERE token=?", (token,)).fetchone()
    con.close()
    return dict(row) if row else None


def executed_at(season: int, token: str, path=None) -> str | None:
    """When this proposal token was consumed, from the durable log (None if never)."""
    if not db_path(season, path).exists():
        return None
    con = connect(season, path)
    row = con.execute("SELECT executed_ts FROM proposal WHERE token=?", (token,)).fetchone()
    con.close()
    return row["executed_ts"] if row else None


def record_final(season: int, week: int, rows: list[dict], path=None) -> None:
    """Final lineup and points for a finished week: [{slot, player_id, name, pos, team, pts}]."""
    con = connect(season, path)
    with con:
        for r in rows:
            con.execute("INSERT OR REPLACE INTO lineup_final VALUES (?,?,?,?,?,?,?,?)",
                        (season, week, r["slot"], r["player_id"], r["name"], r["pos"], r.get("team"), r.get("pts")))
    con.close()


# ------------------------------------------------------------------ reads
def last_lint(season: int, week: int | None = None, path=None, source: str | None = None,
              checked_only: bool = False) -> dict | None:
    """Latest lint run. checked_only: only runs that clear "not linted" -- PASS or
    WARN, source live, no starter left unchecked (CLEARING)."""
    if not db_path(season, path).exists():
        return None
    con = connect(season, path)
    q = "SELECT * FROM runs WHERE season=?"
    args: list = [season]
    if week is not None:
        q += " AND week=?"
        args.append(week)
    if source:
        q += " AND source=?"
        args.append(source)
    if checked_only:
        q += f" AND verdict IN ({','.join('?' * len(CLEARING))}) AND source='live' AND IFNULL(unchecked,0)=0"
        args += list(CLEARING)
    row = con.execute(q + " ORDER BY ts DESC, run_id DESC LIMIT 1", args).fetchone()
    con.close()
    return dict(row) if row else None


def churn_counts(season: int, week: int, path=None) -> dict:
    """Non-D/ST, non-hole adds this scoring week and season; when each player was last added.
    No log file yet -> zeros with log_missing=True (the guard says so), and no file is created."""
    if not db_path(season, path).exists():
        return {"adds_week": 0, "adds_season": 0, "added_week": {}, "log_missing": True}
    con = connect(season, path)
    rows = [dict(r) for r in con.execute(f"SELECT * FROM txn WHERE season=? AND add_id IS NOT NULL AND {COUNTED}",
                                         (season,))]
    pending = con.execute("SELECT COUNT(*) FROM txn WHERE season=? AND status='pending'", (season,)).fetchone()[0]
    con.close()
    # Only executed adds count (a lost or pending claim is not an add); an add whose
    # hole flag is unknown (NULL) is not counted against the budget.
    counted = [r for r in rows if r.get("add_pos") != "DST" and r.get("hole") == 0]
    unknown = [r for r in rows if r.get("add_pos") != "DST" and r.get("hole") is None]
    added: dict[int, int] = {}
    for r in sorted(rows, key=lambda r: r["scoring_week"] or 0):
        added[r["add_id"]] = r["scoring_week"]
    return {"adds_week": sum(1 for r in counted if r["scoring_week"] == week),
            "adds_season": len(counted), "added_week": added,
            "unknown_hole_adds": len(unknown), "pending_claims": pending}


def overdue_banner(season: int, week: int, now: datetime | None = None, path=None,
                   kickoffs: list[datetime] | None = None) -> str | None:
    """'ENGINE HAS NOT LINTED WEEK N' when the Sunday lock is within 2 h (or
    games are under way) and no lint ran for that week since Saturday.
    Returns None outside that window or when anything needed is unknown."""
    now = now or datetime.now(timezone.utc)
    if kickoffs is None:
        try:
            import schedule_view
            from zoneinfo import ZoneInfo
            et = ZoneInfo("America/New_York")
            kickoffs = []
            for g in schedule_view.games(season):
                if g["week"] == week and g.get("weekday") == "Sunday" and g.get("gameday"):
                    kickoffs.append(datetime.fromisoformat(f"{g['gameday']}T{g.get('gametime') or '13:00'}")
                                    .replace(tzinfo=et).astimezone(timezone.utc))
        except Exception:  # noqa: BLE001 - a banner must never break a read
            return None
    if not kickoffs:
        return None
    first, last = min(kickoffs), max(kickoffs)
    if not (first - timedelta(hours=2) <= now <= last + timedelta(hours=4)):
        return None
    try:
        run = last_lint(season, week, path, checked_only=True)
        latest = last_lint(season, week, path, source="live")
    except Exception:  # noqa: BLE001
        run = latest = None
    # The latest live run decides: it is the lineup as it now stands.
    if run and latest and run["run_id"] == latest["run_id"]:
        ts = datetime.fromisoformat(run["ts"].replace("Z", "+00:00"))
        if ts >= first - timedelta(hours=26):
            return None
    last_ok = f"last passing check {run['ts']} {run['verdict']}" if run else "no passing check"
    if latest and latest["verdict"] == "FAIL":
        return (f"WEEK {week} LINEUP STILL FAILS (live lint {latest['ts']}): fix it before Sunday lock; "
                f"{last_ok}. Run lineup_lint(week={week}) after the fix.")
    why = ""
    if latest and latest["verdict"] not in CLEARING:
        why = f"; latest live run {latest['ts']} was {latest['verdict']}, which is not a passing check"
    elif latest and latest["unchecked"]:
        why = f"; latest live run {latest['ts']} checked Thursday's game only ({latest['unchecked']} starters unchecked)"
    return (f"ENGINE HAS NOT LINTED WEEK {week} before Sunday lock ({last_ok}{why}). "
            f"Run lineup_lint(week={week}).")


def report(season: int, path=None) -> str:
    if not db_path(season, path).exists():
        return f"no season log for {season} at {db_path(season, path)}"
    con = connect(season, path)
    out = [f"season log {season} ({db_path(season, path)})"]
    out.append("lint runs by week (latest verdict; hard findings):")
    for r in con.execute("SELECT week, COUNT(*) n, MAX(ts) last FROM runs WHERE season=? GROUP BY week ORDER BY week",
                         (season,)):
        latest = con.execute("SELECT * FROM runs WHERE season=? AND week=? ORDER BY ts DESC, run_id DESC LIMIT 1",
                             (season, r["week"])).fetchone()
        hard = [f"{f['code']} {f['name'] or ''}".strip() for f in con.execute(
            "SELECT code, name FROM lint_finding WHERE run_id=? AND severity='hard'", (latest["run_id"],))]
        out.append(f"  wk{r['week']:>2}  runs {r['n']:>2}  last {latest['verdict']:10} ({latest['source']}, {latest['ts']})"
                   + (f"  hard: {', '.join(hard)}" if hard else ""))
    unfixed = con.execute(
        "SELECT r.week, f.code, f.name, lf.pts FROM lint_finding f JOIN runs r USING(run_id) "
        "JOIN lineup_final lf ON lf.season=r.season AND lf.week=r.week AND lf.player_id=f.player_id "
        "WHERE r.season=? AND f.severity='hard' AND lf.slot NOT IN ('BE','IR') "
        "AND r.run_id=(SELECT MAX(run_id) FROM runs r2 WHERE r2.season=r.season AND r2.week=r.week) "
        "ORDER BY r.week", (season,)).fetchall()
    out.append("hard findings still in the final lineup:")
    out += [f"  wk{u['week']:>2} {u['code']} {u['name']} scored {u['pts'] if u['pts'] is not None else 'nothing'}"
            for u in unfixed] or ["  none"]
    out.append("adds/drops by scoring week (non-D/ST non-hole adds | hole fills | hole unknown | D/ST | via tool"
               " | pending/failed claims), executed adds only except the last column:")
    for r in con.execute(f"SELECT scoring_week w, SUM({COUNTED} AND add_pos!='DST' AND hole=0) skill, "
                         f"SUM({COUNTED} AND add_pos!='DST' AND hole=1) holes, "
                         f"SUM({COUNTED} AND add_pos!='DST' AND hole IS NULL) unk, "
                         f"SUM({COUNTED} AND add_pos='DST') dst, SUM({COUNTED} AND via_tool) tool, "
                         "SUM(status='pending') pend, SUM(status='failed') fail "
                         "FROM txn WHERE season=? AND add_id IS NOT NULL GROUP BY w ORDER BY w", (season,)):
        out.append(f"  wk{r['w']:>2}  {r['skill'] or 0} | {r['holes'] or 0} | {r['unk'] or 0} | {r['dst'] or 0} | "
                   f"{r['tool'] or 0} | {r['pend'] or 0}/{r['fail'] or 0}")
    c = churn_counts(season, 0, path)
    out.append(f"churn budget: {c['adds_season']} non-hole adds counted of {__import__('guards').CHURN_SEASON_MAX}"
               f" (unknown hole flag, not counted: {c.get('unknown_hole_adds', 0)})")
    app = con.execute(f"SELECT scoring_week w, add_name, drop_name, after_verdict, after_json FROM txn "
                      f"WHERE season=? AND via_tool=0 AND {COUNTED} AND add_id IS NOT NULL ORDER BY processed_ts",
                      (season,)).fetchall()
    graded = [a for a in app if a["after_verdict"]]
    out.append(f"moves made outside the tools (ESPN app): {len(app)}; graded by the guards after the fact: "
               f"{len(graded)}" + ("" if len(graded) == len(app) else " (run season_log.py regrade for the rest)"))
    for a in graded:
        rules = ", ".join(x["code"] for x in json.loads(a["after_json"] or "{}").get("rules", [])) or "no rule"
        if a["after_verdict"] != "allow":
            out.append(f"  wk{a['w']:>2} +{a['add_name']} -{a['drop_name'] or '-'}: would have been "
                       f"{a['after_verdict']} ({rules})")
    redrops = con.execute(
        "SELECT a.add_name, a.scoring_week aw, d.scoring_week dw FROM txn a JOIN txn d ON d.drop_id=a.add_id "
        "AND d.scoring_week BETWEEN a.scoring_week AND a.scoring_week+2 AND d.id!=a.id "
        "WHERE a.season=? AND d.season=? AND a.add_pos!='DST' AND IFNULL(a.status,'executed')='executed' "
        "AND IFNULL(d.status,'executed')='executed' ORDER BY aw", (season, season)).fetchall()
    out.append(f"re-dropped within 2 scoring weeks of the add (non-D/ST): {len(redrops)}")
    out += [f"  {r['add_name']}: added wk{r['aw']}, dropped wk{r['dw']}" for r in redrops]
    props = con.execute("SELECT verdict, COUNT(*) n, SUM(executed_ts IS NOT NULL) ex FROM proposal "
                        "WHERE season=? AND kind='add_drop' GROUP BY verdict", (season,)).fetchall()
    out.append("guarded proposals (verdict: previewed / executed):")
    out += [f"  {p['verdict'] or 'none'}: {p['n']} / {p['ex'] or 0}" for p in props] or ["  none"]
    k = con.execute("SELECT week, name, pts FROM lineup_final WHERE season=? AND slot='K' ORDER BY week",
                    (season,)).fetchall()
    if k:
        names = [r["name"] for r in k]
        out.append(f"K slot: {sum(r['pts'] or 0 for r in k):.0f} pts over {len(k)} weeks, "
                   f"{len(set(names))} different kickers ({', '.join(dict.fromkeys(names))})")
    con.close()
    return "\n".join(out)


# ------------------------------------------------------------------ backfill
def _roster_txns(rosters: dict, team: str) -> list[tuple[int, dict | None, dict | None]]:
    """(scoring week of first game with/without him, add, drop) from week-to-week roster diffs."""
    out = []
    weeks = sorted(int(w) for w in rosters)
    for prev, cur in zip(weeks, weeks[1:]):
        a = {p["id"]: p for p in rosters[str(prev)][team]}
        b = {p["id"]: p for p in rosters[str(cur)][team]}
        adds = [b[i] for i in b if i not in a]
        drops = [a[i] for i in a if i not in b]
        for i in range(max(len(adds), len(drops))):
            out.append((cur, adds[i] if i < len(adds) else None, drops[i] if i < len(drops) else None))
    return out


# ------------------------------------------------------------------ moves graded after the fact
def _row(p: dict, slot_ids: dict) -> dict:
    slot = p.get("slot")
    return {"id": int(p["id"]), "name": p["name"], "pos": p["pos"], "team": p.get("nfl", p.get("team")),
            "slot": slot if isinstance(slot, int) else slot_ids.get(slot, 20), "locked": False,
            "espn_tag": None}      # saved ESPN tags are the tag at fetch time, not that week's


def hole_for(add_pos: str, week: int, roster: list[dict], slots: dict, byes: set | None,
             official: dict) -> tuple[int | None, str]:
    """(1 / 0 / None, basis) for 'did this add fill a hole' at the time.
    A hole found with the data on hand is a hole (missing data can only add
    holes); 'not a hole' needs the week's schedule and an official status for
    every player at the position. Anything missing -> None (unknown)."""
    import advisor
    import guards
    need = sum(int(n) for s, n in slots.items() if advisor.DEDICATED.get(int(s)) == add_pos)
    if not need:
        return 0, f"no dedicated {add_pos} slot"
    at_pos = [p for p in roster if p["pos"] == add_pos]
    holes = guards.holes_from_roster(roster, slots, byes, official)

    def why(p):
        if not p.get("team"):
            return "no NFL team"
        if byes is not None and p["team"] in byes:
            return f"{p['team']} bye"
        return "team defence" if p["pos"] == "DST" else guards._status(official, p["id"])
    listed = ", ".join(f"{p['name']} ({why(p)})" for p in at_pos) or f"no {add_pos} rostered"
    if add_pos in holes:
        return 1, f"hole: {need} {add_pos} slot(s) and no healthy non-bye cover in week {week}: {listed}"
    missing = []
    if byes is None:
        missing.append(f"no schedule rows for week {week}")
    unknown = [p["name"] for p in at_pos if add_pos != "DST" and p.get("team")
               and not (byes is not None and p["team"] in byes)          # a bye team files no report
               and guards._status(official, p["id"]) == "unknown"]
    if unknown:
        missing.append(f"no saved official report for {', '.join(unknown)} in week {week}")
    if missing:
        return None, "unknown: " + "; ".join(missing)
    return 0, f"not a hole: {listed}"


def _opportunity_before(season: int, week: int, fmt: str = "std") -> tuple[dict | None, int | None]:
    """{"name:<nflverse name>": {name, pos, value}} from each player's last game
    before `week` (ewma_ep_<fmt> as of that game: the value the guard would have
    seen then), and the newest week used. None when nothing is on file."""
    from common import DATA
    import csv
    p = DATA / f"opportunity_{season}_weekly.csv"
    if not p.exists():
        return None, None
    best: dict = {}
    with p.open(newline="") as f:
        for r in csv.DictReader(f):
            w = int(r["week"])
            if w >= week or not r.get(f"ewma_ep_{fmt}"):
                continue
            k = (r["name"], r["position"])
            if k not in best or best[k][0] < w:
                best[k] = (w, float(r[f"ewma_ep_{fmt}"]))
    if not best:
        return None, None
    return ({f"name:{n}": {"name": n, "pos": pos, "value": v} for (n, pos), (_, v) in best.items()},
            max(w for w, _ in best.values()))


def regrade_moves(season: int, rosters: dict, points: dict, team: str = "1", path=None, *,
                  slots: dict | None = None, byes_for=None, official_for=None, opportunity_for=None,
                  only_ids: set | None = None, draft: dict | None = None) -> list[str]:
    """Recompute the hole flag of every logged move and, for moves made outside
    the tools (ESPN app, via_tool=0), what drop_guard would have said at the time.

    rosters {week: {team: [{id,name,pos,nfl,slot}]}} (end-of-scoring-week, as saved
    by the backfill or read live by the Tuesday reconcile); points {pid: {name,pos,
    weeks: {w: pts}}}. byes_for(w) -> set|None, official_for(w, roster) -> {pid: {status}},
    opportunity_for(w) -> (pool|None, newest_week). draft {pid: {name,pos,value=-pick}}
    ranks producers for moves made before any league points exist (preseason
    mode, as the live guard does). Defaults read the saved schedule,
    data/weekly/injuries_<season>.csv and opportunity_<season>_weekly.csv.
    Returns one line per graded move."""
    import guards
    import injury_check as ic
    import lineup_lint
    slots = slots or dict(lineup_lint.SAVED_SLOTS)
    byes_for = byes_for or (lambda w: lineup_lint.byes_for(season, w))
    official_for = official_for or (lambda w, roster: lineup_lint.official_saved(season, w, roster))
    opportunity_for = opportunity_for or (lambda w: _opportunity_before(season, w))
    lookup: dict[int, dict] = {}
    for pid, v in points.items():
        lookup[int(pid)] = {"id": int(pid), "name": v["name"], "pos": v["pos"], "nfl": v.get("nfl")}
    for w in sorted(rosters, key=int):
        for p in rosters[w].get(str(team), []):
            lookup[int(p["id"])] = p
    con = connect(season, path)
    rows = [dict(r) for r in con.execute(f"SELECT * FROM txn WHERE season=? AND {COUNTED} "
                                         "ORDER BY processed_ts, id", (season,))]
    out = []
    log = {"adds_week": {}, "adds_season": 0, "added_week": {}}
    try:
        with con:
            for i, r in enumerate(rows):
                w = int(r["scoring_week"] or 0)
                saved = rosters.get(str(w), {}).get(str(team))
                if r["add_id"] is not None and (only_ids is None or r["id"] in only_ids):
                    if saved is None:
                        hole, basis, verdict, after = None, f"unknown: no saved roster for week {w}", None, None
                    else:
                        cur = {int(p["id"]): _row(p, lineup_lint.SLOT_IDS) for p in saved}
                        # Undo this move and every later move of the same scoring week.
                        later = [x for x in rows[i:] if int(x["scoring_week"] or 0) == w]
                        for x in reversed(later):
                            if x["add_id"] is not None:
                                cur.pop(int(x["add_id"]), None)
                            if x["drop_id"] is not None and int(x["drop_id"]) in lookup:
                                cur[int(x["drop_id"])] = {**_row(lookup[int(x["drop_id"])], lineup_lint.SLOT_IDS),
                                                          "slot": 20}
                        pre = list(cur.values())
                        byes = byes_for(w)
                        official = official_for(w, pre) or {}
                        add_row = lookup.get(int(r["add_id"]), {"name": r["add_name"], "pos": r["add_pos"]})
                        hole, basis = hole_for(r["add_pos"] or add_row.get("pos"), w, pre, slots, byes, official)
                        verdict, after = None, None
                        if not r["via_tool"]:
                            pool = {}
                            for pid, v in points.items():
                                tot = [x for wk, x in (v.get("weeks") or {}).items() if int(wk) < w and x is not None]
                                if tot:
                                    pool[int(pid)] = {"name": v["name"], "pos": v["pos"], "value": float(sum(tot))}
                            opp, opp_week = opportunity_for(w)
                            drop = None
                            if r["drop_id"] is not None:
                                d = cur.get(int(r["drop_id"])) or _row(lookup.get(int(r["drop_id"]),
                                                                              {"id": r["drop_id"], "name": r["drop_name"],
                                                                               "pos": r["drop_pos"]}), {})
                                drop = {**d, "espn_tag": None}
                                if opp:
                                    key = next((k for k, v in opp.items() if v["pos"] == drop["pos"]
                                                and ic.norm(v["name"]) == ic.norm(drop["name"])), None)
                                    if key:
                                        opp = dict(opp)
                                        opp[drop["id"]] = opp.pop(key)
                            preseason = not pool
                            ctx = {"season": season, "week": w, "roster": pre,
                                   "rank_mode": "preseason" if preseason else "season", "draft": draft,
                                   "add": {"id": int(r["add_id"]), "name": r["add_name"], "pos": r["add_pos"],
                                           "team": add_row.get("nfl", add_row.get("team"))},
                                   "drop": drop, "points": pool or None, "opportunity": opp, "official": official,
                                   "byes": byes, "holes": {r["add_pos"]} if hole == 1 else set(), "hole": hole,
                                   "log": {"adds_week": log["adds_week"].get(w, 0), "adds_season": log["adds_season"],
                                           "added_week": dict(log["added_week"])}, "rivals": None}
                            g = guards.drop_guard(ctx)
                            verdict = g["verdict"]
                            after = {"rules": [{"code": x["code"], "detail": x["detail"]} for x in g["rules"]],
                                     "info": g["info"], "opportunity_through_week": opp_week,
                                     "points_through_week": w - 1}
                    con.execute("UPDATE txn SET hole=?, hole_basis=?, after_verdict=?, after_json=? WHERE id=?",
                                (hole, basis, verdict, json.dumps(after) if after else None, r["id"]))
                    r["hole"] = hole
                    codes = ", ".join(x["code"] for x in (after or {}).get("rules", [])) or "no rule"
                    out.append(f"wk{w:>2} +{r['add_name']} -{r['drop_name'] or '-'}: hole "
                               f"{ {1: 'yes', 0: 'no', None: 'unknown'}[hole]} ({basis})"
                               + ("" if r["via_tool"] else f"; app move, the guard would have said "
                                  f"{(verdict or 'n/a').upper()} ({codes})"))
                # Running churn state, as the guard saw it before the next move.
                if r["add_id"] is not None:
                    if r["add_pos"] != "DST" and r.get("hole") == 0:
                        log["adds_week"][w] = log["adds_week"].get(w, 0) + 1
                        log["adds_season"] += 1
                    log["added_week"][int(r["add_id"])] = w
    finally:
        con.close()
    return out


def backfill(season: int, rosters: dict, points: dict, transactions: dict | None = None,
             team: str = "1", path=None, lint_weeks: list[int] | None = None) -> dict:
    """Load a finished stretch of the season from saved roster/points JSON.
    Final lineups go to lineup_final; adds/drops come from ESPN's
    transaction feed when given (mTransactions2), else from roster diffs."""
    counts = {"final_rows": 0, "txns": 0, "lint_runs": 0}
    for w in sorted(int(x) for x in rosters):
        rows = [{"slot": p["slot"], "player_id": p["id"], "name": p["name"], "pos": p["pos"],
                 "team": p.get("nfl"), "pts": p.get("pts")} for p in rosters[str(w)][team]]
        record_final(season, w, rows, path)
        counts["final_rows"] += len(rows)
    names = {int(k): v for k, v in points.items()}
    for wk_roster in rosters.values():
        for p in wk_roster.get(team, []):
            names.setdefault(int(p["id"]), {"name": p["name"], "pos": p["pos"]})

    def who(pid):
        v = names.get(int(pid)) if pid is not None else None
        return {"id": int(pid), "name": (v or {}).get("name", str(pid)), "pos": (v or {}).get("pos")} if pid is not None else None

    if transactions:
        for wk, txs in transactions.items():
            for t in txs:
                if str(t.get("teamId")) != str(team) or t.get("status") != "EXECUTED" \
                        or t.get("type") not in ("FREEAGENT", "WAIVER"):
                    continue
                add = next((i["playerId"] for i in t.get("items", []) if i.get("type") == "ADD"), None)
                drop = next((i["playerId"] for i in t.get("items", []) if i.get("type") == "DROP"), None)
                ts = datetime.fromtimestamp((t.get("processDate") or t.get("proposedDate") or 0) / 1000,
                                            timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                record_txn(season, int(t.get("scoringPeriodId") or wk), who(add), who(drop), via_tool=False,
                           espn_tx_id=t.get("id"), kind=t["type"], source="backfill: ESPN mTransactions2",
                           processed_ts=ts, hole=None, path=path)
                counts["txns"] += 1
    else:
        for w, add, drop in _roster_txns(rosters, team):
            record_txn(season, w, {"id": add["id"], "name": add["name"], "pos": add["pos"]} if add else None,
                       {"id": drop["id"], "name": drop["name"], "pos": drop["pos"]} if drop else None,
                       via_tool=False, espn_tx_id=f"rosterdiff-{season}-{w}-{(add or {}).get('id')}-{(drop or {}).get('id')}",
                       source="backfill: roster diff", hole=None, path=path)
            counts["txns"] += 1
    # Hole flags from that week's byes/injuries/roster (unknown where inputs are
    # missing) and what the guard would have said about each app-made move.
    try:
        counts["graded"] = regrade_moves(season, rosters, points, team, path)
    except Exception as e:  # noqa: BLE001 - grading is best effort; the moves are logged
        counts["graded"] = [f"regrade failed ({type(e).__name__}: {str(e)[:200]})"]
    for w in lint_weeks or []:
        import guards
        import lineup_lint
        res = guards.lint(lineup_lint.saved_context(season, w, rosters, points, team))
        record_lint(res, source="backfill", path=path)
        counts["lint_runs"] += 1
    return counts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("report", "runs", "backfill", "regrade"):
        p = sub.add_parser(name)
        p.add_argument("--season", type=int, default=0)
        p.add_argument("--db", default=None, help="SQLite path (default cache/season_log_<season>.sqlite3)")
        if name == "runs":
            p.add_argument("--week", type=int, default=0)
        if name in ("backfill", "regrade"):
            p.add_argument("--rosters", required=True)
            p.add_argument("--points", required=True)
            p.add_argument("--team", default="1")
        if name == "regrade":
            p.add_argument("--draft", default=None, help="saved league draft (espn_id, pos, overall) for week-1 moves")
        if name == "backfill":
            p.add_argument("--transactions", default=None)
            p.add_argument("--lint", action="store_true", help="also lint each saved week (source=backfill)")
            p.add_argument("--through-week", type=int, default=0, help="ignore saved weeks after this one")
    a = ap.parse_args(argv)
    if not a.season:
        from common import nfl_state
        a.season = nfl_state()["season"]
    if a.cmd == "report":
        print(report(a.season, a.db))
    elif a.cmd == "runs":
        con = connect(a.season, a.db)
        q = "SELECT * FROM runs WHERE season=?" + (" AND week=?" if a.week else "") + " ORDER BY ts"
        for r in con.execute(q, (a.season, a.week) if a.week else (a.season,)):
            print(f"{r['run_id']:>4} {r['ts']} wk{r['week']:>2} {r['phase'] or '-':6} {r['verdict']:10} "
                  f"exit {r['exit_code']} {r['source']}")
        con.close()
    elif a.cmd == "regrade":
        draft = None
        if a.draft:
            draft = {int(p["espn_id"]): {"name": p.get("player") or str(p["espn_id"]), "pos": p["pos"],
                                         "value": -float(p["overall"])}
                     for p in json.loads(Path(a.draft).read_text()) if p.get("pos")}
        print("\n".join(regrade_moves(a.season, json.loads(Path(a.rosters).read_text()),
                                      json.loads(Path(a.points).read_text()), a.team, a.db, draft=draft)))
    else:
        rosters = json.loads(Path(a.rosters).read_text())
        if a.through_week:
            rosters = {w: r for w, r in rosters.items() if int(w) <= a.through_week}
        points = json.loads(Path(a.points).read_text())
        tx = json.loads(Path(a.transactions).read_text()) if a.transactions else None
        if tx and a.through_week:
            tx = {w: t for w, t in tx.items() if int(w) <= a.through_week}
        lint_weeks = sorted(int(w) for w in rosters) if a.lint else None
        print(json.dumps(backfill(a.season, rosters, points, tx, a.team, a.db, lint_weeks)))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
