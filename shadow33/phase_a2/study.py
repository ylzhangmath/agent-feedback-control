"""Reproducible offline study. Labels join only after every prefix is sealed."""

from collections import Counter
from pathlib import Path
import csv
import io
import json
import argparse
from adapter import PROBES, all_runs, observe
from core import UNKNOWN
import legacy
from matched import experiment

OUT = Path(__file__).resolve().parent / "results"
LAYERS = tuple("S" + str(i) for i in range(6))


def predict(run, mode="base"):
    return observe(run["tools"][0]["objects"], run["events"], mode)


def evaluate(run, series):
    passed = [{k for k, v in x.items() if v} for x in run["bits"]]
    total = len(run["bits"][0])
    done = run["stop"] == "handoff" and len(passed[-1]) == total
    points = []
    for state, x in zip(run["states"], series, strict=True):
        i, j = state["after"], state["request"]
        p = passed[i]
        later = passed[i + 1 :]
        next_calls = len(run["calls"]) - j
        assert state["state"]["state"] == x["frozen"] and x["seq"] == j
        assert state["state"]["baseline"] == (x["S0"] == "Y")
        # Independent labels use adjacent *tool* snapshots, including the initial one.
        # Exploratory. Examine the second block of the frozen online witness
        # against the offline grades, without feeding it back into the detector.
        cycle_audit = ""
        if x["period"]:
            block = points + [dict(tool=i)]
            current = [z["tool"] for z in block[-x["period"] :]]
            before = [z["tool"] for z in block[-2 * x["period"] : -x["period"]]]
            stable = all(
                passed[a] == passed[b] for a, b in zip(before, current, strict=True)
            )
            assert stable
            path = [passed[t] for t in [before[-1], *current]]
            cycle_audit = (
                "exchange" if any(a != b for a, b in zip(path, path[1:])) else "flat"
            )
        points.append(
            dict(
                task=run["name"],
                group=run["group"],
                tool=i,
                **x,
                simple="Y"
                if x["public"] == "11" and x["present"]
                else UNKNOWN
                if x["present"] and not x["public"]
                else "N",
                cycle_audit=cycle_audit,
                actual=len(p),
                total=total,
                added=sorted(p - passed[i - 1]),
                removed=sorted(passed[i - 1] - p),
                full=int(len(p) == total),
                future_requests=next_calls + int(run["missing"]),
                future_metered=next_calls,
                future_tools=len(later),
                later_gain=int(any(q - p for q in later)),
                later_loss=int(any(p - q for q in later)),
                later_higher=int(any(len(q) > len(p) for q in later)),
                later_full=int(any(len(q) == total for q in later)),
                recovery=int(len(p) < total and any(len(q) == total for q in later)),
                early_risk=int(len(p) < total and done),
                end=len(passed[-1]),
                stop=run["stop"],
                delivered=int(done),
            )
        )
    return points


def task_row(rows, layer):
    a = [r for r in rows if r[layer] == "Y"]
    first = a[0] if a else {}
    x = rows[0]
    return dict(
        task=x["task"],
        group=x["group"],
        layer=layer,
        points=len(rows),
        known=sum(r[layer] != UNKNOWN for r in rows),
        hits=len(a),
        hit=int(bool(a)),
        **{
            "first_" + k: first.get(k)
            for k in (
                "seq",
                "tool",
                "direction",
                "loop",
                "period",
                "start",
                "actual",
                "full",
                "future_requests",
                "future_metered",
                "future_tools",
                "later_gain",
                "later_loss",
                "later_higher",
                "later_full",
                "recovery",
                "early_risk",
                "frozen_spent",
                "delivery_share",
                "info_share",
            )
        },
        total=x["total"],
        end=x["end"],
        stop=x["stop"],
        delivered=x["delivered"],
    )


def summarize(tasks):
    hits = [x for x in tasks if x["hit"]]
    return dict(
        tasks=len(tasks),
        eligible=sum(x["known"] > 0 for x in tasks),
        hit=len(hits),
        points=sum(x["points"] for x in tasks),
        known=sum(x["known"] for x in tasks),
        alarms=sum(x["hits"] for x in hits),
        **{
            k: sum(int(x["first_" + k] > 0) for x in hits)
            for k in (
                "full",
                "future_requests",
                "future_metered",
                "future_tools",
                "later_gain",
                "later_loss",
                "later_higher",
                "later_full",
                "recovery",
                "early_risk",
            )
        },
        delivered=sum(x["delivered"] for x in hits),
        budget=sum(x["stop"] == "budget" for x in hits),
        truncated=sum(x["stop"] in ("response size", "length") for x in hits),
        no_hit_delivered=sum(x["delivered"] for x in tasks if not x["hit"]),
        no_hit_incomplete=sum(1 - x["delivered"] for x in tasks if not x["hit"]),
    )


