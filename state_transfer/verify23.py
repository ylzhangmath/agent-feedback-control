"""Independent reference checks, grouping invariants and optional full reproduction."""
import tempfile
from run import main
from transfer import *


def verify():
    rows=lambda name:list(r.read(OUT/(name+'.csv')))
    manifest=rows('manifest')
    for p in 'ABCSX':
        kept=[v for v in manifest if v['part']==p and v['status']=='kept']
        test=[v for v in kept if v['role']!='0']
        train=[v for v in kept if v['role']=='0']
        for k in ['unit','fingerprint','rid']:
            assert not {v[k] for v in test}&{v[k] for v in train}
        if p in 'SX':
            held={v['agent'] for v in kept if v['role']=='2'}
            assert len(held)==12 and all('qwen' in v.lower() for v in held)
            assert not held&{v['agent'] for v in train}
    for v in rows('fits'):
        if v['mode']=='zero':
            assert int(v['local_points'])==0
        if v['mode']=='few':
            assert int(v['local_units'])<=8
        assert (v['supported']=='1')==(min(int(v[t]) for t in ('positive','negative'))>=3)
    ref={(v['part'],v['event']):v for v in r.read(new.OUT/'alerts.csv') if v['model']=='joint' and v['pct']=='90'}
    checked=0
    for p in 'ABC':
        for run in new.replay(p):
            s=local_series(run)
            n=len(run[5])
            # Labels on executor sets, no prefix features.
            ar,counts=targets(s,n)
            for i,(_,v) in enumerate(run[7][:-1]):
                dest=run[7][min(len(s)-1,i+10)][1]
                assert ar[i,0]==(-1 if len(v)==n else int(v<dest))
                assert ar[i,1]==(int(len(run[7][-1][1])==n) if i==9 else -1)
                checked+=1
            for end in (1,len(s)//2,len(s)-1):
                assert list(prefix(s[:end],n,run[3]))==list(prefix(s,n,run[3]))[:end]
    totals=defaultdict(lambda:[0,0])
    for v in rows('clusters'):
        h=totals[tuple(v[k] for k in ('part','role','target','contrast'))]
        h[0]+=int(v['n'])
        h[1]+=float(v['total'])
    for v in rows('effects'):
        n,total=totals[tuple(v[k] for k in ('part','role','target','contrast'))]
        assert n==int(v['paired']) and abs(total/n-float(v['delta']))<2e-7
    for v in rows('alerts'):
        assert int(v['hits'])<=min(int(v['events']),int(v['alerts']))
        if v['part'] in 'ABC':
            assert v['events']==ref[v['part'],v['target']]['events']
    for v in rows('risk'):
        assert int(v['served'])<=int(v['n'])
        if (v['part'],v['target']) in ref:
            a=ref[v['part'],v['target']]
            assert v['n']==a['n'] and round(float(v['base'])*int(v['n']))==int(a['positives'])
    ratios={}
    for v in rows('transport'):
        assert 0<=float(v['history'])<=float(v['current'])<=1
        ratios[v['profile'],v['target']]=v
        if v['profile']=='shuffled':
            assert dict(v,profile='ordered')==ratios['ordered',v['target']]
    print('passed',len(manifest),'manifest rows',checked,'local nonterminal decisions',len(totals),'paired effects')


if __name__=='__main__':
    verify()
    if '--rebuild' in sys.argv:
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)
            main(path)
            assert {p.name for p in path.iterdir()}=={p.name for p in OUT.iterdir()}
            for z in path.iterdir():
                assert z.read_bytes()==(OUT/z.name).read_bytes(),z.name
            print('all tables byte-identical')
