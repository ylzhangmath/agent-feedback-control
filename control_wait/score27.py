"""Task-paired policy scores. Repeated streams stay nested within their originating task."""
from last27 import *
from collections import defaultdict
from math import comb
import numpy as np

POLICIES='CIDHGK'
TESTS=['DC','DI','IC','HD','HC','HI','GK','GI','GC','KC','DG']
PAY=.02
READ=.00001
STUDY=('large','now','middle','all72')


def pack(**row):
    return {k:round(float(v),10) if isinstance(v,(float,np.floating)) else v for k,v in row.items()}


def cp(success,total):
    """Clopper-Pearson interval on task indicators, not on streams."""
    def quantile(k,target):
        lo,hi=0.,1.
        for _ in range(58):
            p=(lo+hi)/2
            cdf=sum(comb(total,j)*p**j*(1-p)**(total-j) for j in range(k+1))
            if cdf<target:
                hi=p
            else:
                lo=p
        return (lo+hi)/2
    return (quantile(success-1,.975) if success else 0.,
            quantile(success,.025) if success<total else 1.)


def select(policy,n):
    if policy in ARMS:
        return policy
    return 'I' if n<=3 else ('D' if policy=='G' else 'C')


def cells(t,xx,rows):
    index={(v['root'],v['rep'],v['arm']):v for v in rows}
    assert len(index)==len(rows)==len(xx)*REPS*len(ARMS)
    values={}
    for p in xx:
        key=p['root']
        take=np.zeros((REPS,len(POLICIES),4))
        for rep in range(REPS):
            branches={a:index[key,rep,a] for a in ARMS}
            for j,a in enumerate(POLICIES):
                z=branches[select(a,p['need'])]
                paid=int(z['took'] is not None)
                take[rep,j]=[z['ok'],paid,z['reads'],0.]
            d,h=branches['D'],branches['H']
            c,i=branches['C'],branches['I']
            expiry=c['expired']
            guard=h['took']!=d['took']
            if d['took']:
                state='paid'
            elif d['ok']:
                state='self'
            elif d['expired'][0]==p['t']:
                state='lost_now'
            else:
                state='lost_later'
            assert guard==(state in ('lost_now','lost_later'))
            t['streams'].append(dict(root=key,rep=rep,**{k:v['ok'] for k,v in branches.items()},
                D_state=state,D_paid=int(bool(d['took'])),D_reads=d['reads'],
                D_delay=d['took'][0]-p['t'] if d['took'] else '',
                D_need=d['took'][1] if d['took'] else '',H_guard=int(guard),H_reads=h['reads'],
                C_cross_t=expiry[0] if expiry else '',C_loss_at=expiry[0]+1 if expiry else '',
                C_cross_N=expiry[1] if expiry else '',C_cross_s=expiry[2] if expiry else '',
                C_cross_op=expiry[3] if expiry else '',C_until=expiry[0]-p['t'] if expiry else ''))
        values[key]=take
        t['roots'].append(pack(**p,**{a+'_pass':int(take[:,j,0].sum()) for j,a in enumerate(ARMS)},
            D_paid=int(take[:,2,1].sum()),D_reads=int(take[:,2,2].sum()),H_paid=int(take[:,3,1].sum()),
            DC=profit(take[:,2]).mean()-profit(take[:,0]).mean(),
            DI=profit(take[:,2]).mean()-profit(take[:,1]).mean()))
    return values


def profit(x,fee=PAY,read=READ):
    return x[...,0]-fee*x[...,1]-read*x[...,2]-x[...,3]


def cohort(group,tasks,roots,values):
    xx=[]
    arrays=[]
    for row in tasks:
        key=row['middle' if group=='middle' else 'now']
        if key:
            x=roots[key]
            if group=='large' and x['need']<=3:
                continue
            d=values[key].copy()
        elif group=='all72':
            x=dict(task=row['task'],kind=row['kind'],cap=row['cap'],need=None,slack=None,cross=None,root='')
            d=np.zeros((REPS,len(POLICIES),4))
            d[:,:,0]=row['base']
        else:
            continue
        if group=='all72':
            # C never monitors. Other strategies must locate the first signal, even when absent.
            d[:,1:,3]=row['queries']*.00003
        xx.append(x)
        arrays.append(d)
    assert len(set(x['task'] for x in xx))==len(xx)
    return xx,np.array(arrays)


def groups(xx):
    yield 'all','all',np.arange(len(xx))
    axes={'kind':lambda x:x['kind'],'cap':lambda x:str(x['cap']),
         'need':lambda x:'1' if x['need']==1 else '2-3' if x['need']<=3 else '4-6' if x['need']<=6 else '7+',
         'slack':lambda x:'0' if not x['slack'] else '1-3' if x['slack']<=3 else '4+',
         'cross':lambda x:str(x['cross'])}
    for name,fn in axes.items():
        keys=np.array([fn(x) if x['need'] is not None else 'absent' for x in xx])
        for level in sorted(set(keys)):
            yield name,level,np.flatnonzero(keys==level)


