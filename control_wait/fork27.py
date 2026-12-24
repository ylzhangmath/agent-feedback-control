"""Observers see only the public graph, proposal, and receipts. Offline evaluation is separate."""
from run27 import *
from fork24 import observer
from controller import CUTOFF,options
from functools import lru_cache


def offer(card,index,n,b):
    j=proposal(card)[0]
    available=j is not None and index!=j and b>=n
    op=options(card)[index].split()[0]
    burns=1+int(op=='reopen') if index!=j else 0
    return j,available,(available and b-n<burns)


def scan():
    records={z['key']:z['events'] for z in r.compressed(DATA/'trunk.jsonl.gz')}
    roots={}
    final={}
    tasks=[]
    for w in jobs():
        events=records.pop(w.key)
        mon=observer(w)
        first=dict(now='',middle='',last='')
        for h,i,desc,out,snap in events:
            card=w.prompt()
            assert h==a.sha(card)
            if w.t:
                s,q,z=mon.read(*w.events[-1])
                b=w.limit-w.t
                n=b-s
                j,ok,bound=offer(card,i,n,b)
                if ok:
                    labels={'now':s<=3 or q>=CUTOFF,'middle':4<=n<=6,'last':bound}
                    modes=[k for k in labels if labels[k] and not first[k]]
                    if modes:
                        key=root_id(w)
                        info=dict(root=key,task=w.key,kind=w.kind,cap=w.limit,t=w.t,
                          left=b,need=n,slack=s,progress=len(z['M1'])/len(w.marks),risk=q,
                          original=options(card)[i],fix=options(card)[j],cross=int(bound),
                          **{k:int(k in modes) for k in labels})
                        for k in modes:
                            first[k]=key
                        value=(clone(w),i,info)
                        if 'last' in modes:
                            final[key]=value
                        if 'now' in modes or 'middle' in modes:
                            roots[key]=value
            w.step(w.menu()[i])
            assert [desc,out]==w.events[-1] and snap==a.sha(w.snapshot())
        ok=int(len(a.assess(w,w.snapshot()))==len(w.marks))
        assert old.status(w) and ok==int(not first['last'])
        # t=1 ... first signal inclusive, or every active proposal up to closure.
        queries=roots[first['now']][0].t if first['now'] else w.t-1
        tasks.append(dict(task=w.key,kind=w.kind,cap=w.limit,fingerprint=fingerprint(w),**first,
                  queries=queries,steps=w.t,base=ok,end=old.status(w)))
    assert not records
    return tasks,roots,final


@lru_cache(None)
def draw(key,rep,t):
    assert rep>0
    return a.rng('r27-more',key,rep,t).random()


class Trial:
    def __init__(self,root,rep,arm):
        w,index,x=root
        self.key=x['root']
        self.start=w.t
        self.w=clone(w)
        self.rep=rep
        self.arm=arm
        self.moves=[]
        self.good=set()
        self.took=None
        self.expired=None
        self.reads=0
        for desc,out in w.events:
            receipt(self.good,desc,out)
        self.step(w.prompt(),index)

    def step(self,card,i):
        w=self.w
        n=w.n-len(self.good)
        b=w.limit-w.t
        delay=w.t-self.start
        j,ok,bound=offer(card,i,n,b)
        assert n<=b
        watch=self.arm in ('D','H') and self.took is None
        take=ok and ((self.arm=='I' and not delay) or
                     (watch and (delay>0 and n<=3 or self.arm=='H' and bound)))
        if take:
            self.took=[w.t,n,b-n,int(bound)]
        elif bound:
            self.expired=[w.t,n,b-n,options(card)[i].split()[0]]
        action=j if take else i
        self.moves.append([i,action])
        w.step(w.menu()[action])
        receipt(self.good,*w.events[-1])
        remaining=w.n-len(self.good)
        if watch and not take and remaining and w.limit>w.t:
            self.reads+=1
        self.end=not remaining or remaining>w.limit-w.t
        assert (self.expired is not None)==(remaining>w.limit-w.t)

    def next(self,card,q):
        w=self.w
        quantile=draw(w.key,self.rep,w.t) if self.rep else natural(w)
        self.step(card,a.select(q,quantile))

    def result(self):
        v=self.w
        ok=int(len(a.assess(v,v.snapshot()))==len(v.marks))
        end=old.status(v)
        assert end and ok==int(end=='passed') and ok==int(not self.expired)
        return dict(root=self.key,rep=self.rep,arm=self.arm,moves=self.moves,ok=ok,
                reads=self.reads,took=self.took,expired=self.expired,end=end,t=v.t,
                remaining=old.needed(v),snap=a.sha(v.snapshot()))


def fork(roots,bank):
    queue=[Trial(entry,rep,arm) for entry in roots.values() for rep in range(REPS) for arm in ARMS]
    results=[]
    while queue:
        pending={}
        wait=[]
        for z in queue:
            while not z.end:
                text=z.w.prompt()
                h=a.sha(text)
                if h not in bank.values:
                    pending[h]=text
                    wait.append(z)
                    break
                z.next(text,bank.values[h])
            if z.end:
                results.append(z.result())
        print('closed',len(results),'pending',len(wait),'unique cards to add',len(pending),flush=True)
        bank.fill(pending)
        queue=wait
    return sorted(results,key=lambda z:(z['root'],z['rep'],z['arm']))


if __name__=='__main__':
    path=Path(sys.argv[1]) if len(sys.argv)>1 else None
    tasks,roots,final=scan()
    print('entrances',Counter(k for v in tasks for k in ('now','middle','last') if v[k]),
          'unique policy roots',len(roots),flush=True)
    bank=Bank('future',path)
    rows=fork(roots,bank)
    bank.done()
    dest=DATA/'branches.jsonl.gz'
    if path:
        r.save(dest,rows)
    else:
        assert rows==list(r.compressed(dest))
    print(len(rows),'branches',sum(len(x['moves']) for x in rows),'steps')
