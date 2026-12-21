"""Deploy policies by revealing observations only after the chosen probe."""
from collections import Counter,defaultdict
from itertools import product
from math import fsum
import argparse
from fixtures import OUT,DOMAIN,L,dataset,load,emit,save
from controller import Controller,Price,risk,prior_profiles,best

METHODS=('no_test','fixed','independent','greedy','optimal','oracle')
METRICS=('success','net','tests','restore','undo','miss','writes','p_stop','brier')

def rollout(r,ctrl,b,method,scope='ready'):
    flags=r['signals']
    m=int(flags['I'])+int(flags['D'])
    if scope=='ready': assert m==0 and flags['E']
    hist=[]
    remaining=b-m
    if remaining<0 or not flags['E']:
        p=float(flags['E'])*risk(ctrl.initial)
        act='K'
    elif method=='oracle':
        p=float(r['bad'])
        act='R' if p and remaining else 'K'
    else:
        while True:
            if hist and hist[-1][1]:
                # A real mismatch with trusted reference proves error, including unseen kinds.
                p,act=1.,'R'
            else:
                p,act=ctrl.decide(method,remaining,tuple(hist))
            if not isinstance(act,int):break
            assert remaining>=2 and act in DOMAIN
            hist.append((act,act in r['hits']))
            remaining-=1
    assert act in ('R','K')
    actions=''.join(k for k in 'IED' if (act=='R' if k=='E' else flags[k])) if b>=m else ''
    assert len(actions)+len(hist)<=b
    outcome=r['paths'][actions or '-']
    net=outcome['keep']-len(hist)*ctrl.cost.test-(act=='R')*ctrl.cost.write-ctrl.cost.harm*outcome['undo']
    vals=(outcome['keep'],net,len(hist),int(act=='R'),outcome['undo'],int(bool(outcome['wrong'])),
          len(actions),p,(p-r['bad'])**2)
    return dict(id=r['id'],history=hist,action=act,repairs=actions or '-',bad=r['bad'],**dict(zip(METRICS,vals)))

def weights(rows,scope,prior):
    groups=Counter(r['code'][0] for r in rows)
    bad=groups['B']+groups['N']
    q=prior/100.
    for r in rows:
        if r['code']=='C': yield 1/(3*groups['C'])
        else:yield (1. if scope=='ready' else 2/3)*(q/bad if r['bad'] else (1-q)/groups['R'])

def evaluate(rows,ctrl,prior,b,method,scope='ready',details=None):
    if scope=='ready':
        rows=[r for r in rows if r['signals']['E'] and not r['signals']['I'] and not r['signals']['D']]
    ws=list(weights(rows,scope,prior))
    assert abs(fsum(ws)-1)<1e-10
    stats=defaultdict(list)
    for r,w in zip(rows,ws):
        z=rollout(r,ctrl,b,method,scope)
        for k in METRICS: stats[k].append(z[k]*w)
        if details is not None:
            details.append(dict(scope=scope,method=method,budget=b,weight=w,**z))
    return {k:fsum(v) for k,v in stats.items()}

def boundary(ctrl,b):
    # One branch per observed negative, positive triggers certain repair.
    hist=[]
    while True:
        w=ctrl.posterior(hist)
        vals=ctrl.options(w,b-len(hist))
        top=best(vals)
        tests=[q for q in vals if isinstance(q.action,int)]
        nxt=best(tests) if tests else None
        yield dict(p=risk(w),left=b-len(hist),passed='|'.join(str(x) for x,f in hist) or '-',
                   keep=vals[0].value,repair=vals[1].value if len(vals)>1 else '',
                   best_probe=nxt.action if nxt else '',probe_net=nxt.value if nxt else '',
                   selected=top.action,net=top.value)
        if not isinstance(top.action,int):break
        hist.append((top.action,False))

def run(folder,verify):
    data=load(folder/'trials.jsonl')
    known=dataset(data)
    m=prior_profiles(known)
    c=Controller(m)
    primary,details=[],[]
    for scope,b,method in product(('ready','overall'),range(7),METHODS):
        z=evaluate(known,c,50,b,method,scope,details)
        if method=='optimal' and scope=='ready':
            assert abs(z['net']-c.solve(c.initial,b).value)<1e-10
        primary.append(dict(scope=scope,budget=b,method=method,**z))
    emit(folder/'rollouts.jsonl',details,verify)
    curve=[]
    for prior in range(1,100):
        cc=Controller(m,prior=prior)
        for b in range(1,7):
            row=next(boundary(cc,b))
            curve.append(dict(prior=prior,budget=b,**row))
    prices=[]
    for prior,test,harm in product((5,10,25,50,75,80,90,95),(0,.01,.02,.05,.10,.20,.35),(0,.2,1.)):
        ctrl=Controller(m,Price(test,.04,harm),prior=prior)
        for b in (1,2,3,4):
            z=next(boundary(ctrl,b))
            prices.append(dict(prior=prior,test=test,harm=harm,budget=b,**z))
    trajectory=[]
    for b in range(1,7):
        trajectory.extend(dict(budget=b,**r) for r in boundary(c,b))
    miss=[]
    priors=(5,10,25,50,75,80,90,95)
    for assumed in priors:
        cc=Controller(m,prior=assumed)
        for truth,b in product(priors,range(1,5)):
            z=evaluate(known,cc,truth,b,'optimal')
            oracle=next(x['net'] for x in curve if x['prior']==truth and x['budget']==b)
            miss.append(dict(fitted=assumed,actual=truth,budget=b,decision=cc.solve(cc.initial,b).action,
                             regret_pp=100*(oracle-z['net']),**z))
    shifted=[]
    for train,test in [('known','known'),('known','shift'),('mix','shift'),('shift','shift'),
                       ('mix','known'),('known','mix'),('mix','mix')]:
        trainrows=dataset(data,train)
        testrows=dataset(data,test)
        cc=Controller(prior_profiles(trainrows))
        for b in range(1,7):
            z=evaluate(testrows,cc,50,b,'optimal')
            shifted.append(dict(train=train,test=test,budget=b,**z))
    transfer=[]
    for j in range(1,7):
        code='B'+str(j)
        cc=Controller(prior_profiles([r for r in known if r['code']!=code]))
        filtered=[r for r in known if r['code'][0]=='R' or r['code']==code]
        for b in range(1,7):
            z=evaluate(filtered,cc,50,b,'optimal')
            transfer.append(dict(heldout=code,budget=b,**z))
    witness=[]
    for x in (39,97):
        w=c.posterior([(x,False)])
        p=risk(w)
        for y in DOMAIN:
            hit=sum(c.masses(w,y))/(100*sum(w))
            q=1-p+hit*(1-c.cost.write)-c.cost.test
            witness.append(dict(passed=x,p=p,probe=y,detect=hit,net=q,optimal=int(abs(q-c.solve(w,2).value)<1e-10)))
    for name,rows in [('primary',primary),('frontier',curve),('prices',prices),('trace',trajectory),
                      ('prior_shift',miss),('transfer',shifted),('heldout',transfer),('witness',witness)]:
        save(folder,name+'.csv',rows,verify)
    for b in range(1,7):
        print('b',b,*[f"{z['method']} {z['success']:.3f}/{z['net']:.3f}/{z['tests']:.2f}" for z in primary
                       if z['scope']=='ready' and z['budget']==b])
    for b in range(1,5):
        print('first action b',b,[(r['prior'],r['selected']) for j,r in enumerate(curve)
              if r['budget']==b and (r['prior']==1 or curve[j-6]['selected']!=r['selected'])])

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    run(OUT,ap.parse_args().check)
