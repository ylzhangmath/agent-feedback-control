"""Paired common-random-number continuations. Persist only new full-card outputs."""
from roots25 import *
from time import monotonic
from functools import lru_cache


@lru_cache(None)
def draw(key,rep,step):
    return a.rng('r25-new',key,rep,step).random()


class Trial:
    def __init__(self,key,root,rep,arm):
        w,i,j,_=root
        self.key=key
        self.rep=rep
        self.arm=arm
        self.w=clone(w)
        self.moves=[]
        self.charge=0
        self.read=int(arm=='W' and w.t+1<w.limit)
        self.advance(i,j if arm=='I' else i)

    def advance(self,i,j):
        w=self.w
        self.charge+=int(i!=j)
        assert self.charge<=1
        self.moves.append([i,j])
        w.step(w.menu()[j])
        self.end=status(w)

    def next(self,card,scores):
        w=self.w
        i=a.select(scores,draw(self.key,self.rep,w.t))
        j=i
        if self.arm=='W' and len(self.moves)==1:
            j=proposal(card)[0]
            assert j is not None
        self.advance(i,j)

    def result(self):
        assert self.end
        w=self.w
        return dict(root=self.key,rep=self.rep,arm=self.arm,actions=self.moves,charge=self.charge,
             reread=self.read,reason=self.end,ok=int(self.end=='passed'),step=w.t,left=w.limit-w.t,
             unresolved=needed(w),snapshot=a.sha(w.snapshot()))


def run(cache,path=None):
    sample_file=None
    if path:
        DATA.mkdir(exist_ok=True)
        infer=backend(path)
        sample_file=(DATA/'sample.jsonl').open('a')
    base=roots()
    queue=[Trial(k,v,rep,arm) for k,v in base.items() for rep in range(REPS) for arm in ARMS]
    start=monotonic()
    initial=len(cache)
    table=[]
    last=0
    while queue:
        pending={}
        waits=[]
        for tr in queue:
            while not tr.end:
                card=tr.w.prompt()
                h=a.sha(card)
                if h not in cache:
                    if not path:
                        raise ValueError('unlogged model decision '+h)
                    pending[h]=card
                    waits.append(tr)
                    break
                tr.next(card,cache[h])
            if tr.end:
                table.append(tr.result())
        if pending:
            items=list(pending.items())
            for i in range(0,len(items),128):
                fill(infer,dict(items[i:i+128]),cache,sample_file)
                if len(cache)-initial>=last+256:
                    last=len(cache)-initial
                    print('new cards',last,'closed',len(table),'waiting',len(waits),
                          'elapsed',round(monotonic()-start,1),flush=True)
        queue=waits
    if sample_file:
        sample_file.close()
    table.sort(key=lambda z:(z['root'],z['rep'],z['arm']))
    assert len(table)==len(base)*REPS*3
    print('sample complete',len(table),'new cards',len(cache)-initial,'elapsed',round(monotonic()-start,1),flush=True)
    return table


if __name__=='__main__':
    rows=run(bank(('sample',)),Path(sys.argv[1]))
    r.save(DATA/'rollouts.jsonl.gz',rows)
