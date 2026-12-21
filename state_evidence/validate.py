"""Check versioning, primary estimates and all intermediate artifacts. No network or GPU."""
from collections import Counter
from itertools import product
from math import isclose
from pathlib import Path
import argparse,csv,json,tempfile,sys,subprocess
from agent import L, OUT, THIRD, Policy, load, MASKS, BITS
from lab4 import SUITES, PANELS, previous_integrity, suite, read_evidence, probe
from decide import observe
from control import size
from policy import probabilities

def table(name):
    with (OUT/(name+'.csv')).open() as f:
        return list(csv.DictReader(f))

def close(a,b):
    assert isclose(float(a),float(b),rel_tol=1e-10,abs_tol=1e-10),(a,b)

def receipts(data,jobs):
    assert len(jobs)==len(data)==312
    with tempfile.TemporaryDirectory(prefix='afc4_verify_') as tmp:
        for r,j in zip(data,jobs):
            assert j['id']==r['id']==L.sha(L.pack(j['snapshot']))
            assert all(not set(t[0] for t in z['observed']).intersection(L.HIDDEN) for z in r['probes'].values())
            bad=bool(r['paths']['-']['wrong'])
            assert bad==(r['code'][0]=='B')
            assert ('fail'==r['probes']['29']['result'])==(bad and r['index']<6)
            for mask in MASKS:
                functional=all((not r['signals'][k] or k in mask) for k in 'ID') and (not bad or 'E' in mask)
                protected=not ('E' in mask and j['protected'])
                assert functional==r['paths'][mask]['ok']
                assert (functional and protected)==r['paths'][mask]['keep']
        job=next(j for j in jobs if j['code']=='R1')
        p=Path(tmp)/job['snapshot']['service']
        L.restore(p,job['snapshot']['files'])
        z=probe(p,29)
        assert read_evidence(p,z,29)=='pass'
        for broken in [None,dict(z,observed=z['observed'][:-1]),dict(z,observed=z['observed'][::-1]),
                       dict(z,result='fail'),dict(z,panel=13),dict(z,archive='wrong'),dict(z,current='wrong')]:
            assert read_evidence(p,broken,29)=='unknown'
        (p/'tested.py').write_text((p/'calc.py').read_text())
        assert read_evidence(p,z,29)=='unknown'
    print('Checked 312 states, 2496 repair outcomes and invalid receipts')

def policies(raw):
    data={s:suite(raw,s) for s in SUITES}
    records=table('values')
    lookup={}
    for z in records+table('ablation'):
        b,n,mode=int(z['budget']),int(z['cap']),z['mode']
        y=z.get('target','keep')
        policy=json.loads(z['policy'])
        count=Counter()
        rows=data[z['suite']]
        assert len(rows)==72*SUITES[z['suite']]
        for r in rows:
            a=policy[observe(r,mode,n,z['mask'])]
            cost=inputs=0
            if isinstance(a,dict):
                k=a['panel']
                assert mode in ('batch','blocks') and k<=n and r['signals']['E']
                test=r['probes'][str(k)]
                inputs=len(test['observed'])
                cost=1 if mode=='batch' else (inputs+3)//4
                assert mode=='batch' or (k+3)//4<=b
                a=a['actions'][test['result']+'/'+str(cost)]
            assert size(a)+cost<=b
            result=r['paths'][a]
            count.update(wins=result[y],writes=size(a),spent=cost,inputs=inputs,undo=result['undo'],calls=int(cost>0))
        for k in ('wins','writes','spent','inputs','undo','calls'):
            close(z[k],count[k]/len(rows))
        if 'oracle' in z:
            assert float(z['gap_pp'])>=-1e-10
            lookup[z['suite'],y,b,mode,n]=z
    for s,y,b in product(SUITES,('ok','keep'),range(5)):
        def get(mode,n):
            return float(lookup[s,y,b,mode,n]['wins'])
        close(get('oracle',0),[2/12,7/12,11/12,1,1][b])
        for n in PANELS:
            assert get('oracle',0)>=get('cache',n)>=get('batch',n)>=get('blocks',n)>=get('old',0)
            if y=='ok':
                close(get('old',0),get('oracle',0))
        if y=='keep':
            close(get('old',0),[1/6,1/2,2/3,2/3,2/3][b])
            if s!='stress':
                close(get('cache',29),get('oracle',0))
                close(get('batch',29),[1/6,1/2,3/4,11/12,1][b])
            else:
                close(get('batch',29),[1/6,1/2,53/72,7/8,17/18][b])
    for z in table('conflicts'):
        q=lookup[z['suite'],z['target'],int(z['budget']),z['mode'],int(z['cap'])]
        assert (int(z['decision_conflicts'])==0)==(abs(float(q['gap_pp']))<1e-10)
    print('Replayed',len(records)+len(table('ablation')),'policy tables and checked causal action conflicts')

def models():
    trees=load(OUT/'trees.jsonl')
    cache=Policy(OUT).cache
    assert len(trees)==576 and len(cache)==1152
    for tree in trees:
        name,i,e,d,b,m=tree['key']
        close(sum(z['prob'] for z in tree['paths']),1.)
        for path in tree['paths']:
            seq=path['seq']
            assert len(seq)==len(set(seq))==len(path['ids'])<=b
            prob=1
            for j,h in enumerate(path['ids']):
                c=cache[h]
                assert set(c['choices'])==set('IEDF')-set(seq[:j])
                assert f'Remaining actions: {b-j}.' in c['text']
                prob*=probabilities(c['logits'])[c['choices'].index(seq[j])]
            close(prob,path['prob'])
    trajectories=load(OUT/'ordered.jsonl')
    assert len(trajectories)==312 and all(len(q['paths'])==25 for q in trajectories)
    for z in table('guard'):
        if z['budget']=='4' and z['cap']=='29':
            close(z['undo'],0)
            close(z['remaining_formula_error'],1/18 if z['suite']=='stress' else 0)
    print('Verified all Qwen action probabilities and 7800 ordered paths')

def main(full):
    previous_integrity()
    data=load(OUT/'outcomes.jsonl')
    receipts(data,load(OUT/'snapshots.jsonl'))
    policies(data)
    models()
    jobs=[('agent.py',),('decide.py','--check'),('worker4.py','--check')]
    if full:
        jobs=[('lab4.py','--check'),('decide.py','--check'),('worker4.py','--execute','--check'),
              ('robust.py','--check'),('targeted.py','--check'),('goal.py','--check')]
    for script,*args in jobs:
        subprocess.run([sys.executable,'-B',str(OUT.parent/script),*args],check=True,stdout=subprocess.DEVNULL)
        print('Matched',script,flush=True)
    print('Checks complete')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--full',action='store_true')
    main(ap.parse_args().full)
