"""Split point-in-time readouts from a separate executor replay for outcome adjudication."""
from collections import Counter
import numpy as np
from source22 import a,b,c,live,r,m,prev,prior,DATA,jobs,replay
from unittest.mock import patch

EVENTS=('stall','loop','drift','plan','regress','errors','budget','failure')
OPS=('set','consult','switch','review','plan','reopen','write','inspect','prepare')


def available(p):
    return [e for e in EVENTS if not (p=='A' and e in ('drift','plan') or p!='A' and e=='budget')]


def reference(p,src):
    """Only the evaluator enters the simulator. Next menu is never a predictor field."""
    states=dict(src.jobs(p))
    by_run={}
    with patch.object(live,'DATA',src.DATA):
        for rec in live.read(p):
            rid=rec['key']
            w=states.pop(rid)
            log=by_run[rid]=[]
            last={}
            oldvals=[set() for _ in range(8)]
            if p!='A':
                active=w['t']['bits'][:]
                for j,v in enumerate(active):
                    oldvals[j].add(v)
            for k,raw in enumerate(rec['events'],1):
                card,ev=live.incoming(p,w)
                if p=='A':
                    menu=w.menu()
                    choices=[i for i,(op,j,v) in enumerate(menu) if op=='set' and v==0]
                    i=raw[3]
                    scores,tokens=raw[2],raw[1]
                else:
                    menu=(b if p=='B' else c).menu(w)
                    i=raw['idx' if p=='B' else 'choice']
                    goal=w['g']
                    board=w['values'] if p=='B' else w['w']
                    choices=[]
                    for j,act in enumerate(menu):
                        op,t,val=act[:3]
                        fast=p=='B' and act[3] and w['t']['permit']
                        if op=='write' and board[t]!=val==goal[t] and (fast or (t,val) in w['cert']):
                            choices.append(j)
                    scores,tokens=raw['logits'],raw['tokens']
                check,done=live.act(p,w,card,ev,scores,tokens)
                assert check==raw and done==(k==len(rec['events']))
                row=dict(option=int(bool(choices)),alternative=int(any(q!=i for q in choices)),menu=len(menu),
                         act=tuple(menu[i]),drift=False,plan=False,budget=False)
                if p=='A':
                    row['passed']=a.assess(w,w.snapshot())
                    row['n']=len(w.marks)
                    wrong=[v is not None and v!=node[3][0] for v,node in zip(w.values,w.nodes)]
                    left=sum(wrong)+w.values.count(None)
                    row['budget']=left>w.limit-k
                else:
                    goal=w['g'] if p=='B' else c.resolve(w['t'],w['changes'])
                    row['passed']=set(b.passed(w) if p=='B' else c.passed(w['t'],w['w'],goal))
                    row['n']=8
                    board=w['values'] if p=='B' else w['w']
                    wrong=[x>=0 and x!=g for x,g in zip(board,goal)]
                    plan,lane=(w['p'],w['lane']) if p=='B' else w['p']
                    row['plan']=list(plan)!=list(goal) or lane>w['t']['permit']
                    for j,v in enumerate(goal):
                        if v!=active[j]:
                            last.pop(j,None)
                            active[j]=v
                            oldvals[j].add(v)
                    op,j,v=raw['action'][:3]
                    if op=='write':
                        row['drift']=last.get(j)==v and v!=goal[j] and v in oldvals[j]
                        last[j]=v
                row['errors']=sum(wrong)>=2
                row['missing']=left if p=='A' else 8-len(row['passed'])
                row['failure']=done and len(row['passed'])<row['n']
                log.append(row)
    assert not states
    return by_run


def truths(log):
    """Batch definition independent of the monitor's gap, repeated-block counter and trend."""
    n=len(log)
    passed=[set()]+[z['passed'] for z in log]
    acts=[z['act'] for z in log]
    for i,z in enumerate(log):
        k=i+1
        z['regress']=bool(passed[i]-passed[k])
        z['swap']=z['regress'] and len(passed[k])>len(passed[i])
        z['stall']=k>=8 and all(len(passed[t])<z['n'] and passed[t]<=passed[t-1] for t in range(k-7,k+1))
        lengths=[3*l for l in (1,2,3) if k>=3*l and acts[k-3*l:k]==acts[k-l:k]*3
                 and all(item==passed[k] for item in passed[k-3*l:k])]
        z['loop']=bool(lengths) and len(passed[k])<z['n']
        z['span']=min(lengths,default=1)
    return log


def update(s,cache,e,n,cap,observed=None):
    """Online transaction, including a bounded action buffer. No future inputs."""
    z=m.step(s,e) if observed is None else observed
    now=set(z['M1'])
    before=cache['passed']
    cache['passed']=now
    gap=cache['gap']=cache['gap']+1 if len(now)<n and not now-before else 0
    rep=cache['rep']=(cache['rep']+[tuple(e['action'])])[-9:] if before==now else []
    loop=any(len(rep)>=3*j and rep[-j:]==rep[-2*j:-j]==rep[-3*j:-2*j] for j in (1,2,3))
    left=z['B']
    need=len(s['g'])-z['filled']+len(z['D15'])
    detect=dict(stall=gap>=8,loop=loop and len(now)<n,regress=bool(before-now),
                plan=z['M5']==0,drift=z['D03']==1,errors=len(z['D15'])>=2,
                budget=need>left,failure=left==0 and len(now)<n)
    bad=len(z['D15'])
    missing=n-len(now)
    op=z['op']
    past=cache['past']
    token=[len(now-before),len(before-now),int(z['M3']=='prep'),int(z['M3']=='harm'),
           int(op in ('write','set')),int(op in ('inspect','consult')),int(z['D06']>0)]
    totals=list(map(sum,zip(*past))) if past else [0]*len(token)
    cache['past']=(past+[token])[-10:]
    features=dict(base=[n,left,cap,left/cap,len(now),len(now)/n],
                  delta=[*token[:2],*[len(v) for pair in z['M2'] for v in pair]],
                  action=[op==u for u in OPS]+token[2:4],
                  fault=[bad,need],plan=[z['M5']==0,z['M4']==0,z['M6']==0],
                  clock=[z['D05'][0],z['D02']],repeat=[z['D06']],memory=totals)
    rule=dict(stall=z['D05'][0]>=4,loop=z['D06']>0,drift=z['D03']==1 or z['M5']==0,
              plan=z['D03']==1 or z['M4']==0,regress=bool(now) and (bad>=1 or z['M5']==0),
              errors=bad>=1,budget=left<=need+3,failure=left<=6 and missing>0)
    return features,rule,detect,dict(prep=z['M3']=='prep',inspect=op=='inspect',
                    replan=z['D04']==1,active=bool(now),full=len(now)==n)


def observer(run):
    p,d,rid,cap,g,needs,q,batch,_=run
    s=m.initial(g,needs,cap,q)
    cache=dict(passed=set(),gap=0,rep=[],past=[])
    for event,_ in batch:
        yield update(s,cache,event,len(needs),cap)


def episode(z,key):
    positive=np.array([bool(row[key]) for row in z])
    edges=positive.copy()
    if key!='regress':
        edges[1:] &= ~positive[:-1]
    hits=np.flatnonzero(edges)
    # At confirmation the event is observed. Continuing states cannot emit new alerts.
    eligible=~positive if key!='regress' else np.ones(len(z),bool)
    eligible[-1]=False
    nxt=np.searchsorted(hits,np.arange(len(z)),side='right')
    due=np.r_[hits,len(z)+7][nxt]
    lead=due-np.arange(len(z))
    return hits,eligible,np.where(lead<=6,due,-1)
