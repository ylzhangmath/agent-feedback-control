"""Independent A tasks. Score only complete model prompts. Preserve a repeatable cache."""
import sys,json
from pathlib import Path
from time import monotonic
from collections import Counter
HERE=Path(__file__).resolve().parent
DATA=HERE/'data'
OUT=HERE/'results'
sys.path.insert(0,str(HERE.parent/'control_recovery'))
from branch26 import a,m,r,old,ar,clone,proposal,receipt

ARMS='CIDH'
REPS=4


def jobs():
    for idx in range(700,724):
        for kind in a.KINDS:
            yield a.Workspace(kind,idx,0)


def fingerprint(w):
    return a.sha([w.kind,w.nodes,w.sources,w.marks])


def independent():
    historical=[*range(24),*range(100,108),*range(200,212),*range(300,306),
                *range(400,408),*range(500,524)]
    prior=[a.Workspace(domain,i,0) for i in historical for domain in a.KINDS]
    new=list(jobs())
    assert len(new)==72
    for func in (lambda w:w.key,fingerprint):
        ids={func(w) for w in new}
        assert len(ids)==72 and not ids.intersection(map(func,prior))
    print('unique',len(new),'disjoint from',len(prior),'historical instances',flush=True)


def lines(name):
    file=DATA/(name+'.jsonl')
    if file.exists():
        with file.open() as f:
            yield from map(json.loads,f)


class Bank:
    def __init__(self,mode,path=None):
        self.values={}
        self.path=path
        self.mode=mode
        self.count=0
        self.start=monotonic()
        for k in ('main','future','final'):
            for h,q,n in lines(k):
                assert len(q)==5 and h not in self.values and n>0
                self.values[h]=q
            if k==mode:
                break
        if path:
            self.infer=old.backend(path)
            DATA.mkdir(exist_ok=True)
            self.dest=(DATA/(mode+'.jsonl')).open('a')

    def fill(self,pending):
        cards=list(pending.items())
        for j in range(0,len(cards),8):
            block=dict(cards[j:j+8])
            assert self.path and not block.keys()&self.values.keys(),('missing prompt',self.mode)
            old.fill(self.infer,block,self.values,self.dest)
            self.count+=len(block)
            if self.count%256<len(block):
                print(self.mode,self.count,'new cards, seconds',round(monotonic()-self.start,1),flush=True)

    def done(self):
        if self.path:
            self.dest.close()
        print(self.mode,'new',self.count,'total',len(self.values),'elapsed',round(monotonic()-self.start,1),flush=True)


def natural(w):
    return a.rng('choose',w.key,w.run,w.t).random()


def root_id(w):
    return f'{w.key}/{w.t}'


def trunk(bank):
    active=list(jobs())
    events={w.key:[] for w in active}
    while active:
        todo={}
        for w in active:
            text=w.prompt()
            h=a.sha(text)
            if h not in bank.values:
                todo[h]=text
        bank.fill(todo)
        for w in active:
            h=a.sha(w.prompt())
            p=a.select(bank.values[h],natural(w))
            w.step(w.menu()[p])
            events[w.key].append([h,p,*w.events[-1],a.sha(w.snapshot())])
        active=[w for w in active if not old.status(w)]
    return [dict(key=k,events=v) for k,v in events.items()]


if __name__=='__main__':
    independent()
    path=Path(sys.argv[1]) if len(sys.argv)>1 else None
    bank=Bank('main',path)
    rows=trunk(bank)
    bank.done()
    dest=DATA/'trunk.jsonl.gz'
    if path:
        r.save(dest,rows)
    else:
        assert rows==list(r.compressed(dest))
    print(len(rows),'tasks',sum(len(x['events']) for x in rows),'steps')
