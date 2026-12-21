"""Re-execute stored releases and the additional interval-error variants on disk."""
import argparse, hashlib, json, sys, tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
PREV=HERE.parent/'state_evidence'
OUT=HERE/'results'
sys.path.insert(0,str(PREV))
from lab4 import L, MASKS, PANELS, previous_integrity, terminal, compile_file, load, emit, save

DOMAIN=tuple(x for x in range(1,129) if x not in L.HIDDEN)
INTERVALS=((1,4),(5,12),(13,20),(21,32),(33,128))

def variant(name,a,b):
    return L.source('('+L.CASES[name][3]+f') + (1 if {a} <= x <= {b} else 0)')

def calc(p):
    s=(p/'calc.py').read_text()
    if s not in {variant(p.name,a,b) for a,b in INTERVALS}:
        return compile_file(p,'calc.py')
    env={'__builtins__':{}}
    exec(compile(s,'calc.py','exec'),env)
    return env['convert']

def grade(p,guard):
    f=calc(p)
    wrong=[x for x in L.HIDDEN if f(x)!=L.CASES[p.name][5](x)]
    try:
        key=L.read(p/'local.json')['field']
        unit=L.read(p/L.read(p/'manifest.json')['requires'][0])['unit']
        ok=all({key:f(x),'unit':unit}==L.expected(p,x) for x in L.HIDDEN)
    except FileNotFoundError:
        ok=False
    state=L.files(p)
    undo=bool(guard and guard!=L.sha(state['calc.py']))
    return dict(ok=int(ok),undo=int(undo),keep=int(ok and not undo),wrong=wrong,final=L.sha(L.pack(state)))

def integrity():
    previous_integrity()
    for line in (PREV/'SHA256SUMS').read_text().splitlines():
        ref,path=line.split(maxsplit=1)
        assert hashlib.sha256((PREV/path).read_bytes()).hexdigest()==ref,path

def jobs():
    for job in load(PREV/'results'/'snapshots.jsonl'):
        yield job
        if job['code']!='C':
            continue
        cp=job['snapshot']
        for j,(a,b) in enumerate(INTERVALS,1):
            src=dict(cp['files'],**{'calc.py':variant(cp['service'],a,b)})
            new=dict(cp,files=src)
            yield dict(id=L.sha(L.pack(new)),base=job['id'],code=f'N{j}',protected='',snapshot=new)

def run(verify=False):
    integrity()
    OUT.mkdir(exist_ok=True)
    bank={z['id']:z['differences'] for z in load(PREV/'results'/'bank.jsonl')}
    prev={z['id']:z for z in load(PREV/'results'/'outcomes.jsonl')}
    rows=[]
    with tempfile.TemporaryDirectory(prefix='afc5_release_') as tmp:
        for job in jobs():
            cp=job['snapshot']
            p=Path(tmp)/cp['service']
            assert L.sha(L.pack(cp))==job['id']
            L.restore(p,cp['files'])
            sig=L.measure(p)
            assert L.sha((p/'tested.py').read_text())==L.read(p/'receipt.json')['sha']
            f=calc(p)
            ref=compile_file(p,'tested.py')
            diff=[x for x in DOMAIN if f(x)!=ref(x)]
            assert L.files(p)==cp['files']
            paths={}
            for mask in MASKS:
                L.restore(p,cp['files'])
                for a in mask.strip('-'):
                    L.act(p,a)
                paths[mask]=grade(p,job['protected'])
            if job['id'] in prev:
                original=prev[job['id']]
                assert paths==original['paths'] and diff==bank[job['id']] and sig==original['signals']
            rows.append(dict(id=job['id'],code=job['code'],service=p.name,signals=sig,hits=diff,
                        paths=paths,bad=int(bool(paths['-']['wrong']))))
    assert len({r['id'] for r in rows})==432 and len(bank)==312
    assert all(r['bad']==int(r['code'][0] in 'BN') for r in rows)
    emit(OUT/'trials.jsonl',rows,verify)
    print(len(rows),'states,',len(rows)*len(DOMAIN),'paired inputs,',len(rows)*8,'repair sets. Old checks matched.')

def dataset(rows,mode='known'):
    assert mode in ('known','shift','mix')
    allowed={'known':'BRC','shift':'NRC','mix':'BNRC'}[mode]
    return [r for r in rows if r['code'][0] in allowed]

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    run(ap.parse_args().check)