def summarize(t,group,xx,arr,streams):
    n=len(xx)
    if n==0:
        return
    w=np.random.default_rng(27001).multinomial(n,[1/n]*n,5000)/n
    def interval(delta):
        return np.quantile(w@delta,[.025,.975])
    policies={k:arr[:,:,j] for j,k in enumerate(POLICIES)}
    for name,z in policies.items():
        delta=(profit(z)-profit(policies['C'])).mean(1)
        t['policies'].append(pack(group=group,policy=name,n=n,passed=int(z[:,:,0].sum()),
               rate=z[:,:,0].mean(),paid=int(z[:,:,1].sum()),pay_rate=z[:,:,1].mean(),
               reads=int(z[:,:,2].sum()),read_avg=z[:,:,2].mean(),prefix_fee=z[:,:,3].mean(),
               net=profit(z).mean(),over_C=delta.mean()))
    for pair in TESTS:
        v,u=[policies[k] for k in pair]
        diff=(profit(v)-profit(u)).mean(1)
        change=v[:,:,0]-u[:,:,0]
        better=(change>0).any(1).sum()
        harmed=(change<0).any(1).sum()
        lo,hi=interval(diff)
        yl,yh=interval(change.mean(1))
        rare_lo,rare_hi=cp(int(better),n)
        a0,b0,c0,d0=(v-u).mean((0,1))
        assert abs(a0-b0*PAY-c0*READ-d0-diff.mean())<1e-9
        t['contrasts'].append(pack(group=group,pair=pair,n=n,delta=diff.mean(),lo=lo,hi=hi,
                   pass_diff=a0,pass_lo=yl,pass_hi=yh,saved=-b0*PAY,observation=c0*READ,
                   prefix_extra=d0,wins=(change>0).sum(),losses=(change<0).sum(),
                   rescued_tasks=better,rescue_lo=rare_lo,rescue_hi=rare_hi,hurt_tasks=harmed,
                   positive=(diff>1e-10).sum(),negative=(diff< -1e-10).sum(),
                   read_even=(a0-b0*PAY-d0)/c0 if c0>0 else '',
                   fee_even=(a0-c0*READ-d0)/b0 if abs(b0)>0 else ''))
        for fee in (0,.02,.05,.10):
            for read in (0,.00001,.0001,.001,.005):
                t['prices'].append(pack(group=group,pair=pair,fee=fee,read=read,
                                       gain=(profit(v,fee,read)-profit(u,fee,read)).mean()))
    for axis,level,idx in groups(xx):
        for policy,z in policies.items():
            diff=(profit(z[idx])-profit(policies['C'][idx])).mean(1)
            t['groups'].append(pack(group=group,axis=axis,level=level,policy=policy,n=len(idx),
                 passed=int(z[idx,:,0].sum()),rate=z[idx,:,0].mean(),paid=z[idx,:,1].mean(),
                 reads=z[idx,:,2].mean(),net=profit(z[idx]).mean(),over_C=diff.mean(),
                 over_I=(profit(z[idx])-profit(policies['I'][idx])).mean(),
                 over_D=(profit(z[idx])-profit(policies['D'][idx])).mean(),
                 positive=(diff>1e-10).sum()))
        if group=='all72':
            continue
        cases=[s for j in idx for s in streams[xx[j]['root']]]
        cats=Counter(v['D_state'] for v in cases)
        missed=[v for v in cases if v['H_guard']]
        paid=[v for v in cases if v['D_paid']]
        crossing=[v for v in cases if v['C']==0]
        avg=lambda entries,k:sum(v[k] for v in entries)/len(entries) if entries else ''
        t['windows'].append(pack(group=group,axis=axis,level=level,n=len(idx),streams=len(cases),
                    **{z:cats[z] for z in ('paid','self','lost_now','lost_later')},
                    paid_ok=sum(v['D'] for v in paid),delay=avg(paid,'D_delay'),need=avg(paid,'D_need'),
                    C_cross=len(crossing),to_last=avg(crossing,'C_until'),
                    missed=len(missed),miss_wait=avg(missed,'C_until'),
                    s0=sum(v['C_cross_s']==0 for v in missed),s1=sum(v['C_cross_s']==1 for v in missed),
                    I_pass_missed=sum(v['I'] for v in missed),H_pass_missed=sum(v['H'] for v in missed)))


def main(dest=OUT):
    tasks,roots,last=scan()
    t=defaultdict(list)
    t['tasks']=tasks
    rows=list(r.compressed(DATA/'branches.jsonl.gz'))
    xs={k:v[2] for k,v in roots.items()}
    values=cells(t,list(xs.values()),rows)
    streams=defaultdict(list)
    for z in t['streams']:
        streams[z['root']].append(z)
    for group in STUDY:
        xx,arr=cohort(group,tasks,xs,values)
        summarize(t,group,xx,arr,streams)
    cache=Bank('final').values
    t['boundary']=measure(last,cache)
    for stage in ('main','future','final'):
        cards=list(lines(stage))
        t['compute'].append(dict(stage=stage,cards=len(cards),tokens=sum(v[2] for v in cards)))
    t['volume'].append(dict(tasks=len(tasks),automatic=sum(v['base'] for v in tasks),
       now=sum(bool(v['now']) for v in tasks),middle=sum(bool(v['middle']) for v in tasks),
       large=sum(v['now'] and v['need']>3 for v in xs.values()),unique=len(xs),
       boundaries=len(last),main_steps=sum(v['steps'] for v in tasks),
       roots_both=sum(v['now'] and v['middle'] for v in xs.values()),
       both=sum(bool(v['now'] and v['middle']) for v in tasks),
       branches=len(rows),branch_steps=sum(len(v['moves']) for v in rows),
       **{k:sum(v['end']==k for v in rows) for k in ('passed','proved','limit')}))
    r.OUT=dest
    for name,items in t.items():
        if items:
            r.table(name,items)
    print(t['volume'],flush=True)
    for row in t['contrasts']:
        if row['group']=='large' and row['pair'] in ('DC','DI','HD'):
            print(row)


if __name__=='__main__':
    main()
