"""Batched, deterministic finite-horizon optimization and streaming update.

One state per independent controller. No trial ID, current label or regime is a
parameter of the prediction API. Scores are expressed relative to a win of 1.
"""
import numpy as np
from cases6 import X
from typing import NamedTuple

S=1<<len(X)
ALL=S-1
MASK=np.arange(S)
POPCOUNT=np.array([int(i).bit_count() for i in MASK])
BIT=1<<np.arange(8)
COST=.02
DECAY=.97
OLD='frozen'
POOL='reserve'
RATE='rate'
ONLINE='online'
HARD='robust'
EXP='explore'
BOTH='both'
IDEAL='informed'
METHODS=(OLD,POOL,RATE,ONLINE,HARD,EXP,BOTH,IDEAL)
BUDGETS=(1,2,3,4,6)
PRIOR=.75
RHO=.10
EPS=.15

def reserve(q):
    out=PRIOR*q+.10*(.2**POPCOUNT)*(.8**(8-POPCOUNT))
    out[BIT]+=.15/8
    assert np.isclose(out.sum(),1)
    return out

def coverage(q):
    # Hit probability for every subset S, conditional on an error.
    n=len(q)
    a=q.copy()
    for i in range(8):
        view=a.reshape(n,-1,2,1<<i)
        view[:,:,1,:]+=view[:,:,0,:]
    return np.clip(1-a[:,::-1],0.,1.)

SETS={k:MASK[POPCOUNT==k] for k in range(1,8)}
PREDS={k:np.array([[s^a for a in BIT[::-1] if s&a] for s in SETS[k]]) for k in SETS}
LOW=np.array([(int(i)&-int(i)) for i in MASK])
BIT_ID=np.full(S,-1,dtype=int)
BIT_ID[BIT]=np.arange(8)

class Plans(NamedTuple):
    order:np.ndarray
    direct:np.ndarray
    score:np.ndarray

def optimize(p,q,b,delta):
    """Choose a deterministic plan maximizing worst-case net utility, not a
    stochastic minimax policy. delta sets both radius on p and contamination of q.
    """
    n=len(p)
    i=np.arange(n)
    low=np.maximum(p-delta,0.)
    high=np.minimum(p+delta,1.)
    keep=1-high
    restore=1.2*low-.24
    direct=restore>keep+1e-11
    score=np.maximum(keep,restore)
    cap=int(np.max(b))-1
    order=np.zeros((n,max(0,cap)),dtype=np.int16)
    if cap==0:
        return Plans(order,direct,score)
    assert 1<=cap<=7
    c=coverage(q)
    prefix=np.zeros_like(c)
    before=np.zeros_like(c,dtype=np.uint8)
    chosen=np.zeros(n,dtype=int)
    # prefix[S] is the maximal sum of proper-prefix coverages over orders of S.
    # A detected error is always restored. A plan restoring even after all tests
    # pass is dominated by direct restore, so only all-pass -> keep plans remain.
    for k in range(1,cap+1):
        s=SETS[k]
        if k>1:
            var=PREDS[k]
            best_val=prefix[:,var[:,0]]+c[:,var[:,0]]
            best_id=np.broadcast_to(var[:,0],best_val.shape).copy()
            for j in range(1,k):
                tmp=prefix[:,var[:,j]]+c[:,var[:,j]]
                better=tmp>best_val+1e-11
                np.copyto(best_val,tmp,where=better)
                np.copyto(best_id,np.broadcast_to(var[:,j],best_id.shape),where=better)
            prefix[:,s]=best_val
            before[:,s]=best_id
        gain=.96*c[:,s]+COST*prefix[:,s]
        index=np.argmax(np.round(gain,11),axis=1)
        candidate=s[index]
        slope=(1-delta)*gain[i,index]-1
        value=1-COST*k+np.minimum(low*slope,high*slope)
        take=(value>score+1e-11)&(b>=k+1)
        direct[take]=False
        chosen[take]=candidate[take]
        score[take]=value[take]
    while chosen.any():
        active=i[chosen>0]
        current=chosen[active]
        parent=before[active,current].astype(int)
        order[active,POPCOUNT[current]-1]=current^parent
        chosen[active]=parent
    return Plans(order,direct,score)

