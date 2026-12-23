
"""Replay from source. No network, training, forecast, live action or refresh of reference labels."""
from pathlib import Path
import json
import tempfile
import hashlib
from copy import deepcopy
import sys
import pydantic
import runs as r
from runs import m
import joint, missing, contract, external


def resume(rows):
    gen=iter(rows)
    count=0
    for p,d,rid,cap,g,needs,q,batch in r.runs():
        s=m.initial(g,needs,cap,q)
        peak=0
        for i,(e,snaps,ref) in enumerate(batch,1):
            if i==len(batch)//2+1:
                s=json.loads(m.pack(s))
                count+=1
            z=m.step(s,e)
            record=next(gen)
            assert (p,rid,i)==(record['part'],record['rid'],record['k'])
            assert all(z[k]==record[k] for k in z)
            if e['edit'] and e['edit'][3]:
                peak=len(snaps[1])
            peak=max(peak,len(snaps[3]))
            assert peak-len(snaps[3])==z['D02']
            if p!='A':
                assert len(z['D15'])==z['filled']-len(snaps[3])
                assert not (set(z['D15'])&snaps[3])
    assert next(gen,None) is None and count==208


def guards():
    ex=json.loads((r.OUT/'examples.json').read_text())
    full=ex[0]
    for x in ex:
        contract.State.model_validate(x)
    for k,v in [('B',-1),('M1',[0,0]),('D06',5),('M2',[[[1],[1]]]*3),
                ('D03',2),('M5',0)]:
        x=deepcopy(full)
        item=x['fields'][k]
        item.update(value=v,status='conflict' if k=='M5' else 'known')
        try:
            contract.State.model_validate(x)
        except pydantic.ValidationError:
            continue
        raise AssertionError(k)
    # A conflict can travel through the interface without a forced numerical value.
    x=deepcopy(full)
    x['fields']['M1'].update(value=None,status='conflict',reason='two_signed_receipts')
    contract.State.model_validate(x)
    # A restricted route is identifiable as forbidden if a direct receipt is present.
    assert m.align([0],[[0],1],0,['write',0,0,1],False)==(1,0,0)
    assert m.align([0],[[0],1],0,['write',0,0,None],False)==(m.U,0,m.U)
    assert m.period('ABAB')==2 and m.period('ABAC')==0


def check_cost():
    base=r.ROOT/'cost'
    for name,n in [('timing',21),('inference',15),('fields',39)]:
        table=list(r.read(base/(name+'.csv')))
        assert len(table)==n
        for x in table:
            assert int(x['n'])=={'A':7367,'B':2048,'C':1728}[x.get('part','C')]
            assert 0<=float(x['p50'])<=float(x['p95'])<=float(x['maximum'])
            if x['measure']=='with_encoding':
                assert float(x['p50'])<10000
            if x['measure']=='state':
                assert float(x['p95'])<=65536


def validate():
    if not __debug__:
        raise RuntimeError('enable Python assertions')
    check_cost()
    with tempfile.TemporaryDirectory() as path:
        original=r.DATA,r.OUT
        r.DATA=Path(path)/'data'
        r.OUT=Path(path)/'results'
        rows=joint.aggregate()
        resume(rows)
        vis=missing.run(rows)
        assert len(vis)==8640
        normal={ (z['rid'],z['k']):z['answer'] for z in vis if z['profile']=='ordered'}
        assert all(z['answer']==normal[z['rid'],z['k']] for z in vis if z['profile']=='shuffled')
        external.run()
        contract.write(rows,vis)
        guards()
        for folder,src in zip([r.DATA,r.OUT],original):
            assert {p.name for p in folder.iterdir()}=={p.name for p in src.iterdir() if not p.name.startswith('.')}
            for f in folder.iterdir():
                assert f.read_bytes()==(src/f.name).read_bytes(),f
        r.DATA,r.OUT=original
    print('Verified 208 resumes, 11143 steps, 8640 partial-channel frames, 1152 cards, external summaries and interface.')
    if '--full' in sys.argv:
        import catalog, publish, portable
        catalog.generate(check=True)
        portable.generate(check=True)
        publish.build(check=True)
        files=(r.ROOT/'SHA256SUMS').read_text().splitlines()
        for line in files:
            h,name=line.split('  ',1)
            assert hashlib.sha256((r.ROOT/name).read_bytes()).hexdigest()==h,name
        print('SHA256',len(files))


if __name__=='__main__':
    validate()
