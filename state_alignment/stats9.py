"""Metrics with score ties handled as a group. Positive classes are declared in reports."""
from world import *
import numpy as np
def mean(x):return sum(x)/len(x) if len(x) else float('nan')
def divide(a,b):return a/b if b else float('nan')
def metrics(y,s,w=None):
    y=np.asarray(y,int);s=np.asarray(s,float)
    w=np.ones(len(s)) if w is None else np.asarray(w,float)
    w=w/w.sum();pos=y==1;ch=s>=.5
    tp=w[pos&ch].sum();fp=w[~pos&ch].sum();fn=w[pos&~ch].sum();tn=w[~pos&~ch].sum()
    _,i=np.unique(-s,return_inverse=True)
    p=np.bincount(i,w*pos);q=np.bincount(i,w*~pos)
    a=p.cumsum();b=q.cumsum()
    auc=divide((p*(q.sum()-b+.5*q)).sum(),p.sum()*q.sum())
    ap=divide((p*a/(a+b)).sum(),p.sum())
    bin=np.minimum(9,(s*10).astype(int))
    return dict(n=len(s),pos=int(y.sum()),rate=w@y,accuracy=tp+tn,precision=divide(tp,tp+fp),
      recall=divide(tp,tp+fn),f1=divide(2*tp,2*tp+fp+fn),fpr=divide(fp,fp+tn),miss=divide(fn,tp+fn),
      auroc=auc,ap=ap,brier=w@((s-y)**2),ece=np.abs(np.bincount(bin,w*(s-y))).sum())
def cluster(rows,values):
    # Windows within a task, tasks within a family, families equally weighted.
    keys=[r['key'] for r in rows]
    k,rev=np.unique(keys,return_inverse=True)
    h=np.array([next(r['d'] for r in rows if r['key']==u) for u in k])
    arr=np.asarray(values,float).reshape(len(rows),-1)
    vals=np.array([arr[rev==i].mean(0) for i in range(len(k))])
    weights=1/np.bincount(h)[h];weights/=weights.sum()
    rand=np.random.default_rng(91047);resamp=np.zeros((4000,len(k)))
    for d in np.unique(h):
        sub=h==d;n=sum(sub)
        resamp[:,sub]=rand.multinomial(n,[1/n]*n,4000)/(n*len(np.unique(h)))
    lo,hi=np.quantile(resamp@vals,[.025,.975],axis=0)
    return weights@vals,lo,hi,weights[rev]/np.bincount(rev)[rev]
def scoring(rows):
    out=[]
    for method in rows[0]['models']:
        for j in range(2):
            y=[int(r['truth'][j]) for r in rows]
            s=[r['models'][method][j] for r in rows]
            _,lo,hi,_=cluster(rows,(np.array(y)==(np.array(s)>=.5)))
            errors=[int(v<.5) for r,v in zip(rows,s) if r['case']==7 and r['pos']]
            out.append(dict(method=method,axis='GP'[j],**metrics(y,s),acc_lo=lo[0],acc_hi=hi[0],
                replan_n=len(errors),replan_rejected=sum(errors)))
    return out
