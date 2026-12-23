"""Independent archive, prefix, split, interval and trust checks. No GPU or network."""
import hashlib
import json
import runpy
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
import numpy as np
from source21 import DATA,OUT,ROOT,prev,replay,streams,events,r
from cuts import public_rows
from gate import screen
from metrics import WINDOWS


def runs():
    assert json.loads((DATA/'policy.json').read_text())==json.loads((prev.DATA/'policy.json').read_text())
    steps=tokens=0
    cases={}
    for p in 'ABCD':
        for line in (DATA/(p+'.jsonl')).read_text().splitlines():
            raw=json.loads(line)['events']
            if p=='D':
                assert len(raw)==3
            for e in raw:
                tokens+=e[1] if p=='A' else e['tokens']
                steps+=1
        for run in replay(p):
            events0=run[7]
            k=len(events0)//2
            clipped=(*run[:7],events0[:k],None)
            whole=streams.controlled(run)
            assert tuple(v[:k] for v in whole)==streams.controlled(clipped)
            if p=='B':
                cases[run[2]]=events0
            if p=='D':
                assert events0[:29]==cases[run[2]][:29]
    print('Replayed 106 runs, 40 continuations, actions',steps,'tokens',tokens,flush=True)


def ancestry():
    # Recheck the overlap against the previous archive. Decode the exact same event targets.
    for p in 'OSX':
        old=iter(events.public(p))
        same=new=0
        for h,y,z,i,n in public_rows(p):
            if h['short']:
                assert i==9
                new+=1
                continue
            a,b,c,j,k=next(old)
            assert (h['rid'],y,i,n)==(a['rid'],b,j,k)
            assert z[:i+1]==c[:j+1]
            same+=1
        assert next(old,None) is None
        print(p,'old points',same,'additional',new,flush=True)


def audit():
    read=lambda name:list(r.read(OUT/(name+'.csv')))
    key=lambda z:tuple(z[n] for n in ('part','mode','view'))
    score={(*key(z),z['target'],z['model']):z for z in read('risk')}
    group=defaultdict(list)
    for z in read('groups'):
        name='matched' if z['model']==z['view'] and z['view']!='all' else z['model']
        group[(*key(z),'terminal',name)].append(z)
    for k,rows in group.items():
        n=sum(int(z['n']) for z in rows)
        assert n==int(score[k]['n'])
        residual=np.array([list(map(float,z['residuals'].split())) for z in rows])
        assert abs(abs(residual.sum(0)).sum()/n-float(score[k]['ece']))<1e-7
        assert abs(sum(float(z['err2']) for z in rows)/n-float(score[k]['brier']))<1e-7
    for z in read('effects'):
        a,b=(score[(*key(z),'terminal',z[j])] for j in ('base','rich'))
        for field in ('ece','brier'):
            assert abs(float(a[field])-float(b[field])-float(z[field]))<1e-7
            assert float(z[field+'_lo'])<=float(z[field+'_hi'])
    assert all(int(z['violations'])==0 for z in read('checks'))
    rows=read('gate')
    cells=defaultdict(list)
    by_game=defaultdict(int)
    for z in read('subgroups'):
        by_game[key(z)]+=int(z['n'])
    for z in read('cells'):
        assert int(z['known']) in (0,int(z['n']))
        cells[(*key(z),z['target'])].append(z)
    last={}
    for z in rows:
        k=(*key(z),z['target'])
        tol=float(z['tolerance'])
        items=cells[k]
        allow=[v for v in items if int(v['known']) and v['upper'] and float(v['upper'])<=tol]
        assert sum(int(v['n']) for v in items)==int(z['n'])
        assert sum(int(v['n']) for v in allow)==int(z['accepted'])
        accept=int(z['accepted'])
        assert accept>=last.get(k,0)
        last[k]=accept
        if z['mode']=='game':
            assert accept==0
        if z['mode']=='fresh':
            assert int(z['unseen'])==0
        if tol==.1 and z['target']=='terminal' and z['view'] in WINDOWS:
            assert by_game[key(z)]==accept
        if not accept:
            assert z['accepted_ece']==z['bad']==''
        else:
            err=defaultdict(float)
            for v in allow:
                err[v['bin']]+=int(v['n'])*(float(v['forecast'])-float(v['observed']))
            assert abs(sum(map(abs,err.values()))/accept-float(z['accepted_ece']))<1e-7
    # Repeating one run cannot create new evidence.
    u=np.arange(30)
    y=u%2
    for k,factor in [(np.zeros(30,int),np.inf),(u,1)]:
        upper,stat=screen(k,k,y,y*.98+.01)
        assert (np.isfinite(upper) and upper<.05) if factor==1 else not np.isfinite(upper)
    assert not np.isfinite(screen(u,u,np.zeros(30),np.zeros(30))[0])
    points={}
    for z in r.compressed(OUT/'local.jsonl.gz'):
        k=z['rid'],z['k']
        assert k not in points
        points[k]=z
        for q in z['pred'].values():
            assert abs(sum(q[:3])-1)<1e-6 and all(a<=b for a,b in zip(q[3:6],q[4:7]))
            assert q[7]<=q[6] and (not z['floor'] or q[2]==0)
            if z['left']<=10:
                assert q[7]<=q[0]
        if z['rid'].startswith('D/') and z['k']<=29:
            base=points['B/'+z['rid'][2:],z['k']]
            assert z['pred']==base['pred'] and z['phase_ok']==base['phase_ok']
    print('Verified',len(score),'risk rows,',len(rows),'gate rows,',len(group),'group summaries',flush=True)


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('enable assertions')
    if '--old' in sys.argv:
        ancestry()
    if '--old-only' in sys.argv:
        sys.exit()
    runs()
    audit()
    if '--replay' in sys.argv:
        from evaluate21 import run
        with tempfile.TemporaryDirectory() as folder:
            dest=Path(folder)
            run(dest)
            assert {p.name for p in dest.iterdir()}=={p.name for p in OUT.iterdir()}
            for f in dest.iterdir():
                assert f.read_bytes()==(OUT/f.name).read_bytes(),f
            print('Exact replay')
    if '--full' in sys.argv:
        runpy.run_path(str(ROOT/'publish21.py'))['build'](check=True)
        for line in (ROOT/'SHA256SUMS').read_text().splitlines():
            expected,name=line.split('  ',1)
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==expected,name
        print('Report and hashes checked')
