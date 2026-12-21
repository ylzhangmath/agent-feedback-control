"""Exact finite-horizon policy audit. No inference packages needed."""
from collections import defaultdict,Counter
import csv,itertools,json,math,statistics,sys
from pathlib import Path
from lab import CASES, MASKS, BITS, SCENES, OUT, ORDERS,sha,pack
from policy import probabilities

def load(path):
    with open(path) as f:
        return [json.loads(l) for l in f]

def save(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k:round(v,10) if isinstance(v,float) else v for k,v in r.items()})

def mask(s):
    return "".join(b for b in BITS if b in s) or "-"

def mean(xs):
    return statistics.mean(list(xs))

def calc(r,cache,temp=.7):
    """Reintegrate the action tree, optionally at a different temperature."""
    def dist(i):
        item=cache[i]
        return dict(zip(item['choices'],probabilities(item['logits'],temp)))
    d=dist(r["first"])
    metrics=defaultdict(float)
    first_cost=cache[r["first"]]["tokens"]
    for z in r["paths"]:
        a=z['actions']
        prob=d[a[0]]
        if z['decision2']:
            prob*=dist(z['decision2'])[a[1]]
        if temp==.7:
            assert math.isclose(prob,z["prob"],rel_tol=1e-10,abs_tol=1e-12)
        n=first_cost+(cache[z['decision2']]['tokens'] if z['decision2'] else 0)
        metrics['mass']+=prob
        metrics["p_pass"]+=prob*z['ok']
        metrics["writes"]+=prob*z["edits"]
        metrics["p_write"]+=prob*(z["edits"]>0)
        metrics["decisions"]+=prob*len(a)
        metrics["input_tokens"]+=prob*n
    assert math.isclose(metrics.pop("mass"),1,abs_tol=1e-10)
    return dict(service=r["service"],scene=r['scene'],snapshot=r["snapshot"],budget=r["budget"],
                visible=r["mask"],**metrics,**{"first_"+a:d.get(a,0) for a in "IEDTF"},
                sampled=r['sampled']['actions'],sample_pass=r["sampled"]["ok"],initial_tokens=first_cost)

def contrasts(rows):
    level={}
    for r in rows:
        k=r["service"],r["scene"],r["visible"]
        assert k not in level
        level[k]=r
    out=[]
    for name,s,b in itertools.product(CASES,SCENES,BITS):
        for m in MASKS:
            if b in m:continue
            x,y=level[name,s,m],level[name,s,mask(m+b)]
            assert (x["snapshot"],x["initial_tokens"])==(y["snapshot"],y["initial_tokens"])
            out.append(dict(service=name,scene=s,bit=b,other=m,p_hidden=x["p_pass"],p_visible=y["p_pass"],
                          delta=y["p_pass"]-x["p_pass"],action_delta=y["first_"+b]-x["first_"+b],
                          write_delta=y["writes"]-x["writes"],tokens_delta=y["input_tokens"]-x["input_tokens"]))
    return out

def describe(pairs):
    results=[]
    groups={"target":None,"overall":SCENES,"clean":("clean",),"refactor":("refactor",),"two":("IE","ID","ED")}
    for b in BITS:
        for group,scenes in groups.items():
            chosen=[r for r in pairs if r["bit"]==b and r["scene"] in (scenes or (b,))]
            ds=[mean(x["delta"] for x in chosen if x["service"]==name) for name in CASES]
            results.append(dict(bit=b,group=group,hidden=mean(r["p_hidden"] for r in chosen),
                                visible=mean(r["p_visible"] for r in chosen),
                                delta=mean(ds),minimum=min(ds),maximum=max(ds),
                                positive=sum(x>1e-9 for x in ds),negative=sum(x<-1e-9 for x in ds),
                                only_bit_vs_none=mean(r["delta"] for r in chosen if r["other"]=="-"),
                                all_vs_remove_bit=mean(r["delta"] for r in chosen if len(r["other"])==2),
                                first_action_delta=mean(r["action_delta"] for r in chosen),
                                write_delta=mean(r["write_delta"] for r in chosen),
                                token_delta=mean(r["tokens_delta"] for r in chosen)))
    return results

def analyze(folder=OUT):
    cache={r['id']:r for r in load(folder/"policy.jsonl")}
    snapshots=load(folder/"checkpoints.jsonl")
    assert len(snapshots)==len({s["id"] for s in snapshots})==48
    assert all(sha(pack(s["snapshot"]))==s['id'] for s in snapshots)
    table,service,mm,raw,sensitivity,targets=[],[],[],[],[],[]
    for b in [2,1]:
        branches=load(folder/f"branches_{b}.jsonl")
        assert len(branches)==384
        assert Counter(r["snapshot"] for r in branches)=={r["id"]:8 for r in snapshots}
        rows=[calc(r,cache) for r in branches]
        pairs=contrasts(rows)
        stats=describe(pairs)
        raw.extend(rows)
        table.extend(dict(budget=b,**r) for r in stats)
        mm.extend(dict(budget=b,**r) for r in pairs)
        print("Budget",b,"input cache",len(cache),"paths",sum(len(r["paths"]) for r in branches))
        for r in stats:
            if r["group"]=="target":
                print("target",r["bit"],*(f"{k}={r[k]:.5f}" for k in ("hidden","visible","delta","minimum","maximum","first_action_delta","only_bit_vs_none")))
        for name,bit in itertools.product(CASES,BITS):
            subset=[r for r in pairs if r["bit"]==r["scene"]==bit and r["service"]==name]
            service.append(dict(budget=b,service=name,bit=bit,tool_order=ORDERS[name],
                                hidden=mean(r["p_hidden"] for r in subset),visible=mean(r["p_visible"] for r in subset),
                                delta=mean(r["delta"] for r in subset),first_delta=mean(r["action_delta"] for r in subset)))
        for scene in ["overall",*SCENES]:
            for m in MASKS:
                chosen=[r for r in rows if (scene=="overall" or scene==r["scene"]) and m==r["visible"]]
                targets.append(dict(budget=b,scene=scene,mask=m,n=len(chosen),
                     **{f:mean(r[f] for r in chosen) for f in ["p_pass","writes","p_write","decisions","input_tokens","sample_pass"]}))
        for t in [.4,.7,1.0]:
            contrast=describe(contrasts([calc(r,cache,t) for r in branches]))
            for r in contrast:
                if r["group"]=="target":
                    sensitivity.append(dict(budget=b,temperature=t,**r))
    save(folder/"effects.csv",table)
    save(folder/"pairs.csv",mm)
    save(folder/"per_service.csv",service)
    save(folder/"branches.csv",raw)
    save(folder/"by_mask.csv",targets)
    save(folder/"temperature.csv",sensitivity)
    for row in targets:
        if row["mask"] in ("-","IED") and row["scene"] in ("overall","clean","refactor"):
            print(row)
    return raw,table

if __name__=="__main__":
    analyze(Path(sys.argv[1]) if len(sys.argv)>1 else OUT)
