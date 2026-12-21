"""Model misspecification and exact enumeration of independent noisy observations."""
import argparse
from math import fsum
from itertools import product
from collections import Counter
from controller import Controller,prior_profiles,risk
from fixtures import DOMAIN,L,OUT,load,save,dataset
from study import evaluate, boundary

def with_reserve(m,pct):
    if not pct:return m
    # Prior over possible unseen input regions. The trigger locations use no observations.
    h=Counter({k:v*(100-pct)*6 for k,v in m.items()})
    for lo,hi in zip((0,4,8,16,32,64),(4,8,16,32,64,128)):
        h[tuple(x for x in DOMAIN if lo<x<=hi)]+=sum(m.values())*pct
    return h

def noisy(model,policy,b,observed_flip,tree,params):
    # True latent type stays fixed. Different calls get independent channel errors.
    def walk(w,truth,left,path,mass,totals):
        q=model.solve(w,left) if policy!='greedy' else model.solve(w,min(2,left))
        a=q.action
        if tree is not None:
            tree.append(dict(**params,history=L.pack(path),left=left,estimated_p=risk(w),true_p=risk(truth),
                             choice=a,prob=mass,value=q.value))
        if a in ('K','R'):
            p=risk(truth); est=risk(w)
            rate=p if a=='R' else 1-p
            undo=(1-p) if a=='R' else 0.
            net=rate-len(path)*model.cost.test-(a=='R')*model.cost.write-undo*model.cost.harm
            vals=(1,rate,net,len(path),int(a=='R'),undo,est**2*(1-p)+(1-est)**2*p)
            totals.append(tuple(mass*v for v in vals))
        else:
            assert left>=2
            for flag in (True,False):
                tw=tuple(v*(100-observed_flip if flag==bool(d) else observed_flip)
                         for d,v in zip(model.pattern[a],truth))
                chance=sum(tw)/(100*sum(truth))
                if chance:
                    walk(model.update(w,a,flag),tw,left-1,path+[(a,int(flag))],mass*chance,totals)
    totals=[]
    walk(model.initial,model.initial,b,[],1.,totals)
    cols=[fsum(c) for c in zip(*totals)]
    assert abs(cols[0]-1)<1e-10
    if policy=='aware':
        assert abs(cols[2]-model.solve(model.initial,b).value)<1e-10
    return dict(**params,**dict(zip(('success','net','tests','restore','undo','brier'),cols[1:])))

def run(folder,verify):
    raw=load(folder/'trials.jsonl')
    known=dataset(raw)
    m=prior_profiles(known)
    results,detail=[],[]
    for prior in (10,50,90):
        aware=Controller(m,flip=5,prior=prior)
        blind=Controller(m,prior=prior)
        for b,policy in product(range(1,7),('blind','greedy','aware')):
            info=dict(prior=prior,budget=b,model=policy)
            results.append(noisy(blind if policy=='blind' else aware,policy,b,5,
                           detail if policy=='aware' else None,info))
        aware.solve.cache_clear()
        aware.options.cache_clear()
    reserve=[]
    for pct in (0,10,25,50):
        model=Controller(with_reserve(m,pct))
        for test,b in product(('known','shift'),range(1,7)):
            path=list(boundary(model,b))
            actions=','.join(str(z['selected']) for z in path)
            result=evaluate(dataset(raw,test),model,50,b,'optimal')
            reserve.append(dict(reserve=pct,test=test,budget=b,all_pass=actions,**result))
    planning=[]
    for prior in (5,10,25,50,75,80,90,95):
        ctrl=Controller(m,prior=prior)
        for b,method in product(range(1,7),('no_test','greedy','optimal')):
            z=evaluate(known,ctrl,prior,b,method)
            planning.append(dict(prior=prior,budget=b,method=method,first=ctrl.decide(method,b,[])[1],**z))
    for file,rows in [('noise',results),('noise_tree',detail),('reserve',reserve),('planning',planning)]:
        save(folder,file+'.csv',rows,verify)
    for r in reserve:
        if r['budget'] in (4,6):
            print(r['reserve'],r['test'],r['budget'],r['all_pass'],round(r['success'],4),round(r['net'],4))
    for r in results:
        if r['budget']==4 and r['prior']==50:print(r)
    for r in detail:
        if r['budget']==3 and r['prior']==10:print(r)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    run(OUT,ap.parse_args().check)
