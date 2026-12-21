"""Restore each real release and run every distinct legal Qwen tool trajectory."""
import argparse, tempfile
from itertools import product
from pathlib import Path
from math import fsum
from agent import L, BITS, OUT, Policy, emit, load, run as replay
from lab4 import terminal, status, save, SUITES, suite, PANELS

def execute(folder,verify):
    trees=load(folder/'trees.jsonl')
    unique=sorted(set(p['seq'] for t in trees for p in t['paths']))
    old=load(folder/'outcomes.jsonl')
    result=[]
    with tempfile.TemporaryDirectory(prefix='afc4_exec_') as tmp:
        for job,row in zip(load(folder/'snapshots.jsonl'),old):
            assert job['id']==row['id']
            p=Path(tmp)/row['service']
            paths={}
            for seq in unique:
                L.restore(p,job['snapshot']['files'])
                for a in seq:
                    L.act(p,a)
                actual=terminal(p,job['protected'])
                key=''.join(a for a in BITS if a in seq) or '-'
                assert actual==row['paths'][key]
                paths[seq]=actual
            result.append(dict(id=job['id'],paths=paths))
    assert len(result)==312
    emit(folder/'ordered.jsonl',result,verify)
    print('Executed',len(unique)*len(result),'file tool trajectories',flush=True)

def lookup(r,mode,b,k,menu):
    i,e,d=map(lambda bit:int(r['signals'][bit]),BITS)
    paid=int(mode=='batch' and e and b>=i+d+2)
    n=k if mode=='cache' or paid else 0
    state=status(r,n)
    steps=min(3,b-paid)
    samples=len(r['probes'][str(k)]['observed']) if paid else 0
    return (r['service'],i,state,d,steps,menu),paid,samples

def run(folder,verify):
    data=load(folder/'outcomes.jsonl')
    actual={z['id']:z['paths'] for z in load(folder/'ordered.jsonl')}
    scores=Policy(folder).cache
    trees={tuple(t['key']):t['paths'] for t in load(folder/'trees.jsonl')}
    values=[]
    for name,mode,b in product(SUITES,('old','cache','batch'),range(1,5)):
        rows=suite(data,name)
        for k in ([0] if mode=='old' else PANELS):
            menus=[]
            for menu in (0,1):
                totals=[]
                for r in rows:
                    key,paid,inputs=lookup(r,mode,b,k,menu)
                    seqs=trees[key]
                    for p in seqs:
                        seq=p['seq']
                        assert len(seq)+paid<=b
                        result=actual[r['id']][seq]
                        metrics=(result['keep'],result['ok'],result['undo'],
                                 int(bool(result['wrong'])),sum(a in BITS for a in seq),
                                 paid,inputs,len(seq),sum(scores[h]['tokens'] for h in p['ids']))
                        totals.append(tuple(p['prob']*v for v in metrics))
                menus.append(tuple(fsum(col)/len(rows) for col in zip(*totals)))
            cols=('keep','ok','undo','remaining_formula_error','writes','tests','inputs','calls','tokens')
            for m,v in zip((0,1,'mean'),menus+[tuple((a+c)/2 for a,c in zip(*menus))]):
                values.append(dict(suite=name,mode=mode,budget=b,cap=k,menu=m,**dict(zip(cols,v))))
    save(folder,'worker.csv',values,verify)
    reactions=[]
    for s,menu,b in product(('same','unknown','pass','fail'),(0,1),range(1,4)):
        probs=[]
        for service in L.CASES:
            seqs=trees[(service,0,s,0,b,menu)]
            probs.append(fsum(z['prob'] for z in seqs if 'E' in z['seq']))
        reactions.append(dict(state=s,menu=menu,budget=b,restore=fsum(probs)/len(probs)))
    save(folder,'reactions.csv',reactions,verify)
    for r in values:
        if r['menu']=='mean' and r['suite']=='expanded' and r['cap'] in (0,1,29):
            print(r['budget'],r['mode'],r['cap'],*[round(r[k],4) for k in ('keep','undo','remaining_formula_error','tests')])

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    ap.add_argument('--execute',action='store_true')
    args=ap.parse_args()
    if args.execute:
        replay(OUT,None)
        execute(OUT,args.check)
    run(OUT,args.check)
