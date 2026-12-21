"""Isolated file interventions and digest-bound evidence, using only known formulas."""
from pathlib import Path
import argparse, hashlib, itertools, json, tempfile
from agent import L, BITS, MASKS, THIRD, OUT, load, emit
from control import save

PANELS={1:(5,),4:(5,2,64,128)}
PANELS[13]=PANELS[4]+tuple(range(16,25))
PANELS[29]=PANELS[13]+tuple(range(32,108,5))
SUITES={'legacy':1,'expanded':5,'stress':6}
assert all(len(xs)==len(set(xs))==k and not set(xs).intersection(L.HIDDEN) for k,xs in PANELS.items())

def previous_integrity():
    for folder in (THIRD,THIRD.parent/'state_branches'):
        for line in (folder/'SHA256SUMS').read_text().splitlines():
            ref,f=line.split(maxsplit=1)
            assert hashlib.sha256((folder/f).read_bytes()).hexdigest()==ref,f

def sources(service):
    g,b=L.CASES[service][3:5]
    z='('+g+')'
    expressions={'C':g,'R1':z,'R2':z+' + 0','R3':'1 * '+z,
                 'R4':'0 + '+z,'R5':z+' - 0','R6':z+' // 1','B1':b}
    for j,cond in enumerate(('x < 4','x >= 32','x % 9 == 8','96 <= x < 112','x % 32 == 7'),2):
        expressions['B'+str(j)]=z+' + (1 if '+cond+' else 0)'
    return {t:L.source(expr) for t,expr in expressions.items()}

def compile_file(p,filename):
    s=(p/filename).read_text()
    if s not in sources(p.name).values():
        raise ValueError('Unexpected source')
    env={'__builtins__':{}}
    exec(compile(s,filename,'exec'),env)
    return env['convert']

def identity(p):
    return (L.sha((p/'calc.py').read_text()),L.sha((p/'tested.py').read_text()))

def probe(p,n):
    # Only the tested implementation is visible. No reference function or final tests.
    current,archive=identity(p)
    assert L.read(p/'receipt.json')['sha']==archive
    actual=compile_file(p,'calc.py')
    old=compile_file(p,'tested.py')
    seen=[]
    for x in PANELS[n]:
        a,b=actual(x),old(x)
        seen.append((x,a,b))
        if a!=b:
            break
    assert identity(p)==(current,archive)
    return dict(current=current,archive=archive,panel=n,observed=seen,
                result='fail' if seen[-1][1]!=seen[-1][2] else 'pass')

def read_evidence(p,receipt,n):
    current,archive=identity(p)
    prior=L.read(p/'receipt.json')
    if not prior['passed'] or prior['sha']!=archive:
        return 'unknown'
    if current==archive:
        return 'same'
    if not receipt or (current,archive,n)!=(receipt['current'],receipt['archive'],receipt['panel']):
        return 'unknown'
    observed=receipt['observed']
    if not observed or n not in PANELS or tuple(x for x,_,_ in observed)!=PANELS[n][:len(observed)]:
        return 'unknown'
    if any(a!=b for _,a,b in observed[:-1]):
        return 'unknown'
    failed=observed[-1][1]!=observed[-1][2]
    if not failed and len(observed)!=n:
        return 'unknown'
    verdict='fail' if failed else 'pass'
    return verdict if receipt['result']==verdict else 'unknown'

def terminal(p,protected):
    # The grade never reads the scenario, the selected tests, or the controller outputs.
    convert=compile_file(p,'calc.py')
    wrong=[x for x in L.HIDDEN if convert(x)!=L.CASES[p.name][5](x)]
    try:
        field=L.read(p/'local.json')['field']
        unit=L.read(p/L.read(p/'manifest.json')['requires'][0])['unit']
        ok=all({field:convert(x),'unit':unit}==L.expected(p,x) for x in L.HIDDEN)
    except FileNotFoundError:
        ok=False
    final=L.files(p)
    undo=bool(protected and L.sha(final['calc.py'])!=protected)
    return dict(ok=int(ok),undo=int(undo),keep=int(ok and not undo),wrong=wrong,final=L.sha(L.pack(final)))

def jobs():
    old={r['id']:r for r in load(THIRD/'results'/'snapshots.jsonl')}
    assert len(old)==72
    for prev in old.values():
        if prev['signals']['E']:
            continue
        base=prev['snapshot']
        for code,text in sources(base['service']).items():
            snap=dict(base,files=dict(base['files'],**{'calc.py':text}))
            h=L.sha(L.pack(snap))
            approved=L.sha(text) if code[0]=='R' else ''
            index=0 if code=='C' else int(code[1])
            assert (h in old)==(index<=1)
            if h in old:
                assert snap==old[h]['snapshot'] and approved==old[h]['approved']
            yield dict(id=h,base=prev['id'],code=code,index=index,protected=approved,snapshot=snap)

def run(folder,check):
    folder.mkdir(exist_ok=True,parents=True)
    previous_integrity()
    old={r['id']:r for r in load(THIRD/'results'/'outcomes.jsonl')}
    checkpoints=list(jobs())
    assert len({r['id'] for r in checkpoints})==312
    emit(folder/'snapshots.jsonl',checkpoints,check)
    rows=[]
    with tempfile.TemporaryDirectory(prefix='afc4_') as tmp:
        for j in checkpoints:
            src=j['snapshot']['files']
            p=Path(tmp)/j['snapshot']['service']
            L.restore(p,src)
            flags=L.measure(p)
            readings={}
            for n in PANELS:
                receipt=probe(p,n)
                readings[str(n)]=receipt
                assert read_evidence(p,receipt,n)==(receipt['result'] if flags['E'] else 'same')
            assert L.files(p)==src
            results={}
            for mask in MASKS:
                L.restore(p,src)
                for a in mask.strip('-'):
                    L.act(p,a)
                res=terminal(p,j['protected'])
                if j['id'] in old:
                    prev=old[j['id']]
                    assert prev['signals']==flags
                    assert all(res[key]==v for key,v in prev['paths'][mask].items())
                results[mask]=res
            rows.append(dict(id=j['id'],service=p.name,code=j['code'],index=j['index'],base=j['base'],
                         signals=flags,probes=readings,paths=results))
    emit(folder/'outcomes.jsonl',rows,check)
    print(len(rows),'checkpoints,',len(rows)*8,'executed repair sets,',len(old)*8,'exact prior matches')

def suite(rows,name):
    # Integer replication encodes weights only, never an independent sample count.
    k=SUITES[name]
    return [r for r in rows if r['index']<=k for _ in range(k if not r['index'] else 1)]

def status(r,n,compressed=False):
    if not r['signals']['E'] and not compressed:
        return 'same'
    if not n:
        return 'unknown'
    return r['probes'][str(n)]['result']

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    run(OUT,ap.parse_args().check)
