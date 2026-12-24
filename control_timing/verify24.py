"""Independent route selection, graph, timing and cost checks from primitive records."""
from pathlib import Path
from collections import defaultdict
from tempfile import TemporaryDirectory
import sys,math
from arena24 import *
from controller import CUTOFF,options,proposal,schedule
from fork24 import check22,trace
from readout import evaluate,capture
from effects24 import upper,lower
from analyze24 import analyze


def first(cuts,ok):
    return next((c for c in cuts if c.eligible and ok(c)),None)


def direct(cuts):
    start=first(cuts,lambda v:v.q>=CUTOFF or v.slack<4)
    follow=next((c for c in cuts if start and c.t==start.t+1 and c.eligible),None)
    selected=dict(now=start,wait=follow,
        fixed=first(cuts,lambda v:v.t*2>=v.cap),
        rule=first(cuts,lambda v:v.slack<4),
        forecast=first(cuts,lambda v:v.q>=CUTOFF),
        last=first(cuts,lambda v:v.slack==0),
        reserve=first(cuts,lambda v:v.slack==0 or v.q>=CUTOFF))
    result={k:(v.t,v.write) for k,v in selected.items() if v}
    if start and start.consult is not None and start.consult!=start.orig:
        result['check']=(start.t,start.consult)
    return result


def cut_audit(partial=False):
    check22()
    logs=list(lines('trunk'))
    cases={v['key']:v['events'] for v in logs}
    assert len(cases)==len(logs)
    bank={w.key:w for w in jobs()}
    if not partial:
        assert set(cases)==set(bank)
    n=0
    un=0
    for rid,es in cases.items():
        w=bank[rid]
        cap=w.limit
        keep,passed,margins=evaluate(w.kind,int(rid.split('-')[1]),es)
        a0=a.Workspace(w.kind,int(rid.split('-')[1]),0)
        cuts=trace(w,es)
        assert len(cuts)+1==len(es)
        plans=schedule(cuts)
        assert direct(cuts)==plans
        for row in es:
            t=a0.t
            if t:
                v=cuts[t-1]
                assert v.slack==margins[t] and v.passed==len(passed[t])
                assert v.slack==cap-t-sum(x!=node[3][0] for x,node in zip(a0.values,a0.nodes))
                selected=schedule(cuts[:t])
                assert selected=={k:p for k,p in plans.items() if p[0]<=t}
                assert v.orig==row[3] and row[3]==row[4]
                card=a0.prompt()
                assert proposal(card)==(v.write,v.consult)
                if v.write is not None:
                    # Only the verifier sees the internal encoding.
                    assert a0.menu()[v.write]==('set',a0.focus,0)
                    assert a0.menu()[v.consult]==('consult',a0.focus,0)
                    # Reordering the five public choices must preserve the selected operation.
                    lines_=card.splitlines()
                    flipped='\n'.join(lines_[:-5]+[c+': '+s for c,s in zip('ABCDE',options(card)[::-1])])
                    assert proposal(flipped)==(4-v.write,4-v.consult)
                else:
                    un+=1
                n+=1
            restore(a0,row)
    assert abs(upper(0,72,.05)-(1-.05**(1/72)))<1e-10
    assert abs(lower(72,72,.0125)-.0125**(1/72))<1e-10
    print('native proposals and causal prefixes checked',len(logs),n,'unsupported',un,flush=True)


def close(x,y):
    assert math.isclose(float(x),float(y),abs_tol=2e-8), (x,y)


def audit():
    policies=defaultdict(dict)
    trunks,suffixes=capture()
    source={v['key']:v['events'] for v in trunks}
    scores={(row['key'],row['path']):row for row in r.read(OUT/'branches.csv')}
    for z in suffixes:
        t=z['cut']
        ident=(z['key'],str(t)+'/'+str(z['index']))
        row=scores[ident]
        tail=z['events']
        root=source[z['key']]
        assert row['snapshot']==root[t-1][-1] and row['card']==tail[0][0]
        assert tail[0][:4]==root[t][:4] and tail[0][4]==z['index']
        assert all((q[3]==q[4])==(i>0) for i,q in enumerate(tail))
        assert len(tail)+t==int(row['steps'])<=int(row['cap'])
        key,num=z['key'].split('-')
        w=a.Workspace(key,int(num),0)
        for q in root[:t]+tail:
            restore(w,q)
        assert done(w)
        assert len(a.assess(w,w.snapshot()))==int(row['count'])
        assert int(w.finished())==int(row['success'])
    assert len(scores)==len(suffixes)
    for row in r.read(OUT/'policies.csv'):
        name=row['mode']
        key=row['key']
        assert name not in policies[key]
        policies[key][name]=row
        v=int(row['changed'])
        assert v==int(row['path']!='keep')==int(int(row['t'])>0)
        if v:
            assert name in scores[key,row['path']]['modes'].split('|')
        n=int(row['reads'])
        p=int(row['scores'])
        assert 0<=p<=n<int(row['cap'])
        close(row['net'],int(row['success'])-(2000*v+n+2*p)/100000)
    assert len(policies)==72 and all(len(x)==9 for x in policies.values())
    for v in r.read(OUT/'comparisons.csv'):
        pairs=[(x[v['a']],x[v['b']]) for x in policies.values()]
        assert int(v['win'])==sum(u['success']>w['success'] for u,w in pairs)
        assert int(v['lose'])==sum(u['success']<w['success'] for u,w in pairs)
        close(v['net'],sum(float(x['net'])-float(y['net']) for x,y in pairs)/72)
    print('verified',len(scores),'distinct forks and',len(policies)*9,'paired policy records')


if __name__=='__main__':
    partial='--partial' in sys.argv
    cut_audit(partial)
    if not partial:
        audit()
    if '--rebuild' in sys.argv:
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            analyze(path)
            assert {x.name for x in OUT.iterdir()}=={x.name for x in path.iterdir()}
            for item in path.iterdir():
                assert item.read_bytes()==(OUT/item.name).read_bytes(),item.name
            from tables24 import render as tabulate
            from publish24 import render
            tabulate(path)
            render(path)
            for name in ['第二十四轮结果表.md','同点干预与终局收益.html']:
                assert (path/name).read_bytes()==(ROOT/name).read_bytes(),name
        print('byte-identical tables and trace')
