"""Train-only normalization, weighted ridge logistic fit and paired task inference."""
import hashlib
import numpy as np
from design import menus,MEM

KEYS=('P10','R10','T')
MAJOR=('simple','core','full','hist')


def prob(x):
    return 1/(1+np.exp(-np.clip(x,-35,35)))


def logistic(x,y,w,alpha):
    # Unpenalized intercept. Objective uses weights summing to one.
    beta=np.zeros(x.shape[1])
    rate=w@y
    if np.ptp(y)==0:
        beta[0]=np.sign(rate-.5)*np.log(len(y)+1)
        return beta,0
    beta[0]=np.log(rate/(1-rate))
    mask=np.full(x.shape[1],alpha)
    mask[0]=0
    def loss(q):
        z=x@q
        return w@(np.logaddexp(0,z)-y*z)+.5*(mask*q)@q
    for i in range(40):
        p=prob(x@beta)
        g=x.T@(w*(p-y))+beta*mask
        if abs(g).max()<1e-7:
            return beta,i+1
        H=x.T@(x*(w*p*(1-p))[:,None])+np.diag(mask)
        direction=np.linalg.solve(H,g)
        step=1.
        if i<4 or np.max(abs(direction))>.3:
            f=loss(beta)
            while loss(beta-step*direction)>f-.0001*step*(g@direction):
                step*=.5
                assert step>=1e-9
        beta-=step*direction
    raise ArithmeticError('nonconvergence')


def predict(matrix,label,transfer):
    principal=label in KEYS
    specs=menus(matrix,principal,transfer)
    y=matrix.y[label].astype(float)
    folds=matrix.fold
    active=y>=0
    public=matrix.meta['split'][0]<0
    if not (active & (folds==1 if not public else True)).any():
        return None
    preds={name:np.full(len(y),np.nan) for name in specs}
    ids=matrix.cluster
    audit=[]
    groups=sorted(set(folds)) if public else [1]
    for fold in groups:
        train=np.where(active & (folds!=fold))[0]
        test=np.where(active & (folds==fold))[0]
        if not len(test):
            continue
        if not len(train):
            return None
        assert set(ids[train]).isdisjoint(ids[test])
        w=matrix.weight(train)
        blocks={}
        for name in set(k for keys in specs.values() for k in keys):
            x=matrix.x[name]
            a=x[train].astype(float)
            keep=np.ptp(a,axis=0)>0
            a=a[:,keep]
            b=x[test][:,keep].astype(float)
            mu=w@a
            sd=np.maximum(np.sqrt(w@(a-mu)**2),.05)
            blocks[name]=[np.clip((v-mu)/sd,-6,6) for v in (a,b)]
        cache={}
        for name,keys in specs.items():
            used=tuple(k for k in keys if blocks[k][0].shape[1]>0)
            alpha=.02 if name.startswith('strong_') else .005
            if (used,alpha) not in cache:
                X,V=(np.column_stack([np.ones(n)]+[blocks[k][j] for k in used])
                       for j,n in enumerate((len(train),len(test))))
                coef,it=logistic(X,y[train],w,alpha)
                cache[used,alpha]=(np.clip(prob(V@coef),1e-6,1-1e-6),it,X.shape[1]-1)
            p,steps,size=cache[used,alpha]
            preds[name][test]=p
            audit.append(dict(fold=int(fold),model=name,train=len(train),test=len(test),
                train_groups=len(set(ids[train])),test_groups=len(set(ids[test])),
                features=size,iterations=steps,alpha=alpha))
    valid=np.where(active & ((folds==1) if not public else True))[0]
    for v in preds.values():
        assert np.isfinite(v[valid]).all() and np.isfinite(v).sum()==len(valid)
    return valid,preds,audit


def pairs(pred):
    candidates=[('simple','full'),('full','hist'),('simple','hist'),('time','simple'),
          ('simple','core'),('core','full'),('simple','simple_hist'),('simple_hist','hist'),
          ('short','hist'),('full','short'),('hist','ordered'),('full','detail'),
          ('strong_simple','strong_full'),('strong_full','strong_hist'),('with_scope','with_license')]
    for key in pred:
        if key.startswith('no_'):
            candidates.append((key,'hist' if key[3:] in MEM else 'full'))
        if key.startswith('only_'):
            candidates.append(('simple',key))
    return [(a,b) for a,b in candidates if a in pred and b in pred]


def rnd(x):
    return round(float(x),8)


def measure(matrix,label,ix,pred,salt):
    y=matrix.y[label][ix]
    w=matrix.weight(ix)
    tasks,idx=np.unique(matrix.meta['task'][ix],return_inverse=True)
    n=len(tasks)
    nw=np.bincount(idx,w)
    assert np.allclose(nw,1/n)
    def avg(v):
        return np.bincount(idx,w*v)/nw
    freq=avg(y)
    counts=dict(n=len(y),runs=len(set(matrix.run[ix])),groups=n,yes=int(y.sum()),
        pos_groups=int((freq>0).sum()),neg_groups=int((avg(1-y)>0).sum()),rate=rnd(w@y))
    supported=min(counts['pos_groups'],counts['neg_groups'])>=5 and n>=10
    seed=int(hashlib.sha256(salt.encode()).hexdigest()[:14],16)
    boot=np.random.default_rng(seed).integers(n,size=(2000,n))
    results=[]
    cal=[]
    clusters=[]
    losses={}
    for name,v in pred.items():
        p=v[ix]
        ll=-y*np.log(p)-(1-y)*np.log1p(-p)
        score=avg((p-y)**2)
        losses[name]=score
        gap=0
        for j in range(5):
            select=(5*p).astype(int)==j
            if not select.any():
                continue
            weight=w[select].sum()
            estimate=w[select]@p[select]/weight
            truth=w[select]@y[select]/weight
            gap+=weight*abs(estimate-truth)
            if name in MAJOR:
                cal.append(dict(model=name,bin=j,n=int(select.sum()),weight=rnd(weight),
                         forecast=rnd(estimate),observed=rnd(truth)))
        results.append(dict(model=name,**counts,brier=rnd(score.mean()),logloss=rnd(w@ll),
                        mean_p=rnd(w@p),ece5=rnd(gap)))
    for i,t in enumerate(tasks):
        clusters.append(dict(task=t,rate=rnd(freq[i]),**{k:rnd(v[i]) for k,v in losses.items()}))
    effects=[]
    for simple,rich in pairs(pred):
        diff=losses[simple]-losses[rich]
        lo,hi=np.quantile(diff[boot].mean(axis=1),[.025,.975])
        verdict=('sparse' if not supported else 'above' if lo>.01 else 'below' if hi<.01 else 'unclear')
        effects.append(dict(base=simple,rich=rich,**counts,delta=rnd(diff.mean()),
            lo=rnd(lo),hi=rnd(hi),wins=int((diff>1e-10).sum()),verdict=verdict))
    return results,cal,clusters,effects
