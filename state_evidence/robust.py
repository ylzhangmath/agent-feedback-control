"""Receipt drift, unbiased coverage baselines and a constrained worker policy."""
import argparse,tempfile
from itertools import product
from pathlib import Path
from math import comb,fsum,prod
from agent import L, BITS, OUT, Policy, load, emit
from lab4 import SUITES,save,suite,probe,read_evidence,compile_file,terminal
from worker4 import lookup
from policy import probabilities

def assigned(row,b,state,paid):
    repairs=''.join(a for a in BITS if (state=='fail' if a=='E' else row['signals'][a]))
    if len(repairs)+paid>b:
        repairs=''
    return repairs or '-'

def drift(folder,verify,raw,jobs):
    jobs_by_id={j['id']:j for j in jobs}
    jobs_by_code={(j['base'],j['code']):j for j in jobs}
    records=[]
    with tempfile.TemporaryDirectory(prefix='afc4_drift_') as tmp:
        for row in raw:
            if not row['index']:
                continue
            j=jobs_by_id[row['id']]
            p=Path(tmp)/row['service']
            before=j['snapshot']['files']
            L.restore(p,before)
            original=probe(p,29)
            assert L.pack(original)==L.pack(row['probes']['29'])
            for change in (0,1):
                alt=('B' if row['code'][0]=='R' else 'R')+str(row['index'])
                nxt=jobs_by_code[j['base'],alt] if change else j
                assert all(v==before[k] for k,v in nxt['snapshot']['files'].items() if k!='calc.py')
                L.restore(p,before)
                (p/'calc.py').write_text(nxt['snapshot']['files']['calc.py'])
                valid=read_evidence(p,original,29)
                assert (valid=='unknown')==bool(change)
                new=probe(p,29) if valid=='unknown' else original
                assert read_evidence(p,new,29)==new['result']
                for mode,b in product(('reuse','invalidate','refresh'),(3,4)):
                    other=int(row['signals']['I'])+int(row['signals']['D'])
                    paid=int(mode=='refresh' and valid=='unknown' and b>=other+2)
                    state=original['result'] if mode=='reuse' else new['result'] if paid else valid
                    action=assigned(row,b,state,paid)
                    L.restore(p,nxt['snapshot']['files'])
                    for a in action.strip('-'):
                        L.act(p,a)
                    result=terminal(p,nxt['protected'])
                    records.append(dict(id=j['id'],after=nxt['id'],index=row['index'],change=change,
                                   budget=b,mode=mode,state=state,action=action,paid=paid,
                                   keep=result['keep'],undo=result['undo']))
    emit(folder/'drift.jsonl',records,verify)
    stats=[]
    for name,limit in SUITES.items():
        for b,mode in product((3,4),('reuse','invalidate','refresh')):
            rows=[q for q in records if q['index']<=limit and q['mode']==mode and q['budget']==b]
            for frequency in (0,.1,.25,.5,1):
                def avg(k):
                    return fsum(r[k]*(frequency if r['change'] else 1-frequency) for r in rows)/(len(rows)//2)
                stats.append(dict(suite=name,budget=b,mode=mode,edit_rate=frequency,
                                  keep=avg('keep'),undo=avg('undo'),retests=avg('paid')))
    save(folder,'drift.csv',stats,verify)

def coverage(folder,verify,raw,jobs):
    domain=sorted(set(range(1,129))-set(L.HIDDEN))
    n=len(domain)
    bank=[]
    with tempfile.TemporaryDirectory(prefix='afc4_bank_') as tmp:
        for j in jobs:
            p=Path(tmp)/j['snapshot']['service']
            L.restore(p,j['snapshot']['files'])
            a,b=compile_file(p,'calc.py'),compile_file(p,'tested.py')
            misses=[x for x in domain if a(x)!=b(x)]
            bank.append(dict(id=j['id'],differences=misses))
    emit(folder/'bank.jsonl',bank,verify)
    counts={z['id']:len(z['differences']) for z in bank}
    assert n==122
    result=[]
    for name in SUITES:
        rows=suite(raw,name)
        for k in (1,4,13,29,64,96,122):
            def miss(r):
                return comb(n-counts[r['id']],k)/comb(n,k)
            for b in (1,2,3,4):
                wins=[]
                for r in rows:
                    need=int(r['signals']['I'])+int(r['signals']['D'])
                    paid=int(r['signals']['E'] and b>=need+2)
                    options=[('pass',miss(r)),('fail',1-miss(r))] if paid else [('unknown',1)]
                    wins.append(fsum(pr*r['paths'][assigned(r,b,e,paid)]['keep'] for e,pr in options))
                bad=[r for r in rows if r['paths']['-']['wrong']]
                result.append(dict(suite=name,budget=b,k=k,expected_keep=fsum(wins)/len(rows),
                                   recall=1-fsum(miss(r) for r in bad)/len(bad),
                                   min_recall=min(1-miss(r) for r in bad)))
    save(folder,'random_panels.csv',result,verify)

def guard(folder,verify,raw):
    cache=Policy(folder).cache
    trees=load(folder/'trees.jsonl')
    def constrained(t):
        state=t['key'][2]
        result=[]
        for z in t['paths']:
            factors=[]
            for i,(h,a) in enumerate(zip(z['ids'],z['seq'])):
                decision=cache[h]
                dist=dict(zip(decision['choices'],probabilities(decision['logits'])))
                if state=='pass':
                    dist.pop('E',None)
                if state=='fail' and i==0:
                    dist={'E':1}
                if a not in dist:
                    break
                factors.append(dist[a]/sum(dist.values()))
            else:
                result.append((z['seq'],prod(factors)))
        assert abs(fsum(p for _,p in result)-1)<1e-10
        return result
    guarded={tuple(t['key']):constrained(t) for t in trees}
    actual={r['id']:r['paths'] for r in load(folder/'ordered.jsonl')}
    output=[]
    for name,b,k in product(SUITES,range(1,5),(1,4,13,29)):
        data=suite(raw,name)
        values=[]
        for menu in (0,1):
            totals=[]
            for row in data:
                key,paid,_=lookup(row,'batch',b,k,menu)
                direct=row['paths'][assigned(row,b,key[2],paid)]['keep']
                for a,p in guarded[key]:
                    outcome=actual[row['id']][a]
                    totals.append(tuple(p*x for x in (outcome['keep'],outcome['undo'],bool(outcome['wrong']),
                                                          sum(c in BITS for c in a),direct)))
            values.append(tuple(fsum(col)/len(data) for col in zip(*totals)))
        for m,v in zip((0,1,'mean'),values+[tuple((x+y)/2 for x,y in zip(*values))]):
            output.append(dict(suite=name,budget=b,cap=k,menu=m,keep=v[0],undo=v[1],
                               remaining_formula_error=v[2],writes=v[3],rule_pass=v[4]))
    save(folder,'guard.csv',output,verify)

def run(folder=OUT,verify=False):
    raw=load(folder/'outcomes.jsonl')
    jobs=load(folder/'snapshots.jsonl')
    guard(folder,verify,raw)
    coverage(folder,verify,raw,jobs)
    drift(folder,verify,raw,jobs)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    run(OUT,ap.parse_args().check)
