"""Step 4: Opus 5.6 drafts, pick by pick, against eleven family drafters. Each draft is one conversation with a model that has no tools and sees
nothing but what is written here.

    ../../.venv-league-sim/bin/python draft.py 2025 files 0 24      # season, arm (board, files, names), first and last+1 draft

Writes local/drafts/<year>_<arm>_<i>.json; resumable. Draft i sits in seat i % 12 + 1.
"""
import concurrent.futures as cf
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

import sim
from simfl.strategies import BPA

MODEL, OUT = "claude-opus-5-6", sim.L / "drafts"
RULES = """You are drafting one team in a 12-team snake draft for a family fantasy football league. Your aim is to win the league.

League: standard scoring, no points for catches (passing 1 per 25 yards, 4 a touchdown, -2 an interception; rushing and receiving 1 per 10 yards, 6 a touchdown; -2 a lost fumble).
Each week you start 1 QB, 2 RB, 2 WR, 1 RB/WR flex, 1 TE, 1 K, 1 D/ST; 7 more sit on the bench. 16 rounds. 14 regular-season weeks, then playoffs for the best 6.
After the draft lineups are set by recent form and only healthy men start; free agents can be claimed each week, the worst teams first.
The other eleven are family members who follow the market price loosely and reach often. The market price is the average pick at which drafters took a player.
You make the first 14 picks. A kicker and a D/ST are added for you in the last two rounds, so never think about them. At most 2 QB, 2 TE, 8 RB, 8 WR.
"""
SEES = {
    "board": """Players have code numbers in place of names. You see each man's position, market price, team code (two men with one code are team-mates) and whether he is a rookie.""",
    "files": """Players have code numbers in place of names. You see each man's position, market price, team code (two men with one code are team-mates) and whether he is a rookie.
You also have a file on every player: what Reddit reported this summer up to today, compiled from posts and comments. Health and role are given for week 1. `trust` runs from 1 (guesses) to 3 (several solid
reports). Use the files as you build the team: who is hurt, who has the job, who backs up whom, which man fits what your roster still needs. The market price already holds most of what is widely known.""",
    "names": """You see each man's name, position, market price, NFL team and whether he is a rookie. It is the day before the {y} season. Draft with what could be known that day.""",
}
ANSWER = """
On each turn answer with two lines and nothing else:
PICK <code>
WHY <at most 25 words>"""


