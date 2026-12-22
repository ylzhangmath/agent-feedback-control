"""Exact finite reachability and refinement for one clause with effective-change notifications."""
from workspace import *
from collections import defaultdict,deque,Counter
from itertools import product
def initial(n):
    return (0,-1,-1,1,-1,0,(-1,)*n)
def transition(s,e):
    g,w,owner,seen,prev,h,c=s
    actor,b=e
    if actor==-1:
        if b==g:return s,None
        return (b,w,owner,seen|1<<b,g,1,(-1,)*len(c)),None
    old=int(b!=g and bool(seen&(1<<b)))
    d0=int(h==2 and w==b and b!=g)
    d=int(old and c[actor]==b)
    nc=list(c);nc[actor]=b if old else -1
    return (g,b,actor,seen,prev,2 if h else 0,tuple(nc)),(d0,d0*old,d,int(d and prev==b))
def graph(m,n):
    alphabet=list(product(range(-1,n),range(m)))
    states=[initial(n)];ids={states[0]:0};paths=[[]];dest=[];outputs=[]
    for i,s in enumerate(states):
        d=[];o=[]
        for e in alphabet:
            t,y=transition(s,e)
            if t not in ids:
                ids[t]=len(ids);states.append(t);paths.append(paths[i]+[e])
            d.append(ids[t]);o.append(y)
        dest.append(d);outputs.append(o)
    return states,alphabet,dest,outputs,paths
def encode(keys):
    a={};return [a.setdefault(k,len(a)) for k in keys]
def refine(vis,dest,out):
    # Current public state has no memory charge. Its next value is determined by that state and the event.
    q=encode(vis)
    assert all(len({tuple(q[k] for k in dest[i]) for i in here})==1 for here in groups(q).values())
    current=encode(zip(q,out));last=current;depth=1
    while True:
        new=encode((last[i],tuple(last[d] for d in dest[i])) for i in range(len(last)))
        if new==last:return current,last,depth
        last=new;depth+=1
def groups(vis):
    g=defaultdict(list)
    for i,k in enumerate(vis):g[k].append(i)
    return g
def classes(obs,hidden):
    z=defaultdict(set)
    for k,h in zip(obs,hidden):z[k].add(h)
    return max(len(v) for v in z.values())
def example(states,alphabet,outputs,paths,keys,v):
    bank={};best=None
    for i,s in enumerate(states):
        for j,e in enumerate(alphabet):
            if e[0]<0:continue
            x=(keys[i],j);y=outputs[i][j][v];k=bank.setdefault((x,y),i)
            if (x,1-y) in bank:
                u=bank[x,1-y];cost=len(paths[k])+len(paths[u])
                if best is None or cost<best[0]:best=cost,u,k,e
    if best:
        _,a,b,e=best
        return dict(a=paths[a],b=paths[b],event=e,sa=states[a],sb=states[b],ya=transition(states[a],e)[1][v],yb=transition(states[b],e)[1][v])
def run():
    rows=[];coll=[];examples=[];codes=[]
    for m,n in product((2,3,4),(1,2)):
        S,A,F,Y,paths=graph(m,n)
        for interface in ('GW','GW+author','GW+history_set','GW+author+history_set','G_only'):
            def public(s):
                g,w,a,mask,pre,h,c=s
                return g,(-2 if interface=='G_only' else w),a if 'author' in interface else -2,mask if 'history_set' in interface else -2
            vis=list(map(public,S))
            for j,label in enumerate(('D0','team','D','previous')):
                out=[tuple(y[j] for y in ys if y!=None) for ys in Y]
                now,later,depth=refine(vis,F,out)
                need=classes(vis,later)
                rows.append(dict(modes=m,writers=n,interface=interface,query=label,states=len(S),
                     visible=len(set(vis)),classes=len(set(later)),now=classes(vis,now),recursive=need,
                     bits=(need-1).bit_length(),depth=depth))
                if label=='D':
                    # Distinct C's have a one-write witness; distinct historical sets have a two-write witness.
                    pairs=encode((board,s[3],s[6]) for board,s in zip(vis,S))
                    assert pairs==later
                    if interface=='GW':
                        # Index within each publicly observable block realizes the lower bound.
                        local=defaultdict(dict)
                        for i,(board,k) in enumerate(zip(vis,pairs)):
                            num=local[board].setdefault(k,len(local[board]))
                            codes.append(dict(m=m,n=n,g=S[i][0],w=S[i][1],mask=S[i][3],pending=S[i][6],code=num))
                        assert max(map(len,local.values()))==need
                if interface!='GW':continue
                for trial,keys in {
                   'H3':[(s[0],s[1],s[5]) for s in S],
                   'H3+set':[(s[0],s[1],s[5],s[3]) for s in S],
                   'H3+author':[(s[0],s[1],s[5],s[2]) for s in S],
                   'H3+author+set':[(s[0],s[1],s[5],s[2],s[3]) for s in S],
                   'H3+prior':[(s[0],s[1],s[5],s[4]) for s in S],
                   'C':[(s[0],s[1],s[6]) for s in S],
                   'set+C':[(s[0],s[1],s[3],s[6]) for s in S],
                   'prior+C':[(s[0],s[1],s[4],s[6]) for s in S]}.items():
                    one=classes(keys,now);two=classes(keys,later)
                    coll.append(dict(m=m,n=n,query=label,fields=trial,one=one,continuing=two))
                    if one>1 and trial in ('H3','H3+set','H3+author+set','set+C','H3+prior'):
                        pair=example(S,A,Y,paths,keys,j);assert pair and pair['ya']!=pair['yb']
                        examples.append(dict(m=m,n=n,query=label,fields=trial,**pair))
    write(OUT/'minimum.csv',rows);write(OUT/'collisions.csv',coll)
    save(DATA/'witnesses.jsonl',examples)
    save(DATA/'codebook.jsonl',{dump(z):z for z in codes}.values())
    print('Exact minima (m,n,query,now,rec)',[(a['modes'],a['writers'],a['query'],a['now'],a['recursive']) for a in rows if a['interface']=='GW'])
if __name__=='__main__':run()
