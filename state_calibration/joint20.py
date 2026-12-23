"""Conditional log-linear probabilities on a prefix-specific support, with calibrated tilts."""
from collections import deque
import numpy as np
from cohorts import risk
from events import BLOCKS,OFFSET,READ,G,H,L,F3,F10,F20,F,T

MODELS=['repair','simple','joint','temp','bias','history']


def minimize(fn,start,tol=2e-6):
    """Deterministic limited-memory BFGS with Armijo backtracking."""
    theta=start.copy()
    value,grad=fn(theta)
    mem=deque(maxlen=12)
    for it in range(301):
        norm=abs(grad).max()
        if norm<tol:
            return theta,(it,norm)
        q=grad.copy()
        updates=[]
        gamma=1.
        for s,y,rho in reversed(mem):
            a=rho*(s@q)
            updates.append(a)
            q-=a*y
        if mem:
            s,y,rho=mem[-1]
            gamma=(s@y)/(y@y)
        direction=gamma*q
        for (s,y,rho),a in zip(mem,reversed(updates)):
            direction+=s*(a-rho*(y@direction))
        slope=grad@direction
        assert slope>0
        step=1.
        while True:
            proposed=theta-step*direction
            v,g=fn(proposed)
            if np.isfinite(v) and v<=value-.0001*step*slope:
                break
            step*=.5
            assert step>1e-12
        s=proposed-theta
        y=g-grad
        if s@y>1e-14:
            mem.append((s,y,1/(s@y)))
        theta,value,grad=proposed,v,g
    raise ArithmeticError(('convergence',norm))


def distribution(scores,mask):
    z=np.where(mask,scores,-np.inf)
    z-=z.max(axis=1,keepdims=True)
    np.exp(z,out=z)
    z/=z.sum(axis=1,keepdims=True)
    return z


def likelihood(logits,mask,code,w):
    q=distribution(logits,mask)
    target=(np.arange(len(q)),code)
    nll=-(w@np.log(q[target]))
    q[target]-=1
    q*=w[:,None]
    return nll,q


def fit(x,mask,code,w):
    width,K=x.shape[1],mask.shape[1]
    alpha=np.full((width,1),.005)
    alpha[0]=.001

    def objective(theta):
        beta=theta.reshape(width,K)
        nll,delta=likelihood(x@beta,mask,code,w)
        reg=alpha*beta
        return nll+.5*np.sum(beta*reg),(x.T@delta+reg).ravel()
    theta,stats=minimize(objective,np.zeros(width*K))
    return theta.reshape(width,K),stats


def tilt(scores,param):
    scaled=scores*np.exp(param[0])
    if len(param)>1:
        scaled+=OFFSET@param[1:]
    return scaled


def calibrate(scores,mask,code,w,groups,bias):
    size=1+OFFSET.shape[1] if bias else 1
    prior=np.full(size,2./groups)
    prior[0]=1./groups

    def loss(param):
        v,delta=likelihood(tilt(scores,param),mask,code,w)
        g=np.empty_like(param)
        g[0]=np.exp(param[0])*np.sum(delta*scores)
        if bias:
            g[1:]=delta.sum(axis=0)@OFFSET
        return v+.5*(prior*param)@param,g+prior*param
    return minimize(loss,np.zeros(size),tol=1e-7)


def standard(d,train,keys):
    x=np.column_stack([d.x[k] for k in keys]).astype(float)
    x=x[:,np.ptp(x[train],axis=0)>0]
    w=d.weight(train)
    mu=w@x[train]
    sd=np.maximum(.05,np.sqrt(w@((x[train]-mu)**2)))
    return np.column_stack([np.ones(len(x)),np.clip((x-mu)/sd,-6,6)])


def regress(d,x,train,test):
    out=np.zeros((len(test),8))
    for j in [G,L,F3,F10,F20,F,T]:
        ids=train[d.meta['floor'][train]==0] if j==L else train
        if not len(ids):
            continue
        beta,_=risk.logistic(x[ids],d.truth[ids,j],d.weight(ids),.005)
        out[:,j]=risk.prob(x[test]@beta)
    out[d.meta['floor'][test]==1,L]=0
    out[:,H]=1-out[:,G]-out[:,L]
    return out


