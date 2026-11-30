#!/usr/bin/env python3
"""Grade open gems against weekly usage; report hit rates; verify verdicts.

    .venv-league-sim/bin/python engine/reddit-scraper/grade_gems.py [--season 2026]
        [--regrade] [--verify] [--final] [--report] [--dry-run]

Inputs (data/weekly/):
    advanced_usage_<season>_weekly.csv   snaps, targets, carries (+ .sources.json date)
    opportunity_<season>_weekly.csv      pts_std / pts_half / pts_ppr
    injuries_<season>.csv                Out / Doubtful / Questionable
    lines_<season>.csv                   the schedule: which team-weeks are final

Rules, the same for every gem:
  - A week counts for a team only when the schedule marks that team's game
    final AND the usage file holds that team-week. A Saturday build that has
    Thursday's game settles nothing for the other teams.
  - A gem is settled only when every week of its window is final (or a bye)
    for the player's team that week; until then it stays open. --final, at
    season end, ignores window weeks the schedule never had.
  - The player's team is read per week from evidence (his usage row or
    injury report that week, else the latest earlier one), so a traded player
    is compared with the team he was on; weeks before any evidence have no
    team and are not counted for one.
  - A week he missed while listed Out or Doubtful, or Questionable and then
    absent, is an injured week; silence after an Out (the usual sign of IR)
    stays injured until he plays again.
  - Per-game metrics are the mean over the games he played that have a
    figure for that metric. A blank cell, snap data marked unavailable, or a
    missing points row is missing data for that metric that week, never zero:
    the week is left out and named in the outcome. A week with no row is left
    out too (a healthy scratch and a player the file does not track look the
    same). A real zero counts.
  - games and missed_games count weeks. Weeks with no row and no injury report
    cannot be read, so the verdict is given only when it is the same whichever
    way those weeks went; otherwise the gem is ungradable.
  - A gem is void when injured weeks are more than half its team games
    (exactly half is graded), except missed_games, the metric for an injury
    claim. It is ungradable, never a miss, when the window is final but the
    file cannot settle it: no figure in any healthy week, no evidence of his
    team, or a game count that depends on unreadable weeks.
  - room_rank_/team_rank_ rank him by per-game mean among players on his team
    those weeks who played at least half of them (1 = most).
  - A gem whose player is in neither the usage file nor the pool is an error,
    never a verdict.

Every verdict records the data it was graded on ("[data: ...]" in outcome).
--verify regrades every settled gem in memory and lists any whose status
would change; it writes nothing. Exit codes: 0 fine, 1 --verify found a
change, 2 an error (missing inputs, unknown player). One summary line is
printed last, for an unattended weekly run.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import pathlib
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gems as G  # noqa: E402
import resolve_names as R  # noqa: E402
import sources as SRC  # noqa: E402

WEEKLY = G.REPO / "data" / "weekly"
INJURED = {"Out", "Doubtful"}
PTS = ("pts_std", "pts_half", "pts_ppr")
STAMP = re.compile(r"\s*\[data: [^\]]*\]$")


def _f(value):
    """A finite number, or None for a blank, whitespace, nan, inf or unreadable
    cell: missing data, never zero and never a number."""
    if value is None or str(value).strip() == "":
        return None
    try:
        x = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


SNAP_FIELDS = ("snap_share", "snaps_off")
OPPORTUNITY = ("rush_att", "tgt", "receptions", "opportunities")


def _team(code):
    return SRC.team_code(code) or code


def name_key(name):
    """The resolver's matching key: suffix-, period-, hyphen- and apostrophe-blind."""
    return R._key(name or "")


