"""Fold by problem ID. Estimate out-of-task predictive value with a fixed model."""
from collections import Counter, defaultdict
from statistics import mean,median
import csv, hashlib, json, math, random
from extract import HERE, DATA, dump, STEPS, COLS

OUT=HERE/"results"
MODELS={"M0":(), "M1":COLS[:2], "M2":COLS[:4], "M3":COLS}
ARMS=("none","random","delphi","hybrid_rerank_expand")

def key(r):
    return r['source'], r['task'], r['arm'],r['repeat']

def read(path):
    with open(path,newline='') as f:
        return list(csv.DictReader(f))

def split(task):
    return int(hashlib.sha256(task.encode()).hexdigest(),16)%5

def group(rows,col):
    out=defaultdict(list)
    for r in rows:
        out[r[col]].append(r)
    return out

def solve(a,b):
    mat=[x[:]+[y] for x,y in zip(a,b)]
    for j in range(len(mat)):
        i=max(range(j,len(mat)),key=lambda i:abs(mat[i][j]))
        mat[j],mat[i]=mat[i],mat[j]
        d=mat[j][j]
        assert abs(d)>1e-14
        mat[j]=[x/d for x in mat[j]]
        for i,row in enumerate(mat):
            if i!=j:
                mat[i]=[x-row[j]*y for x,y in zip(row,mat[j])]
    return [r[-1] for r in mat]

def prob(xs,w):
    z=sum(a*b for a,b in zip(xs,w))
    return 1/(1+math.exp(-max(-35,min(35,z))))

def fit(train,cols,penalty=4.):
    # Fixed ridge logistic regression, unpenalized intercept, unit weight per run.
    table=Counter(((1,)+tuple(r[c] for c in cols),r["y"]) for r in train)
    n=len(cols)+1
    w=[0.]*n
    for _ in range(50):
        h=[[0.]*n for _ in range(n)]
        g=[0.]*n
        for (xs,y),count in table.items():
            p=prob(xs,w)
            for i,x in enumerate(xs):
                g[i]+=count*x*(p-y)
                for j,v in enumerate(xs):
                    h[i][j]+=count*x*v*p*(1-p)
        for i in range(1,n):
            h[i][i]+=penalty
            g[i]+=penalty*w[i]
        step=solve(h,g)
        w=[v-s for v,s in zip(w,step)]
        if max(map(abs,step))<1e-9:
            return w
    raise ValueError("solver did not converge")

def interval(values):
    rng=random.Random(4027)
    vals=list(values)
    n=len(vals)
    # Conditional on the fitted out-of-fold predictions. Does not refit models.
    boots=sorted(sum(rng.choices(vals,k=n))/n for _ in range(4000))
    return tuple(round(a,6) for a in (mean(vals),boots[99],boots[3899]))

def cv(rows,models=MODELS):
    out=[]
    for fold in range(5):
        train=[r for r in rows if split(r["task"])!=fold]
        test=[r for r in rows if split(r["task"])==fold]
        if not test:
            continue
        assert not ({r["task"] for r in train}&{r["task"] for r in test})
        pars={m:fit(train,cols) for m,cols in models.items()}
        for r in test:
            out.append({**r,"fold":fold,**{m:prob((1,)+tuple(r[c] for c in cols),pars[m]) for m,cols in models.items()}})
    return out

def losses(pred,model):
    return {t:mean((r[model]-r["y"])**2 for r in runs) for t,runs in group(pred,'task').items()}

def compare(pred,a,b):
    la,lb=losses(pred,a),losses(pred,b)
    return interval(la[t]-lb[t] for t in la)

