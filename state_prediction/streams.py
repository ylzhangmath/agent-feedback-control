"""Same cut, same labels. Only prefix readouts are passed to the feature encoder."""
from live import REPO, DATA, read, jobs, incoming, act, r, m, a, b, c
import missing

U,NA=m.U,m.NA
DOM=a.KINDS+list(b.DOM)
PUBLIC={'O':'alfworld','S':'scienceworld','X':'textworldexpress'}


def replay(p):
    states=dict(jobs(p))
    for rec in read(p):
        rid=rec['key']
        w=states.pop(rid)
        if p=='A':
            goal=[node[-1][0] for node in w.nodes]
            deps=[]
            for j,(_,dep,*_) in enumerate(w.nodes):
                deps.append({j}.union(*(deps[v] for v in dep)))
            needs=[sorted(deps[j]) for j in w.marks]
            cap,d,q=w.limit,w.kind,None
        else:
            t=w['t']
            cap,d,q=(b.T if p=='B' else c.T),b.DOM[t['d']],t['permit']
            goal=t['bits']
            needs=[[i] for i in range(8)]
        batch=[]
        for k,ev in enumerate(rec['events'],1):
            txt,event=incoming(p,w)
            scores,tokens=(ev[2],ev[1]) if p=='A' else (ev['logits'],ev['tokens'])
            again,done=act(p,w,txt,event,scores,tokens)
            assert again==ev and done==(k==len(rec['events']))
            if p=='A':
                op,j,h=ev[4]
                action=[op,j,w.nodes[j][3][h] if op=='set' else None,None]
                e=r.event(action)
                passed=a.assess(w,w.snapshot())
                assert w.finished()==(len(passed)==len(needs))
            elif p=='B':
                u=ev['user']
                offer=ev['offer']
                edit=['set',k,[[u[0],u[1]]],u[2]] if u else None
                e=r.event(ev['action'],edit=edit,offered=bool(offer),
                          chosen=offer[:2] if offer and offer[2] else None)
                passed=set(b.passed(w))
            else:
                e=r.convert(ev)
                passed=set(c.passed(t,w['w'],c.resolve(t,w['changes'])))
            batch.append((e,passed))
        assert batch and done
        yield p,d,rid,cap,goal,needs,q,batch,(t,rec['events']) if p=='C' else None
    assert not states,(p,len(states))


def old():
    logs={t['key']:(t,es) for t,es in r.feed.logs()}
    for p,d,rid,cap,g,needs,q,batch in r.runs():
        yield p,d,rid,cap,g,needs,q,[(e,refs[-1]) for e,refs,_ in batch],logs.get(rid) if p=='C' else None


def degraded(t,es):
    # Anchor and visible input only. Never fill a gap from the full observer.
    f=r.feed
    for k,((start,_),packets) in enumerate(zip(f.checkpoints(t,es),f.flight(t,es,'mixed'),strict=True),1):
        inp=f.visible(start,t['permit'],k,packets)
        z,info=missing.infer(inp)
        if z['M2']!=U:
            z['M2']=[z['M2'][i:i+2] for i in (0,2,4)]
        yield dict(**z,**info)


def controlled(run,masked=False):
    p,d,rid,cap,g,needs,permit,batch,source=run
    s=m.initial(g,needs,cap,permit)
    frames=[]
    gold=[]
    dark=degraded(*source) if masked else None
    for e,passed in batch:
        full=m.step(s,e)
        assert set(full['M1'])==passed
        gold.append((set(passed),tuple(s['x']),tuple(s['g'])))
        if masked:
            z=next(dark)
            for key in missing.FIELDS:
                assert z[key]==U or m.pack(z[key])==m.pack(full[key])
            assert set(z['yes'])<=passed<=set(z['maybe']) and z['lo']<=len(passed)<=z['hi']
        else:
            z={key:full[key] for key in m.FIELDS}
        z['op']=e['action'][0]  # C header reveals op even in mixed
        frames.append(z)
    return frames,gold