class Usage:
    """The season's weekly usage, injuries, points and schedule, keyed for grading."""

    def __init__(self, usage_rows, injury_rows=(), pts_rows=(), schedule_rows=(), generated=None):
        self.rows = defaultdict(dict)          # name key -> week -> row
        self.team_rows = defaultdict(list)     # (team, week) -> rows
        self.weeks = set()
        pts = {(r.get("player_id"), int(r["week"])): r for r in pts_rows if r.get("week")}
        self.has_pts = bool(pts)
        for r in usage_rows:
            wk = int(r["week"])
            team = _team(r.get("team"))
            row = {k: _f(r.get(k)) for k in G.BASE_METRICS if k in r}
            snaps = _f(r.get("snaps_off"))
            if str(r.get("snap_status", "")).strip().lower() == "unavailable":
                snaps = None
                row["snap_share"] = None          # marked unavailable: missing, not zero
            rush, rec = row.get("rush_att"), row.get("receptions")
            row["touches"] = rush + rec if rush is not None and rec is not None else None
            p = pts.get((r.get("player_id"), wk))
            for k in PTS:
                row[k] = _f(p.get(k)) if p else None
            if snaps is not None:
                played = "yes" if snaps > 0 else "no"
            else:   # snap count missing: a carry or target proves he played
                played = "yes" if any((_f(r.get(k)) or 0) > 0 for k in OPPORTUNITY) else "unknown"
            row.update(week=wk, team=team, position=r.get("position", ""), name=r.get("name", ""),
                       played=played)
            key = name_key(r.get("name", ""))
            row["key"] = key
            self.rows[key][wk] = row
            self.team_rows[(team, wk)].append(row)
            self.weeks.add(wk)
        self.injury, self.injury_team = {}, {}
        for r in injury_rows:
            if r.get("week"):
                k = (name_key(r.get("full_name", "")), int(r["week"]))
                self.injury[k] = (r.get("report_status") or "", r.get("report_primary_injury") or "")
                if r.get("team"):
                    self.injury_team[k] = _team(r["team"])
        self.final, self.scheduled = set(), defaultdict(set)
        for r in schedule_rows:
            if not r.get("week") or not r.get("team"):
                continue
            wk, team = int(r["week"]), _team(r["team"])
            self.scheduled[wk].add(team)
            if str(r.get("played", "")).strip().lower() in ("true", "1", "yes"):
                self.final.add((team, wk))
        self.has_schedule = bool(self.scheduled)
        self.max_week = max(self.weeks) if self.weeks else 0
        self.generated = generated or "unknown"

    @classmethod
    def load(cls, season, weekly=None):
        """The season's inputs, or None when the usage file is missing."""
        weekly = WEEKLY if weekly is None else weekly
        def read(name):
            path = weekly / name
            if not path.exists():
                return []
            with open(path, newline="", encoding="utf-8") as fh:
                return list(csv.DictReader(fh))
        usage = read(f"advanced_usage_{season}_weekly.csv")
        if not usage:
            return None
        generated = None
        meta = weekly / f"advanced_usage_{season}_weekly.sources.json"
        try:
            generated = json.loads(meta.read_text(encoding="utf-8")).get("generated_at")
        except (OSError, ValueError):
            pass
        if not generated:
            path = weekly / f"advanced_usage_{season}_weekly.csv"
            generated = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
        return cls(usage, read(f"injuries_{season}.csv"), read(f"opportunity_{season}_weekly.csv"),
                   read(f"lines_{season}.csv"), generated)

    def state(self, team, week):
        """'final', 'bye' or 'pending' for one team-week."""
        if week in self.scheduled and team not in self.scheduled[week]:
            return "bye"
        if (team, week) in self.final and self.team_rows.get((team, week)):
            return "final"
        return "pending"

    def final_through(self):
        """The last week whose every scheduled game is final with usage data."""
        last = 0
        for wk in sorted(self.scheduled):
            if all(self.state(t, wk) == "final" for t in self.scheduled[wk]):
                last = wk
            else:
                break
        return last

    def team_of(self, key, week):
        """His team in a week, from evidence only: that week's usage row, else
        that week's injury report, else the latest earlier row or report. None
        before the first evidence: a later team is never credited backwards,
        so weeks before he joined a team are not counted for it."""
        rows = self.rows.get(key, {})
        if week in rows:
            return rows[week]["team"]
        if (key, week) in self.injury_team:
            return self.injury_team[(key, week)]
        seen = [(w, r["team"]) for w, r in rows.items() if w < week]
        seen += [(w, t) for (k, w), t in self.injury_team.items() if k == key and w < week]
        return max(seen)[1] if seen else None

    def stamp(self):
        return f"[data: usage generated {self.generated}; schedule final through week {self.final_through()}]"


