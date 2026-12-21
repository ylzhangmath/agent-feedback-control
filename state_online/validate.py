"""Cross-check all deterministic plans, the information boundary, and replay."""
import argparse,csv,itertools,subprocess,sys
from math import isclose
import numpy as np
from cases6 import OUT,load,X
from engine import ONLINE, Belief, Adaptive, optimize, BIT_ID, MASK, POPCOUNT
from stream6 import N,T,CONFIGS,generate
from review import read

def same(x,y,tol=1e-8):
    assert isclose(float(x),float(y),rel_tol=tol,abs_tol=tol),(x,y)

def exhaustive():
    # Enumerate 8800 nonempty ordered test sequences. Compute terminal rewards
    # on each response mask directly, without the DP coverage transformation.
    sets=list(itertools.chain.from_iterable(itertools.permutations(range(8),k) for k in range(1,6)))
    assert len(sets)==8800
    table=np.zeros((len(sets),256))
    good=np.empty(len(sets))
    start={}
    for i,order in enumerate(sets):
        got=np.zeros(256,dtype=bool)
        for j,x in enumerate(order,1):
            alert=(MASK & (1<<x))!=0
            table[i,alert&~got]=.96-.02*j
            got|=alert
        table[i,~got]=-.02*len(order)
        good[i]=1-.02*len(order)
        start[order]=i
    rng=np.random.default_rng(8061)
    n=48
    b=np.tile(np.arange(1,7),8)
    p=rng.uniform(.005,.995,n)
    delta=np.repeat([0.,.1,.17,0.],n//4)
    q=np.stack([rng.dirichlet(np.full(256,rng.choice([.002,.01,1.]))) for _ in b])
    out=optimize(p,q,b,delta)
    worst=(table@q.T)*(1-delta)+table.min(axis=1)[:,None]*delta
    for i in range(n):
        pl=max(0,p[i]-delta[i])
        ph=min(1,p[i]+delta[i])
        values=np.minimum((1-pl)*good+pl*worst[:,i],(1-ph)*good+ph*worst[:,i])
        values[good<1-.02*(b[i]-1)-1e-10]=-np.inf
        keep=1-ph; restore=1.2*pl-.24
        v=max(keep,restore,values.max())
        order=tuple(int(BIT_ID[x]) for x in out.order[i] if x)
        actual=values[start[order]] if order else (restore if out.direct[i] else keep)
        same(actual,v);same(out.score[i],v)
    print('48 budget and uncertainty states agree with independent exhaustive scoring')

def information(data):
    # Verify that the same observables produce the same learner state, even
    # when actual hidden outcomes differ. Also check no change from future labels.
    _,_,_,train=generate(data)
    m=Belief(train,np.array([ONLINE,ONLINE]))
    initial=m.get()[1][0].copy()
    for t in range(30):
        visible=np.array([False,False])
        m.feedback(np.array([True,False]),np.array([1,0]),np.array([1,0]),visible)
    p,q=m.get()
    assert p[0]==p[1]==.5 and np.allclose(q,initial)
    m.feedback(np.array([True,True]),np.array([3,3]),np.array([2,2]),np.array([True,True]))
    p,q=m.get()
    same(p[0],4/7)
    assert np.array_equal(q[0],q[1]) and np.all(m.memory[0,(MASK&3)!=2]==0)
    # The partial, unlabeled estimator must use the forecast conditional on exactly what it saw.
    model=Adaptive(train,np.array(['partial','partial']))
    p,q=model.get()
    model.feedback(np.array([False,False]),np.array([0,1]),np.array([0,1]),np.array([False,False]))
    p,q=model.get()
    same(p[0],.5);same(p[1],4/7)
    for file in ['trace.jsonl','trace_fresh.jsonl']:
        trace=load(OUT/file)
        assert len(trace)==T*3
        cases={c['id']:c for c in data}
        for arm in ['online','robust','both']:
            filt=Belief(train,np.array([arm]))
            for t,z in enumerate(r for r in trace if r['arm']==arm):
                assert z['t']==t and z['learned_through']==t-1
                p,q=filt.get()
                same(p[0],z['p'])
                r=cases[z['id']]
                seen=0
                for x in z['tests']:
                    assert seen&r['mask']==0 and not (seen&(1<<X.index(x)))
                    seen|=(1<<X.index(x))
                hit=seen&r['mask']
                assert bool(hit)==z['alarm'] and len(z['tests'])+z['restore']<=4
                assert r['restore' if z['restore'] else 'keep']['success']==z['success']
                mass=q[0,(MASK&seen)==0].sum()
                same(1 if hit else p[0]*mass/(1-p[0]+p[0]*mass),z['risk'])
                filt.feedback(np.array([z['success']==z['restore']]),np.array([seen]),np.array([hit]),np.array([True]))
    print('Feedback order, censored observations and 4608 sequential records verified')

def summary():
    for cfg in CONFIGS:
        for r in read(cfg,'summary'):
            v={k:float(r[k]) for k in ['success','miss','undo','restore','utility','tests','audit_extra','brier_end','true_rate']}
            same(v['success'],1-v['miss']-v['undo'])
            same(v['true_rate'],v['restore']-v['undo']+v['miss'])
            same(v['utility'],v['success']-.02*(v['tests']+v['audit_extra'])-.04*v['restore']-.20*v['undo'],1e-6)
            assert v['tests']+v['restore']<=int(r['budget'])+1e-7 and 0<=v['brier_end']<=1
        totals={}
        for r in read(cfg,'calibration'):
            key=(r['arm'],r['budget'])
            totals[key]=totals.get(key,0)+int(r['n'])
        assert all(n==N*512 for n in totals.values())
    print('All aggregate cost identities and bin counts verified')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--full',action='store_true')
    args=ap.parse_args()
    data=load(OUT/'cases.jsonl')+load(OUT/'fresh.jsonl')
    exhaustive()
    information(data)
    summary()
    if args.full:
        for file in ['cases6','stream6','review','online']:
            cmd=[sys.executable,'-B',str(OUT.parent/(file+'.py')),'--check']
            subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL)
            print('Matched',file,flush=True)
