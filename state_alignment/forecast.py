"""9F. Frozen-prefix features and distinct, later outcomes. No tuning on test episodes."""
from stats9 import *
from collections import Counter
def features(t,limit,h):
    a=h[-1];n=len(h);op=a['move'][0]
    base=[int(t['d']==d) for d in range(4)]+[n,limit,limit-n,a['count'],len(a['passed']),
             int(op=='write'),int(op=='inspect'),int(a['receipt']=='new')]
    g=[a['align'],a['required'],mean([x['align'] for x in h[-4:]]),
       mean([x['required'] for x in h[-4:]])]
    p=[a['conform'],a['valid'],int(a['prepared']),a['ready'],mean([x['conform'] for x in h[-4:]])]
    return [base,g,p]
def active(a):return {(j,a['goal'][j]) for j in a['passed']}
def off(a):return a['move'][0]=='write' and not a['required']
def labels(a,future,end):
    z=future[-1];stable=z['goal']==a['goal']
    gain=int(active(a)<active(z))
    wrong={(j,a['goal'][j]) for j in a['wrong']}
    return dict(gain=gain,success=int(len(end['passed'])==8),
        stall=int(not any(set(x['passed'])-set(x['before']) for x in future)),
        off=None if off(a) else int(any(map(off,future))),
        recovery=int(wrong<=active(z)) if wrong and stable else None,
        stable_gain=gain if stable else None)
def build():
    projects={t['key']:t for t in tasks('live')}
    folds={}
    for d in range(4):
        pool=sorted([k for k,t in projects.items() if t['d']==d],key=lambda k:sha(('fold9',k)))
        folds.update({k:i%4 for i,k in enumerate(pool)})
    for a in loadlines(DATA/'agent.jsonl'):
        t=projects[a['key']];es=a['events'];limit=a['limit']
        for j in range(6,min(limit-5,len(es)),4):
            yield dict(key=t['key'],d=t['d'],fold=folds[t['key']],step=j,X=features(t,limit,es[:j]),
                       y=labels(es[j-1],es[j:j+6],es[-1]))
def readout(x,y,train,rows):
    # z scores and task/family weights fitted strictly inside the training set.
    X=x[train];Y=y[train]
    keys=[r['key'] for r,b in zip(rows,train) if b];d=np.array([r['d'] for r,b in zip(rows,train) if b])
    assert not set(keys)&{r['key'] for r,b in zip(rows,train) if not b}
    counts=Counter(keys);w=np.array([1/counts[k] for k in keys])
    w/=np.bincount(d,w)[d];w/=w.sum()
    m=w@X;s=np.maximum(.1,np.sqrt(w@((X-m)**2)))
    v=np.column_stack([np.ones(len(y)),(x-m)/s]);X=v[train]
    k=X.shape[1];reg=np.diag([.0001]+[.04]*(k-1))
    beta=np.zeros(k)
    for _ in range(30):
        p=1/(1+np.exp(-np.clip(X@beta,-30,30)))
        step=np.linalg.solve(X.T@((w*p*(1-p))[:,None]*X)+reg,X.T@(w*(p-Y))+reg@beta)
        beta-=step
        if max(abs(step))<1e-9:break
    return 1/(1+np.exp(-np.clip(v[~train]@beta,-30,30)))
def test(src):
    out=[];comp=[];oof=[];names=['base','G','P','GP']
    for label in src[0]['y']:
        rows=[r for r in src if r['y'][label]!=None]
        y=np.array([r['y'][label] for r in rows]);tasks=len({r['key'] for r in rows})
        stats=dict(tasks=tasks,pos_tasks=len({r['key'] for r in rows if r['y'][label]}),
                  neg_tasks=len({r['key'] for r in rows if not r['y'][label]}))
        for mode in ['fold','d']:
            f=np.array([r[mode] for r in rows])
            scores=np.full((len(rows),4),np.nan)
            for j,model in enumerate(names):
                x=np.array([b+g*int('G' in model)+p*int('P' in model) for b,g,p in (r['X'] for r in rows)])
                for fold in np.unique(f):
                    scores[f==fold,j]=readout(x,y,f!=fold,rows)
            assert np.isfinite(scores).all()
            losses=(scores-y[:,None])**2
            pairs=[(0,1),(0,2),(0,3),(2,3),(1,3)]
            avg,lo,hi,w=cluster(rows,np.column_stack([losses[:,i]-losses[:,j] for i,j in pairs]))
            for j,model in enumerate(names):
                out.append(dict(label=label,split=mode,method=model,**stats,**metrics(y,scores[:,j],w)))
            for j,(a,b) in enumerate(pairs):
                comp.append(dict(label=label,split=mode,ref=names[a],add=names[b],gain=avg[j],lower=lo[j],upper=hi[j]))
            for r,v,b in zip(rows,scores,f):
                oof.append(dict(key=r['key'],t=r['step'],split=mode,test=b,label=label,y=r['y'][label],**dict(zip(names,v))))
    write(OUT/'forecast.csv',out);write(OUT/'increment.csv',comp);write(OUT/'heldout.csv',oof)
def summaries():
    records=[]
    for a in loadlines(DATA/'agent.jsonl'):
        es=a['events'];good=[len(e['passed']) for e in es]
        n=len(es)
        records.append(dict(key=a['key'],steps=n,limit=a['limit'],success=int(good[-1]==8),
          passed=good[-1],filled=es[-1]['count'],goal=sum(e['align'] for e in es),
          plan=sum(e['conform'] for e in es),obsolete=sum(1-e['valid'] for e in es),
          revalued=sum(len(e['before'])<len(l['passed']) for e,l in zip(es[1:],es)),
          no_gain_G=sum(e['before']==e['passed'] and e['align'] for e in es),
          high_not_G=sum(e['count']>=7 and not e['align'] for e in es),
          low_G=sum(e['count']<=2 and e['align'] for e in es),
          false_steps=sum(e['count']>l['count'] and not e['align'] for e,l in zip(es,[dict(count=0)]+es)),
          wrong_write=sum(map(off,es)),stale_P=sum(not e['valid'] and e['conform'] for e in es)))
    write(OUT/'episodes.csv',records)
if __name__=='__main__':
    src=list(build());save(DATA/'windows.jsonl',src);test(src);summaries()
