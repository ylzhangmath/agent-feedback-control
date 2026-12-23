"""Replay and consistency audit. Never invokes an executor or performs live inference."""
import hashlib
import json
import runpy
import sys
import tempfile
from collections import defaultdict
from itertools import product
from pathlib import Path
from statistics import mean
import numpy as np
from cohorts import ROOT,OUT,DATA,PREV,PARTS,heldout,live,r,streams
from events import STATES,ENCODE,READ,allowed,bucket,T,F,F3,F10,F20,G,L,H
from joint20 import distribution,tilt,MODELS


def masks():
    # Independent path enumeration for three named obligations, starting at 0 or 2 of 3.
    # Only the state at the horizon matters. Hitting earlier may be followed by a reversal.
    for left in (1,2,3,4,9,10,11,20,21,36,100):
        for p in PARTS:
            for floor,one in [(0,0),(1,0),(0,1)]:
                mask=allowed(p,left,floor,one)
                assert mask.any()
                x=READ[mask]
                assert (x[:,G:L+1].sum(1)==1).all()
                assert (np.diff(x[:,F3:F+1],axis=1)>=0).all()
                assert (x[:,F]>=x[:,T]).all()
                if p=='A':
                    assert (x[:,F]==x[:,T]).all() and (x[:,G]>=x[:,F10]).all()
                if floor:
                    assert not x[:,L].any()
                if left<=10 and p!='O':
                    assert (x[:,T]<=x[:,G]).all()
                for j,h in [(F3,3),(F10,10),(F20,20)]:
                    if h>=left:
                        assert (x[:,j]==x[:,F]).all()
                if left==1:
                    assert (x[:,F]==x[:,T]).all()
                # Stress calibration on extreme scores without assigning forbidden mass.
                for s in (.2,1.,4.):
                    y=tilt(np.linspace(-200,200,len(STATES))[None,:],
                            np.array([np.log(s)]+[10.,-3.,4.]*3))
                    q=distribution(y,mask[None,:])
                    assert abs(q.sum()-1)<1e-12 and np.all(q[:,~mask]==0)
    for length in (1,2,3,4):
        for start in (0,3):
            for seq in product(range(8),repeat=length):
                end=seq[-1]
                trend=L if (start&end)!=start else G if start!=end else H
                hit=next((i for i,v in enumerate(seq,1) if v==7),0)
                assert allowed('B',length,start==0,start==3)[ENCODE[trend,bucket(hit),int(end==7)]]
    assert allowed('B',12,False,False)[ENCODE[L,1,0]]
    assert not allowed('A',12,False,False)[ENCODE[L,1,0]]
    # If the number of original achievements is unknown, do not leak the hidden floor.
    assert allowed('M',20,False,False)[ENCODE[L,0,0]]


def archive():
    assert json.loads((DATA/'policy.json').read_text())==json.loads((PREV/'data/policy.json').read_text())
    total=tokens=0
    for p in 'ABC':
        for line in (DATA/(p+'.jsonl')).read_text().splitlines():
            for z in json.loads(line)['events']:
                total+=1
                tokens+=z[1] if p=='A' else z['tokens']
        for run in heldout(p):
            j=len(run[7])//2
            clipped=(*run[:7],run[7][:j],(run[-1][0],run[-1][1][:j]) if p=='C' else None)
            for missing in ([False,True] if p=='C' else [False]):
                whole=streams.controlled(run,missing)
                ending=streams.controlled(clipped,missing)
                assert tuple(v[:j] for v in whole)==ending
    print('Replayed 116 executions,',total,'actions,',tokens,'input tokens and prefix cuts')


def audit():
    masks()
    files=lambda k:list(r.read(OUT/(k+'.csv')))
    stats={(z['part'],z['target'],z['view'],z['model']):z for z in files('risk')}
    fx=files('effects')
    for z in fx:
        a,b=(stats[z['part'],z['target'],z['view'],z[k]] for k in ['base','rich'])
        assert z['n']==a['n']==b['n']
        for name,field in [('brier','delta'),('ece','ece_drop')]:
            assert abs(float(a[name])-float(b[name])-float(z[field]))<2e-8
    for z in files('checks'):
        if z['model'] in MODELS[1:]:
            assert int(z['violations'])==0
    grouped=defaultdict(list)
    for z in r.compressed(OUT/'task_risks.jsonl.gz'):
        for model,val in z.items():
            if model in MODELS+['raw']:
                grouped[z['part'],z['target'],'all',model].append(val)
    assert set(grouped)=={k for k in stats if k[2]=='all'}
    for k,vals in grouped.items():
        assert abs(mean(vals)-float(stats[k]['brier']))<2e-8
    by_run=defaultdict(lambda:defaultdict(list))
    keys=defaultdict(dict)
    for z in r.compressed(OUT/'forecasts.jsonl.gz'):
        p=z['part']
        key=z['rid'],z['k']
        assert key not in keys[p]
        keys[p][key]=z['label']
        y=READ[ENCODE[tuple(z['label'])]]
        for name in MODELS:
            pred=np.array(z[name])
            assert abs(pred[:3].sum()-1)<1e-6
            assert np.all(np.diff(pred[3:7])>=-1e-6) and pred[T]<=pred[F]+1e-6
            if name!='repair':
                if z['left']<=10:
                    assert pred[T]<=pred[G]+1e-6
                if z['floor']:
                    assert pred[L]==0
            for task,sl in [('trend',slice(0,3)),('ever',F),('terminal',T)]:
                by_run[p,task,'all',name][z['rid']].append(float(np.sum((pred[sl]-y[sl])**2)))
    assert keys['C']==keys['M']
    for k,batches in by_run.items():
        assert abs(mean(map(mean,batches.values()))-float(stats[k]['brier']))<4e-8
    assert len(files('heldout'))==116
    print('Verified',len(fx),'paired contrasts and',len(stats),'risks')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('run with assertions')
    archive()
    audit()
    if '--replay' in sys.argv:
        import evaluate
        with tempfile.TemporaryDirectory() as folder:
            dst=Path(folder)
            evaluate.run(dst)
            assert {p.name for p in dst.iterdir()}=={p.name for p in OUT.iterdir()}
            for path in dst.iterdir():
                assert path.read_bytes()==(OUT/path.name).read_bytes(),path
        print('Exact archive replay')
    if '--full' in sys.argv:
        runpy.run_path(str(ROOT/'publish20.py'))['build'](check=True)
        paths=(ROOT/'SHA256SUMS').read_text().splitlines()
        for line in paths:
            sha,name=line.split('  ',1)
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==sha,name
        print('Hashes verified',len(paths))