def _weeks_for(usage, key, a, b, final=False):
    """([(week, team, row or None, injured: str|None, state)], [pending weeks],
    [weeks with no known team]) for a..b.

    state is "played" (a row with snaps, or with any carry or target when the
    snap count is missing), "dnp" (a row whose snap count is a real zero),
    "injured" (listed Out/Doubtful, or Questionable and then absent, or silent
    after an Out), or "unknown" (no row and no report: a healthy scratch and a
    player the file does not track look the same). row is kept for played
    weeks only. Byes are skipped. Injury carry-forward starts from week 1."""
    out, pending, unknown, carried = [], [], [], None
    for wk in range(1, b + 1):
        team = usage.team_of(key, wk)
        if team is None:
            if wk >= a:
                unknown.append(wk)
            continue
        st = usage.state(team, wk)
        if st == "bye":
            continue
        if st == "pending":
            if wk >= a and not (final and wk not in usage.scheduled):
                pending.append(wk)
            continue
        row = usage.rows.get(key, {}).get(wk)
        if row and row["team"] != team:
            row = None
        status, injury = usage.injury.get((key, wk), ("", ""))
        reported = (key, wk) in usage.injury
        played = bool(row and row["played"] == "yes")
        hurt = None
        if not played:
            if status in INJURED or status == "Questionable":
                hurt = f"{status}: {injury}" if injury else status
            elif carried and not reported:
                hurt = f"no report after {carried}"
        if played or (reported and not hurt):
            carried = None
        elif hurt and status:
            carried = status
        state = ("played" if played else "injured" if hurt else
                 "dnp" if row and row["played"] == "no" else "unknown")
        if wk >= a:
            out.append((wk, team, row if played else None, hurt, state))
    return out, pending, unknown


def _value(usage, metric, row, team, week, position):
    """His value for one metric in one week, or None when the file has no
    figure for it (a blank cell, snap data marked unavailable, no points row).
    None is missing data, never zero."""
    if row is None:
        return None
    if metric in G.SHARE_METRICS:
        base = "touches" if metric == "position_touch_share" else "rush_att"
        mine = row.get(base)
        if mine is None:
            return None
        group = [r.get(base) for r in usage.team_rows.get((team, week), []) if r["position"] == position]
        if any(v is None for v in group):
            return None
        total = sum(group)
        return mine / total if total else None
    return row.get(metric)


def _known_values(usage, metric, weeks, position):
    """([(week, value)] with a figure, [weeks played without a figure])."""
    vals, missing = [], []
    for wk, team, row, hurt, state in weeks:
        if state != "played":
            continue
        v = _value(usage, metric, row, team, wk, position)
        if v is None:
            missing.append(wk)
        else:
            vals.append((wk, v))
    return vals, missing


def _mean_over(usage, metric, weeks, position):
    """Mean over the weeks he played that have a figure for this metric. A
    week with no row, or a blank or unavailable figure, is left out (and
    named in the outcome), never counted as zero. A real zero counts."""
    vals, _ = _known_values(usage, metric, weeks, position)
    return sum(v for _, v in vals) / len(vals) if vals else None


def _wks(ws):
    return ", ".join(f"wk{w}" for w in ws)


def _fmt(x):
    return f"{x:.2f}" if isinstance(x, float) and not x.is_integer() else f"{int(x)}"


