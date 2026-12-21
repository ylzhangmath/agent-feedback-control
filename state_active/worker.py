"""Offer Qwen the same proposed test, with or without Bellman action values."""
from pathlib import Path
from collections import Counter
from math import fsum
from itertools import product
import argparse,time
from fixtures import OUT,PREV,L,load,save,emit,dataset
from controller import Controller,prior_profiles,best,risk
from agent import Local,Policy

def render(ctrl,w,b,menu,values):
    choices=ctrl.options(w,b)
    tests=[x for x in choices if isinstance(x.action,int)]
    opts={'K':'Keep the current edit and deliver.','R':'Restore the tested archive and deliver.'}
    if tests:
        t=best(tests)
        sens=sum(v*h for v,h in zip(w,ctrl.pattern[t.action]))/sum(w[1:])
        opts['T']=f'Run one test. It detects {100*sens:.3f}% of remaining errors and has no false alarms.'
    order=''.join(opts)
    if menu: order=order[::-1]
    msg=(f'The configuration and dependencies are ready. Remaining steps: {b}. '
         f'Probability the edited formula is wrong: {100*risk(w):.3f}%. '
         'Maximize expected net reward. Keeping earns 1 if the edit is correct and 0 otherwise. '
         'Restoring earns 1 if the edit is wrong and -0.20 otherwise, minus 0.04 in either case. '
         'A test costs 0.02 and one step. After testing you can decide again.\n')
    if values: msg+='Scores are expected net rewards assuming optimal later choices.\n'
    lines=[]
    for j,a in enumerate(order):
        q=next((v.value for v in choices if v.action==a),None)
        if a=='T': q=t.value
        lines.append(f'{chr(65+j)}. {opts[a]}'+(f' Score {q:+.5f}.' if values else ''))
    return msg+'\n'.join(lines),order,t.action if tests else None

def run(folder,model):
    folder.mkdir(exist_ok=True,parents=True)
    pol=Policy(folder,Local(model) if model else None)
    assert L.read(folder/'model.json')==L.read(PREV/'results'/'model.json')
    data=dataset(load(OUT/'trials.jsonl'))
    profiles=prior_profiles(data)
    rows=[r for r in data if r['signals']['E'] and not r['signals']['I'] and not r['signals']['D']]
    logs,metrics=[],[]
    started=time.monotonic()
    for prior in (10,50,90):
        ctrl=Controller(profiles,prior=prior)
        for b,advise,menu in product(range(1,7),(0,1),(0,1)):
            params=dict(prior=prior,budget=b,values=advise,menu=menu)
            totals=[]
            def walk(w,left,history,active,prob,ids):
                msg,options,test=render(ctrl,w,left,menu,advise)
                h,dist=pol.score(msg,options)
                logs.append(dict(**params,history=history,decision=h,test=test,p=risk(w),
                                 optimal=ctrl.solve(w,left).action))
                for action,chance in dist.items():
                    if action=='T':
                        assert left>=2
                        for flag in (False,True):
                            sub=[r for r in active if (test in r['hits'])==flag]
                            if sub:
                                walk(ctrl.update(w,test,flag),left-1,history+[(test,flag)],sub,prob*chance,ids+[h])
                    else:
                        for r in active:
                            pr=prob*chance*(prior if r['bad'] else 100-prior)/3600
                            a='E' if action=='R' else '-'
                            z=r['paths'][a]
                            tests=len(history)
                            net=z['keep']-.02*tests-.04*(a=='E')-.20*z['undo']
                            v=(1,z['keep'],net,tests,int(a=='E'),z['undo'],tests+1,
                               sum(pol.cache[x]['tokens'] for x in ids+[h]))
                            totals.append(tuple(x*pr for x in v))
            walk(ctrl.initial,b,[],rows,1.,[])
            scores=[fsum(c) for c in zip(*totals)]
            assert abs(scores[0]-1)<1e-10
            metrics.append(dict(**params,**dict(zip(('success','net','tests','restore','undo','calls','tokens'),scores[1:])),
                                optimum=ctrl.solve(ctrl.initial,b).value))
        print('prior',prior,'distinct inputs',len(pol.used),'seconds',round(time.monotonic()-started,2),flush=True)
    for prior,b,advise in product((10,50,90),range(1,7),(0,1)):
        pair=[r for r in metrics if (r['prior'],r['budget'],r['values'])==(prior,b,advise)]
        assert len(pair)==2
        avg={k:(pair[0][k]+pair[1][k])/2 for k in ('success','net','tests','restore','undo','calls','tokens')}
        metrics.append(dict(pair[0],menu='mean',**avg))
    assert pol.used==set(pol.cache)
    emit(folder/'choices.jsonl',logs,model is None)
    save(folder,'worker.csv',metrics,model is None)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--model',type=Path)
    ap.add_argument('--out',type=Path,default=OUT)
    args=ap.parse_args()
    run(args.out,args.model)
