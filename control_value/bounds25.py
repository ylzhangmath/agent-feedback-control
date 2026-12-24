"""Finite-workspace probability bounds. No result of this evaluator is a serving feature."""
from collections import Counter
from dataclasses import dataclass
from time import monotonic
from roots25 import *
TOL=.01


@dataclass(frozen=True)
class Interval:
    lo:float
    hi:float

    def shift(self,x):
        return Interval(self.lo+x,self.hi+x)

    def gap(self,other):
        return Interval(self.lo-other.hi,self.hi-other.lo)


def classify(V):
    for arm in ('I','W'):
        if all(V[arm].lo>V[b].hi+TOL for b in V if b!=arm):
            return arm
    if max(V[b].hi-V['C'].lo for b in ('I','W'))<=TOL:
        return 'C'
    return 'U'


def state_key(w):
    # Within one fixed task, all information used by the workspace or its prompt.
    return (w.t,tuple(w.values),tuple(sorted(w.notes)),w.focus,tuple(tuple(v) for v in w.events[-3:]))


def child(w,index):
    v=clone(w)
    v.step(v.menu()[index])
    return v


class Tree:
    def __init__(self,cache):
        self.cache=cache
        self.memo={}
        self.cards={}
        self.weights=Counter()

    def solve(self,w):
        stop=status(w)
        if stop:
            return float(stop=='passed'),{}
        state=state_key(w)
        if state in self.memo:
            return self.memo[state]
        card=w.prompt()
        h=a.sha(card)
        if h not in self.cache:
            self.cards[h]=card
            return 0.,{h:1.}
        q=a.distribution(self.cache[h])
        assert abs(sum(q)-1)<1e-12
        total=0.
        open_mass=defaultdict(float)
        for j,p in enumerate(q):
            result,missing=self.solve(child(w,j))
            total+=p*result
            for name_,mass in missing.items():
                open_mass[name_]+=mass*p
        self.memo[state]=(total,dict(open_mass))
        return self.memo[state]

    def arm(self,w):
        positive,missing=self.solve(w)
        self.weights.update(missing)
        upper=positive+sum(missing.values())
        assert 0<=positive<=upper<=1+1e-10
        return Interval(min(1.,positive),min(1.,upper))

    def evaluate(self,case):
        w,i,j,_=case
        original=child(w,i)
        now=child(w,j)
        values={'C':self.arm(original),'I':self.arm(now).shift(-.02)}
        read=1e-5*int(w.t+1<w.limit)
        self.wait_fee=0.
        if status(original):
            wait=values['C']
        else:
            card=original.prompt()
            h=a.sha(card)
            fix=proposal(card)[0]
            assert fix is not None
            # All W trajectories execute the same second write, voluntarily or by substitution.
            nxt=self.arm(child(original,fix))
            if h in self.cache:
                self.wait_fee=.02*(1-a.distribution(self.cache[h])[fix])
                wait=nxt.shift(-self.wait_fee)
            else:
                self.wait_fee=None
                wait=Interval(nxt.lo-.02,nxt.hi)
                self.cards[h]=card
                self.weights[h]+=.02
        values['W']=wait.shift(-read)
        return values


def inspect_case(case,cache):
    tree=Tree(cache)
    values=tree.evaluate(case)
    out={'verdict':classify(values),'frontier':len(tree.weights),'states':len(tree.memo),
         'wait_fee':tree.wait_fee,'exact':int(not tree.weights)}
    for k,z in list(values.items())+[(x+y,values[x].gap(values[y])) for x,y in ('IC','WC','IW')]:
        out[k+'_lo']=z.lo
        out[k+'_hi']=z.hi
    out['positive']=int(max(out['IC_lo'],out['WC_lo'])>TOL)
    out['exclude_I']=int(max(-out['IC_hi'],-out['IW_hi'])>TOL)
    out['exclude_W']=int(max(-out['WC_hi'],out['IW_lo'])>TOL)
    return out,tree


def walk(case,cache):
    """Unique surviving path when the number of writes equals the remaining actions."""
    w,i,j,_=case
    assert w.limit-w.t==len(needed(w)) and i!=j
    assert status(child(w,i)) in ('limit','proved')
    v=child(w,j)
    p=1.
    while not status(v):
        card=v.prompt()
        h=a.sha(card)
        if h not in cache:
            return h,card
        chosen=proposal(card)[0]
        assert chosen is not None
        p*=a.distribution(cache[h])[chosen]
        v=child(v,chosen)
    assert status(v)=='passed'
    return None,p


def expand(path=None):
    """Online GPU collection or offline deterministic re-selection of each additional query."""
    base=roots()
    cache=bank(('sample',))
    seen=list(read('bounds'))
    extra={h:(q,n) for h,q,n in seen}
    assert len(extra)==len(seen)
    log=None
    if path:
        infer=backend(path)
        log=(DATA/'bounds.jsonl').open('a')
    queries=[]
    def answer(d):
        requests={}
        for key,h,card,priority in d:
            assert h==a.sha(card) and h not in cache
            queries.append(dict(root=key,card=h,mass=priority))
            if h not in extra:
                requests[h]=card
        for key,h,card,priority in d:
            if h in extra:
                cache[h]=extra.pop(h)[0]
        if requests:
            if not log:
                raise ValueError('missing re-evaluation data')
            fill(infer,requests,cache,log)

    zero={k:v for k,v in base.items() if v[0].limit-v[0].t==len(needed(v[0]))}
    assert len(zero)==50
    while True:
        asks=[]
        for k,v in zero.items():
            h,info=walk(v,cache)
            if h is not None:
                asks.append((k,h,info,1.))
        if not asks:
            break
        answer(asks)
    print('zero slack solved',len(zero),'queries',len(queries),flush=True)
    active={k:v for k,v in base.items() if k not in zero}
    for j in range(12):
        asks=[]
        for k,v in list(active.items()):
            out,tree=inspect_case(v,cache)
            if out['verdict']!='U' or not tree.weights:
                del active[k]
                continue
            h=max(tree.weights,key=lambda x:(tree.weights[x],x))
            asks.append((k,h,tree.cards[h],tree.weights[h]))
        if not asks:
            break
        answer(asks)
        print('bound pass',j+1,'queried',len(asks),flush=True)
    if log:
        log.close()
    assert not extra
    return queries,cache


def bounds(cache):
    rows=[]
    for key,v in roots().items():
        out,tree=inspect_case(v,cache)
        if v[0].limit-v[0].t==len(needed(v[0])):
            _,p=walk(v,cache)
            assert out['exact'] and out['C_hi']==0 and abs(out['I_lo']-(p-.02))<1e-12
        rows.append(dict(root=key,**out))
    return rows


if __name__=='__main__':
    start=monotonic()
    qs,cache=expand(Path(sys.argv[1]))
    print('finished',len(qs),'requests',round(monotonic()-start,2),'s')
