"""Locked A outcomes plus labelled diagnostics. No interaction with the executor."""

import csv
import io
import json
from collections import Counter
import argparse
from audit import all_runs
from archive import OUT, version
from catalog import CASES
from observe import Observer
from run import require, cost, aggregate


def csv_bytes(rows):
    out = io.StringIO(newline="")
    w = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return out.getvalue().encode()


def replay(r, events):
    engine = Observer(r["tools"][0]["objects"].copy())
    return [engine.step(e) for e in events]


def is_alert(state):
    return state["state"] in ("review_stop", "review_strategy")


def period(tail):
    """Exploratory D06 structural witness. Ignore commands, require repeated
    versions AND visible evidence, no novel facts in the second occurrence."""
    for p in range(1, len(tail) // 2 + 1):
        a, b = tail[-2 * p : -p], tail[-p:]
        if all(y[0] == x[0] and not y[1] for x, y in zip(a, b)):
            return p
    return 0


def diagnose(r):
    # All comparisons in this function condition only on the prefix.
    tail = []
    result = []
    last_test = None
    last_info = None
    seen = set()
    for t, e in zip(r["states"], r["events"], strict=True):
        s = t["state"]
        n = t["after"]
        prior = e["version"], e["check"]
        if not e["complete"] or e["block"] or e["pending"] or s["gap"]:
            tail = []
            last_test = None
            last_info = None
            seen.clear()
        else:
            if e["check"] and "1" in e["check"] and prior not in seen:
                last_test = n
            if e["check"]:
                seen.add(prior)
            if s["novel"] or s["gains"]:
                last_info = n
            sig = (e["goal"], version(e["objects"]), tuple(e["facts"]), s["checks"])
            tail.append((sig, bool(s["novel"] or s["gains"])))
        p = period(tail)
        result.append(
            dict(
                period=p,
                oscillation=bool(p > 1 and len({x[0][1] for x in tail[-p:]}) > 1),
                since_public_pass=n - last_test if last_test is not None else None,
                since_novel=n - last_info if last_info is not None else None,
            )
        )
    return result


def outcomes(r):
    calls = r["calls"]
    tools = r["tools"]
    bits = r["bits"]
    passes = [{k for k, v in d.items() if v} for d in bits]
    count = len(bits[0])
    steps = len(tools) - 1
    first = next((i for i, p in enumerate(passes) if len(p) == count), None)
    good = len(passes[-1]) == count
    handoff = r["stop"] == "handoff"
    grade = good and handoff
    rev = [version(t["objects"]) for t in tools]
    detail = []
    peaks = []
    summaries = []
    for i, (t, ok) in enumerate(zip(tools, passes)):
        old = passes[i - 1] if i else set()
        if not peaks or len(ok) >= len(peaks[-1]):
            peaks.append(ok)
        detail.append(
            dict(
                task=r["name"],
                tool=i,
                request=t.get("request", 0),
                snapshot=rev[i],
                passed=len(ok),
                total=count,
                quality=round(len(ok) / count, 5),
                gained=" ".join(sorted(ok - old)),
                lost=" ".join(sorted(old - ok)),
                peak_loss=" ".join(sorted(peaks[-1] - ok)),
                missing=" ".join(sorted(bits[i].keys() - ok)),
            )
        )
    diagnostics = diagnose(r)
    for t, ev, d in zip(r["states"], r["events"], diagnostics, strict=True):
        s = t["state"]
        i = t["after"]
        j = t["request"]
        now = passes[i]
        future = passes[i + 1 :]
        inc = any(len(p) > len(now) for p in future)
        additions = any(bool(p - now) for p in future)
        damage = any(bool(now - p) for p in future)
        later = any(len(p) == count for p in future)
        summaries.append(
            dict(
                task=r["name"],
                group=r["group"],
                tool=i,
                request=j,
                state=s["state"],
                alert=int(is_alert(s)),
                baseline=int(s["baseline"]),
                public=s["checks"] or "",
                present=int(ev["present"]),
                public_ready=int(s["checks"] == "11" and ev["present"]),
                public_failure=int("0" in (s["checks"] or "")),
                complete=int(ev["complete"]),
                new=s["novel"],
                changed=len(s["changed"]),
                observed_gains=len(s["gains"]),
                observed_losses=len(s["losses"]),
                spent=s["spent"],
                low=int(s["low"]),
                requests_left=t["remaining"]["requests"],
                next_request=int(j < len(calls) + int(r["missing"])),
                next_receipt=int(j < len(calls)),
                next_native=calls[j][0]["native"] if j < len(calls) else 0,
                **d,
                passed=len(now),
                total=count,
                full=int(len(now) == count),
                future_tools=steps - i,
                later_gain=int(additions),
                later_higher=int(inc),
                later_loss=int(damage),
                recovered=int(len(now) < count and later),
                end_full=int(good),
                delivered=int(grade),
                later_peak_nano=sum(cost(c) for a, c in calls[j:]),
            )
        )

    def first_point(k):
        return next((x["tool"] for x in summaries if x[k]), None)

    def tokens(k):
        return sum(c[k] for a, c in calls)

    def full_at(k):
        return next((s["tool"] for s in summaries if s["state"] == k), None)

    failed = " ".join(sorted(bits[-1].keys() - passes[-1]))
    after = steps - first if first is not None else None
    row = dict(
        task=r["name"],
        title=CASES[r["name"]].title,
        group=r["group"],
        stop=r["stop"],
        requests=len(calls) + int(r["missing"]),
        metered=len(calls),
        tools=steps,
        decisions=len(summaries),
        versions=r["versions"],
        first_full=first,
        tools_after_full=after,
        post_full_loss=int(
            first is not None and any(len(p) < count for p in passes[first:])
        ),
        first_alert=first_point("alert"),
        first_ready=first_point("public_ready"),
        first_public_failure=first_point("public_failure"),
        first_stop=full_at("review_stop"),
        first_strategy=full_at("review_strategy"),
        first_baseline=first_point("baseline"),
        first_oscillation=first_point("oscillation"),
        native=sum(a["native"] for a, c in calls),
        first_low=first_point("low"),
        passed=len(passes[-1]),
        total=count,
        quality=round(len(passes[-1]) / count, 5),
        full=int(good),
        handoff=int(handoff),
        delivered=int(grade),
        failed=failed,
        input=tokens("input"),
        cached=tokens("cached"),
        output=tokens("output"),
        peak_nano=r["cost"],
        upper_nano=10**9 if r["missing"] else r["cost"],
        elapsed_us=r["elapsed"],
        model_us=sum(c["us"] for a, c in calls),
        tool_us=sum(t["us"] for t in tools[1:]),
        monitor_us=sum(t["monitor_us"] for t in r["states"]),
        judge_us=r["judge_us"],
        judge_calls=r["judge_calls"],
    )
    return row, summaries, detail


def perturb(r):
    """Use actual task prefixes. No execution, no invented future labels."""
    ev = r["events"]
    raw = replay(r, ev)
    alias = replay(r, [dict(e, action="other-tool/" + e["action"]) for e in ev])
    require(alias == raw, "bijective rename changed decisions")
    # Split the recorded evidence into two tool receipts in a single model turn.
    # The cut, terminal files and total budget are held constant.
    split = []
    for decision in r["states"]:
        batch = [t for t in r["tools"][1:] if t["request"] == decision["request"]]
        pieces = []
        for t in batch:
            facts = t["facts"]
            pieces.extend(
                [
                    dict(t, facts=facts[::2], check="", action="read/" + t["action"]),
                    dict(t, facts=facts[1::2], action="return/" + t["action"]),
                ]
            )
        split.append(aggregate(pieces, decision["remaining"], CASES[r["name"]]))
    split_states = replay(r, split)
    require(split_states == raw, "receipt subdivision changed decisions")
    renamed = replay(
        r,
        [
            dict(e, action="renamed" + str(i), outcome="opaque")
            for i, e in enumerate(ev)
        ],
    )
    require(
        all(
            {k: v for k, v in a.items() if k != "baseline"}
            == {k: v for k, v in b.items() if k != "baseline"}
            for a, b in zip(raw, renamed)
        ),
        "tool dependence",
    )

    def change(**kw):
        return replay(r, [dict(e, **kw) for e in ev])

    no_check = change(check="")
    blank = change(facts=[])
    collapsed = []
    matches = []
    for j in range(0, len(ev), 2):
        pair = ev[j : j + 2]
        last = pair[-1]
        collapsed.append(
            dict(
                last,
                seq=len(collapsed) + 1,
                facts=sorted({v for e in pair for v in e["facts"]}),
                complete=all(e["complete"] for e in pair),
                check=next(
                    (
                        e["check"]
                        for e in reversed(pair)
                        if e["version"] == last["version"] and e["check"]
                    ),
                    "",
                ),
                block=next((e["block"] for e in pair if e["block"]), ""),
            )
        )
        matches.append(raw[j + len(pair) - 1])
    merged = replay(r, collapsed)
    # Drop only the current observation, preserving resource accounting and the cut.
    for i, e in enumerate(ev):
        unavailable = replay(r, ev[:i] + [dict(e, complete=False, check="", facts=[])])[
            -1
        ]
        waiting = replay(r, ev[:i] + [dict(e, pending=True)])[-1]
        changed_goal = replay(r, ev[:i] + [dict(e, goal="new revision", check="")])[-1]
        require(
            unavailable["state"] == waiting["state"] == "unknown"
            and changed_goal["checks"] is None
            and not is_alert(changed_goal),
            "missing evidence",
        )

    def shifted(x, y):
        return sum(is_alert(a) != is_alert(b) for a, b in zip(x, y, strict=True))

    def alerts(x):
        return sum(map(is_alert, x))

    def stops(x):
        return sum(a["state"] == "review_stop" for a in x)

    return dict(
        task=r["name"],
        decisions=len(raw),
        alerts=alerts(raw),
        stop=stops(raw),
        alias_delta=shifted(raw, alias),
        split_delta=shifted(raw, split_states),
        renamed_delta=shifted(raw, renamed),
        renamed_baseline_delta=sum(
            a["baseline"] != b["baseline"] for a, b in zip(raw, renamed)
        ),
        missing_to_unknown=len(ev),
        pending_to_unknown=len(ev),
        new_goal_invalidates=len(ev),
        no_public_alerts=alerts(no_check),
        no_public_stop=stops(no_check),
        no_public_flips=shifted(raw, no_check),
        no_novelty_alerts=alerts(blank),
        no_novelty_flips=shifted(raw, blank),
        merged_points=len(merged),
        original_on_matched=alerts(matches),
        merged_alerts=alerts(merged),
        merged_flips=shifted(merged, matches),
        merged_state_changes=sum(
            x["state"] != y["state"] for x, y in zip(merged, matches)
        ),
        merged_missed=sum(is_alert(a) for a in raw[::2][: len(raw) // 2]),
        **{
            f"share_{p}": sum(
                (is_alert(s) or s["state"] == "watch") and s["spent"] >= p / 100
                for s in raw
            )
            for p in (3, 6, 10, 15)
        },
    )


def tables(runs):
    tasks = []
    states = []
    points = []
    probes = []
    for r in runs:
        t, s, p = outcomes(r)
        tasks.append(t)
        states.extend(s)
        points.extend(p)
        probes.append(perturb(r))
    groups = {}
    for g in ("repair", "extension", "analysis", "audit", "all"):
        rows = [t for t in tasks if g in (t["group"], "all")]
        series = [s for s in states if g in (s["group"], "all")]
        d = {
            k: sum(t[k] for t in rows)
            for k in (
                "requests",
                "metered",
                "upper_nano",
                "tools",
                "decisions",
                "versions",
                "post_full_loss",
                "native",
                "full",
                "handoff",
                "delivered",
                "input",
                "cached",
                "output",
                "peak_nano",
                "elapsed_us",
                "model_us",
                "tool_us",
                "monitor_us",
                "judge_us",
                "judge_calls",
            )
        }
        d.update(
            tasks=len(rows),
            mean_quality=round(
                sum(t["passed"] / t["total"] for t in rows) / len(rows), 6
            ),
            stops=Counter(t["stop"] for t in rows),
            first_full=sum(t["first_full"] is not None for t in rows),
            tail_tasks=sum(bool(t["tools_after_full"]) for t in rows),
            tail_tools=sum(t["tools_after_full"] or 0 for t in rows),
            full_unhanded=sum(t["full"] and not t["handoff"] for t in rows),
            states=Counter(s["state"] for s in series),
            incomplete=sum(not s["complete"] for s in series),
            public=sum(bool(s["public"]) for s in series),
            first={},
        )
        for method in (
            "alert",
            "baseline",
            "review_strategy",
            "review_stop",
            "oscillation",
            "public_ready",
            "public_failure",
            "low",
            "exploration",
            "unknown",
        ):
            first = {}
            for s in series:
                if s.get(method, s["state"] == method):
                    first.setdefault(s["task"], s)
            d["first"][method] = dict(
                tasks=len(first),
                **{
                    k: sum(t[k] for t in first.values())
                    for k in (
                        "full",
                        "future_tools",
                        "next_request",
                        "later_gain",
                        "later_loss",
                        "later_higher",
                        "recovered",
                        "end_full",
                        "delivered",
                    )
                },
            )
        groups[g] = d
    groups["perturbations"] = {
        k: sum(p[k] for p in probes) for k in probes[0] if k != "task"
    }
    require(
        groups["perturbations"]["share_6"] == groups["perturbations"]["alerts"],
        "threshold drift",
    )
    return {
        "tasks.csv": csv_bytes(tasks),
        "decisions.csv": csv_bytes(states),
        "versions.csv": csv_bytes(points),
        "probes.csv": csv_bytes(probes),
        "summary.json": (
            json.dumps(groups, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ).encode(),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    result = tables(all_runs())
    for name, data in result.items():
        f = OUT / name
        if args.write:
            f.write_bytes(data)
        else:
            require(f.read_bytes() == data, "output drift " + name)
    print(result["tasks.csv"].decode())
    print(json.loads(result["summary.json"])["all"])
