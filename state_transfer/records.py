"""Prefix projection, operating targets and leak barriers. No raw text is evaluated."""
import hashlib,sys
from pathlib import Path
from collections import defaultdict
import numpy as np

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'results'
REPO=ROOT.parent
sys.path.insert(0,str(REPO/'state_warning'))
import source22 as new
from source22 import m,r,prev,prior,streams
from scores import ap,packed,fmt,div,emit,support
import cuts

TARGETS=['G10','T','stall','regress']
WIDTH=dict(time=3,simple=5,now=7,clock=10,history=15,adapter=20)
VIEWS=['operation','observe','other']
KINDS=[
 ('phase','Boil ChangeTheState Melt Freeze'),('mix','Chemistry'),('find','Find'),
 ('grow','Grow'),('stages','Identify'),('plane','Inclined'),('age','Lifespan'),
 ('melting','Measure'),('genetics','Mendelian'),('power','Power'),('conduct','Test'),
 ('thermometer','Use')]


def sha(v):
    return hashlib.sha256(('R23/'+str(v)).encode()).hexdigest()


def family(name):
    if name.startswith('TWX'):
        return 'Simon' if 'Simon' in name else name
    k,=[k for k,words in KINDS if name.removeprefix('ScienceWorld').startswith(tuple(words.split()))]
    return k


