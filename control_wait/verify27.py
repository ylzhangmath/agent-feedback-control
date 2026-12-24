"""Independent replay, boundary propagation, cash ledger and reproducibility tests."""
from score27 import *
from tempfile import TemporaryDirectory
from math import isclose
from controller import schedule,Cut


def predicted(w,i):
    menu=w.menu()
    return menu.index(('set',w.focus,0))


def close(a0,b0):
    assert isclose(float(a0),float(b0),abs_tol=1e-9),(a0,b0)


def scan_check(tasks,roots,last,cache):
    full={v['key']:v['events'] for v in r.compressed(DATA/'trunk.jsonl.gz')}
    for w,row in zip(jobs(),tasks,strict=True):
        assert w.key==row['task']
        deps=[]
        for k,(_,parents,*_) in enumerate(w.nodes):
            deps.append({k}.union(*(deps[p] for p in parents)))
        assert set.union(*(deps[j] for j in w.marks))==set(range(w.n))
        cuts=[]
        mon=observer(w)
        mid=''
        cross=''
        for h,i,desc,out,snap in full[w.key]:
            assert not old.status(w) and a.sha(w.prompt())==h
            assert i==a.select(cache[h],a.rng('choose',w.key,w.run,w.t).random())
            n=len(old.needed(w))
            b=w.limit-w.t
            j=predicted(w,i)
            if w.t:
                s,q,z=mon.read(*w.events[-1])
                assert s==b-n
                cuts.append(Cut(w.t,w.limit,s,q,i,j,None,desc.split()[0],len(z['M1']),n))
                if i!=j and 4<=n<=6 and not mid:
                    mid=root_id(w)
            key=root_id(w)
            if key in roots or key in last:
                v,p,x=(roots if key in roots else last)[key]
                assert i==p and v.snapshot()==w.snapshot() and w.events==v.events
                assert x['need']==n and x['left']==b and x['fix']==w.describe(w.menu()[j])
                assert x['original']==desc and i!=j
            w.step(w.menu()[i])
            assert w.events[-1]==[desc,out] and a.sha(w.snapshot())==snap
            if len(old.needed(w))>w.limit-w.t:
                cross=key
                assert key in last and last[key][2]['cross']
        times=schedule(cuts)
        expected=w.key+'/'+str(times['now'][0]) if 'now' in times else ''
        assert (row['now'],row['middle'],row['last'])==(expected,mid,cross)
        assert row['queries']==(times['now'][0] if expected else len(cuts))
        ok=len(a.assess(w,w.snapshot()))==len(w.marks)
        assert ok==row['base'] and old.status(w)==row['end']
    return full


def trials(roots,full,cache):
    seen={}
    for z in r.compressed(DATA/'branches.jsonl.gz'):
        key,rep,arm=z['root'],z['rep'],z['arm']
        assert (key,rep,arm) not in seen and arm in ARMS and 0<=rep<REPS
        seen[key,rep,arm]=z
        root,proposal0,_=roots[key]
        w=clone(root)
        take=lost=None
        watch=arm in ('D','H')
        reads=0
        for offset,(i,j) in enumerate(z['moves']):
            assert not old.status(w)
            if not offset:
                assert i==proposal0
            else:
                q=cache[a.sha(w.prompt())]
                seed=('r27-more',w.key,rep,w.t) if rep else ('choose',w.key,w.run,w.t)
                assert i==a.select(q,a.rng(*seed).random())
            if arm=='C' and not rep:
                assert full[w.key][w.t][1]==i
            raw=child(w,i)
            forced=len(old.needed(raw))>raw.limit-raw.t
            fix=predicted(w,i)
            n=len(old.needed(w))
            flag=arm=='I' and offset==0
            if watch and (arm=='H' and forced or offset>=1 and n<=3):
                flag=True
            assert j==(fix if flag else i)
            if i!=j:
                assert take is None
                take=[w.t,n,w.limit-w.t-n,int(forced)]
                watch=False
            elif forced:
                lost=[w.t,n,w.limit-w.t-n,w.describe(w.menu()[i]).split()[0]]
            w.step(w.menu()[j])
            reads+=int(watch and not ar.done(w))
        assert z['reads']==reads and z['took']==take and z['expired']==lost,(key,rep,arm,z['reads'],reads,z['took'],take,z['expired'],lost)
        assert old.status(w)==z['end'] and z['end'] and w.t==z['t']
        assert z['snap']==a.sha(w.snapshot()) and z['remaining']==old.needed(w)
        assert (len(a.assess(w,w.snapshot()))==len(w.marks))==z['ok']
        if arm=='C' and rep==0:
            assert w.t==len(full[w.key]) and z['snap']==full[w.key][-1][-1]
    assert len(seen)==len(roots)*4*REPS
    for (k,rep,arm),z in seen.items():
        c=seen[k,rep,'C']
        if z['took']:
            count=z['took'][0]-roots[k][0].t
            assert z['moves'][:count]==c['moves'][:count]
            assert z['moves'][count][0]==c['moves'][count][0]
        else:
            assert z['moves']==c['moves'] and z['ok']==c['ok']
    return seen


