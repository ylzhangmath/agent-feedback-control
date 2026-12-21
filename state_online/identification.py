"""Pair two worlds that cannot be distinguished by the allowed probes."""
import argparse
import numpy as np
from cases6 import OUT,load,save
from engine import Belief,Adaptive,optimize,ONLINE,stopping_risk,POPCOUNT
from stream6 import generate,N

def run(check):
    data=load(OUT/'cases.jsonl')
    assert all(r['mask']==0 for r in data if r['group'] in ('R','H'))
    old=generate(data)[3]
    rng=np.stack([np.random.default_rng(88510+s).random(256) for s in range(N)],axis=1)
    profiles=[('rare',.1),('common',.9)]
    records=[]
    for arm in ('partial','online'):
        n=2*N
        learner=Adaptive(old,np.full(n,'partial')) if arm=='partial' else Belief(old,np.full(n,ONLINE))
        obs=np.zeros(n,dtype=int)
        all_stats=[]
        for t in range(256):
            p,q=learner.get()
            plan=optimize(p,q,np.full(n,4),np.zeros(n))
            seen=plan.order.sum(axis=1)
            risk=stopping_risk(p,q,seen,obs)
            if arm=='partial':
                assert all(np.array_equal(z[:N],z[N:]) for z in (p,q,plan.order,plan.direct,risk))
            y=np.concatenate([rng[t]<rate for _,rate in profiles])
            success=plan.direct==y
            net=success.astype(float)-.02*POPCOUNT[seen]-.04*plan.direct-.20*(plan.direct&~y)
            if arm=='partial':
                learner.feedback(np.zeros(n,dtype=bool),seen,obs,np.zeros(n,dtype=bool))
            else:
                learner.feedback(success==plan.direct,seen,obs,np.ones(n,dtype=bool))
            all_stats.append(np.stack([p,risk,plan.direct,success,net,(risk-y)**2],axis=1))
        matrix=np.stack(all_stats).reshape(256,2,N,-1)
        for ix,(name,rate) in enumerate(profiles):
            for label,span in [('first32',slice(0,32)),('last32',slice(-32,None)),('all',slice(None))]:
                avg=matrix[span,ix].mean(axis=(0,1))
                records.append(dict(method=arm,world=name,rate=rate,period=label,
                               **dict(zip(('prior','risk','restore','success','net','brier'),avg))))
    save(OUT,'identification.csv',records,check)
    for row in records:
        if row['period']=='last32':print(row)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    run(ap.parse_args().check)