def probe(mode, runs, base):
    variants = [predict(r, mode) for r in runs]
    pairs = [
        (x, y)
        for a, b in zip(base, variants, strict=True)
        for x, y in zip(a, b, strict=True)
    ]
    return dict(
        mode=mode,
        **{k: sum(y[k] == "Y" for x, y in pairs) for k in LAYERS},
        **{k + "_changed": sum(x[k] != y[k] for x, y in pairs) for k in LAYERS},
        **{k + "_known": sum(y[k] != UNKNOWN for x, y in pairs) for k in LAYERS},
        **{
            k + "_tasks": sum(any(y[k] == "Y" for y in v) for v in variants)
            for k in LAYERS
        },
        frozen_changed=sum(y["frozen"] != x["frozen"] for x, y in pairs),
        stop=sum(y["frozen"] == "review_stop" for x, y in pairs),
        strategy=sum(y["frozen"] == "review_strategy" for x, y in pairs),
        m3_new=sum(bool(y["facts"]) for x, y in pairs),
        d06=sum(y["period"] > 0 for x, y in pairs),
        d06_changed=sum(
            (y["start"], y["period"]) != (x["start"], x["period"]) for x, y in pairs
        ),
        stale=sum(y["ignored"] for x, y in pairs),
        failed=sum(y["S5"] == "Y" and y["direction"] == "failed" for x, y in pairs),
        materials=sum(
            y["S5"] == "Y" and y["direction"] == "materials" for x, y in pairs
        ),
    )


def erasures(runs, base):
    """Erase just one boundary in each replay. Preserve its cost and position."""
    rows = []
    for r, ref in zip(runs, base, strict=True):
        for i, e in enumerate(r["events"]):
            events = r["events"].copy()
            events[i] = dict(e, complete=False, facts=[], check="")
            after = predict(dict(r, events=events))
            assert after[:i] == ref[:i]
            assert after[i]["S5"] == UNKNOWN

            def first(xs):
                return next((x["seq"] for x in xs if x["S5"] == "Y"), None)

            rows.append(
                dict(
                    task=r["name"],
                    erased=e["seq"],
                    was_complete=e["complete"],
                    was_check=int(bool(e["check"])),
                    old_first=first(ref),
                    new_first=first(after),
                    lost=sum(
                        a["S5"] == "Y" and b["S5"] != "Y" for a, b in zip(ref, after)
                    ),
                    gained=sum(
                        a["S5"] != "Y" and b["S5"] == "Y" for a, b in zip(ref, after)
                    ),
                    now_unknown=sum(
                        a["S5"] != UNKNOWN and b["S5"] == UNKNOWN
                        for a, b in zip(ref, after)
                    ),
                )
            )
    return rows


def build():
    runs = all_runs()
    base = [predict(r) for r in runs]
    probes = [probe(m, runs, base) for m in PROBES]
    series = [evaluate(r, s) for r, s in zip(runs, base, strict=True)]
    points = [p for row in series for p in row]
    tasks = []
    summary = []
    domains = []
    for layer in (*LAYERS, "simple"):
        group = [task_row(row, layer) for row in series]
        tasks.extend(group)
        summary.append(dict(layer=layer, **summarize(group)))
        for domain in sorted({x["group"] for x in group}):
            for subset in ("held", "rest"):
                rows = [
                    x for x in group if (x["group"] == domain) == (subset == "held")
                ]
                domains.append(
                    dict(layer=layer, domain=domain, subset=subset, **summarize(rows))
                )
    changes = Counter(
        ("gain" if p["added"] else "") + ("loss" if p["removed"] else "") or "flat"
        for p in points
        if p["frozen"] == "changed"
    )
    audit = dict(
        legacy=legacy.verify(),
        changed=dict(changes),
        **{
            k: dict(Counter(str(p[k]) for p in points))
            for k in (
                "loop",
                "cycle_audit",
                "direction",
                "ready",
                "strict",
                "window",
                "issue",
                "block",
                "joint",
                "drop",
                "reserve",
            )
        },
        visible_gains=sum(bool(p["gained"]) for p in points),
        visible_losses=sum(bool(p["lost"]) for p in points),
        info_unknown=sum(
            bool(p["information"] and p["information"]["status"] == UNKNOWN)
            for p in points
        ),
        baseline_tasks_match={
            x["task"] for x in tasks if x["layer"] == "S0" and x["hit"]
        }
        == {x["task"] for x in tasks if x["layer"] == "S1" and x["hit"]},
        frozen_first_spent=sorted(
            {x["first_frozen_spent"] for x in tasks if x["layer"] == "S1" and x["hit"]}
        ),
    )
    return dict(
        points=points,
        tasks=tasks,
        summary=summary,
        domains=domains,
        probes=probes,
        erasures=erasures(runs, base),
        matched=experiment(),
        audit=audit,
    )


def encode(data):
    if isinstance(data, dict):
        return json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(data[0]), lineterminator="\n")
    writer.writeheader()
    for row in data:
        writer.writerow(
            {
                k: json.dumps(v, sort_keys=True, separators=(",", ":"))
                if isinstance(v, (dict, list))
                else v
                for k, v in row.items()
            }
        )
    return stream.getvalue()


def export(data, check=True):
    for name, rows in data.items():
        path = OUT / (name + (".json" if isinstance(rows, dict) else ".csv"))
        contents = encode(rows).encode()
        if check:
            if not path.exists() or path.read_bytes() != contents:
                raise ValueError(f"Archive mismatch: {path}")
        else:
            OUT.mkdir(exist_ok=True)
            path.write_bytes(contents)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    data = build()
    export(data, not parser.parse_args().write)
    print(encode(data["summary"]), encode(data["audit"]))