def explore(plans,b,coin,random_rank,explorers):
    """One random off-plan probe, never outside the hard deployment budget."""
    eligible=np.flatnonzero((coin<EPS)&(b>1)&explorers)
    order=plans.order.copy()
    direct=plans.direct.copy()
    flag=np.zeros(len(b),dtype=bool)
    if eligible.size:
        rem=ALL^np.sum(order[eligible],axis=1)
        rank=np.floor(random_rank[eligible]*POPCOUNT[rem]).astype(int)
        for j in range(1,8):
            rem=np.where(rank>=j,rem^LOW[rem],rem)
        order[eligible,1:]=order[eligible,:-1]
        order[eligible,0]=LOW[rem]
        for j in range(1,order.shape[1]):
            order[eligible[b[eligible]<=j+1],j]=0
        direct[eligible]=False
        flag[eligible]=True
    return Plans(order,direct,plans.score),flag

class Belief:
    def __init__(self,old,methods,decay=DECAY):
        self.methods=methods
        self.decay=decay
        n=len(methods)
        self.warm=reserve(old)
        self.prior=np.where((methods==OLD)[:,None],old,self.warm)
        self.explore=np.isin(methods,[EXP,BOTH])
        self.risk_update=np.isin(methods,[RATE,ONLINE,HARD,EXP,BOTH])
        self.mask_update=self.risk_update & (methods!=RATE)
        self.radius=RHO*np.isin(methods,[HARD,BOTH])
        self.bad=np.zeros(n)
        self.good=np.zeros(n)
        self.memory=np.zeros((n,S))
    def get(self):
        p=(3+self.bad)/(6+self.bad+self.good)
        q=2*self.prior+self.memory
        return p,q/q.sum(axis=1,keepdims=True)
    def feedback(self,recovered,observed,hit,labels):
        # None of the following receives an unrevealed label, hit or future time.
        doing=labels&self.risk_update
        self.bad*=self.decay
        self.good*=self.decay
        self.bad+=doing&recovered
        self.good+=doing&~recovered
        rows=np.flatnonzero(doing & recovered & self.mask_update & (observed!=0))
        if len(rows):
            plausible=(MASK & observed[rows,None])==hit[rows,None]
            likelihood=(2*self.prior[rows]+self.memory[rows])*plausible
            add=likelihood/likelihood.sum(axis=1,keepdims=True)
        self.memory*=self.decay
        if len(rows):
            self.memory[rows]+=add

def stopping_risk(p,q,seen,hit):
    # Truth is unknown. A negative transcript rules out profiles that would alarm.
    mass=np.einsum('ij,ij->i',q,(MASK & seen[:,None])==0)
    return np.where(hit!=0,1.,p*mass/(1-p+p*mass))

class Adaptive:
    """Finite-memory online filters with feedback-dependent mixture weights."""
    def __init__(self,old,methods):
        self.methods=methods
        self.filters=[Belief(old,np.full(len(methods),ONLINE),r) for r in (.85,.97,.995)]
        self.weights=np.full((len(methods),3),1/3.)
        self.explore=methods=='partial_ex'
        self.radius=.1*(methods=='mix_robust')
        self.partial=np.isin(methods,['partial','partial_ex'])
    def get(self):
        split=[bel.get() for bel in self.filters]
        self.p=np.stack([a for a,_ in split],axis=1)
        self.q=np.stack([a for _,a in split],axis=1)
        weight=self.weights.copy()
        for name,index in (('fast',0),('slow',2),('surprise',1),('partial',1),('partial_ex',1)):
            weight[self.methods==name]=np.eye(3)[index]
        p=(weight*self.p).sum(axis=1)
        q=np.einsum('ij,ijk->ik',weight*self.p,self.q)/p[:,None]
        return p,q
    def feedback(self,recovered,obs,hit,visible):
        # Immediate post-delivery update only. For partial arms the evaluator
        # transmits NO terminal label, only the observed probe transcript.
        assert not visible[self.partial].any() and not recovered[self.partial].any()
        plausible=((MASK & obs[:,None])==hit[:,None])
        pred=np.einsum('ijk,ik->ij',self.q,plausible)
        joint=self.p*pred
        likelihood=np.where(visible[:,None],np.where(recovered[:,None],joint,1-self.p),
                            joint+(hit[:,None]==0)*(1-self.p))
        self.weights*=likelihood
        self.weights=.97*self.weights/self.weights.sum(axis=1,keepdims=True)+.01
        for j,bel in enumerate(self.filters):
            b=np.where(visible,recovered.astype(float),joint[:,j]/likelihood[:,j])
            learned=visible|(obs!=0)
            bel.bad[:]=bel.bad*bel.decay+b*learned
            bel.good[:]=bel.good*bel.decay+(1-b)*learned
            bel.memory*=bel.decay
            ix=np.flatnonzero((obs!=0)&(b>0))
            if len(ix):
                bel.memory[ix]+=self.q[ix,j]*plausible[ix]*(b[ix]/pred[ix,j])[:,None]
