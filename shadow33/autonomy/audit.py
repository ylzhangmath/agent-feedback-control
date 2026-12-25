"""No model calls. Audit budget, pairing, receipt order and independent grade records."""
import argparse
import csv
import gzip
import io
import json
from pathlib import Path
from statistics import median
import tempfile

from cases import BRIEFS, files
from control import (INPUT, OUTPUT, REQUESTS, TOOLS, SECONDS, ORDERS, advice, charge, digest,
                     prompt, reserve, update)
from judge import EXPECTED, HEADERS, assess, challenges
from run import prepare, schedule
from transport import MODEL, VERSION, compact, require

HERE = Path(__file__).resolve().parent
OUT = HERE/"pilot"
GAP = ("cohorts","B")
LOCK = "protected inputs changed"


def baseline():
    """Offline, macOS only. Execute only the bundled initial jobs and judge in temporary sandboxes."""
    result = {}
    for task in BRIEFS:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            evidence, _, initial = prepare(folder,task)
            grade = assess(folder/"work",task,True)
            require(not grade["corrected"] and not grade["delivered"], "initially solved")
            result[task] = dict(evidence=evidence, initial=initial, checks=grade["checks"])
    return result


def read_first(path):
    rows = []
    for task, arm in schedule():
        stem = f"{task}-{arm}"
        r = json.loads((path/(stem+".json")).read_text())
        log = path/(stem+".journal")
        if log.exists():
            r["journal"] = [json.loads(line) for line in log.read_text().splitlines()]
        rows.append(r)
    return rows


def inspect_log(r):
    """Include a terminal failed tool even if the protection check prevented its return."""
    log = r.get("journal")
    if not log:
        require(r["task"]=="outages", "missing durable log")
        return r["tools"]
    require(log[0]==dict(kind="start",data=dict(task=r["task"],arm=r["arm"],initial=r["initial"],
                                               setup_tools_us=r["setup_tools_us"])), "journal start")
    events = iter(log[1:])
    results = []
    for call in r["calls"]:
        require(next(events)==dict(kind="reserve",data=dict(input=call["reserved"],output=call["max_out"]))
                and next(events)==dict(kind="usage",data=call), "journal use")
        for _ in range(call["generated"]):
            receipt = next(events)
            require(receipt["kind"]=="receipt","tool journal")
            results.append(receipt["data"])
    end = next(events)
    require(end==dict(kind="close", data=dict(version=results[-1]["version"], error=r["error"],
                                               elapsed_us=r["elapsed_us"]))
            and next(events,None) is None,"close mismatch")
    for done, durable in zip(r["tools"], results):
        require({k:done[k] for k in durable}==durable,"receipt mismatch")
    return results


