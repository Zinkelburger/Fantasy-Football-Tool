#!/usr/bin/env python3
"""Personal draft dashboard + streaming Claude Code bridge (stdlib only).

Run: python3 webapp/local_server.py [--save-draft-logs]
Uses the installed Claude Code subscription login. No API key is accepted.

--save-draft-logs (off by default) lets the page POST its draft log to
/api/draft-log, written under data/draft_logs/<season>/. That directory is
not gitignored, so nothing is written there unless you ask for it.
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import secrets
import selectors
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

WEBAPP = Path(__file__).resolve().parent
REPO = WEBAPP.parent
MAX_BODY = 300_000
MAX_LOG_BODY = 20_000_000
TIMEOUT = 150
# A pinned model id, not the floating "sonnet" alias, so the same prompt
# goes to the same model all season. The page shows the model the CLI
# reports; if it differs from this, the answer is labelled a fallback.
CLAUDE_MODEL = "claude-sonnet-5-5"


def claude_env():
    env = os.environ.copy()
    for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX",
                "CLAUDE_CODE_USE_FOUNDRY", "CLAUDECODE"):
        env.pop(key, None)
    return env


def claude_command(system):
    return [shutil.which("claude") or "claude", "-p", "--model", CLAUDE_MODEL,
            "--output-format", "stream-json", "--verbose",
            "--include-partial-messages", "--safe-mode", "--tools", "",
            "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            "--no-session-persistence", "--system-prompt", system]


def login_status():
    if not shutil.which("claude"):
        return {"ready": False, "error": "Claude Code is not installed. Install it, then run claude auth login."}
    try:
        result = subprocess.run(["claude", "auth", "status"], env=claude_env(),
                                capture_output=True, text=True, timeout=10)
        auth = json.loads(result.stdout)
        ready = bool(auth.get("loggedIn") and auth.get("authMethod") == "claude.ai")
        return {"ready": ready, "model": CLAUDE_MODEL, "error": "" if ready else
                "Run claude auth login in your terminal and sign in with your Claude subscription."}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {"ready": False, "error": "Could not check Claude Code login. Run claude auth status in your terminal."}


def stream_claude(messages, timeout=None):
    """Yield only public answer text/status; never relay CLI init/auth metadata.
    The one CLI launch for /api/claude/chat and ask_claude (preflight A1)."""
    timeout = timeout or TIMEOUT
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    prompt = "\n\n".join(m["content"] for m in messages if m["role"] == "user")
    with tempfile.TemporaryDirectory(prefix="ff-draft-") as work, tempfile.TemporaryFile() as errors, tempfile.TemporaryFile() as input_file:
        input_file.write(prompt.encode())
        input_file.seek(0)
        proc = subprocess.Popen(claude_command(system), stdin=input_file,
                                stdout=subprocess.PIPE, stderr=errors, cwd=work,
                                env=claude_env(), start_new_session=True)
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout, selectors.EVENT_READ)
                started = time.monotonic()
                buffer = b""
                answer = ""
                last_ping = started
                while time.monotonic() - started < timeout:
                    if not sel.select(1):
                        if time.monotonic() - last_ping >= 5:
                            yield {"waiting": True}
                            last_ping = time.monotonic()
                        continue
                    chunk = os.read(proc.stdout.fileno(), 65536)
                    if not chunk:
                        break
                    buffer += chunk
                    while b"\n" in buffer:
                        line, buffer = buffer.split(b"\n", 1)
                        if not line.strip():
                            continue
                        item = json.loads(line)
                        if item.get("type") == "system" and item.get("subtype") == "init":
                            yield {"model": item.get("model", CLAUDE_MODEL)}
                        elif item.get("type") == "stream_event":
                            delta = item.get("event", {}).get("delta", {})
                            if delta.get("type") == "text_delta":
                                text = delta.get("text", "")
                                answer += text
                                yield {"text": text}
                        elif item.get("type") == "result":
                            if item.get("is_error"):
                                message = item.get("result") or "; ".join(item.get("errors", []))
                                raise RuntimeError(message or "Claude Code could not answer. Check your subscription usage and login.")
                            final = item.get("result", "")
                            if not answer and final:
                                yield {"text": final}
                            elif final.startswith(answer) and len(final) > len(answer):
                                yield {"text": final[len(answer):]}
                            if not answer and not final:
                                raise RuntimeError("Claude returned an empty answer. Try again.")
                            yield {"done": True}
                            return
                if time.monotonic() - started >= timeout:
                    raise RuntimeError("Claude took too long. Try again; draft tracking still works.")
                raise RuntimeError("Claude Code exited before completing. Check claude auth status and try again.")
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
            proc.stdout.close()


HEALTH_PROMPT = "Reply with the single word OK"


def ask_claude(prompt=HEALTH_PROMPT, system="Answer in one word.", timeout=60):
    """One blocking Ask AI call through the chat endpoint's own path:
    login_status(), then stream_claude() (same command, model, flags and
    environment stripping). Returns {ok, text, model, error}; never
    raises for a CLI failure. engine/draft_preflight.py check A1 uses it."""
    auth = login_status()
    if not auth.get("ready"):
        return {"ok": False, "text": "", "model": None, "error": auth.get("error") or "not logged in"}
    text, model = "", None
    stream = stream_claude([{"role": "system", "content": system},
                            {"role": "user", "content": prompt}], timeout=timeout)
    try:
        for event in stream:
            if "model" in event:
                model = event["model"]
            text += event.get("text", "")
    except (RuntimeError, OSError, ValueError) as e:
        return {"ok": False, "text": text, "model": model, "error": str(e) or type(e).__name__}
    finally:
        stream.close()
    if not text.strip():
        return {"ok": False, "text": "", "model": model, "error": "empty answer"}
    return {"ok": True, "text": text.strip(), "model": model, "error": ""}


def save_draft_log(text, root=REPO, now=None):
    """Write one exported draft log (JSON Lines) under data/draft_logs/<season>/.
    Every line must parse as a JSON object, and none may carry an API key
    field with a value. Returns the path relative to the repo."""
    lines = [l for l in text.split("\n") if l.strip()]
    if not lines:
        raise ValueError("Empty draft log.")
    season = None
    for line in lines:
        rec = json.loads(line)
        if not isinstance(rec, dict):
            raise ValueError("Each line must be a JSON object.")
        settings = rec.get("settings") or {}
        if isinstance(settings, dict) and settings.get("apiKey") not in (None, "", "(set, not logged)"):
            raise ValueError("Refusing a log that carries an API key.")
        if rec.get("type") == "draft_start" and season is None:
            season = rec.get("season")
    season = str(season) if re.fullmatch(r"\d{4}", str(season or "")) else "unknown"
    stamp = (now or datetime.now()).strftime("%Y-%m-%dT%H%M%S")
    folder = Path(root) / "data" / "draft_logs" / season
    folder.mkdir(parents=True, exist_ok=True)
    body = "\n".join(lines) + "\n"
    # Two saves in the same second (double click, autosave + export) must not
    # overwrite each other: open exclusively and add a counter on collision.
    for n in range(1000):
        path = folder / (f"{stamp}.jsonl" if n == 0 else f"{stamp}-{n}.jsonl")
        try:
            with open(path, "x", encoding="utf-8") as f:
                f.write(body)
            return str(path.relative_to(root))
        except FileExistsError:
            continue
    raise ValueError("Too many draft logs saved in the same second.")


class DraftServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, save_logs=False):
        super().__init__(address, Handler)
        self.token = secrets.token_urlsafe(32)
        self.ai_lock = threading.Lock()
        self.save_logs = save_logs


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEBAPP), **kwargs)

    def local_request(self):
        port = self.server.server_port
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        return host in hosts and (origin is None or origin == f"http://{host}")

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def send_json(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.local_request():
            return self.send_json(403, {"error": "Open the dashboard on localhost."})
        path = urlsplit(self.path).path
        if path == "/api/claude/status":
            return self.send_json(200, {"service": "ffda-claude", "token": self.server.token,
                                        "draftLogSave": self.server.save_logs, **login_status()})
        return super().do_GET()

    def do_HEAD(self):
        if not self.local_request():
            return self.send_json(403, {"error": "Local requests only."})
        return super().do_HEAD()

    def send_head(self):
        # Serve only dashboard assets, not Python source, tests or directory listings.
        path = Path(self.translate_path(self.path)).resolve()
        if path == WEBAPP:
            path = WEBAPP / "index.html"
        if (not path.is_relative_to(WEBAPP) or not path.is_file()
                or path.suffix not in {".html", ".js", ".css", ".png", ".svg", ".ico"}):
            self.send_error(404)
            return None
        return super().send_head()

    def post_draft_log(self):
        if not self.server.save_logs:
            return self.send_json(403, {"error": "Saving logs is off. Restart with --save-draft-logs, or use Export draft log."})
        if self.headers.get_content_type() not in {"application/x-ndjson", "application/json", "text/plain"}:
            return self.send_json(415, {"error": "Expected JSON Lines."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_LOG_BODY:
                return self.send_json(413, {"error": "Draft log is too large or empty."})
            self.connection.settimeout(30)
            path = save_draft_log(self.rfile.read(size).decode("utf-8"))
        except (ValueError, UnicodeDecodeError, OSError) as e:
            return self.send_json(400, {"error": f"Invalid draft log: {e}"})
        return self.send_json(200, {"path": path})

    def do_POST(self):
        if (not self.local_request() or not secrets.compare_digest(
                self.headers.get("X-FFDA-Token", ""), self.server.token)):
            return self.send_json(403, {"error": "Reload your local dashboard and try again."})
        if urlsplit(self.path).path == "/api/draft-log":
            return self.post_draft_log()
        if urlsplit(self.path).path != "/api/claude/chat":
            return self.send_json(404, {"error": "Unknown endpoint."})
        if self.headers.get_content_type() != "application/json":
            return self.send_json(415, {"error": "Expected JSON."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY:
                return self.send_json(413, {"error": "Draft request is too large or empty."})
            self.connection.settimeout(15)
            body = json.loads(self.rfile.read(size))
            messages = body.get("messages")
            if (not isinstance(messages, list) or not 1 <= len(messages) <= 4
                    or any(not isinstance(m, dict) or m.get("role") not in {"system", "user"}
                           or not isinstance(m.get("content"), str) for m in messages)
                    or not any(m["role"] == "user" and m["content"].strip() for m in messages)):
                raise ValueError("Invalid messages")
        except (ValueError, AttributeError, OSError):
            return self.send_json(400, {"error": "Invalid draft request."})
        if not self.server.ai_lock.acquire(blocking=False):
            return self.send_json(409, {"error": "Claude is already answering a draft question. Wait for it to finish."})
        try:
            auth = login_status()
            if not auth["ready"]:
                return self.send_json(503, {"error": auth["error"]})
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            stream = stream_claude(messages)
            try:
                for event in stream:
                    self.wfile.write((json.dumps(event) + "\n").encode())
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                pass
            except (RuntimeError, OSError, ValueError) as e:
                self.wfile.write((json.dumps({"error": str(e)}) + "\n").encode())
                self.wfile.flush()
            finally:
                stream.close()
        finally:
            self.server.ai_lock.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--save-draft-logs", action="store_true",
                        help="accept POST /api/draft-log and write data/draft_logs/<season>/*.jsonl (off by default)")
    args = parser.parse_args()
    server = DraftServer(("127.0.0.1", args.port), save_logs=args.save_draft_logs)
    status = login_status()
    print(f"Draft dashboard: http://localhost:{server.server_port}", flush=True)
    print(f"Claude {CLAUDE_MODEL}: " + ("subscription login ready" if status["ready"] else status["error"]), flush=True)
    print("Draft logs: " + ("saved under data/draft_logs/ on request" if args.save_draft_logs
                            else "download only (start with --save-draft-logs to save into the repo)"), flush=True)
    print("Keep this terminal open. Ctrl+C stops the local server.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
