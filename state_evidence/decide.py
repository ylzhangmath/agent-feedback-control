"""Exact finite-distribution optimisation. Visibility is enforced by partitioning before acting."""
from collections import defaultdict
from itertools import product
from typing import NamedTuple
import argparse
from lab4 import L,BITS,MASKS,OUT,load,save,PANELS,SUITES,suite,status
from control import size

class Score(NamedTuple):
    wins:int=0
    writes:int=0
    spent:int=0
    inputs:int=0
    undo:int=0
    calls:int=0
    def rank(self):
        return self.wins,-self.writes,-self.spent,-self.inputs,-self.calls

def combine(items):
    return Score(*(sum(col) for col in zip(*items)))

def buckets(rows,key):
    grouped=defaultdict(list)
    for r in rows:
        grouped[key(r)].append(r)
    return dict(sorted(grouped.items()))

def observe(r,mode,n,mask='IED'):
    if mode=='oracle':
        e=r['code']
    elif mode in ('batch','blocks'):
        e=status(r,0)
    else:
        e=status(r,n,mode=='binary')
    obs={'I':str(int(r['signals']['I'])),'D':str(int(r['signals']['D'])),'E':e}
    return '/'.join(obs[k] for k in mask if k!='-') or '-'

def score(rows,y,a):
    return Score(sum(r['paths'][a][y] for r in rows),size(a)*len(rows),0,0,
                 sum(r['paths'][a]['undo'] for r in rows))

def leaf(rows,y,b):
    return max(((score(rows,y,a),a) for a in MASKS if size(a)<=b),key=lambda q:q[0].rank())

def use(r,k,mode):
    receipt=r['probes'][str(k)]
    samples=len(receipt['observed'])
    cost=1 if mode=='batch' else (samples+3)//4
    return receipt['result']+'/'+str(cost),cost,samples

def branch(rows,y,b,mode,n):
    options=[leaf(rows,y,b)]
    if mode in ('batch','blocks') and rows[0]['signals']['E']:
        for k in PANELS:
            if k>n or (1 if mode=='batch' else (k+3)//4)>b:
                continue
            parts=buckets(rows,lambda r:use(r,k,mode)[0])
            totals=[]
            policy={}
            for result,g in parts.items():
                cost=use(g[0],k,mode)[1]
                z,a=leaf(g,y,b-cost)
                totals.append(z._replace(spent=cost*len(g),inputs=sum(use(x,k,mode)[2] for x in g),calls=len(g)))
                policy[result]=a
            options.append((combine(totals),dict(panel=k,actions=policy)))
    return max(options,key=lambda pair:pair[0].rank())

def optimize(data,y,b,mode,n,mask='IED'):
    groups=buckets(data,lambda r:observe(r,mode,n,mask))
    tables={key:branch(g,y,b,mode,n) for key,g in groups.items()}
    z=combine(x[0] for x in tables.values())
    info=dict(budget=b,mode=mode,cap=n,mask=mask,**{k:v/len(data) for k,v in z._asdict().items()})
    return dict(**info,policy=L.pack({k:x[1] for k,x in tables.items()}))

def conflicts(data,y,b,mode,n):
    groups=buckets(data,lambda r:observe(r,mode,n))
    vector_count=action_count=vector_mass=action_mass=0
    allowed=[a for a in MASKS if size(a)<=b]
    for g in groups.values():
        vals={tuple(r['paths'][a][y] for a in allowed) for r in g}
        if len(vals)>1:
            vector_count+=1
            vector_mass+=len(g)
        if not any(all(v[i]==max(v) for v in vals) for i in range(len(allowed))):
            action_count+=1
            action_mass+=len(g)
    return dict(budget=b,mode=mode,cap=n,cells=len(groups),response_conflicts=vector_count,
                response_mass=vector_mass/len(data),decision_conflicts=action_count,decision_mass=action_mass/len(data))

def detection(data,n):
    changed=[r for r in data if r['signals']['E']]
    positives=[r for r in changed if r['paths']['-']['wrong']]
    failed=[r for r in changed if status(r,n)=='fail']
    missed=[r for r in positives if status(r,n)!='fail']
    false_positive=sum(not r['paths']['-']['wrong'] for r in failed)
    return dict(cap=n,recall=1-len(missed)/len(positives),false_alarm=false_positive/(len(changed)-len(positives)),
                wrong_if_pass_changed=len(missed)/(len(changed)-len(failed)),
                cases_per_change=sum(len(r['probes'][str(n)]['observed']) for r in changed)/len(changed),
                missed='|'.join(sorted({r['code'] for r in missed})) or '-')

def run(folder=OUT,verify=False):
    allrows=load(folder/'outcomes.jsonl')
    results,collisions,detections,ablations=[],[],[],[]
    for name in SUITES:
        data=suite(allrows,name)
        for n in PANELS:
            detections.append(dict(suite=name,**detection(data,n)))
        for y in ('keep','ok'):
            for b in range(12):
                ref=optimize(data,y,b,'oracle',0)
                def append(q):
                    delta=ref['wins']-q['wins']
                    assert delta>=-1e-12
                    results.append(dict(suite=name,target=y,oracle=ref['wins'],gap_pp=delta*100,**q))
                append(ref)
                append(optimize(data,y,b,'old',0))
                for n in PANELS:
                    append(optimize(data,y,b,'blocks',n))
                    if b>4:
                        continue
                    for mode in ('cache','binary','batch'):
                        z=optimize(data,y,b,mode,n)
                        append(z)
                        if mode=='cache' and y=='keep':
                            for mask in MASKS:
                                v=optimize(data,y,b,mode,n,mask)
                                ablations.append(dict(suite=name,**v,loss_pp=100*(z['wins']-v['wins'])))
                if b<=4:
                    for mode,n in [('old',0)]+list(product(('cache','binary'),PANELS)):
                        collisions.append(dict(suite=name,target=y,**conflicts(data,y,b,mode,n)))
    for key,rows in [('values',results),('conflicts',collisions),('detection',detections),('ablation',ablations)]:
        save(folder,key+'.csv',rows,verify)
    print('Mode, panel, success % at 1..4 steps')
    for name in SUITES:
        print(name)
        for mode,k in [('oracle',0),('old',0)]+list(product(('cache','batch'),PANELS)):
            rows=[r for r in results if r['suite']==name and r['target']=='keep' and r['mode']==mode and r['cap']==k and 1<=r['budget']<=4]
            print(mode,k,*[round(100*r['wins'],3) for r in rows])
    print('expanded: paid in 4-case blocks, up to 29 tests')
    for r in results:
        if r['suite']=='expanded' and r['target']=='keep' and r['mode']=='blocks' and r['cap']==29:
            print(r['budget'],round(100*r['wins'],3),round(r['spent'],3),round(r['inputs'],3))

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    run(OUT,ap.parse_args().check)