def _bounded(ok, low, high, thr, what, span, notes, need, n_unknown):
    """A count check with some weeks unreadable: a verdict only when it is the
    same at both ends of what those weeks could be."""
    lo, hi = ok(low, thr), ok(high, thr)
    if lo != hi:
        return "ungradable", (f"{what} is between {low} and {high} in {span}{notes}: {n_unknown} "
                              f"week(s) with no row could be a healthy scratch or a gap in the file, "
                              f"and the check depends on which; {need}. Not counted as a miss.")
    either = f" (the same whichever way the {n_unknown} week(s) with no row went)" if n_unknown else ""
    return ("right" if lo else "wrong"), f"{what} is {low if low == high else f'{low}-{high}'} in {span}{notes}{either}; {need}."


def grade_one(gem, usage, pool_keys=None, final=False):
    """(status, outcome) for one gem; None while its window is not final for
    his team; ("error", why) when the player cannot be found; ("ungradable",
    why) when the window is final but the file cannot settle the check."""
    check = gem["check"]
    metric, op, thr = check["metric"], check["op"], check["threshold"]
    a, b = check["weeks"]
    if (metric in PTS or metric.split("_rank_")[-1] in PTS) and not usage.has_pts:
        return None
    key = name_key(gem["player"])
    rows = usage.rows.get(key, {})
    span = f"weeks {a}-{b}"
    if not rows and pool_keys is not None and key not in pool_keys:
        return "error", (f"{gem['player']!r} is in neither the usage file nor the player pool; "
                         f"fix the name, do not grade it")
    position = next((r["position"] for r in rows.values() if r["position"]), gem["position"])
    weeks, pending, unknown_team = _weeks_for(usage, key, a, b, final)
    if pending:
        return None
    if not rows and not weeks and usage.final_through() < b and not final:
        return None
    team_note = (f"; team unknown before his first row or report, not counted: {_wks(unknown_team)}"
                 if unknown_team else "")
    if not weeks:
        if unknown_team:
            return "ungradable", (f"No usage row or injury report places him on a team in {span}"
                                  f"{team_note}. Not counted as a miss.")
        return "void", f"His team played no final games in {span}."
    by = defaultdict(list)
    for wk, _, _, _, state in weeks:
        by[state].append(wk)
    injured = [(wk, hurt) for wk, _, _, hurt, _ in weeks if hurt]
    teams = sorted({t for _, t, _, _, _ in weeks})
    notes = (f" (teams: {', '.join(teams)})" if len(teams) > 1 else "")
    notes += ("; injured " + ", ".join(f"wk{wk} ({h})" for wk, h in injured)) if injured else ""
    notes += f"; no row (healthy scratch or not in the file) {_wks(by['unknown'])}" if by["unknown"] else ""
    notes += f"; listed with zero snaps {_wks(by['dnp'])}" if by["dnp"] else ""
    notes += team_note
    if not rows:
        notes += "; he has no usage row anywhere this season"
    need = f"needed {op} {_fmt(float(thr))}"
    ok = G.OPS[op]
    n_unk, n_play = len(by["unknown"]), len(by["played"])

    if metric == "missed_games":
        missed = len(weeks) - n_play
        return _bounded(ok, missed - n_unk, missed, thr, f"Missed games (of {len(weeks)} team games)",
                        span, notes, need, n_unk)
    if len(injured) * 2 > len(weeks) or len(injured) == len(weeks):
        return "void", (f"Out injured {len(injured)} of {len(weeks)} team games in {span}"
                        f"{notes}; the check cannot be read.")
    healthy = len(weeks) - len(injured)
    if metric == "games":
        return _bounded(ok, n_play, n_play + n_unk, thr, f"Games played (of {healthy} healthy team games)",
                        span, notes, need, n_unk)
    base = next((metric[len(p):] for p in G.RANK_PREFIXES if metric.startswith(p)), metric)
    vals, missing = _known_values(usage, base, weeks, position)
    miss_note = f"; no {base} figure (blank or unavailable) {_wks(missing)}" if missing else ""
    if not vals:
        return "ungradable", (f"No {base} figure for him in any healthy team game of {span}{notes}"
                              f"{miss_note}, so the check has nothing to measure. Not counted as a miss.")
    mine = sum(v for _, v in vals) / len(vals)
    for prefix in G.RANK_PREFIXES:
        if metric.startswith(prefix):
            same_pos = prefix == "room_rank_"
            team_by_week = {wk: t for wk, t, _, _, _ in weeks}
            mine_by_week = dict(vals)

            def group_rows(wk):
                return [r for r in usage.team_rows.get((team_by_week[wk], wk), [])
                        if r["key"] != key and (not same_pos or r["position"] == position)]

            # A rank is a comparison: a week counts only when every teammate in
            # the group who has a row that week has a figure for it. A missing
            # teammate figure would silently promote him, so the week is dropped.
            used, gap = [], []
            for wk in sorted(mine_by_week):
                rows_wk = group_rows(wk)
                if any(r["played"] != "no" and _value(usage, base, r,
                                                      team_by_week[wk], wk, position) is None
                       for r in rows_wk):
                    gap.append(wk)
                else:
                    used.append(wk)
            gap_note = f"; a teammate has no {base} figure {_wks(gap)}" if gap else ""
            if not used:
                return "ungradable", (f"No week of {span} has a {base} figure for him and every teammate "
                                      f"he is ranked against{notes}{miss_note}{gap_note}, so the rank "
                                      f"cannot be read. Not counted as a miss.")
            mine = sum(mine_by_week[w] for w in used) / len(used)
            per_mate = defaultdict(list)
            for wk in used:
                for r in group_rows(wk):
                    if r["played"] == "yes":
                        per_mate[r["key"]].append(_value(usage, base, r, team_by_week[wk], wk, position))
            means = [sum(v) / len(v) for v in per_mate.values() if len(v) * 2 >= len(used)]
            rank = 1 + sum(1 for v in means if v > mine)
            group = f"{'/'.join(teams)} {position}s" if same_pos else f"{'/'.join(teams)} skill players"
            return ("right" if ok(rank, thr) else "wrong",
                    f"Ranked {rank} of {len(means) + 1} {group} by {base} ({_fmt(mine)} per game) over "
                    f"{len(used)} week(s) where he and every teammate have a figure, in {span}{notes}"
                    f"{miss_note}{gap_note}; {need}.")
    return ("right" if ok(round(mine, 6), thr) else "wrong",
            f"{metric} averaged {_fmt(mine)} over the {len(vals)} game(s) with a figure, of {healthy} "
            f"healthy team games in {span}{notes}{miss_note}; {need}.")


