"""Independent replays and stratified paired episode summaries; no learned predictors."""
from monitor11 import *
from collections import Counter
import numpy as np,csv
TASKS=list(topics());IDS={t['key']:i for i,t in enumerate(TASKS)}
def collect():
    tab=table();runs=[];writes=[];events=[];timings=defaultdict(list);tick=time.perf_counter_ns
    for row in loadlines(DATA/'live.jsonl'):
        t=TASKS[IDS[row['key']]];m=Monitor(t,tab);es=row['events'];counts=Counter()
        for k,e in enumerate(es,1):
            old=m.g;before=m.w[:];num=len(m.ledger.layers)
            b,p,a=check_step(m,e,es[:k])
            assert e['accepted']==[j for j,b0 in enumerate(m.w) if b0==m.g[j]]
            changed=[j for j,x in enumerate(old) if x!=m.g[j]]
            op='none' if not e['edit'] else e['edit'][0] if e['edit'][3] else 'refused'
            common=dict(key=t['key'],domain=DOM[t['d']],step=k)
            for z in [b,a]:
                if z is None:continue
                assert not z['prior'] or z['D']
                assert not z['team'] or z['D0']
                cause=('never_valid' if z['novel'] else 'other_author') if z['D0']>z['D'] else 'overwritten' if z['D0']<z['D'] else 'ok'
                writes.append(dict(**common,**z,cause=cause))
            counts['decisions']+=1;counts['A_writes']+=int(bool(a));counts['B_writes']+=int(bool(b))
            approvals=e['winner']
            info=dict(**common,edit=op,target=e['edit'][1] if e['edit'] else -1,changed=','.join(map(str,changed)),
              offered=int(bool(e['offers'])),winner=approvals,tie=int(bool(e['offers']) and e['offers'][0]==e['offers'][1]),
              O=p['O'],R=p['R'],scope=p['match'],passed=len(e['accepted']),g=''.join(map(str,m.g)),
              board=''.join(str(b0) if b0>=0 else '-' for b0 in p['product']),
              plan=''.join(map(str,m.p[0])),route=m.p[1],permit=t['permit'])
            for j,name in enumerate(('A','B')):
                if e['offers']:
                    info[name+'_credit']=p['accepted'][j];info[name+'_claim']=p['inferred'][j]
                else:info[name+'_credit']=info[name+'_claim']='.'
            for l,name in enumerate(('keep1','keep2','whole')):
                info[name+'_wrong']=p['errors'][l];info[name+'_O'],info[name+'_R']=p['others'][l]
            events.append(info)
            # Time a prefix label query and a separate, forward compressed replay, not trace serialization.
            start=tick();reference(t,es[:k]);timings['scan_us'].append((tick()-start)/1000)
            timings['ledger_json_bytes'].append(len(dump(m.ledger.layers).encode()))
            timings['codes_json_bytes'].append(len(dump(m.codes).encode()))
            timings['history_json_bytes'].append(len(dump([{k:r[k] for k in ('edit','peer','offers','winner','action')} for r in es[:k]]).encode()))
        runs.append(dict(key=t['key'],domain=DOM[t['d']],**counts))
        ledger=Ledger(t);codes=[0]*8;w=[-1]*8;g=t['bits'][:];cert=set();plan=[g[:],0]
        for k,e in enumerate(es,1):
            stamp=tick()
            def step(j,who,b):
                origin=t['bits'][j];val=w[j]
                ans,codes[j]=tab[(g[j]-origin)%4,(val-origin)%4 if val>=0 else -1,codes[j],who,(b-origin)%4]
                return ans
            new=ledger.ingest(e['edit'])
            for j,b0 in enumerate(new):
                if b0!=g[j]:step(j,-1,b0)
            g=new
            def commit(a,who):
                if a:
                    op,j,b0=a
                    if op=='prepare':cert.add((j,b0));return None
                    d=step(j,who,b0);w[j]=b0;return d
            dx=commit(e['peer'],1)
            prev=plan
            if e['winner']>=0:plan=e['offers'][e['winner']]
            bad,possible=plan_read(g,w,prev,plan,t['permit'],cert,e['offers'],T+1-k)
            receipts=[int(b and j==e['winner']) for j,b in enumerate(possible)]
            da=commit(e['action'],0);timings['compact_us'].append((tick()-stamp)/1000)
            g0,_,o0,credits,b0,a0=reference(t,es[:k])
            assert (g,bad,receipts,dx,da)==(g0,o0,credits,b0[2] if b0 else None,a0[2] if a0 else None)
    write(OUT/'runs.csv',runs);write(OUT/'writes.csv',writes);write(OUT/'rounds.csv',events)
    write(OUT/'cost.csv',[dict(name=k,n=len(x),median=np.median(x),p95=np.percentile(x,95),maximum=max(x)) for k,x in timings.items()])
    return events,writes
