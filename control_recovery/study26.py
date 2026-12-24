"""Predeclared R26 comparisons. Each trial is one paired draw, not an independent task."""
from collections import defaultdict
from branch26 import *
from visible26 import MODELS,features
from predict25 import ridge
import numpy as np

TARGETS='C I W D W_paid D_paid W_reads D_reads'.split()
TESTS=[('joint','room'),('joint','simple'),('room','simple'),('hard','room'),
       ('load','hard'),('graph','load'),('pace','load'),('ability','pace'),
       ('ability','load'),('joint','ability'),('joint','graph'),('joint','no_walk'),
       ('action','joint'),('white','joint'),('all','action')]
RANGES=('now','rule','last')
COMPARISONS=[('G','I'),('G','C'),('G','D'),('G','W'),('G','slack'),('D','I'),('D','C'),
             ('D','W'),('I','C'),('W','I'),('W','C'),('action','simple'),('action','G'),
             ('action','I'),('action','C'),('simple','C')]
FEES=(0,.02,.05,.10)
LEARN=('simple','action')


def pack(**row):
    return {k:round(float(v),10) if isinstance(v,(float,np.floating)) else v for k,v in row.items()}


def arrays(xs):
    ix={x['root']:i for i,x in enumerate(xs)}
    data=np.full((len(xs),REPS,4,5),np.nan)
    for v in r.compressed(DATA/'branches.jsonl.gz'):
        row=data[ix[v['root']],v['rep'],ARMS.index(v['arm'])]
        assert np.isnan(row).all()
        row[:]=[v[k] for k in ('ok','charge','reads','delay','need')]
    assert np.isfinite(data).all()
    outcomes=np.concatenate([data[:,:,:,0],data[:,:,2:,1],data[:,:,2:,2]],axis=2)
    return outcomes,data


def predict(xs,y,scheme):
    units=np.array([v['task'] for v in xs])
    folds=np.array([v[scheme] for v in xs])
    result={}
    b=np.array([v['left'] for v in xs])
    for model,cols in MODELS.items():
        x=np.array([[v[k] for k in cols.split()] for v in xs],float)
        q=np.full_like(y,np.nan)
        for g in sorted(set(folds)):
            test=folds==g
            assert not set(units[test])&set(units[~test])
            q[test]=ridge(x[~test],y[~test],units[~test])(x[test])
        assert np.isfinite(q).all()
        q[:,:6]=np.clip(q[:,:6],0,1)
        q[:,6]=np.minimum(1,b-1)
        q[:,7]=np.clip(q[:,7],np.minimum(1,b-1),b-1)
        if model not in ('simple','room'):
            for j,v in enumerate(xs):
                if v['n']==0:
                    q[j,1]=1.
                if v['n']>v['m']:
                    q[j,1]=0.
                # Only the action projections observe whether accepting the proposal destroys slack.
                if model in ('action','all') and not v['wait_possible']:
                    q[j,[0,2,3,4,5]]=0.
                    q[j,7]=float(v['left']>1)
        result[model]=q
    return result


def decide(q):
    net=q[:,:4].copy()
    net[:,1]-=.02
    net[:,2:] -= .02*q[:,4:6]+.00001*q[:,6:]
    best=np.argmax(net[:,1:],axis=1)+1
    rank=np.sort(net[:,1:],axis=1)
    labels=np.array(ARMS)[best]
    labels[rank[:,-1]-rank[:,-2]<=.01]='U'
    labels[rank[:,-1]-net[:,0]<=.01]='C'
    return labels


def groups(xx):
    yield 'all','all',np.arange(len(xx))
    axes={'kind':lambda v:v['kind'],'cap':lambda v:str(v['cap']),
          'need':lambda v:'1' if v['need']==1 else '2-3' if v['need']<=3 else '4-6' if v['need']<=6 else '7+',
          'slack':lambda v:'0' if v['slack']==0 else '1-3' if v['slack']<=3 else '4+'}
    for axis,project in axes.items():
        vals=np.array([project(v) for v in xx])
        for level in sorted(set(vals)):
            yield axis,level,np.where(vals==level)[0]


def interval(delta):
    n=len(delta)
    weights=np.random.default_rng(26001).multinomial(n,[1/n]*n,5000)/n
    return np.quantile(weights@delta,[.025,.975])


