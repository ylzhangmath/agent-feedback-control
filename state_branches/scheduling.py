"""Compare real diagnostic branches with free continuation and frequency-matched controls."""
from pathlib import Path
import sys,math
from analyze import load,mean,save,calc
from lab import OUT,BITS,CASES,SCENES
from policy import probabilities

def evaluate(folder,temperature):
    cache={r['id']:r for r in load(folder/"policy.jsonl")}
    rows=[]
    for r in load(folder/"branches_2.jsonl"):
        if r["mask"]!='-':continue
        baseline=calc(r,cache,temperature)
        forced=[p for p in r["paths"] if p["actions"][0]=="T"]
        assert len({z['decision2'] for z in forced})==1
        score=cache[forced[0]['decision2']]
        dist=dict(zip(score['choices'],probabilities(score['logits'],temperature)))
        assert set(dist)=={p["actions"][1] for p in forced}
        target=sum(p["ok"]*dist[p["actions"][1]] for p in forced)
        if temperature==.7:
            assert math.isclose(target,sum(p["ok"]*p["prob"] for p in forced)/sum(p["prob"] for p in forced),abs_tol=1e-10)
        rows.append(dict(name=r['service'],scene=r['scene'],digest=r['snapshot'],
                        **{k:int(r["signals"][k]) for k in BITS},free=baseline["p_pass"],
                        force=target,gain=target-baseline["p_pass"],self_test=baseline['first_T'],
                        observation=forced[0]['diagnostic']))
    assert len(rows)==48
    return rows

def schedule(rows):
    summary=[]
    by_name=[]
    for signal in BITS:
        single=[]
        for name in CASES:
            tasks=[r for r in rows if r['name']==name]
            assert len(tasks)==8
            q=mean(r[signal] for r in tasks)
            free=mean(r['free'] for r in tasks)
            always=mean(r['force'] for r in tasks)
            guided=mean(r['force'] if r[signal] else r["free"] for r in tasks)
            random=(1-q)*free+q*always
            random_diag=mean(q+(1-q)*r['self_test'] for r in tasks)
            guided_diag=mean(1 if r[signal] else r['self_test'] for r in tasks)
            assert math.isclose(random_diag,guided_diag,abs_tol=1e-10)
            row=dict(signal=signal,rate=q,free=free,always=always,random=random,guided=guided,
                     vs_random=guided-random,vs_free=guided-free,vs_always=guided-always,
                     actual_diag_rate=guided_diag,free_diag_rate=mean(r["self_test"] for r in tasks))
            single.append(row)
            by_name.append(dict(service=name,**row))
        summary.append(dict(signal=signal,**{k:mean(z[k] for z in single) for k in single[0] if k!="signal"},
                        min_vs_random=min(z['vs_random'] for z in single),
                        max_vs_random=max(z['vs_random'] for z in single),
                        positive_vs_random=sum(z['vs_random']>1e-9 for z in single),
                        positive_vs_free=sum(z['vs_free']>1e-9 for z in single)))
    return summary,by_name

def run(folder=OUT):
    sensitivity=[]
    for t in (.4,.7,1.):
        rows=evaluate(folder,t)
        summary,by_name=schedule(rows)
        sensitivity.extend(dict(temperature=t,**z) for z in summary)
        if t==.7:
            save(folder/"diagnostic_paths.csv",rows)
            save(folder/"diagnostic_effects.csv",summary)
            save(folder/"diagnostic_by_service.csv",by_name)
            for row in summary:
                print(row)
    save(folder/"diagnostic_temperature.csv",sensitivity)

if __name__=="__main__":
    run(Path(sys.argv[1]) if len(sys.argv)>1 else OUT)
