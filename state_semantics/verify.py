"""Deterministic offline rebuild. With --raw, regenerate public features and test prefix invariance."""
import argparse
import csv
import gzip
import tempfile
from pathlib import Path
import time
import base
import classify
import collect
import diagnostics
import objects
import outcomes
import secondary
import uncertainty

DATA, OUT = base.DATA, base.OUT


def summary():
    t0 = time.monotonic()
    runs = base.read('steps')
    assert len(runs)==357 and sum(r['n'] for r in runs)==5698
    assert all(set(t)=={'context','now','i','pos','label','fine'} and len(t['context'])==14
               and len(t['now'])==7 for r in runs for t in r['steps'])
    assert all(r['n']>=10 and len(r['steps'])<=r['n'] for r in runs)
    points = classify.classify(runs)
    assert len(points)==3404
    assert all(r['fine']=='other' or (r['label']==-1 if r['fine']=='error'
               else r['label']==0 if r['fine']=='neutral' else r['label']==1) for r in points)
    classify.tables(runs, points)
    outcomes.run()
    secondary.calculate()
    diagnostics.outcomes()
    base.write('intervals',uncertainty.intervals())
    for row in base.read('objects'):
        assert len(row['slots'])==row['n']==len(row['plain'])==len(row['codes'])
        assert all(0<=int(x)<=row['estimate'] for x in row['slots'])
        assert all(s<t<=row['n'] and row['codes'][t-1]=='G' for s,_,t in row['candidates'] if t)
    expected = {p.name for p in OUT.glob('*.csv')}
    assert expected=={p.name for p in base.OUT.glob('*.csv')}
    for name in expected:
        assert (OUT/name).read_bytes()==(base.OUT/name).read_bytes(), name
    print(len(expected),'CSV files matched',round(time.monotonic()-t0,3),'s',flush=True)


def raw(folder, parquet):
    start = time.monotonic()
    collect.apb(folder)
    base.save('agency',collect.agency(folder))
    secondary.extract(folder)
    base.save('objects',objects.extract(parquet))
    expected = {p.name for p in DATA.glob('*.gz')}
    assert expected=={p.name for p in base.DATA.glob('*.gz')}
    for name in expected:
        assert gzip.open(DATA/name).read()==gzip.open(base.DATA/name).read(), name
    print('recreated',len(expected),'inputs in',round(time.monotonic()-start,3),'s',flush=True)
    tests = 0
    for domain in collect.APPS:
        for r in base.load(folder,domain):
            if len(r['step_labels'])<10:
                continue
            assert sorted(map(int,r['step_labels']))==[i for i,m in enumerate(r['messages']) if m['role']=='assistant']
            _, all_steps = collect.observe(r,domain)
            for item in all_steps:
                # Physically remove all later turns and all annotation keys, retain only the prefix.
                prefix = {'messages':r['messages'][:item['i']+2]}
                assert collect.observe(prefix,domain)[1][-1]==item
                tests+=1
    print('verified',tests,'APB cut prefixes',flush=True)
    assert tests==3404
    import pyarrow.parquet as pq
    import json
    seen = set()
    tests = 0
    for block in pq.ParquetFile(parquet).iter_batches(32,columns=['transcript_id','turns','game','total_steps']):
        for row in block.to_pylist():
            if row['transcript_id'] in seen:
                continue
            seen.add(row['transcript_id'])
            if 'Pick' not in row['game'] or row['total_steps']<20:
                continue
            z=json.loads(row['turns'])
            contract=objects.compile_goal(z[0]['content'].split('Your task is to: ')[-1].strip())
            k=row['total_steps']//2
            visible=[{'content':m['content']} for m in z[:2*k+1]]
            clipped=objects.monitor(contract, visible)
            whole=objects.monitor(contract,z)
            assert all(clipped[field]==whole[field][:k] for field in ('codes','slots','plain'))
            tests+=1
    print('verified',tests,'ALFWorld midpoint prefixes',flush=True)
    assert tests==3430


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--raw',nargs=2,type=Path,metavar=('JSON_DIR','PARQUET'))
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        base.OUT=Path(tmp)/'out'
        if args.raw:
            base.DATA=Path(tmp)/'features'
            raw(*args.raw)
        summary()
