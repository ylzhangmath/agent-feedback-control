"""Run the isolated engineering check only. No formal enrollment or external model."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import queue
import shutil
import signal
import subprocess
import tempfile
from threading import Thread
import time

from local_model import Local, Provider, Session
from materials import CASES, commands, prepare, request
from watch import Watch


def reader(stream, incoming):
    try:
        for line in stream:
            incoming.put(json.loads(line))
    finally:
        incoming.put(None)


def launch(root, folder, url):
    home = root / "home"
    home.mkdir(mode=0o700)
    (home / "config.toml").write_text(f"""
model_provider = "localdev"
model = "local-qwen3"
web_search = "disabled"
check_for_update_on_startup = false
[analytics]
enabled = false
[model_providers.localdev]
name = "Offline development only"
base_url = "{url}"
wire_api = "responses"
request_max_retries = 0
stream_max_retries = 0
requires_openai_auth = false
[features]
shell_snapshot = false
""")
    env = dict(HOME=str(home), CODEX_HOME=str(home), TMPDIR=str(root),
               PATH="/usr/bin:/bin:/usr/sbin:/sbin", LANG="en_US.UTF-8",
               HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1",
               NO_PROXY="127.0.0.1,localhost", RUST_LOG="error")
    return subprocess.Popen([shutil.which("codex"), "app-server", "--stdio"], env=env,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            cwd=folder, start_new_session=True)


def execute(name, root, folder, endpoint):
    case = CASES[name]
    session = endpoint.session
    begin = time.monotonic()
    proc = launch(root, folder, endpoint.url)
    incoming = queue.Queue()
    reader_thread = Thread(target=reader, args=(proc.stdout, incoming), daemon=True)
    reader_thread.start()
    sent, counts = [], Counter()
    watch = None
    observed_tools = []
    terminal = None

    def send(method, params):
        if method not in ("initialize", "initialized", "thread/start", "turn/start") or method in sent:
            raise RuntimeError("outbound contract")
        sent.append(method)
        payload = dict(method=method, params=params)
        if method != "initialized":
            payload["id"] = len(sent)
        proc.stdin.write((json.dumps(payload) + "\n").encode())
        proc.stdin.flush()
        return payload.get("id")

    def until(ident):
        nonlocal terminal
        while True:
            timeout = 120 - (time.monotonic()-begin)
            if timeout <= 0:
                raise TimeoutError("development time limit")
            msg = incoming.get(timeout=timeout)
            if msg is None:
                raise RuntimeError("host closed")
            if "method" not in msg:
                if "error" in msg:
                    raise RuntimeError(("rpc", msg["error"]["code"], msg["error"]["message"][:140]))
                if ident is not None and msg.get("id") == ident:
                    return msg["result"]
                continue
            method = msg["method"]
            counts[method] += 1
            if "id" in msg:
                raise RuntimeError("unexpected server request " + method)
            p = msg.get("params", {})
            if method == "error" and not p.get("willRetry"):
                raise RuntimeError(str(p.get("error", {}).get("message", "stream failure"))[:140])
            if method == "item/completed" and p["item"]["type"] == "commandExecution":
                item = p["item"]
                observed_tools.append([item["status"], item.get("exitCode"), item.get("durationMs")])
            if watch is not None:
                watch.accept(method, p)
            if method == "turn/completed":
                terminal = p["turn"]["status"]
                if ident is None:
                    return

    try:
        until(send("initialize", dict(clientInfo=dict(name="local_dev_review", version="0.1"))))
        send("initialized", {})
        result = until(send("thread/start", dict(ephemeral=True, cwd=str(folder),
                                                sandbox="workspace-write", approvalPolicy="never",
                                                model="local-qwen3", modelProvider="localdev")))
        if result["modelProvider"] != "localdev" or result["model"] != "local-qwen3":
            raise RuntimeError("unexpected provider")
        if result["sandbox"]["type"] != "workspaceWrite" or result["sandbox"].get("networkAccess"):
            raise RuntimeError("tool sandbox mismatch")
        tid = result["thread"]["id"]
        watched = sorted({*case["source"], case["target"], "project.py"})
        watch = Watch(name, tid, folder, commands(case), {"public_check": watched})
        watch.start(request(case))
        until(send("turn/start", {"threadId": tid, "input": [{"type": "text", "text": request(case)}]}))
        if terminal is None:
            until(None)
        wall = time.monotonic()-begin
        return dict(run=name, kind="development_only", sandbox="workspaceWrite", real_publish=False,
                    host_elapsed_ms=round(wall*1000, 3), outbound=sent, counts=dict(counts),
                    terminal=terminal, model_calls=session.calls, tool_receipts=observed_tools,
                    final_files={p: (folder / p).is_file() for p in [case["target"], "draft.zip"]},
                    shadow=watch.report())
    except Exception:
        print("Development path stopped", name, "methods", sent, dict(counts),
              "provider", session.error, "calls", len(session.calls), "receipts", observed_tools,
              "gaps", sorted(watch.state.gaps) if watch else [])
        raise
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=2)
        reader_thread.join(timeout=2)
        proc.stdout.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--case", choices=list(CASES), required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError("select a new output, never overwrite a first run")
    version = subprocess.check_output(["codex", "--version"], text=True).strip()
    if version != "codex-cli 0.179.0":
        raise ValueError("recheck protocol for new build")
    model = Local(args.weights)
    with tempfile.TemporaryDirectory(prefix="fc-dev-") as tmp:
        root = Path(tmp).resolve()
        folder = root / "work"
        prepare(folder, CASES[args.case])
        with Provider(Session(model, CASES[args.case])) as endpoint:
            data = execute(args.case, root, folder, endpoint)
    data["cli"] = version
    with args.out.open("x") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print(args.case, data["terminal"], len(data["model_calls"]), "model requests,",
          len(data["tool_receipts"]), "tool receipts", data["shadow"]["gaps"],
          data["shadow"]["measured"])


if __name__ == "__main__":
    main()
