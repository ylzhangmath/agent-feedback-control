"""R22. Fit the frozen R20 joint architecture, never the calibration algorithms."""
from collections import defaultdict
from time import monotonic
from pathlib import Path
import numpy as np
import source22 as new
from source22 import m,events,prior,prev,r,OUT
from observe import available,observer,episode,reference,truths
from scores import fit,score,ap,support,div,packed,fmt,emit
from joint20 import standard,fit as joint_fit,distribution

CURRENT=['base','delta','action','fault','plan']
PAST=CURRENT+['clock','repeat','memory']
FULL=PAST+['trend']
MODELS={'simple':['base'],'now':CURRENT,'history':PAST,'trend':['trend'],'joint':FULL}
MODELS.update({'no_'+k:[u for u in FULL if u!=k] for k in FULL[1:-1]})


def trend(p,stages):
    def rows():
        for j,batch in enumerate(stages):
            for run in batch:
                yield from events.local(run,p,j)
    d=events.Dataset(p,rows())
    ids=np.flatnonzero(d.fold==0)
    x=standard(d,ids,events.BLOCKS['joint'])
    coef,_=joint_fit(x[ids],d.mask[ids],d.code[ids],d.weight(ids))
    q=distribution(x@coef,d.mask)
    assert (q[~d.mask]==0).all() and np.allclose(q.sum(1),1.)
    ps=q@events.READ
    return {(rid.split('/',1)[1],int(k)):[1.,*row] for rid,k,row in
            zip(d.meta['rid'],d.meta['k'],ps)}


def dataset(p,stages):
    forecasts=trend(p,stages)
    batches=[]
    for src,runs in zip((prev,prior,new),stages[1:],strict=True):
        log=reference(p,src)
        batch=[]
        for run in runs:
            rid=run[2]
            refs=truths(log[rid])
            points=list(observer(run))
            for k,((features,rule,detect,ctx),ref) in enumerate(zip(points,refs,strict=True),1):
                assert all(detect[e]==ref[e] for e in available(p))
                assert ref['passed']==run[7][k-1][1]
                if k<len(points):
                    assert ((rid,k) in forecasts)!=ctx['full']
                features['trend']=forecasts.get((rid,k),[0.]*9)
            batch.append((rid,run[1],points,refs))
        batches.append(batch)
    return batches


class Risk:
    def __init__(self,batch,event):
        feats=defaultdict(list)
        meta=defaultdict(list)
        self.hits={}
        self.runs=[]
        self.steps=0
        for i,(rid,kind,points,refs) in enumerate(batch):
            self.runs.append(rid)
            hits,eligible,due=episode(refs,event)
            self.steps+=len(refs)
            for h in hits:
                span=8 if event=='stall' else refs[h]['span'] if event=='loop' else 1
                self.hits[i,h+1]=h+2-span
            for k in np.flatnonzero(eligible):
                f,rule,seen,ctx=points[k]
                for name,v in f.items():
                    feats[name].append(v)
                info=dict(rid=i,k=k+1,left=f['base'][1],due=due[k]+1,rule=rule[event],
                          opt=refs[k+1]['option'],alt=refs[k+1]['alternative'],
                          feasible=not refs[k]['budget'],**ctx)
                for key,v in info.items():
                    meta[key].append(v)
        self.feat={k:np.array(v,float) for k,v in feats.items()}
        for name,v in meta.items():
            setattr(self,name,np.array(v))
        self.y=(self.due>0).astype(float)

    def x(self,keys):
        return np.column_stack([self.feat[k] for k in keys])


def adjudicate(d,ix):
    matched={}
    for a in ix:
        if d.y[a]:
            matched.setdefault((d.rid[a],d.due[a]),a)
    return matched


