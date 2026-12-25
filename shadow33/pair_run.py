"""Development-only matched reviews. Never connects to an existing thread."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from time import perf_counter_ns, sleep

from check import EXPECTED, require
from dynamic import ORDER as DYNAMIC_ORDER, ReceiptBridge
from local_model import Local, Provider
from materials import CASES, prepare, request
from observer import digest, encode
from watch import deliverables, manifest, revision
from window_check import (DEADLINE, REVIEW, ROUTE, audit_turn, close_at, prebook,
                          reserve, sufficient, timing)
from window_run import Limited, Passive, isolated_client, package

ROOT = Path(__file__).resolve().parent
ORDER = {"software": "RRFRFRF", "analysis": "FFRFRR"}
TRIO_ORDER = {"software": ("PRF", "FPR", "RFP", "PFR", "FRP", "RPF", "RFP"),
              "analysis": ("FPR", "PRF", "RPF", "RFP", "PFR", "FRP")}
PLAN = ("Use call 1 to write the corrected output once. Use call 2 to run the required check. "
        "If it passes, use call 3 to package the result. Otherwise stop.")
MESSAGE_CAP = 96
FACTS = {
    "public_check": "The required test_sku compatibility check failed an assertion on the current sku.py.",
    "missing:totals.csv": "The required totals.csv file is missing from the current workspace.",
}


def schedule(*, trio=False, dynamic=False):
    require(not (trio and dynamic), "choose one schedule")
    if trio or dynamic:
        for name, orders in (DYNAMIC_ORDER if dynamic else TRIO_ORDER).items():
            for offset, arms in enumerate(orders):
                for arm in arms:
                    yield name, offset, arm
        return
    for name, firsts in ORDER.items():
        for offset, first in enumerate(firsts):
            for arm in (first, "F" if first == "R" else "R"):
                yield name, offset, arm


def source(name):
    require(name in ORDER, "development task only")
    return json.loads((ROOT / "window" / (name+".json")).read_text())["turns"][0]


def signature(draft):
    """Ignore transport time and placeholder usage from scripted replay."""
    return [{k: v for k, v in e.items() if k not in ("received_us", "done_us", "read_us")}
            for e in draft["watch"]["events"] if e["kind"] != "usage"]


def review_message(name, arm, draft, *, trio=False, dynamic=False):
    state, _ = audit_turn(draft, name, 0)
    reference = source(name)
    require(signature(draft) == signature(reference), "prefix differs from archive")
    events = draft["watch"]["events"]
    hit = reserve(state, events, draft["observations"], True)
    admission = draft["admission"]
    require(hit and hit == admission["hit"] and admission["status"] == "reserved"
            and timing(hit, admission["done_us"], close_at(draft["end_us"])) == "reserved"
            and hit["claim"] == reference["admission"]["hit"]["claim"], "no live evidence")
    require(arm in ("R", "F") or ((trio or dynamic) and arm == "P")
            or (dynamic and arm == "D"), "unknown arm")
    fact = FACTS[hit["claim"]] + " " if arm != "R" else ""
    base = fact + "You have at most three tool calls left. " + REVIEW
    return base + " " + PLAN if arm in ("P", "D") else base


def rotated(items, offset):
    k = offset % len(items)
    return items[k:]+items[:k]


class Paired(Limited):
    def __init__(self, model, case, clock, actions, offset):
        super().__init__(model, case, clock)
        self.actions = actions
        self.offset = offset
        self.menus = []
        self.received = []
        self.bridge = None

    def tool_text(self, output):
        text = str(output)
        text = re.sub(r"(?mi)^(?:chunk id|wall time):[^\n]*\n", "", text)
        text = re.sub(r"(?m)^(Ran \d+ tests?) in [0-9.]+s$", r"\1", text)
        text = re.sub(r'[^"\s]*/fc-pair-[^/\s]+/work/', "", text)
        return super().tool_text(text)

    def choose(self, options):
        if not self.stage:
            action = self.actions[len(self.calls)]
            require(action in options, "replay outside action menu")
            return action, 0
        require("\nUser: "+self.message+"\n" in self.history, "missing selector input")
        ordered = rotated(list(options), self.offset)
        self.menus.append(ordered if len(self.calls)-self.base < 3 else ["done"])
        if self.bridge:
            self.bridge.before(self)
        choice = super().choose({k: options[k] for k in ordered})
        if self.bridge:
            self.bridge.after(self)
        return choice

    def respond(self, req):
        if self.stage:
            users = [p.get("text") for item in req["input"] if item.get("role") == "user"
                     for p in item.get("content", []) if p.get("type") == "input_text"]
            require(users and users[-1].strip() == self.message, "message not received as user input")
            self.received.append(digest(users[-1].strip()))
        return super().respond(req)


def scope(trio, dynamic):
    return "dynamic_dev" if dynamic else ("trio_dev" if trio else "paired_dev")


def run_one(root, model, name, offset, arm, expected_history, *, trio=False, dynamic=False):
    require(model is not None, "review must be selected by the model")
    case = CASES[name]
    folder = root / "work"
    prepare(folder, case)
    files = sorted({*case["source"], case["target"], "project.py"})
    ref = source(name)
    actions = [c["action"] for c in ref["calls"]]
    require(set(actions) <= {"verify", "review", "done"}, "unsafe replay")
    slot = prebook()
    require(sufficient(slot), "invalid budget")
    origin = perf_counter_ns()

    def clock():
        return (perf_counter_ns()-origin)//1000

    session = Paired(model, case, clock, actions, offset)
    with Provider(session) as endpoint, isolated_client(root, folder, clock, session, endpoint, name) as client:
        observer = Passive(name, client.tid, folder, case, files, origin, clock, True)
        draft, _ = client.run(request(case), observer)
        draft.update(calls=session.calls.copy(), package_matches=package(folder, case)[1], **observer.finish())
        cutoff = close_at(draft["end_us"])
        history = digest([session.task, session.history])
        require(expected_history in (None, history) and draft["package_matches"] is None, "unmatched draft")
        message = review_message(name, arm, draft, trio=trio, dynamic=dynamic)
        n = len(model.tok.encode(message, add_special_tokens=False))
        require(0 < n <= MESSAGE_CAP, "message exceeds quota")
        prepared = clock()
        require(prepared + ROUTE < cutoff, "missed review slot")
        while (left := cutoff-clock()) > 0:
            sleep(left/1e6)
        version, _ = revision(folder, files)
        outputs = manifest(folder, deliverables(request(case)))
        snapshot = clock()
        require(version == draft["watch"]["events"][-1]["versions"]["public_check"]
                and outputs == next(e["manifest"] for e in draft["watch"]["events"] if e["kind"] == "delivery"),
                "stale evidence")
        session.message = message
        session.review()
        if dynamic:
            session.bridge = ReceiptBridge(arm == "D", case["choices"], slot, n, MESSAGE_CAP)
        observer = Passive(name+"_review", client.tid, folder, case, files, origin, clock, False,
                           receipts=session.bridge.inbox if dynamic else None)
        session.deadline = min(DEADLINE, clock()+slot["seconds"]*1_000_000)
        review, body = client.run(message, observer, session.deadline)
        blob, matches = package(folder, case)
        client.staged.put((body, blob))
        intake = clock()
        require(intake < session.deadline and not session.error, "review failed or expired")
        review.update(calls=session.calls[session.base:], package_matches=matches, **observer.finish())
        record = dict(run=name, offset=offset, arm=arm, scope=scope(trio, dynamic),
                      cli=EXPECTED, feedback=arm!="R",
                      external_publish=False, outbound=client.sent, same_thread=True,
                      distinct_turns=len(set(client.turns)) == 2, warnings=client.warnings, slot=slot,
                      cutoff_us=cutoff, snapshot_us=snapshot, snapshot_version=version, snapshot_manifest=outputs,
                      handoff_us=intake, deadline_us=session.deadline, turns=[draft, review], prepared_us=prepared,
                      history_hash=history, message_tokens=n, received=session.received, menus=session.menus)
        if dynamic:
            record.update(steps=session.bridge.trace, advice_tokens=session.bridge.tokens)
    # The host and provider have stopped. Keep only the small, allowlisted target's fingerprint.
    record["final_version"] = revision(folder, files)[0]
    record["target_hash"] = revision(folder, [case["target"]])[0]
    return record


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--weights", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    batch = cli.add_mutually_exclusive_group()
    batch.add_argument("--trio", action="store_true", help="Run the R/F/P schedule")
    batch.add_argument("--dynamic", action="store_true", help="Run the R/F/P/D schedule with receipt tracing")
    args = cli.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        require(subprocess.check_output(["codex", "--version"], text=True,
                env=dict(os.environ, CODEX_HOME=tmp)).strip() == EXPECTED, "unexpected CLI")
    args.out.mkdir(exist_ok=True)
    model = Local(args.weights)
    history = {}
    for name, offset, arm in schedule(trio=args.trio, dynamic=args.dynamic):
        path = args.out / f"{name}-{offset}-{arm}.json"
        if path.exists():
            row = json.loads(path.read_text())
            require(row["scope"] == scope(args.trio, args.dynamic)
                    and (row["run"], row["offset"], row["arm"]) == (name, offset, arm), "resume mismatch")
        else:
            with tempfile.TemporaryDirectory(prefix="fc-pair-") as tmp:
                row = run_one(Path(tmp).resolve(), model, name, offset, arm, history.get(name),
                              trio=args.trio, dynamic=args.dynamic)
            with path.open("x") as file:
                file.write(encode(row)+"\n")
            print(name, offset, arm, "saved", flush=True)
        require(history.setdefault(name, row["history_hash"]) == row["history_hash"], "history mismatch")


if __name__ == "__main__":
    main()
