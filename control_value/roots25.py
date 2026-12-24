"""Restore the frozen public decision prefixes. No branch outcomes used as training labels."""
import sys,json,copy
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parent
REPO=ROOT.parent
sys.path.insert(0,str(REPO/'control_timing'))
import arena24 as ar
from arena24 import a,m,r
from controller import proposal,options
DATA=ROOT/'data'
OUT=ROOT/'results'
ARMS=('C','I','W')
REPS=12


def name(w):
    return w.key+'/'+str(w.t)


def clone(w):
    x=copy.copy(w)
    for k in ('values','notes','state','events'):
        setattr(x,k,getattr(w,k).copy())
    return x


def roots():
    trunks={v['key']:v['events'] for v in ar.lines('trunk')}
    choices=defaultdict(list)
    for z in r.read(ar.OUT/'policies.csv'):
        if z['mode'] in ('now','rule','last') and z['t']!='0':
            choices[z['key'],int(z['t'])].append(z['mode'])
    result={}
    for w in ar.jobs():
        for row in trunks[w.key]:
            if (w.key,w.t) in choices:
                card=w.prompt()
                fix,_=proposal(card)
                assert fix is not None and fix!=row[3] and row[0]==a.sha(card)
                result[name(w)]=(clone(w),row[3],fix,choices.pop((w.key,w.t)))
            ar.restore(w,row)
    assert not choices and len(result)==160
    assert [sum(k in h for _,_,_,h in result.values()) for k in ('now','rule','last')]==[64,62,50]
    return result


def needed(w):
    # Only evaluation can inspect private requirements. All nodes are necessary in workspace A.
    return [j for j,(v,(_,_,_,opts)) in enumerate(zip(w.values,w.nodes)) if v!=opts[0]]


def status(w):
    if ar.done(w):
        y=int(len(a.assess(w,w.snapshot()))==len(w.marks))
        assert y==int(w.finished())
        return 'passed' if y else 'limit'
    if len(needed(w))>w.limit-w.t:
        return 'proved'
    return ''


def read(prefix):
    p=DATA/(prefix+'.jsonl')
    if p.exists():
        with p.open() as f:
            for line in f:
                yield json.loads(line)


def bank(keys=('sample','bounds')):
    values={}
    for file in ('trunk','branches'):
        for z in ar.lines(file):
            for h,tok,q,*_ in z['events']:
                assert values.setdefault(h,q)==q and tok>0
    for key in keys:
        for h,q,tok in read(key):
            assert h not in values and len(q)==5 and tok>0
            values[h]=q
    return values


def backend(path):
    sys.path.insert(0,str(REPO/'state_alignment'))
    from inference import backend as init
    infer,meta=init(path)
    old=json.loads((ar.DATA/'policy.json').read_text())
    assert old['system']==a.SYSTEM and old['temperature']==.85
    assert all(old[k]==v for k,v in meta.items())
    return lambda cards:infer(cards,a.SYSTEM,5)


def fill(infer,qs,cache,f):
    batch=list(qs)
    for i in range(0,len(batch),8):
        keys=batch[i:i+8]
        res=infer([qs[h] for h in keys])
        for h,(q,tok) in zip(keys,res,strict=True):
            assert h not in cache
            cache[h]=q
            f.write(m.pack([h,q,tok])+'\n')
        f.flush()
