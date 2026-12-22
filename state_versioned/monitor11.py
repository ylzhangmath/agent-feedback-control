"""A scoped version ledger plus clause monitors, with independent prefix labels in reference()."""
from workspace import *
from automaton import transition
from collections import defaultdict
def usable(goal,p,q):return p[0]==goal and p[1]<=q
def remaining(g,w,p,cert):
    return sum(1+int(not p[1] and (i,b) not in cert) for i,b in enumerate(g) if w[i]!=b)
def plan_read(g,w,l,p,q,cert,offers,left):
    bad=int(not usable(g,p,q));claims=[]
    for offer in offers:
        improve=(not usable(g,l,q)) or remaining(g,w,offer,cert)<remaining(g,w,l,cert)
        claims.append(int(p==offer and not bad and remaining(g,w,p,cert)<=left and improve))
    return bad,claims
class Ledger:
    def __init__(self,t,cap=None,coarse=False):
        self.layers=[{0:b} for b in t['bits']];self.cap=cap;self.coarse=coarse
    def ingest(self,edit):
        if edit and edit[3]:
            kind,idx,x,_=edit
            if kind=='set':
                for j,b in x:self.layers[j][idx]=b
            else:
                for j in (range(8) if self.coarse else x):self.layers[j].pop(idx,None)
            if self.cap:
                for l in self.layers:
                    if len(l)>1+self.cap:del l[list(l)[1]]
        return [next(reversed(l.values())) for l in self.layers]
class Monitor:
    def __init__(self,t,table=None):
        self.t=t;self.g=t['bits'][:];self.ledger=Ledger(t)
        self.layers=[Ledger(t,cap=1),Ledger(t,cap=2),Ledger(t,coarse=True)]
        self.w=[-1]*8;self.cert=set();self.p=[self.g[:],0]
        self.nodes=[(v,-1,-1,1<<v,-1,0,(-1,-1)) for v in self.g]
        self.actor_last=[[-1,-1] for _ in self.g];self.broad=[[-1,-1] for _ in self.g]
        self.table=table;self.codes=[0]*8
    def compressed(self,j,who,b):
        if self.table is None:return
        offset=self.t['bits'][j]
        token=lambda v:(v-offset)%4 if v!=-1 else -1
        g,w=self.nodes[j][:2]
        d,num=self.table[token(g),token(w),self.codes[j],who,token(b)]
        self.codes[j]=num
        return d
    def change(self,edit):
        nxt=self.ledger.ingest(edit)
        self.views=[a.ingest(edit) for a in self.layers]
        if edit and edit[3]:
            targets=[j for j,b in edit[2]] if edit[0]=='set' else edit[2]
            for j in targets:
                for h in (j,j^1):self.broad[h]=[-1,-1]
        for j,(u,b) in enumerate(zip(self.g,nxt)):
            if u==b:continue
            self.compressed(j,-1,b)
            self.nodes[j]=transition(self.nodes[j],(-1,b))[0];self.actor_last[j]=[-1,-1]
        self.g=nxt
    def act(self,a,who):
        if not a:return None
        op,j,b=a
        if op=='prepare':
            self.cert.add((j,b));return None
        assert op=='write'
        node=self.nodes[j];g,w,owner,mask,prev,h,c=node
        assert self.g[j]==g and self.w[j]==w
        packed=self.compressed(j,who,b)
        self.nodes[j],(base,team,d,prior)=transition(node,(who,b))
        if self.table is not None:assert d==packed
        old=bool(mask&(1<<b)) and b!=g
        result=dict(actor=who,unit=j,value=b,goal=g,before=w,last_owner=owner,ever=mask,previous=prev,H=h,
            D0=base,team=team,D=d,prior=prior,local=int(self.actor_last[j][who]==b and b!=g),
            broad=int(self.broad[j][who]==b and old),owner_only=int(team and owner==who),
            uncertain=int(old and h==2 and owner!=who),novel=int(b!=g and not old))
        self.actor_last[j][who]=b;self.broad[j][who]=b;self.w[j]=b
        return result
    def plan(self,e,k):
        l=self.p;offers=e['offers'];win=e['winner']
        if win>=0:self.p=offers[win]
        args=(self.p,self.t['permit'],self.cert,offers,T+1-k)
        bad,claims=plan_read(self.g,self.w,l,*args)
        selected=[int(v and i==win) for i,v in enumerate(claims)]
        checks=[plan_read(v,self.w,l,*args) for v in self.views]
        return dict(O=bad,R=int(any(claims)),accepted=selected,inferred=claims,match=int(self.g!=self.p[0]),
           errors=[sum(a!=b for a,b in zip(v,self.g)) for v in self.views],others=[[i,int(any(c))] for i,c in checks],
           left=T+1-k,goal=self.g[:],product=self.w[:],old=l,current=self.p)
