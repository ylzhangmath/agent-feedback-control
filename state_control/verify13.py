"""Independent small-instance optimization over tuples, plus full outcome and visibility checks."""
from control import *
from check12 import alternative
from functools import lru_cache

def dense(p,t):
    """Construct costs by applying commands and checking the simulator, without using masks."""
    K=p.K;op,j=p.op,p.j
    arms=[Command(v,g) for v in (-1,0,1,2,3) for g in [(),*sorted(set(x.goal for x in p.states))]]
    fees=[(3 if a.goal else 0)+((1 if op=='prepare' else 2) if a.value>=0 else 0) for a in arms]
    valid=[];values=[];replies=[]
    for i,st in enumerate(p.states):
        legal=set()
        for a,c in zip(arms,fees):
            ok,local,n=assess(t,st,op,j,a)
            if ok and local:legal.add(a)
            assert bool(p.accept.get(a,0)&(1<<i))==bool(ok and local)
        valid.append(legal)
        best=min(fees[a] for a in range(len(arms)) if arms[a] in legal)
        assert best==p.fee(p.best[i]) and p.best[i] in legal
        values.append(best)
        z=play(K.inp,K.values[i])
        replies.append(K.values[i]+(st.goal,st.plan,z.product))
    @lru_cache(None)
    def solve(ids):
        # Independent optima, in order: worst, uniform sum, no redundancy worst, no redundancy uniform,
        # allowable excess one and two, diagnosis+control, diagnosis+no redundancy.
        n=len(ids)
        maxima=max(values[i] for i in ids)
        total=sum(values[i] for i in ids)
        ans=[5+maxima,5*n+total,5+maxima,5*n+total,5+maxima,5+maxima,5+maxima,5+maxima]
        shared=set.intersection(*(valid[i] for i in ids))
        known=len({K.y[i] for i in ids})==1
        for a in shared:
            c=fees[arms.index(a)]
            waste=c-min(values[i] for i in ids)
            for q,ok in enumerate([True,True,waste==0,waste==0,waste<=1,waste<=2,known,known and waste==0]):
                if ok:ans[q]=min(ans[q],c*n if q in (1,3) else c)
        if n>1:
            for col,name in enumerate(K.names):
                groups=defaultdict(list)
                for i in ids:groups[replies[i][col]].append(i)
                if len(groups)==1:continue
                child=[solve(tuple(x)) for x in groups.values()]
                fee=TARIFF[name[0]]
                for q in range(len(ans)):
                    c=n*fee+sum(z[q] for z in child) if q in (1,3) else fee+max(z[q] for z in child)
                    ans[q]=min(ans[q],c)
        return tuple(ans)
    ref=solve(tuple(range(K.n)))
    trees=[Tree(p,x,m) for x,m in [(99,'worst'),(99,'mean'),(0,'worst'),(0,'mean'),(1,'worst'),(2,'worst'),(99,'joint'),(0,'joint')]]
    assert ref==tuple(tree.solve(K.root)[0] for tree in trees)
    for tr in trees:
        def replay(s,paid):
            v,a=tr.solve(s)
            if isinstance(a,Command):
                for i in members(s):
                    assert a in valid[i] and p.fee(a)-values[i]<=tr.slack
                if tr.mode=='joint':assert len({K.y[i] for i in members(s)})==1
                return [(paid+p.fee(a))]*s.bit_count()
            subsets=K.split(s,a) if a<tr.all else [1<<i for i in members(s)]
            return [x for b in subsets for x in replay(b,paid+tr.price[a])]
        costs=replay(K.root,0)
        assert len(costs)==K.n and max(costs)==tr.bounds(K.root)
        assert (sum(costs) if tr.expected else max(costs))==tr.solve(K.root)[0]

def verify():
    rows=table('points')
    pol=table('policies')
    by={(r['key'],int(r['k']),r['method']):r for r in pol}
    assert len(by)==len(pol) and len(rows)==1728
    witnesses=list(loadlines(DATA/'witnesses.jsonl'))
    counts=Counter();n=0;proofs=0
    for t,es in logs():
        for k,((start,full),ps) in enumerate(zip(checkpoints(t,es),flight(t,es,'mixed')),1):
            inp=visible(start,t['permit'],k,ps)
            fake=tuple(x._replace(body=x.h.options()[(x.h.options().index(x.body)+1)%len(x.h.options())]) if x.delivery>k else x for x in ps)
            assert visible(start,t['permit'],k,fake)==inp
            x=rows[IDS[t['key']]*36+k-1]
            assert (x['key'],int(x['k']))==(t['key'],k)
            assert (x['safe']=='1')==(x['distinct_goals']=='1')
            assert (x['exact']=='1')==(x['n_commands']=='1')
            for m in ('safe','mean','exact','mean_exact','plus1','plus2','joint','first','joint_exact','first_exact','bulk'):
                r=by[t['key'],k,m]
                assert r['ok']=='1' and int(r['total'])<=int(r['guarantee'])
                fees=sum(5 if y=='all' else TARIFF[y[0]] for y in r['path'].split('|') if y)
                assert int(r['q'])==fees
                assert int(r['intervention'])==int(x['oracle_fee'])+int(r['excess'])
                if 'exact' in m:assert r['command']==x['oracle']
            exs=[w for w in witnesses if w['key']==t['key'] and w['k']==k]
            ng=len([h for h,b in inp.rows if b==None])
            test=ng and counts[ng]<10 and x['exact']=='0'
            if not test and not exs:continue
            p=Problem(inp)
            for w in exs:
                a,b=w['candidates']
                for v in [a,b]:
                    i=p.K.keys[tuple(v['fill'])]
                    assert v['diagnosis']==symbols(p.K.y[i])
                    assert set(v['allowed'])=={c.text() for f,c,m in p.options(w['slack']) if m>>i&1}
                if w['kind']=='uncertain_common':
                    assert a['diagnosis']!=b['diagnosis'] and x['exact']=='1'
                else:assert not (set(a['allowed'])&set(b['allowed']))
                proofs+=1
            if test:
                counts[ng]+=1
                dense(p,t)
                for v in p.K.values:alternative(t,es,inp,p.K.gaps,v);n+=1
    assert proofs==3 and sorted(counts.values())==[10]*5
    f=table('followup');assert len(f)==4032
    assert all(v==864 for v in json.loads((OUT/'replay.json').read_text())['keep_matches'].values())
    for r in f:
        if r['h']!='0':continue
        key=r['key'];k=int(r['k'])
        for m in ('safe','mean','exact','plus1','plus2','joint','first','bulk','keep'):
            x=by[key,k,m]
            if x['arm']==r['arm']:
                assert x['passed']==r['passed'] and x['valid']==r['legal'] and x['ok']==r['local']
    print('reference replay',n,'worlds; eight independent optimum checks each on',dict(counts))
    print('checked',len(rows),'points',len(pol),'policies',proofs,'witnesses and',len(f),'branch records')
if __name__=='__main__':verify()
