"""Step 2: Opus 5.6 writes the files. No tools, no project files, only WRITER.md and the lines.

    python3 write_files.py 2026          # local/2026/f00.jsonl ...; resumable
"""
import concurrent.futures as cf
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
MODEL = "claude-opus-5-6"
AVAIL, ROLE = {"ready", "doubt", "out_short", "out_long", "unknown"}, {"lead", "lead_split", "even_split", "second", "depth", "unknown"}
CLI = ["claude", "-p", "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--output-format", "json"]


def ask(text, model=MODEL):
    """One question to a model that sees nothing else. -> its answer"""
    with tempfile.TemporaryDirectory() as empty:
        p = subprocess.run([*CLI, "--model", model], input=text, capture_output=True, text=True, cwd=empty, env={k: v for k, v in os.environ.items() if k != "CLAUDECODE"})
    d = json.loads(p.stdout)
    d = d[-1] if isinstance(d, list) else d
    if d.get("is_error") or list(d["modelUsage"]) != [model]:
        raise RuntimeError(f"{str(d.get('result'))[:200]} {list(d.get('modelUsage') or {})}")
    return d["result"]


def faults(source, answer):
    size = {b.split(" ", 2)[1]: len(re.findall(r"^\d+\. ", b, re.M)) for b in re.split(r"(?m)^(?=## )", source) if b.strip()}
    bad, got = [], []
    for x in answer.splitlines():
        try:
            r = json.loads(x)
            got.append(r["id"])
            if r["avail"] not in AVAIL or r["role"] not in ROLE or r["trust"] not in (1, 2, 3):
                bad.append(f"{r['id']} word")
            src = [*r["avail_src"], *r["role_src"], *r["room_src"], *r["case_src"], *(n for u in r["usage"] for n in u["src"])]
            if any(not 1 <= int(n) <= size.get(r["id"], 0) for n in src):
                bad.append(f"{r['id']} line number")
        except (ValueError, KeyError, TypeError) as e:
            bad.append(f"{type(e).__name__} {e} in {x[:60]}")
    if got != list(size):
        bad.append(f"players {len(got)} of {len(size)}")
    return bad


def write(job):
    y, src = job
    source, out = src.read_text(), src.with_name(src.name.replace("s", "f", 1)).with_suffix(".jsonl")
    if out.exists() and not faults(source, out.read_text()):
        return f"{out.name} done before"
    why = "?"
    for _ in range(3):
        try:
            a = ask((HERE / "WRITER.md").read_text() + "\n\nAnswer with the JSON lines only, every player, in file order.\n\n# The players\n\n" + source)
        except (RuntimeError, ValueError, KeyError) as e:
            why = f"{type(e).__name__} {e}"
            continue
        a = "\n".join(x for x in a.splitlines() if x.startswith("{")) + "\n"
        why = faults(source, a)
        if not why:
            out.write_text(a)
            return f"{out.name} ok"
    return f"{out.name} FAILED {why}"


if __name__ == "__main__":
    y = sys.argv[1]
    with cf.ThreadPoolExecutor(5) as pool:
        for line in pool.map(write, [(y, s) for s in sorted((HERE / f"local/{y}").glob("s[0-9][0-9].md"))]):
            print(y, line, flush=True)
