"""Independent audits for branch legality, absorbing failures and probability propagation."""
from tempfile import TemporaryDirectory
from analysis25 import *
from bounds25 import state_key,child,walk
from math import isclose


def close(a,b):
    assert isclose(float(a),float(b),abs_tol=2e-8),(a,b)


def horizon(w):
    # Independent lower bound from final requirement graph and committed writes.
    good=set()
    for label,reply in w.events:
        x=label.split()[1].split('=')[0]
        if reply=='accepted':
            good.add(x)
        elif reply in ('conflict','removed'):
            good.discard(x)
    bad=[i for i,node in enumerate(w.nodes) if node[0] not in good]
    assert bad==needed(w)
    return bad


def verify_samples():
    cache=bank(('sample',))
    base=roots()
    for w,i,j,_ in base.values():
        deps=[]
        for n,(_,d,*_) in enumerate(w.nodes):
            deps.append({n}.union(*(deps[u] for u in d)))
        assert set.union(*(deps[n] for n in w.marks))==set(range(w.n))
        assert len(horizon(w))<=w.limit-w.t
        assert w.menu()[j]==('set',w.focus,0) and i!=j
    seen=set()
    stops=Counter()
    for z in r.compressed(DATA/'rollouts.jsonl.gz'):
        name_,rep,arm=z['root'],z['rep'],z['arm']
        key=(name_,rep,arm)
        assert key not in seen and 0<=rep<12 and arm in ARMS
        seen.add(key)
        source,proposed,desired,_=base[name_]
        w=copy.deepcopy(source)
        fee=0
        for step,(i,j) in enumerate(z['actions']):
            assert not ar.done(w) and len(needed(w))<=w.limit-w.t
            if step==0:
                assert i==proposed
            else:
                card=w.prompt()
                p=a.select(cache[a.sha(card)],a.rng('r25-new',name_,rep,w.t).random())
                assert i==p
            if (step==0 and arm=='I') or (step==1 and arm=='W'):
                assert w.menu()[j]==('set',w.focus,0) and j==proposal(w.prompt())[0]
                fee+=int(j!=i)
            else:
                assert i==j
            w.step(w.menu()[j])
        assert w.t==z['step'] and w.limit-w.t==z['left'] and a.sha(w.snapshot())==z['snapshot']
        assert fee==z['charge'] and fee<=1
        assert int(arm=='W' and source.t+1<source.limit)==z['reread']
        assert w.t<=w.limit and horizon(w)==z['unresolved']
        success=int(len(a.assess(w,w.snapshot()))==len(w.marks))
        assert success==z['ok']
        if z['reason']=='proved':
            assert not ar.done(w) and len(z['unresolved'])>z['left']
        else:
            assert ar.done(w) and z['reason']==('passed' if success else 'limit')
        stops[z['reason']]+=1
    assert len(seen)==len(base)*12*3
    print('checked continuations',len(seen),dict(stops),flush=True)


def forward(start,cache):
    level={state_key(start):(start,1.)}
    success=missing=failed=0.
    while level:
        later={}
        for w,p in level.values():
            if w.finished():
                assert len(a.assess(w,w.snapshot()))==len(w.marks)
                success+=p
            elif w.t==w.limit or len(needed(w))>w.limit-w.t:
                failed+=p
            else:
                key=a.sha(w.prompt())
                if key not in cache:
                    missing+=p
                else:
                    for j,prob in enumerate(a.distribution(cache[key])):
                        v=child(w,j)
                        k=state_key(v)
                        prev=later[k][1] if k in later else 0.
                        later[k]=(v,p*prob+prev)
        level=later
    close(success+missing+failed,1.)
    return np.array([success,success+missing])


def verify_bounds():
    cache=bank()
    base=roots()
    for row in r.read(OUT/'bounds.csv'):
        root=row['root']
        w,i,j,_=base.pop(root)
        v=child(w,i)
        c=forward(v,cache)
        now=forward(child(w,j),cache)-.02
        if ar.done(v) or len(needed(v))>v.limit-v.t:
            wait=c.copy()
        else:
            # Reconstruct the fee by integrating over the proposal menu.
            fix=v.menu().index(('set',v.focus,0))
            cost=sum(.02*p for ix,p in enumerate(a.distribution(cache[a.sha(v.prompt())])) if ix!=fix)
            wait=forward(child(v,fix),cache)-cost
        if w.limit-w.t>1:
            wait-=.00001
        arr=np.stack((c,now,wait))
        for k,arm in enumerate(ARMS):
            close(arr[k,0],row[arm+'_lo'])
            close(arr[k,1],row[arm+'_hi'])
        label='U'
        if max(now[1],wait[1])<=c[0]+.01:
            label='C'
        elif now[0]>max(c[1],wait[1])+.01:
            label='I'
        elif wait[0]>max(c[1],now[1])+.01:
            label='W'
        assert row['verdict']==label
        if len(needed(w))==w.limit-w.t:
            assert row['exact']=='1'
            close(walk((w,i,j,None),cache)[1]-.02,now[0])
    assert not base
    print('forward mass and backward values agree',flush=True)


def verify_oof():
    xs=features()
    rows=list(r.compressed(DATA/'rollouts.jsonl.gz'))
    d=sample_arrays(xs,rows)
    values=utility(d)
    y=(values[:,:,1:]-values[:,:,:1]).mean(1)
    saved={(z['scheme'],z['model'],z['root']):z for z in r.read(OUT/'oof.csv')}
    for scheme in ('fold','kind'):
        for group in set(v[scheme] for v in xs):
            excluded=np.array([v[scheme]==group for v in xs])
            corrupted=y.copy()
            corrupted[excluded]=100.
            q=predict(xs,corrupted,scheme)
            for model in MODELS:
                for i in np.flatnonzero(excluded):
                    z=saved.pop((scheme,model,xs[i]['root']))
                    close(z['IC'],q[model][i,0])
                    close(z['WC'],q[model][i,1])
                    assert z['action']==select(q[model][i])
    assert not saved
    loss={(v['scheme'],v['group'],v['model'],v['target']):float(v['mse']) for v in r.read(OUT/'loss.csv')}
    for z in r.read(OUT/'effects.csv'):
        a0,b0=z['scheme'],z['group']
        close(loss[a0,b0,z['b'],z['target']]-loss[a0,b0,z['a'],z['target']],z['delta'])
    print('holdout labels independently corrupted in every fold, OOF predictions invariant',flush=True)


if __name__=='__main__':
    verify_samples()
    if '--sample' not in sys.argv:
        verify_bounds()
        verify_oof()
    if '--rebuild' in sys.argv:
        with TemporaryDirectory() as name_:
            path=Path(name_)
            main(path)
            assert {p.name for p in path.iterdir()}=={p.name for p in OUT.iterdir()}
            for p in path.iterdir():
                assert p.read_bytes()==(OUT/p.name).read_bytes(),p.name
            from publish25 import build
            from tables25 import render
            build(path)
            render(path)
            for f in ('第二十五轮结果表.md','同点干预价值与可识别性.html'):
                assert (path/f).read_bytes()==(ROOT/f).read_bytes(),f
        print('all result tables byte-identical')