def score(t,scheme,anchor,xx,y,pred):
    for subset in ('all','unfinished'):
        keep=np.array([subset=='all' or v['n']>0 for v in xx])
        label=dict(scheme=scheme,anchor=anchor,subset=subset,n=keep.sum())
        actual=y[keep,:,1]
        losses={}
        for name,z in pred.items():
            q=z[keep,1]
            loss=((q[:,None]-actual)**2).mean(1)
            losses[name]=loss
            t['scores'].append(pack(**label,model=name,observed=actual.mean(),estimate=q.mean(),
                  brier=loss.mean(),mse=((q-actual.mean(1))**2).mean(),
                  mae=abs(q-actual.mean(1)).mean()))
        for first,second in TESTS:
            delta=losses[second]-losses[first]
            lo,hi=interval(delta)
            t['effects'].append(pack(**label,a=first,b=second,delta=delta.mean(),lo=lo,hi=hi,
                support=int(len(delta)>=10 and delta.mean()>=.0025 and lo>0)))
    for axis,level,k in groups(xx):
        for name,z in pred.items():
            actual=y[k,:,1]
            q=z[k,1]
            loss=((q[:,None]-actual)**2).mean()
            base=((pred['room'][k,1,None]-actual)**2).mean()
            t['by_group'].append(pack(scheme=scheme,anchor=anchor,axis=axis,level=level,n=len(k),
                 model=name,observed=actual.mean(),estimate=q.mean(),brier=loss,over_room=base-loss))


def decisions(xx,pred):
    n=len(xx)
    out={c:np.repeat(c,n) for c in ARMS}
    out['G']=np.array(['I' if v['need']<=3 else 'D' for v in xx])
    out['slack']=np.array(['I' if v['slack']<=3 else 'C' for v in xx])
    out.update({m:decide(pred[m]) for m in LEARN})
    return out


def utility(z,fee=.02):
    return z[:,:,0]-fee*z[:,:,1]-.00001*z[:,:,2]


def evaluate(t,scheme,anchor,xx,d,pred):
    label=dict(scheme=scheme,anchor=anchor)
    n=len(xx)
    opts=decisions(xx,pred)
    base=d[:,:,0,0]
    values={}
    for name,actions in opts.items():
        cost=.00002 if name in LEARN else 0.
        z=d[np.arange(n),:,[ARMS.index(c) if c!='U' else 0 for c in actions]]
        success=z[:,:,0]
        u=utility(z)-cost
        values[name]=u.mean(1)
        diff=values[name]-base.mean(1)
        lo,hi=interval(diff)
        t['policies'].append(pack(**label,policy=name,n=n,**{a:sum(actions==a) for a in 'CIWDU'},
          passed=int(success.sum()),rate=success.mean(),rescued=int((success>base).sum()),
          spoiled=int((success<base).sum()),paid=z[:,:,1].mean(),reads=z[:,:,2].mean(),
          net=u.mean(),gain=diff.mean(),lo=lo,hi=hi,better=(diff>1e-9).sum(),
          worse=(diff< -1e-9).sum(),per72=diff.sum()/72 if anchor=='now' else ''))
        for price in FEES:
            t['prices'].append(pack(**label,policy=name,price=price,
                      gain=(utility(z,price)-base).mean()-cost))
        for axis,level,k in groups(xx):
            t['policy_groups'].append(pack(**label,policy=name,axis=axis,level=level,n=len(k),
                rate=success[k].mean(),paid=z[k,:,1].mean(),reads=z[k,:,2].mean(),
                gain=diff[k].mean(),net=u[k].mean(),over_I=(u[k]-utility(d[k,:,1])).mean()))
    for a1,a2 in COMPARISONS:
        diff=values[a1]-values[a2]
        lo,hi=interval(diff)
        t['contrasts'].append(pack(**label,a=a1,b=a2,n=n,delta=diff.mean(),lo=lo,hi=hi,
                                better=(diff>1e-9).sum(),worse=(diff< -1e-9).sum()))


def waiting(t,anchor,xx,d):
    for axis,level,ids in groups(xx):
        for j in [2,3]:
            rows=d[ids,:,j]
            take=rows[:,:,1]==1
            bought=take.sum()
            success=rows[:,:,0]==1
            fails=(~take)&(~success)
            lost=np.array([not xx[i]['wait_possible'] for i in ids])[:,None]
            assert not (lost&take).any()
            assert not (lost&success).any()
            t['windows'].append(pack(anchor=anchor,axis=axis,level=level,arm=ARMS[j],
                n=len(ids),trials=take.size,paid=bought,delay=rows[:,:,3][take].mean() if bought else '',
                need=rows[:,:,4][take].mean() if bought else '',first_lost=(lost&fails).sum(),
                later_unserved=(~lost&fails).sum(),autonomous=(~take&success).sum(),
                served_pass=(take&success).sum(),served_fail=(take&~success).sum(),
                I_pass_unserved=(fails&(d[ids,:,1,0]==1)).sum(),
                rescued=((rows[:,:,0]>d[ids,:,0,0])).sum(),
                spoiled=((rows[:,:,0]<d[ids,:,0,0])).sum()))


def summary(t,xs,d):
    for j,v in enumerate(xs):
        row={'root':v['root']}
        for k,name in enumerate(ARMS):
            arm=d[j:j+1,:,k]
            net=utility(arm)
            row.update({name+'_pass':int(arm[:,:,0].sum()),name+'_value':net.mean(),
                name+'_paid':int(arm[:,:,1].sum()),name+'_reads':int(arm[:,:,2].sum())})
        dd=d[j,:,3]
        row['D_autonomous']=int(((dd[:,0]==1)&(dd[:,1]==0)).sum())
        row['D_unserved']=int(((dd[:,0]==0)&(dd[:,1]==0)).sum())
        t['roots'].append(pack(**row))
    for anchor in RANGES:
        ix=[i for i,v in enumerate(xs) if v[anchor]]
        waiting(t,anchor,[xs[i] for i in ix],d[ix])


