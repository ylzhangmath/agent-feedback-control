"""Incremental observer. No outcome label or future schedule is accepted here."""
from hashlib import sha256
import json

NA='-'
U='?'
FIELDS=('M1','M2','M3','M4','M5','M6','B','D02','D03','D04','D05','D06','D15')


def pack(v):
    return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)


def sig(v):
    return sha256(pack(v).encode()).hexdigest()[:20]


def initial(goal,needs,cap,permit=None):
    return dict(g=list(goal),req=needs,layers=[[[0,b]] for b in goal],
        seen=[[b] for b in goal],last=[None]*len(goal),x=[None]*len(goal),
        plan=[list(goal),0] if permit is not None else None,permit=permit,
        gv=0,pv=0,cert=[],k=0,cap=cap,peak=[],gap=0,quiet=0,tail=[])


def accepted(s):
    ok=[x==g for x,g in zip(s['x'],s['g'])]
    return {i for i,req in enumerate(s['req']) if all(ok[j] for j in req)}


def faults(s):
    return sorted(i for i,(x,b) in enumerate(zip(s['x'],s['g'])) if x is not None and x!=b)


def delta(a,b):
    return [sorted(b-a),sorted(a-b)]


def align(g,p,permit,act,ready):
    if not p:
        return NA,NA,NA
    op,j,b,lane=act
    lanes=(0,1) if lane is None else [lane]
    grants=(0,1) if permit is None else [permit]
    proofs=(0,1) if ready is None else [ready]
    def agree(it):
        values=set(map(int,it))
        return values.pop() if len(values)==1 else U
    fit=agree(g==p[0] and p[1]<=q for q in grants)
    if op!='write':
        return NA,fit,NA
    adhere=agree(b==p[0][j] and l==p[1] and (l or proof) for l in lanes for proof in proofs)
    permitted=agree(l<=q for l in lanes for q in grants)
    return adhere,fit,permitted


def revision(s):
    g=s['g']
    return sig([g,s['x'],s['plan'],s['permit'],s['cert']])


def period(seq):
    for p in range(1,min(4,len(seq)//2)+1):
        if seq[-p:]==seq[-2*p:-p]:
            return p
    return 0


def apply(s,e):
    """One ordered source transaction. Internal IDs are stable, zero based."""
    s['k']+=1
    old=accepted(s)
    oldbad=faults(s)
    edit=e['edit']
    if edit and edit[3]:
        typ,tag,items,_=edit
        for ent in items:
            if typ=='set':
                j,v=ent
                s['layers'][j].append([tag,v])
            else:
                j=ent
                s['layers'][j]=[x for x in s['layers'][j] if x[0]!=tag]
            now=s['layers'][j][-1][1]
            if now!=s['g'][j]:
                s['last'][j]=None
                if now not in s['seen'][j]:
                    s['seen'][j].append(now)
                s['g'][j]=now
        s['gv']+=1
        s['gap']=s['quiet']=0
        s['tail']=[]
    goal=accepted(s)
    if edit and edit[3]:
        s['peak']=sorted(goal)
    if e['peer']:
        _,key,v=e['peer']
        s['x'][key]=v
    mid=accepted(s)
    previous=s['plan']
    if e['chosen'] is not None:
        s['plan']=e['chosen']
        s['pv']+=1
    g=s['g']
    def valid(p):
        return p[0]==g and p[1]<=s['permit']
    def work(p):
        return sum(1+int(not p[1] and [i,v] not in s['cert']) for i,v in enumerate(g) if s['x'][i]!=v)
    plan=s['plan']
    r=NA
    if e['offered']:
        r=int(e['chosen'] is not None and valid(plan) and work(plan)<=s['cap']-s['k']+1
              and (not valid(previous) or work(previous)>work(plan)))
    op,j,b,lane=e['action']
    ready=[j,b] in s['cert']
    adhere,fit,legal=align(g,plan,s['permit'],e['action'],ready)
    drift=NA
    if op=='write':
        drift=int(s['last'][j]==b and g[j]!=b and b in s['seen'][j])
        s['last'][j]=b
    prep=False
    if op in ('write','set','reopen'):
        changed=s['x'][j]!=b
        s['x'][j]=b
        prep=changed and b==g[j] and any(j in req for req in s['req'])
    elif op in ('consult','prepare'):
        v=g[j] if op=='consult' else b
        if [j,v] not in s['cert']:
            s['cert'].append([j,v])
            prep=v==g[j]
    end=accepted(s)
    sources=[delta(a,z) for a,z in ((old,goal),(goal,mid),(mid,end))]
    tag=('gain' if end-mid else 'harm' if mid-end or (op in ('set','write','reopen') and b!=g[j])
         else 'prep' if prep else U if op=='inspect' else 'none')
    bad=faults(s)
    return dict(M1=sorted(end),M2=sources,M3=tag,M4=adhere,M5=fit,M6=legal,
         B=s['cap']-s['k'],D03=drift,D04=r,D15=bad,oldbad=oldbad,ready=ready,
         filled=sum(v is not None for v in s['x']),op=op,gv=s['gv'],pv=s['pv'])


def diagnose(s,e,out):
    # End-of-step peak, reset at an approved revision. Include the revalued opening balance.
    items=out['M1']
    if len(items)>=len(s['peak']):
        s['peak']=items[:]
    added=any(x[0] for x in out['M2'][1:])
    s['gap']=0 if added else s['gap']+1
    quiet=out['M3']=='none' and not any(x for pair in out['M2'] for x in pair)
    if out['M3']==U and not added:
        s['quiet']=U
    elif added or out['M3']=='prep':
        s['quiet']=0
    elif s['quiet']!=U:
        s['quiet']+=1
    if quiet and not e['peer'] and e['chosen'] is None and not e['edit']:
        s['tail']=(s['tail']+[sig([e['action'],revision(s)])])[-8:]
    else:
        s['tail']=[]
    out.update(D02=len(s['peak'])-len(items),D05=[s['gap'],s['quiet']],D06=period(s['tail']))
    return out


def step(s,e):
    return diagnose(s,e,apply(s,e))
