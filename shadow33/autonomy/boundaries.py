"""Post-pilot diagnostic controls only. No inference, trial scoring or outcome changes."""
import json
from pathlib import Path
import tempfile

from cases import materialize
from control import snapshot
from run import Trial, us
from transport import require


def trace(commands):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()/"toy"
        sample = {"input.csv":"id\n1\n", "report.py":"", "report.csv":"id\n1\n",
                  "verify.py":"print('PUBLIC OK')\n"}
        materialize(work,sample)
        initial = snapshot(work,sample)
        trial=Trial(work,"D",us(),initial,None)
        trial.status = "unconfirmed"  # No prior evidence in this toy.
        error=None
        for i,cmd in enumerate(commands):
            trial.calls.append(None)
            trial.pending=[str(i)]
            try:
                trial.tool(dict(id=str(i),command=cmd))
            except ValueError as exc:
                if str(exc)!="protected inputs changed":
                    raise
                error=str(exc)
                break
        return dict(guard=error,completed=len(trial.tools),
                    receipts=[dict(exit=t["rc"],kind=t["kind"],state=t["state"],note=t["note"])
                              for t in trial.tools],
                    final_identical=snapshot(work,sample)==initial)


def controls():
    mutate="cp input.csv backup && printf 'id\\n2\\n' > input.csv"
    restore="mv backup input.csv"
    cases={"direct":trace(["python3 verify.py"]),
           "compound":trace(["python3 verify.py && true"]),
           "one_tool":trace([mutate+" && "+restore]),
           "two_tools":trace([mutate,restore])}
    require(cases["direct"]["receipts"][0]["state"]=="checked"
            and cases["compound"]["receipts"][0]["state"]=="unconfirmed"
            and cases["one_tool"]["final_identical"] and not cases["one_tool"]["guard"]
            and cases["two_tools"]["guard"]=="protected inputs changed", "diagnostic drift")
    return cases


if __name__=="__main__":
    results = controls()
    target = Path(__file__).with_name("pilot")/"boundaries.json"
    if target.exists():
        require(json.loads(target.read_text()) == results, "diagnostic archive drift")
    print(json.dumps(results,indent=2))
