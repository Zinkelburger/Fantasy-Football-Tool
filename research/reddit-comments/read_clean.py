"""A model whose training ended before a season reads its summers: no tools, no project files, nothing but the text.

    python3 read_clean.py 2025 claude-opus-4-5-20251101 opus45_a opus45_b

Writes local/<year>/<reader>/rNN.jsonl. Resumable: a file check_summer.py calls ok is left alone.
"""
import concurrent.futures as cf
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
END = "\n\nYou have no tools. Answer with the JSON lines only, one per player, every player, in file order. No other text.\n\n# The file\n\n"


def ok(y, reader, nn):
    return subprocess.run([sys.executable, HERE / "check_summer.py", y, reader, nn], capture_output=True, text=True).stdout.strip()


def read(job):
    y, model, reader, nn = job
    out = HERE / f"local/{y}/{reader}/r{nn}.jsonl"
    out.parent.mkdir(exist_ok=True)
    if ok(y, reader, nn) == "ok":
        return f"{reader} {nn} done before"
    text = (HERE / "READER.md").read_text() + END + (HERE / f"local/{y}/d{nn}.md").read_text()
    why = ""
    for _ in range(3):
        with tempfile.TemporaryDirectory() as empty:
            p = subprocess.run(["claude", "-p", "--model", model, "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--output-format", "json"],
                               input=text, capture_output=True, text=True, cwd=empty, env={k: v for k, v in os.environ.items() if k != "CLAUDECODE"})
        try:
            d = json.loads(p.stdout)
            d = d[-1] if isinstance(d, list) else d
            if d.get("is_error") or list(d["modelUsage"]) != [model]:
                why = f"{d.get('result', '')[:200]} models {list(d.get('modelUsage') or {})}"
                continue
            out.write_text("\n".join(x for x in d["result"].splitlines() if x.startswith("{")) + "\n")
        except (ValueError, KeyError) as e:
            why = f"{type(e).__name__} {p.stderr[:200]}"
            continue
        why = ok(y, reader, nn)
        if why == "ok":
            return f"{reader} {nn} ok"
    return f"{reader} {nn} FAILED: {why[:400]}"


if __name__ == "__main__":
    y, model, *readers = sys.argv[1:]
    jobs = [(y, model, r, f[1:3]) for r in readers for f in sorted(os.listdir(HERE / f"local/{y}")) if f.startswith("d") and f.endswith(".md")]
    with cf.ThreadPoolExecutor(4) as pool:
        for line in pool.map(read, jobs):
            print(line, flush=True)
