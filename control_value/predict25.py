"""Fit and compare interventions with task-held-out labels. Evaluation side only."""
from prefix25 import *
import numpy as np
from scores import packed

ANCHORS=('now','rule','last')
POLICY=['continue','write','wait','slack_rule','risk_rule',*MODELS]
TESTS=[('full','simple'),('room','simple'),('actor','room'),('history','actor'),
       ('full','history'),('risk','simple'),('full','no_room'),('full','no_actor'),
       ('full','no_logits'),('full','no_history')]


def sample_arrays(xs,rows):
    ix={v['root']:i for i,v in enumerate(xs)}
    d=np.full((len(xs),REPS,3,3),np.nan)
    for v in rows:
        loc=ix[v['root']],v['rep'],ARMS.index(v['arm'])
        assert np.isnan(d[loc]).all()
        d[loc]=v['ok'],v['charge'],v['reread']
    assert np.isfinite(d).all()
    return d


def utility(d,fee=.02):
    return d[...,0]-fee*d[...,1]-.00001*d[...,2]


def ridge(x,y,units):
    # Input samples weighted by task, then evenly across that task's checkpoints.
    _,i,c=np.unique(units,return_inverse=True,return_counts=True)
    w=1/c[i]
    w/=w.sum()
    mu=w@x
    center=w@y
    std=np.sqrt(w@((x-mu)**2))
    std[std<1e-9]=1.
    a=(x-mu)/std
    coef=np.linalg.solve((a.T*w)@a+.05*np.eye(a.shape[1]),(a.T*w)@(y-center))
    return lambda v:((v-mu)/std)@coef+center


def predict(xs,y,scheme):
    units=np.array([v['task'] for v in xs])
    folds=np.array([v[scheme] for v in xs])
    preds={}
    for model in MODELS:
        x=np.array([[z[key] for key in columns(model)] for z in xs],float)
        q=np.full_like(y,np.nan)
        for fold in sorted(set(folds)):
            test=folds==fold
            tr=~test
            assert not set(units[tr])&set(units[test])
            q[test]=ridge(x[tr],y[tr],units[tr])(x[test])
        assert np.isfinite(q).all()
        preds[model]=q
    return preds


def select(q):
    a,b=q
    if max(a,b)<=.01:
        return 'C'
    if abs(a-b)<=.01:
        return 'U'
    return 'I' if a>b else 'W'


def actions(model,xs,preds):
    if model in MODELS:
        return np.array([select(z) for z in preds[model]])
    if model=='slack_rule':
        return np.array(['I' if v['slack']<=3 else 'C' for v in xs])
    if model=='risk_rule':
        return np.array(['I' if v['risk']>=CUTOFF else 'C' for v in xs])
    return np.repeat({'continue':'C','write':'I','wait':'W'}[model],len(xs))


def resample(xs):
    assert len(xs)==len({v['task'] for v in xs})
    n=len(xs)
    return np.random.default_rng(25001).multinomial(n,[1/n]*n,5000)/n


def ci(w,x):
    return np.quantile(w@x,[.025,.975])


def tally_success(table,scheme,anchor,xx,yy,pred,boot):
    n=len(xx)
    label=dict(scheme=scheme,group=anchor)
    # Half-sample cross-products remove Monte Carlo variance from MSE in expectation.
    first=yy[:,:6].mean(1)
    second=yy[:,6:].mean(1)
    losses={}
    for model,est in pred.items():
        losses[model]=(est-first)*(est-second)
        for col,code in enumerate(('IC','WC','mean')):
            idx=[col] if col<2 else [0,1]
            loss=losses[model][:,idx].mean(1)
            raw=((est-yy.mean(1))[:,idx]**2).mean()
            table['loss'].append(packed(**label,model=model,target=code,n=n,mse=raw,cross=loss.mean()))
    for a,b in TESTS:
        for col,code in enumerate(('IC','WC','mean')):
            idx=[col] if col<2 else [0,1]
            diff=(losses[b]-losses[a])[:,idx].mean(1)
            lo,hi=ci(boot,diff)
            row=dict(**label,a=a,b=b,target=code,n=n,delta=diff.mean(),lo=lo,hi=hi,
                    support=int(n>=10 and diff.mean()>=.0025 and lo>0))
            table['effects'].append(packed(**row))


def evaluate(table,xs,d):
    value=utility(d)
    paired=value[:,:,1:]-value[:,:,:1]
    y=paired.mean(1)
    for scheme in ['fold','kind']:
        estimates=predict(xs,y,scheme)
        options={k:actions(k,xs,estimates) for k in POLICY}
        for model,q in estimates.items():
            for i,z in enumerate(xs):
                table['oof'].append(packed(root=z['root'],scheme=scheme,model=model,
                                   IC=q[i,0],WC=q[i,1],action=options[model][i]))
        for anchor in ANCHORS:
            ix=np.array([i for i,z in enumerate(xs) if z[anchor]])
            xx=[xs[i] for i in ix]
            boot=resample(xx)
            pred={k:v[ix] for k,v in estimates.items()}
            tally_success(table,scheme,anchor,xx,paired[ix],pred,boot)
            totals={}
            for model,actions_ in options.items():
                choice=actions_[ix]
                use=np.array([ARMS.index(c) if c in ARMS else 0 for c in choice])
                served=d[ix,:,use,:]
                extra=.00002 if model in MODELS or model=='risk_rule' else 0.
                gains=(utility(served)-value[ix,:,0]).mean(1)-extra
                totals[model]=gains
                lo,hi=ci(boot,gains)
                for fee in (0.,.02,.05,.10):
                    raw=(utility(served,fee)-value[ix,:,0]).mean(1)
                    table['prices'].append(packed(scheme=scheme,group=anchor,model=model,fee=fee,
                         gain=raw.mean()-extra,free_read=raw.mean()))
                row=dict(scheme=scheme,group=anchor,model=model,n=len(ix),
                        C=sum(choice=='C'),I=sum(choice=='I'),W=sum(choice=='W'),U=sum(choice=='U'),
                        coverage=np.mean(choice!='U'),paid=served[...,1].mean(),
                        success=served[...,0].mean(),gain=gains.mean(),lo=lo,hi=hi,
                        benefit=sum(gains>1e-9),harm=sum(gains<-1e-9),
                        per72=gains.sum()/72 if anchor=='now' else '')
                table['policies'].append(packed(**row))
                for axis in ['kind','cap','slack']:
                    vals=np.array([str(z[axis]) if axis!='slack' else
                             ('0' if z[axis]==0 else '1-3' if z[axis]<=3 else '4+') for z in xx])
                    for group in sorted(set(vals)):
                        sub=vals==group
                        table['groups'].append(packed(scheme=scheme,group=anchor,model=model,axis=axis,
                             level=group,n=sub.sum(),gain=gains[sub].mean(),I=sum(choice[sub]=='I'),
                             W=sum(choice[sub]=='W'),U=sum(choice[sub]=='U'),C=sum(choice[sub]=='C')))
            for other in ['continue','slack_rule','risk_rule','write','wait','simple','room']:
                diff=totals['full']-totals[other]
                lo,hi=ci(boot,diff)
                table['versus'].append(packed(scheme=scheme,group=anchor,other=other,n=len(ix),
                     gain=diff.mean(),lo=lo,hi=hi,benefit=(diff>1e-9).sum(),loss=(diff< -1e-9).sum()))