class Talk:
    """One conversation with the model."""

    def __init__(self, system):
        self.dir = tempfile.TemporaryDirectory()
        (pathlib.Path(self.dir.name) / "system.txt").write_text(system)       # too long for a command line
        self.p = subprocess.Popen(["claude", "-p", "--model", MODEL, "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--system-prompt-file", "system.txt",
                                   "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  text=True, cwd=self.dir.name, env={k: v for k, v in os.environ.items() if k != "CLAUDECODE"})

    def say(self, text):
        self.p.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": text}]}}) + "\n")
        self.p.stdin.flush()
        for x in self.p.stdout:
            d = json.loads(x)
            if d.get("type") == "result":
                if d.get("is_error") or MODEL not in d.get("modelUsage", {MODEL: 1}):
                    raise RuntimeError(str(d.get("result"))[:200])
                return d["result"]
        raise RuntimeError("the conversation ended")

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=30)
        self.dir.cleanup()


def note(r, code_of):
    """A player's file as the drafter reads it; [M2] becomes the team-mate's code."""
    src = " ".join
    use = "; ".join(u["say"] for u in r["usage"]) or "nothing found"
    t = src([f"health: {r['avail']}. {r['avail_note']}", f"| role: {r['role']}. {r['role_note']}", f"| use: {use}", f"| room: {r['room']}", f"| if right: {r['if_right']}", f"| if wrong: {r['if_wrong']}", f"| trust {r['trust']}"])
    return re.sub(r"\[M(\d+)\]", lambda m: code_of(int(m[1])), t).replace("[P]", "he")


class Opus(BPA):
    """Takes the place of a board-order drafter; everything after the draft is the same."""

    def __init__(self, y, arm):
        super().__init__()
        self.y, self.arm, self.log, self.wrong = y, arm, [], 0
        self.code, self.row = sim.ids(y)
        pool, _ = sim.season(y)
        teams = sorted({r["team"] for r in self.row.values()})
        import random
        random.Random(y).shuffle(teams)
        tcode = {t: f"T{i:02}" for i, t in enumerate(teams, 1)}
        self.men, self.back = {}, {}
        for p in pool:
            if p.pid in self.code:
                c = self.code[p.pid]
                r = self.row[c]
                self.back[c] = p.pid
                self.men[p.pid] = f"{c} {p.pos} price {r['price']:.0f} " + (f"{r['name']}, {r['team']}" if arm == "names" else tcode[r["team"]]) + (" rookie" if p.rookie else "")
        system = RULES + SEES[arm].format(y=y) + ANSWER
        if arm == "files":
            by = {(r["team"], sim.D.norm_name(r["name"])): c for c, r in self.row.items()}
            notes = {}
            for f in sorted((sim.L / str(y)).glob("f[0-9][0-9].jsonl")):
                for x in f.read_text().splitlines():
                    q = json.loads(x)
                    r = self.row[q["id"]]
                    notes[q["id"]] = note(q, lambda i, r=r: by.get((r["team"], sim.D.norm_name(r["mates"][i - 1])), "a team-mate off the board") if i <= len(r["mates"]) else "a team-mate")
            assert set(notes) == set(self.row), "a file is missing"
            system += "\n\n# The files\n\n" + "\n".join(f"{c}: {notes[c]}" for c in sorted(notes, key=lambda c: self.row[c]["price"]))
        self.talk, self.seen = Talk(system), 0

    def pick(self, state, team, rng):
        rnd = len(team.roster) + 1
        elig = state.eligible_positions(team) & {"QB", "RB", "WR", "TE"}
        if rnd > 14:
            return super().pick(state, team, rng)
        free = [p for p in state.available if p.pid in self.men and p.pos in elig]
        show = free[:28]
        for pos in sorted(elig):
            show += [p for p in free if p.pos == pos][:7]
        show = sorted({p.pid: p for p in show}.values(), key=lambda p: p.draft_rank)
        gone = [f"{self.code[p.pid]} {p.pos}" for p in state.order[self.seen:] if p.pid in self.code]
        self.seen = len(state.order)
        n = 12
        mine = state.overall_pick
        later = next((k for k in range(mine + 1, 12 * 14 + 1) if (((k - 1) % 12) if ((k - 1) // 12) % 2 == 0 else 11 - (k - 1) % 12) == team.idx), None)
        have = {pos: sum(1 for t in state.teams if t.idx != team.idx and t.count_pos(pos)) for pos in ("QB", "TE")}
        ask = (f"Round {rnd}, pick {mine} overall. " + (f"Your next pick is {later}.\n" if later else "This is your last pick.\n")
               + "Your team: " + ("; ".join(self.men.get(p.pid, p.name) for p in team.roster) or "nobody yet") + "\n"
               + (f"Taken since your last turn: {', '.join(gone)}\n" if gone else "") + f"Of the other {n - 1} teams {have['QB']} have a QB and {have['TE']} a TE.\n"
               + "On the board, by price:\n" + "\n".join(self.men[p.pid] for p in show))
        ok = {self.code[p.pid]: p for p in free}
        for _ in range(3):
            a = self.talk.say(ask)
            m = re.search(r"PICK\s+(\d\d-\d{3})", a)
            if m and m[1] in ok:
                p = ok[m[1]]
                self.log.append(dict(round=rnd, overall=mine, code=m[1], name=p.name, pos=p.pos, price=p.adp, why=(re.search(r"WHY\s+(.*)", a) or [0, ""])[1], board=[self.code[q.pid] for q in show[:15]]))
                return p
            self.wrong += 1
            ask = "That is not a code you can take now. Answer again: PICK <code from the list>, then WHY."
        raise RuntimeError(f"no legal pick in round {rnd}: {a[:120]}")


def one(job):
    y, arm, i = job
    f = OUT / f"{y}_{arm}_{i:02}.json"
    if f.exists():
        return f"{f.name} done before"
    for k in range(3):
        hero = None
        try:
            hero = Opus(y, arm)
            r = sim.play(y, hero, i % 12, i)
            f.write_text(json.dumps(dict(r, arm=arm, log=hero.log, wrong=hero.wrong), ensure_ascii=False))
            return f"{f.name} all-play {r['ap']:.3f} wins {r['wins']:.1f} wrong codes {hero.wrong}"
        except (RuntimeError, OSError, ValueError) as e:
            why = f"{type(e).__name__} {e}"
        finally:
            if hero:
                try:
                    hero.talk.close()
                except Exception:  # noqa: BLE001
                    hero.talk.p.kill()
    return f"{f.name} FAILED {why}"


if __name__ == "__main__":
    y, arm, a, b = int(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    OUT.mkdir(exist_ok=True)
    sim.season(y), sim.ids(y)
    with cf.ThreadPoolExecutor(6) as pool:
        for x in pool.map(one, [(y, arm, i) for i in range(a, b)]):
            print(x, flush=True)
