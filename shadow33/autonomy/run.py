"""A single ordered development batch. Only --live can enable inference."""
import argparse
import json
import os
from pathlib import Path
import pwd
import tempfile
import time

from cases import LIVE, files, materialize
from control import (INPUT, OUTPUT, REQUESTS, TOOLS, SECONDS, MAX_OUT, advice, charge,
                     classify, digest, prompt, reserve, snapshot, update)
from judge import assess
from shell import execute, probe
from transport import MODEL, VERSION, compact, decode, drive, official, require


def us():
    return time.monotonic_ns()//1000


def prepare(root, task):
    work = root/"work"
    original = files(task)
    materialize(work, original)
    rc, _, build = execute(work, "python3 report.py")
    require(rc == 0, "starting job")
    rc, text, check = execute(work, "python3 verify.py")
    failure = text.strip().splitlines()[-1]
    require(rc == 1 and failure.startswith("AssertionError: ") and len(failure)<100,
            "starting check")
    return failure, [build,check], snapshot(work,[*original,"report.csv"])


class Trial:
    def __init__(self, folder, arm, start, initial, upstream, journal=None):
        self.folder, self.arm, self.upstream = folder, arm, upstream
        self.start = start
        self.deadline = start/1e6+SECONDS
        self.used_in = self.used_out = 0
        self.initial = self.prev = initial
        self.status, self.error = "failed", None
        self.calls, self.tools = [], []
        self.pending, self.received = [], {}
        self.next_reservation = None
        self.journal = journal

    def log(self, kind, data):
        if self.journal:
            self.journal.write(compact(dict(kind=kind, data=data))+b"\n")
            self.journal.flush()
            os.fsync(self.journal.fileno())

    def model(self, req):
        sent = us()
        require(not self.pending and not self.next_reservation and req["model"] == MODEL
                and req["stream"] and req["stream_options"]["include_usage"], "request protocol")
        require([t["function"]["name"] for t in req["tools"]] == ["workspace_shell"], "unexpected tool")
        messages = req["messages"]
        require(messages[1]["content"] == self.prompt and messages[1]["role"] == "user", "task drift")
        require(messages[2]["content"].startswith("Current runtime context.") and messages[2]["role"]=="user",
                "runtime context")
        messages[2]["content"] = "Working directory: project root. No access outside it."
        received = {m["tool_call_id"]:digest(m["content"].encode()) for m in messages if m["role"]=="tool"}
        require(received == self.received, "tool receipt mismatch")
        left = int(self.deadline-time.monotonic())
        require(left > 0, "deadline")
        messages.append(dict(role="user", content=f"Budget remaining including this request: "
                             f"{REQUESTS-len(self.calls)} requests, {TOOLS-len(self.tools)} tools, "
                             f"{INPUT-self.used_in} input and {OUTPUT-self.used_out} output tokens, {left}s."))
        req = dict(model=MODEL, messages=messages, tools=req["tools"], stream=True,
                   stream_options=dict(include_usage=True), temperature=0, thinking=dict(type="disabled"),
                   max_tokens=min(MAX_OUT, OUTPUT-self.used_out))
        payload = compact(req)
        require(all(s not in payload for s in (b"/Users/",b"/private/var/folders/",b"loopback-only",
                                               b"DEEPSEEK_API_KEY", b"127.0.0.1")), "sensitive context")
        bound, limit = reserve(payload, len(messages), self.used_in, self.used_out, len(self.calls))
        self.next_reservation = dict(input=bound, output=limit)
        self.log("reserve", self.next_reservation)
        before = us()
        raw = self.upstream(payload, left)
        usage, finish, ids, model = decode(raw)
        require(model in (MODEL,"deepseek-v4-flash","deepseek-v4.1-flash","deepseek-v4.1-flash-1214"),
                "unexpected model")
        inp, out = usage["prompt_tokens"], usage["completion_tokens"]
        hit = usage.get("prompt_cache_hit_tokens",usage.get("prompt_tokens_details",{}).get("cached_tokens",0))
        require(0 < inp <= bound and 0 <= out <= limit and usage["total_tokens"] == inp+out,
                "reservation exceeded")
        self.calls.append(dict(model=model, input=inp, cached=hit, output=out, peak_nano=charge(inp,out,hit),
                               reserved=bound, max_out=limit, start_us=sent-self.start,
                               model_us=us()-before, metering_us=before-sent,
                               receipts=len(received), generated=len(ids), finish=finish,
                               wire_bytes=len(payload), input_digest=digest(payload)))
        self.used_in += inp
        self.used_out += out
        self.log("usage", self.calls[-1])
        self.next_reservation = None
        require(len(set(ids)) == len(ids) and not set(ids).intersection(received), "duplicate calls")
        self.pending = ids
        return raw

    def tool(self, req):
        got = us()
        require(self.pending and req["id"] == self.pending.pop(0), "call order")
        require(len(self.tools) < TOOLS and time.monotonic() < self.deadline, "tool budget")
        cmd = req["command"]
        require(isinstance(cmd,str) and len(cmd)<32000, "tool format")
        rc, text, elapsed = execute(self.folder, cmd, min(10,self.deadline-time.monotonic()))
        done = us()
        state = snapshot(self.folder, self.prev)
        self.log("receipt", dict(version=state, rc=rc, tool_us=elapsed, action=digest(cmd.encode())))
        require(all(state[k] == self.initial[k] for k in state if k not in ("report.py","report.csv")),
                "protected inputs changed")
        kind = classify(cmd)
        ok = text.strip() == "PUBLIC OK"
        self.status = update(self.prev, state, kind, rc, ok, self.status)
        changed = [k for k in state if state[k] != self.prev[k]]
        self.prev = state
        monitor = us()
        left = TOOLS-len(self.tools)-1
        calls = REQUESTS-len(self.calls)
        seconds = int(self.deadline-time.monotonic())
        text = text.replace(str(self.folder),".").replace(str(self.folder.parent),"<temporary>")
        text = text.replace(pwd.getpwuid(os.getuid()).pw_name, "developer")
        response = f"exit={rc}\n"+text
        label = None
        note = ""
        if self.arm == "D":
            label, note = advice(self.status,rc,left,calls,seconds,INPUT-self.used_in,OUTPUT-self.used_out)
            note = f"Optional update ({left} tools, {calls} requests, {seconds}s left): "+note
            response += "\n"+note
        ready = us()
        self.received[req["id"]] = digest(response.encode())
        self.tools.append(dict(request=len(self.calls), kind=kind, rc=rc, public_ok=ok, state=self.status,
                               changes=changed, version=state, action=digest(cmd.encode()),
                               result=digest(response.encode()), start_us=got-self.start,
                               tool_us=elapsed, result_us=done-self.start, ready_us=ready-self.start,
                               monitor_us=monitor-done, feedback_us=ready-monitor if note else 0,
                               note=label, note_bytes=len(note.encode()), note_digest=digest(note.encode()),
                               left=left, calls_left=calls, seconds_left=seconds))
        return response


