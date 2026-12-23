"""Prefix-based landmarks. Future-only fields appear in outcome and sensitivity columns."""
from collections import defaultdict
import hashlib
import numpy as np
from source21 import DATA,REPO,events,streams,r,m,prev,replay
from events import G,H,L,T,F,READ,allowed,sample,local,design


def local_rows(p):
    train,cal,audit=events.archive()
    batches=[train[p],cal[p],audit[p],replay(p)]
    if p=='B':
        batches.append(replay('D'))
    for role,runs in enumerate(batches):
        for run in runs:
            # Both B continuations belong to one held-out fold and one task cluster.
            for head,y,frames,i,n in local(run,p,min(role,3)):
                if role==4:
                    head['rid']='D/'+head['rid'][2:]
                head.update(game=head['d'],unit=head['task'],short=False,branch=role==4)
                yield head,y,frames,i,n


def catalog(p):
    def logs():
        for z in r.compressed(REPO/'state_trajectory/data'/(streams.PUBLIC[p]+'.jsonl.gz')):
            if p!='O' or 'Pick' in z['task']:
                yield z
    return logs


def digest(s):
    return hashlib.sha256(('decisions21/'+s).encode()).digest()


def plan(p):
    seeds=defaultdict(set)
    for z in catalog(p)():
        seeds[z['task']].add(str(z['seed']))
    instance,novel={},{}
    for j,key in enumerate(sorted(seeds,key=digest)):
        novel[key]=j%5
        for k,seed in enumerate(sorted(seeds[key],key=lambda s:digest(key+'/'+s))):
            instance[key+'/'+seed]=(k+j)%5
    return instance,novel


def public_rows(p):
    slots={}
    if p=='O':
        for path in [REPO/'state_semantics/data/objects.jsonl.gz',DATA/'short.jsonl.gz']:
            for z in r.compressed(path):
                assert z['rid'] not in slots
                slots[z['rid']]=z
    for log in catalog(p)():
        es=log['events']
        if len(es)<=10:
            continue
        assert len(es)<=log['cap']==100
        rid=log['rid']
        scores=[x[4] for x in es]
        if p=='O':
            obj=slots.pop(rid[:16])
            vals=list(map(int,obj['slots']))
            n,threshold=obj['estimate'],1
            assert len(vals)==len(es) and n>0
        else:
            n=threshold=100
            vals=scores
        assert all(-100<=v<=threshold for v in scores)
        frames=[]
        idle=0
        tail=[]
        peak=vals[0]
        for i,(ev,v) in enumerate(zip(es,vals)):
            k=i+1
            delta=v-vals[max(i-1,0)]
            peak=max(peak,v)
            idle=0 if delta>0 else idle+int(i>0 or p=='O')
            tail=[] if delta or not i else (tail+[ev[:2]])[-8:]
            frames.append(dict(score=v,delta=delta,D02=peak-v,D05=idle,D06=m.period(tail),
                               op=ev[2],error=ev[3],prep=int(p=='O' and obj['codes'][i]=='p'),mode=log['react']))
        for k in range(10,len(es),10):
            i=k-1
            if vals[i]>=n or scores[i]==threshold:
                continue
            later=vals[min(i+10,len(vals)-1)]
            trend=G if later>vals[i] else L if later<vals[i] else H
            hit=next((j for j,s in enumerate(scores[k:],1) if s==threshold),0)
            game=log['task']
            head=dict(rid=rid,task=game,game=game,unit=game+'/'+str(log['seed']),d=p,k=k,cap=100,
                      split=0,short=len(es)<20)
            yield sample(head,frames,i,n,p,trend,hit,scores[-1]==threshold)
    assert not slots


class Cuts(design.Matrix):
    def __init__(self,p):
        self.p=p
        self.public=p in 'OSX'
        super().__init__(public_rows(p) if self.public else local_rows(p))
        self.code=self.y['code'].astype(int)
        self.truth=READ[self.code]
        self.left=self.meta['cap']-self.meta['k']
        self.mask=np.stack([allowed(p,int(b),bool(f),bool(o)) for b,f,o in
                            zip(self.left,self.meta['floor'],self.meta['one'])])
        assert self.mask[np.arange(len(self.code)),self.code].all()
        self.unit=np.unique(self.meta['unit'],return_inverse=True)[1]
        self.budget=np.select([self.left<=3,self.left<=10,self.left<=20],[0,1,2],default=3)
        self.first=np.zeros(len(self.code),bool)
        self.first[np.unique(self.run,return_index=True)[1]]=True
        self.change=self.x['M2'].sum(1)>0
        self.labels=dict(first=self.first,step10=self.meta['k']==10,left10=self.left==10,change=self.change)
        if self.public:
            x,y=plan(p)
            self.plans={'seed':np.array([x[u] for u in self.meta['unit']]),
                        'game':np.array([y[t] for t in self.meta['game']])}
            assert np.all(self.first==self.labels['step10'])
        else:
            self.plans={'fresh':self.meta['split']}

    def splits(self,mode):
        key=self.plans[mode]
        for j in range(5 if self.public else 1):
            if self.public:
                test=key==j
                audit=key==(j+1)%5
                cal=key==(j+2)%5
                selector=[~(test|audit|cal),cal,audit,test]
            else:
                selector=[key==0,key==1,key==2,key>=3]
            ids=[np.flatnonzero(x) for x in selector]
            assert min(map(len,ids))>0 and sum(map(len,ids))==len(key)
            for group in [self.run,self.unit,self.cluster if mode=='game' else self.unit]:
                assert sum(len(np.unique(group[ix])) for ix in ids)==len(np.unique(group))
            yield j,ids

    def views(self,ids):
        yield 'all',ids
        for name,z in self.labels.items():
            yield name,ids[z[ids]]
        for j,key in enumerate(('early','middle','late')):
            yield key,ids[self.phases[ids]==j]
        for j,key in enumerate(('1-3','4-10','11-20','21+')):
            yield key,ids[self.budget[ids]==j]
        rate=self.x['progress'][ids,2]
        for key,x in [('empty',rate<=0),('partial',(rate>0)&(rate<.5)),('advanced',rate>=.5)]:
            yield key,ids[x]
        if self.public:
            for key,val in [('short10',True),('long10',False)]:
                yield key,ids[(self.meta['short'][ids]==val)&self.first[ids]]
        if self.p=='A':
            for b in [60,100]:
                for key,x in [('step10',self.labels['step10']),('left10',self.labels['left10'])]:
                    yield str(b)+'_'+key,ids[x[ids]&(self.meta['cap'][ids]==b)]
