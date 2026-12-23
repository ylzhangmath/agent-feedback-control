"""Regenerate frozen forecasts, compare bytes and independently check pairings and risks."""
import sys
import json
import hashlib
import tempfile
from statistics import mean
from collections import defaultdict
from pathlib import Path
import experiment
import audit
from live import ROOT,OUT,r,m
from risk import KEYS,MAJOR
from streams import public_iter


def check():
    assert __debug__
    audit.audit()
    effects=list(r.read(OUT/'effects.csv'))
    risks={(x['part'],x['target'],x['view'],x['model']):x for x in r.read(OUT/'risk.csv')}
    for v in effects:
        k=v['part'],v['target'],v['view']
        a,b=(risks[k+(v[field],)] for field in ['base','rich'])
        assert a['n']==b['n']==v['n'] and a['yes']==b['yes']==v['yes']
        assert abs(float(a['brier'])-float(b['brier'])-float(v['delta']))<2e-8
    predictions=defaultdict(dict)
    for z in r.compressed(OUT/'points.jsonl.gz'):
        ix=z['rid'],z['k']
        lookup=predictions[z['part'],z['target']]
        assert ix not in lookup
        lookup[ix]=z
    for p in ['A','B','C']:
        for label in KEYS:
            primary=predictions[p,label]
            for sibling in ['x'+p]+(['M'] if p=='C' else []):
                other=predictions[sibling,label]
                assert primary.keys()==other.keys()
                assert all(primary[i]['y']==other[i]['y'] for i in primary)
                if sibling=='M':
                    assert all(primary[i]['joint']==other[i]['joint'] for i in primary)
    for (p,label),rows in predictions.items():
        for model in MAJOR:
            if model not in next(iter(rows.values())):
                continue
            runs=defaultdict(list)
            for z in rows.values():
                assert 0<=z[model]<=1
                runs[z['rid']].append((z[model]-z['y'])**2)
            assert abs(mean(map(mean,runs.values()))-float(risks[p,label,'all',model]['brier']))<2e-8
    archive=defaultdict(list)
    for v in r.compressed(OUT/'clusters.jsonl.gz'):
        for model,x in v.items():
            if model not in ('part','target','task','rate'):
                archive[v['part'],v['target'],'all',model].append(x)
    assert set(archive)=={k for k in risks if k[2]=='all'}
    for k,values in archive.items():
        assert abs(mean(values)-float(risks[k]['brier']))<2e-8
    for z in r.read(OUT/'cost.csv'):
        assert int(z['n'])>0 and float(z['p95'])>=float(z['median'])>0
    assert sum(len(predictions[p,'P10']) for p in 'ABC')==3748
    print(len(effects),'paired contrasts,',len(risks),'risks verified')


if __name__=='__main__':
    check()
    if '--replay' in sys.argv:
        for p in ('O','S','X'):
            print(p,'prefix checks',audit.check_encoded(public_iter(p)))
        with tempfile.TemporaryDirectory() as folder:
            dst=Path(folder)
            experiment.run(dst)
            assert {f.name for f in dst.iterdir()}=={f.name for f in OUT.iterdir()}-{'cost.csv'}
            for f in dst.iterdir():
                assert f.read_bytes()==(OUT/f.name).read_bytes(),f.name
        print('Exact replay')
    if '--full' in sys.argv:
        import runpy
        runpy.run_path(str(ROOT/'publish.py'))['build'](check=True)
        files=(ROOT/'SHA256SUMS').read_text().splitlines()
        for row in files:
            h,name=row.split('  ',1)
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h,name
        print('Verified',len(files),'hashes')