def exact(t,xs,pred,scheme,y):
    from bounds25 import walk as unique
    cache=old.bank()
    known=old.roots()
    exact_rows={v['root']:v for v in r.read(old.OUT/'bounds.csv')}
    keys=[j for j,v in enumerate(xs) if v['last']]
    prob=[]
    for j in keys:
        key=xs[j]['root']
        case=known[key]
        assert xs[j]['slack']==0
        h,p=unique(case,cache)
        assert h is None and abs(float(exact_rows[key]['I_lo'])+.02-p)<1e-12
        prob.append(p)
        if scheme=='fold':
            t['last_path'].append(pack(root=key,n=xs[j]['n'],p=p,observed=y[j,:,1].mean(),
                                **{name:v[j,1] for name,v in pred.items()}))
    for sub in ('all','unfinished'):
        k=[i for i,j in enumerate(keys) if sub=='all' or xs[j]['n']>0]
        p=np.array(prob)[k]
        for name,v in pred.items():
            q=v[keys,1][k]
            t['last_check'].append(pack(scheme=scheme,subset=sub,model=name,n=len(p),
                    true=p.mean(),estimate=q.mean(),mse=((q-p)**2).mean(),mae=abs(q-p).mean(),
                    missed=((p>.03)&(q<=.03)).sum(),false=((p<=.03)&(q>.03)).sum()))


def decompose(t,anchor,xx,d):
    """Post hoc accounting only. K isolates the option to intervene later on N>3."""
    high=np.array([v['need']>3 for v in xx])[:,None,None]
    c,i,w,delay=[d[:,:,k] for k in range(4)]
    arms=dict(C=c,I=i,W=w,D=delay,G=np.where(high,delay,i),K=np.where(high,c,i))
    for a1,a2 in [('G','I'),('G','K'),('K','I'),('K','C'),('G','C'),('D','K'),('D','I'),
                  ('D','W'),('D','G'),('D','C')]:
        a0,b0=arms[a1],arms[a2]
        success,paid,read=(a0-b0).mean(1)[:,:3].T
        diff=(utility(a0)-utility(b0)).mean(1)
        free=success-.00001*read
        assert np.allclose(free-.02*paid,diff)
        lo,hi=interval(diff)
        low,high_ci=interval(success)
        t['accounting'].append(pack(anchor=anchor,a=a1,b=a2,n=len(xx),
            pass_extra=int(round(success.sum()*REPS)),gained=int((a0[:,:,0]>b0[:,:,0]).sum()),
            lost=int((a0[:,:,0]<b0[:,:,0]).sum()),pass_diff=success.mean(),pass_lo=low,pass_hi=high_ci,
            saved_fee=-.02*paid.mean(),extra_read=.00001*read.mean(),free_gain=free.mean(),
            gain=diff.mean(),lo=lo,hi=hi,
            read_break_even=(success.mean()-.02*paid.mean())/read.mean() if read.mean()>0 else ''))


def main(path=OUT):
    xs=features()
    t=defaultdict(list)
    t['prefix']=xs
    y,d=arrays(xs)
    summary(t,xs,d)
    for scheme in ['fold','kind']:
        pred=predict(xs,y.mean(1),scheme)
        exact(t,xs,pred,scheme,y)
        for name,vals in pred.items():
            decision=decide(vals)
            for j,v in enumerate(xs):
                t['predictions'].append(pack(scheme=scheme,root=v['root'],model=name,
                            **dict(zip(TARGETS,vals[j])),choice=decision[j] if name in LEARN else ''))
        for anchor in RANGES:
            ix=[i for i,x in enumerate(xs) if x[anchor]]
            xx=[xs[i] for i in ix]
            assert len(xx)==len(set(x['task'] for x in xx))
            sub={name:v[ix] for name,v in pred.items()}
            score(t,scheme,anchor,xx,y[ix],sub)
            evaluate(t,scheme,anchor,xx,d[ix],sub)
            if scheme=='fold':
                decompose(t,anchor,xx,d[ix])
    rows=list(r.compressed(DATA/'branches.jsonl.gz'))
    fresh=[json.loads(z) for z in (DATA/'cards.jsonl').read_text().splitlines()]
    t['inventory'].append(dict(points=len(xs),tasks=len({x['task'] for x in xs}),trials=len(rows),
            steps=sum(len(z['actions']) for z in rows),**Counter(z['reason'] for z in rows),
            prior=len(old.bank()),cards=len(fresh),tokens=sum(z[2] for z in fresh)))
    r.OUT=path
    for name,items in t.items():
        r.table(name,items)
    from offline26 import main as audit_values
    audit_values(path)
    print(t['inventory'],flush=True)


if __name__=='__main__':
    main()
