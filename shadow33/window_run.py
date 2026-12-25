"""Two fixed turns in a disposable, local-only Codex App Server. No observer write channel."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import queue
import signal
import subprocess
import tempfile
from threading import Thread
from time import perf_counter_ns, sleep
import zipfile

from check import EXPECTED, require
from dev import launch
from local_model import Local, Provider, Session
from materials import CASES, commands, prepare, request
from observer import digest
from watch import Watch, deliverables, manifest, revision
from window_check import (CAPS, DEADLINE, LATEST, REVIEW, RUNS, SCRIPT, START_BY, close_at,
                          diagnostic, prebook, reserve, sufficient, timing)


class Limited(Session):
    """Fixed request partition, checked before inference. No access to the observer."""
    def __init__(self, model, case, clock):
        super().__init__(model, case)
        self.clock = clock
        self.stage = self.base = 0
        self.message = REVIEW
        self.deadline = DEADLINE

    def review(self):
        require(self.stage == 0 and self.completed, "draft still open")
        self.stage = 1
        self.base = len(self.calls)
        self.completed = False
        self.history += "\nUser: " + self.message + "\n"

    def choose(self, options):
        used = len(self.calls) - self.base
        cap = CAPS[self.stage]
        require(used < cap, "stage request cap")
        if used == cap - 1:
            options = {"done": options["done"]}
        if self.model is None:
            action = SCRIPT[self.stage][used]
            require(action in options, "unsupported control action")
            return action, 0
        return super().choose(options)

    def respond(self, req):
        limit = self.deadline if self.stage else LATEST
        require(self.clock() < limit, "expired request")
        if self.stage:
            require(self.message in json.dumps(req["input"], ensure_ascii=False), "review not received")
        events = super().respond(req)
        require(self.clock() < limit, "expired response")
        if self.completed:
            # Exercise actual Codex text deltas, not just a completed message.
            item = events[2]["item"]
            text = item["content"][0]["text"]
            events[1]["item"] = dict(item, status="in_progress", content=[])
            parts = dict(item_id=item["id"], output_index=0, content_index=0)
            events[2:2] = [dict(type="response.content_part.added", **parts,
                                part=dict(type="output_text", text="", annotations=[])),
                           *[dict(type="response.output_text.delta", **parts, delta=chunk)
                             for chunk in (text[:9], text[9:])],
                           dict(type="response.output_text.done", **parts, text=text)]
        return events


class Passive:
    """Bounded observer queue. Only the four-arm experiment subscribes to result prefixes."""
    def __init__(self, run, tid, folder, case, files, origin, clock, permitted, receipts=None):
        self.watch = Watch(run, tid, folder, commands(case), {"public_check": files})
        self.receipts = receipts
        self.watch.first = origin
        self.clock = clock
        self.permitted = permitted
        self.inbox = queue.Queue(maxsize=256)
        self.dropped = False
        self.observations = []
        self.admission = None
        self.thread = Thread(target=self.collect, daemon=True)
        self.thread.start()
        self.offer(clock(), "host/goal", dict(threadId=tid, goal=request(case)))

    def offer(self, at, method, params):
        if self.dropped:
            return
        try:
            self.inbox.put_nowait((at, method, params))
        except queue.Full:
            self.dropped = True

    def collect(self):
        w = self.watch
        while True:
            try:
                at, method, params = self.inbox.get(timeout=1)
            except queue.Empty:
                if self.dropped or self.clock() >= DEADLINE:
                    return
                continue
            n = len(w.events)
            w.accept(method, params)
            for e in w.events[n:]:
                d = w.views[-1] if w.views and w.views[-1]["seq"] == e["seq"] else None
                claim = diagnostic(w.state, e, d)
                e.update(read_us=at, done_us=self.clock())
                if self.receipts is not None and e["kind"] == "result":
                    self.receipts.put_nowait(tuple(w.events[:e["seq"]]))
                if claim:
                    self.observations.append(dict(seq=e["seq"], claim=claim, done_us=e["done_us"]))
            if method == "turn/completed":
                if self.permitted:
                    hit = reserve(w.state, w.events, self.observations, not self.dropped)
                    done = self.clock()
                    self.admission = dict(hit=hit, done_us=done, status=timing(hit, done, close_at(at)))
                return

    def finish(self):
        self.thread.join(timeout=2)
        require(not self.thread.is_alive() and not self.dropped, "observer incomplete")
        return dict(watch=self.watch.report(), observations=self.observations, dropped=self.dropped,
                    admission=self.admission)


class Client:
    """Single ephemeral thread. Only this client owns stdin and the private receiving queues."""
    def __init__(self, proc, clock):
        self.proc = proc
        self.clock = clock
        self.inbox = queue.SimpleQueue()
        self.direct = queue.SimpleQueue()
        self.staged = queue.SimpleQueue()
        self.sent = []
        self.tid = None
        self.turns = []
        self.warnings = 0
        self.limit = LATEST
        self.reader = Thread(target=self.read, daemon=True)
        self.reader.start()

    def read(self):
        try:
            for line in self.proc.stdout:
                at = self.clock()
                self.inbox.put((at, json.loads(line)))
        finally:
            self.inbox.put(None)

    def send(self, method, **params):
        allowed = ("initialize", "initialized", "thread/start", "turn/start", "turn/start")
        require(len(self.sent) < len(allowed) and method == allowed[len(self.sent)], "outbound contract")
        self.sent.append(method)
        payload = dict(method=method, params=params)
        if method != "initialized":
            payload["id"] = len(self.sent)
        at = self.clock()
        require(at < self.limit and (len(self.sent) != 5 or at < START_BY), "late request")
        self.proc.stdin.write((json.dumps(payload)+"\n").encode())
        self.proc.stdin.flush()
        return at

    def receive(self):
        left = self.limit - self.clock()
        if left <= 0:
            raise TimeoutError("stage deadline")
        entry = self.inbox.get(timeout=left / 1e6)
        require(entry is not None, "lost App Server")
        at, msg = entry
        require(at < self.limit and self.clock() < self.limit, "late event")
        method = msg.get("method")
        if not method:
            require("result" in msg and msg["id"] == len(self.sent), "rpc failed")
            return at, None, msg["result"]
        require("id" not in msg and method != "error", "unexpected RPC or error")
        if method in ("warning", "configWarning"):
            self.warnings += 1
        return at, method, msg.get("params", {})

    def reply(self):
        while True:
            _, method, p = self.receive()
            if method is None:
                return p

    def start(self, folder):
        self.send("initialize", clientInfo=dict(name="window_dev", version="0.1"))
        self.reply()
        self.send("initialized")
        self.send("thread/start", ephemeral=True, cwd=str(folder), sandbox="workspace-write",
                  approvalPolicy="never", model="local-qwen3", modelProvider="localdev")
        p = self.reply()
        require(p["modelProvider"] == "localdev" and p["model"] == "local-qwen3"
                and p["sandbox"]["type"] == "workspaceWrite" and p["sandbox"].get("networkAccess") is False,
                "provider or sandbox")
        self.tid = p["thread"]["id"]

    def run(self, text, observer, deadline=DEADLINE):
        stage = len(self.turns)
        self.limit = min(deadline, DEADLINE) if stage else LATEST
        sent = self.send("turn/start", threadId=self.tid, input=[dict(type="text", text=text)])
        accepted = first = source = turn_id = response_id = message_id = final = None
        while True:
            at, method, p = self.receive()
            if method is None:
                require(accepted is None, "multiple turn responses")
                accepted, response_id = at, p["turn"]["id"]
                continue
            if method not in ("turn/started", "turn/completed", "item/started", "item/completed",
                              "thread/tokenUsage/updated", "item/agentMessage/delta"):
                continue
            require(p["threadId"] == self.tid, "thread mismatch")
            if method == "turn/started":
                require(turn_id is None, "multiple turn starts")
                turn_id = p["turn"]["id"]
            require(turn_id and p.get("turnId", p.get("turn", {}).get("id")) == turn_id, "turn mismatch")
            item = p.get("item", {})
            if method == "item/agentMessage/delta" or item.get("type") == "agentMessage":
                if method == "item/started":
                    require(message_id is None, "multiple messages")
                    message_id = item["id"]
                require(message_id and p.get("itemId", item.get("id")) == message_id, "unbound text")
                body = p.get("delta", item.get("text"))
                if body and first is None:
                    source = method.split("/")[-1]
                    if not stage:
                        self.direct.put(body)
                    first = at
                if method == "item/completed":
                    require(item.get("phase") == "final_answer" and body, "ambiguous final")
                    final = body
            if method != "item/agentMessage/delta":
                observer.offer(at, method, p)
            if method == "turn/completed":
                require(final and first and response_id == turn_id and turn_id not in self.turns
                        and p["turn"]["status"] == "completed", "incomplete turn")
                self.turns.append(turn_id)
                return dict(input_hash=digest(text), sent_us=sent, accepted_us=accepted, end_us=at,
                            first_text_us=first, first_source=source), final


def package(folder, case):
    path = folder / "draft.zip"
    if not path.exists():
        return None, None
    target = case["target"]
    body = path.read_bytes()
    with zipfile.ZipFile(path) as archive:
        matches = archive.namelist() == [target] and archive.read(target) == (folder / target).read_bytes()
    return body, matches


@contextmanager
def isolated_client(root, folder, clock, session, endpoint, run):
    proc = launch(root, folder, endpoint.url)
    client = Client(proc, clock)
    try:
        client.start(folder)
        yield client
    except Exception:
        print("Stopped", run, client.sent, len(session.calls), "requests",
              session.error.split(":")[0] if session.error else "", "elapsed_us", clock())
        raise
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=2)
        client.reader.join(timeout=2)
        proc.stdout.close()


def execute(root, run, case, endpoint, origin, clock):
    session = endpoint.session
    folder = root / "work"
    prepare(folder, case)
    files = sorted({*case["source"], case["target"], "project.py"})
    with isolated_client(root, folder, clock, session, endpoint, run) as client:
        slot = prebook()
        require(sufficient(slot), "incomplete reservation")
        a = Passive(run, client.tid, folder, case, files, origin, clock, sufficient(slot))
        draft, _ = client.run(request(case), a)
        cutoff = close_at(draft["end_us"])
        draft.update(calls=session.calls.copy(), package_matches=package(folder, case)[1])
        require(not client.direct.empty() and client.staged.empty(), "sink mismatch")
        # Fixed client schedule, entirely independent of the observer worker.
        while (left := cutoff - clock()) > 0:
            sleep(left / 1e6)
        version, _ = revision(folder, files)
        outputs = manifest(folder, deliverables(request(case)))
        snapshot = clock()
        session.review()
        b = Passive(run + "_review", client.tid, folder, case, files, origin, clock, False)
        review, body = client.run(REVIEW, b)
        blob, matches = package(folder, case)
        review.update(calls=session.calls[session.base:], package_matches=matches)
        require(clock() < DEADLINE and client.staged.empty(), "handoff blocked")
        client.staged.put((body, blob))
        handoff = clock()
        require(handoff < DEADLINE and not session.error, "incomplete run")
        draft.update(a.finish())
        review.update(b.finish())
        return dict(run=run, scope="isolated_window", cli=EXPECTED, feedback=False, external_publish=False,
                    outbound=client.sent, same_thread=True, distinct_turns=len(set(client.turns)) == 2,
                    warnings=client.warnings, slot=slot, cutoff_us=cutoff, snapshot_us=snapshot,
                    snapshot_version=version, snapshot_manifest=outputs, handoff_us=handoff, turns=[draft, review])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case", choices=RUNS, required=True)
    cli.add_argument("--weights", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    require(not args.out.exists(), "never overwrite a first run")
    require((args.weights is None) == (args.case == "control"), "control alone runs without weights")
    case = CASES["software" if args.case == "control" else args.case]
    with tempfile.TemporaryDirectory(prefix="fc-window-") as tmp:
        root = Path(tmp).resolve()
        version = subprocess.check_output(["codex", "--version"], env=dict(os.environ, CODEX_HOME=tmp),
                                          text=True).strip()
        require(version == EXPECTED, "review new build first")
        model = Local(args.weights) if args.weights else None
        origin = perf_counter_ns()

        def clock():
            return (perf_counter_ns() - origin) // 1000

        with Provider(Limited(model, case, clock)) as endpoint:
            record = execute(root, args.case, case, endpoint, origin, clock)
    with args.out.open("x") as out:
        json.dump(record, out, indent=2)
        out.write("\n")
    print(args.case, record["handoff_us"], "us", record["turns"][0]["admission"])


if __name__ == "__main__":
    main()
