"""Frozen R11 event-time replay. The transport and evaluator never enter the controller."""
from pathlib import Path
import sys,time,json,math,itertools,csv
from collections import Counter,defaultdict
from typing import NamedTuple
ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/'state_versioned'
sys.path.insert(0,str(OLD))
import workspace as old
from workspace import loadlines,save,dump,write,rng,sha,topics,T
from monitor11 import reference
DATA=ROOT/'data';OUT=ROOT/'results'
for p in (DATA,OUT):p.mkdir(exist_ok=True)
TASKS=list(topics());FAMILIES=old.DOM
IDS={t['key']:i for i,t in enumerate(TASKS)}
AXES='DOR'
PROFILES=('ordered','shuffled','loss','delay','mixed','control')
def read(name):
    with (OUT/(name+'.csv')).open() as f:return list(csv.DictReader(f))
def logs():
    for row in loadlines(OLD/'data/live.jsonl'):
        yield TASKS[IDS[row['key']]],row['events']
class Header(NamedTuple):
    k:int
    typ:str
    arg:tuple
    def options(self):
        if self.typ=='U':return (0,1)
        if self.typ=='P':return (-1,0,1)
        return (0,1,2,3)
    def name(self):return self.typ+str(self.k)
class Packet(NamedTuple):
    h:Header
    body:int
    delivery:int
    order:float
    capped:int
class State(NamedTuple):
    versions:tuple
    goal:tuple
    plan:tuple
    product:tuple
    cert:frozenset
    seen:tuple
    last:tuple
class Input(NamedTuple):
    start:State
    permit:int
    k:int
    rows:tuple
class Answer(NamedTuple):
    y:tuple
    goal:tuple
    plan:tuple
    product:tuple
    state:State
def initial(t):
    g=tuple(t['bits'])
    return State(tuple(((0,b),) for b in g),g,(g,0),(-1,)*8,frozenset(),tuple(1<<b for b in g),(-1,)*8)
def frames(k,e):
    if e['edit']:
        kind,tag,x,approved=e['edit']
        content=tuple(map(tuple,x)) if kind=='set' else tuple(x)
        yield Header(k,'U',(kind,tag,content)),approved
    if e['peer']:yield Header(k,'B',tuple(e['peer'][:2])),e['peer'][2]
    if e['offers']:
        yield Header(k,'P',tuple((tuple(g),l) for g,l in e['offers'])),e['winner']
    yield Header(k,'A',tuple(e['action'][:2])),e['action'][2]
def flight(t,events,profile,span=6,seed=0):
    # Shared latent draws by task and step: at most five invisible bodies in each live prefix.
    packets=[]
    for k,e in enumerate(events,1):
        if (k-1)%span==0:packets=[]
        for j,(h,b) in enumerate(frames(k,e)):
            r=rng('transport12',t['key'],seed,k,h.typ);u,v,w=r.random(),r.random(),r.random()
            due=k;cap=0
            if profile in ('loss','mixed') and u<.16:due=1000
            elif profile in ('delay','mixed') and v<.40:due=k+r.randint(1,3)
            elif profile=='control' and h.typ in ('U','P') and u<.55:due=1000
            if due>k and sum(x.delivery>k for x in packets)>=5:due=k;cap=1
            packets.append(Packet(h,b,due,w if profile in ('shuffled','mixed','control') else j/8,cap))
        yield tuple(packets)
def visible(start,permit,k,packets,wait=0,arrival=False):
    # The API hides time-to-arrival, missing reason, future records, products, scores and labels.
    assert all(x.h.k<=k for x in packets)
    cut=k+wait
    if arrival:packets=sorted(packets,key=lambda x:(x.delivery,x.order,x.h.k))
    return Input(start,permit,k,tuple((x.h,x.body if x.delivery<=cut else None) for x in packets))
def eligible(inp):
    return (any(h.k==inp.k and h.typ=='A' and h.arg[0]=='write' for h,_ in inp.rows),
            True,any(h.k==inp.k and h.typ=='P' for h,_ in inp.rows))
def play(inp,fill=()):
    """Chronological candidate replay or naive callback replay. Dropping unknowns is only a baseline."""
    versions,g,p,w,cert,seen,last=inp.start
    layers=[dict(v) for v in versions];g=list(g);w=list(w);cert=set(cert);seen=list(seen);last=list(last)
    d=r=None;board=None;fill=iter(fill)
    for h,b in inp.rows:
        k,kind,x=h
        if kind=='A' and k==inp.k:
            board=(tuple(w),tuple(sorted(cert)))
            if x[0]=='write':d=0
        if kind=='P' and k==inp.k:r=0
        if b is None:
            b=next(fill,None)
            if b is None:continue
        if kind=='U':
            if not b:continue
            op,tag,items=x
            for v in items:
                if op=='set':
                    j,val=v;layers[j][tag]=val
                else:j=v;layers[j].pop(tag,None)
                new=next(reversed(layers[j].values()))
                if new!=g[j]:
                    g[j]=new;last[j]=-1;seen[j]|=1<<new
        elif kind=='P':
            prior=p
            if b>=0:p=x[b]
            if k==inp.k and b>=0:
                def valid(plan):return tuple(g)==plan[0] and plan[1]<=inp.permit
                def cost(plan):
                    return sum(1+int(not plan[1] and (j,v) not in cert) for j,v in enumerate(g) if w[j]!=v)
                r=int(valid(p) and cost(p)<=T+1-k and (not valid(prior) or cost(p)<cost(prior)))
        else:
            op,j=x
            if op=='write':
                if kind=='A':
                    if k==inp.k:d=int(last[j]==b)
                    last[j]=b if g[j]!=b and (seen[j]>>b)&1 else -1
                w[j]=b
            else:cert.add((j,b))
    invalid=int(tuple(g)!=p[0] or p[1]>inp.permit)
    end=State(tuple(tuple(a.items()) for a in layers),tuple(g),p,tuple(w),frozenset(cert),tuple(seen),tuple(last))
    return Answer((d,invalid,r),tuple(g),p,board,end)
def checkpoints(t,events,span=6):
    state=initial(t)
    for k,e in enumerate(events,1):
        if (k-1)%span==0:start=state
        exact=play(Input(state,t['permit'],k,tuple(frames(k,e))))
        state=exact.state
        yield start,exact
def truth(t,events):
    g,prod,bad,credit,peer,agent=reference(t,events)
    return (agent[2] if agent else None,bad,int(any(credit)) if credit else None),tuple(g),tuple(prod)
def symbols(y):return ''.join('.' if v==None else '?' if v==-1 else str(v) for v in y)
def verify():
    n=0;counts=Counter()
    for t,es in logs():
        for k,(start,full) in enumerate(checkpoints(t,es),1):
            y,g,w=truth(t,es[:k]);assert (full.y,full.goal,full.product[0])==(y,g,w)
            n+=1;counts.update({x:int(bool(a)) for x,a in zip(AXES,y)})
    assert n==1728 and counts=={'D':105,'O':1075,'R':196}
    print('frozen checkpoint replay:',n,counts)
if __name__=='__main__':verify()
