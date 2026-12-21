"""Post-hoc controlled intervention. Keep the original policy for step two."""
from pathlib import Path
import math,sys
from analyze import load,mean,save,calc
from lab import BITS,CASES,OUT
from policy import probabilities

def run(folder=OUT,shifted=False,output=None):
    cache={z['id']:z for z in load(folder/"policy.jsonl")}
    rows=load(folder/("b2_shift3.jsonl" if shifted else "branches_2.jsonl"))
    output=output or folder
    comparisons=[]
    details=[]
    for bit in BITS:
        cells=[]
        for row in rows:
            if row["mask"]!="-":continue
            val=calc(row,cache)
            paths=[z for z in row['paths'] if z['actions'].startswith(bit)]
            assert len(paths)==3
            second=cache[paths[0]["decision2"]]
            dist=dict(zip(second['choices'],probabilities(second['logits'])))
            def forced(key):
                return sum(dist[p["actions"][1]]*p[key] for p in paths)
            hit=int(row["signals"][bit])
            cells.append(dict(service=row['service'],scene=row['scene'],bit=bit,
                       trigger=hit,free=val['p_pass'],force=forced('ok'),wf=val['writes'],wa=forced('edits')))
        q=mean(z['trigger'] for z in cells)
        for name in CASES:
            sub=[z for z in cells if z['service']==name]
            assert mean(z['trigger'] for z in sub)==q
            def outcome(x,y,rate):
                return mean(z[x]+(z[y]-z[x])*(z['trigger'] if rate is None else rate) for z in sub)
            r=dict(bit=bit,service=name,frequency=q)
            for method,p in [('free',0),('always',1),('random',q),('guided',None)]:
                r[method]=outcome('free','force',p)
                r[method+'_writes']=outcome('wf','wa',p)
            r["vs_random"]=r["guided"]-r["random"]
            r["vs_free"]=r["guided"]-r["free"]
            r["vs_always"]=r["guided"]-r["always"]
            r["on_single"]=next(z['force'] for z in sub if z['scene']==bit)
            details.append(r)
        subset=[z for z in details if z['bit']==bit]
        comparisons.append(dict(bit=bit,**{k:mean(z[k] for z in subset) for k in subset[0] if k not in ('bit','service')},
                       higher_than_random=sum(z['vs_random']>0 for z in subset)))
    save(output/"directed.csv",comparisons)
    save(output/"directed_by_service.csv",details)
    return comparisons
if __name__=="__main__":
    folder=Path(sys.argv[1]) if len(sys.argv)>1 else OUT
    run(folder)
    if (folder/"order/b2_shift3.jsonl").exists():
        run(folder/"order",shifted=True)
