"""Read fixed public snapshots without checking out or executing agent commands."""
from pathlib import Path
from collections import Counter, deque
import argparse, ast, csv, hashlib, json, re, subprocess

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
DELPHI = "3f430342a2e24111f9573e70d2e4fcdec5aa406a"
GEMINI = "b5515d1dce40036633293b70477f0633b24593f7"
GEMINI_SHA = "317294e33d133eca7dbc6cb701a8952191c865f49c1a46c88d06cca61e54c918"
INDEX_SHA = "a2a6c09b6e07731a27527bfc49e8476c18030dc746de36add06d0d8d203f97e9"
STEPS = {"delphi": (3,5), "openhands": (5,10,20,30,40,60)}
WRITE = re.compile(r"""(\b(?:write_text|write_bytes|write|writelines)\s*\(|\bopen\([^\n]*?,\s*['"][wax]|\bsed\s+[^\n]*?-[a-zA-Z]*i\b|\b(?:apply_patch|patch\s+-p\d|perl\s+-\w*i\w*)\b|(?:^|\s)>{1,2}\s*[\w./-]+\.(?:py|js|rst|cfg|html|txt|toml|json|css|md)\b)""",re.I)
CHECK = re.compile(r"""(?:\b(?:pytest|py\.test|unittest|runtests\.py|nosetests|tox|npm\s+test)\b|\b(?:python[\d.]*|bash|sh)\s+[^;&|\n]*?(?:test\w*|repro\w*|check\w*|verify\w*)\.(?:py|sh)\b|\bpython[\d.]*\s+(?:-c\b|-[\t ]*<<)[\s\S]*?\b(?:assert|assertEqual|assertRaises)\b)""",re.I)
COLS = ("wrote","checked","post_check","post_ok","recent_error","repeat4","multi_write")

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def dump(path, rows):
    with open(path,"w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

def classify(tool,args,rc):
    cmd = str(args.get("command",""))
    if tool == "file_editor":
        write=cmd in {"create","str_replace","insert","undo_edit","write"}
        check=False
    elif tool in {"terminal","bash"}:
        # Drop patch export commands. A mixed command is conservatively a write
        # and cannot certify an observation strictly after itself.
        clean=re.sub(r"\bgit diff[^;&|\n]*?>\s*\S+","",cmd)
        write=bool(WRITE.search(clean))
        check=bool(CHECK.search(clean)) and not write
    else:
        write=check=False
    key=digest(json.dumps([tool,args],sort_keys=True).encode())
    return int(write),int(check),rc,key

class State:
    """No raw observations or outcome labels stored in the online estimator."""
    def __init__(self):
        self.n=self.w=self.c=self.post=self.ok=0
        self.tail=deque(maxlen=4)

    def observe(self, event):
        w,c,rc,key=event
        self.n+=1
        self.tail.append((key, rc is not None and rc!=0))
        if w:
            self.w=min(2,self.w+1)
            self.post=self.ok=0
        if c:
            self.c=1
            if self.w:
                self.post=1
                self.ok=int(rc==0)

    def snapshot(self):
        vals=(self.w>0,self.c,self.post,self.ok,any(err for _,err in self.tail),
              len({key for key,_ in self.tail})<len(self.tail),self.w>=2)
        return dict(zip(COLS,map(int,vals)))

def oh_events(msgs,counts):
    pending={}
    for m in msgs:
        if m["role"]=="assistant":
            for call in m.get("tool_calls") or []:
                pending[call["id"]]=call["function"]
        if m["role"]!="tool":
            continue
        call=pending.pop(m["tool_call_id"])
        name=call["name"]
        counts["tools"][name]+=1
        if name=="finish":
            if pending:
                counts["warnings"]["unpaired_tool_calls"]+=len(pending)
            break
        args=call["arguments"]
        if isinstance(args,str):
            args=json.loads(args)
        # OpenHands serializes the observation as a Python dictionary literal.
        # No eval, and no reading shell output as commands.
        o=m["content"]
        if isinstance(o,str):
            try:
                o=ast.literal_eval(o)
            except (SyntaxError,ValueError):
                try:
                    o=json.loads(o)
                except ValueError:
                    counts["warnings"]["unreadable_observation"]+=1
                    o={}
        if not isinstance(o,dict):
            counts["warnings"]["unknown_observation"]+=1
            o={}
        rc=o.get("exit_code")
        if o.get("is_error") and rc is None:
            rc=1
        if isinstance(rc,str) and rc.lstrip('-').isdigit():
            rc=int(rc)
        if name=="terminal" and rc is None:
            counts["warnings"]["terminal_unknown_rc"]+=1
        yield classify(name,args,rc)

def mini_events(msgs,counts):
    for m,reply in zip(msgs,msgs[1:]):
        if m["role"]!="assistant":
            continue
        actions=m.get("extra",{}).get("actions",[])
        if reply["role"]=="exit":
            break
        if len(actions)!=1 or reply["role"]!="user":
            counts["warnings"]["unpaired_or_non_action"]+=1
            continue
        cmd=actions[0]["command"]
        if "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT" in cmd:
            break
        rc=re.search(r"<returncode>(-?\d+)</returncode>",reply["content"])
        if not rc:
            counts["warnings"]["bash_unknown_rc"]+=1
        counts["tools"]["bash"]+=1
        yield classify("bash",{"command":cmd},int(rc[1]) if rc else None)

def traces(delphi,oh):
    def gitblob(path):
        return subprocess.check_output(["git","-C",str(delphi),"show",DELPHI+":"+path])
    raw=gitblob("trajectories.jsonl")
    assert digest(raw)==INDEX_SHA
    index=[json.loads(line) for line in raw.splitlines()]
    # A single git batch process avoids one process per trace.
    p=subprocess.Popen(["git","-C",str(delphi),"cat-file","--batch"],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        for r in index:
            path=r['trajectory_path']
            assert re.fullmatch(r'pilot/runs/[a-z0-9_-]+/[\w.-]+/[\w.-]+\.traj\.json',path)
            p.stdin.write((DELPHI+":"+path+"\n").encode())
            p.stdin.flush()
            oid,kind,size=p.stdout.readline().split()
            assert kind==b"blob"
            obj=json.loads(p.stdout.read(int(size)))
            assert p.stdout.read(1)==b"\n" and obj["instance_id"]==r["instance_id"]
            yield "delphi",r["instance_id"],r["condition"],r["repeat"],r["verdict"],int(r["ambiguous_failure"]),obj["messages"]
    finally:
        p.stdin.close()
        p.stdout.close()
        p.wait()
    with open(oh,"rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==GEMINI_SHA, "OpenHands checksum mismatch"
    with open(oh,"rb") as f:
        for line in f:
            r=json.loads(line)
            assert type(r["resolved"]) is bool
            yield "openhands",r["instance_id"],"default",r["sample"],"resolved" if r["resolved"] else "unresolved",0,r["messages"]

def main(delphi, oh):
    data={s:{"warnings":Counter(),"tools":Counter()} for s in STEPS}
    checkpoints=[]
    grades=[]
    for source,task,arm,rep,grade,ambig,msgs in traces(delphi,oh):
        state=State()
        fn=mini_events if source=="delphi" else oh_events
        key=dict(source=source,task=task,arm=arm,repeat=rep)
        for event in fn(msgs,data[source]):
            state.observe(event)
            if state.n in STEPS[source]:
                checkpoints.append(dict(**key,k=state.n,**state.snapshot()))
        grades.append(dict(**key,verdict=grade,ambiguous=ambig,observed_pairs=state.n))
    assert Counter(g['source'] for g in grades)=={"delphi":620,"openhands":296}
    assert len({tuple(list(g.values())[:4]) for g in grades})==916
    DATA.mkdir(exist_ok=True)
    dump(DATA/"checkpoints.csv",checkpoints)
    dump(DATA/"outcomes.csv",grades)
    (DATA/"audit.json").write_text(json.dumps(data,indent=2,sort_keys=True)+"\n")
    print("runs",len(grades),"prefixes",len(checkpoints),data)

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("delphi",type=Path,help="path to Delphi .git checkout")
    ap.add_argument("oh",type=Path,help="OpenHands data.jsonl")
    args=ap.parse_args()
    main(args.delphi,args.oh)
