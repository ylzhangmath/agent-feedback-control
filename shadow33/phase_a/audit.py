"""Audit the public event stream, without access to a network, API or private workspace."""

from collections import Counter
from projects import prompt, workspace, sha, encode, starter, fingerprint, deliverables
from archive import version, load
import run
from run import require, CAP, cost
from observe import Observer


def audit(key, record):
    rows = record["events"]
    grades = record["grades"]
    start = rows[0]
    end = rows[-1]
    case = run.CASES[key]
    require(
        (run.settled(rows) or run.interrupted(rows))
        and start["case"] == key
        and start["group"] == case.group,
        "identity",
    )
    require(
        start["public"] == sha(encode(workspace(case)).encode())
        and start["task"] == sha(prompt(case).encode()),
        "fixture drift",
    )
    require(start["cap"] == CAP and start["dsh"] == run.wire.VERSION, "design")
    require(
        start["objects"]
        == fingerprint({k: v.encode() for k, v in starter(case).items()}),
        "initial files",
    )
    initial = Observer(start["objects"].copy())
    tasks = [start]
    states = []
    timeline = []
    calls = []
    pending = []
    count = 0
    clock = 0
    spent = Counter()
    ords = set()
    iterator = iter(rows[1:-1])

    def verify_snapshot(event):
        obj = event["objects"]
        require(obj.keys() <= set(deliverables(case)), "file set")
        digest = version(obj)
        ords.add(digest)
        srcid = sha(
            "".join(obj.get(m + ".py", sha(b"")) for m in case.modules).encode()
        )
        require(event["version"] == srcid, "source binding")
        g = grades[digest]
        keys = {
            a + "_" + b
            for a in ["example", "work", "small", "medium", "large"]
            for b in ("detail", "result")
        }
        keys.update(("saved_detail", "saved_result"))
        if case.group in ("repair", "extension"):
            keys.add("regression")
        if case.group == "audit":
            keys.add("report_format")
        require(
            g["bits"].keys() == keys
            and all(type(v) is bool for v in g["bits"].values()),
            "check map",
        )
        require(len(g["runs"]) == (7 if "regression" in keys else 5), "grader receipts")
        return g["bits"]

    def budget(b, t):
        require(
            all(
                b[k] == v - spent[k] and b[k] >= 0
                for k, v in CAP.items()
                if k != "seconds"
            ),
            "remaining",
        )
        require(abs(CAP["seconds"] - t / 1e6 - b["seconds"]) < 1.05, "wall time")

    def read_event(kind):
        x = next(iterator)
        require(x["kind"] == kind, "event order")
        return x

    verify_snapshot(start)
    missing = run.interrupted(rows)
    for a in iterator:
        require(
            a["kind"] == "reserve"
            and a["number"] == len(calls) + 1
            and a["receipts"] == count,
            "request sequence",
        )
        require(a["elapsed"] >= clock, "clock order")
        budget(a["remaining"], a["elapsed"])
        require(
            0 < a["bytes"] <= CAP["input"]
            and a["bound"]
            == run.reserve(bytes(a["bytes"]), a["messages"], a["remaining"]),
            "reservation",
        )
        if missing and a == rows[-2]:
            require(
                a["number"] == 7 and len(calls) == 6 and a["receipts"] == 6,
                "missing row",
            )
            break
        c = read_event("usage")
        require(
            c["number"] == a["number"]
            and c["model"]
            in (run.wire.MODEL, "deepseek-v4.1-flash", "deepseek-v4.1-flash-1214"),
            "model",
        )
        require(
            0 <= c["cached"] <= c["input"] <= a["bound"]["input"]
            and 0 < c["output"] <= a["bound"]["output"],
            "tokens",
        )
        calls.append((a, c))
        spent.update(requests=1, input=c["input"], output=c["output"])
        clock = a["elapsed"] + c["us"]
        if run.truncated(rows) and c == rows[-2]:
            require(
                c["finish"] == "length" and tasks[-1]["objects"] == end["objects"],
                "truncated generation",
            )
            break
        if not c["generated"]:
            require(
                c["number"] == sum(x["kind"] == "usage" for x in rows), "late request"
            )
            continue
        for _ in range(c["generated"]):
            t = read_event("tool")
            count += 1
            spent.update(tools=1)
            require(
                count == t["number"]
                and t["request"] == len(calls)
                and t["check"] in ("", "00", "01", "10", "11"),
                "tool order",
            )
            require(
                t["facts"] == sorted(set(t["facts"])) and t["us"] >= 0, "tool evidence"
            )
            clock += t["us"]
            pending.append(t)
            tasks.append(t)
            verify_snapshot(t)
        s = read_event("state")
        require(
            s["request"] == len(calls)
            and s["after"] == count
            and s["elapsed"] >= clock,
            "decision point",
        )
        clock = s["elapsed"]
        budget(s["remaining"], clock)
        e = run.aggregate(pending, s["remaining"], case)
        timeline.append(e)
        require(initial.step(e) == s["state"], "state drift")
        states.append(s)
        pending = []
    require(
        ords == grades.keys()
        and clock <= end["elapsed"]
        and end["objects"] == tasks[-1]["objects"],
        "closure",
    )
    require(all(spent[k] <= CAP[k] for k in spent), "cap exceeded")
    finish = calls[-1][1]
    clean = (
        end["code"] == 0
        and finish["finish"] == "stop"
        and finish["content"]
        and end["elapsed"] <= 600000000
        and not finish["generated"]
    )
    require(clean == (end["stop"] == "handoff"), "handoff")
    if end["stop"] == "budget":
        require(
            any(spent[k] >= CAP[k] for k in ["requests", "output"])
            or CAP["input"] - spent["input"] < calls[-1][0]["bound"]["input"] + 65536,
            "unexplained stop",
        )
    return dict(
        calls=calls,
        missing=missing,
        states=states,
        events=timeline,
        tools=tasks,
        bits=[grades[version(t["objects"])]["bits"] for t in tasks],
        stop="length" if run.truncated(rows) else end["stop"],
        elapsed=end["elapsed"],
        name=key,
        group=case.group,
        cost=sum(cost(c) for a, c in calls),
        judge_us=sum(t for g in grades.values() for _, t in g["runs"]),
        judge_calls=sum(len(g["runs"]) for g in grades.values()),
        versions=len(grades),
    )


def all_runs():
    records = load()
    require(len(records) == len(set(run.ORDER)) == 24, "incomplete")
    return [audit(k, r) for k, r in zip(run.ORDER, records, strict=True)]


if __name__ == "__main__":
    batch = all_runs()
    print(
        len(batch),
        "tasks,",
        sum(len(x["calls"]) + int(x["missing"]) for x in batch),
        "requests,",
        sum(len(x["calls"]) for x in batch),
        "metered,",
        sum(len(x["states"]) for x in batch),
        "decisions",
    )
