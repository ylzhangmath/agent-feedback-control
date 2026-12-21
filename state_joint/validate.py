"""Independent checks of the stored policies, information boundaries and logits."""
from collections import Counter
from itertools import product
from math import isclose, fsum, prod
from pathlib import Path
import csv, json, subprocess, sys, hashlib
from trials import BITS, MASKS, OLD, PREV, SUITES, MENUS, OUT, L, Policy, load
from policy import probabilities
from control import size, sub, obs, target

def table(key):
    with (OUT/(key+'.csv')).open() as stream:
        return list(csv.DictReader(stream))

def close(a,b):
    assert isclose(float(a),float(b),rel_tol=1e-10,abs_tol=1e-10),(a,b)

def checksums():
    for line in (PREV/'SHA256SUMS').read_text().splitlines():
        digest,path = line.split(maxsplit=1)
        assert hashlib.sha256((PREV/path).read_bytes()).hexdigest()==digest,path

def execute(policy,row,mask,probe,check):
    # Re-evaluate every saved rule with only the information it was sold.
    reads = 0
    if mask is not None:
        reads = 0 if mask=='oracle' else size(mask)
        if mask=='oracle':
            key = row['scene']
        else:
            key = ''.join(str(check) if k=='V' else str(int(row['signals'][k])) for k in mask.strip('-')) or '-'
        policy = policy[key]
    used = set()
    while isinstance(policy,dict) and next(iter(policy)).startswith('read_'):
        k, = policy
        bit = k[-1]
        assert bit not in used
        used.add(bit)
        reads+=1
        policy = policy[k][str(int(row['signals'][bit]))]
    tests = int(isinstance(policy,dict))
    if tests:
        assert probe in ('V','T')
        receipt = row['diag'] if probe=='T' else 'fail' if check else 'pass'
        policy = policy[probe][receipt]
    assert policy in MASKS
    return row['paths'][policy],size(policy),reads,tests

def rules(rows):
    checks = {x['id']:int(x['fail']) for x in table('unit_checks')}
    count = 0
    for key in ('values','adaptive','prices','probes','prior'):
        for r in table(key):
            suite = r['suite']
            policy = json.loads(r['policy'])
            mask = None if key=='adaptive' or r.get('mode')=='adaptive' else r['mask'].split('|')[0]
            probe = r.get('probe','T' if r.get('diagnosis')=='1' else 'none')
            metrics = Counter()
            for row in sub(rows,suite):
                check = checks[row['id']]
                result,w,reads,t = execute(policy,row,mask,probe,check)
                assert w+t<=int(r['budget']) and reads<=int(r.get('cap',3))
                factor = 1
                if key=='prior':
                    ratio = round(10*float(r['wrong_among_changed']))
                    factor = 5 if not row['signals']['E'] else ratio if check else 10-ratio
                for k,x in dict(p=result[target(suite)],writes=w,reads=reads,tests=t,undo=result['undo'],n=1).items():
                    metrics[k]+=x*factor
            for k in ('p','writes','reads','tests','undo'):
                if r.get(k):
                    close(metrics[k]/metrics['n'],r[k])
            close(100*float(r['p'])-float(r['writes'])*float(r.get('price',r.get('write_pp',0)))-
                  float(r.get('reads') or 0)*float(r.get('read_pp',0)), r['net_pp'])
            count+=1
    # Independent enumeration of all possible direct actions within each cell.
    for r in table('values'):
        if r['diagnosis']=='1':
            continue
        scores = Counter()
        data = sub(rows,r['suite'])
        m = r['mask']
        for row in data:
            cell = row['scene'] if m=='oracle' else obs(row,m)
            for a,res in row['paths'].items():
                if size(a)<=int(r['budget']):
                    scores[cell,a]+=100*res[target(r['suite'])]-int(r['price'])*size(a)
        best = sum(max(v for (cell,a),v in scores.items() if cell==k) for k in set(c for c,a in scores))
        close(best/len(data),r['net_pp'])
    print(count,'policy tables re-evaluated, sensor and tool caps respected')