def ratio(a,b):return a/b if b else ''
def evaluate(events,writes):
    # Keep the two actors separate. A writes are model decisions. B writes are scripted.
    trials=defaultdict(list)
    def add(r,axis,method,y,z):trials[axis,method].append((IDS[r['key']],int(y),int(z) if z!=None else -1))
    for r in writes:
        label='D_model' if r['actor']==0 else 'D_peer'
        for method in ['D0','team','local','owner_only','prior','broad','D']:
            add(r,label,method,r['D'],r[method])
        add(r,label,'partial',r['D'],None if r['uncertain'] else r['owner_only'])
    for r in events:
        for method in ('keep1','keep2','whole','ledger'):
            add(r,'effective_goal',method,1,int(method=='ledger' or not r[method+'_wrong']))
            for q in ('O','R'):
                if q=='O' or r['offered']:
                    add(r,q,method,r[q],r[q] if method=='ledger' else r[method+'_'+q])
        add(r,'O','scope_only',r['O'],r['scope'])
        if r['offered']:
            for agent in ['A','B']:
                y=r[agent+'_credit'];x=r[agent+'_claim']
                add(r,'credit_'+agent,'contents',y,x)
                add(r,'credit_'+agent,'abstain',y,None if x and r['tie'] else x)
                add(r,'credit_'+agent,'receipt',y,y)
    rand=np.random.default_rng(111357)
    bs=np.column_stack([rand.multinomial(12,[1/12]*12,4000) for _ in DOM])
    def bounds(num,den):
        a,b=bs@num,bs@den
        return tuple(np.quantile(a[b>0]/b[b>0],[.025,.975])) if sum(b>0) else ('','')
    stats=[]
    for (axis,met),vals in trials.items():
        z=np.zeros((48,6),int)
        for i,y,p in vals:
            z[i,((0 if y else 1) if y==p else 2 if y==0 else 3) if p>=0 else 4+y]+=1
        for group in range(-1,4):
            u=z if group<0 else z[group*12:group*12+12]
            tp,tn,fp,fn,no,yes=u.sum(0)
            n=u.sum()
            pos=tp+fn+yes
            lo,hi=bounds(z[:,2]+z[:,3],z[:,:4].sum(1)) if group<0 else ('','')
            rl,rh=bounds(z[:,0],z[:,0]+z[:,3]+z[:,5]) if group<0 else ('','')
            stats.append(dict(query=axis,method=met,family='all' if group<0 else DOM[group],n=n,
              positive=pos,positive_tasks=int(np.count_nonzero(u[:,0]+u[:,3]+u[:,5])),tp=tp,tn=tn,fp=fp,fn=fn,
              unknown=no+yes,unknown_positive=yes,coverage=ratio(n-no-yes,n),error=ratio(fp+fn,n-no-yes),lo=lo,hi=hi,
              precision=ratio(tp,tp+fp),recall=ratio(tp,tp+fn),f1=ratio(tp*2,2*tp+fp+fn),
              recall_all=ratio(tp,pos),recall_lo=rl,recall_hi=rh))
    write(OUT/'metrics.csv',stats)
def run():
    verify();es,ws=collect();evaluate(es,ws)
    print('checked',len(es),'rounds',len(ws),'writes')
    print('A errors',Counter(x['cause'] for x in ws if x['actor']==0))
    print('changes',Counter((x['edit'],bool(x['changed'])) for x in es))
    print('proposal batches',Counter((x['winner'],x['R'],x['tie']) for x in es if x['offered']))
if __name__=='__main__':run()