def forward(case,cache):
    w,i,x=case
    frontier=[(child(w,predicted(w,i)),1.)]
    confirmed=unseen=0.
    while frontier:
        follow=[]
        for v,p in frontier:
            if v.finished():
                assert len(a.assess(v,v.snapshot()))==len(v.marks)
                confirmed+=p
            elif len(old.needed(v))<=v.limit-v.t:
                h=a.sha(v.prompt())
                if h not in cache:
                    unseen+=p
                else:
                    for j,q in enumerate(a.distribution(cache[h])):
                        follow.append((child(v,j),p*q))
        frontier=follow
    return confirmed,confirmed+unseen


def accounting(tasks,roots,seen):
    scores=defaultdict(list)
    for group in STUDY:
        for task in tasks:
            key=task['middle'] if group=='middle' else task['now']
            n=roots[key][2]['need'] if key else 0
            if group=='large' and n<=3 or not key and group!='all72':
                continue
            for rep in range(REPS):
                for a0 in POLICIES:
                    price=.00003*task['queries'] if group=='all72' and a0!='C' else 0.
                    chosen=a0
                    if chosen in ('G','K'):
                        chosen='I' if n<=3 else dict(G='D',K='C')[a0]
                    if key:
                        z=seen[key,rep,chosen]
                        y=z['ok']
                        paid=sum(i!=j for i,j in z['moves'])
                        reads=z['reads']
                    else:
                        y=task['base']
                        paid=reads=0
                    scores[group,a0].append([y,paid,reads,y-.02*paid-.00001*reads-price])
    for z in r.read(OUT/'policies.csv'):
        items=scores[z['group'],z['policy']]
        assert len(items)==int(z['n'])*REPS
        for k,name in enumerate(('passed','paid','reads','net')):
            close(z[name],sum(v[k] for v in items)/(len(items) if k==3 else 1))
    for z in r.read(OUT/'contrasts.csv'):
        g=z['group']
        f,s=[np.array(scores[g,j]) for j in z['pair']]
        delta=f-s
        close(z['delta'],delta[:,3].mean())
        close(z['pass_diff'],delta[:,0].mean())
        close(z['wins'],sum(delta[:,0]>0))
        close(z['losses'],sum(delta[:,0]<0))
        close(z['delta'],float(z['pass_diff'])+float(z['saved'])-float(z['observation'])-float(z['prefix_extra']))


def verify():
    independent()
    tasks,roots,last=scan()
    bank=Bank('main')
    full=scan_check(tasks,roots,last,bank.values)
    assert trunk(bank)==list(r.compressed(DATA/'trunk.jsonl.gz'))
    assert {v[0] for xs in full.values() for v in xs}==set(bank.values)
    print('main & first trigger verified',len(tasks),flush=True)
    bank=Bank('future')
    seen=trials(roots,full,bank.values)
    assert fork(roots,bank)==list(r.compressed(DATA/'branches.jsonl.gz'))
    print('private state, independent exports, timing, prefixes and fees verified',len(seen),flush=True)
    accounting(tasks,roots,seen)
    bank=Bank('final')
    collect(last,bank)
    for z in r.read(OUT/'boundary.csv'):
        c=last.pop(z['root'])
        lo,hi=forward(c,bank.values)
        close(lo,z['lo'])
        close(hi,z['hi'])
    assert not last
    print('forward & backward probability bounds verified',flush=True)
    with TemporaryDirectory() as folder:
        dest=Path(folder)
        main(dest)
        assert {p.name for p in dest.iterdir()}=={p.name for p in OUT.iterdir()}
        for p in dest.iterdir():
            assert p.read_bytes()==(OUT/p.name).read_bytes(),p.name
    print('tables byte-identical',flush=True)


if __name__=='__main__':
    verify()
