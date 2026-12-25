"""dsh headless on loopback. Only the parent knows the upstream credential."""
from http.server import HTTPServer, BaseHTTPRequestHandler
import http.client
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
MODEL = "deepseek-flash"
VERSION = "0.1.0-rc.6"
DISABLE = """session-title-llm llm-retry llm-pi-ai session-telemetry-otel
tool-bash tool-jobs tool-fs tool-fs-search agent-instructions skill-filesystem tool-skill
subagent subagent-spawn-in-process subagent-fork-in-process tool-subagent-control
tool-subagent-list-agents tool-subagent tool-subagent-fork tool-subagent-report
workflow-worker-thread tool-workflow tool-todo tool-goal tool-ralph tool-str-replace-editor
web web-search-deepseek tool-web plan-mode repeat-tool-reminder""".split()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def compact(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":")).encode()


def patch():
    # JSON is also YAML. Avoid parsing a real user's profiles or credentials.
    return [dict(id=k, disabled=True) for k in DISABLE] + [
        dict(id="llm-deepseek", config=dict(thinking="disabled", models=[dict(id=MODEL, name=MODEL)])),
        dict(id="agent-default-model", config=dict(provider="deepseek-official", model=MODEL)),
        dict(id="system-prompt", config=dict(persona="You are a coding agent in an isolated workspace.")),
        dict(insert=[dict(id="dev-workspace", name=str(HERE/"workspace.mjs"))])]


def official(payload, timeout, *, response_limit=2_000_000):
    client = http.client.HTTPSConnection("api.deepseek.com", timeout=min(75, timeout))
    def expired(*_):
        raise TimeoutError("provider deadline")
    old = signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, min(75, timeout))
    try:
        client.request("POST", "/chat/completions", body=payload, headers={
            "Content-Type": "application/json", "Authorization": "Bearer "+os.environ["DEEPSEEK_API_KEY"]})
        response = client.getresponse()
        require(response.status == 200, f"provider HTTP {response.status}")
        raw = response.read(response_limit)
        require(len(raw) < response_limit, "response size")
        return raw
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)
        client.close()


def decode(raw):
    usage, finish, ids, done, models = None, None, [], False, set()
    for line in raw.splitlines():
        if not line.startswith(b"data:"):
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            done = True
            break
        chunk = json.loads(data)
        if chunk.get("model"):
            models.add(chunk["model"])
        if chunk.get("usage"):
            usage = chunk["usage"]
        for choice in chunk.get("choices", []):
            finish = choice.get("finish_reason") or finish
            for call in choice.get("delta", {}).get("tool_calls", []):
                if call.get("id"):
                    ids.append(call["id"])
    require(done and usage and finish and len(models) == 1, "incomplete provider result")
    return usage, finish, ids, models.pop()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        session = self.server.trial
        try:
            require(not session.error and self.path.startswith(self.server.route+"/"), "closed")
            n = int(self.headers["Content-Length"])
            require(0 < n <= 1_000_000, "request size")
            req = json.loads(self.rfile.read(n))
            route = self.path[len(self.server.route):]
            if route == "/tool":
                raw, mime = compact({"text":session.tool(req)}), "application/json"
            else:
                require(route == "/chat/completions", "unknown endpoint")
                raw, mime = session.model(req), "text/event-stream"
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        except Exception as e:
            session.error = session.error or (str(e)[:100] if isinstance(e, ValueError) and
                                              type(e) is ValueError else type(e).__name__)
            self.send_error(400)


def drive(root, trial, prompt, debug=False, *, profile=None):
    with HTTPServer(("127.0.0.1", 0), Handler) as server, tempfile.TemporaryFile() as stderr:
        server.trial = trial
        server.route = "/"+secrets.token_hex(24)
        server.timeout = 0.05
        overlay = root/"overlay.json"
        overlay.write_bytes(compact(patch() if profile is None else profile))
        home = root/"home"
        home.mkdir()
        env = dict(HOME=str(home), DSH_HOME=str(home/"dsh"), DSH_TELEMETRY_MODE="DISABLED",
                   PATH="/opt/homebrew/bin:/bin:/usr/bin", DEEPSEEK_API_KEY="loopback-only",
                   DEEPSEEK_BASE_URL=f"http://127.0.0.1:{server.server_port}"+server.route)
        require(subprocess.check_output(["dsh","--version"], env=env, cwd=home,
                                        text=True).strip() == VERSION, "dsh version")
        proc = subprocess.Popen(["dsh", "--profile", "headless", "--patch", str(overlay), prompt],
                                cwd=root/"work", env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=stderr, start_new_session=True)
        try:
            while proc.poll() is None and not trial.error and time.monotonic() < trial.deadline:
                server.handle_request()
            if proc.poll() is None:
                trial.error = trial.error or "deadline"
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        if debug:
            stderr.seek(0)
            print("probe", proc.returncode, trial.error, stderr.read(1200).decode(errors="replace"))
        return proc.returncode
