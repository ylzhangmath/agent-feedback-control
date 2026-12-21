"""Optimise the finite-suite controller over exactly the chosen information sets."""
from collections import defaultdict
from functools import lru_cache
from itertools import product
from typing import NamedTuple
import csv, io, json, argparse, math
from trials import OUT, SUITES, BITS, MASKS, load, L

PRICES = (0,1,5,10,25,50)  # cost per repair in percentage points
TOLERANCES = (0,1,2,5)

def save(folder,filename,rows,verify=False):
    out = io.StringIO()
    writer = csv.DictWriter(out,fieldnames=rows[0].keys(),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    path = folder/filename
    if verify:
        assert path.read_bytes()==out.getvalue().encode(),filename
    else:
        path.write_text(out.getvalue())

def obs(row,mask):
    return ''.join(str(int(row['signals'][b])) for b in mask if b in BITS) or '-'

def size(mask):
    return len(mask.strip('-'))

def partition(items,key):
    groups = defaultdict(list)
    for j in items:
        groups[key(j)].append(j)
    return {k:tuple(g) for k,g in sorted(groups.items())}

def sub(rows,suite):
    return [r for r in rows if r['original'] or suite!='original']

def target(suite):
    return 'keep' if suite=='keep' else 'ok'

class Value(NamedTuple):
    wins: int
    writes: int
    tests: int
    reads: int
    undo: int

    def key(self,price):
        return (100*self.wins-price*self.writes,-self.writes,-self.tests,-self.reads)

    def summary(self,n,price):
        return dict(p=self.wins/n,writes=self.writes/n,tests=self.tests/n,reads=self.reads/n,
                    undo=self.undo/n,net_pp=(100*self.wins-price*self.writes)/n)

def add(vals):
    return Value(*(sum(column) for column in zip(*vals)))

def solve(rows,suite,b,allow_t,price):
    y = target(suite)
    ids = tuple(range(len(rows)))
    n = len(ids)
    def best(options):
        return max(options,key=lambda x:x[0].key(price))

    @lru_cache(None)
    def direct(group,budget):
        options = []
        for a in MASKS:
            if size(a)>budget:
                continue
            outcomes = [rows[i]['paths'][a] for i in group]
            score = Value(sum(x[y] for x in outcomes),size(a)*len(group),0,0,sum(x['undo'] for x in outcomes))
            options.append((score,a))
        return best(options)

    @lru_cache(None)
    def act(group):
        options = [direct(group,b)]
        if allow_t and b>0:
            parts = partition(group,lambda j:rows[j]['diag'])
            follow = {k:direct(g,b-1) for k,g in parts.items()}
            v = add(z[0] for z in follow.values())
            options.append((v._replace(tests=len(group)),{'T':{k:z[1] for k,z in follow.items()}}))
        return best(options)

    @lru_cache(None)
    def adaptive(group,available,left):
        options = [act(group)]
        if left:
            for bit in available:
                halves = partition(group,lambda j:obs(rows[j],bit))
                if len(halves)==1:
                    continue
                children = {k:adaptive(g,available.replace(bit,''),left-1) for k,g in halves.items()}
                v = add(z[0] for z in children.values())
                options.append((v._replace(reads=v.reads+len(group)),{'read_'+bit:{k:z[1] for k,z in children.items()}}))
        return best(options)

    base = dict(suite=suite,budget=b,diagnosis=int(allow_t),price=price)
    fixed,conditional = [],[]
    for mask in (*MASKS,'oracle'):
        groups = partition(ids,lambda j:rows[j]['scene'] if mask=='oracle' else obs(rows[j],mask))
        decisions = {k:act(g) for k,g in groups.items()}
        v = add(z[0] for z in decisions.values())
        v = v._replace(reads=size(mask)*n if mask!='oracle' else 0)
        rec = dict(**base,mask=mask,**v.summary(n,price),policy=L.pack({k:z[1] for k,z in decisions.items()}))
        if mask=='oracle':
            rec['reads']=''
        fixed.append(rec)
    for k in range(4):
        v,policy = adaptive(ids,BITS,k)
        conditional.append(dict(**base,cap=k,**v.summary(n,price),policy=L.pack(policy)))
        best_fixed = max(r['net_pp'] for r in fixed if r['mask']!='oracle' and size(r['mask'])<=k)
        assert v.key(price)[0]/n >= best_fixed-1e-10
    assert abs(fixed[-2]['net_pp']-conditional[-1]['net_pp'])<1e-10
    assert fixed[-1]['net_pp']>=fixed[-2]['net_pp']-1e-10
    return fixed,conditional

def minima(masks):
    sets = {m:set(m.strip('-')) for m in masks}
    minimal = [m for m in masks if not any(v<sets[m] for v in sets.values())]
    mandatory = ''.join(b for b in BITS if all(b in m for m in masks)) or '-'
    return dict(minimal='|'.join(minimal),mandatory=mandatory,min_count=min(map(size,minimal)))

def frontier(vals):
    lookup = {r['mask']:r for r in vals}
    ref = lookup[BITS]
    base = {k:ref[k] for k in ('suite','budget','diagnosis','price')}
    for tol in TOLERANCES:
        eligible = [m for m in MASKS if lookup[m]['net_pp']>=ref['net_pp']-tol-1e-9]
        yield dict(**base,tolerance_pp=tol,criterion='value',**minima(eligible))
    equal = [m for m in MASKS if abs(lookup[m]['net_pp']-ref['net_pp'])<1e-9
             and lookup[m]['writes']<=ref['writes']+1e-10]
    yield dict(**base,tolerance_pp=0,criterion='value+writes',**minima(equal))

def collisions(rows,suite,b,mask):
    # Number of observations with different action-response vectors. No T here.
    y = target(suite)
    groups = partition(range(len(rows)),lambda j:obs(rows[j],mask))
    count = mass = conflict = incompatible = 0
    for group in groups.values():
        choices = [m for m in MASKS if size(m)<=b]
        vectors = {tuple(rows[i]['paths'][m][y] for m in choices) for i in group}
        if len(vectors)>1:
            count+=1
            mass+=len(group)
        if not any(all(v[j]==max(v) for v in vectors) for j in range(len(choices))):
            conflict+=1
            incompatible+=len(group)
    return dict(suite=suite,budget=b,mask=mask,cells=len(groups),response_conflicts=count,
                response_mass=mass/len(rows),decision_conflicts=conflict,decision_mass=incompatible/len(rows))

def run(folder=OUT,verify=False):
    rows = load(folder/'outcomes.jsonl')
    values,adaptive,gates,conflicts = [],[],[],[]
    for suite,b in product(SUITES,range(4)):
        data = sub(rows,suite)
        for mask in MASKS:
            conflicts.append(collisions(data,suite,b,mask))
        for allow_t,price in product((False,True),PRICES):
            fixed,conditional = solve(data,suite,b,allow_t,price)
            values.extend(fixed)
            adaptive.extend(conditional)
            gates.extend(frontier(fixed))
            for x,z in product(fixed[:-1],repeat=2):
                if set(x['mask'].strip('-')) <= set(z['mask'].strip('-')):
                    assert x['net_pp']<=z['net_pp']+1e-10
    for fn,out in [('values',values),('adaptive',adaptive),('minimal',gates),('conflicts',conflicts)]:
        save(folder,fn+'.csv',out,verify)
    for r in gates:
        if r['price'] or r['tolerance_pp'] or r['diagnosis']:
            continue
        print(r['suite'],r['budget'],r['criterion'],r['minimal'])
    print(len(values),'fixed policies',len(adaptive),'adaptive policies')

if __name__=='__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    run(verify=ap.parse_args().check)