def verify(r, base):
    name, arm = r["task"],r["arm"]
    if (name,arm)==GAP:
        require(r == dict(task=name,arm=arm,error="unobserved mutation", grade=None,
                          reserved_nano=charge(INPUT,OUTPUT)), "incident changed")
        return dict(task=name,arm=arm,stop="unobserved mutation",corrected=None,delivered=0,points=None,
                    upper_nano=r["reserved_nano"]), []
    require(r["dsh"]==VERSION and r["unsettled"] is None and r["initial"]==base["initial"]
            and r["evidence"]==base["evidence"] and len(r["setup_tools_us"])==2, "draft or setup")
    msg = prompt(name,arm,r["evidence"]).encode()
    require(digest(msg)==r["prompt_digest"] and len(msg)==r["prompt_bytes"], "prompt")
    calls, tools = r["calls"], r["tools"]
    receipts = inspect_log(r)
    require(len(receipts)==len(tools)+int(r["error"]==LOCK) <= TOOLS and
            sum(c["generated"] for c in calls)==len(receipts), "tool count")
    require(0 < r["elapsed_us"] < SECONDS*1e6 and 0 < len(calls) <= REQUESTS, "cap")
    inp = out = count = 0
    available = sum(r["setup_tools_us"])
    previous, status = r["initial"], "failed"
    notes = []
    for i,c in enumerate(calls):
        require(c["model"]==MODEL and c["receipts"]==count and c["start_us"]>=available,
                "model order")
        # This archive contains only single-call responses with one tool message per earlier step.
        require(c["generated"] in (0,1) and c["finish"]==("tool_calls" if c["generated"] else "stop"),
                "choice type")
        bound, cap = reserve(bytes(c["wire_bytes"]),4+2*i,inp,out,i)
        require(bound==c["reserved"] and cap==c["max_out"] and 0<c["input"]<=bound and
                0<c["output"]<=cap and c["peak_nano"]==charge(c["input"],c["output"],c["cached"]),
                "cost or reservation")
        inp += c["input"]
        out += c["output"]
        available = c["start_us"]+c["model_us"]+c["metering_us"]
        if not c["generated"]:
            require(i==len(calls)-1, "late request")
            continue
        count += 1
        if count>len(tools):
            require(r["error"]==LOCK and i==len(calls)-1,"missing result")
            continue
        t = tools[count-1]
        require(t["request"]==i+1 and available<=t["start_us"] and
                t["start_us"]+t["tool_us"]<=t["result_us"]<=t["ready_us"]<=r["elapsed_us"],
                "receipt order")
        available = t["ready_us"]
        after = t["version"]
        changes = [k for k in after if after[k]!=previous[k]]
        require(set(after)==set(previous) and changes==t["changes"]
                and set(changes)<={"report.py","report.csv"}, "mutation")
        status = update(previous, after, t["kind"], t["rc"], t["public_ok"], status)
        previous = after
        left, remaining, seconds = TOOLS-count,REQUESTS-i-1,t["seconds_left"]
        require(status==t["state"] and left==t["left"] and remaining==t["calls_left"]
                and (SECONDS-t["ready_us"]/1e6)-1 <= seconds <= SECONDS-t["result_us"]/1e6,
                "state or remaining time")
        label, note = None, ""
        if arm=="D":
            label, text = advice(status,t["rc"],left,remaining,seconds,INPUT-inp,OUTPUT-out)
            note = f"Optional update ({left} tools, {remaining} requests, {seconds}s left): "+text
            following = receipts[count] if count<len(receipts) else None
            match = "unknown"
            if following and label=="edit":
                match = "changed" if after["report.py"]!=following["version"]["report.py"] else "unchanged"
            if label in ("run","verify") and not following:
                match = "ended"
            if label in ("run","verify") and following and count<len(tools) and tools[count]["kind"]==label:
                match = "direct"
            notes.append(dict(task=name,after=count,state=status,advice=label,left=left,requests=remaining,
                              delivered_to_next=int(i+1<len(calls)),next=match,
                              delay_us=t["ready_us"]-t["result_us"]))
        require(label==t["note"] and digest(note.encode())==t["note_digest"]
                and len(note.encode())==t["note_bytes"],"advice drift")
    require(available <= r["elapsed_us"] and r["error"] in (None, "budget", LOCK), "stop status")
    check = r["grade"]
    if r["error"]==LOCK:
        require(not check and r["exit"]!=0 and
                any(receipts[-1]["version"][k]!=r["initial"][k] for k in files(name) if k!="report.py"),
                "unverified protected input loss")
        corrected = delivered = points = 0
    else:
        require(r["error"]!="budget" or len(calls)==REQUESTS, "unexplained cutoff")
        handoff = r["exit"]==0 and not r["error"] and calls[-1]["finish"]=="stop"
        require(check["handoff"]==handoff and check["intact"] and check["judge_tools"]==5 and
                check["fingerprints"]=={k:previous[k] for k in ("report.py","report.csv")}, "grade binding")
        keys = [k for k,_,_ in challenges(name)]+["reproduce","artifact"]
        require(list(check["checks"])==keys and all(type(x) is bool for x in check["checks"].values()),
                "checklist")
        bits = list(check["checks"].values())
        corrected, delivered, points = int(all(bits[:2])), int(handoff and all(bits)), sum(bits)
        require((corrected,delivered,points)==(check["corrected"],check["delivered"],check["quality"]),
                "grading drift")
    # Post hoc diagnostic only, never visible to the online policy or used to rescue a failure.
    artifact = digest((HEADERS[name]+"\n"+EXPECTED[name]+"\n").replace("\n","\r\n").encode())
    equal = next((i for i,t in enumerate(receipts,1) if t["version"]["report.csv"]==artifact),None)
    cost = sum(c["peak_nano"] for c in calls)
    return dict(task=name,arm=arm,stop=r["error"] or "handoff",corrected=corrected,delivered=delivered,
                points=points,first_csv_match=equal,requests=len(calls),tools=count,
                input=inp,cached=sum(c["cached"] for c in calls),output=out,peak_nano=cost,upper_nano=cost,
                remaining_requests=REQUESTS-len(calls),remaining_tools=TOOLS-count,
                remaining_input=INPUT-inp,remaining_output=OUTPUT-out,remaining_us=SECONDS*1000000-r["elapsed_us"],
                elapsed_us=r["elapsed_us"],model_us=sum(c["model_us"] for c in calls),
                setup_us=sum(r["setup_tools_us"]),tool_us=sum(t["tool_us"] for t in receipts),
                monitor_us=sum(t["monitor_us"] for t in tools),prompt_us=r["initial_feedback_us"],
                update_us=sum(t["feedback_us"] for t in tools),prompt_bytes=r["prompt_bytes"],
                update_bytes=sum(t["note_bytes"] for t in tools),judge_us=check["judge_us"] if check else 0,
                judge_tools=check["judge_tools"] if check else 0), notes


