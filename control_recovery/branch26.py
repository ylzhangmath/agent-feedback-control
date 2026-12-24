"""R26. Paired continuations from frozen proposals. Public receipts drive all triggers."""
import json
import sys
from pathlib import Path
from functools import lru_cache
from time import monotonic
from collections import Counter

BASE=Path(__file__).resolve().parent
DATA=BASE/'data'
OUT=BASE/'results'
sys.path.insert(0,str(BASE.parent/'control_value'))
import roots25 as old
from roots25 import a,ar,m,r,clone,proposal
ARMS=('C','I','W','D')
REPS=16


def receipt(accepted,description,reply):
    name=description.split()[1].split('=')[0]
    if reply=='accepted':
        accepted.add(name)
    elif reply in ('conflict','removed'):
        accepted.discard(name)


def ready(card,index,need,left):
    if need>left:
        return None
    j,_=proposal(card)
    return j if j is not None and j!=index else None


def load_cache():
    cache=old.bank()
    path=DATA/'cards.jsonl'
    if path.exists():
        with path.open() as f:
            for line in f:
                h,q,t=json.loads(line)
                assert h not in cache and len(q)==5 and t>0
                cache[h]=q
    return cache


@lru_cache(maxsize=None)
def draw(root,rep,step):
    return a.rng('r26-fresh',root,rep,step).random()


class Branch:
    def __init__(self,key,base,rep,arm):
        w,i,j,_=base
        self.w=clone(w)
        self.accepted=set()
        for desc,out in w.events:
            receipt(self.accepted,desc,out)
        self.key=key
        self.rep=rep
        self.arm=arm
        self.moves=[]
        self.read=0
        self.when=-1
        self.before=-1
        self.start=w.t
        self.spare=-1
        assert ready(w.prompt(),i,self.n(),w.limit-w.t)==j
        self.advance(i,j if arm=='I' else i)

    def n(self):
        return self.w.n-len(self.accepted)

    def advance(self,i,j):
        w=self.w
        self.moves.append([i,j])
        if i!=j:
            assert self.when==-1
            self.when=w.t-self.start
            self.before=self.n()
            self.spare=w.limit-w.t-self.n()
        w.step(w.menu()[j])
        receipt(self.accepted,*w.events[-1])
        left=w.limit-w.t
        n=self.n()
        self.inspect=(self.when<0 and left>0 and n>0 and
                      (self.arm=='D' or (self.arm=='W' and len(self.moves)==1)))
        self.read+=int(self.inspect)
        if not n:
            self.end='passed'
        elif left==0:
            self.end='limit'
        elif left<n:
            self.end='proved'
        else:
            self.end=None

    def next(self,card,scores):
        w=self.w
        i=a.select(scores,draw(self.key,self.rep,w.t))
        j=None
        if self.inspect and (self.arm=='W' or self.n()<=3):
            j=ready(card,i,self.n(),w.limit-w.t)
        self.advance(i,i if j is None else j)

    def result(self):
        w=self.w
        passed=int(len(a.assess(w,w.snapshot()))==len(w.marks))
        assert passed==int(self.end=='passed')==int(w.finished())
        assert self.end==old.status(w)
        return dict(root=self.key,rep=self.rep,arm=self.arm,actions=self.moves,
            charge=int(self.when>=0),delay=self.when,need=self.before,slack=self.spare,
            reads=self.read,reason=self.end,ok=passed,step=w.t,left=w.limit-w.t,
            unresolved=old.needed(w),snapshot=a.sha(w.snapshot()))


def run(path=None):
    cache=load_cache()
    original=len(cache)
    missing=set(cache)-set(old.bank())
    log=None
    if path:
        infer=old.backend(path)
        DATA.mkdir(exist_ok=True)
        log=(DATA/'cards.jsonl').open('a')
    base=old.roots()
    active=[Branch(k,v,rep,arm) for k,v in base.items() for rep in range(REPS) for arm in ARMS]
    results=[]
    start=monotonic()
    last=0
    while active:
        wait=[]
        ask={}
        for trial in active:
            while not trial.end:
                card=trial.w.prompt()
                h=a.sha(card)
                if h not in cache:
                    if not path:
                        raise ValueError('missing decision '+h)
                    ask[h]=card
                    wait.append(trial)
                    break
                missing.discard(h)
                trial.next(card,cache[h])
            if trial.end:
                results.append(trial.result())
        if ask:
            items=list(ask.items())
            for off in range(0,len(items),128):
                old.fill(infer,dict(items[off:off+128]),cache,log)
                if len(cache)-original-last>=256:
                    last=len(cache)-original
                    print('cards',last,'pending branches',len(wait),'closed',len(results),
                          'elapsed',round(monotonic()-start,1),flush=True)
        active=wait
    if log:
        log.close()
    results.sort(key=lambda v:(v['root'],v['rep'],v['arm']))
    assert len(results)==len(base)*REPS*4 and not missing
    print('complete',len(results),'new',len(cache)-original,'steps',sum(len(z['actions']) for z in results),
          Counter(z['reason'] for z in results),'elapsed',round(monotonic()-start,1),flush=True)
    return results


if __name__=='__main__':
    if len(sys.argv)==2:
        rows=run(Path(sys.argv[1]))
        r.save(DATA/'branches.jsonl.gz',rows)
    else:
        assert run()==list(r.compressed(DATA/'branches.jsonl.gz'))