def local_outcomes(gold,i,n,p):
    now=gold[i][0]
    targets={}
    for h in (3,10,20):
        dest=min(i+h,len(gold)-1)
        later=gold[dest][0]
        targets['P'+str(h)]=int(now<later)
        targets['R'+str(h)]=int(bool(now-later)) if now else -1
        if h==10:
            if p!='A':
                ref={j for j,(v,w) in enumerate(zip(gold[dest][1],gold[i][2])) if v==w}
            else:
                ref=later
            targets.update(frozen=int(now<ref),
              expiry=int(now<later and (dest<len(gold)-1 or len(later)==n)),
              any_loss=int(any(now-x[0] for x in gold[i+1:dest+1])) if now else -1)
    targets.update(T=int(len(gold[-1][0])==n),ever=int(any(len(x[0])==n for x in gold[i+1:])))
    return targets


def locals_iter(run,new,masked=False):
    p,d,rid,cap,_,needs,*_=run
    n=len(needs)
    cluster=p+'/'+rid.split('.')[0]
    frames,gold=controlled(run,masked)
    for j,(z,base) in enumerate(zip(frames,gold,strict=True)):
        if j==len(gold)-1 or len(base[0])==n:
            continue
        y=local_outcomes(gold,j,n,p)
        joint=all(z[k]!=U for k in missing.COMMON)
        yield dict(rid=p+'/'+rid,task=cluster,d=d,k=j+1,cap=cap,split=int(new),joint=int(joint)),y,frames,j,n


def public_iter(part):
    obj={}
    path=REPO/'state_trajectory/data'/(PUBLIC[part]+'.jsonl.gz')
    if part=='O':
        obj={x['rid']:x for x in r.compressed(REPO/'state_semantics/data/objects.jsonl.gz')}
        assert len(obj)==3430 and len(set(x['task'] for x in obj.values()))==len(set(
            (x['task'],x['goal']) for x in obj.values()))
    for log in r.compressed(path):
        es=log['events']
        if len(es)<20:
            continue
        assert log['cap']==100 and len(es)<=100
        rid=log['rid']
        if part=='O':
            source=obj.pop(rid[:16],None)
            if source is None:
                continue
            n=source['estimate']
            assert n and source['n']==len(es) and source['success']==int(es[-1][4]==1)
            vals=list(map(int,source['slots']))
            group=source['goal']
            final=source['success']
        else:
            n=100
            vals=[e[4] for e in es]
            assert all(-100<=s<=100 for s in vals)
            group=log['task']
            final=int(vals[-1]==100)
        frames=[]
        peak=None
        idle=0
        tail=[]
        for j,(ev,value) in enumerate(zip(es,vals,strict=True)):
            before=vals[j-1] if j else (0 if part=='O' else value)
            diff=value-before
            peak=max(value,peak) if peak is not None else value
            idle=0 if diff>0 else idle+int(j>0 or part=='O')
            tail=[] if diff or j==0 else (tail+[ev[:2]])[-8:]
            code=source['codes'][j] if part=='O' else None
            frames.append(dict(score=value,delta=diff,D02=peak-value,D05=idle,D06=m.period(tail),
                op=ev[2],error=ev[3],prep=int(code=='p'),mode=log['react']))
            if (j+1)%10 or j+1==len(es) or value>=n:
                continue
            y={'T':final}
            for h in (3,10,20):
                dest=min(j+h,len(es)-1)
                y['P'+str(h)]=int(vals[dest]>value)
                y['R'+str(h)]=int(vals[dest]<value) if value>0 else -1
                if h==10:
                    y['any_loss']=int(min(vals[j+1:dest+1])<value) if value>0 else -1
                    y['expiry']=int(vals[dest]>value and (dest<len(es)-1 or final))
            y['ever']=int(any(e[4]==(1 if part=='O' else n) for e in es[j+1:]))
            yield dict(rid=rid,task=group,d=part,k=j+1,cap=100,split=-1,joint=1),y,frames,j,n
    assert not obj
