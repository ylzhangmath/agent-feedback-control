"""Independent event matching, cutoff, and on-disk result audit."""
from collections import defaultdict
import json,sys,tempfile
from pathlib import Path
import numpy as np
import source22 as src
from source22 import OUT,r,m
from observe import observer
import warning

def audit(out=OUT,parts='ABC'):
    ref=defaultdict(list)
    saved=defaultdict(list)
    for row in r.compressed(out/'scores.jsonl.gz'):
        ref[row['p'],row['e']].append(row)
        assert row['due']==0 or row['k']<row['due']<=row['k']+6
    for z in r.read(out/'signals.csv'):
        saved[z['part'],z['event'],z['model']].append((z['rid'],int(z['k']),int(z['target'])))
    counts=0
    for row in r.read(out/'alerts.csv'):
        p,key,model=row['part'],row['event'],row['model']
        ids=ref[p,key]
        assert len(ids)==int(row['n']) and sum(z['due']>0 for z in ids)==int(row['positives'])
        if row['pct']!='90' or model.startswith('no_'):
            continue
        log=saved[p,key,model]
        assert len(log)==int(row['alerts'])
        assert sum(not target for _,_,target in log)==int(row['false'])
        assert len(set((rid,t) for rid,_,t in log if t))==int(row['hits'])
        assert len(log)==sum(int(row[n]) for n in ('hits','repeats','false'))
        if not row['cut']:
            assert not log and float(row['unknown'])==1
            continue
        prev={}
        close=0
        for rid,k,t in log:
            assert k>prev.get(rid,-3)+2
            prev[rid]=k
        q=np.array([v['scores'][model] for v in ids])
        y=np.array([v['due']>0 for v in ids])
        assert abs(np.mean((q-y)**2)-float(row['brier']))<1e-7
        counts+=len(log)
    test=defaultdict(list)
    for z in r.read(out/'events.csv'):
        if z['model']=='joint':
            test[z['part'],z['event'],z['rid']].append(int(z['event_step']))
    for (p,key),seq in ref.items():
        for z in seq:
            k=z['k']
            assert z['due']==next((t for t in test[p,key,z['rid']] if k<t<=k+6),0)
    for p in parts:
        for run in src.replay(p):
            n=len(run[7])//2
            truncated=(*run[:7],[(e,None) for e,_ in run[7][:n]],None)
            assert list(observer(truncated))==list(observer(run))[:n]
    assert not any(int(z['mismatch']) for z in r.read(out/'detect.csv'))
    print('Checked',counts,'issued warnings and',sum(map(len,ref.values())),'event-cut pairs')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('enable assertions')
    audit()
    if '--replay' in sys.argv:
        with tempfile.TemporaryDirectory() as folder:
            dst=Path(folder)
            warning.run(dst)
            assert set(f.name for f in OUT.iterdir())==set(f.name for f in dst.iterdir())
            for f in OUT.iterdir():
                assert f.read_bytes()==(dst/f.name).read_bytes(),f
        print('Exact regeneration')
