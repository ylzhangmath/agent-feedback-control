"""Preflight fixtures and transport only. No external requests or real model."""
from pathlib import Path
import json
import tempfile

from cases import BRIEFS, LIVE, files, materialize
from control import prompt
from judge import assess, EXPECTED, HEADERS, paired_reference
from run import Trial, prepare, us
from shell import probe, execute
from transport import MODEL, compact, drive, require


class Fixture:
    def __init__(self):
        self.n = 0

    def __call__(self, payload, timeout):
        req = json.loads(payload)
        if self.n:
            require("Optional update" in req["messages"][-2]["content"], "missing feedback")
        self.n += 1
        commands = ["ls -la", "python3 verify.py", "python3 - <<'PY'\nprint(1)\nPY"]
        if self.n <= len(commands):
            call = dict(index=0,id=f"call{self.n}",type="function",
                        function=dict(name="workspace_shell",arguments=json.dumps(dict(command=commands[self.n-1]))))
            delta, finish = dict(role="assistant",tool_calls=[call]),"tool_calls"
        else:
            delta, finish = dict(role="assistant", content="end"), "stop"
        data = dict(model=MODEL, choices=[dict(index=0, delta=delta, finish_reason=finish)],
                    usage=dict(prompt_tokens=120,completion_tokens=6,total_tokens=126))
        return b"data: "+compact(data)+b"\n\ndata: [DONE]\n\n"


def test():
    print(probe())
    for task in BRIEFS:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            start = us()
            evidence, _, initial = prepare(root,task)
            baseline = assess(root/"work",task,True)
            print(task, evidence, baseline["checks"])
            require(not baseline["corrected"] and not baseline["delivered"], "not defective")
            answer = paired_reference() if task=="paired" else EXPECTED[task]
            with tempfile.TemporaryDirectory() as new:
                good = Path(new).resolve()/"work"
                materialize(good,dict(files(task), **{"report.csv":HEADERS[task]+"\n"+answer+"\n"}))
                require(execute(good,"python3 verify.py")[0] == 0, "public check inconsistent")
                require(not assess(good,task,True)["delivered"], "hardcoded artifact passed")
            if task in LIVE:
                trial = Trial(root/"work","D",start,initial,Fixture())
                trial.prompt = prompt(task,"D",evidence)
                rc = drive(root, trial, trial.prompt, debug=True)
                require(rc==0 and not trial.error and len(trial.tools)==3 and len(trial.calls)==4,
                        "failed integration")
                require([t["rc"] for t in trial.tools] == [0,1,0], "unexpected smoke command failure")
    print("offline preflight OK")


if __name__=="__main__":
    test()
