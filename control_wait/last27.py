"""Offline boundary audit. No resulting probabilities enter a controller."""
from fork27 import *
from bounds25 import child,Tree


def chain(case,cache):
    w,i,x=case
    j=proposal(w.prompt())[0]
    v=child(w,j)
    p=1.
    while not v.finished():
        card=v.prompt()
        h=a.sha(card)
        if h not in cache:
            return card,None
        fix=proposal(card)[0]
        assert fix is not None
        p*=a.distribution(cache[h])[fix]
        v.step(v.menu()[fix])
    assert len(a.assess(v,v.snapshot()))==len(v.marks) and v.t==w.t+x['need']
    return None,p


def collect(last,bank):
    while True:
        pending={}
        for entry in last.values():
            card,_=chain(entry,bank.values)
            if card:
                pending[a.sha(card)]=card
        if not pending:
            break
        bank.fill(pending)


def measure(last,cache):
    rows=[]
    for key,(w,i,x) in last.items():
        j=proposal(w.prompt())[0]
        assert x['slack'] in (0,1) and old.status(child(w,i)) in ('limit','proved')
        card,p=chain(last[key],cache)
        assert card is None
        values=Tree(cache).arm(child(w,j))
        assert p<=values.lo+1e-12 and (x['slack'] or abs(values.hi-p)<1e-12)
        verdict='act' if values.lo>.03 else 'skip' if values.hi<=.03 else 'unknown'
        rows.append(dict(**x,loss_at=w.t+1,op=x['original'].split()[0],path=p,
                    lo=values.lo,hi=values.hi,net_lo=values.lo-.02,net_hi=values.hi-.02,
                    exact=int(values.hi-values.lo<1e-12),verdict=verdict))
    return rows


if __name__=='__main__':
    path=Path(sys.argv[1]) if len(sys.argv)>1 else None
    _,_,last=scan()
    bank=Bank('final',path)
    collect(last,bank)
    bank.done()
    rows=measure(last,bank.values)
    print('absorbing failures',len(rows),Counter(z['verdict'] for z in rows))
