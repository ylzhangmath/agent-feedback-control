"""Only the first action is controlled. Evaluate both menu orders by leave-one-service-out."""
from itertools import product
from math import fsum
import argparse
from trials import BITS, MASKS, SUITES, MENUS, OLD, OUT, L, Policy, load
from control import TOLERANCES, obs, partition, save, sub, target, minima

ACTIONS = ('*','F','I','E','D','T')  # * delegates first choice too
METRICS = ('p','writes','tests','undo','calls','tokens','forced')
SERVICES = tuple(L.CASES)

def expectations(tree,cache,y):
    result = {}
    for a in ACTIONS:
        totals = [[] for key in METRICS]
        weights = []
        for path in tree['paths']:
            steps = path['actions']
            if a!='*' and steps[0]!=a:
                continue
            prob = path['prob']
            weights.append(prob)
            # Skip evaluation of the intervention distribution at deployment.
            ids = path['decisions'][int(a!='*'):]
            score = (path[y],sum(k in BITS for k in steps),steps.count('T'),path['undo'],
                     len(ids),sum(cache[h]['tokens'] for h in ids),int(a!='*'))
            for column,x in zip(totals,score):
                column.append(x*prob)
        assert fsum(weights)>0
        result[a] = tuple(fsum(v)/fsum(weights) for v in totals)
    return result

def averages(rows):
    return {k:fsum(r[k] for r in rows)/len(rows) for k in METRICS}

def choose(group,rewards,price):
    def key(a):
        val = [rewards[i][a] for i in group]
        p,w,t,u,c,tok,f = [fsum(z) for z in zip(*val)]
        return tuple(round(x,11) for x in (100*p-price*w,-w,-t,-c))
    return max(ACTIONS,key=key)

def fit(rows,rewards,mask,price):
    groups = partition(range(len(rows)),lambda j:obs(rows[j],mask))
    train = {}
    for held in ('pooled',*SERVICES):
        rules = {}
        for k,g in groups.items():
            sample = [j for j in g if rows[j]['service']!=held]
            assert sample
            rules[k] = choose(sample,rewards,price)
        train[held]=rules
    return train

def summarize(rows,rewards,policies,mask,mode,base):
    scores,byservice = [],[]
    for name in SERVICES:
        table = policies[name if mode=='holdout' else 'pooled']
        service_scores = []
        for i,row in enumerate(rows):
            if row['service']!=name:
                continue
            a = table[obs(row,mask)]
            service_scores.append(dict(zip(METRICS,rewards[i][a])))
        scores.extend(service_scores)
        byservice.append(dict(**base,mask=mask,mode=mode,service=name,**averages(service_scores),
                              policy=L.pack(table)))
    return dict(**base,mask=mask,mode=mode,**averages(scores)),byservice

def run(folder=OUT,verify=False):
    cache = {}
    for path in (OLD,OLD/'order',folder):
        cache.update(Policy(path).cache)
    data = load(folder/'outcomes.jsonl')
    details,summary,gates = [],[],[]
    for b,shift in product((1,2,3),MENUS):
        trees = load(folder/f'b{b}_m{shift}.jsonl')
        assert [r['id'] for r in trees]==[r['id'] for r in data]
        for suite in SUITES:
            rows = sub(data,suite)
            reward_map = {tr['id']:expectations(tr,cache,target(suite)) for tr in trees}
            rewards = [reward_map[r['id']] for r in rows]
            for price in (0,5):
                base = dict(suite=suite,budget=b,shift=shift,price=price)
                free = {'pooled':{'-':'*'}}
                res,det = summarize(rows,rewards,free,'-','worker',base)
                summary.append(res)
                details.extend(det)
                for mask in MASKS:
                    policies = fit(rows,rewards,mask,price)
                    for mode in ('pooled','holdout'):
                        res,det = summarize(rows,rewards,policies,mask,mode,base)
                        summary.append(res)
                        details.extend(det)
    grouped = partition(range(len(summary)),lambda j:tuple(summary[j][k] for k in
                        ('suite','budget','price','mask','mode')))
    for g in grouped.values():
        assert len(g)==2
        r = summary[g[0]]
        summary.append(dict(r,shift='mean',**averages([summary[i] for i in g])))
    for r in summary:
        r['net_pp']=r['p']*100-r['writes']*r['price']
    for suite,b,shift,price,mode in product(SUITES,(1,2,3),(*MENUS,'mean'),(0,5),('pooled','holdout')):
        values = {r['mask']:r['net_pp'] for r in summary if
                  (r['suite'],r['budget'],r['shift'],r['price'],r['mode'])==(suite,b,shift,price,mode)}
        assert len(values)==8
        if mode=='pooled':
            for a,c in product(MASKS,repeat=2):
                if set(a.strip('-'))<=set(c.strip('-')):
                    assert values[a]<=values[c]+1e-8
        for tol in TOLERANCES:
            eligible = [m for m in MASKS if values[m]>=values[BITS]-tol-1e-8]
            gates.append(dict(suite=suite,budget=b,shift=shift,price=price,mode=mode,tolerance_pp=tol,
                              full=values[BITS],best=max(values.values()),**minima(eligible)))
    for fn,out in [('worker',summary),('worker_folds',details),('worker_minimal',gates)]:
        save(folder,fn+'.csv',out,verify)
    print('Across menus, no price. Rates in %, then writes, calls, tokens.')
    for suite,b in product(SUITES,(1,2,3)):
        print(suite,b)
        table = {(r['mode'],r['mask']):r for r in summary if r['suite']==suite and r['budget']==b
                 and r['shift']=='mean' and r['price']==0}
        for mode in ('pooled','holdout'):
            print(mode,*[f"{100*table[mode,m]['p']:.3f}" for m in MASKS])
        for mode,m in [('worker','-'),('holdout','-'),('holdout','ID'),('holdout','IED')]:
            r = table[mode,m]
            print(mode,m,*[round(r[k]*mult,3) for k,mult in [('p',100),('writes',1),('calls',1),('tokens',1)]])
    print(len(details),'by-service scores')

if __name__=='__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    run(verify=ap.parse_args().check)
