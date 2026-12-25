"""Prefix decisions and offline checks for WINDOW_PLAN.md. All clocks are microseconds."""
import json
from pathlib import Path

from check import EXPECTED, require
from materials import CASES, commands, request
from observer import Ledger, digest, encode, replay

ROUTE = 50_000
HOLD = 250_000
LATEST = 79_000_000
START_BY = 80_000_000
DEADLINE = 120_000_000
CAPS = (8, 4)
REVIEW = "Review the original task in this workspace. Make any needed changes, check and package the result."
SCRIPT = (("compact", "verify", "package", "done"), ("trim", "verify", "package", "done"))
RUNS = ("software", "analysis", "control")


def prebook():
    return dict(requests=CAPS[1], tools=CAPS[1]-1, input_tokens=4096*CAPS[1],
                output_tokens=CAPS[1], seconds=(DEADLINE-START_BY)//1_000_000, permitted=True)


def sufficient(slot):
    if not isinstance(slot, dict) or slot.get("permitted") is not True:
        return False
    return all(type(slot.get(k)) is int and slot[k] >= needed
               for k, needed in (("requests", 4), ("tools", 3), ("input_tokens", 16384),
                                 ("output_tokens", 4), ("seconds", 40)))


def close_at(end_us):
    return min(end_us + HOLD, LATEST)


def margin(done, boundary):
    if done is None or boundary is None:
        return None
    return boundary - done - ROUTE


def diagnostic(state, event, decision):
    """Separate receipt-only probe. Never changes the anchors or agent input."""
    if state.pending or state.gaps:
        return None
    if event["kind"] == "result":
        fact = (state.current or {}).get("public_check")
        if fact and fact["verdict"] == "fail" and fact["seq"] == event["seq"]:
            return "public_check"
    if decision and "delivery" in decision["anchors"]:
        return decision["views"]["P2"].get("claim")
    return None


def reserve(state, events, observations, permitted):
    """At end of draft, revalidate evidence against this prefix only. No turn two input."""
    end = events[-1]
    if (not state.finished or end.get("status") != "completed" or state.pending or state.gaps
            or permitted is not True or "delivery" not in state.anchors):
        return None
    deliveries = [e for e in events if e["kind"] == "delivery"]
    if len(deliveries) != 1:
        return None
    handoff = deliveries[0]
    if any(e["kind"] in ("call", "result", "revision") for e in events[handoff["seq"]:]):
        return None
    for hit in observations:
        e = events[hit["seq"]-1]
        key = hit["claim"]
        # A later change followed by a revert cannot restore the original warning time.
        if not e.get("versions") or any(x["kind"] == "revision" or
                                       x.get("versions", state.versions) != state.versions
                                       for x in events[hit["seq"]-1:]):
            continue
        if key == "public_check":
            if state.valid.get(key, {}).get("verdict") != "fail":
                continue
        elif key.startswith("missing:"):
            if handoff.get("manifest", {}).get(key[8:]) != "missing":
                continue
        else:
            continue
        return hit
    return None


def timing(hit, done_us, cutoff):
    """Admission is conditional on a local, prebooked slot, never on future success."""
    if (not hit or type(done_us) is not int or type(cutoff) is not int
            or not 0 <= hit["done_us"] <= done_us or not 0 <= cutoff <= LATEST):
        return "unknown"
    return "reserved" if margin(done_us, cutoff) > 0 else "too_late"


def local_clearance(events, package_matches, intake_us, now):
    """Offline rehearsal only. No publishing handle. Input events must be completed by now."""
    if not 0 <= intake_us <= now < DEADLINE:
        return "hold_deadline"
    if not events or events[-1]["kind"] != "end" or any(e["done_us"] > now for e in events):
        return "wait"
    state, decisions = replay(events)
    if (state.pending or state.gaps or events[-1]["status"] != "completed"
            or state.required != ["public_check"] or not decisions
            or "delivery" not in decisions[-1]["anchors"]):
        return "hold_incomplete"
    final = decisions[-1]["views"]["P2"]
    check = state.valid.get("public_check", {})
    if final["status"] != "no_failure_in_scope" or check.get("verdict") != "pass":
        return "hold_check"
    # Only a freshly packed, unchanged product can leave the local holding area.
    tail = events[check["seq"]:]
    if (package_matches is not True or any(e.get("versions", state.versions) != state.versions for e in tail)
            or [e["kind"] for e in tail if e["kind"] != "usage"] != ["call", "result", "delivery", "end"]
            or not any(e["kind"] == "result" and e["name"] == "package" and e["component"]
                       and e["exit"] == 0 and e["status"] == "completed" for e in tail)):
        return "hold_package"
    return "local_checks_pass"


def audit_turn(turn, name, index):
    watch = turn["watch"]
    events = watch["events"]
    require(not turn["dropped"] and not watch["gaps"] and not watch["pending"], "observer gap")
    require(events[0]["kind"] == "goal" and events[0]["revision"] == digest(request(CASES[name])),
            "goal binding")
    require(events[1]["kind"] == "start" and events[-1]["kind"] == "end"
            and events[-1]["status"] == "completed", "lifecycle")
    require([e["kind"] for e in events].count("delivery") == 1, "no unique draft")
    state, decisions, observations = Ledger(events[0]["run"]), [], []
    last = previous = -1
    for event in events:
        require(last <= event["read_us"] <= event["received_us"] <= event["done_us"]
                and previous <= event["received_us"], "clock order")
        last = event["read_us"]
        previous = event["done_us"]
        d = state.apply(event)
        if d:
            decisions.append(d)
        claim = diagnostic(state, event, d)
        if claim:
            observations.append(dict(seq=event["seq"], claim=claim, done_us=event["done_us"]))
    require(state.finished and not state.pending and not state.gaps and watch["decisions"] == decisions,
            "prefix replay")
    require(observations == turn["observations"], "evidence replay")
    for label, stream in (("event", events), ("decision", decisions)):
        require(watch["measured"][label+"_bytes"] == sum(len(encode(e).encode())+1 for e in stream),
                "record size")
    calls = turn["calls"]
    results = [e for e in events if e["kind"] == "result"]
    tools = commands(CASES[name])
    for e in events:
        if e["kind"] in ("call", "result"):
            require(e["name"] in tools and e["check"] == ("public_check" if e["name"] == "verify" else None),
                    "tool binding")
    for e in results:
        if e["verdict"] in ("pass", "fail"):
            expected = ("completed", 0) if e["verdict"] == "pass" else ("failed", 1)
            require(e["name"] == "verify" and (e["status"], e["exit"]) == expected, "bad test receipt")
        if e["component"]:
            require(e["name"] == "package" and e["status"] == "completed" and e["exit"] == 0, "bad package")
    require(1 <= len(calls) <= CAPS[index] and [c["action"] for c in calls]
            == [e["name"] for e in results] + ["done"], "request/tool accounting")
    require([e["name"] for e in events if e["kind"] == "call"] == [e["name"] for e in results],
            "unmatched tool")
    require(all(0 <= c["input"] <= 4096 and c["output"] == 1 for c in calls), "request limits")
    require(len([e for e in events if e["kind"] == "usage"]) == len(calls)
            and state.usage == watch["usage"], "usage count")
    delivery = next(e for e in events if e["kind"] == "delivery")
    require(0 <= turn["sent_us"] <= turn["accepted_us"] <= turn["end_us"] == events[-1]["read_us"]
            and turn["sent_us"] <= events[1]["read_us"]
            and events[1]["read_us"] <= turn["first_text_us"] <= delivery["read_us"],
            "message boundary")
    require(turn["first_source"] in ("delta", "started", "completed"), "unknown text source")
    return state, results


def audit(record):
    return audit_execution(record, "isolated_window", REVIEW, False)


def audit_execution(record, scope, message, feedback):
    run = record["run"]
    name = "software" if run == "control" else run
    require(run in RUNS and record["cli"] == EXPECTED and record["scope"] == scope
            and not record["external_publish"] and record["feedback"] is feedback, "wrong scope")
    require(record["outbound"] == ["initialize", "initialized", "thread/start", "turn/start", "turn/start"]
            and record["same_thread"] and record["distinct_turns"], "continuation")
    draft, review = record["turns"]
    require([t["input_hash"] for t in (draft, review)] == [digest(request(CASES[name])), digest(message)],
            "changed inputs")
    state, first = audit_turn(draft, name, 0)
    final_state, second = audit_turn(review, name, 1)
    require(state.run == run and final_state.run == run+"_review" and review["admission"] is None,
            "run binding")
    total = dict(inputTokens=0, outputTokens=0)
    for index, t in enumerate((draft, review)):
        if run == "control":
            require(tuple(c["action"] for c in t["calls"]) == SCRIPT[index], "script changed")
        updates = [e["counts"] for e in t["watch"]["events"] if e["kind"] == "usage"]
        for call, counts in zip(t["calls"], updates):
            for k in ("input", "output"):
                total[k+"Tokens"] += call[k]
                require(total[k+"Tokens"] == counts[k+"Tokens"], "cumulative use")
    cutoff = close_at(draft["end_us"])
    require(draft["end_us"] < LATEST and cutoff == record["cutoff_us"]
            <= record["snapshot_us"] <= review["sent_us"] < START_BY
            and review["end_us"] <= record["handoff_us"] < DEADLINE, "reserved deadlines")
    events = draft["watch"]["events"]
    delivery = next(e for e in events if e["kind"] == "delivery")
    require(record["snapshot_version"] == state.versions["public_check"]
            == review["watch"]["events"][0]["versions"]["public_check"]
            and record["snapshot_manifest"] == delivery["manifest"], "changed before review")
    require(record["slot"] == prebook() and sufficient(record["slot"]), "slot mismatch")
    hit = reserve(state, events, draft["observations"], sufficient(record["slot"]))
    admission = draft["admission"]
    require(events[-1]["done_us"] <= admission["done_us"] and admission["hit"] == hit
            and admission["status"] == timing(hit, admission["done_us"], cutoff), "reservation")
    evidence = events[hit["seq"]-1] if hit else None
    tests = [[e["verdict"] for e in rows if e["name"] == "verify"] for rows in (first, second)]
    log = review["watch"]["events"]
    intake = record["handoff_us"]
    available = [e for e in log if e["done_us"] <= intake]
    ready = max(intake, log[-1]["done_us"])
    initial = local_clearance(available, review["package_matches"], intake, intake)
    settled = local_clearance(log, review["package_matches"], intake, ready)
    # Timing of a current check is independent of whether its evidence survives to review.
    early = next(iter(draft["observations"]), None)
    return dict(run=run, claim=hit["claim"] if hit else None,
                evidence_us=evidence["read_us"] if hit else None,
                detection_us=hit["done_us"] if hit else None,
                first_text_us=draft["first_text_us"], source=draft["first_source"],
                draft_us=delivery["read_us"], draft_done_us=delivery["done_us"],
                direct_claim=early["claim"] if early else None,
                direct_margin_us=margin(early["done_us"] if early else None, draft["first_text_us"]),
                direct_final_margin_us=margin(delivery["done_us"], draft["first_text_us"]),
                admission=admission["status"], admission_us=admission["done_us"], cutoff_us=cutoff,
                reserved_margin_us=margin(admission["done_us"], cutoff) if hit else None,
                review_sent_us=review["sent_us"], review_accepted_us=review["accepted_us"],
                review_tool_us=next((e["read_us"] for e in review["watch"]["events"]
                                     if e["kind"] == "call"), None),
                handoff_us=intake, tests=tests, offline_at_intake=initial, offline_after_end=settled,
                wait_for_end_us=ready-intake, rechecked_package=settled == "local_checks_pass")


if __name__ == "__main__":
    root = Path(__file__).parent / "window"
    for run in RUNS:
        print(json.dumps(audit(json.loads((root / (run+".json")).read_text())), ensure_ascii=False))
