"""Explore write target identity. Run with raw JSONL only to rebuild a flag."""
import argparse,hashlib,json
from itertools import combinations
from pathlib import Path
from evaluate import load,group,cv,compare,losses,mean,MODELS,read,dump,OUT
from extract import COLS, GEMINI_SHA, DATA

def rebuild(path):
    rows=[]
    with open(path,"rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==GEMINI_SHA
    with open(path) as f:
        for line in f:
            r=json.loads(line)
            task=r["instance_id"]
            project=task.split('__')[1].rsplit('-',1)[0]
            count=0
            positions=[]
            pending={}
            for m in r["messages"]:
                if m["role"]=="assistant":
                    for call in m.get("tool_calls") or []:
                        assert call["id"] not in pending
                        pending[call["id"]]=call["function"]
                if m['role']!='tool':
                    continue
                a=pending.pop(m["tool_call_id"])
                if a["name"]=="finish":
                    break
                count+=1
                p=a['arguments']
                if a["name"]=="file_editor" and p.get("command") in ("insert","str_replace"):
                    if str(p.get('path')).startswith('/workspace/'+project+'/'):
                        positions.append(count)
                if count==20:
                    break
            assert count==20
            rows.append(dict(task=task,repeat=r["sample"],repo_edit=int(bool(positions)),
                             positions="|".join(map(str,positions))))
    dump(DATA/"repo_edit.csv",rows)

def same(x,y,fields):
    return all(x[f]==y[f] for f in fields)

def run():
    rows=[r for r in load()[1] if r["source"]=="openhands" and r["k"]==20]
    flags={(r["task"],r["repeat"]):r for r in read(DATA/"repo_edit.csv")}
    for r in rows:
        r["repo_edit"]=int(flags[r["task"],r["repeat"]]["repo_edit"])
    pairs=[(x,y) for rs in group(rows,"task").values() for x,y in combinations(rs,2)]
    models={**MODELS,'M4':(*COLS,'repo_edit')}
    counts=[]
    for m,fields in models.items():
        pool=[(x,y) for x,y in pairs if same(x,y,fields)]
        counts.append(dict(model=m,pairs=len(pairs),same_state=len(pool),
                           different_outcome=sum(x["y"]!=y["y"] for x,y in pool)))
    dump(OUT/"pairs.csv",counts)
    examples=[]
    for x,y in pairs:
        if same(x,y,COLS) and x["y"]!=y["y"]:
            examples.append(dict(task=x["task"],sample_a=x["repeat"],sample_b=y["repeat"],
                      m3="|".join(str(x[c]) for c in COLS),success_a=x['y'],success_b=y['y'],
                      repo_edit_a=x['repo_edit'],repo_edit_b=y['repo_edit'],
                      edit_steps_a=flags[x['task'],x['repeat']]['positions'],
                      edit_steps_b=flags[y['task'],y['repeat']]['positions']))
    dump(OUT/"case_pairs.csv",examples)
    flagged={e['task'] for e in examples}
    reduced=[r for r in rows if r['task'] not in flagged]
    pred=cv(reduced,models)
    dump(OUT/"exploratory_predictions.csv",pred)
    d,lo,hi=compare(pred,'M4','M3')
    s=dict(tasks=len(group(pred,'task')),runs=len(pred),
           m3=round(mean(losses(pred,"M3").values()),6),
           m4=round(mean(losses(pred,"M4").values()),6),delta=d,lo=lo,hi=hi)
    dump(OUT/"exploratory.csv",[s])
    print(s)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument("--rebuild",type=Path)
    args=p.parse_args()
    if args.rebuild:
        rebuild(args.rebuild)
    run()
