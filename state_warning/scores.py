"""Low dimensional scores for ranking only. Shared by R22 and R23."""
import numpy as np
from source22 import prev

def fit(x,y):
    x=np.asarray(x,float)
    mu=x.mean(0)
    scale=np.maximum(x.std(0),.05)
    a=np.column_stack([np.ones(len(x)),np.clip((x-mu)/scale,-6,6)])
    beta,_=prev.risk.logistic(a,y.astype(float),np.full(len(a),1/len(a)),.005)
    return mu,scale,beta

def score(model,x):
    mu,scale,beta=model
    return prev.risk.prob(np.clip((np.asarray(x)-mu)/scale,-6,6)@beta[1:]+beta[0])


def support(y,group,minimum=3):
    return all(len(set(group[y==v]))>=minimum for v in [0,1])


def ap(y,q):
    if not y.sum() or not len(q):
        return np.nan
    order=np.argsort(-q)
    ends=np.flatnonzero(np.r_[q[order][:-1]!=q[order][1:],True])
    positives=np.cumsum(y[order])[ends]
    return np.sum(np.diff(np.r_[0,positives])*positives/(1+ends))/positives[-1]


def emit(ids,step,pred):
    """Causal two-step refractory period, reset on each run."""
    out=[]
    rid=last=None
    for i in np.flatnonzero(pred):
        if ids[i]!=rid or step[i]>last+2:
            rid=ids[i]
            last=step[i]
            out.append(i)
    return np.array(out,int)


def div(a,b):
    return float(a)/float(b) if b else np.nan


def fmt(x):
    return round(float(x),8) if np.isfinite(x) else ''


def packed(**row):
    return {k:(fmt(v) if isinstance(v,(np.floating,float)) else int(v) if isinstance(v,np.integer) else v)
            for k,v in row.items()}


def pairs(y,q):
    return ap(y,q),((q-y)**2).mean()
