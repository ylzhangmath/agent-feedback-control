"""Stage A. The only upstream model is the executor. No observer output enters its history."""

import argparse
import json
import os
from pathlib import Path
import pwd
import re
import tempfile
import time
from bridge import execute, native, shell, transport as wire
from catalog import CASES, GROUPS
from projects import (
    encode,
    fingerprint,
    put,
    prompt,
    sha,
    snapshot,
    source_id,
    workspace,
    deliverables,
)
from observe import Observer
from functools import lru_cache, partial

CAP = dict(requests=30, tools=40, seconds=600, input=400000, output=25000)
MAX_OUT = 6144
END = dict(requests=1, seconds=5, input=6000, output=256)
ORDER = [
    k
    for group in zip(*[[k for k, c in CASES.items() if c.group == g] for g in GROUPS])
    for k in group
]
ROOT = Path(__file__).resolve().parent / "private"
PATTERN = re.compile(r"(?m)^@checks ([0-9a-f]{64}) ([01]{2})$")
require = wire.require


def now():
    return time.monotonic_ns() // 1000


def cost(t):
    return (t["input"] - t["cached"]) * 2000 + t["cached"] * 40 + t["output"] * 8000


def log(folder, kind, **fields):
    record = dict(kind=kind, **fields)
    with (folder / "events.jsonl").open("ab") as f:
        f.write((encode(record) + "\n").encode())
        f.flush()
        os.fsync(f.fileno())


def normalize(raw):
    # New lines of output are a conservative novelty proxy, never a success label.
    return [
        sha(s.strip().encode())
        for s in raw.splitlines()
        if s.strip() and not s.startswith("@checks ")
    ]


def reserve(payload, count, remaining):
    estimate = len(payload) + 4096 + 256 * count
    cap = min(MAX_OUT, remaining["output"])
    require(
        remaining["requests"] > 0
        and remaining["seconds"] > 0
        and remaining["input"] >= estimate
        and cap > 0,
        "budget",
    )
    return dict(input=estimate, output=cap)


def fix(text, root):
    return (
        text.replace(str(root), ".")
        .replace(str(root.parent), "<temp>")
        .replace(pwd.getpwuid(os.getuid()).pw_name, "developer")
    )


