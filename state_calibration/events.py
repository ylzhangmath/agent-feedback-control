"""Outcome space and prefix-only logical support. No predicted value sees the actual end time."""
import hashlib
from functools import lru_cache
from itertools import product
import numpy as np
from cohorts import streams,design,REPO,PARTS,r,m,heldout

NAMES=('gain','hold','loss','by3','by10','by20','ever','terminal')
G,H,L,F3,F10,F20,F,T=range(8)
STATES=[(v,u,t) for v,u,t in product(range(3),range(5),range(2)) if u or not t]
ENCODE={x:i for i,x in enumerate(STATES)}
# u = 0 if there is no future hit. Otherwise buckets 1..4 stand for 1-3,4-10,11-20,21+.
READ=np.array([[v==G,v==H,v==L,u==1,0<u<=2,0<u<=3,u>0,t] for v,u,t in STATES],float)
OFFSET=np.array([[v==j for j in range(3)]+[u==j for j in range(5)]+[t] for v,u,t in STATES],float)
BLOCKS={'simple':['clock','progress']}
BLOCKS['joint']=BLOCKS['simple']+design.CORE+design.EXTRA
BLOCKS['history']=BLOCKS['joint']+design.MEM


def bucket(j):
    return int(j>0)+int(j>3)+int(j>10)+int(j>20)


@lru_cache(None)
def allowed(part,budget,floor,one):
    """Outer set of temporally possible answers, not a dynamics or reachability oracle."""
    mask=np.zeros(len(STATES),bool)
    h=min(budget,10)
    for hit in range(budget+1):
        for end in (0,1):
            if end and not hit or hit==budget and not end:
                continue
            if part=='A' and bool(hit)!=bool(end):
                continue
            for v in (G,H,L):
                if floor and v==L:
                    continue
                if part!='O':
                    # Matched predicate. A stops when complete. Other tasks may lose it again.
                    at_h=(hit==h or (part=='A' and 0<hit<=h) or (budget==h and end))
                    if at_h and v!=G:
                        continue
                    if one and v==G and (not (0<hit<=h) or (budget==h and not end)):
                        continue
                mask[ENCODE[v,bucket(hit),end]]=True
    assert mask.any()
    mask.setflags(write=False)
    return mask


def limits(part,z,n):
    if part in 'SX':
        return z['score']==-100,False
    if part=='O':
        return z['score']==0,False
    if z['M1']==m.U:
        return z['hi']==0,z['lo']==z['hi']==n-1
    return not z['M1'],len(z['M1'])==n-1


def sample(h,frames,i,n,part,trend,hit,end):
    floor,one=limits(part,frames[i],n)
    budget=h['cap']-i-1
    assert 0<=hit<=budget and budget>0
    label=ENCODE[trend,bucket(hit),int(end)]
    assert allowed(part,budget,floor,one)[label],(part,h,label,hit)
    return dict(**h,floor=int(floor),one=int(one)),dict(code=label),frames,i,n


def local(run,part,split):
    p,d,rid,cap,g,needs,*_=run
    n=len(needs)
    frames,gold=streams.controlled(run,part=='M')
    cluster=p+'/'+rid.split('.')[0]
    for i,z in enumerate(frames[:-1]):
        before=gold[i][0]
        if len(before)==n:
            continue
        later=gold[min(i+10,len(gold)-1)][0]
        trend=L if before-later else G if later-before else H
        hit=next((j for j,x in enumerate(gold[i+1:],1) if len(x[0])==n),0)
        end=len(gold[-1][0])==n
        ref=streams.local_outcomes(gold,i,n,p)
        assert (int(trend==G),int(trend==L),bool(hit),end)==(ref['P10'],max(0,ref['R10']),ref['ever'],ref['T'])
        h=dict(rid=p+'/'+rid,task=cluster,d=d,k=i+1,cap=cap,split=split)
        yield sample(h,frames,i,n,part,trend,hit,end)


def public(part):
    source=REPO/'state_trajectory/data'/(streams.PUBLIC[part]+'.jsonl.gz')
    logs=iter(r.compressed(source))
    previous=None
    if part=='O':
        slots={v['rid']:v['slots'] for v in r.compressed(REPO/'state_semantics/data/objects.jsonl.gz')}
    for h,ref,frames,i,n in streams.public_iter(part):
        if h['rid']!=previous:
            rec=next(log for log in logs if log['rid']==h['rid'])
            previous=h['rid']
            scores=[e[4] for e in rec['events']]
            threshold=1 if part=='O' else 100
            vals=list(map(int,slots[previous[:16]])) if part=='O' else scores
        value=vals[i]
        assert value==frames[i]['score'] and value<n and scores[i]<threshold
        then=vals[min(i+10,len(vals)-1)]
        trend=G if then>value else L if then<value else H
        hit=next((j for j,x in enumerate(scores[i+1:],1) if x==threshold),0)
        end=scores[-1]==threshold
        assert ref['P10']==int(trend==G) and ref['T']==end and ref['ever']==bool(hit)
        if ref['R10']>=0:
            assert (trend==L)==ref['R10']
        yield sample(h,frames,i,n,part,trend,hit,end)


def items(p,training,cal,test):
    if p in 'OSX':
        yield from public(p)
    else:
        key='C' if p=='M' else p
        for split,batch in enumerate((training[key],cal[key],test[key])):
            for run in batch:
                yield from local(run,p,split)


def archive():
    training={p:[] for p in 'ABC'}
    for x in streams.old():
        training[x[0]].append(x)
    cal={p:list(streams.replay(p)) for p in 'ABC'}
    test={p:heldout(p) for p in 'ABC'}
    assert [sum(map(len,cohort.values())) for cohort in (training,cal,test)]==[208,88,116]
    return training,cal,test


class Dataset(design.Matrix):
    def __init__(self,p,rows):
        super().__init__(rows)
        self.p=p
        self.code=self.y['code'].astype(int)
        self.truth=READ[self.code]
        self.left=self.meta['cap']-self.meta['k']
        self.mask=np.stack([allowed(p,int(b),bool(f),bool(o)) for b,f,o in
                        zip(self.left,self.meta['floor'],self.meta['one'])])
        assert self.mask[np.arange(len(self.code)),self.code].all()
        if p in 'OSX':
            keys=sorted(set(self.meta['task']),key=lambda v:hashlib.sha256(('r20/'+v).encode()).digest())
            mapping={k:j%5 for j,k in enumerate(keys)}
            self.fold=np.array([mapping[k] for k in self.meta['task']])
        else:
            self.fold=self.meta['split']
        assert len(set(zip(self.cluster,self.fold)))==len(set(self.cluster))
        self.region=np.select([self.left<=3,self.left<=10,self.left<=20],[0,1,2],default=3)

    def splits(self):
        public=self.p in 'OSX'
        for j in range(5 if public else 1):
            valid=(j+1)%5 if public else 1
            test=j if public else 2
            a,b=self.fold==valid,self.fold==test
            ix=[np.flatnonzero(v) for v in (~(a|b),a,b)]
            assert min(map(len,ix)) and sum(map(len,ix))==len(self.code)
            yield j,ix