def arm_table(grades,first):
    pairs=defaultdict(dict)
    for r in grades:
        if r['source']=='delphi' and r['arm'] in ARMS:
            pairs[r['task']][r['arm'],int(r['repeat'])]=r['verdict']=='resolved'
    assert len(pairs)==62 and all(len(p)==8 for p in pairs.values())
    second=3-first
    train={a:mean(p[a,first] for p in pairs.values()) for a in ARMS}
    chosen=[a for a in ARMS if train[a]==max(train.values())]
    detail=[]
    for task,p in sorted(pairs.items()):
        best=max(p[a,first] for a in ARMS)
        arms=[a for a in ARMS if p[a,first]==best]
        detail.append(dict(task=task,choose_from=first,test_repeat=second,
                     candidates="|".join(arms),apparent=int(best),
                     selected=mean(p[a,second] for a in arms),none=int(p["none",second]),
                     fixed=mean(p[a,second] for a in chosen),
                     **{a+"_result":int(p[a,second]) for a in ARMS}))
    d=dict(choose_from=first,static="|".join(chosen),n=len(detail),
           **{c:round(mean(r[c] for r in detail),6) for c in ["apparent","selected","none","fixed"]})
    for comp in ("none","fixed"):
        delta,lo,hi=interval(r['selected']-r[comp] for r in detail)
        d.update({f'delta_{comp}':delta,f'lo_{comp}':lo,f'hi_{comp}':hi})
    return d,detail

def load():
    grades=read(DATA/"outcomes.csv")
    g={key(r):r for r in grades}
    merged=[]
    for row in read(DATA/"checkpoints.csv"):
        label=g[key(row)]
        assert int(label['observed_pairs'])>=int(row["k"])
        merged.append({**{k:int(v) if k in (*COLS,"k") else v for k,v in row.items()},
                  "y":int(label['verdict']=="resolved"),
                  "clean":int(label["ambiguous"]=="0" and label["verdict"] in ("resolved","unresolved"))})
    return grades,merged

def main():
    OUT.mkdir(exist_ok=True)
    grades,allrows=load()
    overview=[]
    for source,items in group(grades,"source").items():
        ns=[int(r["observed_pairs"]) for r in items]
        overview.append(dict(source=source,runs=len(items),tasks=len(group(items,"task")),
                             passes=sum(r["verdict"]=="resolved" for r in items),
                             min_pairs=min(ns),median_pairs=median(ns),max_pairs=max(ns)))
    dump(OUT/"cohorts.csv",overview)
    scores,paired,allpred=[],[],[]
    for src,checkpoints in STEPS.items():
        for k in checkpoints:
            for clean in ([False,True] if src=='delphi' else [False]):
                rows=[r for r in allrows if r["source"]==src and r["k"]==k and (not clean or r["clean"])]
                nr=len(group(rows,"task"))
                d=dict(source=src,k=k,subset="clean" if clean else "all",tasks=nr,
                       runs=len(rows),passes=sum(r["y"] for r in rows))
                if nr<20:
                    scores.append({**d,**{m:"" for m in MODELS}})
                    continue
                pred=cv(rows)
                if not clean:
                    allpred.extend(pred)
                scores.append({**d,**{m:round(mean(losses(pred,m).values()),6) for m in MODELS}})
                for a,b in [('M2','M1'),('M1','M0'),('M2','M0'),('M3','M0'),('M3','M2')]:
                    delta,lo,hi=compare(pred,a,b)
                    paired.append({**d,'contrast':a+'-'+b,'delta':delta,'lo':lo,'hi':hi})
    dump(OUT/"scores.csv",scores)
    dump(OUT/"contrasts.csv",paired)
    dump(OUT/"predictions.csv",allpred)
    arms=[]
    bytask=[]
    for first in [1,2]:
        d,rs=arm_table(grades,first)
        arms.append(d)
        bytask.extend(rs)
    dump(OUT/"context_policy.csv",arms)
    dump(OUT/"context_by_task.csv",bytask)
    print("OOF Brier (lower is better)")
    for d in scores:
        print(*d.values())
    for d in arms:
        print(d)

if __name__=="__main__":
    main()
