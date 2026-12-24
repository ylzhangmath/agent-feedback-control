"""Pre-specified paired contrasts. Each row in a policy arm is one independent task."""
from collections import defaultdict
from math import comb
import numpy as np
from readout import ARMS
from scores import packed

PAIRS=[('forecast','rule'),('forecast','keep'),('rule','keep'),('fixed','keep'),
       ('last','keep'),('forecast','fixed'),('rule','fixed'),('reserve','rule'),
       ('now','wait'),('now','check'),('now','keep'),('wait','keep'),('check','keep')]


def lower(k,n,p):
    """Clopper-Pearson lower limit, obtained by exact binomial tail inversion."""
    if k==0:
        return 0.
    a,b=0.,1.
    for _ in range(60):
        x=(a+b)*.5
        tail=sum(comb(n,j)*x**j*(1-x)**(n-j) for j in range(k,n+1))
        if tail<p:
            a=x
        else:
            b=x
    return (a+b)/2


def upper(k,n,p):
    return 1-lower(n-k,n,p)


def weights(rows):
    n=len(rows)
    gen=np.random.default_rng(24001)
    w=np.zeros((10000,n),int)
    for kind,cap in sorted(set((v['kind'],v['cap']) for v in rows)):
        ix=[i for i,v in enumerate(rows) if (v['kind'],v['cap'])==(kind,cap)]
        assert len(ix)==12
        w[:,ix]=gen.multinomial(len(ix),[1/len(ix)]*len(ix),size=len(w))
    assert np.all(w.sum(1)==n)
    return w/n


def vec(rows,key):
    return np.array([v[key] for v in rows],float)


def bound(arm):
    if arm=='keep':
        return 0.
    return .02+99*(.00003 if arm in ('forecast','reserve','now','wait','check') else .00001)


def compare(left,right,boot,tables):
    assert [v['key'] for v in left]==[v['key'] for v in right]
    n=len(left)
    a,b=left[0]['mode'],right[0]['mode']
    label=dict(a=a,b=b)
    change=vec(left,'changed')-vec(right,'changed')
    monitor=vec(left,'monitor')-vec(right,'monitor')
    ds=vec(left,'success')-vec(right,'success')
    d=vec(left,'net')-vec(right,'net')
    assert np.allclose(d,ds-.02*change-monitor)
    win=int((ds>0).sum())
    lose=int((ds<0).sum())
    lo=lower(win,n,.0125)-upper(lose,n,.0125)
    hi=upper(win,n,.0125)-lower(lose,n,.0125)
    diff=np.quantile(boot@d,[.025,.975])
    success=np.quantile(boot@ds,[.025,.975])
    tables['comparisons'].append(packed(**label,n=n,win=win,lose=lose,same=n-win-lose,
                    success=ds.mean(),success_lo=success[0],success_hi=success[1],
                    net=d.mean(),boot_lo=diff[0],boot_hi=diff[1],
                    conservative_lo=lo-bound(a),conservative_hi=hi+bound(b),
                    loss_upper=upper(lose,n,.05),delta_paid=change.sum(),
                    equal_path=sum(x['path']==y['path'] for x,y in zip(left,right))))
    for fee in [0.,.01,.02,.05,.10]:
        tables['prices'].append(packed(**label,fee=fee,net=avg(ds-monitor-fee*change),
                               no_monitor=avg(ds-fee*change),
                               residual=avg(ds-monitor-fee*change+.25*(vec(left,'fraction')-vec(right,'fraction'))),
                               break_even=(ds.sum()-monitor.sum())/change.sum() if change.sum()!=0 else ''))
    for axis in ['kind','cap','paid','timing']:
        def subset(x,y):
            if axis=='timing':
                return ('same' if x['t']==y['t'] else 'only_a' if not y['t'] else 'only_b' if not x['t']
                        else 'earlier_a' if x['t']<y['t'] else 'earlier_b')
            if axis=='paid':
                return str(x['changed'])+'_'+str(y['changed'])
            return x[axis]
        groups=defaultdict(list)
        for i,(x,y) in enumerate(zip(left,right)):
            groups[subset(x,y)].append(i)
        for g,ids in groups.items():
            tables['slices'].append(packed(**label,axis=axis,group=g,n=len(ids),wins=(ds[ids]>0).sum(),
                losses=(ds[ids]<0).sum(),success=avg(ds[ids]),net=avg(d[ids]),no_monitor=avg(ds[ids]-.02*change[ids])))


