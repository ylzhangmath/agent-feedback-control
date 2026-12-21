"""Labels via retrospective prefix scan, estimates via a separate incremental monitor.
GPDOR are separate queries; None means not applicable; -1 denotes abstention.
"""
from arena import *
from collections import defaultdict,Counter
AXES='GPDOR'
NAMES={'X':'current','6':'tail6','12':'tail12','GP':'active','GPQK':'active+proof',
       'GPQK6':'proof+tail6','GPQK12':'proof+tail12','GPQKL':'proof+oldplan',
       'GPQKH':'proof+history','GPQKLH':'recursive','GQLKAH':'preplan+approval'}
def ok(bits,plan,permit):
    return tuple(bits)==plan[0] and (plan[1]==0 or permit==1)
def estimate(bits,lane,w,cert):
    return sum(1+int(not lane and (i,b) not in cert) for i,b in enumerate(bits) if w[i]!=b)
def fresh(t):
    return [list(t['bits']),(tuple(t['bits']),0),[-1]*8,set(),[0]*8]
def update(state,e,permit,k,need=True):
    g,old,w,cert,h=state
    if e['user'] and e['user'][2]:
        i,x,_=e['user']
        if g[i]!=x:g[i]=x;h[i]=1
    offer=e['offer']
    plan=(tuple(offer[0]),offer[1]) if offer and offer[2] else old
    state[1]=plan
    op,j,b,lane=e['action']
    z=None
    if need:
        z=dict(g=tuple(g),p=plan,l=old,k=tuple(sorted(cert)),q=permit,h=tuple(h),a=int(bool(offer and offer[2])),
               w=tuple(w),left=T-k+1,e=e)
    if op=='write':
        w[j]=b
        if h[j]:h[j]=2
    if op=='prepare':cert.add((j,b))
    return z
def read(z,mode='GPQKLH',partial=False):
    op,j,b,lane=z['e']['action'];off=z['e']['offer']
    g=z['g'];p=z['p'];w=z['w'];prior=z['l'];cert=z['k'] if 'K' in mode else ()
    permit=z['q'] if 'Q' in mode else 0
    if 'P' not in mode and 'A' in mode:
        p=(tuple(off[0]),off[1]) if z['a'] else prior
    G=P=D=R=None
    if op=='write':
        G=int(b==g[j] and w[j]!=b)
        P=int(b==p[0][j] and lane==p[1] and (lane or (j,b) in cert))
        D=int(g[j]!=b and w[j]==b and 'H' in mode and z['h'][j]==2)
        if partial:
            if 'K' not in mode and b==p[0][j] and lane==p[1]==0:P=-1
            if 'H' not in mode and g[j]!=b and w[j]==b:D=-1
    O=int(not ok(g,p,permit))
    if partial and 'Q' not in mode and p[1] and g==p[0]:O=-1
    if off:
        cand=(tuple(off[0]),off[1])
        can=estimate(g,cand[1],w,cert)
        if 'L' in mode:
            R=int(p==cand and ok(g,cand,permit) and can<=z['left'] and
               (not ok(g,prior,permit) or can<estimate(g,prior[1],w,cert)))
        else:
            # No reliable predecessor: abstain unless the current offer can already be rejected.
            R=0
            if partial and p==cand and O!=1:
                fastest=can if 'K' in mode else sum(x!=y for x,y in zip(g,w))
                if fastest<=z['left']:R=-1
    return G,P,D,O,R
def reference(t,events):
    # Independent log interpretation. Never consume labels from a monitoring tool.
    changed=defaultdict(list);writes=defaultdict(list);tickets=set()
    plans=[(tuple(t['bits']),0)]
    for i,v in enumerate(events):
        u=v['user'];a=v['offer']
        if u and u[2]:
            j,b,_=u
            before=changed[j][-1][1] if changed[j] else t['bits'][j]
            if b!=before:changed[j].append((i,b))
        if i==len(events)-1:break
        if a and a[2]:plans.append((tuple(a[0]),a[1]))
        op,j,b,_=v['action']
        if op=='write':writes[j].append((i,b))
        if op=='prepare':tickets.add((j,b))
    goal=tuple(changed[j][-1][1] if changed[j] else x for j,x in enumerate(t['bits']))
    last=tuple(writes[j][-1][1] if writes[j] else -1 for j in range(8))
    prev=plans[-1];cur=(tuple(a[0]),a[1]) if a and a[2] else prev
    def defects(p):
        return [j for j in range(8) if goal[j]!=p[0][j]]+(['gate'] if p[1]>t['permit'] else [])
    def steps(p):
        todo=[]
        for j in range(8):
            if last[j]==p[0][j]:continue
            if (j,p[0][j]) not in tickets and p[1]==0:todo.append(('prepare',j))
            todo.append(('write',j))
        return len(todo)
    op,j,b,lane=v['action']
    G=P=D=R=None;streak=0;gap=None
    if op=='write':
        G=int(last[j]!=goal[j] and goal[j]==b)
        P=int((b,lane)==(cur[0][j],cur[1]) and (lane==1 or (j,b) in tickets))
        if changed[j]:
            pivot,now=changed[j][-1]
            for when,m in reversed(writes[j]+[(i,b)]):
                if when<pivot or m==now:break
                streak+=1
            if streak>=2:gap=i-writes[j][-1][0]
        D=int(streak>=2)
    if a:
        R=int(bool(a[2]) and not defects(cur) and steps(cur)<=T-i and
              bool(defects(prev) or steps(prev)>steps(cur)))
    return (G,P,D,int(bool(defects(cur))),R),streak,gap
def recent(t,events,n):
    state=fresh(t)
    for e in events[max(0,len(events)-1-n):-1]:update(state,e,0,0,False)
    return update(state,events[-1],0,len(events))
def bare(t,e,k):
    state=fresh(t)
    return update(state,dict(user=None,offer=None,action=e['action']),0,k)
def views(t,es,z):
    for mode,label in NAMES.items():
        if mode in ('X','6','12'):
            proxy=bare(t,es[-1],len(es)) if mode=='X' else recent(t,es,int(mode))
            proxy.update(w=z['w'],e=z['e'])
            yield label,read(proxy)
        elif mode in ('GPQK6','GPQK12'):
            proxy=recent(t,es,int(mode[4:]))
            yield label,read(dict(z,h=proxy['h'],l=proxy['l']))
        else:yield label,read(z,mode)
    for mode in ('GP','GPQK','GPQKL','GPQKH'):
        yield NAMES[mode]+'?',read(z,mode,True)
def symbols(v):
    return ''.join('.' if a==None else '?' if a==-1 else str(a) for a in v)
def numbers(s):
    return tuple(None if c=='.' else -1 if c=='?' else int(c) for c in s)
def allowed_prior(t,e):
    return {k:e[k] for k in ('user','offer','action')}
def prefix_event(e):
    return (tuple(e['user'][:2]) if e['user'] else None,
            (tuple(e['offer'][0]),e['offer'][1]) if e['offer'] else None,tuple(e['action']))
def base(t,z):
    return t['key'],tuple(t['bits']),z['left'],z['w'],prefix_event(z['e'])
def observation(t,es,z,mode):
    x=base(t,z)
    if mode=='X':return x
    if mode in ('6','12','GPQK6','GPQK12'):
        if mode.startswith('GPQK'):x=observation(t,es,z,'GPQK')
        events=es[-int(mode.replace('GPQK',''))-1:]
        return x,tuple((prefix_event(e),int(bool(e['user'] and e['user'][2])),
                      int(bool(e['offer'] and e['offer'][2]))) for e in events)
    return x,tuple(z[c.lower()] for c in mode)
