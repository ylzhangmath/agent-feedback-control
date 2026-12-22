"""Audit nonanticipation, independent full-log labels, brute-force tree costs and decision rules."""
from policy import *
from functools import lru_cache
from copy import deepcopy
def substitute(es,k,hs,values):
    seq=deepcopy(es[:k])
    for h,v in zip(hs,values):
        e=seq[h.k-1]
        if h.typ=='U':e['edit'][3]=v
        if h.typ=='P':e['winner']=v
        if h.typ in ('A','B'):e['action' if h.typ=='A' else 'peer'][2]=v
    return seq
def alternative(t,es,obs,hs,values):
    data=substitute(es,obs.k,hs,values)
    result=play(obs,values)
    label,g,prod=truth(t,data)
    assert (label,g,prod)==(result.y,result.goal,result.product[0])
def brute(K):
    # Separate set-of-tuples Bellman implementation, without the main solver's bit masks, splits or pruning.
    replies=[]
    for v in K.values:
        p=play(K.inp,v)
        replies.append(v+(p.goal,p.plan,p.product))
    fees=[TARIFF[h.typ] for h in K.gaps]+[3,3,3]
    @lru_cache(None)
    def full(ids):
        if len(set(K.y[i] for i in ids))==1:return 0,0
        w,m=5,5*len(ids)
        for col,c in enumerate(fees):
            groups=defaultdict(list)
            for i in ids:groups[replies[i][col]].append(i)
            if len(groups)==1:continue
            subtree=[full(tuple(group)) for group in groups.values()]
            w=min(w,c+max(x[0] for x in subtree))
            m=min(m,c*len(ids)+sum(x[1] for x in subtree))
        return w,m
    return full(tuple(range(K.n)))
def exhaustive(K,s,api):
    # Price is charged before revealing a reply. Explore all worlds, including unlikely ones.
    w=s.opt(K.root)[0];total=s.opt(K.root,True)[1]
    assert (w,total)==brute(K)
    temp=api.idx,api.payload;test=0;limits=[0]*6;peak=0
    for i,v in enumerate(K.values):
        p=play(K.inp,v);api.idx=i;api.payload=v+(p.goal,p.plan,p.product)
        for method in ('worst','mean'):
            cost,path,y,_=s.execute(api,method)
            assert y==K.y[i]
            if method=='worst':peak=max(peak,cost)
            else:test+=cost
        for b in range(6):
            c,path,y,_=s.execute(api,'budget',b);assert c<=b and all(v in (-1,u) for v,u in zip(y,K.y[i]))
            limits[b]+=int(y==K.y[i])
    api.idx,api.payload=temp
    assert peak==w and test==total
    assert limits==[s.limited(K.root,b)[0] for b in range(6)]
def check():
    verify()
    samples=Counter();n=0;pairs=0;stress=0;delay=0;silent=0
    rows={(a['profile'],a['key'],int(a['k'])):a for a in read('trace')}
    assert len(rows)==1728*6
    witnesses={(a['profile'],a['axis']):a for a in loadlines(DATA/'witnesses.jsonl')}
    blind=defaultdict(list)
    for a in loadlines(DATA/'blind_examples.jsonl'):blind[a['key'],a['k']].append(a)
    for t,es in logs():
        for profile in PROFILES:
            for k,((start,full),ps) in enumerate(zip(checkpoints(t,es),flight(t,es,profile)),1):
                z=rows[profile,t['key'],k];n+=1
                assert symbols(full.y)==z['truth']
                assert all(v in (letter,'?') for v,letter in zip(z['direct'],z['truth']))
                if profile=='delay':
                    assert play(visible(start,t['permit'],k,ps,3)).y==full.y;delay+=1
                if profile=='ordered':
                    for ex in blind[t['key'],k]:
                        for field,key in [('full','a'),('alternative','b')]:
                            def decode(h):
                                def freeze(obj):return tuple(map(freeze,obj)) if isinstance(obj,list) else obj
                                return Header(*freeze(h))
                            val=Input(start,t['permit'],k,tuple((decode(h),b) for h,b in ex[field]))
                            assert play(val).y==tuple(ex[key])
                        assert ex['a']!=ex['b'];silent+=1
                if not int(z['unseen']):continue
                obs=visible(start,t['permit'],k,ps)
                for j,axis in enumerate(AXES):
                    ex=witnesses.get((profile,axis))
                    if ex and (ex['key'],ex['k'])==(t['key'],k):
                        assert dump(obs.rows)==dump(ex['visible'])
                        for i,v in enumerate(ex['values']):
                            alternative(t,es,obs,[h for h,b in obs.rows if b==None],v)
                            assert list(play(obs,v).y)==ex['outputs'][i]
                        assert ex['outputs'][0][j]!=ex['outputs'][1][j];pairs+=1
                if profile!='mixed':continue
                # Replace every unobserved body. The visible interface and decision input must stay identical.
                fake=tuple(q._replace(body=q.h.options()[(q.h.options().index(q.body)+1)%len(q.h.options())]) if q.delivery>k else q for q in ps)
                assert visible(start,t['permit'],k,fake)==obs
                g=int(z['unseen'])
                if '?' not in z['direct'] or samples[g]>=10:continue
                K=Knowledge(obs);s=Solver(K);api=Archive(K,ps,full)
                exhaustive(K,s,api);samples[g]+=1
                for v in K.values:
                    alternative(t,es,obs,K.gaps,v);stress+=1
    assert pairs==12 and silent==16 and len(samples)==5
    for r in read('budget_paths'):
        assert int(r['spent'])<=int(r['budget'])
        assert all(u=='?' or u==v for u,v in zip(r['after'],r['truth']))
        if r['method']=='budget' and r['robust']=='1':assert r['after']==r['truth']
    for r in read('payments'):
        assert int(r['worst_spent'])<=int(r['worst'])<=int(r['static'])
    print('audited',n,'views,',delay,'pure-delay deadlines,',pairs,'pairs,',silent,'blind examples')
    print('brute-force cost trees by number of gaps',dict(samples),'worlds',stress)
if __name__=='__main__':check()
