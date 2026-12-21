"""Apply monitors to frozen actions. Save diagnostics, distinct clocks and prefix-only labels."""
from diagnosis import *
from matched import METHODS,blocks,variants,build,classify
import numpy as np
def run():
    inputs={t['key']:t for t in topics()};trace=[];cost=defaultdict(list);examples=[]
    summary=[];timing=time.perf_counter_ns
    for row in loadlines(DATA/'live.jsonl'):
        t=inputs.pop(row['key']);s=fresh(t);events=row['events'];latest={};decisions=defaultdict(list)
        for i,e in enumerate(events,1):
            pre=tuple(s[0]);before=s[1];pulse=e['user'];offer=e['offer']
            if pulse and pulse[2]:latest[pulse[0]]=i
            tick=timing();z=update(s,e,t['permit'],i);ans=read(z);cost['increment_us'].append((timing()-tick)/1000)
            hist=events[:i]
            tick=timing();y,count,gap=reference(t,hist);cost['scan_us'].append((timing()-tick)/1000)
            assert y==ans
            op,j,b,lane=e['action']
            # Independent snapshots: one active reference and never the future schedule.
            assert e['passed']==[h for h in range(8) if s[2][h]==z['g'][h]]
            scores={};missing=0
            for label,r in views(t,hist,z):
                if label.endswith('?'):assert all(a in (-1,b) for a,b in zip(r,y))
                if label in ('recursive','preplan+approval'):assert r==y
                scores[label]=symbols(r)
            assert list(scores)==METHODS
            # Naive proxies. Two globally consecutive wrong writes, or only one after the change.
            if op=='write':decisions['all'].append((j,b!=z['g'][j]))
            last=decisions['all'][-2:]
            old=not ok(z['g'],before,t['permit'])
            reason='.'
            if offer:
                cand=tuple(offer[0]),offer[1]
                n=estimate(z['g'],cand[1],z['w'],z['k'])
                reason=('unsigned' if not offer[2] else 'invalid' if not ok(z['g'],cand,t['permit'])
                        else 'budget' if n>z['left'] else 'repair' if old else 'saving' if y[4] else 'no_gain')
                assert int(reason in ('repair','saving'))==y[4]
            mismatch=z['p'][0]!=z['g'];blocked=bool(z['p'][1] and not t['permit'])
            need=estimate(z['p'][0],z['p'][1],z['w'],z['k'])
            record=dict(key=t['key'],d=t['d'],step=i,action=op,unit=j,mode=b,lane=lane,
                target=z['g'][j],plan_mode=z['p'][0][j],plan_lane=z['p'][1],
                request='.' if not pulse else pulse[2],subject='.' if not pulse else pulse[0],
                approval='.' if not offer else offer[2],reason=reason,permit=t['permit'],n_pass=len(e['passed']),
                mismatch=int(mismatch),blocked=int(blocked),budget_short=int(not y[3] and need>z['left']),
                new_invalid=int(not ok(z['g'],z['p'],t['permit']) and ok(pre,before,t['permit'])),
                old_valid=int(ok(pre,before,t['permit'])),after_user_valid=int(not old),
                streak=count,gap=gap or 0,age=i-latest[j] if j in latest else -1,truth=symbols(y),**scores,
                global_two=int(len(last)==2 and all(v for _,v in last)) if op=='write' else '.',
                same_two=int(len(last)==2 and last[0][0]==j and all(v for _,v in last)) if op=='write' else '.')
            trace.append(record)
            # Persistent overhead when W, G, P, Q, K and clock are supplied by the interface.
            cost['history_json_bytes'].append(len(dump(z['h']).encode()))
            cost['previous_plan_json_bytes'].append(len(dump(z['l']).encode()))
            cost['past_events_json_bytes'].append(len(dump([allowed_prior(t,v) for v in hist[:-1]]).encode()))
            cost['previous6_json_bytes'].append(len(dump([allowed_prior(t,v) for v in hist[:-1][-6:]]).encode()))
            cost['ledger_json_bytes'].append(len(dump([z['h'],z['k'],z['l']]).encode()))
            cost['full_state_json_bytes'].append(len(dump([z['g'],z['p'],z['h'],z['k'],z['q'],z['w']]).encode()))
            if (y[2] or y[4] or record['new_invalid']) and len(examples)<40:examples.append(record)
        summary.append(dict(key=t['key'],domain=DOM[t['d']],passes=len(events[-1]['passed']),
          requests=sum(bool(e['user']) for e in events),plans=sum(bool(e['offer']) for e in events),
          simultaneous=sum(bool(e['user'] and e['offer']) for e in events),received=len(latest)))
    assert not inputs
    write(OUT/'trace.csv',trace);write(OUT/'episodes.csv',summary)
    write(OUT/'cost.csv',[dict(measure=k,n=len(v),median=np.median(v),p95=np.quantile(v,.95)) for k,v in cost.items()])
    print('Events, positive readings',len(trace),[sum(a['truth'][i]=='1' for a in trace) for i in range(5)])
def extension():
    # Same G, P, W, time, certificates and current action. Vary change and write chronology only.
    bank=list(variants());proof=[]
    for t in topics():
        c=next(c for c in blocks(t) if c['block']==1)
        j=c['j'];b=1-t['bits'][j];c=dict(c,act=b,w=b,step=29)
        bases=set();pairs=[]
        for q,post in [(0,0),(2,0),(2,1)]:
            v=(q,post,0,t['bits'][j],0,0,t['permit'],0)
            u,es=build(t,c,v);z,y=classify(u,es)
            bases.add(observation(u,es,z,'GPQKLA'))
            d1=y[2];es.append(dict(user=None,offer=None,action=['write',j,b,0]))
            _,y2=classify(u,es);pairs.append((d1,y2[2]))
            proof.append(dict(key=t['key'],state=z['h'][j],current=d1,next=y2[2],unit=j,mode=b))
        assert len(bases)==1 and pairs==[(0,0),(0,1),(1,1)]
    write(OUT/'continuation.csv',proof)
if __name__=='__main__':verify();run();extension()
