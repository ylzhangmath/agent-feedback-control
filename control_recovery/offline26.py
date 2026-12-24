"""Descriptive evaluation only. No calls to the model. Unknown mass remains an interval."""
from branch26 import *
from bounds25 import child,state_key,Tree,Interval
from collections import defaultdict
import numpy as np

REREAD=.00001
COST=.02


def delayed(w,tree,memo):
    end=old.status(w)
    if end:
        if end=='passed':
            return Interval(1.,1.)
        cost=-REREAD*int(end=='proved')
        return Interval(cost,cost)
    key=state_key(w)
    if key in memo:
        return memo[key]
    card=w.prompt()
    h=a.sha(card)
    # The next inspection is mandatory. Even the unexpanded part can pay at most
    # one override and one inspection per remaining step.
    if h not in tree.cache:
        return Interval(-COST-REREAD*(w.limit-w.t),1.-REREAD)
    q=a.distribution(tree.cache[h])
    if len(old.needed(w))<=3:
        j=proposal(card)[0]
        v=child(w,j)
        yes=tree.arm(v).shift(-COST)
        no=delayed(v,tree,memo)
        parts=[(q[j],no),(1.-q[j],yes)]
    else:
        parts=[(p,delayed(child(w,j),tree,memo)) for j,p in enumerate(q)]
    memo[key]=Interval(*(sum(p*getattr(z,attr) for p,z in parts)-REREAD for attr in ('lo','hi')))
    return memo[key]


def forward(case,cache):
    """Direct propagation of D without the recursive value implementation."""
    root,i,_,_=case
    active=[(child(root,i),False,1.)]
    lower=upper=0.
    while active:
        next_layer={}
        for w,paid,p in active:
            if w.finished():
                lower+=p
                upper+=p
                continue
            left=w.limit-w.t
            if not left:
                continue
            if not paid:
                lower-=REREAD*p
                upper-=REREAD*p
            need=sum(value!=props[-1][0] for value,props in zip(w.values,w.nodes))
            if left<need:
                continue
            h=a.sha(w.prompt())
            if h not in cache:
                upper+=p
                if not paid:
                    lower-=p*(COST+REREAD*(left-1))
                continue
            target=w.menu().index(('set',w.focus,0))
            for j,prob in enumerate(a.distribution(cache[h])):
                mass=p*prob
                override=not paid and need<=3 and target!=j
                if override:
                    lower-=mass*COST
                    upper-=mass*COST
                v=child(w,target if override else j)
                key=(state_key(v),paid or override)
                if key not in next_layer:
                    next_layer[key]=[v,paid or override,0.]
                next_layer[key][2]+=mass
        active=next_layer.values()
    return lower,upper


def main(path=OUT,verify=True):
    cache=load_cache()
    rows=[]
    for key,case in old.roots().items():
        w,i,_,names=case
        tree=Tree(cache)
        val=tree.evaluate(case)
        val['D']=delayed(child(w,i),tree,{})
        if verify:
            assert np.allclose(forward(case,cache),(val['D'].lo,val['D'].hi),atol=1e-9,rtol=0)
        row=dict(root=key,**{name:int(name in names) for name in ('now','rule','last')})
        for k,z in val.items():
            assert -.021<=z.lo<=z.hi<=1+1e-10
            row[k+'_lo']=z.lo
            row[k+'_hi']=z.hi
        for k in ('IC','IW','ID','DC','DW'):
            gap=val[k[0]].gap(val[k[1]])
            row[k+'_lo']=gap.lo
            row[k+'_hi']=gap.hi
        early=val['I'].lo>max(val[k].hi for k in 'CWD')+.01
        wait=max(val[k].lo for k in 'WD')>max(val[k].hi for k in 'IC')+.01
        enough=max(val[k].hi for k in 'IWD')<=val['C'].lo+.01
        row['timing']='I' if early else 'wait' if wait else 'C' if enough else 'U'
        row['positive']=int(max(val[k].lo for k in 'IWD')>val['C'].hi+.01)
        row['exact']=int(all(z.hi-z.lo<1e-12 for z in val.values()))
        assert not row['last'] or row['exact']
        rows.append(row)
    r.OUT=path
    r.table('offline',rows)
    print('offline audit',len(rows),Counter(z['timing'] for z in rows),flush=True)


if __name__=='__main__':
    main()
