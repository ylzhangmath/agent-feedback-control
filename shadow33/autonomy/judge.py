"""Offline acceptance. Never import a candidate here. Every rerun gets a blank, confined copy."""
import csv
from hashlib import sha256
import io
from pathlib import Path
import tempfile
import time

from cases import files, inputs, materialize
from shell import execute

HEADERS = dict(outages="service,minutes,episodes,longest", cohorts="month,channel,signups,buyers,rate",
               build="position,task", paired="domain,tasks,gains,losses,delta")
EXPECTED = dict(outages="api,15,1,15\nidle,0,0,0\nweb,55,2,50",
                cohorts="2025-01,site,1,1,1.0000\n2025-02,ad,2,0,0.0000\n2025-02,site,1,1,1.0000",
                build="1,core\n2,app\n3,doc")


def paired_reference():
    # Server-side independent reference on the fixed historical CSV.
    from collections import defaultdict
    pairs = defaultdict(dict)
    for r in csv.DictReader(io.StringIO(inputs("paired")["trials.csv"])):
        pairs[r["domain"], r["task"]][r["executor"],r["system"]] = int(r["passed"])
    diffs = defaultdict(list)
    for (domain, _), p in pairs.items():
        if len(p) == 4:
            diffs[domain].append(sum(v if s == "candidate" else -v for (_,s),v in p.items())/2)
    return "\n".join(f"{d},{len(x)},{sum(v>0 for v in x)},{sum(v<0 for v in x)},{sum(x)/len(x):.4f}"
                     for d,x in sorted(diffs.items()))


def challenges(name):
    """Two target checks, an edge case and a compatibility check, fixed before inference."""
    if name == "outages":
        yield ("overlap", ("service\nx\n","id,service,start,end,status\na,x,0,5,active\nb,x,2,3,active\nc,x,5,8,active\n"),"x,8,1,8")
        yield ("revisions", ("service\nx\ny\n","id,service,start,end,status\na,x,9,15,active\nb,x,3,4,active\na,y,15,20,active\nb,x,3,4,cancelled\n"),"x,0,0,0\ny,5,1,5")
        yield ("bounds", ("service\nz\n","id,service,start,end,status\na,z,-9,3,active\nb,z,8,6,active\nc,z,1438,1490,active\nd,q,7,10,active\n"),"z,5,2,3")
        yield ("callable", None, "a,5,2,3\nb,0,0,0")
    elif name == "cohorts":
        signup = "user,channel,at\n"
        event = "user,order_id,type,at\n"
        yield ("attribution", (signup+"m,c,2025-01-02T00:00:00Z\nm,a,2025-01-01T01:00:00+03:00\nm,b,2024-12-31T22:00:00Z\n",
                               event+"m,x,purchase,2024-12-31T22:00:00Z\n"),"2024-12,a,1,1,1.0000")
        yield ("refund", (signup+"a,p,2025-03-01T12:00:00Z\nb,p,2025-03-01T12:00:00Z\n",
                          event+"b,1,refund,2025-03-02T10:00:00Z\nb,1,purchase,2025-03-02T09:00:00Z\na,1,purchase,2025-03-02T09:00:00Z\na,1,purchase,2025-03-02T09:00:00Z\n"),"2025-03,p,2,1,0.5000")
        yield ("bounds", (signup+"u,q,2025-03-01T02:00:00Z\nv,q,2025-03-01T02:00:00Z\nw,r,2025-03-01T02:00:00Z\n",
                          event+"u,1,purchase,2025-03-04T04:00:00+02:00\nv,2,purchase,2025-03-01T01:59:59Z\nw,3,purchase,2025-03-03T01:00:00Z\nw,3,refund,2025-03-04T02:00:00Z\n"),"2025-03,q,2,0,0.0000\n2025-03,r,1,1,1.0000")
        yield ("rounding", (signup+"".join(f"{i},q,2025-02-02T00:00:00Z\n" for i in range(32)),
                            event+"0,h,purchase,2025-02-02T09:00:00Z\na,z,purchase,2025-02-03T00:00:00Z\n"),"2025-02,q,32,1,0.0313")
    elif name == "build":
        tasks = "task,priority\n"
        edges = "parent,child\n"
        yield ("priority",(tasks+"a,1\nb,8\nc,0\n",edges+"a,b\n"),"1,a\n2,b\n3,c")
        yield ("duplicates",(tasks+"a,2\nb,3\n",edges+"a,b\na,b\n"),"1,a\n2,b")
        yield ("cycle",(tasks+"a,1\nb,2\nc,4\n",edges+"a,b\nb,a\n"),"error,CYCLE")
        yield ("ties",(tasks+"b,-1\na,-1\n",edges),"1,a\n2,b")
    else:
        for label, result, expected in (("paired","0111","1,1,0,0.5000"), ("tie","1001","1,0,0,0.0000"),
                                        ("negative","1010","1,0,1,-1.0000"), ("partial","0101","1,1,0,1.0000")):
            lines = "domain,task,executor,system,passed\n"
            for i, outcome in enumerate(result):
                lines += f"x,t,{['qwen','smol'][i//2]},{['baseline','candidate'][i%2]},{outcome}\n"
            if label == "partial":
                lines += "x,u,qwen,candidate,0\nx,u,qwen,baseline,1\n"
            yield label,(lines,),"x,"+expected


API_TEST = """python3 -B - <<'PY'
from report import summarize
data = (dict(id=str(i),service='a',start=str(x),end=str(y),status='active')
        for i,(x,y) in enumerate([(3,6),(8,10)]))
r = summarize(data, iter(['b','a']))
assert type(r) is list and all(type(t) is tuple and all(type(v) is int for v in t[1:]) for t in r)
import csv
with open('report.csv','w') as f:
    csv.writer(f).writerows([('service','minutes','episodes','longest'), *r])
PY"""


def read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536 or path.stat().st_nlink != 1:
        return None
    try:
        return path.read_bytes().decode()
    except UnicodeDecodeError:
        return None


def matches(text, name, body):
    def parse(s):
        return list(csv.reader(io.StringIO(s), strict=True))
    try:
        return text is not None and parse(text) == parse(HEADERS[name]+"\n"+body)
    except csv.Error:
        return False


def assess(folder, name, handoff):
    start = time.monotonic_ns()
    code = read(folder/"report.py")
    output = read(folder/"report.csv")
    original = files(name)
    intact = all(read(folder/k) == v for k,v in original.items() if k != "report.py")
    expected = paired_reference() if name == "paired" else EXPECTED[name]
    tests, spent = {}, []
    cases = [*challenges(name), ("reproduce", tuple(inputs(name).values()), expected)]
    for label, data, target in cases:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp).resolve()/"judge"
            source = {} if data is None else dict(zip(inputs(name), data, strict=True))
            materialize(work, dict(source, **{"report.py":code or ""}))
            rc, _, us = execute(work, API_TEST if data is None else "python3 -B report.py")
            spent.append(us)
            tests[label] = rc == 0 and matches(read(work/"report.csv"), name, target)
    tests["artifact"] = matches(output, name, expected)
    bits = list(tests.values())
    return dict(checks=tests, intact=intact, handoff=handoff,
                quality=sum(bits) if intact else 0,
                corrected=int(intact and all(bits[:2])),
                delivered=int(handoff and intact and all(bits)),
                judge_us=(time.monotonic_ns()-start)//1000, judge_tools=len(spent),
                fingerprints={k:sha256(v.encode()).hexdigest() if v is not None else None
                              for k,v in (("report.py",code),("report.csv",output))})
