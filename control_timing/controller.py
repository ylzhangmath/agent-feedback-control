"""Controller sees the public graph, receipts, current prompt and proposal. No simulator handle."""
import re
from dataclasses import dataclass
from functools import lru_cache
import numpy as np
from arena24 import src,r,m
from cost22 import params,joint
from warning import dataset,Risk,FULL
from scores import fit,score
from observe import update

CUTOFF=.33812877
MODES=('keep','fixed','rule','forecast','last','reserve','wait','check')


@lru_cache(maxsize=1)
def models():
    # Reconstruct R22 parameters from the original partitions only.
    old,more,dev=src.events.archive()
    stages=[old['A']+more['A'],dev['A'],src.prior.replay('A'),src.replay('A')]
    par=params('A',stages)
    train=Risk(dataset('A',stages)[0],'budget')
    model=fit(train.x(FULL),train.y)
    row,=[x for x in r.read(src.OUT/'alerts.csv') if
          (x['part'],x['event'],x['model'],x['pct'])==('A','budget','joint','90')]
    assert float(row['cut'])==CUTOFF
    return par,model


class Monitor:
    def __init__(self,kind,cap,graph,marks):
        deps=[]
        for name,parents in graph:
            deps.append({len(deps)}.union(*(deps[i] for i in parents)))
        self.names={name:i for i,(name,_) in enumerate(graph)}
        self.n=len(marks)
        self.kind=kind
        self.cap=cap
        self.cache=dict(passed=set(),gap=0,rep=[],past=[])
        # Per component there are exactly two possible values. Encode accepted as 1.
        self.state=m.initial([1]*len(graph),[sorted(deps[j]) for j in marks],cap)
        self.par,self.predict=models()

    def read(self,description,receipt):
        op,item=description.split(' ',1)
        name=item.split('=')[0]
        value=None
        if op in ('book','post','bind'):
            assert receipt in ('accepted','conflict')
            op='set'
            value=int(receipt=='accepted')
        e=r.event([op,self.names[name],value,None])
        z=m.step(self.state,e)
        f,rule,seen,_=update(self.state,self.cache,e,self.n,self.cap,z)
        k=self.state['k']
        assert k<self.cap and len(z['M1'])<self.n
        f['trend']=joint(self.par,'A',z,k,self.cap,self.kind,self.n)
        x=np.array([v for key in FULL for v in f[key]])
        q=float(score(self.predict,x))
        slack=z['B']-f['fault'][1]
        assert rule['budget']==(slack<=3) and seen['budget']==(slack<0)
        return slack,q,z


def options(card):
    rows=card.splitlines()[-5:]
    assert [x[:3] for x in rows]==[x+': ' for x in 'ABCDE']
    return [x[3:] for x in rows]


def proposal(card):
    """Parse a deterministic action from customer requirements printed on this card only."""
    line=card.splitlines()[1]
    name=re.search(r'Work on (.*?)\. Currently',line).group(1)
    text=re.search(r'Prior outputs (.*?)\. (.*?)\.',line).groups()
    prior=[] if text[0]=='-' else [int(v) for v in text[0].split(',') if v.lstrip('-').isdigit()]
    rule=text[1]
    if rule.startswith('new '):
        value=rule.split('=',1)[1].split(',')[0]
    elif rule.startswith('contract requires '):
        value=rule.split()[-1]
    elif ', signed ' in rule:
        value=rule.split()[-1]
    elif rule=='invoice less credit' and len(prior)==2:
        value=str(prior[0]-prior[1])
    elif rule=='sum every net' and prior:
        value=str(sum(prior))
    elif rule.startswith('available from day '):
        value=str(max([int(rule.split()[-1])]+[x+1 for x in prior]))
    else:
        return None,None
    actions=options(card)
    hits=[i for i,x in enumerate(actions) if x.split()[0] in ('book','post','bind')
          and x.split()[1]==name+'='+value]
    consult=[i for i,x in enumerate(actions) if x=='consult '+name]
    return (hits[0] if len(hits)==1 else None,consult[0] if len(consult)==1 else None)


@dataclass(frozen=True)
class Cut:
    t:int
    cap:int
    slack:int
    q:float
    orig:int
    write:int|None
    consult:int|None
    action:str
    passed:int
    need:int

    @property
    def eligible(self):
        return self.slack>=0 and self.write is not None and self.orig!=self.write

    @property
    def rule(self):
        return self.slack<=3

    @property
    def forecast(self):
        return self.q>=CUTOFF

    @property
    def signal(self):
        return ('both' if self.rule else 'forecast_only') if self.forecast else ('rule_only' if self.rule else 'neither')


def schedule(cuts):
    """First eligible opportunities. wait consults only the following card, never future outcomes."""
    times={}
    first=None
    for v in cuts:
        if v.slack<0:
            break
        if first and v.t==first+1 and v.eligible:
            times['wait']=(v.t,v.write)
        if not v.eligible:
            continue
        for name,trigger in [('fixed',2*v.t>=v.cap),('rule',v.rule),('forecast',v.forecast),
                             ('last',v.slack==0),('reserve',v.forecast or v.slack==0)]:
            if trigger:
                times.setdefault(name,(v.t,v.write))
        if first is None and (v.rule or v.forecast):
            first=v.t
            times['now']=(v.t,v.write)
            if v.consult is not None and v.orig!=v.consult:
                times['check']=(v.t,v.consult)
    return times