def models(rows):
    scores = {}
    for folder in (OLD,OLD/'order',OUT):
        scores.update(Policy(folder).cache)
    seen = set()
    branches = {}
    for b,m in product((1,2,3),MENUS):
        for tree in load(OUT/f'b{b}_m{m}.jsonl'):
            branches[b,m,tree['id']]=tree
            for path in tree['paths']:
                a = path['actions']
                p = []
                assert len(a)==len(path['decisions'])<=b
                assert len(set(a))==len(a) and 'T' not in a[1:] and 'F' not in a[:-1]
                for index,h in enumerate(path['decisions']):
                    seen.add(h)
                    r = scores[h]
                    assert r['text'].count(': U\n')==3
                    assert f"Remaining actions: {b-index}." in r['text']
                    assert 'Hidden' not in r['text']
                    assert set(r['choices'])==set('IEDF'+('T' if index==0 else ''))-set(a[:index])
                    p.append(probabilities(r['logits'])[r['choices'].index(a[index])])
                close(prod(p),path['prob'])
            close(fsum(x['prob'] for x in tree['paths']),1)
    assert len(seen)==480 and len(branches)==432
    fresh = set(Policy(OUT).cache)
    assert fresh<=seen and len(fresh)==360
    for r in table('worker_folds'):
        rule = json.loads(r['policy'])
        totals = Counter()
        data = [row for row in sub(rows,r['suite']) if row['service']==r['service']]
        for row in data:
            selected = rule[obs(row,r['mask'])]
            tree = branches[int(r['budget']),int(r['shift']),row['id']]
            for path in tree['paths']:
                a = path['actions']
                if selected!='*' and selected!=a[0]:
                    continue
                # Recompute a forced action by multiplying only suffix probabilities.
                start = int(selected!='*')
                inputs = [scores[h] for h in path['decisions'][start:]]
                prob = prod(probabilities(x['logits'])[x['choices'].index(c)] for c,x in zip(a[start:],inputs))
                metrics = dict(n=1,p=path[target(r['suite'])],writes=sum(k in BITS for k in a),
                            tests=a.count('T'),undo=path['undo'],tokens=sum(x['tokens'] for x in inputs),
                            calls=len(inputs),forced=start)
                for k,x in metrics.items():
                    totals[k]+=prob*x
        close(totals.pop('n'),len(data))
        for k,x in totals.items():
            close(x/len(data),r[k])
    print('Verified model support, hidden status, branch probabilities and all per-service policy outcomes')

def examples(rows):
    examples = {r['scene']:r for r in rows if r['service']=='invoice'}
    x,z = examples['E'],examples['R']
    assert x['signals']==z['signals'] and x['diag']!=z['diag']
    assert (x['paths']['-']['keep'],x['paths']['E']['keep'])==(0,1)
    assert (z['paths']['-']['keep'],z['paths']['E']['keep'])==(1,0)
    for r in table('values'):
        if r['price']!='0' or r['diagnosis']!='0':
            continue
        b = int(r['budget'])
        if r['suite']=='original':
            close(r['p'],([2,3,5,8],[2,4,7,8],[2,5,8,8])[min(2,size(r['mask']))][b]/8)
        if r['mask']=='IED':
            counts = dict(original=[2,5,8,8],cross=[2,7,11,12],keep=[2,6,8,8])
            close(r['p'],counts[r['suite']][b]/len(examples if r['suite']!='original' else [x for x in examples.values() if x['original']]))
    for r in table('conflicts'):
        if r['mask']=='IED' and r['budget']=='3' and r['suite']=='keep':
            assert int(r['decision_conflicts'])==4
    assert len(table('timings'))==1440
    print('Finite-suite counts and counterexample checked')

if __name__=='__main__':
    checksums()
    rows = load(OUT/'outcomes.jsonl')
    rules(rows)
    models(rows)
    examples(rows)
    for name in ('control','worker','probes'):
        subprocess.run([sys.executable,'-B',str(Path(__file__).parent/(name+'.py')),'--check'],
                       check=True,stdout=subprocess.DEVNULL)
    print('All derived files reproduced exactly')
