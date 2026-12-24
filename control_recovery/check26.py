"""Re-evaluate the archived choices with the private simulator, separately from serving logic."""
from branch26 import *
from tempfile import TemporaryDirectory
from math import isclose
from visible26 import walk
import numpy as np


def audit():
    logits=load_cache()
    roots=old.roots()
    for w,i,j,_ in roots.values():
        graph=[]
        for k,(_,parents,*_) in enumerate(w.nodes):
            graph.append({k}.union(*(graph[p] for p in parents)))
        assert set.union(*(graph[i] for i in w.marks))==set(range(w.n))
    seen={}
    count=Counter()
    for row in r.compressed(DATA/'branches.jsonl.gz'):
        root,arm,rep=row['root'],row['arm'],row['rep']
        w,i,fix,_=roots[root]
        v=clone(w)
        key=(root,rep,arm)
        assert key not in seen and 0<=rep<REPS and arm in ARMS
        seen[key]=row
        delay=need=slack=-1
        reads=0
        for k,(p,j) in enumerate(row['actions']):
            missing=len(old.needed(v))
            assert not ar.done(v) and missing<=v.limit-v.t
            card=v.prompt()
            if k==0:
                assert p==i
            else:
                q=logits[a.sha(card)]
                assert p==a.select(q,a.rng('r26-fresh',root,rep,w.t+k).random())
            menu=v.menu()
            correct=menu.index(('set',v.focus,0))
            assert correct==proposal(card)[0]
            take=((arm=='I' and not k) or (arm=='W' and k==1) or
                  (arm=='D' and k>0 and delay==-1 and missing<=3))
            assert j==(correct if take else p)
            if p!=j:
                assert delay==-1
                delay=k
                need=missing
                slack=v.limit-v.t-missing
            v.step(menu[j])
            if delay==-1 and not ar.done(v) and (arm=='D' or (arm=='W' and k==0)):
                reads+=1
        end=old.status(v)
        assert end and row['reason']==end
        assert (row['delay'],row['reads'],row['charge'],row['need'],row['slack'])==(
                delay,reads,int(delay>=0),need,slack)
        assert v.t==row['step'] and row['left']==v.limit-v.t
        assert a.sha(v.snapshot())==row['snapshot'] and old.needed(v)==row['unresolved']
        ok=int(len(a.assess(v,v.snapshot()))==len(v.marks))
        assert row['ok']==ok==int(end=='passed')
        count[end]+=1
    assert len(seen)==len(roots)*REPS*len(ARMS)
    for (key,rep,arm),row in seen.items():
        c=seen[key,rep,'C']
        if row['delay']==-1:
            assert c['actions']==row['actions'] and c['ok']==row['ok']
        else:
            s=row['delay']
            assert c['actions'][:s]==row['actions'][:s]
            assert c['actions'][s][0]==row['actions'][s][0]
    print('independent action, waiting, endpoint and fee checks',len(seen),count,flush=True)


def readout_audit():
    from study26 import features,arrays,predict,OUT,MODELS
    xs=features()
    y=arrays(xs)[0].mean(1)
    saved={(z['scheme'],z['model'],z['root']):z for z in r.read(OUT/'predictions.csv')}
    for scheme in ['fold','kind']:
        keys=np.array([x[scheme] for x in xs])
        for g in set(keys):
            mask=keys==g
            changed=y.copy()
            changed[mask]=100
            values=predict(xs,changed,scheme)
            for j in np.where(mask)[0]:
                for model in MODELS:
                    z=saved.pop((scheme,model,xs[j]['root']))
                    assert np.allclose([float(z[k]) for k in 'C I W D W_paid D_paid W_reads D_reads'.split()],
                                       values[model][j],atol=1e-8,rtol=0)
    assert not saved
    print('all held-out forecasts invariant to label corruption',flush=True)


def test_walk():
    def ref(n,b):
        if n==0: return 1.
        if b==0: return 0.
        return .3*ref(n-1,b-1)+.1*ref(n+1,b-1)+.6*ref(n,b-1)
    for n in range(6):
        for m in range(8):
            assert isclose(walk(n,m,.3,.1),ref(n,m))
    print('clearance recurrence checks passed',flush=True)


if __name__=='__main__':
    test_walk()
    audit()
    assert run()==list(r.compressed(DATA/'branches.jsonl.gz'))
    if '--rebuild' in sys.argv:
        from study26 import main
        readout_audit()
        with TemporaryDirectory() as folder:
            copy=Path(folder)
            main(copy)
            assert {p.name for p in OUT.iterdir()}=={p.name for p in copy.iterdir()}
            for p in OUT.iterdir():
                assert p.read_bytes()==(copy/p.name).read_bytes(),p.name
        print('tables byte-identical',flush=True)
