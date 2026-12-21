"""Post-hoc sensitivity analyses and measured unit checks, without hidden-test access."""
from functools import lru_cache
from itertools import product
from pathlib import Path
import argparse, tempfile, random, time, statistics
from trials import BITS, MASKS, SUITES, OUT, load, L
from control import solve, sub, target, save, size, obs, partition, minima

def current_formula_fails(p):
    return L.calc(p,L.PUBLIC)!=L.CASES[p.name][5](L.PUBLIC)

def read_i(p):
    return L.read(p/'registry.json')['revision']!=L.read(p/'local.json')['revision']

def read_e(p):
    return L.read(p/'receipt.json')['sha']!=L.sha((p/'calc.py').read_text())

def read_d(p):
    return any(not (p/f).is_file() for f in L.read(p/'manifest.json')['requires'])

def measure(folder,verify,benchmark):
    jobs = load(folder/'snapshots.jsonl')
    checks,bench = [],[]
    rng = random.Random(7146)
    with tempfile.TemporaryDirectory() as tmp:
        for job in jobs:
            cp = job['snapshot']
            p = Path(tmp)/cp['service']
            L.restore(p,cp['files'])
            assert {b:fn(p) for b,fn in zip(BITS,[read_i,read_e,read_d])}==job['signals']
            outcome = int(current_formula_fails(p))
            checks.append(dict(id=job['id'],fail=outcome))
            if benchmark:
                tools = [('I',read_i),('E',read_e),('D',read_d),('V',current_formula_fails),
                         ('T',lambda d:L.act(d,'T'))]
                for block in range(4):
                    rng.shuffle(tools)
                    for name,fn in tools:
                        fn(p)
                        t0 = time.perf_counter_ns()
                        for _ in range(24):
                            fn(p)
                        t1 = time.perf_counter_ns()
                        bench.append(dict(id=job['id'],block=block,operation=name,
                                          iterations=24,ns=t1-t0))
            assert L.files(p)==cp['files']
    save(folder,'unit_checks.csv',checks,verify)
    if benchmark:
        save(folder,'timings.csv',bench)
        for name in 'IEDVT':
            v = [x['ns']/x['iterations']/1000 for x in bench if x['operation']==name]
            print(name,'us (Q1,median,Q3)',statistics.quantiles(v,n=4,method='inclusive'))
    return {r['id']:r['fail'] for r in checks}

def charges(rows,suite,b,write_pp,read_pp):
    # Objective is integer in half-percentage-point units summed over snapshots.
    y = target(suite)
    def best(choices):
        def rank(z):
            wins,writes,reads,policy = z
            return 200*wins-int(2*write_pp)*writes-int(2*read_pp)*reads,-reads,-writes
        return max(choices,key=rank)
    @lru_cache(None)
    def leaf(g):
        return best((sum(rows[i]['paths'][a][y] for i in g),len(g)*size(a),0,a)
                    for a in MASKS if size(a)<=b)
    def merge(children,n):
        w,x,r,tree = zip(*children.values())
        return sum(w),sum(x),sum(r)+n,dict(zip(children,tree))
    @lru_cache(None)
    def adaptive(g,avail):
        opts = [leaf(g)]
        for bit in avail:
            groups = partition(g,lambda j:obs(rows[j],bit))
            if len(groups)==1:
                continue
            w,x,r,tree = merge({k:adaptive(subg,avail.replace(bit,'')) for k,subg in groups.items()},len(g))
            opts.append((w,x,r,{'read_'+bit:tree}))
        return best(opts)
    n = len(rows)
    ids = tuple(range(n))
    fixed = []
    for m in MASKS:
        groups = partition(ids,lambda j:obs(rows[j],m))
        fixed.append(merge({k:leaf(g) for k,g in groups.items()},size(m)*n))
    def format_row(z,mode,m):
        w,x,r,tree = z
        return dict(suite=suite,budget=b,write_pp=write_pp,read_pp=read_pp,mode=mode,mask=m,
                    p=w/n,writes=x/n,reads=r/n,net_pp=(100*w-write_pp*x-read_pp*r)/n,
                    policy=L.pack(tree))
    f = best(fixed)
    tied = '|'.join(m for m,v in zip(MASKS,fixed) if v[:3]==f[:3])
    a = adaptive(ids,BITS)
    used = ''.join(bit for bit in BITS if 'read_'+bit in L.pack(a[3])) or '-'
    u,v = format_row(f,'fixed',tied),format_row(a,'adaptive',used)
    assert v['net_pp']>=u['net_pp']-1e-10
    return u,v

def main(folder,verify,benchmark):
    checks = measure(folder,verify,benchmark)
    raw = load(folder/'outcomes.jsonl')
    assert set(checks)=={x['id'] for x in raw}
    extra,prior,prices = [],[],[]
    for b in range(4):
        for wrong in (2,5,8):
            data = [row for row in raw for _ in range(5 if not row['signals']['E'] else
                           wrong if checks[row['id']] else 10-wrong)]
            assert len(data)==360
            for price in (0,5):
                f,_ = solve(data,'keep',b,False,price)
                for z in f:
                    prior.append(dict(wrong_among_changed=wrong/10,**z))
        for suite in SUITES:
            data = sub(raw,suite)
            for write_pp,read_pp in [(0,0)]+[(5,k) for k in (0,0.5,1,2,5,10,15)]:
                prices.extend(charges(data,suite,b,write_pp,read_pp))
            for mode in ('none','T','V','V_free'):
                use_unit = mode.startswith('V')
                rows = [dict(r,diag='fail' if checks[r['id']] else 'pass') if use_unit else r for r in data]
                if mode=='V_free':
                    # Replace evidence mismatch with the free result of an actual unit test.
                    rows = [dict(r,signals=dict(r['signals'],E=bool(checks[r['id']]))) for r in rows]
                f,_ = solve(rows,suite,b,mode in ('T','V'),0)
                for z in f:
                    z = dict(z)
                    if mode=='V_free' and z['mask']!='oracle':
                        z['mask']=z['mask'].replace('E','V')
                    if mode=='V':
                        z['policy']=z['policy'].replace('"T":','"V":')
                    extra.append(dict(probe=mode,**z))
    save(folder,'probes.csv',extra,verify)
    save(folder,'prior.csv',prior,verify)
    save(folder,'prices.csv',prices,verify)
    for r in extra:
        if r['suite']=='keep' and r['mask'] in ('IED','IVD'):
            print('B',r['budget'],r['probe'],r['p'],r['writes'],r['tests'],r['policy'])

if __name__=='__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    ap.add_argument('--benchmark',action='store_true')
    args = ap.parse_args()
    assert not (args.check and args.benchmark)
    main(OUT,args.check,args.benchmark)
