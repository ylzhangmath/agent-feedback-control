"""Stratified task resampling, keeping copies of each task in its assigned fold."""
from models import *
from tables import band
import csv
def resample(g,repeats):
    d=base(g);fold=split(d,'task');y=d['y']
    x,m=build_design(g)
    names=list(m)
    full=groups(g)
    assert set(v['l'] for v in m.values())==set(LEVELS)
    picks={(l,k):np.array([i for i,c in enumerate(m.values()) if c['k']<=k and c['l']<=l])
          for l in LEVELS for k in K}
    # Identical tie-breaking to models.py.
    order=sorted(range(len(names)),key=lambda j:(m[names[j]]['k'],m[names[j]]['n'],names[j]))
    picks={key:np.array([i for i in order if i in set(v)]) for key,v in picks.items()}
    task=d['_task'];w0=weights(d,np.arange(len(y)))
    buckets=[np.unique(task[(fold==f)&(d['_kind']==h)]) for f in range(4) for h in np.unique(d['_kind'])]
    rng=np.random.default_rng(80533)
    data=[];t0=monotonic()
    for b in range(repeats+1):
        gamma=np.ones(1+task.max()) if not b else np.bincount(np.concatenate([rng.choice(t,len(t)) for t in buckets]),minlength=task.max()+1)
        wt=w0*gamma[task];assert abs(wt.sum()-1.)<1.e-6
        def within(ids):
            w=wt[ids].copy()
            h=d['_kind'][ids]
            w/=np.bincount(h,w)[h];return w/w.sum()
        loss=np.zeros((4,len(m)))
        for i,j in combinations(range(4),2):
            tr=np.flatnonzero((fold!=i)&(fold!=j));te=np.flatnonzero((fold==i)|(fold==j))
            q=estimate(x,m,y,tr,within(tr),te)
            for f,v in [(i,j),(j,i)]:
                ix=fold[te]==v;r=te[ix]
                a=np.flatnonzero(fold!=f)
                loss[f]+=within(a)[fold[a]==v]@((q[ix]-y[r,None])**2)
        results=np.zeros(len(picks));deltas=np.zeros(4)
        for i in range(4):
            tr=np.flatnonzero(fold!=i);te=np.flatnonzero(fold==i)
            chosen=[names[ind[loss[i,ind].argmin()]] for ind in picks.values()]
            extra=[l+'.'+k for l in LEVELS for k in ('0','9'+full)]
            subset={key:m[key] for key in chosen+extra}
            pred=estimate(x,subset,y,tr,within(tr),te)
            err=dict(zip(subset,wt[te]@((pred-y[te,None])**2)))
            results+=np.array([err[key] for key in chosen])
            deltas+=np.array([err[l+'.0']-err[l+'.9'+full] for l in LEVELS])
        data.append(np.r_[results-results[-1],deltas,deltas[0]-deltas[3]])
        if b%100==0:print(g,b,round(monotonic()-t0,1),flush=True)
    arr=np.vstack(data)
    labels=[l+'_'+str(k) for l,k in picks]+['D_'+l for l in LEVELS]+['substitution']
    np.savez_compressed(OUT/(g+'_refit.npz'),replicates=arr,names=labels)
    report(g)
def report(g):
    raw=np.load(OUT/(g+'_refit.npz'))
    arr,labels=raw['replicates'],list(raw['names'])
    vals={r['level']+'_'+r['k']:float(r['loss']) for r in csv.DictReader(open(OUT/(g+'_budgets.csv')))
          if r['section']=='all' and r['mode']=='available' and r['reference']=='common'}
    assert max(abs(vals[k]-v) for k,v in zip(labels[:20],arr[0]))<1e-6
    lo,hi=np.quantile(arr[1:],[.025,.975],axis=0)
    a,b=band(arr[0,:20],arr[1:,:20])
    rows=[dict(key=k,point=arr[0,i],low=lo[i],high=hi[i],sim_lo=a[i] if i<20 else '',sim_hi=b[i] if i<20 else '') for i,k in enumerate(labels)]
    write(OUT/(g+'_refit.csv'),rows)
if __name__=='__main__':
    for g in sys.argv[1:]:resample(g,600)