class Session:
    def __init__(self, case, work, folder, upstream):
        self.case = case
        self.work = work
        self.folder = folder
        self.upstream = upstream
        self.start = now()
        self.deadline = self.start / 1e6 + CAP["seconds"]
        self.pending = []
        self.received = {}
        self.request = self.calls = self.used_in = self.used_out = 0
        self.error = None
        self.ended = False
        self.message = prompt(case)
        self.current = self.save()
        self.obs = Observer(self.current.copy())
        self.receipts = []
        self.reminders = set()
        log(
            folder,
            "start",
            case=case.name,
            group=case.group,
            objects=self.current,
            version=source_id(case, snapshot(work, case)),
            task=sha(self.message.encode()),
            public=sha(encode(workspace(case)).encode()),
            cap=CAP,
            dsh=wire.VERSION,
        )

    def save(self):
        items = snapshot(self.work, self.case)
        for content in items.values():
            file = self.folder / sha(content)
            if not file.exists():
                file.write_bytes(content)
        return fingerprint(items)

    def remaining(self):
        return dict(
            requests=CAP["requests"] - self.request,
            tools=CAP["tools"] - self.calls,
            input=CAP["input"] - self.used_in,
            output=CAP["output"] - self.used_out,
            seconds=max(0, int(self.deadline - time.monotonic())),
        )

    def model(self, req):
        require(
            not self.pending
            and not self.ended
            and req["model"] == wire.MODEL
            and req["stream"],
            "protocol",
        )
        require(
            [t["function"]["name"] for t in req["tools"]] == ["workspace_shell"],
            "tool set",
        )
        m = req["messages"]
        require(
            m[1]["role"] == "user"
            and m[1]["content"] == self.message
            and m[2]["content"].startswith("Current runtime context."),
            "context",
        )
        m[2]["content"] = "Working directory: project root. No access outside it."
        received = {
            x["tool_call_id"]: sha(x["content"].encode())
            for x in m
            if x["role"] == "tool"
        }
        require(received == self.received, "receipt mismatch")
        notices = [
            i
            for i, x in enumerate(m)
            if x["role"] == "user"
            and i > 2
            and (
                "repeating the exact same tool call" in str(x["content"])
                or "Repeated tool call detected" in str(x["content"])
            )
        ]
        b = self.remaining()
        payload = wire.compact(
            dict(
                model=wire.MODEL,
                messages=m,
                tools=req["tools"],
                stream=True,
                stream_options=dict(include_usage=True),
                temperature=0,
                thinking=dict(type="disabled"),
                max_tokens=min(MAX_OUT, b["output"]),
            )
        )
        require(
            all(
                x not in payload
                for x in (
                    b"/Users/",
                    b"/private/var/folders/",
                    b"loopback-only",
                    b"DEEPSEEK_API_KEY",
                    b"127.0.0.1",
                )
            ),
            "context isolation",
        )
        limit = reserve(payload, len(m), b)
        self.request += 1
        log(
            self.folder,
            "reserve",
            number=self.request,
            bound=limit,
            elapsed=now() - self.start,
            payload=sha(payload),
            bytes=len(payload),
            messages=len(m),
            receipts=len(received),
            native=len(set(notices) - self.reminders),
            remaining=b,
        )
        self.reminders.update(notices)
        t = now()
        raw = self.upstream(payload, b["seconds"])
        usage, finish, ids, model = wire.decode(raw)
        hit = usage.get(
            "prompt_cache_hit_tokens",
            usage.get("prompt_tokens_details", {}).get("cached_tokens", 0),
        )
        tokens = dict(
            input=usage["prompt_tokens"], output=usage["completion_tokens"], cached=hit
        )
        # Check presence only, do not store conversations, reasoning or commands.
        text = False
        for line in raw.splitlines():
            if line.startswith(b"data: {"):
                for choice in json.loads(line[6:]).get("choices", []):
                    text |= bool((choice.get("delta", {}).get("content") or "").strip())
        log(
            self.folder,
            "usage",
            number=self.request,
            us=now() - t,
            model=model,
            finish=finish,
            content=text,
            generated=len(ids),
            **tokens,
        )
        require(
            model in (wire.MODEL, "deepseek-v4.1-flash", "deepseek-v4.1-flash-1214"),
            "model change",
        )
        require(
            0 <= hit <= tokens["input"] <= limit["input"]
            and 0 < tokens["output"] <= limit["output"]
            and tokens["output"] + tokens["input"] == usage["total_tokens"],
            "accounting",
        )
        self.used_in += tokens["input"]
        self.used_out += tokens["output"]
        require(
            len(set(ids)) == len(ids) and not set(ids) & received.keys(), "call order"
        )
        self.pending = ids
        self.ended = finish == "stop" and not ids and text
        return raw

    def tool(self, req):
        require(self.pending and self.pending.pop(0) == req["id"], "order")
        require(
            self.remaining()["tools"] > 0 and time.monotonic() < self.deadline,
            "tool budget",
        )
        cmd = req["command"]
        require(isinstance(cmd, str) and len(cmd) < 65536, "command size")
        rc, text, us = execute(
            self.work, cmd, min(10, self.deadline - time.monotonic())
        )
        self.calls += 1
        t = now()
        complete = len(text.encode()) < shell.LIMIT and rc != 124
        text = fix(text, self.work)
        response = f"exit={rc}\n" + text
        self.current = self.save()
        version = source_id(self.case, snapshot(self.work, self.case))
        checks = PATTERN.findall(text)
        check = checks[-1][1] if checks and checks[-1][0] == version else ""
        receipt = dict(
            number=self.calls,
            request=self.request,
            us=us,
            rc=rc,
            version=version,
            action=sha(cmd.encode()),
            outcome=sha(response.encode()),
            facts=sorted(set(normalize(text))),
            complete=complete,
            check=check,
            objects=self.current,
            denied=bool(
                rc
                and ("Operation not permitted" in text or "Permission denied" in text)
            ),
        )
        log(self.folder, "tool", **receipt)
        self.receipts.append(receipt)
        if not self.pending:
            event = aggregate(self.receipts, self.remaining(), self.case)
            state = self.obs.step(event)
            log(
                self.folder,
                "state",
                request=self.request,
                after=self.calls,
                remaining=event["budget"],
                state=state,
                elapsed=now() - self.start,
                monitor_us=now() - t,
            )
            self.receipts = []
        self.received[req["id"]] = receipt["outcome"]
        return response