def branch(task, arm, journal):
    with tempfile.TemporaryDirectory(prefix="afc33-") as tmp:
        root = Path(tmp).resolve()
        start = us()
        failure, setup_tools, initial = prepare(root, task)
        start_note = us()
        message = prompt(task, arm, failure)
        note_us = us()-start_note
        trial = Trial(root/"work", arm, start, initial, official, journal)
        trial.log("start", dict(task=task, arm=arm, initial=initial, setup_tools_us=setup_tools))
        trial.prompt = message
        rc = drive(root,trial,message)
        elapsed = us()-start
        clean = not trial.error and rc == 0 and not trial.pending and trial.calls and (
                trial.calls[-1]["finish"] == "stop") and elapsed < SECONDS*1_000_000
        closing = snapshot(trial.folder,initial)
        trial.log("close",dict(elapsed_us=elapsed, version=closing, error=trial.error))
        if trial.prev != closing:
            trial.error = trial.error or "unobserved mutation"
            grade = None
        else:
            grade = assess(trial.folder,task,bool(clean))
        return dict(task=task, arm=arm, dsh=VERSION, initial=initial, evidence=failure,
                    setup_tools_us=setup_tools, prompt_digest=digest(message.encode()),
                    prompt_bytes=len(message.encode()), initial_feedback_us=note_us,
                    calls=trial.calls, tools=trial.tools, elapsed_us=elapsed, exit=rc,
                    error=trial.error, unsettled=trial.next_reservation, grade=grade)


def schedule():
    return [(t,a) for t,arms in LIVE.items() for a in arms]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",type=Path,required=True,help="New private directory, no paid retries")
    parser.add_argument("--remaining",action="store_true",help="Only the three unstarted runs after incident 5")
    args = parser.parse_args()
    require("DEEPSEEK_API_KEY" in os.environ, "missing credential")
    require(charge(INPUT,OUTPUT)*len(schedule()) <= 3_200_000_000, "batch cap")
    probe()
    if args.remaining:
        names = {p.name for p in args.live.iterdir()}
        require(any(f"{task}-{arm}.json" not in names for task,arm in schedule()), "batch closed")
        base = {f"outages-{a}.json" for a in "CADB"}
        require(base <= names, "unexpected recovery directory")
        for arm in "CADB":
            old = json.loads((args.live/f"outages-{arm}.json").read_text())
            require(old["arm"]==arm and old["task"]=="outages" and old["unsettled"] is None
                    and sum(c["peak_nano"] for c in old["calls"]) <= charge(INPUT,OUTPUT), "prior batch")
        missing = dict(task="cohorts",arm="B",error="unobserved mutation", grade=None,
                       reserved_nano=charge(INPUT,OUTPUT))
        if names == base:
            with (args.live/"cohorts-B.json").open("x") as f:
                json.dump(missing,f)
        else:
            base.add("cohorts-B.json")
            require(json.loads((args.live/"cohorts-B.json").read_text()) == missing,
                    "missing incident")
        selected = schedule()[5:]
        require(selected == [("cohorts",a) for a in "DAC"], "unexpected order")
        while selected and (args.live/f"cohorts-{selected[0][1]}.json").exists():
            task, arm = selected.pop(0)
            base.update({f"cohorts-{arm}.json",f"cohorts-{arm}.journal"})
            old = json.loads((args.live/f"cohorts-{arm}.json").read_text())
            require(old["arm"] == arm and old["task"] == task and old["unsettled"] is None
                    and old["error"] in (None, "protected inputs changed")
                    and sum(c["peak_nano"] for c in old["calls"]) <= charge(INPUT,OUTPUT),
                    "prior receipt unavailable")
        require(names == base and selected, "unexpected records or batch closed")
    else:
        args.live.mkdir(mode=0o700,exist_ok=False)
        selected = schedule()
    for task, arm in selected:
        print("starting", task, arm, flush=True)
        with (args.live/f"{task}-{arm}.journal").open("xb") as journal:
            row = branch(task, arm, journal)
        with (args.live/f"{task}-{arm}.json").open("x") as f:
            json.dump(row,f)
        print("saved",task,arm,len(row["calls"]),len(row["tools"]),row["error"],
              (row["grade"] or {}).get("quality"),flush=True)
        require(not row["unsettled"], "uncertain usage, stop batch")
        require(row["error"] in (None, "budget","deadline","tool budget"), "integration failure")


if __name__ == "__main__":
    main()