def csv_bytes(rows):
    buf=io.StringIO()
    writer=csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


def reference_lengths():
    """Descriptive scale check on old data only. Never select on pass/fail or use as an arm."""
    directory = HERE.parents[1]/"state_pilot"/"data"
    with (directory/"outcomes.csv").open() as f:
        runs = [r for r in csv.DictReader(f) if r["source"]=="openhands"]
    first = {}
    for r in sorted(runs,key=lambda x:int(x["repeat"])):
        first.setdefault(r["task"],r)
    by_repo = {}
    for task, row in first.items():
        by_repo.setdefault(task.rsplit("-",1)[0],[]).append(int(row["observed_pairs"]))
    counts = [v for group in by_repo.values() for v in group]
    return dict(runs=len(runs), tasks=len(first), repositories=len(by_repo), median_pairs=median(counts),
                min_pairs=min(counts), max_pairs=max(counts),
                by_repository={k:dict(tasks=len(v),median_pairs=median(v)) for k,v in sorted(by_repo.items())})


def analyze(rows, bases):
    require([(r["task"],r["arm"]) for r in rows]==schedule(), "incomplete or reordered")
    for name in BRIEFS:
        require(all(bases[name]["initial"][k]==digest(v.encode()) for k,v in files(name).items()),
                "source drift")
    scores, notes = [], []
    for row in rows:
        score, hints = verify(row,bases[row["task"]])
        scores.append(score)
        notes.extend(hints)
    for task in {r["task"] for r in rows}:
        pair=[r for r in rows if r["task"]==task and r["arm"] in "CD"]
        require(pair[0]["calls"][0]["input_digest"]==pair[1]["calls"][0]["input_digest"],
                "unequal first C/D request")
    known=[s for s in scores if s["corrected"] is not None]
    numeric=("requests","tools","input","cached","output","peak_nano","elapsed_us","model_us","setup_us",
             "tool_us","monitor_us","prompt_us","update_us","judge_us","judge_tools")
    totals={k:sum(s[k] for s in known) for k in numeric}
    totals["upper_nano"]=sum(s["upper_nano"] for s in scores)
    require(totals["upper_nano"]<=3_200_000_000,"over budget")
    contrasts={}
    for left,right in ("DA","DC","DB","BA","CB"):
        group={}
        for field in ("corrected","delivered","points"):
            pairs=[tuple(next(s[field] for s in scores if s["task"]==task and s["arm"]==a)
                         for a in (left,right)) for task in ("outages","cohorts")]
            delta=[x-y for x,y in pairs if x is not None and y is not None]
            group[field]=dict(win=sum(x>0 for x in delta),loss=sum(x<0 for x in delta),
                              tie=delta.count(0),unknown=2-len(delta),observed_delta=sum(delta))
        contrasts[left+"-"+right]=group
    totals["contrasts"]=contrasts
    return {"scores.csv":csv_bytes(scores),"updates.csv":csv_bytes(notes),
            "reference.json":(json.dumps(reference_lengths(),indent=2)+"\n").encode(),
            "summary.json":(json.dumps(totals,indent=2)+"\n").encode()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path)
    args=parser.parse_args()
    if args.archive:
        rows=read_first(args.archive)
        bases=baseline()
        results=analyze(rows,bases)
        OUT.mkdir(exist_ok=False)
        (OUT/"records.json.gz").write_bytes(gzip.compress(compact(rows),mtime=0))
        (OUT/"baselines.json").write_bytes(compact(bases)+b"\n")
        for name, data in results.items():
            (OUT/name).write_bytes(data)
    else:
        rows=json.loads(gzip.decompress((OUT/"records.json.gz").read_bytes()))
        bases=json.loads((OUT/"baselines.json").read_text())
        results=analyze(rows,bases)
        for name,data in results.items():
            require((OUT/name).read_bytes()==data,"archive drift")
    print(results["scores.csv"].decode(), results["updates.csv"].decode(), results["summary.json"].decode())


if __name__=="__main__":
    main()
