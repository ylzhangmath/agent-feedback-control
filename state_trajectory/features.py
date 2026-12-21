"""Prefix-only features. Labels are constructed separately from the scored states."""
from extract import DATA,FILES,stream
from work import *
from collections import Counter
import numpy as np
from itertools import chain
from math import log1p,asinh
def hot(x,n):return [int(k==x) for k in range(n)]
def history(ev):
    ids,obs,typ,bad,v=zip(*(x[:5] for x in ev))
    n=len(v)
    # Changes inside the window, without introducing an artificial initial score.
    up=sum(y>x for x,y in zip(v,v[1:]))
    down=sum(y<x for x,y in zip(v,v[1:]))
    age=next((j for j,x in enumerate(v[-2::-1],1) if x!=v[-1]),n)
    g=[up/n,down/n,asinh(v[-1]-v[0]),age/n,int(up>0)]
    if len(ev[0])==6:g.extend([(ev[-1][5]-ev[0][5])/n,sum(b[5]<a[5] for a,b in zip(ev,ev[1:]))/n])
    r=[1-len(set(a))/n for a in (ids,obs)]
    r+=[sum(a==b for a,b in zip(x,x[1:]))/n for x in (ids,obs)]
    r+=[max(Counter(ids).values())/n,sum(a==b for a,b in zip(ids,ids[2:]))/n]
    f=[sum(bad)/n,sum(bad[-3:])/3,int(all(bad)),sum(x*y for x,y in zip(bad,bad[1:]))/n]
    p=[typ.count(j)/n for j in range(5)]+[sum(a!=b for a,b in zip(typ,typ[1:]))/n]
    return g,r,f,p
def update(prev,e):
    a,o,typ,bad,v=e[:5]
    if prev is None:return (a,o,typ,v,[0,0,0,0,bad,0])
    x,y,z,old,q=prev
    inp=[int(v>old),int(v<old),int(x==a),int(y==o),bad,int(z!=typ)]
    return a,o,typ,v,[.8*u+.2*i for u,i in zip(q,inp)]
def compact(ev):
    m=None
    for x in ev:m=update(m,x)
    return m[-1]
def duration(previous,value):
    """Saturating online run length. Reproduces G's fourth coordinate times ten."""
    if previous is None or previous[0]!=value:return value,1
    return value,min(10,previous[1]+1)
def snap(row,t):
    # Only the current event, initial conditions and observable board are read.
    now=row['events'][t-1];a,o,typ,bad,v=now[:5]
    b=row['cap']-t
    basic=[t/100,b/100,int(b==10),math.log(t),int(t<=20)]
    common=hot(typ,6)+[bad]
    score=[asinh(v),int(v>0),int(v<0),int(v==0)]
    if 'snaps' in row:
        phase,cur,fine=row['snaps'][t//10-1]
        basic+=[int(phase==x) for x in ['repair','integrate']]
        # Strip all completion counts for a deliberately weaker reference.
        return phase,basic,[now[5],cur[0]],common+cur,score,fine
    phase=('reject' if bad else 'explore' if typ<=1 else 'act' if typ<=3 else 'other')
    al,ol,am,om=now[5:]
    goal,ng=row['init']
    basic+=[row['react']]+[int(phase==x) for x in ('reject','explore','act')]
    core=common+[log1p(al),log1p(ol),log1p(goal),log1p(ng),log1p(am),log1p(om),
                 int(al>80),int(ol<=25),int(am>0),int(om>0)]
    fine=[float(x>j) for x in (al,ol) for j in (8,16,32,64,128,256)]
    fine+=[float(bad*(typ==j)) for j in range(6)]+[int(v>=j) for j in (1,2,3,5,10,20,50)]
    return phase,basic,[log1p(al),log1p(ol)],core,score,fine
def endpoint(row,t,k=10):
    n=len(row['events'])
    assert t<n and row['cap']>=t+k
    j=min(t+k,n)
    if 'marks' in row:
        a,b=[set(row['marks'][v-1]) for v in (t,j)]
        new=bool(b>a)
        return int(row['passed'] if j==n else new),int(new),int(j==n),int(bool(a-b))
    x,y=row['events'][t-1][4],row['events'][j-1][4]
    return int(y>x),int(y>x),int(n<t+k),int(y<x)
def prefix(row,t,mem):
    phase,basic,activity,core,score,fine=snap(row,t)
    ev=row['events'][:t]
    assert len(ev)==t
    last=ev[-10:]
    short=history(last[-3:])
    g,r,f,p=history(last)
    # Shuffle interior history only, preserving the current endpoint.
    rr=rng('control7',row['rid'],t)
    mixed=last[:-1]
    rr.shuffle(mixed)
    perm=history(mixed+last[-1:])
    def concat(seq):return list(chain.from_iterable(seq))
    return phase,{'B':basic,'A':activity,'C':core,'V':score,'X':fine,
                  'G':g,'R':r,'F':f,'P':p,'M':mem[-1],'H':concat(history(ev)),
                  'T':concat(short),'U':concat(perm),'N':[rr.random() for i in range(len(concat((g,r,f,p))))],
                  'Q':[r[0],r[1]],'D':[g[0],g[1],r[0],r[1],f[0],p[-1]]}
def build(group):
    local=group in ('executions','pilot')
    streams=[group] if local else list(FILES)
    data={};types=Counter()
    for name in streams:
        for row in stream(name):
            mem=None
            if len(row['events'])<=10:continue
            for t,e in enumerate(row['events'],1):
                mem=update(mem,e)
                if t%10 or t==len(row['events']) or t+10>row['cap']:continue
                phase,blocks=prefix(row,t,mem)
                y,new,end,lost=endpoint(row,t)
                types[row['k']]+=1
                fields=dict(kind=row['k'],task=row['task'],rid=row['rid'],agent=row['agent'],
                            phase=phase,step=t,budget=row['cap'],y=y,new=new,end=end,lost=lost,neg=int(e[4]<0))
                for k,val in fields.items():data.setdefault(k,[]).append(val)
                for k,val in blocks.items():
                    if k not in data:data[k]=[]
                    data[k].append(np.asarray(val,dtype='f'))
        print(name,types,flush=True)
    arrays={k:np.asarray(a) for k,a in data.items()}
    np.savez_compressed(DATA/(group+'.npz'),**arrays)
if __name__=='__main__':
    import sys
    for n in sys.argv[1:]:build(n)
