"""Single stream deployment interface and real-file chronological check."""
from pathlib import Path
import tempfile,argparse,hashlib
import numpy as np
from cases6 import L, OUT, X, load, emit, compare, outcome, materialize
from engine import (ONLINE,HARD,MASK,ALL,POPCOUNT,BIT_ID,Belief,optimize,stopping_risk)
from stream6 import generate

class Online:
    """Call plan on a version-matched edit, then resolve with only paid observations."""
    def __init__(self,robust=False,decay=.97):
        assert 0<=decay<=1
        training=[z['mask'] for z in load(OUT/'cases.jsonl') if z['group']=='B']
        q=np.bincount(training,minlength=len(MASK))/len(training)
        self.model=Belief(q,np.array([HARD if robust else ONLINE]),decay)
        self.count=0
    def plan(self,b):
        if b not in (1,2,3,4,5,6):
            raise ValueError('1-6 remaining formula slots required')
        p,q=self.model.get()
        plan=optimize(p,q,np.array([b]),self.model.radius)
        seq=[X[BIT_ID[mask]] for mask in plan.order[0] if mask]
        return dict(p=float(p[0]),steps=b,inputs=seq,if_clear='restore' if plan.direct[0] else 'keep',
                    expected_or_worst=float(plan.score[0]),observed_tasks=self.count)
    def step(self,b,probe):
        """probe(x) compares output against a trusted reference. A return of 1 is an alarm."""
        d=self.plan(b)
        seen=hit=0
        tests=[]
        for x in d['inputs']:
            bit=1<<X.index(x)
            seen|=bit
            tests.append(x)
            if probe(x):
                hit=bit
                break
        p,q=self.model.get()
        d.update(p_end=float(stopping_risk(p,q,np.array([seen]),np.array([hit]))[0]),
                 action='restore' if hit else d['if_clear'],tested=tests,seen=seen,hit=hit)
        if len(tests)+int(d['action']=='restore')>b:
            raise ValueError('budget exceeded')
        return d
    def resolve(self,decision,accepted):
        """Only valid under trusted archive and the exact two-way acceptance contract."""
        if decision['observed_tasks']!=self.count:raise ValueError('out of order feedback')
        restored=decision['action']=='restore'
        bad=bool(accepted)==restored
        if decision['hit'] and not bad:raise ValueError('Reference no longer fits the observed outcome')
        self.model.feedback(np.array([bad]),np.array([decision['seen']]),np.array([decision['hit']]),np.array([True]))
        self.count+=1

def live(check):
    data=load(OUT/'cases.jsonl')+load(OUT/'fresh.jsonl')
    jobs={z['id']:z for h in (False,True) for z in materialize(h)}
    traces=[]
    with tempfile.TemporaryDirectory(prefix='afc6_running_') as tmp:
        for fresh in (False,True):
            row_ids=generate(data,fresh=fresh)[0][:,0]
            prior=load(OUT/('trace_fresh.jsonl' if fresh else 'trace.jsonl'))
            old=[r for r in prior if r['arm']==ONLINE]
            learner=Online()
            for t,i in enumerate(row_ids):
                # The only observation offered before commitment is the selected probe callback.
                record=data[int(i)]
                j=jobs[record['id']]
                assert j['id']==L.sha(L.pack(j['snapshot']))
                p=Path(tmp)/j['snapshot']['service']
                L.restore(p,j['snapshot']['files'])
                assert L.measure(p)==dict(I=False,E=True,D=False)
                assert L.sha((p/'tested.py').read_text())==L.read(p/'receipt.json')['sha']
                d=learner.step(4,lambda x:compare(p,x))
                if d['action']=='restore':L.act(p,'E')
                end=outcome(p,j['protected'])
                learner.resolve(d,end['success'])
                z=old[t]
                assert record['id']==z['id'] and t==z['t']
                assert z['tests']==d['tested'] and z['restore']==(d['action']=='restore')
                assert abs(d['p']-z['p'])<1e-10 and abs(d['p_end']-z['risk'])<1e-10
                assert end==record[d['action']] and end['success']==z['success']
                traces.append(dict(stream='fresh' if fresh else 'primary',t=t,id=j['id'],**d,**end))
    emit(OUT/'live.jsonl',traces,check)
    print(len(traces),'sequential releases matched the batched controller')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    ap.add_argument('--left',type=int)
    ap.add_argument('--robust',action='store_true')
    args=ap.parse_args()
    if args.left:
        print(L.pack(Online(args.robust).plan(args.left)))
    else:
        live(args.check)