def avg(x):
    return np.mean(x) if len(x) else np.nan


def study(tables):
    byarm={a:[v for v in tables['policies'] if v['mode']==a] for a in ARMS}
    boot=weights(byarm['keep'])
    for arm,vs in byarm.items():
        assert len(vs)==72
        queries=vec(vs,'reads')
        u=vec(vs,'net')
        ts=vec(vs,'t')
        gain=vec(vs,'delta')
        paid=vec(vs,'changed')
        tables['summary'].append(packed(mode=arm,n=len(vs),changed=paid.sum(),
            t_median=np.median(ts[ts>0]) if ts.any() else '',successes=vec(vs,'success').sum(),
            success=vec(vs,'success').mean(),wins=(gain>0).sum(),losses=(gain<0).sum(),
            paid_equal=((paid>0)&(gain==0)).sum(),queries=queries.sum(),scores=vec(vs,'scores').sum(),
            monitor=vec(vs,'monitor').sum(),cost=vec(vs,'cost').mean(),net=u.mean(),
            terminal=vec(vs,'fraction').mean(),steps=vec(vs,'steps').sum(),tokens=vec(vs,'tokens').sum(),
            prevented=sum(bool(x['breach']) and not y['breach'] for x,y in zip(byarm['keep'],vs)),
            delayed=sum(0<x['breach']<y['breach'] for x,y in zip(byarm['keep'],vs))))
    for a,b in PAIRS:
        compare(byarm[a],byarm[b],boot,tables)
    for arm in ('forecast','rule','fixed','last','now','wait','check','reserve','unique_writes'):
        groups=defaultdict(list)
        for z in tables['branches']:
            if arm=='unique_writes':
                if z['action']!='write':
                    continue
            elif arm not in z['modes'].split('|'):
                continue
            for axis in ['all','kind','cap','zone','stage','signal','original']:
                key=z['proposal']
                if key not in ('consult','reopen'):
                    key='other'
                g='all' if axis=='all' else key if axis=='original' else z[axis]
                groups[axis,g].append(z)
        for (axis,g),vs in groups.items():
            y=vec(vs,'delta')
            local=y-.02
            tables['point_groups'].append(packed(mode=arm,axis=axis,group=g,n=len(vs),
                 tasks=len(set(z['key'] for z in vs)),win=(y>0).sum(),lose=(y<0).sum(),tie=(y==0).sum(),
                 delta1=vec(vs,'delta1').mean(),delta6=vec(vs,'delta6').mean(),
                 terminal_items=vec(vs,'terminal_items').mean(),terminal=y.mean(),local_net=local.mean(),
                 cost_if_act=np.maximum(-local,0.).mean(),miss_if_keep=np.maximum(local,0.).mean()))
    for i,root in enumerate(byarm['keep']):
        row={a:vs[i] for a,vs in byarm.items()}
        p,b=row['forecast'],row['rule']
        now,wait=row['now'],row['wait']
        fixed=row['fixed']
        controls=[z for z in tables['branches'] if z['key']==root['key']]
        z=next((v for v in controls if v['path']==fixed['path']),None)
        tables['paired'].append(packed(key=root['key'],kind=root['kind'],cap=root['cap'],
                    rule=b['t'],forecast=p['t'],anchor=now['t'],wait=wait['t'],check=row['check']['t'],
                    fixed=fixed['t'],fixed_alarm=z['signal'] if z else '',
                    keep_ok=root['success'],rule_ok=b['success'],forecast_ok=p['success'],
                    net_vs_rule=p['net']-b['net'],now_vs_wait=now['net']-wait['net'],
                    gross_wait_loss=max(0.,now['net']-wait['net']),
                    gross_early_loss=max(0.,wait['net']-now['net']),
                    wait_expired=int(now['t']>0 and wait['t']==0),
                    observed_better=int(any(v['delta']>0 for v in controls))))