def reference(t,es):
    """Re-scan only the prefix, with cancellation sets, an effective-value timeline and writer index."""
    updates=[];withdrawn=set();timeline=[[(0,b)] for b in t['bits']]
    all_writes=[[] for _ in range(8)];prepared=set();plan=[t['bits'][:],0]
    def policy(v):
        modes,lane=v
        faults=any(a!=b for a,b in zip(modes,goal)) or bool(lane and not t['permit'])
        todo=[]
        for j,b in enumerate(modes):
            if product[j]!=b:
                if lane==0 and (j,b) not in prepared:todo.append(('prepare',j))
                todo.append(('write',j))
        return faults,len(todo)
    def record(a,who):
        if a is None:return
        op,j,b=a
        if op=='prepare':prepared.add((j,b));return
        history=timeline[j];start,cur=history[-1];hits=[(owner,v) for when,owner,v in all_writes[j] if when>=start]
        self_hits=[v for owner,v in hits if owner==who]
        team=bool(start and hits and hits[-1][1]==b and b!=cur)
        known=b in [v for _,v in history[:-1]]
        repeat=bool(start and self_hits and self_hits[-1]==b and b!=cur and known)
        all_writes[j].append((k,who,b))
        return tuple(map(int,(team,team and known,repeat,repeat and history[-2][1]==b)))
    for k,e in enumerate(es,1):
        edit=e['edit']
        if edit and edit[3]:
            kind,idx,items,_=edit
            if kind=='set':updates.extend((idx,j,b) for j,b in items)
            else:withdrawn.update((idx,j) for j in items)
            now=t['bits'][:]
            for tag,j,v in updates:
                if (tag,j) not in withdrawn:now[j]=v
            for j,b in enumerate(now):
                if b!=timeline[j][-1][1]:timeline[j].append((k,b))
        before=record(e['peer'],1)
        product=[w[-1][2] if w else -1 for w in all_writes]
        goal=[v[-1][1] for v in timeline]
        old=policy(plan);offers=e['offers'];winner=e['winner']
        if winner!=-1:plan=offers[winner]
        invalid,need=policy(plan)
        credit=[int(i==winner and not invalid and k+need<=T+1 and (old[0] or need<old[1])) for i in range(len(offers))]
        after=record(e['action'],0)
    return goal,product,int(invalid),credit,before,after
def table():
    # The codebook is indexed only by current g, w, internal code, and incoming event.
    from automaton import graph
    entries={(r['g'],r['w'],r['mask'],tuple(r['pending'])):r['code'] for r in loadlines(DATA/'codebook.jsonl') if r['m']==4 and r['n']==2}
    def idx(s):return entries[s[0],s[1],s[3],s[6]]
    S,A,F,Y,_=graph(4,2);tab={}
    for i,s in enumerate(S):
        for j,e in enumerate(A):
            key=s[0],s[1],idx(s),*e
            answer=(Y[i][j][2] if e[0]!=-1 else None,idx(S[F[i][j]]))
            assert tab.setdefault(key,answer)==answer
    assert max(v[1] for v in tab.values())==35
    return tab
def check_step(m,e,es):
    k=len(es);m.change(e['edit']);peer=m.act(e['peer'],1)
    plan=m.plan(e,k);act=m.act(e['action'],0)
    g,w,bad,credit,b,a=reference(m.t,es)
    assert (g,w,bad,credit)==(plan['goal'],plan['product'],plan['O'],plan['accepted'])
    assert plan['R']==int(any(credit))
    for x,y in [(peer,b),(act,a)]:
        if x is None:assert y is None
        else:
            assert tuple(x[k] for k in ('D0','team','D','prior'))==y
            if not x['uncertain']:assert x['D']==x['owner_only']
    return peer,plan,act
