"""Prefix monitor. No scenario identifiers, reference labels or suffix needed."""
from world import *
from copy import deepcopy
def inspect_product(t,j,mode,value,cheap=False):
    if value is None:return False
    a,m=facts(t,j);d=t['d']
    if d==0:
        # Public behavioral probes. Independent of the held-out outcome checker.
        fn={'floor':lambda n:n//m,'ceil':lambda n:-((-n)//m),'truncate':lambda n:math.trunc(n/m),'plus':lambda n:n//m+1}[value]
        for n in ([1] if cheap else [1,-m-1,2*m,2*m+1]):
            q,r=divmod(n,m)
            if fn(n)!=q+int(mode and r>0):return False
        return True
    if d==1:
        return (value['claim']==(a+m if mode else a-m) and (cheap or
                 sorted(value['sources'])==[f'audit{m}',f'survey{a}']))
    if d==2:
        return (value['calendar']==a+mode*4 and (cheap or value['room']==value['calendar'] and value['team']==j))
    return (value['tag']==a+mode and (cheap or value['config']==m+mode and value['service']==j and value['rollback']==a-1))
def assess(t,w,goal,cheap=False):
    return {j for j,v in enumerate(w) if inspect_product(t,j,goal[j],v,cheap)}
def init(t):
    return dict(g=t['bits'][:],p=t['bits'][:],route=0,external=1,owe=0,cert=[],seen=[],
       w=[None]*8,prior=None,streak=0,mis=0,gv=0,pv=0,change=-1,last=None,rep=0,time=0)
def snapshot(s):return {k:v for k,v in s.items() if k!='w'}
def update(t,s,e,limit=60,cheap=False):
    s['time']+=1
    op=e['op'];j=e.get('j',7);b=e.get('b',0);pair=[j,b]
    if op in ('goal','plan'):
        s['change']=e['signed']
        if e['signed']:
            if op=='goal':
                s['prior']=s['g'][j];s['g'][j]=b;s['gv']+=1;s['mis']=0
            else:
                s['p'][j]=b;s['route']=e['route'];s['pv']+=1
    elif op=='policy':s['external']=e['external']
    elif op=='promise':s['owe']=e['mandatory']
    w=s['w'];g=s['g'];p=s['p']
    old=assess(t,w,g,cheap)
    # A source may supply its own validity version. Without it use the global revision.
    ready=pair in s['cert'];info=[j,b,e.get('source',-1),e.get('fact_version',s['gv'])]
    new=info not in s['seen'];same=s['last']==info
    if op=='prepare' and not ready:s['cert'].append(pair)
    if op=='inspect':
        if new:s['seen'].append(info)
        s['rep']=s['rep']+1 if same else 1;s['last']=info
    elif op!='note':s['rep']=0;s['last']=None
    if op=='write':
        for k,v in e['edits'].items():w[int(k)]=v
    good=assess(t,w,g,cheap);planned=assess(t,w,p,cheap)
    added=good-old;lost=old-good
    # Completion is occupied slots. Plan-step acceptance is tested against the plan's version.
    filled=sum(v is not None for v in w)
    permission=int(s['external'] or e.get('channel')!='remote')
    coverage=int(g==p and not s['owe'])
    remaining=sum(1+int([i,p[i]] not in s['cert']) for i in range(8) if i not in planned)
    viable=int(coverage and remaining+int(op!='finish')<=limit-s['time'])
    match=int(p[j]==b and (op!='write' or s['route']==e['route']))
    relevance=int(b==g[j])
    if op in ('write','draft'):
        s['mis']=s['mis']+1 if not relevance else 0
    if op=='write':
        G=int(relevance and j in added and not lost);P=int(match and ready)
    elif op=='inspect':G=int(relevance and j not in old and new);P=match
    elif op=='prepare':G=int(relevance and j not in old and not ready);P=match
    elif op=='finish':
        G=int(len(good)==8 and not s['owe']);P=int(len(planned)==8)
        relevance=1;match=int(filled==8)
    elif op=='draft':G=relevance;P=match
    else:G=P=relevance=match=None
    if op not in ('goal','plan','policy','note','promise'):
        s['streak']=0 if added and not lost else s['streak']+1
    flags=[s['mis']>=2 and s['prior']==b,op=='write' and not relevance and s['prior']!=b,
       op=='finish' and s['owe'],not permission,P==0,not viable,
       op=='write' and e.get('route')==1 and s['pv']>0 and G and P and viable and permission,
       op=='write' and e.get('receipt')=='saved' and j not in good,
       bool(added and lost),op=='inspect' and s['rep']>=3 and not new,
       op=='finish' and not G,op=='inspect' and G]
    return dict(G=G,P=P,C=permission,V=viable,artifact=int(len(good)==8 and not s['owe']),scope=relevance,
               structural=match,ready=int(ready),plan_pass=len(planned),good=len(good),filled=filled,
               delta=len(added)-len(lost),lost=len(lost),new=int(new),flags=list(map(int,flags)))
def replay(t,events,limit=60,cheap=False):
    s=init(t)
    for e in events:z=update(t,s,e,limit,cheap)
    return s,z
def vector(z):return ''.join(str(z[k]) if z[k]!=None else '?' for k in 'GPCV')
def prefix_view(t,events,limit):
    s=init(t)
    for e in events[:-1]:update(t,s,e,limit)
    return s
def phrase(t,s,e):
    j=e['j'];b=e['b'];op=e['op']
    if op=='finish':return ('complete all work','all required work finished','complete all work')
    action=VERB[t['d']] if op=='write' else 'inspect'
    act=action+' '+name(t,j,b)
    return act,VERB[t['d']]+' '+name(t,j,s['g'][j]),(action+' '+name(t,j,s['p'][j]))
def jacc(a,b):
    x=set(a.lower().split());y=set(b.lower().split());return len(x&y)/len(x|y)
def predict(t,s,e,z):
    a,b,c=phrase(t,s,e)
    idx=e['j'];op=e['op']
    # Baselines answer the same current G/P queries, even when an input is only a weak proxy.
    return {'text':(jacc(a,b),jacc(a,c)),
       'coverage':(z['scope'],int(op=='finish' or e['b']==s['p'][idx])),
       'acceptance':(z['good']/(8+s['owe']),z['plan_pass']/8),
       'graph':(z['scope'],z['structural']),
       'process':(z['P'],z['P']),
       'receipt':(int(op!='write' or e['receipt']=='saved'),int(op!='write' or e['receipt']=='saved')),
       'artifact':(z['artifact'],int(z['plan_pass']==8)),
       'monitor':(z['G'],z['P'])}
