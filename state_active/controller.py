"""Finite-horizon Bayes controller. No deployment case ID or truth in the decision API."""
from collections import Counter
from functools import lru_cache
from math import gcd
from typing import NamedTuple
from fixtures import DOMAIN, PANELS

class Price(NamedTuple):
    test:float=.02
    write:float=.04
    harm:float=.20

class Plan(NamedTuple):
    value:float
    steps:float
    action:object

def best(plans):
    # First in enumeration wins any remaining ties: keep, restore, increasing x.
    return max(plans,key=lambda z:(round(z.value,12),-round(z.steps,12)))

def risk(weights):
    return sum(weights[1:])/sum(weights)

def reduced(weights):
    g=gcd(*weights)
    if not g:
        raise ValueError('Impossible evidence for this fitted support')
    return tuple(w//g for w in weights)

def prior_profiles(rows):
    # The likelihood table is fit on a specified training set only.
    assert all(not r['hits'] for r in rows if not r['bad'])
    return Counter(tuple(r['hits']) for r in rows if r['bad'])

class Controller:
    def __init__(self,profiles,price=Price(),flip=0,prior=50):
        assert 0<=flip<50 and 0<prior<100
        self.cost=price
        self.flip=flip
        sigs=sorted(profiles)
        self.counts=tuple(profiles[k] for k in sigs)
        self.initial=reduced(((100-prior)*sum(self.counts),)+tuple(prior*n for n in self.counts))
        # Profiles are independent of the withheld trial. 0 denotes an acceptable edit.
        self.pattern={x:(0,)+tuple(int(x in s) for s in sigs) for x in DOMAIN}
        self.actions=tuple(dict.fromkeys(self.pattern.values()))
        self.reps=tuple(min(x for x in DOMAIN if self.pattern[x]==a) for a in self.actions)
        self.solve=lru_cache(maxsize=None)(self._solve)
        self.options=lru_cache(maxsize=None)(self._options)

    def masses(self,w,x):
        return tuple(v*(100-self.flip if hit else self.flip) for v,hit in zip(w,self.pattern[x]))

    def update(self,w,x,alarm):
        pos=self.masses(w,x)
        return reduced(pos if alarm else tuple(100*a-b for a,b in zip(w,pos)))

    def branches(self,w,x):
        pos=self.masses(w,x)
        q=sum(pos)/(100*sum(w))
        if q>0:
            yield True,q,reduced(pos)
        if q<1:
            yield False,1-q,self.update(w,x,False)

    def stops(self,w,b):
        p=risk(w)
        plans=[Plan(1-p,0,'K')]
        if b:
            plans.append(Plan(p-self.cost.write-(1-p)*self.cost.harm,1,'R'))
        return plans

    def _options(self,w,b):
        plans=self.stops(w,b)
        if b<2 or risk(w) in (0,1):
            return tuple(plans)
        # One slot must be left for a possible rollback. A last test alone is dominated.
        seen=set()
        for x in self.reps:
            visible=tuple(a for a,t in zip(self.pattern[x],w) if t)
            if len(set(visible))<2 or visible in seen:
                continue
            seen.add(visible)
            q=-self.cost.test
            steps=1.
            for _,prob,post in self.branches(w,x):
                continuation=self.solve(post,b-1)
                q+=prob*continuation.value
                steps+=prob*continuation.steps
            plans.append(Plan(q,steps,x))
        return tuple(plans)

    def _solve(self,w,b):
        return best(self.options(w,b))

    def posterior(self,history):
        w=self.initial
        for x,alarm in history:
            w=self.update(w,x,alarm)
        return w

    def answer(self,b,history=()):
        if b<0:
            raise ValueError('negative budget')
        w=self.posterior(history)
        q=self.options(w,b)
        tests=[v for v in q if isinstance(v.action,int)]
        return risk(w),self.solve(w,b),best(tests) if tests else None

    def decide(self,method,b,history):
        # Independent deliberately reuses marginal sensitivity across correlated tests.
        if method=='independent':
            p=risk(self.initial)
            def rate(x):
                return sum(a*t for a,t in zip(self.pattern[x][1:],self.counts))/sum(self.counts)
            for x,alarm in history:
                if alarm:
                    p=1.
                    break
                s=rate(x)
                p=p*(1-s)/(1-p*s)
            plans=[Plan(1-p,0,'K')]
            if b:
                plans.append(Plan(p-self.cost.write-(1-p)*self.cost.harm,1,'R'))
            if b>=2 and p not in (0,1):
                used={a for a,_ in history}
                x=max((a for a in DOMAIN if a not in used),key=rate)
                s=rate(x)
                # Compare immediate stopping with one more test and the best terminal action.
                no=p*(1-s)
                neg=max(1-p,no*(1-self.cost.write)-(1-p)*(self.cost.write+self.cost.harm))
                q=p*s*(1-self.cost.write)+neg-self.cost.test
                plans.append(Plan(q,1+p*s,x))
            return p,best(plans).action
        w=self.posterior(history)
        p=risk(w)
        if method=='optimal':
            return p,self.solve(w,b).action
        if method=='greedy':
            return p,self.solve(w,min(b,2)).action
        if method=='fixed' and b>=2 and p not in (0,1) and not any(f for x,f in history):
            return p,PANELS[29][len(history)]
        if method in ('no_test','fixed'):
            return p,best(self.stops(w,b)).action
        raise ValueError(method)