def signatures(path):
    out=['='+sha(path)]
    n=len(path)
    if n>=8:
        for i in range(4):
            out.append(str(i)+'/'+str(n)+'/'+sha(path[:n*i//4]+path[n*(i+1)//4:]))
    return out


def public(p):
    logs=cuts.catalog(p)
    agents=set()
    seeds=defaultdict(set)
    for z in logs():
        agents.add(z['agent'])
        seeds[z['task']].add(str(z['seed']))
    held={v for v in agents if 'qwen' in v.lower()}
    ordinary=set(sorted(agents-held,key=sha)[:6])
    assert len(held)==12
    test_seeds={g:set(sorted(seeds[g],key=lambda v:sha(g+'/'+v))[::3]) for g in seeds}
    for z in logs():
        e=z['events']
        agent=z['agent']
        game=z['task']
        seed=str(z['seed'])
        test=seed in test_seeds[game]
        if len(e)<2 or (agent not in ordinary and not (test and agent in held)):
            continue
        code=2 if agent in held else int(test)
        # This path fingerprint is for the split audit only.
        meta=[p,z['rid'],game+'/'+seed,family(game),game,agent,code,z['react']]
        series=[(v[4],(v[0],v[1]),0 if v[2] in (2,3) else 1 if v[2] in (0,1) else 2,
                 [v[2],v[3],z['react'],v[5],v[6]]) for v in e]
        yield meta,signatures(e),100,100,series


def local_series(run):
    p,d,rid,cap,g,needs,q,batch,_=run
    s=m.initial(g,needs,cap,q)
    series=[]
    for e,passed in batch:
        z=m.step(s,e)
        assert set(z['M1'])==passed
        kind=0 if z['op'] in ('write','set','reopen') else 1 if z['op'] in ('consult','inspect') else 2
        ext=[len(z['D15']),z['M5']==0,z['M3']=='prep',sum(map(len,z['M2'][0])),sum(map(len,z['M2'][1]))]
        series.append((set(z['M1']),tuple(e['action'][:2]),kind,ext))
    return series


def local(p):
    for code,batch in [(0,prev.heldout(p)+prior.replay(p)),(1,new.replay(p))]:
        for run in batch:
            _,game,rid,cap,_,needs,*_=run
            s=local_series(run)
            sig=signatures([(sorted(v),act) for v,act,_,_ in s])
            yield [p,rid,rid,game,game,'Qwen3-0.6B',code,0],sig,cap,len(needs),s


def prefix(series,n,cap):
    local=isinstance(series[0][0],set)
    prev=set() if local else 0
    peak=gap=0
    past=[]
    for i,(v,act,kind,extra) in enumerate(series,1):
        f=(len(v) if local else v)/n
        gain=(len(v-prev) if local else max(v-prev,0))/n
        loss=(len(prev-v) if local else max(prev-v,0))/n
        same=int(any(act==x[0] for x in past[-3:]))
        peak=max(peak,f)
        gap=0 if gain>0 or f>=1 else gap+1
        hist=list(map(sum,zip(*(x[1] for x in past)))) if past else [0]*5
        yield [cap-i,i/cap,cap,f,f*f,gain,loss,gap,peak-f,same,*hist,*extra]
        prev=v
        past=(past+[(act,[gain,loss,int(kind==0),int(kind==1),same])])[-10:]


def targets(series,n):
    # Recompute events over reference endpoints independent of online feature construction.
    s=[t[0] for t in series]
    local=isinstance(s[0],set)
    prev=[set() if local else 0]+s[:-1]
    full=np.array([(len(v) if local else v)>=n for v in s])
    reg=np.array([bool(a-b) if local else b<a for a,b in zip(prev,s)])
    grew=np.array([bool(b-a) if local else b>a for a,b in zip(prev,s)])
    stalled=np.convolve((grew|full).astype(int),np.ones(8,int))[:len(s)]==0
    stalled[:7]=False
    hit=stalled&~np.r_[False,stalled[:-1]]
    end=s[10:]+[s[-1]]*min(len(s),10)
    labels=np.full((len(s),4),-1,np.int8)
    labels[:,0]=np.where(full,-1,[int(v<w) for v,w in zip(s,end)])
    if len(s)>10:
        labels[9,1]=int(full[-1])
    for j,events in [(2,hit),(3,reg)]:
        idx=np.flatnonzero(events)
        step=np.arange(len(s))
        delta=np.r_[idx,len(s)+7][np.searchsorted(idx,step,side='right')]-step
        labels[:,j]=np.where(delta<=6,delta,0)
    labels[stalled,2]=-1
    labels[-1]=-1
    return labels,(hit.sum(),reg.sum())


def pool(parts,tables):
    # Exclude any developer run overlapping an evaluation episode, including across mechanisms.
    source=lambda p: local(p) if p in 'ABC' else public(p)
    paths=set()
    test_units=set()
    for p in parts:
        for meta,sig,*_ in source(p):
            if meta[6]>0:
                test_units.add((p,meta[2]))
                paths.update(sig)
    for p in parts:
        cases=[]
        for meta,sig,cap,n,s in source(p):
            role=meta[6]
            reason='kept'
            if role==0:
                assert (p,meta[2]) not in test_units
                assert 'qwen' not in meta[5].lower() or p in 'ABC'
                if paths.intersection(sig):
                    reason='exact' if sig[0] in paths else 'near'
            tables['manifest'].append(dict(zip('part rid unit family name agent role react'.split(),meta),
                   length=len(s),fingerprint=sig[0][1:],status=reason))
            if reason=='kept':
                labels,counts=targets(s,n)
                x=np.asarray(list(prefix(s,n,cap)),np.float32)
                assert np.array_equal(x[:-1,7]>=8,labels[:-1,2]==-1)
                cases.append((meta,x,labels,counts,[v[2] for v in s]))
        yield p,Matrix(cases)


class Matrix:
    def __init__(self,cases):
        meta,x,y,events,kind=zip(*cases)
        self.x=np.concatenate(x)
        self.y=np.concatenate(y)
        self.kind=np.concatenate(kind)
        self.meta={k:np.array(v) for k,v in zip('part rid unit family name agent role react'.split(),zip(*meta))}
        self.events=np.array(events)
        self.sizes=np.array(list(map(len,y)))
        self.run=np.repeat(np.arange(len(y)),self.sizes)
        self.k=np.arange(len(self.run))-np.repeat(np.cumsum(self.sizes)-self.sizes,self.sizes)+1
        assert len(set(self.meta['rid']))==len(y)
        families=sorted(set(self.meta['family']),key=sha)
        self.fold=np.array([families.index(k)%4 for k in self.meta['family']])
        self.public=self.meta['part'][0] in 'SX'
        assert set(self.meta['role'])==({0,1,2} if self.public else {0,1})

    def rows(self,which,j):
        return np.flatnonzero(which[self.run]&(self.y[:,j]>=0))