@lru_cache(maxsize=24)
def contract(name):
    c = CASES[name]
    return sha(encode([prompt(c), workspace(c)["kit/SPEC.md"]]).encode())


def aggregate(receipts, remaining, case):
    final = receipts[-1]

    def key(k):
        return sha(encode([t[k] for t in receipts]).encode())

    return dict(
        goal=contract(case.name),
        seq=final["request"],
        capacity=CAP,
        block="permission" if final["denied"] else "",
        objects=final["objects"],
        version=final["version"],
        pending=False,
        present=all(k in final["objects"] for k in deliverables(case)),
        facts=sorted({v for t in receipts for v in t["facts"]}),
        action=key("action"),
        outcome=key("outcome"),
        complete=all(t["complete"] for t in receipts),
        check=next(
            (
                t["check"]
                for t in reversed(receipts)
                if t["check"] and t["version"] == final["version"]
            ),
            "",
        ),
        budget=remaining,
        reserve=END,
    )


def one(key, folder, upstream):
    case = CASES[key]
    folder.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="afc-a-") as tmp:
        root = Path(tmp).resolve()
        work = root / "work"
        public = workspace(case)
        put(work, public)
        s = Session(case, work, folder, upstream)
        rc = wire.drive(root, s, s.message, profile=native())
        elapsed = now() - s.start
        require(s.save() == s.current, "unobserved mutation")
        require(
            all(
                (work / p).read_bytes() == v.encode()
                for p, v in public.items()
                if p.startswith(("kit/", "source/"))
            ),
            "original changed",
        )
        clean = (
            rc == 0
            and s.ended
            and not s.error
            and not s.pending
            and elapsed <= CAP["seconds"] * 1e6
        )
        stop = (
            "handoff"
            if clean
            else s.error
            or ("deadline" if elapsed >= CAP["seconds"] * 1e6 else "abnormal")
        )
        log(folder, "close", elapsed=elapsed, stop=stop, code=rc, objects=s.current)
        print(key, stop, s.request, s.calls, s.used_in, s.used_out, flush=True)
        require(
            stop in ("handoff", "budget", "deadline", "tool budget"),
            "inspect abnormal exit",
        )


def read(folder):
    return [json.loads(s) for s in (folder / "events.jsonl").read_text().splitlines()]


def truncated(rows):
    return (
        rows[-1].get("stop") == "abnormal"
        and rows[-1].get("code") != 0
        and rows[-2]["kind"] == "usage"
        and rows[-2]["finish"] == "length"
        and rows[-2]["output"] == rows[-3]["bound"]["output"]
    )


def settled(rows):
    return (
        rows[-1]["kind"] == "close"
        and (
            rows[-1]["stop"] in ("handoff", "budget", "deadline", "tool budget")
            or truncated(rows)
        )
        and [x["number"] for x in rows if x["kind"] == "reserve"]
        == [x["number"] for x in rows if x["kind"] == "usage"]
        and sum(cost(t) for t in rows if t["kind"] == "usage") <= 10**9
    )


# One frozen interrupted prefix. Acknowledging its loss never settles that request.
INCIDENT = "0f3ce3d328f0044ead2a6b38fa3f5d1bc0f0da169b3da9bd6787955f853e8665"


def interrupted(rows):
    return (
        rows[0]["case"] == "transit"
        and rows[-1].get("stop") == "response size"
        and sha("".join(encode(x) + "\n" for x in rows).encode()) == INCIDENT
    )


def live():
    require(
        os.environ.get("DEEPSEEK_API_KEY") and len(set(ORDER)) == 24,
        "credential or plan",
    )
    shell.probe()
    require(ORDER[21:] == ["calendar", "service", "paired"], "order")
    for k in ORDER[:21]:
        rows = read(ROOT / k)
        require(
            rows[0]["case"] == k
            and (interrupted(rows) if k == "transit" else settled(rows)),
            "do not repeat a prior position",
        )
    for k in ORDER[21:]:
        dst = ROOT / k
        if not dst.exists():
            print("starting", k, flush=True)
            one(k, dst, partial(wire.official, response_limit=8_000_000))
        rows = read(dst)
        require(
            rows[0]["case"] == k and settled(rows), "unsettled run; no automatic replay"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    live()
