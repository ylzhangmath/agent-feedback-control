"""Replay the four-arm study using only the public prefix available at each selection."""
import argparse
import gzip
import json
from pathlib import Path
import re

from check import require
from dynamic import advice, role
from materials import CASES
from observer import encode
from pair_check import report
from pair_run import MESSAGE_CAP, ROOT, schedule
from trio_check import by_condition, paths, score, summary

RESULTS = ROOT / "dynamic4"
ARMS = ("R", "F", "P", "D")
CONTRASTS = (("D", "P"), ("D", "F"), ("D", "R"))
EXTRA = ("advice_tokens", "updates", "free", "followed", "fits")
# Fixed messages and tokenizer, including the initial plan shared by P and D.
INITIAL = {"software": dict(R=28, F=43, P=80, D=80), "analysis": dict(R=28, F=40, P=77, D=77)}


def audit_steps(row):
    task, arm = row["run"], row["arm"]
    writers = CASES[task]["choices"]
    review = row["turns"][1]
    events, calls = review["watch"]["events"], review["calls"]
    receipts = [e for e in events if e["kind"] == "result"]
    boundaries = [e["read_us"] for e in events if e["kind"] in ("call", "delivery")]
    steps = row["steps"]
    require(len(steps) == len(calls) == len(receipts)+1 == len(boundaries), "missing selection")
    tokens = row["message_tokens"]
    require(tokens == INITIAL[task][arm], "initial token count")
    updates = []
    previous = review["sent_us"]
    for i, (step, call, boundary) in enumerate(zip(steps, calls, boundaries, strict=True)):
        require(step["used"] == i and previous <= step["started_us"] <= step["ready_us"]
                <= step["selected_us"] <= boundary <= review["end_us"], "selection clock")
        require(re.fullmatch("[a-f0-9]{64}", step["input_hash"]), "input fingerprint")
        previous = step["selected_us"]
        seq = note = None
        if i:
            result = receipts[i-1]
            seq = result["seq"]
            require(result["op"] == i and result["name"] == calls[i-1]["action"]
                    and result["done_us"] <= step["ready_us"], "advice before result")
            if arm == "D":
                note = advice(events[:seq], writers, i, row["slot"]["tools"])
                free = note["left"] > 0
                require(free == (len(row["menus"][i]) > 1), "wrong choice set")
                matched = role(call["action"], writers) == note["advice"]
                updates.append(dict(task=task, offset=row["offset"], used=i, seq=seq,
                                    tool=result["name"], status=result["status"], verdict=result["verdict"],
                                    left=note["left"], need=note["need"], fits=int(note["fits"]),
                                    advice=note["advice"], next_action=call["action"],
                                    followed=int(matched) if free else None,
                                    result_us=result["done_us"], ready_us=step["ready_us"],
                                    selected_us=step["selected_us"]))
        require(step["note"] == note and step["seq"] == seq and step["tokens"] == (5 if note else 0),
                "unexpected advice or cost")
        tokens += step["tokens"]
        require(tokens <= call["input"], "missing advice budget")
    require(tokens == row["advice_tokens"] <= MESSAGE_CAP, "total advice budget")
    return updates


def matched_inputs(planned, dynamic):
    """Check P/D before the first differing action. Tokenization can merge adjacent newlines."""
    p_calls, d_calls = (r["turns"][1]["calls"] for r in (planned, dynamic))
    for i, (p, d) in enumerate(zip(p_calls, d_calls)):
        same_hash = planned["steps"][i]["input_hash"] == dynamic["steps"][i]["input_hash"]
        delta = d["input"]-p["input"]
        require(same_hash == (i == 0) and (delta == 0 if i == 0 else delta > 0)
                and planned["menus"][i] == dynamic["menus"][i], "unmatched selector inputs")
        if p["action"] != d["action"]:
            break


def diagnostics(scores, updates):
    """Descriptive only. Actual usage and remaining steps are post-treatment variables."""
    groups = by_condition(scores, ARMS)
    matched = [g for g in groups if len({(s["requests"], s["tools"]) for s in g.values()}) == 1]
    same_usage = {a: {k: sum(g[a][k] for g in matched) for k in ("correct", "delivered")}
                  for a in ARMS}
    uptake = {}
    for action in sorted({u["advice"] for u in updates if u["left"]}):
        offered = [u for u in updates if u["advice"] == action and u["left"]]
        uptake[action] = dict(offered=len(offered), followed=sum(u["followed"] for u in offered),
                              fits=sum(u["fits"] for u in offered),
                              followed_when_fits=sum(u["followed"] for u in offered if u["fits"]))
    return dict(same_usage_conditions=len(matched), same_usage=same_usage, uptake=uptake,
                forced_end=sum(not u["left"] for u in updates))


def evaluate(rows):
    scores = score(rows, dynamic=True)
    pairs, updates = {}, []
    for row, s in zip(rows, scores, strict=True):
        choices = audit_steps(row)
        updates.extend(choices)
        free = [u for u in choices if u["left"]]
        s.update(advice_tokens=row["advice_tokens"], updates=len(choices), free=len(free),
                 followed=sum(u["followed"] for u in free), fits=sum(u["fits"] for u in free))
        pairs.setdefault((row["run"], row["offset"]), {})[row["arm"]] = row
    for group in pairs.values():
        matched_inputs(group["P"], group["D"])
    totals = summary(scores, ARMS, CONTRASTS, EXTRA)
    totals["all"]["diagnostics"] = diagnostics(scores, updates)
    files = {"scores.csv": report(scores), "paths.md": paths(scores, ARMS),
             "updates.csv": report(updates), "summary.json": (json.dumps(totals, indent=2)+"\n").encode()}
    return totals, files


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, help="Verify a complete first run and create a new archive")
    args = cli.parse_args()
    archive = RESULTS/"records.jsonl.gz"
    if args.archive:
        rows = [json.loads((args.archive / f"{n}-{i}-{a}.json").read_text())
                for n,i,a in schedule(dynamic=True)]
    else:
        with gzip.open(archive, "rt") as stream:
            rows = [json.loads(line) for line in stream]
    totals, files = evaluate(rows)
    if args.archive:
        RESULTS.mkdir(exist_ok=False)
        data = "".join(encode(row)+"\n" for row in rows).encode()
        archive.write_bytes(gzip.compress(data, mtime=0))
        for path, value in files.items():
            (RESULTS/path).write_bytes(value)
    else:
        for path, value in files.items():
            require((RESULTS/path).read_bytes() == value, f"{path} differs from replay")
    for label, group in totals.items():
        print(label, group["conditions"], "conditions")
        for arm, data in group["totals"].items():
            print(arm, data)
        for contrast, data in group["contrasts"].items():
            print(contrast, data)
    print("diagnostics", totals["all"]["diagnostics"])


if __name__ == "__main__":
    main()
