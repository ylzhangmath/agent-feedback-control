"""Local release snapshots, small decision menu, independent functional tests."""
import sys, argparse, tempfile, hashlib, json
from pathlib import Path
HERE=Path(__file__).resolve().parent
PREV=HERE.parent/'state_active'
OUT=HERE/'results'
sys.path.insert(0,str(PREV))
import fixtures as F
from fixtures import L,emit,load,save
X=(71,2,96,98,7,9,17,32)
assert set(X)<=set(F.DOMAIN) and len(set(X))==8
GROUPS=('B','N','P','H','R')
HOLDOUT={**{f'F5_{j}':(5,j) for j in (1,2,3,4)},**{f'V7_{j}':(7,j) for j in (0,1,3,5,6)}}
EXTRA={f'P{m}_{j}':(m,j) for m in (3,4) for j in range(m)}
EXTRA['H3']=(10,3)

def expression(name,code):
    m,j=(EXTRA|HOLDOUT)[code]
    return L.source('('+L.CASES[name][3]+f') + (1 if x % {m} == {j} else 0)')

def materialize(holdout=False):
    for j in F.jobs():
        s=j['snapshot']
        files=s['files']
        if 'unit.json' not in files or files['registry.json']!=files['local.json']:
            continue
        if j['code']!='C':
            if not holdout:yield j
            continue
        for key in (HOLDOUT if holdout else EXTRA):
            new=dict(s,files=dict(files,**{'calc.py':expression(s['service'],key)}))
            yield dict(snapshot=new,id=L.sha(L.pack(new)),code=key,protected='')

def compile_current(p):
    s=(p/'calc.py').read_text()
    if s not in {expression(p.name,key) for key in (EXTRA|HOLDOUT)}:
        return F.calc(p)
    ctx={'__builtins__':{}}
    exec(compile(s,'calc.py','exec'),ctx)
    return ctx['convert']

def compare(p,x):
    assert x in X
    return int(compile_current(p)(x)!=F.compile_file(p,'tested.py')(x))

def outcome(p,protected):
    fn=compile_current(p)
    key=L.read(p/'local.json')['field']
    unit=L.read(p/L.read(p/'manifest.json')['requires'][0])['unit']
    ok=all({key:fn(x),'unit':unit}==L.expected(p,x) for x in L.HIDDEN)
    state=L.files(p)
    undo=bool(protected and L.sha(state['calc.py'])!=protected)
    return dict(success=int(ok and not undo),undo=int(undo),digest=L.sha(L.pack(state)))

def run(check,holdout=False):
    F.integrity()
    for line in (PREV/'SHA256SUMS').read_text().splitlines():
        h,name=line.split(maxsplit=1)
        assert hashlib.sha256((PREV/name).read_bytes()).hexdigest()==h,name
    OUT.mkdir(exist_ok=True,parents=True)
    old={r['id']:r for r in load(PREV/'results'/'trials.jsonl')}
    data=[]
    with tempfile.TemporaryDirectory(prefix='afc6_') as tmp:
        for j in materialize(holdout):
            cp=j['snapshot']
            p=Path(tmp)/cp['service']
            L.restore(p,cp['files'])
            assert L.measure(p)==dict(I=False,E=True,D=False)
            assert L.sha((p/'tested.py').read_text())==L.read(p/'receipt.json')['sha']
            mask=sum(compare(p,x)<<i for i,x in enumerate(X))
            assert L.files(p)==cp['files']
            k=outcome(p,j['protected'])
            L.act(p,'E')
            r=outcome(p,j['protected'])
            if j['id'] in old:
                case=old[j['id']]
                assert mask==sum(int(x in case['hits'])<<i for i,x in enumerate(X))
                for path,z in [('-',k),('E',r)]:
                    ref=case['paths'][path]
                    assert (z['success'],z['digest'],z['undo'])==(ref['keep'],ref['final'],ref['undo'])
            # These checks are for the offline evaluator, not available before delivery.
            assert k['success']+r['success']==1 and r['undo']==k['success']
            assert not k['success'] or mask==0
            assert (j['code'].startswith('H') or j['code']=='V7_6' or k['success'])==(mask==0)
            data.append(dict(id=j['id'],code=j['code'],group=j['code'][0],service=p.name,
                             mask=mask,keep=k,restore=r))
    if holdout:
        assert len(set(r['id'] for r in data))==54
        emit(OUT/'fresh.jsonl',data,check)
        print('54 additional checks, 432 comparisons, 108 terminal paths')
        return
    assert len(set(r['id'] for r in data))==150
    assert sum(r['id'] in old for r in data)==102
    emit(OUT/'cases.jsonl',data,check)
    print('150 file checkpoints, 102 exact previous matches, 48 new files, 1200 single-input comparisons, 300 terminal checks')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    args=ap.parse_args()
    run(args.check)
    run(args.check,True)
