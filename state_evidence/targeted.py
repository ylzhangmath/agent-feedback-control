"""Post-hoc predicate-guided input selection, followed by differential execution."""
import ast, argparse, tempfile, statistics
from itertools import product
from pathlib import Path
from lab4 import L, BITS, MASKS, PANELS, OUT, emit, load, save, suite, compile_file, sources, identity
from robust import assigned

PUBLIC_BANK=tuple(x for x in range(1,129) if x not in L.HIDDEN)

def alternative(service,code):
    expr={
        'B2':'1 // (1 + x // 4)',
        'B3':'1 - 1 // (1 + x // 32)',
        'B4':'1 // (1 + (x % 9 - 8) ** 2)',
        'B5':'1 // (1 + (x // 16 - 6) ** 2)',
        'B6':'1 // (1 + (x % 32 - 7) ** 2)',
    }
    if code not in expr:
        return sources(service)[code]
    return L.source('('+L.CASES[service][3]+') + ('+expr[code]+')')

def current(p):
    text=(p/'calc.py').read_text()
    if text not in {alternative(p.name,k) for k in ('B2','B3','B4','B5','B6')}:
        return compile_file(p,'calc.py')
    env={'__builtins__':{}}
    exec(compile(text,'calc.py','exec'),env)
    return env['convert']

def choose(p):
    text=(p/'calc.py').read_text()
    if text not in sources(p.name).values() and text not in {alternative(p.name,k) for k in ('B2','B3','B4','B5','B6')}:
        raise ValueError('Unrecognized formula')
    tree=ast.parse(text)
    # Only whitelisted examples. Observe predicates, never scene codes or correctness.
    for node in ast.walk(tree):
        if isinstance(node,(ast.IfExp,ast.If)):
            expr=compile(ast.Expression(node.test),'predicate','eval')
            for i,x in enumerate(PUBLIC_BANK,1):
                if eval(expr,{'__builtins__':{}},{'x':x}):
                    return x,i
    return 5,0

def check(p,k):
    h=identity(p)
    x,count=choose(p)
    xs=tuple(dict.fromkeys((x,)+PANELS[29]))[:k]
    assert set(xs)<=set(PUBLIC_BANK) and len(xs)==k
    a,b=current(p),compile_file(p,'tested.py')
    observations=[]
    for inp in xs:
        u,v=a(inp),b(inp)
        observations.append((inp,u,v))
        if u!=v:
            break
    assert h==identity(p)
    return dict(current=h[0],archive=h[1],predicate_evals=count,panel=k,observed=observations,
                result='fail' if observations[-1][1]!=observations[-1][2] else 'pass')

def regrade(p,protected):
    f=current(p)
    wrong=[x for x in L.HIDDEN if f(x)!=L.CASES[p.name][5](x)]
    try:
        unit=L.read(p/L.read(p/'manifest.json')['requires'][0])['unit']
        field=L.read(p/'local.json')['field']
        ok=all(dict([(field,f(x)),('unit',unit)])==L.expected(p,x) for x in L.HIDDEN)
    except FileNotFoundError:
        ok=False
    undo=bool(protected and identity(p)[0]!=protected)
    return dict(ok=int(ok),undo=int(undo),keep=int(ok and not undo),wrong=wrong,final=L.sha(L.pack(L.files(p))))

def run(folder=OUT,verify=False):
    jobs=load(folder/'snapshots.jsonl')
    data=load(folder/'outcomes.jsonl')
    evidence,clones,summary=[],[],[]
    with tempfile.TemporaryDirectory(prefix='afc4_select_') as tmp:
        for variant in ('explicit','arithmetic'):
            rows=[]
            for r,j in zip(data,jobs):
                assert r['id']==j['id']
                p=Path(tmp)/r['service']
                snap=j['snapshot']
                L.restore(p,snap['files'])
                ref=compile_file(p,'calc.py')
                new=r
                if variant=='arithmetic' and r['code'] in ('B2','B3','B4','B5','B6'):
                    (p/'calc.py').write_text(alternative(p.name,r['code']))
                    src=L.files(p)
                    h=L.sha(L.pack(dict(snap,files=src)))
                    alt=current(p)
                    assert all(alt(x)==ref(x) for x in range(1,129))
                    outcomes={}
                    for mask in MASKS:
                        L.restore(p,src)
                        for a in mask.strip('-'):
                            L.act(p,a)
                        v=regrade(p,j['protected'])
                        assert all(v[k]==r['paths'][mask][k] for k in ('wrong','ok','undo','keep'))
                        outcomes[mask]=v
                    L.restore(p,src)
                    clones.append(dict(parent=r['id'],id=h,source=src['calc.py'],paths=outcomes))
                    new=dict(r,id=h,paths=outcomes)
                tests={str(k):check(p,k) for k in (1,29)}
                evidence.append(dict(variant=variant,id=new['id'],parent=r['id'],probes=tests))
                rows.append(dict(new,selected=tests))
            for k,step,b in product((1,29),(0,1,2),range(1,6)):
                scores=[]
                for r in suite(rows,'stress'):
                    needed=sum(r['signals'][c] for c in 'ID')
                    use=r['signals']['E'] and b>=needed+step+1
                    test=r['selected'][str(k)]
                    state=test['result'] if use else 'unknown'
                    cost=step*int(use)
                    a=assigned(r,b,state,cost)
                    result=r['paths'][a]
                    assert cost+len(a.strip('-'))<=b
                    scores.append((result['keep'],result['undo'],len(a.strip('-')),cost,
                                   len(test['observed'])*int(use and step>0),test['predicate_evals']*int(use and step>0)))
                summary.append(dict(variant=variant,cap=k,check_cost=step,budget=b,**dict(zip(
                    ('keep','undo','writes','spent','inputs','predicate_evals'),map(statistics.mean,zip(*scores))))))
    assert len(clones)==120
    emit(folder/'rewrites.jsonl',clones,verify)
    emit(folder/'selected.jsonl',evidence,verify)
    save(folder,'targeted.csv',summary,verify)
    for r in summary:
        if r['budget'] in (4,5) and (r['budget']==4 or r['check_cost']==2):
            print(r)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    run(OUT,ap.parse_args().check)