def _body(outcome):
    return STAMP.sub("", outcome or "")


def grade(entries, usage, pool_keys=None, today=None, regrade=False, final=False):
    """(new entries, ids whose verdict changed, [(id, error)])."""
    today = (today or date.today()).isoformat()
    out, changed, errors = [], [], []
    for g in entries:
        g = dict(g)
        if g["status"] == "open" or regrade:
            res = grade_one(g, usage, pool_keys, final=final)
            if res and res[0] == "error":
                errors.append((g["id"], res[1]))
            elif res and (res[0], res[1]) != (g["status"], _body(g["outcome"])):
                g["status"], g["outcome"], g["graded_at"] = res[0], f"{res[1]} {usage.stamp()}", today
                changed.append(g["id"])
        out.append(g)
    return out, changed, errors


def verify(entries, usage, pool_keys=None, final=False):
    """[(id, old status, new status or 'open')] for settled gems whose verdict
    the current data would change. Writes nothing."""
    diffs = []
    for g in entries:
        if g["status"] == "open":
            continue
        res = grade_one(g, usage, pool_keys, final=final)
        new = "open" if res is None else res[0]
        if new != g["status"]:
            diffs.append((g["id"], g["status"], new))
    return diffs


def report(entries):
    """Season-end hit rates by source_type and against, n stated for each."""
    lines = []
    status = Counter(g["status"] for g in entries)
    lines.append(f"{len(entries)} gems: " + ", ".join(f"{k} {status.get(k, 0)}" for k in G.STATUSES))
    for field, values in (("source_type", G.SOURCE_TYPES), ("against", G.AGAINST)):
        lines += ["", f"by {field}: hit rate = right / (right + wrong)",
                  f"  {'':14} {'n graded':>8} {'right':>6} {'hit rate':>9} {'void':>5} {'ungr':>5} {'open':>5}"]
        for v in values:
            sub = Counter(g["status"] for g in entries if g[field] == v)
            n = sub["right"] + sub["wrong"]
            if not n and not sub:
                continue
            rate = f"{sub['right'] / n:.0%}" if n else "--"
            lines.append(f"  {v:14} {n:>8} {sub['right']:>6} {rate:>9} {sub['void']:>5} "
                         f"{sub['ungradable']:>5} {sub['open']:>5}")
    lines += ["", "Small n: a handful of gems cannot establish a source's hit rate. Gems logged by",
              "hindsight say what a gem looks like, not how often one is right."]
    return "\n".join(lines)


