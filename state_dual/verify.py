"""Checks on the compact archive, plus optional raw-to-prefix reproduction."""
import argparse
from collections import Counter
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np

import shared as io
import observe
import evaluate
import controlled
import reading
import cooking


def examples():
    state=observe.Tracker()
    def get(raw):
        return state.step('stock','get_product_details',{'id':'xx2'},raw)
    assert get('{"product_id":"xx2","stock":"ready","timestamp":1}')['dk'][0]
    assert get('{"product_id":"xx2","stock":"ready","timestamp":2}')['dk'][3]
    assert get('{"product_id":"xx2","stock":"out"}')['dk'][2]
    assert get('not found')['dk'][4] and not get('not found')['dk'][4]
    assert not get('{}')['dk'][0]
    assert observe.fields({'x':['one','two']},'d')==observe.fields({'x':['two','one']},'d')
    def send(value):
        return state.step('send a message','send_message',{'message_id':'xx2'},value)['dy'][:3]
    assert send('')==send('not allowed')==[0,0,0]
    assert send('ack')==[1,0,0] and send('ack')==[0,0,1] and send('changed')==[0,1,0]
    recipe='Ingredients:\n apple\nDirections:\n prepare meal\n'
    assert list(cooking.observations([recipe,recipe+'Your score just changed.','no',recipe.replace('apple','pear')]))==[
        [1,1],[2,1],[0,0],[1,1]]
    fake=dict(initial=0,rid='x',game='T',seed=1,scores=[0,0,1],maximum=2,reads=[[1,1,1]],ends=[2])
    assert next(cooking.outcomes(fake,2,'transcript'))['rise']==1
    assert not next(cooking.outcomes(fake,2,'first_game'))['eligible']


def raw(folder,path):
    import collect
    assert list(observe.inputs(folder))==list(io.read('prefix'))
    prefix={r['rid']:r['observations'] for r in io.read('prefix')}
    old={r['rid']:r['steps'] for r in io.read('steps',io.PREV/'data')}
    count=0
    for kind in observe.KINDS:
        for ix,r in enumerate(observe.source.load(folder,kind)):
            rid=kind+'-'+str(ix)
            if rid not in prefix:
                continue
            z=r['messages']
            _,obs=collect.observe(r,kind)
            assert list(collect.scored(r,kind,obs,list(collect.reference(r,kind))))==old.pop(rid)
            expected=prefix.pop(rid)
            for j,v in enumerate(expected):
                # Physically truncate after this receipt, including partial user turns.
                assert list(observe.observe(z[:v['i']+2],kind))==expected[:j+1]
                count+=1
    assert not old and not prefix and count==3404
    assert list(cooking.inputs(path,audit=True))==list(io.read('cooking'))
    print('Raw sources, inherited labels, 3404 truncated APB prefixes, cooking midpoints OK')


def verify():
    examples()
    rows,xs=evaluate.combine()
    assert Counter(r['fine'] for r in rows)=={-1:1200,0:297,1:511,2:150,3:1246}
    assert not observe.NAMES.keys() & observe.READ
    assert all(np.isfinite(x).all() for x in xs.values())
    for key in ['rid','original','task']:
        print(key,len(set(r[key] for r in rows)))
    for name,ix in evaluate.slices(rows):
        sizes=[r['size'] for r,q in zip(rows,ix) if q]
        print(name,'digest bytes, p50/p95/max',np.percentile(sizes,[50,95,100]))
    original=io.OUT
    with TemporaryDirectory() as d:
        io.OUT=Path(d)
        try:
            evaluate.evaluate()
            reading.audit()
            controlled.audit()
            cooking.audit()
            files=sorted(p.name for p in io.OUT.glob('*.csv'))
            assert files==sorted(p.name for p in original.glob('*.csv'))
            for name in files:
                assert (io.OUT/name).read_bytes()==(original/name).read_bytes(),name
            with (io.OUT/'performance.csv').open() as f:
                old={r['split']:r['score'] for r in csv.DictReader(f) if r['method']=='old' and
                     r['subset']=='all' and r['level']=='coarse'}
            assert old=={'question':'0.589271','domain':'0.461569'}
            print('Matched',len(files),'CSV files including predictions and diagnostics')
        finally:
            io.OUT=original


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--raw',nargs=2,type=Path,metavar=('APB_DIR','TEXTWORLD_PARQUET'))
    args=ap.parse_args()
    if args.raw:
        raw(*args.raw)
    verify()
