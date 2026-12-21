"""Chronological, paired streams. Deployment code cannot access the scenario identity."""
import argparse, hashlib, json, csv, time
from collections import deque
from itertools import product
import numpy as np
from cases6 import OUT, X, L, load, emit, save, GROUPS
from engine import (METHODS, BUDGETS, ONLINE, HARD, BOTH, OLD, IDEAL, POOL, ALL, MASK,
                    POPCOUNT, BIT_ID, Belief, Adaptive, optimize, explore, stopping_risk)

SEG=128
PHASES=(('B',.5),('N',.5),('N',.8),('P',.8),('P',.2),('B',.5))
T=SEG*len(PHASES)
N=32
NAMES=('success','utility','tests','restore','undo','miss','p_start','p_end','brier_start',
       'brier_end','overconfident_miss','explored','audit_extra','reported','true_rate')
NEW_PHASES=(('B',.5),('F',.65),('V',.65),('V',.25),('F',.85),('B',.5))
FILTERS=('fast','slow','mix','mix_robust','surprise','partial','partial_ex')
CONFIGS={
 'primary':(METHODS,0,1.,0.,0.),
 'delay16':((ONLINE,BOTH),16,1.,0.,0.),
 'delay64':((ONLINE,BOTH),64,1.,0.,0.),
 'quarter':((ONLINE,BOTH),0,.25,0.,0.),
 'no_labels':((ONLINE,BOTH),0,0.,0.,0.),
 'audit10':((ONLINE,BOTH),0,1.,.1,0.),
 'audit100':((ONLINE,BOTH),0,1.,1.,0.),
 'adaptive':(FILTERS,0,1.,0.,0.),
 'fresh_adaptive':(FILTERS,0,1.,0.,0.),
 'fresh':(METHODS,0,1.,0.,0.),
 'blind':((OLD,POOL,ONLINE,HARD,BOTH,IDEAL),0,1.,0.,.25)
}

def generate(data,blind=0.,fresh=False):
    groups={g:np.array([i for i,r in enumerate(data) if r['group']==g]) for g in (GROUPS+('F','V') if fresh else GROUPS)}
    allm=np.array([r['mask'] for r in data])
    q={g:np.bincount(allm[ids],minlength=256)/len(ids) for g,ids in groups.items()}
    dr=np.stack([np.random.default_rng((75920 if fresh else 62170)+i).random((T,7)) for i in range(N)],axis=1)
    idx=np.empty((T,N),dtype=int)
    refs=[]
    for j,(g,rate) in enumerate(NEW_PHASES if fresh else PHASES):
        z=slice(j*SEG,(j+1)*SEG)
        a=dr[z]
        def sample(group):
            return groups[group][(a[:,:,1]*len(groups[group])).astype(int)]
        mix=blind if j else 0
        index=np.where(a[:,:,0]<rate,np.where(a[:,:,2]<mix,sample('H'),sample(g)),sample('R'))
        idx[z]=index
        refs.append((rate,(1-mix)*q[g]+mix*q['H']))
    return idx,dr,refs,q['B']

def deploy(plans,oracle):
    """Reveal a single bit only for those that pay for it. Stop on first alarm."""
    seen=np.zeros(len(plans.direct),dtype=int)
    hit=np.zeros_like(seen)
    for unit in plans.order.T:
        ask=(hit==0)&(unit!=0)
        seen[ask]|=unit[ask]
        hit[ask]=oracle(ask,unit[ask])
    return seen,hit,plans.direct|(hit!=0)

def text_order(plan,observed):
    return [X[BIT_ID[a]] for a in plan if a and (observed & int(a))]