def pool_keys(path=None):
    """Matching keys of every pool player, read with the csv module only, so the
    weekly job needs no resolver tables (and no pandas)."""
    with open(path or G.POOL_CSV, newline="", encoding="utf-8") as fh:
        return {name_key(r.get("Player")) for r in csv.DictReader(fh) if r.get("Player")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--season", type=int, default=G.current_season())
    ap.add_argument("--regrade", action="store_true", help="re-score settled gems too")
    ap.add_argument("--verify", action="store_true", help="report settled verdicts the data would change; write nothing")
    ap.add_argument("--final", action="store_true", help="season over: ignore window weeks the schedule never had")
    ap.add_argument("--report", action="store_true", help="print hit rates by source_type and against")
    ap.add_argument("--dry-run", action="store_true", help="print verdicts, write nothing")
    args = ap.parse_args(argv)
    path = G.gems_path(args.season)
    label = f"grade_gems {args.season}"
    if not G.load(path):
        print(f"{label}: no gems in {path.name}; nothing to do")
        return 0
    usage = Usage.load(args.season)
    if usage is None or not usage.has_schedule:
        missing = "usage file" if usage is None else f"schedule (lines_{args.season}.csv)"
        print(f"{label}: ERROR no {missing}; nothing graded", file=sys.stderr)
        print(f"{label}: error, missing {missing}")
        return 2
    keys = pool_keys()
    if args.verify:
        diffs = verify(G.load(path), usage, keys, final=args.final)
        for gid, old, new in diffs:
            print(f"  would change {gid}: {old} -> {new}")
        print(f"{label}: verify, {len(diffs)} settled verdict(s) would change; {usage.stamp()}")
        return 1 if diffs else 0
    result = {}

    def regrade(entries):
        new, changed, errors = grade(entries, usage, keys, regrade=args.regrade, final=args.final)
        result.update(new=new, changed=changed, errors=errors)
        return entries if args.dry_run else new

    entries = G.modify(path, regrade)
    for g in result["new"]:
        if g["id"] in result["changed"]:
            print(f"  {g['status']:5} {g['player']:20} {G.format_check(g['check'])}: {_body(g['outcome'])}")
    for gid, why in result["errors"]:
        print(f"  ERROR {gid}: {why}", file=sys.stderr)
    status = Counter(g["status"] for g in result["new"])
    if args.report:
        print(report(result["new"]))
    print(f"{label}: graded {len(result['changed'])}{' (dry run)' if args.dry_run else ''}, "
          f"open {status['open']}, settled {sum(status[s] for s in ('right', 'wrong', 'void'))}, "
          f"ungradable {status['ungradable']}, "
          f"errors {len(result['errors'])}; {usage.stamp()}")
    del entries
    return 2 if result["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
