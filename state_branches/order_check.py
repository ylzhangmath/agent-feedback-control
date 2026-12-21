"""Additional menu sensitivity study on the SAME pre-intervention snapshots."""
from pathlib import Path
import time,random,tempfile,argparse,itertools,math
from analyze import load,save,calc,contrasts,describe,mean
from experiment import branch
from lab import BITS,OUT,MASKS,pack,sha,prompt,TITLES
from policy import Policy,Local

def rotate(offset):
    def render(cp,signals,visibility,first=None,receipt=None):
        text,choices=prompt(cp,signals,visibility,first,receipt)
        header=text.rsplit("\n",len(choices))[0]
        i=offset if first is None else len(choices)-1
        order=choices[i:]+choices[:i]
        return header+"\n"+"\n".join(f"{chr(65+j)}. {TITLES[a]}" for j,a in enumerate(order)),order
    return render

def run(folder,model=None):
    start=time.monotonic()
    jobs=[(r["snapshot"]["service"],r["scene"],r["id"],r["snapshot"]) for r in load(folder/"checkpoints.jsonl")]
    d=folder/"order"
    d.mkdir(exist_ok=True)
    policy=Policy(d,Local(model) if model else None)
    summary=[]
    for b,offset in [(2,0),(2,3),(1,0),(1,1),(1,2),(1,3),(1,4)]:
        source=load(folder/f"branches_{b}.jsonl")
        original={(r["snapshot"],r["mask"]):r for r in source}
        if not offset:
            cache={r['id']:r for r in load(folder/"policy.jsonl")}
            rows=[calc(r,cache) for r in source]
        else:
            choices=list(itertools.product(jobs,MASKS))
            random.Random(3823+b).shuffle(choices)
            records=[]
            with tempfile.TemporaryDirectory() as tmp:
                for i,(job,m) in enumerate(choices):
                    r=branch(Path(tmp),policy,job,m,b,render=rotate(offset))
                    old=original[r["snapshot"],m]
                    assert {(z["actions"],z["final"],z["ok"]) for z in r["paths"]}=={(z["actions"],z["final"],z["ok"]) for z in old["paths"]}
                    records.append(r)
                    if i%128==127:
                        print(b,offset,i+1,"elapsed",round(time.monotonic()-start,1),flush=True)
            rows=[calc(r,policy.cache) for r in records]
            body="".join(pack(r)+"\n" for r in records)
            dest=d/f"b{b}_shift{offset}.jsonl"
            if model:dest.write_text(body)
            else:assert body==dest.read_text()
        for v in describe(contrasts(rows)):
            if v["group"]!="target":continue
            summary.append(dict(budget=b,shift=offset,bit=v["bit"],delta=v["delta"],
                    positive=v["positive"],hidden=v["hidden"],visible=v["visible"],
                    test_or_finish=mean(z['first_T']+z['first_F'] for z in rows),
                    silent=mean(z['p_pass'] for z in rows if z["visible"]=='-'),
                    full=mean(z['p_pass'] for z in rows if z["visible"]==BITS)))
    if model:
        save(d/"sensitivity.csv",summary)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"sensitivity.csv"
            save(out,summary)
            assert (d/"sensitivity.csv").read_bytes()==out.read_bytes()
    print("Checked all orders",len(policy.used),"additional distinct model inputs")
    for b,bit in itertools.product((2,1),BITS):
        print("budget",b,bit,mean(x["delta"] for x in summary if x['bit']==bit and x['budget']==b))

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--model",type=Path)
    ap.add_argument("--folder",type=Path,default=OUT)
    args=ap.parse_args()
    run(args.folder,args.model)