def simulate(data,config,log=False,override=None,decay=.97):
    methods,delay,visibility,audit,blind=CONFIGS[config]
    index,draws,refs,train=generate(data,blind,config.startswith('fresh'))
    adaptive=config.endswith('adaptive')
    if override is not None: index=override
    slots=list(product(methods,BUDGETS,range(N)))
    am=np.array([x[0] for x in slots])
    b=np.array([x[1] for x in slots])
    which=np.array([x[2] for x in slots])
    informed=am==IDEAL
    bel=Adaptive(train,am) if adaptive else Belief(train,am,decay)
    pending=deque()
    masks=np.array([r['mask'] for r in data])
    successes=np.array([[r['keep']['success'],r['restore']['success']] for r in data],dtype=bool)
    undos=np.array([r['restore']['undo'] for r in data],dtype=bool)
    all_stats=np.empty((T,len(slots),len(NAMES)),dtype=np.float32)
    events=[]
    log_ix=np.flatnonzero((which==0)&(b==4)&np.isin(am,[ONLINE,HARD,BOTH])) if log else []
    for t in range(T):
        p,q=bel.get()
        if informed.any():
            # Only this reference arm is told the distribution of the current segment.
            p[informed],q[informed]=refs[t//SEG]
        z=draws[t,which]
        plan=optimize(p,q,b,bel.radius)
        plan,exploring=explore(plan,b,z[:,3],z[:,4],bel.explore)
        # The current trial is joined only after the plan has been fixed.
        cur=index[t,which]
        def single(ask,bit):
            return masks[cur[ask]]&bit
        seen,hit,restore=deploy(plan,single)
        end=stopping_risk(p,q,seen,hit)
        tests=POPCOUNT[seen]
        assert np.all(tests+restore<=b)
        success=successes[cur,restore.astype(int)]
        undo=restore&undos[cur]
        bad=~successes[cur,0]
        miss=bad&~restore
        # Only when terminal acceptance arrives can the learner use this identity.
        response=(z[:,5]<visibility)
        if adaptive:response[bel.partial]=False
        inferred=(success==restore)&response
        assert np.array_equal(inferred,bad&response)
        audited=(z[:,6]<audit)&response
        if adaptive:audited|=(am=='surprise')&response&(~restore)&(~success)&(end<.25)
        extra=audited*(8-tests)
        delivered_seen=np.where(response,np.where(audited,ALL,seen),0)
        delivered_hits=np.where(response,hit,0)
        delivered_hits[audited]=masks[cur[audited]]
        if adaptive:
            delivered_seen[bel.partial]=seen[bel.partial]
            delivered_hits[bel.partial]=hit[bel.partial]
        pending.append((inferred,delivered_seen,delivered_hits,response))
        utility=success.astype(float)-.02*(tests+extra)-.04*restore-.20*undo
        metrics=(success,utility,tests,restore,undo,miss,p,end,(p-bad)**2,(end-bad)**2,
                 miss&(end<.05),exploring,extra,response,bad)
        all_stats[t]=np.stack(metrics,axis=1)
        for ix in log_ix:
            events.append(dict(t=t,arm=am[ix],id=data[cur[ix]]['id'],p=float(p[ix]),risk=float(end[ix]),
                          q_hash=hashlib.sha256(q[ix].tobytes()).hexdigest(),tests=text_order(plan.order[ix],seen[ix]),
                          alarm=bool(hit[ix]),restore=bool(restore[ix]),success=bool(success[ix]),net=float(utility[ix]),
                          learned_through=t-delay-1,exploration=bool(exploring[ix])))
        if len(pending)>delay:
            bel.feedback(*pending.popleft())
        else:
            empty=np.zeros(len(am),dtype=bool)
            bel.feedback(empty,empty.astype(int),empty.astype(int),empty)
    return all_stats.reshape(T,len(methods),len(BUDGETS),N,len(NAMES)),events

def summarize(data,config,stats):
    means=[]; pairs=[]; blocks=[]; calib=[]
    methods=CONFIGS[config][0]
    intervals={'full':slice(0,T),'shift':slice(SEG,SEG*5)}
    intervals.update({f's{j+1}':slice(SEG*j,(j+1)*SEG) for j in range(6)})
    for tag,span in intervals.items():
        v=stats[span]
        avg=v.mean(axis=0,dtype=float)
        for i,method in enumerate(methods):
            for j,b in enumerate(BUDGETS):
                keys=dict(scenario=config,window=tag,arm=method,budget=b)
                sample=avg[i,j]
                vals=dict(zip(NAMES,sample.mean(axis=0)))
                arr=v[:,i,j]
                end=arr[:,:,NAMES.index('p_end')].reshape(-1)
                real=arr[:,:,-1].reshape(-1)
                bins=np.minimum(9,(end*10).astype(int))
                ece=0.
                for k in range(10):
                    chosen=bins==k
                    if not chosen.any():continue
                    mean=float(end[chosen].mean(dtype=float))
                    freq=float(real[chosen].mean(dtype=float))
                    ece+=float(chosen.mean())*abs(mean-freq)
                    if tag=='shift':
                        calib.append(dict(**keys,bin=k,n=int(chosen.sum()),pred=mean,observed=freq))
                means.append(dict(**keys,**vals,ece=ece))
                if tag in ('shift','full') or config=='primary':
                    for seed,s in enumerate(sample):
                        pairs.append(dict(**keys,seed=(75920 if config.startswith('fresh') else 62170)+seed,**{k:s[NAMES.index(k)] for k in
                                       ('success','utility','brier_end','miss','undo','tests')}))
    for t in range(0,T,32):
        avg=stats[t:t+32].mean(axis=(0,3),dtype=float)
        for i,method in enumerate(methods):
            for j,b in enumerate(BUDGETS):
                blocks.append(dict(scenario=config,phase=t//SEG+1,offset=t%SEG,arm=method,budget=b,
                                  **dict(zip(NAMES,avg[i,j]))))
    return means,pairs,blocks,calib

def run(check=False,configs=CONFIGS):
    data=load(OUT/'cases.jsonl')+load(OUT/'fresh.jsonl')
    for config in configs:
        then=time.perf_counter()
        stats,events=simulate(data,config,config in ('primary','fresh'))
        if events:emit(OUT/('trace.jsonl' if config=='primary' else 'trace_fresh.jsonl'),events,check)
        parts=summarize(data,config,stats)
        sub=OUT/config
        if not check:sub.mkdir(exist_ok=True)
        for name,items in zip(('summary','seeds','blocks','calibration'),parts):
            save(sub,name+'.csv',items,check)
        print(config,'completed in',round(time.perf_counter()-then,2),flush=True)
        for z in parts[0]:
            if z['window']=='shift' and z['budget']==4:
                print(z['arm'],*[round(z[k],4) for k in ('success','utility','brier_end','miss','undo','tests')],flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    ap.add_argument('--config',nargs='+',choices=CONFIGS)
    args=ap.parse_args()
    run(args.check,args.config or CONFIGS)
