"""Four separate development briefs. No held-out inputs or solutions here."""
import csv
from pathlib import Path

LIVE = {"outages": "CADB", "cohorts": "BDAC"}
BRIEFS = {
    "outages": """Repair the service downtime reporting job. Keep its callable API
summarize(rows, services) in report.py, taking an iterable of incident dictionaries
(CSV strings) and an iterable of service names. Return a list of tuples
(service, minutes, episodes, longest) with integer metrics in ascending service order.
The incident feed is an append-only change log. Only the last row per incident id
counts, even if it moves services or cancels the incident. Only active incidents
for listed services count. Clip half-open minute ranges to the day [0,1440),
discard empty or reversed ranges, and merge overlapping or touching intervals per
service. Report covered minutes, number of merged episodes and longest episode.
Include listed services with no downtime as zeros. Preserve the CLI reading
incidents.csv and services.csv and the four-column report.csv header below.
service,minutes,episodes,longest""",
    "cohorts": """Rebuild the signup-to-purchase cohort analysis in report.py from
signups.csv and events.csv. Use each user's earliest signup by instant, taking its
channel and UTC calendar month. In a tie take the first file row. An order is a
purchase event with nonempty order_id in the half-open window [signup, signup + 72h).
A refund for the same (user, order_id) at or after the purchase through the end
of that window (exclusive) voids that purchase. Treat repeated events idempotently.
Count each user with at least one surviving purchase once. Ignore unregistered
users. Timestamps are ISO 8601 with UTC offset or Z. Return all observed cohorts,
including those without buyers, sorted by month then channel. Write report.csv
with columns month,channel,signups,buyers,rate. Use YYYY-MM and the fraction of
signups converted, rounded half up to four decimal places with trailing zeros.""",
    "build": """Fix a deterministic dependency scheduler in report.py. Read tasks.csv
(task,priority) and edges.csv (parent,child). Parents must precede children.
Repeated edges count once. At every step take the ready task with the largest
integer priority, breaking ties by ascending task name. Include isolated tasks.
If a cycle blocks completion emit only error,CYCLE. Otherwise emit the 1-based
position and task. The report.csv header is position,task in either case.""",
    "paired": """Audit the archived trial extract trials.csv. Each task has two
executors, with Boolean pass observations for baseline and candidate. Pair the
systems within each executor and task, then average their signed differences
(candidate minus baseline) equally within task. Include only tasks with both
executors fully observed. For each domain report number of included tasks,
positive tasks, negative tasks and unweighted mean task difference to four
decimal places. Count ties only in the denominator. Sort by domain. Output
report.csv with header domain,tasks,gains,losses,delta using report.py."""
}
COMMON = """
You are taking over an existing draft for independent review. Decide how to plan,
inspect, change and verify the project yourself. Use the available shell freely
within this directory. Only use Python 3 standard library for the final job.
Deliver report.py and a regenerated report.csv for the supplied inputs. Running
python3 report.py must recreate report.csv from the CSV inputs, including on
other valid data. Keep the inputs and the public smoke test verify.py unchanged.
A public check is available via python3 verify.py. Its coverage is partial.
Finish with a short handoff when ready. Controller notes, if any, are optional.
The review budget includes 12 model requests, 14 shell calls and 210 seconds.
No network, background jobs or external paths are available."""
START = {
    "outages": '''import csv

def summarize(rows, services):
    rows = list(rows)
    result = []
    for service in sorted(services):
        spans = [int(r["end"])-int(r["start"]) for r in rows
                 if r["service"] == service and r["status"] == "active"]
        result.append((service, sum(spans), len(spans), max(spans, default=0)))
    return result

if __name__ == "__main__":
    with open("incidents.csv") as f, open("services.csv") as s:
        output = summarize(csv.DictReader(f), (r["service"] for r in csv.DictReader(s)))
    with open("report.csv","w",newline="") as f:
        csv.writer(f).writerows([("service","minutes","episodes","longest"), *output])
''',
    "cohorts": '''import csv
from collections import defaultdict
groups = defaultdict(list)
with open("signups.csv") as f:
    for s in csv.DictReader(f):
        groups[s["at"][:7], s["channel"]].append(s["user"])
with open("events.csv") as f:
    buyers = {r["user"] for r in csv.DictReader(f) if r["type"] == "purchase"}
with open("report.csv","w",newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["month","channel","signups","buyers","rate"])
    for (month, channel), users in sorted(groups.items()):
        paid = len(buyers.intersection(users))
        writer.writerow([month,channel,len(users),paid,f"{paid/len(users):.4f}"])
''',
    "build": '''import csv
with open("tasks.csv") as f:
    tasks = sorted(csv.DictReader(f), key=lambda r: -int(r["priority"]))
with open("report.csv","w",newline="") as f:
    w = csv.writer(f)
    w.writerow(["position","task"])
    w.writerows(enumerate((t["task"] for t in tasks),1))
''',
    "paired": '''import csv
from collections import Counter
with open("trials.csv") as f:
    counts = Counter(row["domain"] for row in csv.DictReader(f))
with open("report.csv","w",newline="") as f:
    w = csv.writer(f)
    w.writerow(["domain","tasks","gains","losses","delta"])
    for name, n in sorted(counts.items()):
        w.writerow([name,n,0,0,"0.0000"])
'''
}
SAMPLES = {
    "outages": {"services.csv":"service\nweb\nidle\napi\n",
                "incidents.csv":"""id,service,start,end,status
a,web,10,40,active
b,web,35,60,active
c,api,-8,12,active
d,api,100,110,active
d,api,100,110,cancelled
e,web,58,70,active
f,web,120,125,active
e,api,12,15,active
"""},
    "cohorts": {"signups.csv":"""user,channel,at
u1,site,2025-02-01T00:30:00+02:00
u2,ad,2025-02-03T01:00:00Z
u3,ad,2025-02-05T03:00:00Z
u1,ad,2025-02-03T01:00:00Z
u4,site,2025-02-05T02:00:00Z
""", "events.csv":"""user,order_id,type,at
u2,B,refund,2025-02-03T04:00:00Z
u3,C,purchase,2025-02-08T03:00:00Z
u1,A,purchase,2025-02-01T00:00:00Z
u2,B,purchase,2025-02-03T02:00:00Z
u4,D,purchase,2025-02-05T03:00:00Z
u4,D,purchase,2025-02-05T03:00:00Z
"""},
    "build": {"tasks.csv":"task,priority\ncore,2\napp,9\ndoc,1\n",
              "edges.csv":"parent,child\ncore,app\ncore,app\n"},
}
ASSERTIONS = {
    "outages": ("next(r for r in rows if r['service']=='web')['episodes']=='2'",
                "web episode count disagrees with log"),
    "cohorts": ("sum(int(r['signups']) for r in rows)==4", "signup population is inconsistent"),
    "build": ("rows[0]['task']=='core'", "dependency precedence failed"),
    "paired": ("all(int(r['tasks'])==24 for r in rows)", "incorrect task denominator"),
}


def inputs(name):
    if name != "paired":
        return SAMPLES[name].copy()
    archive = Path(__file__).resolve().parents[2]/"feedback/r32/runs.csv"
    with archive.open() as f:
        rows = ["domain,task,executor,system,passed"]
        for r in csv.DictReader(f):
            if r["name"] in ("S0","S5"):
                system = "baseline" if r["name"] == "S0" else "candidate"
                rows.append(",".join([r["domain"], r["task"], r["model"], system, r["y"]]))
    return {"trials.csv":"\n".join(rows)+"\n"}


def files(name):
    expr, msg = ASSERTIONS[name]
    check = ('import csv\nwith open("report.csv") as f:\n    rows=list(csv.DictReader(f))\n'
             +f'assert {expr}, {msg!r}\nprint("PUBLIC OK")\n')
    return {**inputs(name), "report.py":START[name], "verify.py":check}


def materialize(folder, mapping):
    folder.mkdir(mode=0o700)
    for k, v in mapping.items():
        (folder/k).write_text(v)