def repair(raw,remaining,absorbing):
    q=raw.copy()
    total=np.maximum(1.,q[:,G]+q[:,L])
    q[:,G]/=total
    q[:,L]/=total
    q[:,H]=np.maximum(0,1-q[:,G]-q[:,L])
    for j,b in [(F3,3),(F10,10),(F20,20)]:
        rows=remaining<=b
        if rows.any():
            q[rows,j:F+1]=q[rows,j:F+1].mean(axis=1,keepdims=True)
    q[:,F3:F+1]=np.maximum.accumulate(q[:,F3:F+1],axis=1)
    q[:,T]=q[:,F] if absorbing else np.minimum(q[:,T],q[:,F])
    return q


def probabilities(d):
    pools={k:np.zeros_like(d.truth) for k in ['raw']+MODELS}
    assigned=np.zeros(len(d.code),int)
    fits=[]
    for fold,(train,cal,test) in d.splits():
        assigned[test]+=1
        start=dict(part=d.p,fold=fold)
        for name,idx in [('train',train),('cal',cal),('test',test)]:
            start[name]=len(idx)
            start[name+'_tasks']=len(set(d.cluster[idx]))
        for name,keys in BLOCKS.items():
            x=standard(d,train,keys)
            if name=='joint':
                raw=regress(d,x,train,test)
                pools['raw'][test]=raw
                pools['repair'][test]=repair(raw,d.left[test],d.p=='A')
            coef,stats=fit(x[train],d.mask[train],d.code[train],d.weight(train))
            score=x[test]@coef
            jobs=[(name,np.zeros(1),stats)]
            if name=='joint':
                for use_bias in (False,True):
                    param,quality=calibrate(x[cal]@coef,d.mask[cal],d.code[cal],d.weight(cal),
                                            start['cal_tasks'],use_bias)
                    jobs.append(('bias' if use_bias else 'temp',param,quality))
            for model,param,(iters,grad) in jobs:
                q=distribution(tilt(score,param),d.mask[test])
                assert np.allclose(q.sum(axis=1),1.) and np.all(q>=0) and not np.any(q[~d.mask[test]])
                pools[model][test]=q@READ
                fits.append(dict(**start,model=model,width=x.shape[1]-1,iters=iters,
                  maxgrad=round(float(grad),9),scale=round(float(np.exp(param[0])),8),
                  bias=' '.join(f'{v:.7f}' for v in param[1:])))
    ids=np.flatnonzero(assigned)
    assert np.all(assigned==(d.fold==2 if d.p in 'ABCM' else 1))
    return ids,pools,fits


def conflicts(d,ids,p):
    """Check necessary marginal conditions; masked joint methods also carry a support certificate."""
    eps=1e-6
    a=p[ids]
    b=d.left[ids]
    g,h,l,f3,f10,f20,hit,term=a.T
    trend=(np.min(a[:,:3],axis=1)<-eps)|(abs(g+h+l-1)>eps)
    floor=(d.meta['floor'][ids]==1)&(l>eps)
    order=(np.min(np.diff(a[:,F3:F+1],axis=1),axis=1)<-eps)
    horizon=((b<=3)&(abs(f3-hit)>eps))|((b<=10)&(abs(f10-hit)>eps))|((b<=20)&(abs(f20-hit)>eps))
    endpoint=term>hit+eps
    if d.p=='A':
        endpoint|=abs(term-hit)>eps
    endpoint|=(b==1)&(abs(term-hit)>eps)
    cross=np.zeros(len(ids),bool)
    if d.p!='O':
        cross|=(b<=10)&(term>g+eps)
        if d.p=='A':
            cross|=f10>g+eps
        one=d.meta['one'][ids]==1
        cross|=one&((g>f10+eps)|((b<=10)&(g>term+eps)))
    flags=dict(trend=trend,floor=floor,ordering=order,equal_horizons=horizon,endpoint=endpoint,cross=cross)
    return dict(n=len(ids),**{k:int(v.sum()) for k,v in flags.items()},
                violations=int(np.any(list(flags.values()),axis=0).sum()))
