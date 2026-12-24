"""Blind endpoint replay, accounting and point-level contrasts. No model inference."""
from dataclasses import asdict
from arena24 import *
from fork24 import trace
from controller import schedule,MODES,proposal
from scores import packed

ARMS=MODES+('now',)


def evaluate(kind,num,records,position=0):
    """Uses exported artifacts at every step. Never consults trigger labels or scores."""
    w=a.Workspace(kind,num,0)
    passed=[[]]
    slack=[w.limit-w.n]
    written=set()
    for k,row in enumerate(records,1):
        assert (row[3]!=row[4])==(k==position)
        if k==position:
            assert row[4] in proposal(w.prompt())
        restore(w,row)
        if k==position:
            assert row[6] in ('accepted','noted','unchanged')
        names=sorted(a.assess(w,w.snapshot()))
        assert w.finished()==(len(names)==len(w.marks))
        if row[6] in ('accepted','removed','conflict'):
            item=row[5].split()[1].split('=')[0]
            if row[6]=='accepted':
                written.add(item)
            else:
                written.discard(item)
        passed.append(names)
        slack.append(w.limit-k-w.n+len(written))
        assert slack[-1]<=slack[-2]
    assert done(w) and len(records)<=w.limit
    ok=int(len(passed[-1])==len(w.marks))
    assert not ok or slack[-1]>=0
    return dict(success=ok,count=len(passed[-1]),fraction=len(passed[-1])/len(w.marks),
            steps=w.t,tokens=sum(v[1] for v in records),
            breach=next((j for j,v in enumerate(slack) if v<0),0)),passed,slack


def bill(mode,plans,cuts):
    if mode=='keep':
        return 0,0,0.
    decision=plans.get(mode,(0,))[0]
    if mode in ('check','wait','now'):
        anchor=plans.get('now',(0,))[0]
        stop=anchor+int(mode=='wait') if anchor else len(cuts)
    else:
        stop=decision or len(cuts)
    last=next((v.t for v in cuts if v.slack<0),len(cuts)+1)
    reads=min(last,len(cuts),stop)
    predict=min(reads,last-1) if mode in ('forecast','reserve','wait','check','now') else 0
    if mode=='wait' and 'now' in plans:
        predict=min(predict,plans['now'][0])
    return reads,predict,round(reads*.00001+predict*.00002,8)


def phase(t,cap):
    return 'early' if 3*t<=cap else 'middle' if 3*t<=2*cap else 'late'


def group(v):
    return dict(t=v.t,stage=phase(v.t,v.cap),left=v.cap-v.t,need=v.need,slack=v.slack,
           zone='0' if v.slack==0 else '1-3' if v.slack<=3 else '4+',
           risk=v.q,signal=v.signal,proposal=v.action,prior=v.passed)


def routes(inp,branches,tables,timing=None,include_view=False):
    view=[]
    known={}
    def consistent(records):
        for h,n,q,*_ in records:
            assert known.setdefault(h,(n,q))==(n,q)
    assert len(inp)==len(set(v['key'] for v in inp))==72
    tree={(v['key'],v['cut'],v['index']):v['events'] for v in branches}
    assert len(tree)==len(branches)
    tasks={v['key']:v['events'] for v in inp}
    for w in jobs():
        num=int(w.key.split('-')[1])
        key=w.key
        k=w.kind
        cap=w.limit
        units=len(w.marks)
        head=dict(key=key,kind=k,cap=cap,units=units)
        trunk=tasks[key]
        consistent(trunk)
        keep,original,margins=evaluate(k,num,trunk)
        cuts=trace(w,trunk,timing)
        plans=schedule(cuts)
        for v in cuts:
            assert v.passed==len(original[v.t]) and margins[v.t]==v.slack
            row=asdict(v)
            row.pop('cap')
            if v.slack<0:
                row['q']=''
            tables['checkpoints'].append(packed(**head,**row,eligible=int(v.eligible),
                                signal=v.signal if v.slack>=0 else 'closed'))
        forecasts={None:keep}
        frames={'keep':[list(map(len,original)),margins]}
        for t,i in sorted(set(plans.values())):
            es=tree.pop((key,t,i))
            first=es[0]
            assert first[:4]==trunk[t][:4] and i==first[4]!=first[3]
            consistent(es)
            alt,track,slacks=evaluate(k,num,trunk[:t]+es,t+1)
            assert track[:t+1]==original[:t+1]
            assert slacks[:t+1]==margins[:t+1]
            assert cuts[t-1].slack>=0
            modes=[v for v in plans if plans[v]==(t,i)]
            uid=f'{t}/{i}'
            common=list(zip(trunk[t+1:],es[1:]))
            tables['continuation'].append(dict(key=key,path=uid,paired_after=len(common),
                    identical_card=sum(x[0]==y[0] for x,y in common),
                    different_action=sum(x[5]!=y[5] for x,y in common),
                    different_snapshot=sum(x[7]!=y[7] for x,y in common),
                    suffix_steps=len(es),original_steps=len(trunk)-t))
            frames[uid]=[list(map(len,track)),slacks]
            forecasts[t,i]=alt
            diff={}
            for h in [1,6]:
                before=original[min(t+h,len(original)-1)]
                after=track[min(t+h,len(track)-1)]
                diff['delta'+str(h)]=len(after)-len(before)
                diff['retained'+str(h)]=len(set(after)&set(original[t]))-len(set(before)&set(original[t]))
            tables['branches'].append(packed(**head,**group(cuts[t-1]),path=uid,
                modes='|'.join(sorted(modes)),action='write' if i==cuts[t-1].write else 'consult',
                before=trunk[t][5],after=first[5],card=first[0],snapshot=trunk[t-1][7],
                **diff,**alt,keep=keep['success'],keep_count=keep['count'],delta=alt['success']-keep['success'],
                terminal_items=alt['count']-keep['count']))
        for mode in ARMS:
            pick=plans.get(mode)
            result=forecasts[pick]
            change=int(pick is not None)
            reads,predict,expense=bill(mode,plans,cuts)
            point=pick[0] if change else 0
            cost=expense+.02*change
            arm=dict(**head,mode=mode,path='%s/%s'%pick if change else 'keep',t=point,
                     anchor=plans.get('now',(0,))[0],changed=change,reads=reads,scores=predict,monitor=expense,
                     cost=cost,**result,delta=result['success']-keep['success'],net=result['success']-cost,
                     partial=result['success']+.25*result['fraction']-cost)
            tables['policies'].append(packed(**arm))
        if include_view:
            view.append(dict(**head,frames=frames))
    assert not tree
    return view,len(known)


def capture():
    return list(lines('trunk')),list(lines('branches'))