def evaluate(d,q,cut,info,tables,detail):
    n=len(d.y)
    valid=np.isfinite(q)
    ix=emit(d.rid,d.k,valid&(q>=cut))
    correct=ix[d.y[ix]>0]
    first=adjudicate(d,correct)
    hit=np.array(list(first.values()),int)
    leads=d.due[hit]-d.k[hit]
    starts=np.array([d.hits[key] for key in first])-d.k[hit]
    timed=(leads>=2)&(d.left[hit]>=2)
    possible=timed&d.feasible[hit]&d.opt[hit].astype(bool)
    alt=possible&d.alt[hit].astype(bool)
    precision=div(len(correct),len(ix))
    recall=div(len(correct),d.y.sum())
    total=len(d.hits)
    false=len(ix)-len(correct)
    def median(x):
        return np.median(x) if len(x) else np.nan
    stat=np.zeros((len(d.runs),6))
    for key in d.hits:
        stat[key[0],0]+=1
    for j,subset in enumerate((ix,correct,hit,hit[possible],hit[starts>0]),1):
        stat[:,j]=np.bincount(d.rid[subset],minlength=len(d.runs))
    boot=np.random.default_rng(2201).multinomial(len(stat),np.ones(len(stat))/len(stat),size=2000)@stat
    result={}
    for tag,j,k in [('P',2,1),('event',3,0),('window',4,3),('strict',5,0)]:
        ok=boot[:,k]>0
        lo,hi=np.quantile(boot[ok,j]/boot[ok,k],[.025,.975]) if ok.any() else (np.nan,np.nan)
        result.update({tag+'_lo':lo,tag+'_hi':hi})
    good=support(d.y,d.rid,5) and len(d.runs)>=10 and total>=10 and (stat[:,0]>0).sum()>=5
    er=div(len(hit),total)
    rep=div(len(correct)-len(hit),len(ix))
    win=div(alt.sum(),len(hit))
    w=div(possible.sum(),len(hit))
    early=div((starts>0).sum(),total)
    active=good and precision>=.4 and er>=.4 and 100*false/d.steps<=5 and valid.mean()>=.8 and median(leads)>=2 and w>=.25
    strong=active and result['event_lo']>=.4 and result['P_lo']>=.4 and w>=.5 and rep<=.25
    tables['alerts'].append(packed(**info,n=n,positives=int(d.y.sum()),steps=d.steps,events=total,
      supported=int(good),known=valid.mean(),unknown=1-valid.mean(),cut=cut,alerts=len(ix),false=false,
      precision=precision,recall=recall,f1=div(2*len(correct),len(ix)+d.y.sum()),
      AP=ap(d.y[valid],q[valid]),brier=np.mean((q[valid]-d.y[valid])**2) if valid.any() else np.nan,
      hits=len(hit),event_recall=er,miss=1-er,false100=100*false/d.steps,
      repeats=len(correct)-len(hit),repeat_rate=rep,lead=median(leads),earliest=max(leads,default=np.nan),
      onset_recall=early,onset_lead=median(starts),left=median(d.left[ix]),left_hit=median(d.left[hit]),
      time_only=div(timed.sum(),len(hit)),window=w,alternate=win,action_hits=possible.sum(),
      effective_recall=div(possible.sum(),total),grade='strong' if strong else 'local' if active else 'insufficient',**result))
    if detail:
        selected=set(ix)
        for key,start in d.hits.items():
            a=first.get(key)
            tables['events'].append(dict(**info,rid=d.runs[key[0]],event_step=key[1],onset=start,
             alarm='' if a is None else d.k[a],lead='' if a is None else key[1]-d.k[a],
             remaining='' if a is None else d.left[a],
             window=int(a is not None and key[1]-d.k[a]>=2 and d.feasible[a] and d.opt[a])))
        for tag in ['prep','inspect','replan','full']:
            ids=np.flatnonzero(getattr(d,tag))
            aa=[j for j in ids if j in selected]
            tables['context'].append(dict(**info,tag=tag,n=len(ids),alarms=len(aa),
                       false=sum(not d.y[j] for j in aa),future=int(d.y[ids].sum())))
        for i in ix:
            tables['signals'].append(packed(**info,rid=d.runs[d.rid[i]],k=d.k[i],score=q[i],
                 left=d.left[i],target=d.due[i],option=d.opt[i],alt=d.alt[i],feasible=int(d.feasible[i])))

def analyze(p,batches,tables,traces):
    test=batches[-1]
    for rid,kind,points,refs in test:
        tables['executions'].append(dict(part=p,rid=rid,theme=kind,steps=len(points),success=int(not refs[-1]['failure']),
            choice_points=sum(z['menu']>=2 for z in refs[1:]),options=sum(z['option'] for z in refs[1:]),
            swaps=sum(z['swap'] for z in refs),preps=sum(ctx['prep'] for *_,ctx in points),
            replans=sum(ctx['replan'] for *_,ctx in points)))
    for event in available(p):
        train,dev,d=[Risk(z,event) for z in batches]
        actual=[row[event] for *_,refs in test for row in refs]
        predicted=[v[event] for _,_,pts,_ in test for _,_,v,_ in pts]
        tables['detect'].append(dict(part=p,event=event,n=len(actual),actual=sum(actual),
             positive_runs=sum(any(v[event] for v in refs) for *_,refs in test),
             mismatch=sum(x!=y for x,y in zip(actual,predicted))))
        scores={}
        for name,keys in {'rule':[],**MODELS}.items():
            ok=support(train.y,train.rid)
            if name=='rule':
                q=d.rule.astype(float)
                cuts={90:.5}
            elif ok:
                beta=fit(train.x(keys),train.y)
                q=score(beta,d.x(keys))
                fractions=[80,90,95] if name=='joint' else [90]
                cuts={k:np.quantile(score(beta,dev.x(keys)),k/100) for k in fractions}
            else:
                q=np.full(len(d.y),np.nan)
                cuts={90:np.nan}
            scores[name]=q
            for pct,cut in cuts.items():
                info=dict(part=p,event=event,model=name,pct=pct)
                evaluate(d,q,cut,info,tables,pct==90 and not name.startswith('no_'))
        for j in range(len(d.y)):
            traces.append(dict(p=p,e=event,rid=d.runs[d.rid[j]],k=int(d.k[j]),due=int(d.due[j]),
              scores={key:fmt(value[j]) for key,value in scores.items()}))
        if ok:
            for name,base in scores.items():
                if name in ('joint','rule'):
                    continue
                diff=(base-d.y)**2-(scores['joint']-d.y)**2
                n=len(d.runs)
                boot=np.random.default_rng(2202).multinomial(n,np.ones(n)/n,2000)
                denom=boot@np.bincount(d.rid,minlength=n)
                delta=boot@np.bincount(d.rid,diff,minlength=n)
                lo,hi=np.quantile(delta[denom>0]/denom[denom>0],[.025,.975])
                tables['effects'].append(packed(part=p,event=event,base=name,brier=diff.mean(),lo=lo,hi=hi,
                       AP=ap(d.y,scores['joint'])-ap(d.y,base)))


def run(dest=OUT,parts='ABC'):
    r.OUT=Path(dest)
    tables=defaultdict(list)
    traces=[]
    old,more,train=events.archive()
    for p in parts:
        stages=[old[p]+more[p],train[p],prior.replay(p),new.replay(p)]
        groups=[{v[2].split('.')[0] for v in batch} for batch in stages]
        assert len(set.union(*groups))==sum(map(len,groups))
        analyze(p,dataset(p,stages),tables,traces)
        print(p,len(traces),'risk points',flush=True)
    for k,rows in tables.items():
        r.table(k,rows)
    r.save(r.OUT/'scores.jsonl.gz',traces)


if __name__=='__main__':
    run()
